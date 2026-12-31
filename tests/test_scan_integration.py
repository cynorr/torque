from copy import deepcopy
import asyncio
import json
import shutil
import sqlite3
from datetime import date
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from aiohttp import ClientSession, web

from data_service.calendar import TradingCalendar
from data_service.http_api import create_app
from data_service.indicators import daily_summary
from data_service.preferences import INITIAL_PREFERENCES, validate_preferences
from data_service.massive.history import read_daily_chart
from data_service.scan import build_day, publish_day, read_snapshot, candidates
from data_service.workbench import Workbench
from data_service.market import MarketService
from data_service.list_rules import apply_rules
from data_service.workspace import Workspace, derive_day_view, inherit_workspace
from scripts.build_scan_mock import build_mock
from simulator.market import Market


@pytest.fixture(scope='module')
def mock_data(tmp_path_factory):
    root = tmp_path_factory.mktemp('scan-source')
    build_mock(root, count=12)
    return root


@pytest.fixture
def app_data(tmp_path, mock_data):
    root = tmp_path / 'runtime'
    shutil.copytree(mock_data, root)
    return root


def test_source_contract_date_cutoff_and_shared_metrics(app_data):
    cal = TradingCalendar(date(2026,9,30))
    path = app_data / 'daily.sqlite3'
    now = cal.session(date(2026,9,30))[1]
    first = build_day(path, '2026-09-29', cal, now)
    with sqlite3.connect(path) as db:
        db.execute("UPDATE bars SET close=close*2,high=high*2 WHERE ts=?", (cal.grid(date(2026,9,30),'1d')[0][0],))
    assert build_day(path, '2026-09-29', cal, now) == first
    row = next(row for row in first['rows'] if row['symbol'] == 'NVDA.US')
    chart, summary = read_daily_chart(path, 'NVDA.US', '2026-09-29', cal)
    assert chart['active'] is None
    assert row['adr20'] == pytest.approx(summary['adr20'])
    assert row['mdv20'] == pytest.approx(summary['mdv20'])
    assert row['ema20'] == pytest.approx(chart['indicators']['ema20'][-1]['value'])
    assert chart['bars'][-1]['time'] == cal.grid(date(2026,9,29),'1d')[0][0]
    with sqlite3.connect(path) as db:
        db.execute("UPDATE bars SET volume=1.25 WHERE symbol='NVDA.US' AND ts=?", (chart['bars'][-1]['time'],))
    with pytest.raises(ValueError, match='Volume'):
        build_day(path, '2026-09-29', cal, now)


def test_single_move_once_and_same_day_publication_keeps_manual_state(app_data):
    ws = Workspace(root=app_data / 'days')
    snapshot = read_snapshot(ws.root, ws.date)
    members = candidates(snapshot)
    view = derive_day_view(ws.date, members, set(), ws.data)
    moving = view.discover[0]
    events = []
    ws.on_change = lambda: events.append(True)
    ws.move_member(moving, 'focus', members)
    assert ws.data['orders']['focus'][0] == moving and len(events) == 1
    before = ws.path.read_bytes()
    with pytest.raises(ValueError, match='destination'):
        ws.move_member(moving, 'wait', members)
    assert ws.path.read_bytes() == before
    publish_day(ws.root, snapshot)
    assert ws.path.read_bytes() == before
    ws.hide_ticker('PAYS')
    assert 'PAYS' in derive_day_view(ws.date, members, set(), ws.data).excluded
    ws.move_member('PAYS', 'discover', members)
    assert 'PAYS' not in ws.data['statuses'] and 'PAYS' not in ws.data['orders']['discover']


class FakeBroker:
    def __init__(self, allowed, calendar):
        self.allowed, self.calls, self.closed = frozenset(allowed), [], False
        self.market = Market(list(allowed), calendar, lambda: int(__import__('time').time()))
        self.callback = None

    def context(self):
        self.calls.append(('context',))
        return self

    def set_on_quote(self, callback): self.callback = callback
    def set_on_candlestick(self, callback, on_account_change=None): self.candle_callback = callback
    def check(self, symbols):
        assert set(symbols) <= self.allowed

    async def candles(self, symbol, tf, count=1000, background=False):
        self.check([symbol])
        self.calls.append(('bars',symbol,tf))
        return await self.market.candles(symbol,tf,count,background=background)

    async def subscribe(self, ctx, symbols, *, quote_only=False):
        self.check(symbols)
        self.calls.append(('subscribe_quote' if quote_only else 'subscribe',tuple(symbols)))

    async def unsubscribe(self, ctx, symbols, *, quote_only=False): self.calls.append(('unsubscribe_quote' if quote_only else 'unsubscribe',tuple(symbols)))
    async def subscribe_candles(self, symbol, tf):
        self.check([symbol])
        self.calls.append(('candle', symbol, tf))
        return []

    async def unsubscribe_candles(self, symbol, tf): self.calls.append(('remove_candle', symbol, tf))
    async def snapshot(self, ctx, symbols):
        self.check(symbols)
        return [SimpleNamespace(symbol=symbol, timestamp=datetime.now(timezone.utc), last_done=10, volume=100) for symbol in symbols]

    async def validate_ticker(self, ticker): return {'ticker':ticker, 'name':'Simulated security'}

    def close(self): self.closed = True
    async def aclose(self): self.close()


def make_app(root, *, mock=True, pipeline=None):
    cal = TradingCalendar(date(2026,9,30))
    brokers = []
    def factory(allowed):
        broker = FakeBroker(allowed, cal)
        brokers.append(broker)
        return broker
    app = Workbench(Workspace(root=root / 'days'), root, root / 'daily.sqlite3', factory, calendar=cal, mock=mock, pipeline=pipeline)
    return app, brokers


