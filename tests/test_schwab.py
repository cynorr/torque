"""Trade integration uses fake credentials and a broker MockTransport; never real writes."""
import asyncio
import copy
import time
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx
import pytest
from aiohttp import ClientSession, web
from aiohttp.test_utils import TestClient, TestServer

from data_service import schwab_backend as broker
from data_service.calendar import TradingCalendar
from data_service.http_api import create_app
from data_service.market import MarketService
from data_service.schwab import SchwabService, portfolio
from data_service.storage import Bar
from data_service.workbench import Workbench
from data_service.workspace import Workspace
from test_scan_integration import app_data, mock_data, FakeBroker
from test_list_rules import real_data, saved_real_workspace
from test_schwab_backend import Broker, MemoryStore as AuthStore, raw_order


class TradeTestBroker(FakeBroker):
    async def aclose(self):
        self.close()


class MemoryStore:
    def load(self): return None
    def secret(self): return 'fake'


def order(oid='1', symbol='XYZ', side='SELL', status='FILLED', day='2026-10-26T15:00:00Z', **changes):
    row = {'order_id': oid, 'parent_order_id': None, 'symbol': symbol, 'asset_type': 'EQUITY',
           'instruction': side, 'status': status, 'order_type': 'STOP', 'strategy_type': 'SINGLE',
           'quantity': '10', 'filled_quantity': '10', 'stop_price': '9', 'editable': True,
           'cancelable': False, 'executions': [{'quantity': '10', 'price': '11', 'time': day}], 'child_orders': []}
    return {**row, 'supported_asset': True, **changes}


def position(symbol='XYZ'):
    return {'symbol': symbol, 'quantity': '5', 'average_price': '10', 'market_value': '60',
            'open_profit_loss': '10', 'day_profit_loss': '4'}


def runtime(handler=None):
    http = httpx.AsyncClient(transport=httpx.MockTransport(handler or (lambda r: httpx.Response(200, json={}))))
    value = broker.Runtime(store=MemoryStore(), http=http)
    value.tokens.credentials = broker.Credentials('fake-access', 'fake-refresh', time.time() + 10000)
    value.rest.account_hash = 'fake-account'
    value.state.account_updated_at = value.state.orders_updated_at = '2026-10-26T15:00:00Z'
    value.state.account = {'liquidation_value': '123', 'stock_buying_power': '99', 'available_funds': '42'}
    return value


def test_sold_and_holding_share_one_symbol_without_cost_matching_or_duplicate_fills():
    sell = order()
    parent = order('2', side='BUY', status='FILLED', child_orders=[sell])
    rows = portfolio([position()], [parent, sell], '2026-10-26')
    assert len(rows) == 1 and rows[0]['kind'] == 'holding'
    assert rows[0]['sold_today']['quantity'] == '10'
    assert rows[0]['sold_today']['amount'] == '110'
    assert rows[0]['position']['open_profit_loss'] == '10'
    assert portfolio([], [sell], '2026-10-26')[0]['kind'] == 'sold'
    assert portfolio([], [sell], '2026-10-27') == []


def test_sold_tail_uses_latest_execution_across_orders_then_ticker():
    rows = portfolio([position()], [
        order('1', 'BBB', day='2026-10-26T15:00:38Z'), order('2', 'AAA'),
        order('3', 'BBB'), order('4', 'CCC', side='BUY_TO_COVER', day='2026-10-26T15:00:38Z'),
    ], '2026-10-26')
    assert [item['ticker'] for item in rows] == ['XYZ', 'BBB', 'CCC', 'AAA']
    assert rows[1]['sold_today']['amount'] == '220'


def test_sold_today_keeps_original_filled_and_new_york_date_scope():
    assert portfolio([], [order(status='CANCELED')], '2026-10-26') == []
    assert portfolio([], [order(day='2026-10-27T01:00:00Z')], '2026-10-26')[0]['kind'] == 'sold'
    for asset in ('OPTION', None):
        raw = raw_order()
        raw['orderLegCollection'][0]['instrument']['assetType'] = asset
        assert portfolio([], [broker.map_order(raw)], '2026-10-26') == []
    rows = portfolio([], [order(status='WORKING', side='BUY', executions=[])], '2026-10-26')
    assert rows[0]['kind'] == 'entry'


