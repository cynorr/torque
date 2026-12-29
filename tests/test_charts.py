import asyncio
import json
import time
from datetime import datetime
from types import SimpleNamespace

import pytest
from aiohttp import ClientSession, web

from data_service.chart_cache import ChartCache
from data_service.config import Ticker
from data_service.longbridge.history import BarDownloader
from data_service.http_api import create_app
from data_service.indicators import series, preview, daily_summary
from data_service.market import MarketService
from data_service.storage import BarStore, Bar, bar_row
from data_service.longbridge.client import RateLimiter
from test_data_service import cal, store, at, bar, raw


def test_live_ema_uses_closed_anchor_and_sma_requires_50():
    rows = [{'time': i, 'close': float(i)} for i in range(1, 50)]
    base = series(rows)
    assert base['series']['sma50'] == []
    active = {'time': 50, 'close': 50}
    first = preview(base, active)
    for _ in range(100):
        assert preview(base, active) == first
    assert first['sma50']['value'] == 25.5
    assert first['ema10']['value'] == pytest.approx(series(rows + [active])['ema'][10])
    assert len(series(rows)['series']['ema10']) == 40


def test_turnover_and_indicator_invalidation(tmp_path, cal):
    store = BarStore(tmp_path / 'bars.sqlite3', cal, {'PAYS.US'})
    try:
        now = at('2026-09-18T12:00')
        days = cal.completed_days(now, 20)
        rows = [Bar('PAYS.US', '1d', cal.grid(d, '1d')[0][0], 10, 12, 8, 11, 100, 1234) for d in days]
        store.upsert(rows, now)
        cache = ChartCache(store, cal)
        assert cache.summary('PAYS.US', now)['mdv20'] == 1234
        assert cache.summary('PAYS.US', now)['adr20'] == 50
        before = cache.closed('PAYS.US', '1d')[2]['ema'][10]
        old = rows[-1]
        store.upsert([Bar(old.symbol, old.timeframe, old.ts, 10, 21, 8, 20, 100, None)], now)
        assert cache.closed('PAYS.US', '1d')[2]['ema'][10] != before
        assert cache.summary('PAYS.US', now)['mdv20'] is None
    finally:
        store.close()


def test_summary_uses_recent_twenty_records_for_sparse_history(store, cal):
    now = at('2026-09-18T12:00')
    days = cal.completed_days(now, 21)
    rows = [bar(cal.grid(d, '1d')[0][0], '1d') for d in days if d != days[-3]]
    assert daily_summary(rows, cal, now)['samples'] == 20


def test_sdk_rollover_and_history_overlay_share_one_revisioned_view(store, cal):
    start = at('2026-09-18T09:30')
    now = [start + 299]
    cache = ChartCache(store, cal, clock=lambda: now[0])
    first = bar_row(bar(start))
    cache.apply_candles('PAYS.US', '5m', [first], replace=True)
    before = cache.chart('PAYS.US', '5m', now[0])
    assert before['active']['volume'] == first['volume'] and not before['bars']
    now[0] = start + 300
    rolled = cache.chart('PAYS.US', '5m', now[0], before['revision'])
    assert rolled['bars'][0]['time'] == start and rolled['active'] is None
    cache.apply_candle('PAYS.US', '5m', {**first, 'time': start + 300, 'volume': 3})
    assert cache.chart('PAYS.US', '5m', now[0])['active']['volume'] == 3
    corrected = Bar('PAYS.US', '5m', start, 10, 12, 9, 11, 500)
    store.upsert([corrected], now[0])
    official = cache.chart('PAYS.US', '5m', now[0], rolled['revision'])
    assert official['bars'][0]['volume'] == 500
    cache.apply_candle('PAYS.US', '5m', {**first, 'volume': 1})
    late = cache.chart('PAYS.US', '5m', now[0], official['revision'])
    assert late['revision'] == official['revision'] and 'bars' not in late
    cache.remove('PAYS.US')
    readded = cache.chart('PAYS.US', '5m', now[0], official['revision'])
    assert readded['revision'] > official['revision'] and readded['bars'] == official['bars']
    assert cache.closed('PAYS.US', '5m')[1][0]['volume'] == 500