def test_monitor_defaults_and_stream_spreads(app_data):
    app, _ = make_app(app_data)
    opened, closed = app.calendar.session(date(2026, 11, 27))  # Early close.
    for now, period in [(opened - 1, '1h'), (opened, '5m'), (opened + 3599, '5m'),
                        (opened + 3600, '15m'), (closed - 1, '15m'), (closed, '1h')]:
        fields = app.monitor_fields(now, [])
        assert fields == {'monitor_day': '2026-11-27', 'default_timeframe': period}

    def iso(ts):
        return datetime.fromtimestamp(ts, timezone.utc).isoformat()

    now = opened + 100.25
    stream = SimpleNamespace(connected_at=opened - 20, last_message_at=iso(now), active_symbols={'A'})
    quote = dict(bid='100', ask='100.501', bid_received_at=iso(opened), ask_received_at=iso(now))
    state = SimpleNamespace(stream_status='connected', stream_quotes={'A': quote})
    app.schwab = SimpleNamespace(runtime=SimpleNamespace(state=state, stream=stream))
    board = [{'symbol': 'A.US'}, {'symbol': 'B.US'}]
    assert app.monitor_fields(now, board)['spreads'] == {'A.US': .501}
    assert not app.monitor_fields(now + 41, board).get('spreads')
    quote['bid_received_at'] = iso(opened - 1)
    assert not app.monitor_fields(now, board)['spreads']
    state.stream_status = 'disconnected'
    assert not app.monitor_fields(now, board).get('spreads')
    app.schwab = None
    asyncio.run(app.close())


def test_quote_scope_keeps_active_lists_in_both_modes_and_keeps_monitor_windows(app_data):
    async def scenario():
        app, brokers = make_app(app_data, mock=False)
        focus = {t.symbol for t in app.workspace.tickers()}
        core = focus | {'.IXIC.US', 'QQQ.US'}
        broker = app.broker_factory(core)
        app.market = MarketService(app.workspace.tickers(), app_data, broker, app.calendar)
        app.workspace_changed()
        all_scan = {row['symbol'] for row in app.scan_board() if row['candidate'] or row['status'] == 'focus'}
        assert all_scan < {row['symbol'] for row in app.scan_board()}
        assert broker.allowed == core | all_scan
        assert broker.candle_allowed == core
        windows = dict(app.market.sync)
        extra = list(app.market.quotes.extra_symbols)
        app.market.quotes.changed.clear()
        await app.switch_mode('monitor')
        assert broker.allowed == core | all_scan
        assert set(app.market.quote_symbols) == all_scan
        assert app.market.sync == windows
        assert app.market.quotes.extra_symbols == extra and not app.market.quotes.changed.is_set()
        await app.switch_mode('scan')
        assert broker.allowed == core | all_scan and app.market.sync == windows
        assert app.market.quotes.extra_symbols == extra and not app.market.quotes.changed.is_set()
        from data_service.calendar import ET
        now = datetime(2026, 10, 1, 8, tzinfo=ET)
        app.market.now = lambda: int(now.timestamp())
        symbol = next(iter(all_scan - core))
        for session, stamp in [('Pre', now), ('Post', datetime(2026, 9, 30, 18, tzinfo=ET))]:
            app.market.quotes.apply(symbol, SimpleNamespace(timestamp=stamp, last_done=15, volume=100),
                                     snapshot=True, session_override=session)
        assert app.view(symbol, '5m')['quote']['latest']['trade_session'] == 'Pre'
        app.market.quotes.values[symbol]['Pre']['timestamp'] -= 86400
        assert app.scan_quote(symbol)['latest']['trade_session'] == 'Post'
        await app.action('scan', {'date': '2026-09-29'})
        assert app.view(symbol, '5m')['quote']['latest'] is None
        assert not broker.calls  # No context, subscription or candle request is created by the reads.
        await app.close()
    asyncio.run(scenario())


def test_search_adds_non_candidate_to_pinned_discover_across_days(app_data):
    async def scenario():
        app, brokers = make_app(app_data)
        snapshot = app.snapshot()
        member = next(row for row in snapshot['rows'] if not row['candidate']
                      and app.workspace.section(row['symbol'].removesuffix('.US')) is None)
        ticker = member['symbol'].removesuffix('.US')
        ranks = {row['symbol']: {k: v for k, v in row.items() if k.endswith('_rank')} for row in snapshot['rows']}
        assert (await app.list_action({'action': 'lookup', 'ticker': ticker}))['ticker'] == ticker
        result = await app.list_action({'action': 'add', 'ticker': ticker, 'list_name': 'discover'})
        row = next(row for row in result['board'] if row['ticker'] == ticker)
        assert row['status'] == 'discover' and row['pinned'] and not row['candidate']
        assert 'ema10' in row and all(row.get(k) is not None for k in ('rfl1m', 'rfl3m', 'rfl6m'))
        await app.prepare_lists()
        restored = Workspace(root=app_data / 'days')
        assert ticker in derive_day_view(restored.date, candidates(app.snapshot()), set(), restored.data).discover
        assert restored.data['pinned'][0] == ticker
        new_day = inherit_workspace(restored.data, '2026-10-01')
        assert new_day['pinned'][0] == ticker
        assert ranks == {row['symbol']: {k: v for k, v in row.items() if k.endswith('_rank')} for row in app.snapshot()['rows']}
        await app.list_action({'action': 'move', 'target': 'focus', 'ticker': ticker})
        carried = inherit_workspace(app.workspace.data, '2026-10-01')
        assert carried['statuses'][ticker]['status'] == 'focus'
        assert 'manual_discover_date' not in carried['statuses'][ticker]
        assert not brokers
        await app.close()
    asyncio.run(scenario())


def test_mock_scan_stays_offline_and_rejects_live_modes(app_data):
    async def scenario():
        app, brokers = make_app(app_data)
        await app.start_background()
        assert not brokers and app.market is None and app.schwab is None
        row = next(row for row in app.scan_board() if row['status'] == 'discover')
        app.select(row['symbol'], '5m')
        assert set(app.view(row['symbol'], '5m')['charts']) == {'1d'}
        with pytest.raises(ValueError, match='Scan Mock'):
            await app.switch_mode('monitor')
        assert not brokers and app.mode == 'scan'
        await app.close()
    asyncio.run(scenario())

