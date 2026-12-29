from __future__ import annotations

import asyncio
from collections import deque
import json
import logging
import sqlite3
from pathlib import Path
from urllib.parse import urlsplit

from aiohttp import web, WSMsgType

from .chart_window import window_view

UI_ROOT = Path(__file__).resolve().parents[1] / 'ui' / 'public'
SCHWAB_AUTH_PATH = '/v1/schwab/auth'
log = logging.getLogger(__name__)


def create_app(service, cors_origin=None):
    @web.middleware
    async def errors(request, handler):
        try:
            response = await handler(request)
        except (ValueError, TypeError) as exc:
            response = web.json_response({'error': str(exc)}, status=400)
        except KeyError:
            response = web.json_response({'error': 'Not found'}, status=404)
        except (OSError, RuntimeError, sqlite3.Error) as exc:
            log.warning('Request failed: %s', exc)
            response = web.json_response({'error': 'Request failed; please try again'}, status=503)
        response.headers['Cache-Control'] = 'no-store'
        if request.path != SCHWAB_AUTH_PATH and cors_origin and request.headers.get('Origin') == cors_origin:
            response.headers['Access-Control-Allow-Origin'] = cors_origin
        return response

    app = web.Application(middlewares=[errors], client_max_size=65536)
    sockets = set()

    async def shutdown(_app):
        await asyncio.gather(*(ws.close(code=1001, message=b'Service stopping') for ws in list(sockets)))

    app.on_shutdown.append(shutdown)

    async def api(request):
        query = {k: request.query.getall(k) for k in request.query}
        size = page = 0
        at = None
        if request.path == '/v1/chart' and 'limit' in query:
            size = int(query['limit'][0])
            page = int(query.get('page', ['0'])[0])
            at = int(query['at'][0]) if 'at' in query else None
            if size <= 0 or page < 0:
                raise ValueError('Invalid chart window')
        result = await service.api(request.path, query)
        return web.json_response(window_view(result, size, page, at), dumps=lambda v: json.dumps(v, allow_nan=False))

    def check_origin(request):
        origin = request.headers.get('Origin')
        if origin and origin != cors_origin and urlsplit(origin).netloc != request.host:
            raise web.HTTPForbidden(text='Origin not allowed')

    async def list_action(request):
        check_origin(request)
        if request.content_type != 'application/json':
            raise web.HTTPUnsupportedMediaType()
        payload = await request.json()
        if not isinstance(payload, dict):
            raise ValueError('Expected a list action')
        resource = request.match_info.get('action', 'list')
        result = await service.list_action(payload) if resource == 'list' else await service.action(resource, payload)
        return web.json_response(result)

    async def socket(request):
        check_origin(request)
        # Local-only stream: avoid aiohttp detached compression tasks on disconnect.
        ws = web.WebSocketResponse(heartbeat=10, max_msg_size=8192, compress=False)
        await ws.prepare(request)
        sockets.add(ws)
        symbol, tf = service.focus
        if service.mode == 'scan':
            tf = '1d'
        if service.mode == 'review':
            symbol = ''
        source = 'watchlist'
        request_id = 0
        window_size = 0
        revisions = {}
        def chart_context():
            return service.review.session if service.mode == 'review' else service.run_id

        context = revision_context = chart_context()
        updated = asyncio.Event()
        alert_engine = getattr(service, 'alerts', None)
        if alert_engine:
            alert_engine.watchers.add(updated)

        # The current socket only. Never append past notifications to a new connection.
        schwab = getattr(service, 'schwab', None)
        notices = deque(maxlen=8)

        def trade_notice(notice):
            notices.append(notice)
            updated.set()

        if schwab:
            schwab.trade_watchers.add(trade_notice)

        chart_loads = {}

        def cancel_chart_loads():
            for _, task in chart_loads.values():
                task.cancel()
            chart_loads.clear()

        def poll_chart(period, key, load, *args):
            pending = chart_loads.get(period)
            if pending is None or pending[0] != key:
                if pending:
                    pending[1].cancel()
                task = asyncio.create_task(load(*args))
                task.add_done_callback(lambda _: updated.set())
                chart_loads[period] = key, task
            elif pending[1].done():
                chart_loads.pop(period)
                return pending[1].result()
            return None

        async def review_message(review, selection, period, revision):
            selected, timeframe, selected_id, size = selection
            part = await review.chart(selected, period, revision)
            message = {'type': 'view', 'request_id': selected_id,
                       **review.view_payload(selected, timeframe, {period: part})}
            return await asyncio.to_thread(json.dumps, window_view(message, size), allow_nan=False)

        async def wait_for_update():
            try:
                await asyncio.wait_for(updated.wait(), 0.2)
            except TimeoutError:
                pass

        async def publish():
            nonlocal revisions, context, revision_context
            last_board = 0
            last_alerts = None
            last_additional = None
            last_review_board = last_review_selection = None
            try:
                while not ws.closed:
                    updated.clear()
                    while notices:
                        await ws.send_json(notices.popleft())
                    current_context = chart_context()
                    if context != current_context:
                        context = current_context
                        if revision_context != context:
                            revisions = {}
                            revision_context = context
                        last_review_board = last_review_selection = None
                        cancel_chart_loads()
                    if service.mode == 'review':
                        review = service.review
                        now = asyncio.get_running_loop().time()
                        board_revision = review.revision, review.daily.revision
                        if last_review_board != board_revision:
                            last_review_board, last_board = board_revision, now
                            await ws.send_json({'type': 'list', **service.list_state()})
                        elif now - last_board >= 5:
                            await ws.send_json({'type': 'ping'})
                            last_board = now
                        selection = symbol, tf, request_id, window_size
                        if selection != last_review_selection:
                            cancel_chart_loads()
                            last_review_selection = selection
                        if service.mode == 'review' and source == 'review' and symbol in review.symbols:
                            for period, revision in review.chart_versions(symbol, tf).items():
                                if service.mode != 'review' or selection != (symbol, tf, request_id, window_size):
                                    break
                                if revisions.get(period) == revision:
                                    continue
                                message = poll_chart(period, revision, review_message, review, selection, period, revision)
                                if message is not None:
                                    revisions[period] = revision
                                    await ws.send_str(message)
                        await wait_for_update()
                        continue
                    if asyncio.get_running_loop().time() - last_board >= 1:
                        await ws.send_json({'type': 'list', **service.list_state()})
                        last_board = asyncio.get_running_loop().time()
                    if hasattr(service, 'alert_state'):
                        alerts = service.alert_state()
                        signature = alerts['revision'], alerts['sound'], alerts['error']
                        if signature != last_alerts:
                            await ws.send_json({'type': 'alerts', **alerts})
                            last_alerts = signature
                    if source != 'review' and symbol in service.symbols:
                        if not symbol.startswith('index:') and service.mode == 'monitor' and getattr(service, 'schwab', None):
                            await ws.send_json({'type': 'schwab_quote', 'symbol': symbol, 'request_id': request_id,
                                                'mode': service.mode, 'source': source, 'quote': service.schwab.quote(symbol)})
                        if not symbol.startswith('index:') and hasattr(service, 'additional_info'):
                            info = service.additional_info(symbol)
                            signature = (symbol, request_id, source, context, service.additional.revision, info['companies_stale'],
                                         info['earnings']['last'], info['earnings']['next'])
                            if signature != last_additional:
                                await ws.send_json({'type': 'additional_info', 'request_id': request_id,
                                                    'mode': service.mode, 'source': source, **info})
                                last_additional = signature
                        view = service.view(symbol, tf, revisions, source=source)
                        if service.mode == 'scan' and service.scan_history and not view['mock'] and tf != '1d':
                            # Send Daily immediately; attach the independent intraday window once ready.
                            history = service.scan_history
                            key = symbol, tf, request_id, history.revision
                            if revisions.get(tf) != history.revision:
                                part = poll_chart('scan', key, asyncio.to_thread, history.chart,
                                                  symbol, view['date'], tf, history.revision)
                                if part is not None:
                                    chart, _, warning = part
                                    view['charts'][tf] = chart
                                    if warning:
                                        view['status']['warnings'][tf] = warning
                        revisions.update({period: chart['revision'] for period, chart in view['charts'].items()})
                        message = {'type': 'view', 'request_id': request_id, **view}
                        await ws.send_json(window_view(message, window_size), dumps=lambda v: json.dumps(v, allow_nan=False))
                    else:
                        revisions = {}
                    await wait_for_update()
            except (ConnectionError, RuntimeError):
                await ws.close()
            except Exception:
                log.exception('Chart stream failed')
                await ws.close(code=1011)
            finally:
                cancel_chart_loads()

        sender = asyncio.create_task(publish())
        try:
            async for msg in ws:
                if msg.type == WSMsgType.TEXT:
                    try:
                        payload = json.loads(msg.data)
                        if payload.get('type') != 'select':
                            raise ValueError('Expected select message')
                        new_symbol, new_tf = payload['symbol'], payload['timeframe']
                        new_source = payload.get('source', 'watchlist')
                        if new_source not in ('watchlist', 'holdings', 'review') or (new_source == 'review') != (service.mode == 'review'):
                            raise ValueError('Unknown selection source')
                        if payload.get('mode') and payload['mode'] != ('monitor' if service.mode == 'simulation' else service.mode):
                            raise ValueError('Selection belongs to a previous mode')
                        new_id = int(payload['request_id'])
                        new_size = int(payload.get('limit', 0))
                        if new_size < 0:
                            raise ValueError('Invalid chart window')
                        service.select(new_symbol, new_tf, source=new_source)
                        symbol, tf, source, request_id = new_symbol, new_tf, new_source, new_id
                        window_size = new_size
                        cached = payload.get('revisions', {})
                        revision_context = chart_context()
                        revisions = cached if payload.get('run_id') == revision_context and isinstance(cached, dict) else {}
                        updated.set()
                    except (ValueError, TypeError, KeyError, AttributeError) as exc:
                        await ws.send_json({'type': 'error', 'error': str(exc)})
                elif msg.type == WSMsgType.ERROR:
                    break
        finally:
            if alert_engine:
                alert_engine.watchers.discard(updated)
            if schwab:
                schwab.trade_watchers.discard(trade_notice)
            sockets.discard(ws)
            sender.cancel()
            await asyncio.gather(sender, return_exceptions=True)
        return ws

    async def index(request):
        return web.FileResponse(UI_ROOT / 'index.html')

    async def schwab_auth(request):
        from .schwab_backend import BackendError

        address = request.transport.get_extra_info('sockname') if request.transport else None
        if (not address or request.host not in (f'127.0.0.1:{address[1]}', f'localhost:{address[1]}')
                or request.headers.get('Origin') != f'http://{request.host}'):
            return web.json_response({'error': 'Open Torque on this Mac to re-authorize'}, status=403)
        if request.content_type != 'application/json':
            return web.json_response({'error': 'Expected a JSON authorization request'}, status=415)
        try:
            payload = json.loads(await request.read())
        except ValueError:
            payload = None
        if not isinstance(payload, dict):
            raise ValueError('Invalid authorization request')

        schwab = getattr(service, 'schwab', None)
        if not schwab or service.mode != 'monitor':
            return web.json_response({'error': 'Choose Monitor mode'}, status=409)
        runtime = schwab.runtime
        try:
            if payload.get('action') == 'start':
                await runtime.tokens.start_reauthorization()
            elif payload.get('action') == 'complete' and isinstance(payload.get('callback'), str):
                await runtime.tokens.complete_reauthorization(payload['callback'])
                runtime.refresh_requested.set()
            else:
                raise ValueError('Invalid authorization request')
        except BackendError as error:
            return web.json_response({'error': error.message}, status=error.status)
        return web.json_response({'ok': True})

    async def trade_request(request):
        # Keep trading's strict access / validation / unknown-result contract.
        from .schwab_backend import BackendError, symbol_value
        from pydantic import ValidationError
        if urlsplit('http://' + request.host).hostname not in ('127.0.0.1', 'localhost'):
            raise web.HTTPForbidden(text='Local Host required')
        if request.headers.get('Origin') not in (None, f'{request.scheme}://{request.host}'):
            raise web.HTTPForbidden(text='Origin not allowed')
        schwab = getattr(service, 'schwab', None)
        if not schwab or service.mode != 'monitor':
            return web.json_response({'result': 'error', 'error': {'code': 'ORDER_CONFLICT', 'message': 'Choose Monitor mode'}}, status=409)
        try:
            if request.method == 'GET':
                if request.path.endswith('/orders'):
                    await schwab.runtime.refresh('orders')
                    return web.json_response({'orders': schwab.runtime.state.orders, 'updated_at': schwab.runtime.state.orders_updated_at})
                symbol = request.query.get('symbol', '')
                if symbol.startswith('index:') or symbol not in service.symbols:
                    raise ValueError('Choose a current Focus or account symbol')
                value = await schwab.runtime.get_quote(symbol_value(symbol.removesuffix('.US')), refresh=True,
                                                       reset_stream_quote=request.query.get('refresh') == '1')
                return web.json_response(value)
            operation = request.match_info.get('operation', 'cancel')
            payload = {}
            if request.method != 'DELETE':
                if request.content_type != 'application/json':
                    raise web.HTTPUnsupportedMediaType()
                payload = await request.json()
            value = await schwab.action(operation, payload, request.match_info.get('order_id'))
            return web.json_response(value, status=202 if request.method == 'DELETE' else 201 if request.method == 'POST' else 200)
        except BackendError as error:
            return web.json_response(error.body(), status=error.status)
        except ValidationError as error:
            details = [{'location': list(item['loc']), 'message': item['msg']} for item in error.errors()]
            return web.json_response({'result': 'error', 'error': {'code': 'VALIDATION_FAILED', 'message': 'Invalid order parameters', 'details': details}}, status=422)

    app.router.add_post(SCHWAB_AUTH_PATH, schwab_auth)
    app.router.add_get('/v1/trade/quote', trade_request)
    app.router.add_get('/v1/trade/orders', trade_request)
    app.router.add_post('/v1/trade/orders/{operation:market-buy|market-short|breakout-buy|breakout-short|reduce|position-stop|market-sell|atr-stop|ema-stop}', trade_request)
    app.router.add_put('/v1/trade/orders/{order_id}/{operation:stop|breakout}', trade_request)
    app.router.add_delete('/v1/trade/orders/{order_id}', trade_request)
    app.router.add_get('/v1/stream', socket)
    app.router.add_post('/v1/list', list_action)
    app.router.add_post('/v1/{action:mode|scan|preferences|alerts|additional-info|review}', list_action)
    app.router.add_get('/v1/{resource}', api)
    app.router.add_get('/health', api)
    app.router.add_get('/', index)
    app.router.add_static('/', UI_ROOT, show_index=False)
    return app


async def start_http(service, port: int, cors_origin: str | None = None):
    runner = web.AppRunner(create_app(service, cors_origin))
    await runner.setup()
    try:
        site = web.TCPSite(runner, '127.0.0.1', port)
        await site.start()
    except BaseException:
        await runner.cleanup()
        raise
    return runner