@pytest.mark.asyncio
async def test_schwab_financial_fields_survive_longbridge_quotes_and_subscriptions_do_not_get_quotes():
    calls = []
    value = runtime(lambda r: (calls.append(r), httpx.Response(200, json={}))[1])
    trade = SchwabService(value)
    value.state.positions = [position()]
    original = copy.deepcopy(value.state.positions)
    now = datetime(2026, 10, 26, 15, tzinfo=timezone.utc).timestamp()
    result = trade.state(now, {'XYZ.US': {'regular': {'last_price': 999, 'prev_close': 10, 'timestamp': now},
                                        'latest': {'last_price': 999, 'trade_session': 'Intraday', 'timestamp': now}}}, TradingCalendar())
    assert result['rows'][0]['position'] == {**original[0], 'day_profit_loss': '10'}
    assert value.state.positions == original
    assert result['account']['liquidation_value'] == '123'
    assert trade.held_symbols() == {'XYZ.US'}
    trade.subscribe(['XYZ.US', 'ABC.US', 'ABC.US'])
    assert value.state.subscribed_symbols == {'XYZ', 'ABC'} and calls == []
    await value.close()


@pytest.mark.asyncio
async def test_integrated_routes_validate_before_write_and_preserve_unknown_without_retry():
    calls = []
    def transport(request):
        calls.append(request)
        if request.method == 'GET':
            if request.url.path.endswith('/orders'):
                return httpx.Response(200, json=[])
            if request.url.path.endswith('/fake-account'):
                return httpx.Response(200, json={'securitiesAccount': {'positions': [], 'currentBalances': {}}})
            return httpx.Response(200, json={'XYZ': {'assetMainType': 'EQUITY', 'quote': {'askPrice': '11.90', 'bidPrice': '11.80'}}})
        raise httpx.ReadTimeout('synthetic', request=request)
    value = runtime(transport)
    trade = SchwabService(value)
    service = SimpleNamespace(mode='monitor', schwab=trade, symbols=['XYZ.US'])
    runner = web.AppRunner(create_app(service))
    await runner.setup()
    site = web.TCPSite(runner, '127.0.0.1', 0)
    await site.start()
    base = f'http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}'
    payload = {'symbol': 'XYZ', 'qty': 5, 'buy_stop': '12', 'sell_stop': '10.5'}
    try:
        async with ClientSession() as session:
            for invalid in ({**payload, 'qty': True}, {**payload, 'unexpected': True}, {**payload, 'buy_stop': 12}):
                response = await session.post(base + '/v1/trade/orders/breakout-buy', json=invalid)
                assert response.status == 422
            assert calls == []
            response = await session.post(base + '/v1/trade/orders/breakout-buy', json=payload, headers={'Origin': 'https://example.com'})
            assert response.status == 403 and calls == []
            response = await session.post(base + '/v1/trade/orders/breakout-buy', json=payload)
            assert response.status == 504 and (await response.json())['result'] == 'unknown'
            assert [r.method for r in calls] == ['GET', 'GET', 'GET', 'POST']
            service.mode = 'scan'
            response = await session.delete(base + '/v1/trade/orders/1')
            assert response.status == 409 and len(calls) == 4
    finally:
        await runner.cleanup()
        await value.close()