def test_scan_http_ws_historical_readonly_origin_and_refresh(app_data):
    async def scenario():
        app, brokers = make_app(app_data)
        runner = web.AppRunner(create_app(app))
        await runner.setup()
        site = web.TCPSite(runner,'127.0.0.1',0)
        await site.start()
        base = f'http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}'
        try:
            async with ClientSession() as client, client.ws_connect(base + '/v1/stream') as stream:
                initial = await stream.receive_json(timeout=2)
                assert initial['app_mode']=='scan' and initial['mock']
                symbol = initial['board'][0]['symbol']
                await stream.send_json({'type':'select','symbol':symbol,'timeframe':'5m','request_id':3,'mode':'scan'})
                while True:
                    payload = await stream.receive_json(timeout=2)
                    if payload['type']=='view': break
                assert payload['request_id']==3 and 'bars' in payload['charts']['1d']
                response = await client.post(base + '/v1/mode',json={'mode':'monitor'},headers={'Origin':'https://outside.example'})
                assert response.status == 403 and not brokers
                response = await client.post(base + '/v1/scan',json={'date':'2026-09-29'})
                assert response.status == 200 and not (await response.json())['editable']
                response = await client.post(base + '/v1/list',json={'action':'delete','ticker':'PAYS'})
                assert response.status == 400
                response = await client.post(base + '/v1/scan',json={'date':'2026-09-30'})
                assert response.status == 200
                # Refresh preserves permanent pins.
                ticker = app.list_state()['board'][0]['ticker']
                app.workspace.pin_ticker(ticker, True)
                assert ticker in app.workspace.data['pinned']
                response = await client.post(base + '/v1/scan',json={'generate':True})
                assert response.status == 200
                assert (await response.json())['date'] == '2026-09-30'
                assert ticker in app.workspace.data['pinned']
                await stream.send_json({'type':'select','symbol':symbol,'timeframe':'5m','request_id':4,'mode':'monitor'})
                while True:
                    message = await stream.receive_json(timeout=2)
                    if message['type']=='error': break
                assert 'previous mode' in message['error'] and not brokers
        finally:
            await runner.cleanup()
            await app.close()
    asyncio.run(scenario())


def test_preferences_keep_exact_thresholds():
    data = {**json.loads(json.dumps(INITIAL_PREFERENCES)), 'tags': [{'id': 'sample', 'name': 'Sample', 'role': 'label', 'filters': {}}]}
    data['tags'][0]['filters']={'extended_k':{'min':5_123_456.75}, 'ma_arrangement':{'values':['ema10_lead','straddle']}}
    assert validate_preferences(data)['tags'][0]['filters']['extended_k']['min'] == 5_123_456.75


@pytest.mark.parametrize('background', ['transparent', 'frosted'])
def test_preferences_appearance_roundtrip_and_legacy_compatibility(background):
    legacy = {**json.loads(json.dumps(INITIAL_PREFERENCES)), 'tags': [{'id': 'sample', 'name': 'Sample', 'role': 'label', 'filters': {}}]}
    assert 'appearance' not in validate_preferences(legacy)['tags'][0]
    data = {**json.loads(json.dumps(INITIAL_PREFERENCES)), 'tags': [{'id': 'sample', 'name': 'Sample', 'role': 'label', 'filters': {}}]}
    appearance = {'icon': 'surf', 'color': '#2962ff', 'background': background, 'backgroundColor': '#E4B400'}
    data['tags'][0]['appearance'] = appearance
    data['tags'][0]['filters'] = {'extended_k': {'min': 5_123_456.75}}
    saved = json.loads(json.dumps(validate_preferences(data)))
    assert saved['tags'][0]['appearance'] == appearance
    assert saved['tags'][0]['filters'] == {'extended_k': {'min': 5_123_456.75}}
    assert saved['tags'][0]['role'] == 'label'


@pytest.mark.parametrize('invalid', [
    None,
    {'icon': 'surf'},
    {'icon': '<svg/>', 'color': '#2962ff', 'background': 'transparent', 'backgroundColor': '#e4b400'},
    {'icon': 'surf', 'color': '#fff', 'background': 'transparent', 'backgroundColor': '#e4b400'},
    {'icon': 'surf', 'color': '#2962ff', 'background': 'url(image)', 'backgroundColor': '#e4b400'},
    {'icon': 'surf', 'color': '#2962ff', 'background': 'frosted', 'backgroundColor': 42},
    {'icon': 'surf', 'color': '#2962ff', 'background': 'frosted', 'backgroundColor': '#e4b400', 'svg': '<svg/>'},
])
def test_preferences_reject_invalid_appearance(invalid):
    data = {**json.loads(json.dumps(INITIAL_PREFERENCES)), 'tags': [{'id': 'sample', 'name': 'Sample', 'role': 'label', 'filters': {}}]}
    data['tags'][0]['appearance'] = invalid
    with pytest.raises(ValueError, match='appearance'):
        validate_preferences(data)


def test_scan_rejects_forming_day_and_keeps_range_anomalies(app_data):
    cal = TradingCalendar(date(2026, 9, 30))
    path = app_data / 'daily.sqlite3'
    end = cal.session(date(2026, 9, 30))[1]
    with pytest.raises(ValueError, match='completed'):
        build_day(path, '2026-09-30', cal, end - 1)
    stamp = cal.grid(date(2026, 9, 30), '1d')[0][0]
    with sqlite3.connect(path) as db:
        db.execute("UPDATE bars SET high=low*.9 WHERE symbol='NVDA.US' AND ts=?", (stamp,))
        original = db.execute("SELECT open,high,low,close,volume FROM bars WHERE symbol='NVDA.US' AND ts=?", (stamp,)).fetchone()
    log = app_data / 'invalid_ohlc.jsonl'
    build_day(path, '2026-09-30', cal, end, log)
    item = json.loads(log.read_text().splitlines()[-1])
    assert item['symbol'] == 'NVDA.US' and item['start'] == stamp
    assert tuple(item['ohlcv'].values()) == original
    chart, _ = read_daily_chart(path, 'NVDA.US', '2026-09-30', cal)
    assert chart['bars'][-1]['high'] == original[1]


def test_missing_first_scan_is_a_readonly_view_and_failed_preferences_keep_state(app_data):
    async def scenario():
        app, brokers = make_app(app_data, mock=False)
        await app.switch_mode('monitor')
        task, broker = app.market_task, brokers[0]
        (app.workspace.root / app.selected_date / 'scan.json').unlink()
        data = await app.switch_mode('scan')
        assert data['app_mode'] == 'scan' and data['board'] == [] and not data['editable']
        assert app.market_task is task and not task.done() and not broker.closed
        before = json.loads(json.dumps(app.preferences))
        updated = {'activeList': before['activeList']}
        app.preferences_path = app.workspace.path / 'preferences.json'
        with pytest.raises(FileExistsError):
            await app.action('preferences', updated)
        assert app.preferences == before
        await app.close()
        assert brokers[0].closed
    asyncio.run(scenario())


