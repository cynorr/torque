"""Read the upstream daily database and generate one closed-day cross section."""
from __future__ import annotations

import json
import logging
import time
from copy import deepcopy
from contextlib import closing
from pathlib import Path

import pandas as pd

from .features.screening import apply_filter, add_rank
from .features.snapshot import WINDOWS, feature_row, market_ranks, returns, sessions
from .features.triage import VERSION, grade_pool
from .indicators import adr_mdv
from .storage import atomic_json, connect_readonly
from .workspace import inherit_workspace, migrate_workspace, is_hidden, persistent_workspace
from .preferences import INITIAL_PREFERENCES, validate_preferences
from .list_rules import apply_rules
from .massive.settings import load_config, directory_for_database
from .massive.history import checked_history, day_start
from .additional_info.symbol_directory import read_directory
from .additional_info.etfs import FUNDS, scan_funds

log = logging.getLogger(__name__)


def read_snapshot(days, value):
    return json.loads((days / value / 'scan.json').read_text())


def candidates(snapshot):
    return {row['symbol'].removesuffix('.US') for row in snapshot['rows'] if row['candidate']}


def previous_candidates(days, value):
    previous = max((p for p in days.glob('*/scan.json') if p.parent.name < value), default=None)
    return candidates(json.loads(previous.read_text())) if previous else set()


def workspace_scope(days, value):
    """Include permanent pins even when their derived rows were folded out of storage."""
    days = Path(days)
    path = days / value / 'workspace.json'
    if not path.exists():
        path = max((p for p in days.glob('*/workspace.json') if p.parent.name < value), default=None)
    if path is None:
        return set()
    data = migrate_workspace(json.loads(path.read_text()), value)
    return set(data['pinned']) | {ticker for ticker, state in data['statuses'].items()
            if state.get('status') == 'focus' or is_hidden(state, value) or
            (state.get('status') == 'discover' and state.get('manual_discover_date') == value)}


def _symbols(tickers):
    return {ticker.removesuffix('.US') + '.US' for ticker in tickers}


def build_day(path, value, calendar, now=None, log_path=None, mock=False, *, tracked_tickers=(),
              directory_path=None, screening_config=None):
    started = time.perf_counter()
    cutoff = day_start(calendar, value)
    now = int(time.time()) if now is None else now
    if calendar.bar_end(cutoff, '1d') > now:
        raise ValueError('Choose a completed trading date')
    config = screening_config or load_config()
    directory = read_directory(directory_path or directory_for_database(path))['symbols']
    funds = scan_funds(directory)
    rows = []
    window_starts = {}
    expected = sessions(calendar, value)
    changes = {}
    with closing(connect_readonly(path)) as db:
        db.execute("BEGIN")
        symbols = [row[0] for row in db.execute("SELECT symbol FROM bars WHERE timeframe='1d' AND ts=? ORDER BY symbol", (cutoff,))]
        if not symbols:
            raise ValueError('No daily bars on the requested date')
        # Classify first, then require enough actual records for SMA50 before RFL.
        for symbol in symbols:
            etf = directory.get(symbol, {}).get('etf')
            etf_pass = symbol in funds if symbol.removesuffix('.US') in FUNDS else etf is False
            limit = max(20, config.minimum_daily_bars) if etf_pass else 20
            if etf is False and etf_pass:
                limit = max(limit, max(WINDOWS)+1)
            history = checked_history(db, symbol, cutoff, calendar, now, limit, log_path)
            if etf is False and etf_pass:
                changes[symbol] = returns(history, expected)
            window_starts[symbol] = history[0].ts
            metrics = adr_mdv({key: [getattr(bar, key) for bar in history[-20:]]
                               for key in ('high', 'low', 'turnover')})
            rows.append({'symbol': symbol, 'close': history[-1].close, **metrics,
                         'etf': etf,
                         'etf_pass': etf_pass, 'history_pass': len(history) >= config.minimum_daily_bars})
        screen = apply_filter(pd.DataFrame(rows), config, funds=funds)
        ranks, counts = market_ranks(changes)
        records = json.loads(screen.to_json(orient='records', double_precision=15))
        selected = {row['symbol'] for row in records if row['eligible']}
        tracked = selected | _symbols(tracked_tickers)
        feature_symbols = []
        screened = time.perf_counter()
        for row in records:
            symbol = row['symbol']
            row['candidate'] = False
            if symbol not in tracked:
                continue
            feature_symbols.append(symbol)
            history = checked_history(db, symbol, cutoff, calendar, now, 1000,
                                      log_path, log_before=window_starts[symbol])
            stock = row['eligible'] and symbol not in funds
            market = (changes[symbol], ranks[symbol]) if stock else None
            row.update(feature_row(history, expected, market=market))
    # Keep the full-precision facts out of Pandas' JSON rounding path.
    for key in ('rfl1m', 'rfl3m', 'rfl6m'):
        screen[key] = [row.get(key) for row in records]
    screen = add_rank(screen, pool=screen.eligible & ~screen.symbol.isin(funds))
    for row, ranking in zip(records, screen[['rfl1m_rank','rfl3m_rank','rfl6m_rank']].to_dict('records')):
        row.update(ranking)
        for key in ('rfl1m', 'rfl3m', 'rfl6m'):
            row.setdefault(key, None)
    peer_counts = grade_pool(records, counts)
    finished = time.perf_counter()
    log.info('Scan %s: symbols=%d candidates=%d screening=%.3fs features=%.3fs total=%.3fs',
             value, len(symbols), sum(r['candidate'] for r in records), screened - started, finished - screened, finished - started)
    return {'date': value, 'mock': mock, 'rows': records, 'feature_scope': feature_symbols,
            'scan_version': VERSION, 'market_counts': counts, 'peer_counts': peer_counts}