@pytest.mark.asyncio
@pytest.mark.parametrize('token_status', [200, 302])
async def test_schwab_reauthorization_requires_loopback_origin_and_consumes_callback(monkeypatch, token_status):
    launches, requests = [], []
    clock = 1000
    monkeypatch.setattr(broker, 'CLIENT_ID', 'test-client')
    monkeypatch.setattr(broker, 'time', SimpleNamespace(time=time.time, monotonic=lambda: clock))

    def open_chrome(command, **kwargs):
        assert command[:3] == ['/usr/bin/open', '-b', 'com.google.Chrome']
        launches.append(parse_qs(urlsplit(command[3]).query)['state'][0])

    def exchange(request):
        requests.append(request)
        return httpx.Response(token_status, headers={'Location': 'https://example.test'},
                              json={'access_token': 'test-access', 'refresh_token': 'test-refresh', 'expires_in': 1800})

    monkeypatch.setattr(broker.subprocess, 'run', open_chrome)
    store = AuthStore()
    value = broker.Runtime(store=store, http=httpx.AsyncClient(transport=httpx.MockTransport(exchange), follow_redirects=True))
    service = SimpleNamespace(mode='monitor', schwab=SchwabService(value))
    path = '/v1/schwab/auth'
    start = {'action': 'start'}
    foreign_origin = 'http://example.test'
    try:
        async with TestClient(TestServer(create_app(service, foreign_origin))) as client:
            origin = str(client.make_url(path).origin())
            same_origin = {'Origin': origin}
            for headers in ({}, {'Origin': foreign_origin}, {'Origin': origin.replace('http:', 'https:')},
                            {'Host': '127.0.0.1:1', 'Origin': 'http://127.0.0.1:1'}):
                response = await client.post(path, json=start, headers=headers)
                assert response.status == 403 and 'Access-Control-Allow-Origin' not in response.headers
            assert (await client.post(path, data='start', headers=same_origin)).status == 415
            assert not launches and not requests

            def complete(state):
                query = urlencode({'state': state, 'code': 'test+code'})
                return {'action': 'complete', 'callback': f'{broker.CALLBACK_URL}?{query}'}

            response = await client.post(path, json=start, headers=same_origin)
            assert response.status == 200 and await response.json() == {'ok': True}
            assert response.headers['Cache-Control'] == 'no-store' and launches
            assert (await client.post(path, json=complete('wrong'), headers=same_origin)).status == 400
            clock += 600
            assert (await client.post(path, json=complete(launches[-1]), headers=same_origin)).status == 409
            assert not requests

            localhost = {'Host': f'localhost:{client.port}', 'Origin': f'http://localhost:{client.port}'}
            assert (await client.post(path, json=start, headers=localhost)).status == 200
            callback = complete(launches[-1])
            responses = await asyncio.gather(*(client.post(path, json=callback, headers=localhost) for _ in range(2)))
            assert {item.status for item in responses} == {409, 200 if token_status == 200 else 503}
            for item in responses:
                body = await item.text()
                assert all(secret not in body for secret in (launches[-1], 'test+code', 'test-access', 'test-refresh'))
        assert len(requests) == 1 and str(requests[0].url) == broker.TOKEN_URL
        assert parse_qs(requests[0].content.decode()) == {
            'grant_type': ['authorization_code'], 'code': ['test+code'], 'redirect_uri': [broker.CALLBACK_URL],
        }
        assert store.saved == int(token_status == 200)
        assert value.refresh_requested.is_set() == (token_status == 200)
    finally:
        await value.close()


@pytest.mark.asyncio
async def test_flat_exits_use_real_discover_rules_and_respect_release(saved_real_workspace, monkeypatch):
    ws = saved_real_workspace
    value = runtime()
    app = Workbench(ws, ws.root.parent, ws.root.parent / 'daily.sqlite3', None,
                    schwab_factory=lambda: SchwabService(value))
    now = int(datetime(2026, 10, 26, 15, tzinfo=timezone.utc).timestamp())
    app.market = MarketService(ws.tickers(), ws.root.parent, clock=lambda: now, intraday=True)
    try:
        new, existing, hidden, pending = sorted(t for t in app.discover_eligible if ws.section(t) == 'discover')[:4]
        negative = next(t for t in app.discover_eligible if ws.section(t) == 'discover'
                        and t not in {new, existing, hidden, pending})
        original = app.additional.next_earnings
        monkeypatch.setattr(app.additional, 'next_earnings', lambda symbol, today:
                            {'date': today} if symbol == negative+'.US' else original(symbol, today))
        app.workspace_changed()
        assert ws.section(negative) == 'excluded' and negative not in app.discover_eligible
        ws.hide_ticker(hidden)
        ws.add_ticker(existing)
        ws.pin_ticker(existing, True)
        ws.add_ticker(negative)  # Focus membership must not bypass the Discover gate.
        ws.add_ticker('NONCANDIDATE')
        before = list(ws.data['orders']['focus'])
        value.state.orders = [order(str(i), ticker) for i,ticker in enumerate(
            [new,existing,hidden,negative,'NONCANDIDATE',pending])]
        value.state.orders.append(order('7', pending, status='WORKING', executions=[]))
        app.account_changed()
        assert ws.data['orders']['focus'] == [new, *before]
        assert existing in ws.data['pinned'] and 'kept_date' not in ws.data['statuses'][new]
        assert ws.section(hidden) == 'excluded'
        display = app.list_state('monitor')
        assert {r['ticker'] for r in display['schwab']['rows'] if r['kind'] == 'sold'} >= {existing, new}
        for ticker in [new, existing, hidden, negative, 'NONCANDIDATE', pending]:
            symbol = ticker + '.US'
            assert (symbol not in display['holding_symbols']) == (ticker in (new, existing))
            assert (symbol in app.market.intraday.focus) == (ticker in (new, existing))
            assert app.market.symbols.count(symbol) == 1
        ws.move_member(new, 'discover', {new})
        app.account_changed()
        assert ws.section(new) == 'discover'
        value.state.positions = [position(existing)]
        app.account_changed()
        assert existing + '.US' in app.list_state('monitor')['holding_symbols']
        assert existing + '.US' in app.market.intraday.holdings
        assert existing + '.US' not in app.market.intraday.focus
        value.state.orders.append(order('8', new, day='2026-10-26T15:01:00Z'))
        app.account_changed()
        assert ws.section(new) == 'focus'
    finally:
        app.market.store.close()
        app.market = None
        await app.close()