class FakePipeline:
    def __init__(self, root):
        self.root, self.calls, self.closed = root, [], False
        self.release = asyncio.Event()
        stage = {'status': 'ready', 'target': '2026-10-01', 'updated_at': '2026-09-30T22:15:01+00:00', 'error': None}
        self.value = {'target_date': '2026-10-01', 'ready': False, 'running': False,
                      **{name: dict(stage) for name in ('daily', 'splits', 'bars', 'features')}}
        self.value['features'].update(date='2026-09-30', input_revision='old')
        self.value['bars']['input_revision'] = 'old'

    def state(self):
        return self.value

    async def run(self, force=False, on_publish=None, on_daily=None):
        self.calls.append(force)
        self.value['running'] = True
        self.value['features']['status'] = 'running'
        try:
            await self.release.wait()
            snapshot = read_snapshot(self.root / 'days', '2026-09-30')
            snapshot['date'] = '2026-10-01'
            publish_day(self.root / 'days', snapshot)
            self.value['features'].update(status='ready', date='2026-10-01', updated_at='2026-10-01T22:15:02+00:00')
            self.value['ready'] = True
            if on_publish:
                on_publish(snapshot)
            return snapshot
        finally:
            self.value['running'] = False

    async def close(self):
        self.closed = True


@pytest.mark.parametrize('with_pipeline', [False, True])
def test_refresh_skips_completed_scan_and_opens_latest_date(app_data, monkeypatch, with_pipeline):
    async def scenario():
        pipeline = FakePipeline(app_data) if with_pipeline else None
        if pipeline:
            pipeline.value.update(target_date='2026-09-30', ready=True)
            async def ready_run(force=False, on_publish=None, on_daily=None):
                pipeline.calls.append(force)
                assert not force
                return None
            monkeypatch.setattr(pipeline, 'run', ready_run)
        app, brokers = make_app(app_data, mock=not with_pipeline, pipeline=pipeline)
        monkeypatch.setattr('data_service.workbench.build_day', lambda *a, **kw: pytest.fail('Completed scan must not be rebuilt'))
        before = {path: path.stat().st_mtime_ns for path in (app_data / 'days').glob('*/scan.json')}
        await app.action('scan', {'date': '2026-09-29'})
        run_id = app.run_id
        result = await app.action('scan', {'generate': True})
        assert result['date'] == '2026-09-30' and app.run_id != run_id
        await app.action('scan', {'generate': True})
        assert before == {path: path.stat().st_mtime_ns for path in (app_data / 'days').glob('*/scan.json')}
        if pipeline:
            assert pipeline.calls == [False, False]
        with pytest.raises(ValueError, match='scan --date'):
            await app.action('scan', {'date': '2026-09-29', 'generate': True})
        assert not brokers
        await app.close()
    asyncio.run(scenario())


def test_real_scan_keeps_background_market_and_preparation_does_not_lock_modes_or_history(app_data):
    async def scenario():
        pipeline = FakePipeline(app_data)
        app, brokers = make_app(app_data, mock=False, pipeline=pipeline)
        await app.start_background()
        await asyncio.sleep(.05)
        monitor, task = app.market, app.market_task
        assert len(brokers) == 1 and pipeline.calls == [False]
        assert app.list_state()['scan_running'] and app.list_state()['massive']['features']['date'] == '2026-09-30'
        await app.switch_mode('monitor')
        await app.switch_mode('scan')
        assert app.market is monitor and app.market_task is task and not brokers[0].closed
        row = next(row for row in app.scan_board() if row['status'] == 'discover')
        app.select(row['symbol'], '5m')
        assert row['symbol'] not in monitor.symbols  # Scan selection alone never expands subscriptions.
        await app.list_action({'action': 'move', 'target': 'focus', 'ticker': row['ticker']})
        assert row['symbol'] in monitor.symbols and row['symbol'] in brokers[0].allowed
        await app.action('scan', {'date': '2026-09-29'})
        pipeline.release.set()
        await app.pipeline_task
        assert app.mode == 'scan' and app.selected_date == '2026-09-29'
        assert app.workspace.date == '2026-10-01'
        await app.switch_mode('monitor')
        assert app.market is monitor and len(brokers) == 1
        assert monitor.store.path == app_data / 'longbridge' / 'bars.sqlite3'
        await app.close()
        assert pipeline.closed and task.done() and brokers[0].closed
    asyncio.run(scenario())


def test_first_scan_without_snapshot_can_stream_preparation_and_switch_monitor(app_data):
    async def scenario():
        pipeline = FakePipeline(app_data)
        app, brokers = make_app(app_data, mock=False, pipeline=pipeline)
        (app.workspace.root / app.selected_date / 'scan.json').unlink()
        await app.start_background()
        runner = web.AppRunner(create_app(app))
        await runner.setup()
        await (site := web.TCPSite(runner, '127.0.0.1', 0)).start()
        base = f'http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}'
        try:
            async with ClientSession() as client, client.ws_connect(base + '/v1/stream') as stream:
                message = await stream.receive_json(timeout=2)
                assert message['type'] == 'list' and message['board'] == [] and message['scan_running']
                assert message['massive']['features']['date'] == '2026-09-30'
                response = await client.post(base + '/v1/mode', json={'mode': 'monitor'})
                assert response.status == 200 and (await response.json())['app_mode'] == 'monitor'
                assert len(brokers) == 1
        finally:
            await runner.cleanup()
            await app.close()
    asyncio.run(scenario())


def test_mock_and_bounded_background_never_run_massive(app_data):
    async def scenario():
        class ForbiddenPipeline:
            def state(self): raise AssertionError('Pipeline should not be constructed into this session')
            async def run(self, **kwargs): raise AssertionError('Real Massive must stay disabled')
        def forbidden_account():
            raise AssertionError('Real Schwab must stay disabled')
        for options in ({'mock': True}, {'mock': False, 'only': ['NVDA']}):
            brokers = []
            def factory(allowed):
                brokers.append(FakeBroker(allowed, TradingCalendar()))
                return brokers[-1]
            app = Workbench(Workspace(root=app_data / 'days'), app_data, app_data / 'daily.sqlite3', factory,
                            pipeline=ForbiddenPipeline(), schwab_factory=forbidden_account, **options)
            await app.start_background()
            assert app.pipeline is None and app.list_state()['massive'] is None
            assert 'research' not in app.list_state()
            assert app.schwab is None and not app.list_state()['trading_enabled']
            if options['mock']:
                assert not brokers
            else:
                assert brokers[0].allowed == {'NVDA.US'}
            await app.close()
    asyncio.run(scenario())