def enrich_snapshot(path, snapshot, calendar, *, tracked_tickers=(), log_path=None):
    """Complete a local snapshot's missing features without rescreening the market."""
    rows = {row['symbol']: row for row in snapshot['rows']}
    existing = {symbol for symbol, row in rows.items() if 'ema10' in row
                and all(row.get(name) is not None for name in ('rfl1m', 'rfl3m', 'rfl6m'))}
    requested = {symbol for symbol, row in rows.items() if row.get('eligible') or row['candidate']} | _symbols(tracked_tickers)
    pending = sorted((requested & set(rows)) - existing)
    if not pending and sorted(existing) == snapshot.get('feature_scope'):
        return snapshot
    result = {**snapshot, 'rows': [dict(r) for r in snapshot['rows']]}
    rows = {row['symbol']: row for row in result['rows']}
    updates = {}
    if pending:
        cutoff = day_start(calendar, result['date'])
        expected = sessions(calendar, result['date'])
        with closing(connect_readonly(path)) as db:
            for symbol in pending:
                history = checked_history(db, symbol, cutoff, calendar, int(time.time()), 1000, log_path)
                if history and history[-1].ts == cutoff:
                    updates[symbol] = feature_row(history, expected)
    for symbol, feature in updates.items():
        rows[symbol].update(feature)
    result['feature_scope'] = sorted(existing | set(updates))
    return result


def board_row(row, counts, peer_counts):
    """Send display evidence, keeping the complete coordinates in the daily snapshot."""
    summary = {k: v for k, v in row.items() if k != 'facts'}
    facts = row.get('facts', {})
    if 'returns' in facts:
        summary['returns'] = facts['returns']
    if 'triage' not in row:
        return summary
    run, lows = facts['run'], facts.get('lows', {})
    levels = facts.get('levels', {})
    tight = facts.get('tight', {})
    ranks = facts.get('ranks', {})
    result = dict(row['triage'])
    peers = result.pop('peer_ranks', {})
    if row.get('etf'):
        fund = FUNDS[row['symbol'].removesuffix('.US')]
        result.update({k: fund[k] for k in ('underlying', 'multiple') if k in fund})
    summary['triage'] = dict(
        result, recent=facts['recent']['hit'], hl=lows.get('valid', False),
        ll=lows.get('pair') == 'LL', undercut=lows.get('undercut'), pivots=lows.get('points'),
        cleared=run.get('cleared'), peers={n: (rank, peer_counts[n]) for n, rank in peers.items()},
        high_context=facts['high_context'], run=run.get('run'), depth=run.get('depth'),
        age=run.get('age'), width3=tight.get('width3'), width5=tight.get('width5'),
        contraction=(tight['last_tr'] < tight['prev_tr'] if tight.get('prev_tr') is not None else None),
        ranks={n: (rank, counts[n]) for n, rank in ranks.items()},
        nearby=[{k: p[k] for k in ('source', 'side', 'distance', 'price')}
                for p in levels.get('points', []) if p.get('family') == 'avwap' or abs(p['distance']) <= .5],
        missing=levels.get('missing', []))
    return summary


def publish_day(days, snapshot):
    days = Path(days)
    folder = days / snapshot['date']
    folder.mkdir(parents=True, exist_ok=True)
    workspace = folder / 'workspace.json'
    if workspace.exists():
        data = json.loads(workspace.read_text())
    else:
        previous = max((p for p in days.glob('*/workspace.json') if p.parent.name < snapshot['date']), default=None)
        data = inherit_workspace(json.loads(previous.read_text()) if previous else None, snapshot['date'])
    preferences_path = days.parent / 'preferences.json'
    preferences = validate_preferences(json.loads(preferences_path.read_text()) if preferences_path.exists() else deepcopy(INITIAL_PREFERENCES))
    data = apply_rules(data, snapshot, preferences)
    atomic_json(workspace, persistent_workspace(data))
    atomic_json(folder / 'scan.json', snapshot)
