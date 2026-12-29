import asyncio
from contextlib import asynccontextmanager, closing
from datetime import date, datetime, timezone
import json
import sqlite3

import pytest

from data_service import alpaca
from data_service.calendar import INTRADAY, PHASES, TradingCalendar
from data_service.storage import connect_readonly

WED, FRI = date(2025, 11, 26), date(2025, 11, 28)


def item(ts):
    return dict(t=datetime.fromtimestamp(ts, timezone.utc).isoformat(),
                o=10, h=12, l=9, c=11, v=99, vw=10.25, n=7)


@pytest.fixture
def store(tmp_path, monkeypatch):
    calls = []
    pages = []

    @asynccontextmanager
    async def client():
        async def fetch(params):
            calls.append(params.copy())
            page = pages.pop(0)
            if isinstance(page, Exception):
                raise page
            return page
        yield fetch

    monkeypatch.setattr(alpaca, 'ROOT', tmp_path / 'alpaca')
    monkeypatch.setattr(alpaca, 'sip_client', client)
    return alpaca.ROOT / 'bars.sqlite3', pages, calls


def write_splits(tmp_path, *events):
    rows = [dict(id=str(i), ticker='A', execution_date=str(day), adjustment_type=kind,
                 split_from=old, split_to=new) for i, (day, kind, old, new) in enumerate(events)]
    folder = tmp_path / 'massive'
    folder.mkdir()
    (folder / 'splits.json').write_text(json.dumps(dict(status='OK', start_date=str(WED),
        end_date='2025-12-01', resultsCount=len(rows), results=rows)))


@pytest.mark.parametrize('tf,kind,old,new,volume', [
    ('5m', 'forward_split', 1, 10, 990),
    ('1m', 'reverse_split', 2, 1, 50),
])
def test_adjusted_read_basis_and_raw_preservation(store, tmp_path, tf, kind, old, new, volume):
    path, pages, calls = store
    cal = TradingCalendar()
    pages.append({'bars': {'A': [item(cal.session(WED)[0]), dict(item(cal.session(FRI)[0]), vw=None)]}})
    alpaca.ensure(['A'], WED, FRI, tf)
    write_splits(tmp_path, (FRI, kind, old, new), ('2025-12-01', 'stock_dividend', 10, 11))
    result = alpaca.read_adjusted('A', WED, FRI, tf)
    factor = old / new
    assert result['factors'] == {str(WED): factor, str(FRI): 1}
    before, after = result['bars']
    assert before['open'] == 10 * factor and before['vwap'] == 10.25 * factor
    assert before['volume'] == volume and before['trades'] == 7
    assert before['turnover'] == pytest.approx(10.25 * 99)
    assert after['open'] == 10 and after['volume'] == 99
    assert after['turnover'] is after['vwap'] is None
    assert alpaca.read_adjusted('A.US', WED, WED, tf)['bars'][0]['open'] == 10
    assert alpaca.read_adjusted('A', WED, WED, tf, basis=FRI)['bars'] == [before]
    with closing(connect_readonly(path)) as db:
        assert db.execute(f'SELECT sum(volume) FROM raw_{tf}').fetchone()[0] == 198
    assert len(calls) == 1


def test_adjusted_read_coverage_and_same_day_events(store, tmp_path):
    _, pages, _ = store
    with pytest.raises(ValueError, match='split coverage'):
        alpaca.read_adjusted('A', WED, FRI, '5m')
    write_splits(tmp_path, (FRI, 'stock_dividend', 10, 11), (FRI, 'forward_split', 1, 2))
    with pytest.raises(ValueError, match='split coverage'):
        alpaca.read_adjusted('A', WED, FRI, '5m', basis=date(2025, 12, 2))
    with pytest.raises(ValueError, match='basis'):
        alpaca.read_adjusted('A', WED, FRI, '5m', basis=WED)
    pages.append({'bars': {}})
    alpaca.ensure(['A'], WED, WED, '5m')
    result = alpaca.read_adjusted('A', WED, FRI, '5m')
    assert result['bars'] == [] and result['missing'] == [str(FRI)] and result['empty'] == [str(WED)]
    assert result['factors'][str(WED)] == pytest.approx(5 / 11)