def test_monitor_schwab_scope_adds_entries_as_candidates_and_preserves_holding_priority(app_data):
    async def scenario():
        ws = Workspace(root=app_data / 'days')
        value = runtime()
        trade = SchwabService(value)
        app = Workbench(ws, app_data, app_data / 'daily.sqlite3', lambda allowed: TradeTestBroker(allowed, app.calendar), schwab_factory=lambda: trade)
        try:
            app.start_market()
            app.market.now = lambda: int(datetime(2026, 10, 26, 15, tzinfo=timezone.utc).timestamp())
            value.state.positions = [position()]
            value.state.orders = [order(), order('3', symbol='SOLD'),
                                  order('4', symbol='ENTRY', side='BUY', status='WORKING', executions=[]),
                                  order('5', side='BUY', status='WORKING', executions=[])]
            await app.switch_mode('monitor')
            rows = app.list_state()['schwab']['rows']
            assert len([r for r in rows if r['symbol'] == 'XYZ.US']) == 1
            assert next(r for r in rows if r['symbol'] == 'ENTRY.US')['kind'] == 'entry'
            assert 'ENTRY.US' not in {ticker.symbol for ticker in ws.tickers()}
            assert 'ENTRY.US' in app.market.intraday.focus
            assert 'XYZ.US' not in app.market.intraday.focus
            assert app.market.intraday.holdings == {'XYZ.US'}
            assert 'SOLD.US' in app.market.intraday.symbols
            assert 'SOLD.US' not in app.market.intraday.focus | app.market.intraday.holdings
            assert {'XYZ.US', 'SOLD.US', 'ENTRY.US'} <= set(app.market.symbols)
            now = app.market.now()
            day = datetime.fromtimestamp(now, timezone.utc).date()
            app.market.store.upsert([
                Bar('ENTRY.US', '1d', app.calendar.grid(previous, '1d')[0][0], 102, 105, 100, 102, 1000)
                for previous in app.calendar.previous_days(day, 20)
            ], now)
            app.market.intraday.now = app.alerts.now = app.market.now
            app.alerts.sound = None
            quote = {'trade_session': 'Intraday', 'timestamp': now, 'open': 100, 'high': 105, 'low': 100}
            app.market.apply_quote('ENTRY.US', {**quote, 'last_price': 101})
            assert app.alert_state()['unread'] == []
            app.market.apply_quote('ENTRY.US', {**quote, 'last_price': 104})
            assert app.list_state()['intraday']['symbols']['ENTRY.US']['state'] == 'up-notice'
            assert app.alert_state()['unread'] == []
            app.market.apply_quote('ENTRY.US', {**quote, 'last_price': 101})
            assert app.alert_state()['unread'] == []
            assert 'holdings' not in app.list_state()
            assert app.view('XYZ.US', '5m')['app_mode'] == 'monitor'
            with pytest.raises(ValueError, match='Mode unavailable for this session'):
                await app.switch_mode('trade')
            assert app.mode == 'monitor'
            assert (await app.api('/v1/schwab', {}))['rows'] == rows
            for removed in ('/v1/holdings', '/v1/trade'):
                with pytest.raises(KeyError):
                    await app.api(removed, {})
            await app.switch_mode('scan')
            assert app.market.intraday.holdings == {'XYZ.US'}
            assert 'ENTRY.US' in app.market.intraday.focus
            assert app.list_state()['schwab'] is None
            await app.switch_mode('monitor')
            assert app.list_state()['schwab'] is not None
            value.state.positions.append(position('ENTRY'))
            app.account_changed()
            assert 'ENTRY.US' not in app.market.intraday.focus
            assert app.market.intraday.holdings == {'XYZ.US', 'ENTRY.US'}
        finally:
            await app.close()
            await value.close()
    asyncio.run(scenario())


