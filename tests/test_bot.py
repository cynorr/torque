"""Bot checks use temporary stores, fake feeds and the existing isolated Scan fixture."""
import asyncio
from datetime import datetime
import json
import sqlite3
import sys
from types import SimpleNamespace

import pytest
from aiohttp import web

from data_service.bot import request, set_line
from data_service.bot_data import focus_snapshot, spreads, workspace_hash
from data_service.calendar import ET
from data_service.http_api import create_app
from data_service.list_batch import pin_targets
from data_service.snapshots import market_snapshot
from data_service.storage import BAR_SCHEMA, atomic_json
from test_alerts import engine, tick
from test_data_service import at, cal
from test_scan_integration import app_data, make_app, mock_data


def iso(ts):
    return datetime.fromtimestamp(ts, ET).isoformat()


def market(now, ask='100.70'):
    row = dict(bid='100', ask=ask, bid_received_at=iso(now-120), ask_received_at=iso(now))
    return dict(as_of=iso(now), schwab=dict(stream_status='connected', stream_connected_at=iso(now-300),
                                           last_message_at=iso(now), symbols={'A.US': row}))


def test_stream_snapshot_is_detached_and_has_no_rest_fallback():
    q = dict(bid_price=1, ask_price=2, last_price=1.5)
    feed = SimpleNamespace(all_symbols=['X.US'], output=lambda *_: dict(regular=q, latest=q, extended={'pre': q}, error='raw details'))
    data = SimpleNamespace(quotes=feed, symbols=[], intraday=SimpleNamespace(state=lambda: {'symbols': {}}))
    state = SimpleNamespace(stream_status='connected', stream_quotes={'A': {'bid': '1'}}, quotes={'A': {'ask': '2'}})
    stream = SimpleNamespace(connected_at=1, last_message_at=iso(5), active_symbols={'A'})
    schwab = SimpleNamespace(runtime=SimpleNamespace(state=state, stream=stream))
    snapshot = market_snapshot(data, 6, schwab=schwab)
    assert snapshot['schwab']['symbols'] == {'A.US': {'bid': '1'}}
    assert snapshot['symbols']['X.US']['quote']['error'] is True
    assert 'bid_price' not in json.dumps(snapshot) and q['bid_price'] == 1
    state.stream_status = 'disconnected'
    assert not market_snapshot(data, 6, schwab=schwab)['schwab']['symbols']
    assert market_snapshot(data, 6)['schwab']['stream_status'] == 'disabled'


@pytest.mark.parametrize('ask,status', [('100.699','ok'), ('100.700','ok'), ('100.701','wide'),
                                        ('99','invalid'), ('NaN','invalid'), (None,'missing_ask')])
def test_spread(cal, ask, status):
    now = at('2026-10-05T10:00')
    snap = market(now, ask)
    def result(delay):
        return spreads(snap, ['A.US'], cal, now+delay)['A.US']['status']
    assert result(25) == status and result(26) == 'stale_snapshot'
    snap['schwab']['stream_connected_at'] = iso(now-20)
    assert result(0) == 'unconfirmed_bid'
    snap['schwab']['stream_status'] = 'disconnected'
    assert result(0) == 'offline'


def test_sessions_and_targets(cal):
    for when, status in [('09:29','ok'), ('09:31','unconfirmed_bid'), ('12:59','wide'),
                         ('13:01','unconfirmed_bid'), ('13:05','ok')]:
        now = at('2026-12-24T'+when)
        assert spreads(market(now, '102'), ['A.US'], cal, now)['A.US']['status'] == status
    prices = {'C.US': {'status':'ok'}, 'B.US': {'status':'missing_ask'}, 'D.US': {'status':'wide'}}
    pins, skipped = pin_targets(['C','B','D'], ['A','B'], prices)
    assert pins == ['C','B'] and set(skipped) == {'B','D'}
    with pytest.raises(ValueError):
        pin_targets(['B'], ['A','B'], prices)