def test_raw_regular_and_independent_coverage(store):
    path, pages, calls = store
    cal = TradingCalendar()
    start, close = cal.session(WED)
    opened, end = cal.session(FRI)
    pages.extend([{'bars': {'A': [item(start), item(close), item(opened - 300)]}, 'next_page_token': 'p'},
                  {'bars': {'B': [item(end - 300)]}}])
    report = alpaca.ensure(['B.US', 'a', 'A'], WED, FRI, '5m')
    assert report['bars'] == 2 and report['pages'] == 2
    assert report['empty'] == [('A.US', str(FRI)), ('B.US', str(WED))]
    assert calls[0] == dict(symbols='A,B', start='2025-11-26T14:30:00+00:00',
                            end='2025-11-28T17:59:59+00:00', timeframe='5Min', sort='asc',
                            limit=10000, feed='sip', adjustment='raw', asof='-')
    assert calls[1]['page_token'] == 'p'
    assert alpaca.ensure(['A', 'B'], WED, FRI, '5m')['cached'] == 4
    pages.append({'bars': {'A': [item(start + 60)]}})
    alpaca.ensure(['A'], WED, WED, '1m')
    assert calls[-1]['timeframe'] == '1Min' and len(calls) == 3
    assert '1m' not in PHASES and '1m' not in INTRADAY
    with closing(connect_readonly(path)) as db:
        assert db.execute('SELECT count(*) FROM coverage').fetchone()[0] == 5
        row = db.execute('SELECT volume,vwap,trades FROM raw_5m WHERE symbol=?', ('A.US',)).fetchone()
        assert tuple(row) == (99, 10.25, 7)
        assert db.execute('SELECT ts FROM raw_1m').fetchone()[0] == start + 60


def test_failed_page_restarts_only_uncommitted_batch(store):
    path, pages, calls = store
    start = date(2025, 11, 25)
    ts = TradingCalendar().session(FRI)[0]
    pages.extend([{'bars': {}}, {'bars': {}}, {'bars': {'A': [item(ts)]}, 'next_page_token': 'p'},
                  ValueError('HTTP 429')])
    alpaca.ensure(['A'], WED, WED, '5m')
    with pytest.raises(ValueError, match='429.*1 symbol-days remaining'):
        alpaca.ensure(['A'], start, FRI, '5m')
    with closing(connect_readonly(path)) as db:
        assert db.execute('SELECT count(*) FROM coverage').fetchone()[0] == 2
        assert db.execute('SELECT count(*) FROM raw_5m').fetchone()[0] == 0
    pages.append({'bars': {'A': [item(ts)]}})
    report = alpaca.ensure(['A'], start, FRI, '5m')
    assert calls[-1] == calls[2]
    assert report['cached'] == 2 and report['bars'] == 1 and report['remaining'] == 0


def test_batch_bounds():
    calendar = TradingCalendar()
    days = calendar.days(date(2024, 1, 2), date(2025, 12, 31))[:500]
    with closing(sqlite3.connect(':memory:')) as db:
        alpaca.setup(db)
        batches = list(alpaca.missing_batches(db, ['A'], days, '5m', calendar))
        assert [len(d) for _, d in batches] == [52] * 9 + [32]
        assert len(list(alpaca.missing_batches(db, ['A'], days[:30], '1m', calendar))) == 3
        for tf, day, capacity in [('5m', WED, 128), ('1m', WED, 25), ('5m', FRI, 238), ('1m', FRI, 47)]:
            groups = alpaca.missing_batches(db, range(capacity + 1), [day], tf, calendar)
            assert [len(g) for g, _ in groups] == [capacity, 1]
        assert len(list(alpaca.missing_batches(db, range(128), days[:50], '5m', calendar))) == 50


def test_failed_coverage_commit_rolls_back_raw(store):
    path, pages, _ = store
    path.parent.mkdir()
    with closing(sqlite3.connect(path)) as db:
        alpaca.setup(db)
        db.execute("""CREATE TRIGGER fail BEFORE INSERT ON coverage
                      BEGIN SELECT RAISE(ABORT, 'coverage failed'); END""")
    pages.append({'bars': {'A': [item(TradingCalendar().session(WED)[0])]}})
    with pytest.raises(ValueError, match='coverage failed'):
        alpaca.ensure(['A'], WED, WED, '5m')
    with closing(connect_readonly(path)) as db:
        assert db.execute('SELECT count(*) FROM raw_5m').fetchone()[0] == 0
        assert db.execute('SELECT count(*) FROM coverage').fetchone()[0] == 0