def test_clock_hour_displays_open_updates_and_uses_corrected_halves(store, cal):
    symbol = 'PAYS.US'
    opened = at('2026-09-18T09:30')
    hour = at('2026-09-18T10:00')
    half = at('2026-09-18T10:30')
    now = [opened + 1]
    cache = ChartCache(store, cal, clock=lambda: now[0])
    first = bar_row(Bar(symbol, '30m', opened, 11, 13, 10, 12, 30, 300))
    cache.apply_candle(symbol, '30m', first)
    assert cache.forming(symbol, '1h', now[0]) == {**first, 'provisional': True}

    now[0] = hour
    assert [row['time'] for row in cache.closed(symbol, '1h')[1]] == [opened]
    first_half = Bar(symbol, '30m', hour, 12, 14, 11, 13, 40, 400)
    second_half = Bar(symbol, '30m', half, 13, 16, 12, 15, 50, 500)
    cache.apply_candle(symbol, '30m', bar_row(first_half))
    now[0] = half
    assert cache.forming(symbol, '1h', now[0])['volume'] == 40
    cache.apply_candle(symbol, '30m', bar_row(second_half))
    assert cache.forming(symbol, '1h', now[0]) == {
        'time': hour, 'open': 12, 'high': 16, 'low': 11, 'close': 15,
        'volume': 90, 'turnover': 900, 'provisional': True,
    }
    cache.apply_candle(symbol, '30m', {**bar_row(second_half), 'volume': 55})
    assert cache.forming(symbol, '1h', now[0])['volume'] == 95

    now[0] = half + 30 * 60
    revision, rows, *_ = cache.closed(symbol, '1h')
    assert rows[-1]['volume'] == 95 and not cache.forming(symbol, '1h', now[0])
    corrected = Bar(symbol, '30m', hour, 12, 14, 11, 13, 43, None)
    store.upsert([corrected], now[0])
    view = cache.chart(symbol, '1h', now[0], revision)
    assert view['revision'] > revision
    assert view['bars'][-1]['volume'] == 98 and view['bars'][-1]['turnover'] is None

    # A second half alone cannot represent the hour's open, high, low or volume.
    incomplete = ChartCache(store, cal, clock=lambda: now[0])
    later = at('2026-09-18T11:30')
    now[0] = later
    incomplete.apply_candle(symbol, '30m', {**bar_row(second_half), 'time': later})
    assert incomplete.forming(symbol, '1h', now[0]) is None
    now[0] = later + 30 * 60
    assert not incomplete.closed(symbol, '1h')[1]


def test_window_can_grow_past_initial_query_count(store, cal):
    now = at('2026-09-18T12:00')
    timestamps = [start for day in cal.completed_days(now, 20) for start, _ in cal.grid(day, '5m')][-1001:]
    store.upsert([bar(ts) for ts in timestamps[:1000]], now, replace=True)
    store.upsert([bar(timestamps[-1])], now)
    cache = ChartCache(store, cal, clock=lambda: now)
    assert len(cache.closed('PAYS.US', '5m')[1]) == 1001


def test_bad_turnover_falls_back_without_rejecting_valid_ohlc(store, cal):
    ts = at('2026-09-18T09:30')
    class Fake:
        async def candles(self, *args, **kwargs):
            return [SimpleNamespace(**vars(raw(ts)), turnover=float('nan'))]
    batch = asyncio.run(BarDownloader(Fake(), store, cal, clock=lambda: ts + 300).fetch('PAYS.US', '5m'))
    assert batch['returned_count'] == 1
    assert store.bars('PAYS.US', '5m')[0].turnover is None


def test_global_limiter_rolling_window():
    async def scenario():
        limiter = RateLimiter(limit=3, window=0.03)
        times = []
        async def call():
            await limiter.wait()
            times.append(time.monotonic())
        await asyncio.gather(*(call() for _ in range(9)))
        assert times[3] - times[0] >= 0.029
        assert times[6] - times[3] >= 0.029
    asyncio.run(scenario())