def test_full_read_with_gaps(tmp_path, cal):
    day = '2026-10-05'
    root = tmp_path
    now = at(day+'T09:42')
    ws = root/'days'/day/'workspace.json'
    atomic_json(ws, {'statuses': {t:{'status':'focus'} for t in 'AB'}})
    atomic_json(root/'snapshots/market.json', market(now))
    account = dict(as_of=iso(now), account_updated_at=iso(now), orders_updated_at=iso(now),
                   rows=[dict(symbol='A.US', kind='holding', orders=[dict(instruction='BUY', status='WORKING', quantity=999)])])
    atomic_json(root/'snapshots/holdings.json', account)
    (root/'longbridge').mkdir()
    with sqlite3.connect(root/'longbridge/bars.sqlite3') as db:
        db.execute(BAR_SCHEMA)
        for ts in [now-420, now-120]:
            db.execute("INSERT INTO bars VALUES ('A.US','5m',?,10,12,9,11,5,20)", (ts,))
    before = ws.read_bytes()
    result = focus_snapshot(root, account=True, calendar=cal, now=now)
    assert list(result['rows']) == ['A.US','B.US']
    a = result['rows']['A.US']
    assert a['missing'] == [now-720] and len(a['bars']) == 1
    assert a['account']['orders'] == [dict(instruction='BUY', order_type=None, status='WORKING')]
    assert result['gaps']['no_plan'] == ['A.US','B.US']
    assert len(result['rows']['B.US']['missing']) == 2
    assert result['account_fresh'] and 'account' not in result['rows']['B.US']
    assert 'known' not in a['account'] and 'account_unknown' not in result['gaps']
    stale = focus_snapshot(root, account=True, calendar=cal, now=now+26)
    assert not stale['account_fresh'] and 'account' not in stale['rows']['A.US']
    for items, valid in [([], True), (None, False), ([{}], False)]:
        atomic_json(root/'snapshots/holdings.json', dict(account, rows=items))
        assert focus_snapshot(root, account=True, calendar=cal, now=now)['account_fresh'] is valid
    (root/'snapshots/holdings.json').write_text('{')
    assert not focus_snapshot(root, account=True, calendar=cal, now=now)['account_fresh']
    assert 'account_fresh' not in focus_snapshot(root, calendar=cal, now=now)
    assert ws.read_bytes() == before and not (root/'alerts').exists()


def test_sold_today_visible_in_detail_only(tmp_path, cal, monkeypatch, capsys):
    from data_service import bot
    now = at('2026-10-05T09:42')
    atomic_json(tmp_path/'days/2026-10-05/workspace.json', {'statuses': {t: {'status':'focus'} for t in 'ABC'}})
    atomic_json(tmp_path/'snapshots/holdings.json', dict(
        as_of=iso(now), account_updated_at=iso(now), orders_updated_at=iso(now),
        rows=[dict(symbol='A.US', kind='sold', sold_today=dict(quantity='1')),
              dict(symbol='B.US', position=dict(quantity='1')),
              dict(symbol='C.US', orders=[dict(status='WORKING')])]))
    monkeypatch.setattr(bot, 'focus_snapshot', lambda *a, **kw: focus_snapshot(*a, **kw, now=now, calendar=cal))
    args = ['bot', 'read', '--runtime', str(tmp_path), '--account']
    monkeypatch.setattr(sys, 'argv', args + ['--detail', 'all'])
    bot.main()
    assert json.loads(capsys.readouterr().out)['rows']['A.US']['account'] == dict(
        position=False, sold=True, kind='sold', orders=[])
    monkeypatch.setattr(sys, 'argv', args)
    bot.main()
    assert set(json.loads(capsys.readouterr().out)['conflicts']) == {'B.US', 'C.US'}


def test_merge_backup_and_races(engine):
    e, clock = engine
    a, b = e.create('NVDA', 10), e.create('NVDA', 12)
    tick(e, 9)
    tick(e, 11)
    with pytest.raises(ValueError, match='changed'):
        e.merge('NVDA', 13, [a,b])
    prior = list(e.alerts.values())
    e.db.execute("CREATE TRIGGER fail BEFORE DELETE ON alerts BEGIN SELECT RAISE(ABORT,'failed'); END")
    with pytest.raises(sqlite3.IntegrityError):
        e.merge('NVDA', 13, prior)
    assert list(e.alerts.values()) == prior
    e.db.execute('DROP TRIGGER fail')
    result = e.merge('NVDA', 12, prior)
    assert result['kept'] == b and result['removed'] == prior[:1]
    assert json.loads((e.backups/result['backup']).read_text()) == prior
    assert len(e.alerts) == 1 and e.state()['unread']
    e.create('NVDA', 12, focus_only=True)
    with pytest.raises(ValueError, match='Mixed'):
        e.merge('NVDA', 12, list(e.alerts.values()))