def test_repeated_token_and_bad_grid_do_not_mark_coverage(store):
    path, pages, _ = store
    pages.extend([{'bars': {}, 'next_page_token': 'x'}] * 2)
    with pytest.raises(ValueError, match='Repeated'):
        alpaca.ensure(['A'], WED, WED, '5m')
    pages.append({'bars': {'A': [item(TradingCalendar().session(WED)[0] + 60)]}})
    with pytest.raises(ValueError, match='Invalid 5m'):
        alpaca.ensure(['A'], WED, WED, '5m')
    with closing(connect_readonly(path)) as db:
        assert db.execute('SELECT count(*) FROM coverage').fetchone()[0] == 0


@pytest.fixture
def review(tmp_path, store):
    from types import SimpleNamespace
    from data_service.paths import RuntimePaths
    from data_service.review import Review

    write_splits(tmp_path, (FRI, 'reverse_split', 2, 1))
    paths = RuntimePaths(tmp_path)
    daily = SimpleNamespace(calendar=TradingCalendar(), contains=lambda symbol: True, error=None, revision=1)
    with closing(Review(paths, daily, paths.days)) as review:
        yield review


async def test_review_uses_shared_coverage_and_publishes_only_its_window(review, store, tmp_path):
    from data_service.paths import RuntimePaths
    from data_service.review import Review

    _, pages, calls = store
    cal = review.calendar
    monday = date(2025, 12, 1)
    pages.append({'bars': {'A': [item(t) for d in (WED, FRI, monday) for t, _ in cal.grid(d, '5m')]}})
    await asyncio.to_thread(alpaca.ensure, ['A'], WED, monday, '5m')
    review.search('A', FRI, add=True)
    await review.prepare(monday)
    await review.fill_next()
    assert review.next_batch() is None and len(calls) == 1
    assert review.windows['A.US'] == (WED, FRI)
    assert {r[0] for r in review.db.execute("SELECT name FROM sqlite_master WHERE type='table'")} == {
        'windows', 'metadata', 'trade_markers', 'searches'}
    for period, count in [('5m', 120), ('15m', 40), ('30m', 20), ('1h', 11)]:
        chart = (await review.view('A.US', period, only=True))['charts'][period]
        assert len(chart['bars']) == count and chart['as_of'] == cal.session(FRI)[1]
        assert chart['bars'][0]['open'] == 20 and chart['bars'][-1]['open'] == 10
    assert chart['bars'][0]['volume'] == 297
    assert chart['bars'][0]['turnover'] == 6 * 99 * 10.25
    paths = RuntimePaths(tmp_path)
    with closing(Review(paths, review.daily, paths.days)) as offline:
        assert offline.searches == review.searches
        assert (await offline.view('A.US', '1h', only=True))['charts']['1h']['bars'] == chart['bars']
    review.refresh(monday)
    await review.fill_next()
    latest = (await review.view('A.US', '1h', only=True))['charts']['1h']
    assert latest['revision'] > chart['revision']
    assert len(latest['bars']) == 18 and len(calls) == 1


async def test_review_search_priority_failure_retry_and_split_revision(review, store):
    _, pages, calls = store
    review.focus = {'B.US': [dict(day=str(WED), kind='Focus')]}
    review.trades = {'C.US': [dict(day=str(WED), kind='Buy')]}
    review.post_event_days = 0
    review.search('A', FRI, add=True)
    await review.prepare(FRI)
    assert review.next_batch() == (['A.US'], WED, FRI)
    pages.extend([ValueError('HTTP 429'), {'bars': {}}, {'bars': {'A': [item(review.calendar.session(WED)[0])]}}])
    await review.fill_next()
    assert 'A.US' in review.errors and not review.windows
    assert review.next_batch() == (['B.US', 'C.US'], WED, WED)
    await review.fill_next()
    assert review.next_batch() is None
    review.refresh(FRI)
    await review.fill_next()
    assert not review.errors and len(calls) == 3
    first = (await review.view('A.US', '5m', only=True))['charts']['5m']
    snapshot = json.loads(review.splits_path.read_text())
    snapshot['results'][0]['split_from'] = 3
    review.splits_path.write_text(json.dumps(snapshot))
    await review.prepare(FRI)
    updated = (await review.view('A.US', '5m', only=True))['charts']['5m']
    assert updated['revision'] > first['revision']
    assert updated['bars'][0]['open'] == 30 and first['bars'][0]['open'] == 20
    assert len(calls) == 3