def test_http_ws_snapshot_switch_origin_and_reconnect(tmp_path, cal):
    service = MarketService([Ticker('PAYS.US','PAYS','focus'), Ticker('BLSH.US','BLSH','wait')], tmp_path, calendar=cal)
    async def receive_view(ws):
        while True:
            message = await ws.receive_json(timeout=2)
            if message['type'] == 'view':
                return message

    async def scenario():
        runner = web.AppRunner(create_app(service))
        await runner.setup()
        site = web.TCPSite(runner, '127.0.0.1', 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        base = f'http://127.0.0.1:{port}'
        try:
            async with ClientSession() as client:
                async with client.get(base + '/') as response:
                    assert response.status == 200 and '<title>Torque</title>' in await response.text()
                async with client.get(base + '/v1/chart?symbol=NO.US') as response:
                    assert response.status == 400
                async with client.get(base + '/v1/chart?symbol=PAYS.US&timeframe=5m') as response:
                    payload = await response.json()
                    assert 'indicators' in payload['charts']['1d']
                async with client.get(base + '/v1/stream', headers={'Origin':'https://untrusted.example'}) as response:
                    assert response.status == 403
                async with client.ws_connect(base + '/v1/stream') as ws:
                    initial = await receive_view(ws)
                    assert 'bars' in initial['charts']['5m']
                    await ws.send_json({'type':'select','symbol':'BLSH.US','timeframe':'1h','request_id':12})
                    while True:
                        message = await receive_view(ws)
                        if message['request_id'] == 12:
                            break
                    assert message['symbol'] == 'BLSH.US' and 'bars' in message['charts']['1h']
                    message = await receive_view(ws)
                    assert 'bars' not in message['charts']['1h']
                async with client.ws_connect(base + '/v1/stream') as ws:
                    message = await receive_view(ws)
                    assert 'bars' in message['charts']['1h']
        finally:
            await runner.cleanup()
    try:
        asyncio.run(scenario())
    finally:
        service.store.close()


def test_snapshot_restores_extended_sessions_without_fake_pushes(cal):
    from data_service.longbridge.realtime import RealtimeFeed
    now = int(time.time()) - 3
    class Fake:
        async def snapshot(self, ctx, symbols):
            return [SimpleNamespace(symbol='PAYS.US', timestamp=datetime.fromtimestamp(now),
                     last_done=11, volume=100,
                     post_market_quote=SimpleNamespace(timestamp=datetime.fromtimestamp(now+1), last_done=12, volume=7),
                     pre_market_quote=None)]
    q = RealtimeFeed(Fake(), ['PAYS.US'], cal)
    asyncio.run(q._snapshot(None, ['PAYS.US']))
    assert q.values['PAYS.US']['Post']['last_price'] == 12
    assert q.values['PAYS.US']['Intraday']['cumulative_volume'] == 100
    assert q.push_count == 0


def test_broker_request_budget_shared_by_all_callers():
    from data_service.longbridge.client import LongbridgeClient
    async def scenario():
        broker = object.__new__(LongbridgeClient)
        broker.timeout, broker.secrets = 1, ()
        broker.primary = SimpleNamespace(limiter=RateLimiter(10, 0.04), inflight=asyncio.Semaphore(5))
        active = maximum = 0
        started = []
        async def method():
            nonlocal active, maximum
            active += 1
            maximum = max(maximum, active)
            started.append(time.monotonic())
            await asyncio.sleep(0.005)
            active -= 1
        await asyncio.gather(*(broker.call(method) for _ in range(25)))
        assert maximum == 5
        assert all(started[i + 10] - started[i] >= 0.039 for i in range(15))
    asyncio.run(scenario())


def test_market_index_uses_explicit_shares_volume_mode_without_affecting_equities(tmp_path, cal):
    store = BarStore(tmp_path / 'bars.sqlite3', cal, {'.IXIC.US', 'QQQ.US'})
    try:
        now = at('2026-09-18T12:00')
        days = cal.completed_days(now, 6)
        ixic_daily = [Bar('.IXIC.US', '1d', cal.grid(d, '1d')[0][0], 20000, 20100, 19900, 20050, 1000 * (i + 1), 999999.0)
                      for i, d in enumerate(days)]
        ixic_5m = [Bar('.IXIC.US', '5m', cal.grid(d, '5m')[0][0], 20000, 20020, 19990, 20010, 100 * (i + 1), 0.0)
                   for i, d in enumerate(days)]
        qqq_5m = [Bar('QQQ.US', '5m', cal.grid(d, '5m')[0][0], 500, 501, 499, 500.5, 500, None)
                  for d in days]
        store.upsert(ixic_daily + ixic_5m + qqq_5m, now)
        cache = ChartCache(store, cal, clock=lambda: now)

        daily_chart = cache.chart('.IXIC.US', '1d', now)
        assert daily_chart['volume_mode'] == 'shares'
        assert daily_chart['bars'][-1]['turnover_comparison'] == {'average': 3000.0, 'samples': 5, 'percent': 200.0}

        intra_chart = cache.chart('.IXIC.US', '5m', now)
        assert intra_chart['volume_mode'] == 'shares'
        assert intra_chart['bars'][-1]['turnover_comparison'] == {'average': 300.0, 'samples': 5, 'percent': 200.0}

        # Equities/ETFs never fall back to share volume when turnover is missing.
        qqq_chart = cache.chart('QQQ.US', '5m', now)
        assert 'volume_mode' not in qqq_chart
        assert qqq_chart['bars'][-1]['turnover_comparison'] == {'average': None, 'samples': 0, 'percent': None}
    finally:
        store.close()
