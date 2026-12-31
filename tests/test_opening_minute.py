"""Opening-hour Monitor candles, using only a temporary store and a local clock."""
import asyncio
from types import SimpleNamespace

import pytest

from data_service.config import Ticker
from data_service.market import MarketService
from data_service.snapshots import market_snapshot
from test_data_service import at, cal, raw, install_batch


OPEN = at('2026-09-18T09:30')
KEY = ('XYZ.US', '1m')


def tickers(names):
    return [Ticker(name + '.US', name, 'focus') for name in names]


@pytest.mark.asyncio
async def test_all_sixty_boundaries_and_read_only_cutoff(tmp_path, cal):
    now = OPEN - 60
    calls, removed = [], []

    async def candles(symbol, tf, count, **kwargs):
        calls.append(count)
        target = cal.latest_closed(tf, now)
        return [raw(target, volume=50), raw(target+60)] if now >= OPEN else [raw(target-60)]

    async def unsubscribe(*key):
        removed.append(key)

    broker = SimpleNamespace(check=lambda _: None, candles=candles, unsubscribe_candles=unsubscribe)
    market = MarketService(tickers(['XYZ']), tmp_path, broker, cal, lambda: now, intraday=True)
    try:
        market.select(*KEY)
        feed = market.quotes
        assert '1m' in feed.periods
        feed.subscribed.add(KEY[0])
        feed.candle_subscribed.update((KEY[0], tf) for tf in feed.periods)
        await market._execute(KEY)
        assert not market.sync[KEY].refresh  # Sparse previous close does not discard the seed.
        for minute in range(60):
            start = OPEN + minute * 60
            now = start + 59
            assert market.apply_candles(*KEY, [raw(start)])
            if minute == 4:
                assert market_snapshot(market, now)['symbols'][KEY[0]]['active']['1m']['time'] == start
            now += 1
            market.check_windows()
            state = market.sync[KEY]
            assert state.pending and state.due == now + 2
            if minute == 4:
                chart = market.view(*KEY, only=True)['charts']['1m']
                assert chart['bars'][-1]['time'] == start and chart['bars'][-1]['volume'] == 10
            if minute == 59:
                assert market.apply_candles(*KEY, [raw(start, volume=42), raw(now)])
                assert market.charts.closed(*KEY)[1][-1]['volume'] == 42
                assert now not in market.charts.live[KEY]
            now += 2
            await market._execute(KEY)
            market.check_windows()
            assert not state.pending
            if minute == 4:
                assert market.charts.closed(*KEY)[1][-1]['volume'] == 50
        assert calls == [1000] + [5] * 60
        assert '1m' not in feed.periods
        await feed.update_subscriptions()
        assert removed == [KEY]
        assert not market.apply_candles(*KEY, [raw(OPEN + 3600)])
        now += 3600
        market.check_windows()
        assert market.charts.forming(*KEY, now) is None
        assert market.window_ready(*KEY)
        assert len(market.store.bars(*KEY, start=OPEN)) == 60
        market.update_tickers(tickers(['XYZ', 'NEW']))
        assert ('NEW.US', '1m') not in market.sync
    finally:
        market.store.close()
    restarted = MarketService(tickers(['XYZ']), tmp_path, broker, cal, lambda: now, intraday=True)
    try:
        assert KEY not in restarted.sync
        assert restarted.view(*KEY, only=True)['charts']['1m']['bars'][-1]['time'] == OPEN + 3540
    finally:
        restarted.store.close()


@pytest.mark.asyncio
async def test_missing_minute_and_timeout_do_not_promote_or_retry(tmp_path, cal):
    now = OPEN
    calls = []

    async def candles(symbol, tf, count, **kwargs):
        calls.append(count)
        if len(calls) == 3:
            raise TimeoutError('unavailable')
        return [raw(cal.latest_closed(tf, OPEN))]

    market = MarketService(tickers(['XYZ']), tmp_path, SimpleNamespace(candles=candles), cal, lambda: now)
    try:
        await market._execute(KEY)
        for minute in (1, 2):
            now = OPEN + 60 * minute + 2
            market.check_windows()
            await market._execute(KEY)
            now += 10
            market.check_windows()
            state = market.sync[KEY]
            assert state.error and not (state.refresh or state.pending or state.alert)
            assert not market.window_ready(*KEY)
        assert calls == [1000, 5, 5]
        now = OPEN + 3600
        market.recover()
        assert not state.pending
    finally:
        market.store.close()