@pytest.mark.asyncio
async def test_monitor_short_ticket_routes_use_strict_models_and_current_position():
    server = Broker()
    server.order_list = []
    position = server.account['securitiesAccount']['positions'][0]
    position.update(longQuantity=0, shortQuantity=0)
    value = runtime(server)
    service = SimpleNamespace(mode='monitor', schwab=SchwabService(value))
    path = '/v1/trade/orders/'
    data = {'symbol': 'NVDA', 'qty': 10}
    try:
        async with TestClient(TestServer(create_app(service))) as client:
            assert (await client.post(path + 'market-short', json=data)).status == 201
            pair = dict(data, sell_stop='98', buy_stop='103')
            assert (await client.post(path + 'breakout-short', json=pair)).status == 201
            position.update(shortQuantity=10)
            assert (await client.post(path + 'market-buy', json=data)).status == 409
            assert (await client.post(path + 'reduce', json=data)).status == 422
            stop = dict(data, position=-10, price='103', timing='gtc')
            assert (await client.post(path + 'position-stop', json=dict(stop, timing='DAY'))).status == 422
            assert (await client.post(path + 'position-stop', json=stop)).status == 201
            assert (await client.post(path + 'reduce', json=dict(data, position=-10))).status == 201
            assert len(server.writes()) == 4
    finally:
        await value.close()


@pytest.mark.asyncio
async def test_trade_notices_follow_accepted_ids_only_and_are_not_replayed():
    value = runtime()
    trade = SchwabService(value)
    service = SimpleNamespace(mode='monitor', schwab=trade, symbols=[], focus=('', '5m'), run_id=1, list_state=lambda: {})
    async with TestClient(TestServer(create_app(service))) as client:
        socket = await client.ws_connect('/v1/stream')
        assert (await socket.receive_json())['type'] == 'list'
        deadline = asyncio.get_running_loop().time() + 15
        await trade.action('cancel', {}, '1')
        trade.awaiting.update({'2': ('replace', deadline), '3': ('place', deadline),
                               '4': ('place', 0), '6': ('place', deadline)})
        value.state.orders = [order('1', status='WORKING'), order('8', status='WORKING'),
                              order('2', status='AWAITING_STOP_CONDITION'), order('4', status='WORKING'),
                              order('6', status='PENDING_ACTIVATION')]
        trade.confirm_actions()
        assert set(trade.awaiting) == {'1', '3'}
        value.state.orders = [order('3', status='REJECTED')]
        trade.confirm_actions()
        assert set(trade.awaiting) == {'1'}
        value.state.orders = [order('1', status='CANCELED')]
        trade.confirm_actions()
        assert not trade.awaiting
        for oid, status in [('2', 'Replaced'), ('6', 'Waiting'), ('3', 'Rejected'), ('1', 'Canceled')]:
            notice = await socket.receive_json(timeout=2)
            assert notice['type'] == 'trade_notice' and notice['status'] == status
            assert notice['order_id'] == oid and notice['symbol'] == 'XYZ'
        await socket.close()
        new_socket = await client.ws_connect('/v1/stream')
        assert (await new_socket.receive_json())['type'] == 'list'
        trade.notify('5', 'Working', order('5', status='WORKING'))
        assert (await new_socket.receive_json(timeout=2))['order_id'] == '5'
        await new_socket.close()
    assert not trade.trade_watchers
    await value.close()


@pytest.mark.asyncio
async def test_fill_snapshot_fallback_shares_stream_dedup_and_skips_baselines(monkeypatch):
    value = runtime()
    sounds = []

    async def unavailable_sound():
        sounds.append(1)
        return False

    monkeypatch.setattr(broker, 'play_fill_sound', unavailable_sound)
    def ago(seconds):
        return datetime.fromtimestamp(time.time() - seconds, timezone.utc).isoformat()

    value.set_stream_status('connected')
    value.state.subscribed_at = ago(10)
    value.state.orders = [order('1', day=ago(2)), order('2', day=ago(30)),
                          order('3', day=ago(1), status='PARTIALLY_FILLED'), order('4', day=ago(3))]
    value.check_recent_fills(None, [])
    value.check_recent_fills(ago(12), [])
    assert not value.state.notified_fills
    value.check_recent_fills(ago(5), [order('4', day=ago(3))])
    await value.handle_fill({'3': {'SchwabOrderID': '1'}}, time.time()*1000, time.time()-10)
    await asyncio.sleep(0)
    assert value.state.notified_fills == {'1'} and sounds == [1]
    assert value.health()['fill_sound_failed']
    value.set_stream_status('disconnected')
    assert value.health()['subscribed_at'] is None
    value.check_recent_fills(ago(3), [])
    assert value.state.notified_fills == {'1'}
    await value.close()