@pytest.mark.parametrize('role,name', [('extended', 'Extended'), ('under50', 'Under-50')])
def test_local_lists_classify_on_startup_and_keep_hidden_out_of_matching(app_data, role, name):
    async def scenario():
        app, brokers = make_app(app_data, mock=False)
        app.workspace.data['statuses']['AAPL'] = {'status': 'excluded', 'section': 'hidden',
                                                 'excluded_at': app.workspace.date, 'status_at': app.workspace.date}
        app.workspace.data['orders']['excluded'] = ['AAPL']
        negative = {'id': 'negative', 'name': name, 'role': role, 'filters': {'adr20': {'min': 0}}}
        try:
            app.preferences['tags'].append(negative)
            await app.start_background()
            with pytest.raises(ValueError, match='Only list'):
                await app.action('preferences', {**app.preferences, 'tags': []})
            with pytest.raises(ValueError, match='Only list'):
                await app.action('preferences', {'activeList': 'focus', 'sort': 'rfl3m'})
            state = await app.action('preferences', {'activeList': 'focus'})
            assert 'sort' not in state['preferences']
            assert 'filters' not in state['preferences']['tags'][-1]
            assert json.loads(app.preferences_path.read_text())['tags'][-1] == negative
            assert app.market is not None and brokers
            assert app.workspace.data['statuses']['NVDA']['section'] == 'unclassified'
            assert app.workspace.data['statuses']['NVDA']['status'] == 'focus'
            assert app.workspace.data['statuses']['AAPL']['section'] == 'hidden'
            assert app.workspace.data['statuses']['AAPL']['tags'] == []
            assert set(app.market.symbols) == {'.IXIC.US', 'QQQ.US', 'PAYS.US', 'NVDA.US'}
            assert 'NVDA.US' in app.alerts.allowed
            assert all(r['section'] == 'hidden' for r in app.scan_board() if r['status'] == 'excluded')
        finally:
            await app.close()
    asyncio.run(scenario())


def test_shared_actions_keep_primary_section_independent_of_rule_tags(app_data):
    async def scenario():
        app, brokers = make_app(app_data)
        app.preferences['tags'].extend([
            {'id': 'setup', 'name': 'Surf', 'role': 'setup', 'filters': {'below_days': {'max': -1}}},
            {'id': 'ext', 'name': 'Extended', 'role': 'extended', 'filters': {'extended_k': {'min': 10000}}},
        ])
        await app.prepare_lists()
        await app.list_action({'action': 'add', 'ticker': 'TSLA', 'list_name': 'focus', 'section': 'setup'})
        # Existing Discover membership is recomputed on entry; the source/target override is discarded.
        assert app.workspace.data['statuses']['TSLA']['section'] == 'unclassified'
        assert app.workspace.data['orders']['focus'][0] == 'TSLA'
        await app.list_action({'action': 'move', 'ticker': 'TSLA', 'list_name': 'focus', 'section': 'setup', 'index': 0})
        row = next(row for row in app.scan_board() if row['ticker'] == 'TSLA')
        assert row['tags'] == [] and row['section'] == 'setup'
        before = app.workspace.path.read_bytes()
        with pytest.raises(ValueError, match='Unknown list action'):
            await app.list_action({'action': 'tag', 'ticker': 'TSLA', 'tags': ['setup']})
        assert app.workspace.path.read_bytes() == before
        await app.list_action({'action': 'hide', 'ticker': 'TSLA'})
        assert app.workspace.data['statuses']['TSLA']['section'] == 'hidden'
        assert not brokers
    asyncio.run(scenario())


def test_failed_local_list_preparation_preserves_workspace_and_starts_monitor(app_data, monkeypatch):
    async def scenario():
        app, brokers = make_app(app_data, mock=False)
        before = json.loads(json.dumps(app.workspace.data))
        def failed(*args, **kwargs):
            raise ValueError('Incomplete local daily')
        monkeypatch.setattr('data_service.workbench.enrich_snapshot', failed)
        await app.start_background()
        try:
            assert app.workspace.data == before
            assert app.workspace.error == 'Could not refresh List from local Daily'
            assert app.market is not None and len(brokers) == 1
        finally:
            await app.close()
    asyncio.run(scenario())


def test_massive_cli_works_without_workspace_or_longbridge_credentials(tmp_path, monkeypatch, capsys):
    import sys
    from data_service import __main__ as cli
    calls = []
    class ReadyPipeline:
        def __init__(self, paths, **kwargs):
            calls.append(paths.root)
        async def run(self, force=False):
            calls.append(force)
        def state(self):
            return {'ready': True}
        async def close(self):
            calls.append('closed')
    def forbidden(*args, **kwargs):
        raise AssertionError('Massive CLI must not load workspace or construct a broker')
    monkeypatch.setitem(sys.modules, 'data_service.massive.pipeline', SimpleNamespace(MassivePipeline=ReadyPipeline))
    monkeypatch.setattr(cli, 'load_tickers', forbidden)
    monkeypatch.setattr(cli, 'resolve_latest_workspace', forbidden)
    monkeypatch.setattr(cli, 'run', forbidden)
    assert cli.main(['massive', '--runtime', str(tmp_path), '--force']) == 0
    assert calls == [tmp_path, True, 'closed']
    assert json.loads(capsys.readouterr().out) == {'ready': True}