def test_priority_is_stable_until_next_minute_and_original_periods_win_later(tmp_path, cal):
    now = OPEN + 300
    market = MarketService(tickers('SIPWXH'), tmp_path, object(), cal, lambda: now, intraday=True)
    try:
        market.workspace = SimpleNamespace(data={'pinned': ['W', 'P']})
        market.holdings_symbols = ['H.US']
        market.intraday.values['I.US'] = {'rank': [1]}
        spreads = {'I.US': .2, 'P.US': .5, 'W.US': .51}
        market.spreads = lambda *_: spreads
        keys = [(s, tf) for s in market.symbols for tf in ('1m', '5m')]
        for key in keys:
            state = market.sync[key]
            state.refresh = state.pending = False
            state.target = OPEN
            state.due = 0
        market.check_windows()
        spreads['W.US'] = .1
        market.check_windows()
        order = sorted(keys, key=market.priority)
        assert order[:6] == [(s+'.US', tf) for s in 'SPI' for tf in ('5m', '1m')]
        assert order[-3:] == [(s+'.US', '1m') for s in 'XWH']
        now = OPEN + 1800
        for symbol in market.symbols:
            market.sync[symbol, '5m'].target = now - 600
        market.check_windows()
        assert market.minute_ranks['W.US'][0] == 1
        assert sorted(keys, key=market.priority)[-6:] == [(s+'.US', '1m') for s in 'SWPIXH']
    finally:
        market.store.close()


@pytest.mark.asyncio
async def test_two_accounts_dispatch_independently(tmp_path, cal):
    now = OPEN + 3602
    owners = {name+'.US': {'account': name[0]} for name in ('A1', 'A2', 'B1', 'B2')}
    started = []
    gate = asyncio.Event()

    async def candles(symbol, *args, **kwargs):
        started.append(symbol[0])
        await gate.wait()

    broker = SimpleNamespace(usage=SimpleNamespace(data=owners), candles=candles)
    market = MarketService(tickers(['A1', 'A2', 'B1', 'B2']), tmp_path, broker, cal, lambda: now, intraday=True)
    for (symbol, tf), state in market.sync.items():
        install_batch(market.store, cal, now, symbol, tf, count=1)
        state.refresh = False
    task = asyncio.create_task(market.scheduler())
    try:
        await asyncio.sleep(.05)
        assert started.count('A') == started.count('B') == 5
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        market.store.close()


def test_minute_priority_without_candidate_quotes_and_with_account_overlap(tmp_path, cal):
    market = MarketService(tickers(['PIN', 'BACK']), tmp_path, SimpleNamespace(), cal,
                           lambda: OPEN + 300, intraday=True)
    try:
        market.update_indices(['QQQ.US'])
        market.update_holdings(['ENTRY.US', 'HELD.US', 'BACK.US', 'SOLD.US'])
        market.workspace = SimpleNamespace(data={'pinned': ['PIN']})
        market.intraday.scope(['PIN.US', 'ENTRY.US', 'BACK.US'], ['HELD.US'], ['BACK.US', 'SOLD.US'])
        market.intraday.values['ENTRY.US'] = {'rank': [1]}
        spreads = {'HELD.US': .1}
        market.spreads = lambda now, symbols: {s: spreads[s] for s in symbols if s in spreads}
        ranks = market._minute_ranks(OPEN + 300)
        assert ranks['PIN.US'][0] == 1
        assert ranks['ENTRY.US'][0] == 2
        assert ranks['BACK.US'][0] == ranks['QQQ.US'][0] == 3
        assert ranks['HELD.US'][0] == ranks['SOLD.US'][0] == 6
        spreads['ENTRY.US'] = .1
        assert market._minute_ranks(OPEN + 360)['PIN.US'][0] == 4
    finally:
        market.store.close()


@pytest.mark.asyncio
async def test_premarket_seed_retries_and_warning_is_local_to_minute_chart(tmp_path, cal):
    now = OPEN - 3600
    calls = []

    async def candles(symbol, tf, count, **kwargs):
        calls.append(count)
        if len(calls) == 1:
            raise TimeoutError('unavailable')
        return [raw(cal.latest_closed(tf, now))]

    broker = SimpleNamespace(candles=candles, check=lambda _: None)
    market = MarketService(tickers(['XYZ']), tmp_path, broker, cal, lambda: now)
    try:
        state = market.sync[KEY]
        await market._execute(KEY)
        assert market.view(*KEY, only=True)['status']['warnings'] == {'1m': 'History update failed'}
        assert not market.status(KEY[0], now)['warnings']
        now += 299
        market.check_windows()
        assert not state.pending
        now += 1
        market.check_windows()
        assert state.pending
        await market._execute(KEY)
        assert calls == [1000, 1000] and state.complete
        assert not market.view(*KEY, only=True)['status']['warnings']
    finally:
        market.store.close()