def test_remaining_day_cost_uses_only_today_and_handles_ambiguous_partial_lots():
    from data_service.schwab import day_profit
    now = datetime.fromisoformat('2026-10-26T15:00:00Z')

    def leg(qty, price, time='2026-10-26T14:00:00Z'):
        return dict(quantity=str(qty), price=str(price), time=time)

    def pnl(qty, *orders, previous=None):
        return day_profit(dict(quantity=str(qty), market_value=str(106 * qty)), previous, orders, now)

    buy = order(side='BUY', filled_quantity='5', executions=[leg(5, 104)])
    sell = order('2', filled_quantity='12', executions=[leg(12, 106, '2026-10-26T14:30:00Z')])
    assert pnl(3, buy, sell) == 6
    assert pnl(15, buy, previous=100) == 70
    assert pnl(4, buy) is None
    assert pnl(-5, previous=110) == 20
    assert pnl(-5, dict(buy, instruction='SELL_SHORT')) == -10
    assert pnl(-5, order(day='2026-10-26T13:00:00Z'), dict(buy, instruction='SELL_SHORT')) == -10
    split = dict(buy, executions=[leg(2, 104), leg(3, 105)])
    assert pnl(5, split) == 7
    assert pnl(3, split, sell) is None
    assert pnl(5, split, sell, order('3', side='BUY', filled_quantity='5',
                                      executions=[leg(5, 104, '2026-10-26T14:45:00Z')])) == 10
    assert pnl(3, buy, dict(sell, executions=[leg(12, 106)])) is None
    assert pnl(5, dict(buy, status='CANCELED')) is None
    assert pnl(5, dict(buy, executions=[leg(5, 104, '2026-10-26T15:00:01Z')])) is None
    old = leg(2, 101, '2026-10-23T19:00:00Z')
    assert pnl(5, dict(buy, executions=[old, leg(3, 104)]), previous=100) == 18
    assert pnl(5, dict(buy, status='CANCELED', executions=[old]), previous=100) is None
    assert pnl(5, dict(buy, status='CANCELED', executions=[old], filled_quantity='2'), previous=100) == 30


def test_holdings_premarket_totals_snapshot_and_refresh_recovery():
    from data_service.snapshots import holdings_snapshot
    trade = SchwabService(runtime())
    state = trade.runtime.state
    state.positions = [position(), dict(position('ABC'), quantity='-5', market_value='-60')]
    calendar = TradingCalendar()
    now = int(datetime.fromisoformat('2026-10-26T15:00:00Z').timestamp())
    regular = dict(timestamp=now - 3 * 86400, last_price=11, prev_close=9, trade_session='Intraday')
    latest = dict(timestamp=now - 60, trade_session='Pre', last_price=12)
    quotes = {s: dict(regular=regular, latest=latest, connection_health='CONNECTED') for s in trade.held_symbols()}

    def view():
        return trade.state(now, quotes, calendar)

    result = view()
    assert result['day_profit_loss_total'] == result['extended_profit_loss_total'] == '0'
    assert [r['extended_profit_loss'] for r in result['rows']] == ['-5', '5']
    assert [r['position']['day_profit_loss'] for r in result['rows']] == ['-5', '5']
    market = SimpleNamespace(calendar=calendar, quote=lambda s, t, cached_only: quotes[s] if cached_only else None)
    snap = holdings_snapshot(trade, now, market=market)
    assert [r['position']['day_profit_loss'] for r in snap['rows']] == ['-5', '5']
    quotes['XYZ.US']['latest'] = regular
    assert view()['extended_profit_loss_total'] == '-5'
    quotes['XYZ.US']['connection_health'] = 'DISCONNECTED'
    assert view()['extended_profit_loss_total'] is None
    quotes['XYZ.US']['connection_health'] = 'CONNECTED'
    quotes['ABC.US']['latest'] = regular
    assert view()['extended_profit_loss_total'] is None
    state.orders_updated_at = None
    assert view()['day_profit_loss_total'] is None
    assert view()['rows'][0]['position']['day_profit_loss'] is None
    state.orders_updated_at = state.account_updated_at
    trade.runtime.initialization_error = 'SCHWAB_UNAVAILABLE'
    assert view()['rows'][0]['position']['day_profit_loss'] is None
    trade.runtime.initialization_error = None
    assert view()['rows'][0]['position']['day_profit_loss'] == '-5'
