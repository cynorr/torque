"""Core screening checks against the installed real daily database only."""
from contextlib import closing
from copy import deepcopy
from datetime import date
import json
from pathlib import Path

import pytest

from data_service.calendar import TradingCalendar
from data_service.indicators import adr_mdv, daily_summary
from data_service.massive.history import day_start, latest_completed_date
from data_service.massive.settings import load_config
from data_service.preferences import validate_preferences
from data_service.scan import build_day, workspace_scope
from data_service.storage import connect_readonly, read_bars

RUNTIME = Path(__file__).resolve().parents[1] / 'runtime'


@pytest.fixture(scope='module')
def real_scan():
    path = RUNTIME / 'massive/daily.sqlite3'
    if not path.exists():
        pytest.skip('Installed real Daily data is required')
    calendar = TradingCalendar()
    day = latest_completed_date(path)
    tracked = workspace_scope(RUNTIME / 'days', day)
    snapshot = build_day(path, day, calendar, tracked_tickers=tracked)
    return path, calendar, snapshot, tracked


def test_shared_mdv_and_adr_use_real_completed_turnover(real_scan):
    path, calendar, snapshot, _ = real_scan
    cutoff = day_start(calendar, snapshot['date'])
    symbols = [r['symbol'] for r in snapshot['rows'] if r['candidate']][:5]
    assert symbols
    with closing(connect_readonly(path)) as db:
        for symbol in symbols:
            bars = read_bars(db, symbol, '1d', end=cutoff, limit=20)
            amounts = sorted(b.turnover for b in bars)
            assert len(amounts) == 20
            expected = (amounts[9] + amounts[10]) / 2
            metrics = adr_mdv({key: [getattr(b, key) for b in bars] for key in ('high', 'low', 'turnover')})
            summary = daily_summary(bars, calendar, calendar.bar_end(cutoff, '1d'))
            stored = next(r for r in snapshot['rows'] if r['symbol'] == symbol)
            assert metrics['mdv20'] == pytest.approx(expected)
            assert summary['mdv20'] == pytest.approx(expected)
            assert stored['mdv20'] == pytest.approx(expected)
            assert stored['adr20'] == pytest.approx(sum((b.high-b.low)/b.low*100 for b in bars)/20)


def test_ranks_use_all_real_eligible_stocks_before_tag_classification(real_scan):
    _, _, snapshot, _ = real_scan
    config = load_config()
    rows = snapshot['rows']
    stocks = [r for r in rows if r['etf'] is False]
    expected_eligible = {r['symbol'] for r in stocks if r['history_pass'] and
                         r['close'] > 5 and r['mdv20'] is not None and r['mdv20'] >= 15_000_000 and r['adr20'] >= 4}
    assert expected_eligible
    assert {r['symbol'] for r in stocks if r['eligible']} == expected_eligible
    selected = set()
    for name in ('rfl1m', 'rfl3m', 'rfl6m'):
        ordered = sorted((r for r in rows if r['symbol'] in expected_eligible), key=lambda r: (-r[name], r['symbol']))
        for rank, row in enumerate(ordered, 1):
            assert row[name+'_rank'] == rank
        selected.update(r['symbol'] for r in ordered[:75])
    active = {r['symbol'] for r in stocks if r['candidate']}
    assert active == {r['symbol'] for r in stocks if r.get('triage', {}).get('tier') == 'setups'}
    assert all('triage' in r for r in stocks if r['symbol'] in expected_eligible - selected)
    assert all(r['facts']['through'] == snapshot['date'] for r in stocks if r['eligible'])
    for row in rows:
        if row['symbol'] not in expected_eligible:
            assert all(row[n+'_rank'] is None for n in ('rfl1m', 'rfl3m', 'rfl6m'))
    assert config.minimum_daily_bars == 50 and config.momentum_top_n == 75
    assert any(not r['etf_pass'] for r in rows)
    assert any(not r['history_pass'] for r in rows)
    assert any(r['close'] <= 5 for r in rows)


def test_review_base_and_peer_ranks_from_market_closes(real_scan):
    path, calendar, snapshot, _ = real_scan
    today = date.fromisoformat(snapshot['date'])
    end = day_start(calendar, snapshot['date'])
    stocks = {r['symbol']: r for r in snapshot['rows'] if r['etf'] is False and r['etf_pass']}
    scores = {s: [] for s, r in stocks.items() if r['eligible']}
    with closing(connect_readonly(path)) as db:
        for n in (21, 63, 126):
            start = day_start(calendar, calendar.previous_days(today, n)[0].isoformat())
            # Independently reconstruct each market cross section from its two endpoints.
            pairs = db.execute("""SELECT symbol, MAX(CASE WHEN ts=? THEN close END),
                                    MAX(CASE WHEN ts=? THEN close END)
                                    FROM bars WHERE timeframe='1d' AND ts BETWEEN ? AND ?
                                    GROUP BY symbol HAVING COUNT(*)=?""", (start, end, start, end, n+1))
            ordered = [(100*(last/first-1), s) for s, first, last in pairs if s in stocks]
            assert len(ordered) == snapshot['market_counts'][str(n)]
            peers = sorted(((-change, symbol) for change, symbol in ordered if symbol in scores))
            assert snapshot['peer_counts'][str(n)] == len(peers)
            for index, (_, symbol) in enumerate(peers, 1):
                assert stocks[symbol]['triage']['peer_ranks'][str(n)] == index
            for rank, (change, symbol) in enumerate(sorted(ordered, key=lambda x: (-x[0], x[1])), 1):
                if symbol in scores:
                    facts = stocks[symbol]['facts']
                    assert facts['ranks'][str(n)] == rank
                    assert facts['returns'][str(n)] == pytest.approx(change)
                    scores[symbol].append(change)
    queue = []
    for symbol, values in scores.items():
        row = stocks[symbol]
        result = row['triage']
        expected = sum(values)/len(values) if len(values) >= 2 else None
        assert result['base'] == pytest.approx(expected)
        assert result['periods'] == len(values)
        if row['candidate']:
            assert expected is not None and any(p['matched'] for p in result['paths'].values())
            queue.append((result['order'], result['base']))
    assert [v for _, v in sorted(queue)] == sorted((v for _, v in queue), reverse=True)


def test_features_cover_all_eligible_and_retained_members(real_scan):
    _, _, snapshot, tracked = real_scan
    universe = {r['symbol'] for r in snapshot['rows']}
    expected = ({r['symbol'] for r in snapshot['rows'] if r['eligible']} | {t+'.US' for t in tracked}) & universe
    assert set(snapshot['feature_scope']) == expected
    assert all('extended_k' in r for r in snapshot['rows'] if r['candidate'])


def test_real_display_definitions_round_trip():
    preferences = json.loads((RUNTIME / 'preferences.json').read_text())
    saved = validate_preferences(deepcopy(preferences))
    assert [t['id'] for t in preferences['tags']] == [t['id'] for t in saved['tags']]


def test_saved_facts_reproduce_queue_without_bars(real_scan):
    from data_service.features.triage import grade_pool
    snapshot = real_scan[2]
    rows = [deepcopy(r) for r in snapshot['rows'] if r['eligible']]
    expected = [r.pop('triage') for r in rows]
    for row in rows:
        row.pop('candidate')
    grade_pool(rows, snapshot['market_counts'])
    assert [r['triage'] for r in rows] == expected
    assert sorted(t['order'] for t in expected) == list(range(len(rows)))