def test_massive_cli_uses_the_same_runtime_lock(tmp_path, monkeypatch):
    import fcntl
    import sys
    from data_service import __main__ as cli
    def forbidden(*args, **kwargs):
        raise AssertionError('A busy runtime must not start another pipeline')
    monkeypatch.setitem(sys.modules, 'data_service.massive.pipeline', SimpleNamespace(MassivePipeline=forbidden))
    with (tmp_path / 'service.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert cli.main(['massive', '--runtime', str(tmp_path)]) == 1


def test_failed_refresh_keeps_manual_list_state(app_data, monkeypatch):
    async def scenario():
        pipeline = FakePipeline(app_data)
        async def failed_run(**kwargs):
            pipeline.value['features'].update(status='error', error='Preparation failed')
        monkeypatch.setattr(pipeline, 'run', failed_run)
        app, brokers = make_app(app_data, mock=False, pipeline=pipeline)
        item = next(iter(app.workspace.data['statuses']))
        app.workspace.pin_ticker(item, True)
        before = app.workspace.path.read_bytes()
        state = await app.action('scan', {'generate': True})
        assert state['massive']['features']['status'] == 'error'
        assert app.workspace.path.read_bytes() == before
        assert not brokers
        await app.close()
    asyncio.run(scenario())


@pytest.mark.parametrize('batch', [False, True])
@pytest.mark.parametrize('source', ['GPT', 'Gemini'])
def test_research_outside_board_to_focus_and_monitor(app_data, batch, source):
    async def scenario():
        # Reuse isolated Daily bars and the fake broker, never production credentials or lists.
        path = app_data / 'days/2026-09-30/scan.json'
        path.write_text(json.dumps({**json.loads(path.read_text()), 'mock': False}))
        app, brokers = make_app(app_data, mock=False)
        symbol = next(row['symbol'] for row in app.snapshot()['rows'] if not row['candidate']
                      and app.workspace.section(row['symbol'].removesuffix('.US')) is None)
        ticker = symbol.removesuffix('.US')
        broker = app.broker_factory({t.symbol for t in app.workspace.tickers()})
        app.market = MarketService(app.workspace.tickers(), app_data, broker, app.calendar)
        app.workspace_changed()
        original = app.list_state()['board']
        before = app.workspace.path.read_bytes()
        allowed = set(broker.allowed)
        assert symbol not in allowed
        from data_service.research_list import target_session
        target = target_session(app.calendar, app.workspace.date)
        run = target + '-0123456789ab'
        folder = app_data / 'scan-v2' / target / run
        folder.mkdir(parents=True)
        (folder / 'daily.md').write_text('unfinished')
        assert app.list_state()['research']['reports'] == []
        rule = dict(field='close', op='>', level='pivot', bars=2)
        plan = dict(symbol=symbol, setup='breakout', thesis='thesis', counterargument='risk', why_now='tight',
                    expires_at=target+'T16:00:00-04:00', key_levels={'pivot': {'price': 10}},
                    confirm_in_order=[rule], cancel_at_open=dict(rule, field='open', bars=1),
                    invalidation=dict(rule, op='<', bars=1))
        report = dict(schema='research/0.5', run_id=run, source=source, snapshot_id='2026-09-30-test',
                      as_of='2026-09-30T16:00:00-04:00', published_at=target+'T08:31:00-04:00',
                      target_session=target, historical_only=False, coverage=dict(complete=True, assessed=1, selected=1),
                      recommendations=[plan])
        (folder / 'research.json').write_text(json.dumps(report))
        state = app.list_state()
        res = state['research']
        assert res['rows'][0]['can_add'] and res['rows'][0]['membership'] is None
        assert state['board'] == original and symbol in app.symbols
        assert 'research' not in app.list_state('monitor')
        chart = await app.api('/v1/chart', {'symbol': [symbol], 'timeframe': ['1d']})
        assert chart['charts']['1d']['bars'] and chart['quote']['latest'] is None
        with pytest.raises(ValueError, match='Scan chart'):
            await app.action('alerts', dict(action='create', mode='scan', symbol=symbol, price=10))
        assert before == app.workspace.path.read_bytes() and broker.allowed == allowed and not broker.calls
        token = dict(source=source, run_id=run, version=res['version'])
        payload = dict(action='add', list_name='focus', ticker=ticker, research=token)
        for bad in [dict(token, version='stale'), dict(token, source='Other'), dict(token, run_id='old')]:
            with pytest.raises(ValueError, match='Research'):
                await app.list_action(dict(payload, research=bad))
        assert before == app.workspace.path.read_bytes()
        saves = []
        def changed():
            saves.append(app.workspace.section(ticker))
            app.workspace_changed()
        app.workspace.on_change = changed
        if batch:
            from data_service.bot_data import workspace_hash
            result = await app.list_action(dict(action='batch', mode='scan', date=app.workspace.date,
                                                expected_hash=workspace_hash(app.workspace), add=[ticker],
                                                research_by_ticker={ticker: token}))
            assert result['added'] == [ticker]
            updated = app.list_state()
        else:
            updated = await app.list_action(payload)
        assert saves == ['focus']
        row = next(r for r in updated['board'] if r['symbol'] == symbol)
        assert row['status'] == 'focus' and 'ema10' in row and not row['pinned']
        assert not updated['research']['rows'][0]['can_add']
        assert updated['focus_sections'] == [dict(name='From ' + source, source=source, tickers=[ticker])]
        assert app.list_state('monitor')['focus_sections'] == updated['focus_sections']
        from data_service.bot_data import focus_list
        assert focus_list(app.workspace)['focus_sections'] == updated['focus_sections']
        if batch:
            assert result['focus_sections'] == updated['focus_sections']
        with pytest.raises(ValueError, match='Research'):
            await app.list_action(dict(payload, research=dict(token, version=updated['research']['version'])))
        assert app.workspace.data['orders']['focus'].count(ticker) == 1
        await app.switch_mode('monitor')
        assert symbol in app.symbols and symbol in broker.candle_allowed
        with pytest.raises(ValueError, match='Research'):
            await app.list_action(payload)
        await app.close()
    asyncio.run(scenario())


def scan_with_intraday(root):
    from data_service import alpaca

    for path in (root / 'days').glob('*/scan.json'):
        snapshot = json.loads(path.read_text())
        path.write_text(json.dumps({**snapshot, 'mock': False}))
    app, _ = make_app(root, mock=False)
    ticker = app.scan_board()[0]['ticker']
    (root / 'massive').mkdir()
    event = dict(id='split', ticker=ticker, adjustment_type='reverse_split',
                 execution_date='2026-09-30', split_from=2, split_to=1)
    (root / 'massive/splits.json').write_text(json.dumps(dict(
        status='OK', start_date='2026-01-01', end_date='2026-10-01', resultsCount=1, results=[event])))
    path = app.scan_history.path
    path.parent.mkdir()
    db = sqlite3.connect(path)
    alpaca.setup(db)
    with db:
        for day in (date(2026, 9, 29), date(2026, 9, 30), date(2026, 10, 1)):
            db.execute('INSERT INTO coverage VALUES (?,?,?,?)', (ticker+'.US', '5m', str(day), 'test'))
            for ts, _ in app.calendar.grid(day, '5m'):
                db.execute('INSERT INTO raw_5m VALUES (?,?,?,?,?,?,?,?,?)',
                           (ticker+'.US', ts, 10, 12, 9, 11, 3, 10, 1))
    db.close()
    return app, ticker+'.US'


async def test_scan_alpaca_history_and_cutoff(app_data):
    app, symbol = scan_with_intraday(app_data)
    try:
        for period, count in [('5m', 156), ('15m', 52), ('30m', 26), ('1h', 14)]:
            view = await app.read_chart({'symbol': [symbol], 'timeframe': [period]})
            assert set(view['charts']) == {'1d', period}
            chart = view['charts'][period]
            assert chart['active'] is None and len(chart['bars']) == count
            assert chart['as_of'] == app.calendar.session(date(2026, 9, 30))[1]
            assert '2/50' in view['status']['warnings'][period]
            assert chart['bars'][0]['open'] == 20 and chart['bars'][-1]['open'] == 10
            assert len(chart['indicators']['sma65']) == max(0, count - 64)
        first, second = chart['bars'][:2]
        assert second['time'] - first['time'] == 1800
        assert first['volume'] == 9 and first['turnover'] == 180  # Round once after aggregating.
        await app.action('scan', {'date': '2026-09-29'})
        view = await app.read_chart({'symbol': [symbol], 'timeframe': ['1h'], 'only': ['1']})
        assert set(view['charts']) == {'1h'}
        assert len(view['charts']['1h']['bars']) == 7
        assert view['charts']['1h']['bars'][0]['open'] == 10
        with pytest.raises(ValueError, match='Invalid Scan'):
            await app.read_chart({'symbol': [symbol], 'timeframe': ['1m']})
    finally:
        await app.close()


async def test_scan_alpaca_stream_and_local_refresh(app_data):
    app, symbol = scan_with_intraday(app_data)
    runner = web.AppRunner(create_app(app))
    await runner.setup()
    site = web.TCPSite(runner, '127.0.0.1', 0)
    await site.start()
    base = f'http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}'
    try:
        async with ClientSession() as client, client.ws_connect(base + '/v1/stream') as stream:
            await stream.send_json(dict(type='select', mode='scan', symbol=symbol,
                                        timeframe='15m', request_id=12, limit=8))
            daily = False
            async with asyncio.timeout(5):
                while True:
                    view = await stream.receive_json()
                    if view.get('request_id') != 12 or view['type'] != 'view':
                        continue
                    daily |= bool(view['charts']['1d'].get('bars'))
                    if '15m' in view['charts']:
                        break
            chart = view['charts']['15m']
            assert daily and len(chart['bars']) == 8 and chart['window']['total'] == 52
            async with client.get(base + '/v1/chart', params=dict(symbol=symbol, timeframe='15m',
                                                                  only=1, limit=8, page=1)) as response:
                previous = (await response.json())['charts']['15m']
                assert previous['revision'] == chart['revision']
                assert previous['bars'][-1]['time'] < chart['bars'][0]['time']
            # A committed session becomes visible during a fill. Changes outside
            # the selected symbol/date window must not invalidate a warm chart.
            versions = app.list_state()['intraday_revisions']
            with sqlite3.connect(app.scan_history.path) as db:
                db.execute("INSERT INTO coverage VALUES (?, '5m', '2025-01-02', 'old')", (symbol,))
                db.execute("INSERT INTO coverage VALUES (?, '1m', '2026-09-28', 'other period')", (symbol,))
                db.commit()
                assert app.list_state()['intraday_revisions'] == versions
                db.execute("INSERT INTO coverage VALUES (?, '5m', '2026-09-28', 'new')", (symbol,))
            updated = app.list_state()['intraday_revisions']
            assert {s for s in updated if updated[s] != versions[s]} == {symbol}
            assert updated[symbol] > chart['revision']
            app.scan_history.splits.unlink()
            view = await app.read_chart({'symbol': [symbol], 'timeframe': ['15m']})
            assert view['charts']['1d']['bars'] and not view['charts']['15m']['bars']
            assert view['charts']['15m']['revision'] > updated[symbol]
            assert '15m' in view['status']['warnings']
    finally:
        await runner.cleanup()
        await app.close()


async def test_scan_prepares_core_then_extra_once_and_retries_failure(app_data, monkeypatch):
    from data_service import alpaca

    app, symbol = scan_with_intraday(app_data)
    pipeline = app.pipeline = FakePipeline(app_data)
    pipeline.value.update(target_date='2026-09-30', ready=True)
    async def ready(**kwargs):
        return None
    pipeline.run = ready
    calls = []
    def ensure(symbols, start, end, tf, **kwargs):
        calls.append(symbols)
        if len(calls) == 1:
            raise ValueError('test failure')
    monkeypatch.setattr(alpaca, 'ROOT', app_data / 'alpaca')
    monkeypatch.setattr(alpaca, 'ensure', ensure)
    try:
        await app.read_chart({'symbol': [symbol], 'timeframe': ['1h']})
        assert not calls
        board = app.scan_board()
        core = {r['symbol'] for r in board if r['status'] == 'focus' or r['candidate']}
        extra = {r['symbol'] for r in board if r['status'] == 'discover'} - core
        await app.start_massive()
        await app.scan_history.task
        assert calls == [core, extra]
        assert app.list_state()['intraday_error']
        assert app.view(symbol, '1h')['charts']['1d']['bars']
        await app.start_massive()
        await app.scan_history.task
        await app.start_massive()
        assert calls == [core, extra] * 2
        assert not app.list_state()['intraday_loading'] and not app.list_state()['intraday_error']
    finally:
        await app.close()


def test_index_is_independent_persistent_and_scan_has_no_future_bars(app_data, monkeypatch):
    from data_service.storage import Bar

    async def scenario():
        path = app_data / 'days/2026-09-30/scan.json'
        path.write_text(json.dumps({**json.loads(path.read_text()), 'mock': False}))
        app, _ = make_app(app_data, mock=False)
        app.start_market()
        try:
            before = app.workspace.path.read_bytes()
            scope = set(app.alerts.allowed)
            ts = [app.calendar.grid(date(2026, 9, d), '1d')[0][0] for d in (29, 30)]
            app.market.store.upsert([Bar('.IXIC.US', '1d', t, 10, 12, 9, 11 + i, 100)
                                     for i, t in enumerate(ts)], app.calendar.bar_end(ts[-1], '1d'))
            app.selected_date = '2026-09-29'
            state = app.list_state()
            assert [r['ticker'] for r in state['index_rows']] == ['IXIC', 'QQQ']
            assert state['index_rows'][0]['close'] == 11
            key = 'index:IXIC'
            ends = [app.calendar.grid(date(2026, 9, d), '5m')[-1][0] for d in (29, 30)]
            app.market.store.upsert([Bar('.IXIC.US', '5m', t, 10, 12, 9, 11, 100) for t in ends],
                                    app.calendar.bar_end(ends[-1], '5m'))
            preview = await app.read_chart({'symbol': [key], 'timeframe': ['5m']})
            assert [b['time'] for b in preview['charts']['5m']['bars']] == ends[:1]
            assert preview['charts']['5m']['active'] is None
            chart = preview['charts']['1d']
            assert [b['time'] for b in chart['bars']] == ts[:1]
            assert all(p['time'] <= ts[0] for series in chart['indicators'].values() for p in series)
            assert chart['active'] is None
            with pytest.raises(ValueError):
                await app.list_action(dict(action='remove', list_name='index', ticker='QQQ'))
            app.selected_date = app.workspace.date
            await app.switch_mode('monitor')
            monkeypatch.setattr(app.market, 'quote_status', lambda: {'quote_warnings': {'.IXIC.US': 'Unavailable'}})
            assert app.list_state()['quote_warnings'] == {'.IXIC.US': 'Unavailable', key: 'Unavailable'}
            app.select(key, '5m')
            view = app.view(key, '5m')
            assert view['symbol'] == key and 'trade_reference' not in view
            assert set(view['charts']) == {'1d', '5m'}
            assert '.IXIC.US' not in app.symbols and '.IXIC.US' in app.market.symbols
            async def change(action, ticker, **extra):
                return await app.list_action(dict(action=action, ticker=ticker, list_name='index', **extra))
            await change('move', 'QQQ', index=0)
            assert app.indices == ['QQQ', 'IXIC']
            await change('remove', 'IXIC')
            with pytest.raises(ValueError, match='outside Index'):
                app.view(key, '5m')
            with pytest.raises(ValueError, match='outside Index'):
                app.select(key, '5m')
            assert key not in app.symbols and '.IXIC.US' not in app.market.symbols
            await change('remove', 'QQQ')
            assert app.list_state()['index_rows'] == []
            assert (await change('lookup', 'IXIC'))['ticker'] == 'IXIC'
            await change('add', 'IXIC')
            await change('add', 'NVDA')
            assert app.market.symbols.count('NVDA.US') == 1
            assert app.workspace.path.read_bytes() == before and app.alerts.allowed == scope
            assert json.loads(app.index_path.read_text()) == ['NVDA', 'IXIC']
        finally:
            await app.close()
        reopened, _ = make_app(app_data, mock=False)
        assert reopened.indices == ['NVDA', 'IXIC']
        await reopened.close()
    asyncio.run(scenario())


def test_leveraged_scan_rows_follow_parent_account_scope_without_mutating_focus(app_data, monkeypatch):
    path = app_data / 'days/2026-09-30/scan.json'
    snapshot = json.loads(path.read_text())
    snapshot['rows'].extend([dict(candidate=True, symbol='TSLL.US', etf=True),
                             dict(candidate=True, symbol='RKLX.US', etf=True),
                             dict(candidate=True, symbol='SOXL.US', etf=True),
                             dict(candidate=True, symbol='SMH.US', etf=True)])
    path.write_text(json.dumps(snapshot))
    app, _ = make_app(app_data)
    try:
        def visible():
            return {r['ticker'] for r in app.list_state()['board']}
        assert {'RKLX', 'SOXL', 'SMH'} <= visible()
        assert 'TSLA' in visible() and 'TSLL' not in visible()
        held = ['RKLB.US', 'SOXX.US']
        monkeypatch.setattr(app, 'holding_symbols', lambda: held)
        assert visible().isdisjoint({'RKLX', 'SOXL'}) and 'SMH' in visible()
        app.workspace.move_member('RKLX', 'focus', candidates(snapshot))
        assert 'RKLX' in visible()
        held.clear()
        assert {'RKLX', 'SOXL'} <= visible()
    finally:
        asyncio.run(app.close())


def test_earnings_warning_stays_in_place_until_keep_or_expiry(app_data, monkeypatch):
    async def scenario():
        app, _ = make_app(app_data)
        ws = app.workspace
        focus, pinned = ws.data['orders']['focus'][:2]
        discover, ordinary = ws.data['orders']['discover'][:2]
        ws.pin_ticker(pinned, True)
        ws.pin_ticker(discover, True)
        order = list(ws.data['orders']['focus'])
        snapshot = deepcopy(app.snapshot())
        targets = {focus, pinned, discover, ordinary}
        rows = {r['symbol'].removesuffix('.US'): r for r in snapshot['rows']}
        for t in targets:
            rows[t]['days_to_earnings'] = 0 if t == focus else 14
        monkeypatch.setattr(app, 'list_snapshot', lambda *args, **kwargs: snapshot)
        try:
            ws.reclassify(snapshot, app.preferences)
            def warnings():
                return {r['ticker']: r['earnings_warning_days'] for r in app.scan_board()
                        if r['ticker'] in targets and 'earnings_warning_days' in r}
            assert warnings() == {focus: 0, pinned: 14, discover: 14}
            assert ws.section(ordinary) == 'excluded'
            with pytest.raises(ValueError, match='Keep'):
                ws.keep_ticker(ordinary)
            for t in (discover, focus):
                await app.list_action({'action': 'keep', 'ticker': t})
            assert warnings() == {pinned: 14}
            assert ws.data['orders']['focus'] == order
            restored = Workspace(ws.path, root=ws.root)
            restored.reclassify(snapshot, app.preferences)
            for t in (discover, focus):
                assert restored.data['statuses'][t]['kept_date'] == ws.date
            ws.reclassify(snapshot, app.preferences, reset=True)
            assert warnings() == {focus: 0, pinned: 14, discover: 14}
            assert ws.data['pinned'][:2] == [discover, pinned]
            rows[focus]['days_to_earnings'] = 15
            ws.pin_ticker(discover, False)
            assert warnings() == {pinned: 14}
            assert ws.section(discover) == 'excluded'
            assert ws.section(focus) == 'focus'
        finally:
            await app.close()
    asyncio.run(scenario())