def test_workbench_batch_and_alerts(app_data, monkeypatch):
    async def scenario():
        path = app_data/'days/2026-09-30/scan.json'
        atomic_json(path, dict(json.loads(path.read_text()), mock=False))
        app, _ = make_app(app_data, mock=False)
        ws = app.workspace
        runner = web.AppRunner(create_app(app))
        await runner.setup()
        site = web.TCPSite(runner, '127.0.0.1', 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        def call(route, payload=None):
            return request(port, route, payload)
        try:
            monkeypatch.setattr('data_service.list_batch.period', lambda *_:'post')
            target = ws.data['orders']['focus'][0]
            incoming = ws.data['orders']['discover'][0]
            original = ws.path.read_bytes()
            params = dict(action='batch', date=ws.date, mode='scan', expected_hash=workspace_hash(ws))
            with pytest.raises(ValueError):
                await app.list_action(dict(params, release=[target], pins=dict(operation='replace', tickers=[target])))
            assert ws.path.read_bytes() == original
            payload = dict(params, add=[incoming], pins=dict(operation='replace', tickers=[incoming, target]))
            async def cli(*argv, payload=None):
                proc = await asyncio.create_subprocess_exec(
                    sys.executable, '-m', 'data_service.bot', *argv, stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
                stdout, stderr = await proc.communicate(json.dumps(payload).encode())
                assert proc.returncode == 0, stderr
                return json.loads(stdout)
            inputs = await cli('read', '--runtime', str(app_data))
            assert inputs['expected_hash'] == params['expected_hash']
            result = await cli('apply', '--port', str(port), 'list', payload=payload)
            assert result['pinned'] == [incoming, target] and result['added'] == [incoming]
            assert 'board' not in result
            listing = await cli('read', '--list-only', '--runtime', str(app_data))
            assert set(listing) == {'date', 'expected_hash', 'focus', 'focus_sections', 'pinned'}
            assert incoming in listing['focus'] and listing['expected_hash'] == result['expected_hash']
            batches = [dict(name='Review 1', tickers=[incoming]), dict(name='Review 2', tickers=[target])]
            result = await cli('apply', '--port', str(port), 'list', payload=dict(
                date=listing['date'], expected_hash=listing['expected_hash'], sections=batches))
            assert result['focus_sections'] == app.list_state()['focus_sections'] == batches
            assert result['pinned'] == listing['pinned']
            with pytest.raises(ValueError, match='changed'):
                await app.list_action(payload)
            result = await app.list_action(dict(params, expected_hash=result['expected_hash'], release=[incoming]))
            assert result['pinned'] == [target] and ws.section(incoming) != 'focus'
            assert result['focus_sections'] == batches[1:]
            result = await cli('apply', '--port', str(port), 'list', payload=dict(
                date=ws.date, expected_hash=result['expected_hash'], sections=[dict(name='Review 2', tickers=[])]))
            assert result['focus_sections'] == [] and result['pinned'] == [target]
            symbol = target+'.US'
            def write():
                return set_line(call, 'scan', symbol, '12', single=True, reactivate=False, focus_only=None)
            receipt = await cli('apply', '--port', str(port), 'alert', target+'=12')
            assert receipt['results'][symbol]['action'] == 'create'
            assert (await asyncio.to_thread(write))['action'] == 'unchanged'
            app.alerts.create(symbol, 15, focus_only=True)
            result = await asyncio.to_thread(write)
            assert result['action'] == 'merge' and result['kept']['focus_only'] and len(result['removed']) == 1
            with pytest.raises(ValueError, match='mode'):
                await app.action('alerts', dict(action='merge', mode='monitor', symbol=symbol, expected=[]))
        finally:
            await runner.cleanup()
            await app.close()
    asyncio.run(scenario())


def test_regular_batch_gates_and_concurrent_edit(app_data, monkeypatch):
    path = app_data/'days/2026-09-30/scan.json'
    atomic_json(path, dict(json.loads(path.read_text()), mock=False))
    app, _ = make_app(app_data, mock=False)
    ws = app.workspace
    now = at('2026-09-30T10:30')
    monkeypatch.setattr('data_service.list_batch.time', SimpleNamespace(time=lambda: now))
    snapshot = app_data/'snapshots/market.json'
    a, b = ws.data['orders']['focus'][:2]
    c = 'TESTC'
    ws.add_ticker(c)
    other = ws.data['orders']['discover'][0]
    for ticker in (other, a, b):
        ws.pin_ticker(ticker, True)

    def edit(op, items):
        return asyncio.run(app.list_action(dict(action='batch', mode='scan', date=ws.date,
                                                expected_hash=workspace_hash(ws),
                                                pins=dict(operation=op, tickers=items))))

    def publish(ask):
        value = market(now, ask)
        value['instance_id'] = app.instance_id
        quotes = value['schwab']['symbols']
        quotes[c+'.US'] = quotes.pop('A.US')
        atomic_json(snapshot, value)

    try:
        before = ws.path.read_bytes()
        with pytest.raises(ValueError, match='snapshot'):
            edit('replace', [c,b])
        publish(None)
        with pytest.raises(ValueError, match='verified'):
            edit('replace', [c,b])
        publish('100.701')
        with pytest.raises(ValueError, match='excluded'):
            edit('replace', [c])
        assert ws.path.read_bytes() == before
        publish('100.7')
        with monkeypatch.context() as mp:
            def fail(*args):
                raise OSError('failed')
            mp.setattr('data_service.list_batch.atomic_json', fail)
            with pytest.raises(OSError):
                edit('replace', [c,b])
        assert ws.path.read_bytes() == before and c not in ws.data['pinned']
        result = edit('replace', [c,b])
        assert result['pinned'] == [c,b] and b in result['skipped']
        assert not edit('clear', [])['pinned'] and ws.data['pinned'] == [other]
        external = json.loads(ws.path.read_text())
        external['pinned'].append(a)
        atomic_json(ws.path, external)
        with pytest.raises(ValueError, match='changed'):
            edit('clear', [])
        assert json.loads(ws.path.read_text()) == external
    finally:
        asyncio.run(app.close())


def test_manual_focus_sections(app_data):
    from data_service.workspace import Workspace, reset_daily_workspace

    async def scenario():
        path = app_data/'days/2026-09-30/scan.json'
        atomic_json(path, dict(json.loads(path.read_text()), mock=False))
        app, _ = make_app(app_data, mock=False)
        ws = app.workspace
        batches = ['ATEX PI ANF GPGI ORKA ERAS NUVB BHC RYTM FFIV ZS',
                   'PANW NET S VRDN BRBR ENOV TRUP PRCT LQDA RSKD',
                   'RDWR TRAX NAVN SILC KNSA RHLD SEPN']
        groups = [dict(name=f'Review {i}', tickers=b.split()) for i, b in enumerate(batches, 1)]
        members = ' '.join(batches).split()

        async def apply(**changes):
            return await app.list_action(dict(action='batch', date=ws.date, mode='scan',
                                              expected_hash=workspace_hash(ws), **changes))
        try:
            for ticker in members:
                ws.add_ticker(ticker)
            ws.pin_ticker('PANW', True)
            before = json.loads(ws.path.read_text())
            from unittest.mock import patch
            with patch.object(ws, 'on_change') as refresh:
                receipt = await apply(sections=groups)
                refresh.assert_not_called()
            assert receipt['focus_sections'] == groups
            assert json.loads(ws.path.read_text()) == dict(before, focus_sections=groups)
            assert Workspace(ws.path).data['focus_sections'] == groups
            assert app.list_state('monitor')['focus_sections'] == app.list_state('scan')['focus_sections'] == groups
            app.selected_date = '2026-09-29'
            assert not app.list_state('scan')['focus_sections']
            app.selected_date = ws.date
            assert focus_snapshot(app_data)['focus_sections'] == groups
            assert 'focus_sections' not in reset_daily_workspace(ws.data, ws.date)
            saved = ws.path.read_bytes()
            for invalid in [dict(name='Review 4', tickers=['PI']), dict(name='Review 5', tickers=['UNKNOWN']),
                            dict(name='复核', tickers=['NET']),
                            dict(name='Pinned', tickers=['NET']), dict(name='Index', tickers=['NET']),
                            dict(name='review 1', tickers=['NET'])]:
                with pytest.raises(ValueError):
                    await apply(sections=[groups[0], invalid])
                assert ws.path.read_bytes() == saved
            changes = [dict(name='Review 1', tickers=[]), dict(name='Check', tickers=['NET'])]
            state = await apply(sections=changes)
            assert state['focus_sections'][0]['tickers'] == ['PANW'] + batches[1].split()[2:]
            assert state['focus_sections'][-1] == changes[-1]
            assert ws.section('PI') == 'focus'
            with pytest.raises(ValueError, match='changed'):
                await app.list_action(dict(action='batch', date=ws.date, mode='scan',
                                           expected_hash=receipt['expected_hash'], sections=groups))
            many = [dict(name=t, tickers=[t]) for t in members]
            assert (await apply(sections=many))['focus_sections'] == many
            assert (await apply(release=['ATEX']))['focus_sections'] == many[1:]
        finally:
            await app.close()
    asyncio.run(scenario())


@pytest.mark.parametrize('change', [{}, {'generation': 3}, {'id': 'other'}, {'focus_only': False}])
def test_immediate_trigger_checks_saved_line(change):
    old = dict(symbol='A.US', id='line', price_cents=900, state='triggered', generation=1, focus_only=True)
    saved = dict(old, state='active', generation=2, price_cents=1000)
    calls = []
    def call(path, payload=None):
        calls.append(payload)
        row = old if len(calls) == 1 else saved if payload else dict(saved, state='triggered', **change)
        return {'alerts': [row]}
    def write():
        return set_line(call, 'scan', 'A.US', '10', single=True, reactivate=True, focus_only=None)
    if change:
        with pytest.raises(ValueError, match='Post-write'):
            write()
    else:
        assert write()['kept']['state'] == 'triggered'
    assert len(calls) == 3 and calls[1]['action'] == 'rearm'
