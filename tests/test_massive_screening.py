from dataclasses import replace
from datetime import date, timedelta
import json
import sqlite3

import pytest

from data_service import scan
from data_service.calendar import TradingCalendar
from data_service.massive.settings import load_config
from data_service.storage import BAR_SCHEMA, atomic_json
from data_service.additional_info.symbol_directory import make_snapshot


def market(tmp_path):
    calendar = TradingCalendar(date(2026, 10, 1))
    days = calendar.days(date(2026, 10, 1) - timedelta(days=100), date(2026, 10, 1))[-51:]
    path = tmp_path / 'daily.sqlite3'
    specs = [('ETF', 50, 100), ('YOUNG', 49, 90), ('UNKNOWN', 50, 80),
             ('STOCK', 50, 20), ('SECOND', 50, 15)]
    with sqlite3.connect(path) as db:
        db.executescript(BAR_SCHEMA)
        for ticker, count, close in specs:
            db.executemany('INSERT INTO bars VALUES (?,?,?,?,?,?,?,?,?)', [
                (ticker + '.US', '1d', calendar.grid(day, '1d')[0][0], close, close * 1.1,
                 10, close, 1_000_000, close * 1_000_000) for day in days[-count:]])
        # A future record cannot give YOUNG its fiftieth sample at the cutoff.
        db.execute('INSERT INTO bars VALUES (?,?,?,?,?,?,?,?,?)',
                   ('YOUNG.US', '1d', calendar.grid(date(2026, 10, 2), '1d')[0][0], 90, 99, 10, 90, 1_000_000, None))
    directory = tmp_path / 'symbol-directory.json'
    symbols = {ticker + '.US': {'name': None if ticker == 'STOCK' else ticker + ' security',
               'etf': ticker == 'ETF'} for ticker, _, _ in specs if ticker != 'UNKNOWN'}
    atomic_json(directory, make_snapshot(symbols))
    return path, calendar, directory


def test_etf_and_49_records_filtered_before_rfl_ranking(tmp_path, monkeypatch):
    path, calendar, _ = market(tmp_path)
    called = []
    from data_service.features import snapshot as features
    original = features.return_from_low
    def rfl(history):
        called.append(history['close'].iat[-1])
        return original(history)
    monkeypatch.setattr(features, 'return_from_low', rfl)
    snapshot = scan.build_day(path, '2026-10-01', calendar, screening_config=replace(load_config(), momentum_top_n=1))
    rows = {row['symbol']: row for row in snapshot['rows']}
    assert called == [15, 20]  # Only confirmed non-ETF securities with sufficient history.
    assert not scan.candidates(snapshot)
    assert rows['STOCK.US']['triage']['tier'] == 'unknown'
    assert rows['STOCK.US']['rfl1m_rank'] == rows['STOCK.US']['rfl6m_rank'] == 1
    assert rows['STOCK.US']['sma50'] == 20 and 'security_name' not in rows['STOCK.US']
    for symbol in ('ETF.US', 'YOUNG.US', 'UNKNOWN.US'):
        assert not rows[symbol]['eligible'] and not rows[symbol]['candidate']
        assert rows[symbol]['rfl1m'] is rows[symbol]['rfl6m_rank'] is None
        assert 'ema10' not in rows[symbol]
    assert not rows['ETF.US']['etf_pass'] and not rows['YOUNG.US']['history_pass']
    assert not rows['UNKNOWN.US']['etf_pass']
    json.dumps(snapshot, allow_nan=False)


def test_retained_members_keep_features_even_when_not_scan_candidates(tmp_path):
    path, calendar, _ = market(tmp_path)
    result = scan.build_day(path, '2026-10-01', calendar, tracked_tickers={'ETF', 'YOUNG'},
                            screening_config=replace(load_config(), momentum_top_n=1))
    rows = {row['symbol']: row for row in result['rows']}
    assert rows['ETF.US']['sma50'] == 100 and not rows['ETF.US']['candidate']
    assert rows['YOUNG.US']['sma50'] is None and not rows['YOUNG.US']['candidate']
    for symbol, close in (('ETF.US', 100), ('YOUNG.US', 90)):
        for name in ('rfl1m', 'rfl3m', 'rfl6m'):
            assert rows[symbol][name] == pytest.approx((close / 10 - 1) * 100)
            assert rows[symbol][name + '_rank'] is None
    assert result['feature_scope'] == ['ETF.US', 'SECOND.US', 'STOCK.US', 'YOUNG.US']


def test_manual_etfs_have_independent_thresholds_values_and_no_stock_rank(tmp_path):
    path, calendar, directory = market(tmp_path)
    config = replace(load_config(), momentum_top_n=1)
    def build(settings=config):
        return {r['symbol']: r for r in scan.build_day(path, '2026-10-01', calendar, screening_config=settings)['rows']}

    before = build()
    flags = json.loads(directory.read_text())
    with sqlite3.connect(path) as db:
        for ticker, high, turnover in [('SOXX', 102, 15_000_000), ('SOXL', 104, 30_000_000),
                                      ('TSLL', 120, 30_000_000), ('TSLA', 101, 16_000_000),
                                      ('SMH', 150, 14_999_999), ('NVDL', 130, 100_000_000)]:
            symbol = ticker + '.US'
            flags['symbols'][symbol] = {'etf': ticker != 'TSLA'}
            db.execute("""INSERT INTO bars SELECT ?, timeframe, ts, 100, ?, 100, ?, volume, ?
                          FROM bars WHERE symbol='ETF.US'""", (symbol, high, high, turnover))
    atomic_json(directory, flags)
    rows = build()
    for symbol, row in before.items():
        # Adding another stock changes the market denominator and ETF sections can move list offsets.
        for key in ('eligible', 'candidate', 'rfl1m_rank', 'rfl3m_rank', 'rfl6m_rank'):
            assert rows[symbol][key] == row[key]
    assert {k for k,v in rows.items() if v['eligible'] and v['etf']} == {'SOXX.US', 'SOXL.US', 'TSLL.US'}
    assert not any(v['candidate'] for v in rows.values())
    assert rows['TSLL.US']['triage']['tier']=='unknown'  # Only 50 bars.
    assert scan.board_row(rows['TSLL.US'], {}, {})['triage']['underlying']=='TSLA'
    assert not rows['TSLA.US']['adr_pass'] and not rows['SMH.US']['mdv_pass']
    assert not rows['NVDL.US']['etf_pass']  # Parent identity is unavailable.
    assert rows['TSLL.US']['rfl1m'] == pytest.approx(20)
    assert rows['TSLL.US']['rfl1m_rank'] is None
    assert 'ema10' in rows['TSLL.US']
    stricter = build(replace(config, etf=replace(config.etf, minimum_adr20_percent=2.5),
                             leveraged_etf=replace(config.leveraged_etf, minimum_mdv20_usd=30_000_001)))
    assert not any(v['eligible'] and v['etf'] for v in stricter.values())
    # A conflicting official flag must not promote a known fund into the stock ranking.
    flags['symbols']['SOXX.US']['etf'] = False
    atomic_json(directory, flags)
    conflict = build()
    assert not conflict['SOXX.US']['etf_pass'] and not conflict['SOXL.US']['etf_pass']
    for key in ('facts', 'candidate', 'rfl1m_rank', 'rfl3m_rank', 'rfl6m_rank'):
        assert conflict['STOCK.US'][key] == rows['STOCK.US'][key]
