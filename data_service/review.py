"""Local review archive, historical coverage and read-only chart views."""
from __future__ import annotations

import asyncio
from bisect import bisect_left
from collections import defaultdict
from contextlib import closing
from dataclasses import astuple
from datetime import date, datetime, timedelta
from functools import lru_cache
from hashlib import sha256
from itertools import groupby
import json
import logging
import sqlite3
import time
from uuid import uuid4

from .calendar import ET, INTRADAY
from .config import workspace_tickers
from .indicators import closed_series
from .massive.build import round_volume
from .massive.daily import shift_year
from .massive.intraday import fetch_regular_5m_page
from .massive.pipeline import RequestFailure, updated_at
from .massive.settings import post_event_days
from .massive.splits import read_existing, split_factor, split_factors
from .schwab_history import review_trades
from .storage import BAR_SCHEMA, Bar, aggregate_bar, append_ohlc_log, bar_row, connect_readonly, ohlc_comparison, read_bars
from .workspace import normalize_ticker

TRADE_START = date(2026, 9, 1)
DAY = timedelta(days=1)
log = logging.getLogger(__name__)


def session_day(ts):
    return datetime.fromtimestamp(ts, ET).date()


def interval_timestamps(start, end):
    return tuple(int(datetime.fromisoformat(value.isoformat()).replace(tzinfo=ET).timestamp())
                 for value in (start, end + DAY))


def missing_ranges(start, end, covered):
    for left, right in covered:
        if left > end:
            break
        if right < start:
            continue
        if start < left:
            yield start, left - DAY
        start = max(start, right + DAY)
    if start <= end:
        yield start, end


def derive_bars(rows, calendar, factors, now):
    bars, anomalies = [], []
    for day, daily_rows in groupby(rows, key=lambda row: session_day(row[1])):
        parts = []
        for symbol, ts, opened, high, low, closed, volume, vwap in daily_rows:
            bar = Bar(symbol, '5m', ts, opened, high, low, closed, 0)
            if bar.invalid_range:
                anomalies.append(ohlc_comparison(bar, calendar, now, 'Regular',
                    {'open': opened, 'high': high, 'low': low, 'close': closed, 'volume': volume}))
            parts.append({'time': ts, 'open': opened, 'high': high, 'low': low, 'close': closed,
                          'volume': volume, 'turnover': vwap * volume if vwap and vwap > 0 else None})
        times = [part['time'] for part in parts]
        factor = split_factor(factors, day.isoformat())
        for period in INTRADAY:
            for start, end in calendar.grid(day, period):
                left, right = bisect_left(times, start), bisect_left(times, end)
                if left == right:
                    continue
                row = aggregate_bar(start, parts[left:right])
                bar = Bar(symbol, period, start, *(row[key] * factor for key in ('open', 'high', 'low', 'close')),
                          round_volume(row['volume'] / factor), row['turnover'])
                bar.validate(calendar, now)
                bars.append(astuple(bar))
    return bars, anomalies


class Review:
    def __init__(self, paths, daily, workspace_root):
        self.path, self.daily, self.workspace_root = paths.review_db, daily, workspace_root
        self.calendar = daily.calendar
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.splits_path = paths.splits_file
        self.db = sqlite3.connect(self.path)
        self.session = uuid4().hex
        self.revision = self.events_revision = 0
        self.intraday_versions = defaultdict(int)
        self._chart = lru_cache(maxsize=10)(self._read_chart)
        self.active_symbol = ''
        self.active_charts = {}
        self.chart_reads = {}
        self.snapshots = {}
        self.focus, self.trades, self.searches = {}, {}, {}
        self.target = self.floor = None
        self.factors = {}
        self.job = None
        self.more = False
        self.errors = {}
        self.error = self.trade_error = self.focus_error = None
        self.urgent = set()
        try:
            self.post_event_days = post_event_days()
            self.setup_storage()
            self.read_trades()
            self.read_searches()
            self.read_focus()
        except Exception:
            self.db.close()
            raise

    def setup_storage(self):
        self.db.row_factory = sqlite3.Row
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.executescript(BAR_SCHEMA + '''
            CREATE TABLE IF NOT EXISTS raw_5m (
                symbol TEXT NOT NULL, ts INTEGER NOT NULL, open REAL NOT NULL, high REAL NOT NULL,
                low REAL NOT NULL, close REAL NOT NULL, volume REAL NOT NULL, vwap REAL,
                PRIMARY KEY(symbol,ts)) WITHOUT ROWID;
            CREATE TABLE IF NOT EXISTS coverage (
                symbol TEXT NOT NULL, start TEXT NOT NULL, end TEXT NOT NULL,
                PRIMARY KEY(symbol,start));
            CREATE TABLE IF NOT EXISTS downloads (
                symbol TEXT PRIMARY KEY, start TEXT NOT NULL, end TEXT NOT NULL,
                next_url TEXT, last_ts INTEGER);
            CREATE TABLE IF NOT EXISTS trade_markers (
                account TEXT NOT NULL, order_id TEXT NOT NULL, symbol TEXT NOT NULL, side TEXT NOT NULL,
                ts INTEGER NOT NULL, day TEXT NOT NULL, PRIMARY KEY(account,order_id,symbol,side));
            CREATE TABLE IF NOT EXISTS searches (symbol TEXT PRIMARY KEY, through TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS adjustments (symbol TEXT PRIMARY KEY, factors TEXT NOT NULL);
        ''')
        # Keep only the Intraday derivatives in Review; Daily is shared with Scan.
        with self.db:
            self.db.execute("DELETE FROM bars WHERE symbol IN (SELECT symbol FROM coverage) AND timeframe='1d'")

    def changed(self, *, events=False):
        self.revision += 1
        if events:
            self.events_revision += 1
            self.more = True

    def chart_versions(self, symbol, period):
        versions = {'1d': self.daily.revision}
        if period != '1d':
            versions[period] = self.intraday_versions.get(symbol, 0)
        return versions

    @property
    def symbols(self):
        return self.trades.keys() | self.focus.keys() | self.searches.keys()

    def read_focus(self):
        snapshots = {}
        focus = defaultdict(list)
        error = None
        for path in sorted(self.workspace_root.glob('????-??-??/workspace.json'), reverse=True):
            cached = self.snapshots.get(path)
            try:
                signature = path.stat().st_mtime_ns
                if cached is None or cached[0] != signature:
                    tickers = workspace_tickers(json.loads(path.read_bytes()))
                    cached = signature, [ticker.symbol for ticker in tickers]
            except (OSError, ValueError, KeyError, TypeError):
                error = 'Some Focus snapshots could not be read'
                if cached is None:
                    continue
            snapshots[path] = cached
            for symbol in cached[1]:
                focus[symbol].append({'day': path.parent.name, 'kind': 'Focus'})
        self.snapshots = snapshots
        if focus != self.focus:
            self.focus = dict(focus)
            self.changed(events=True)
        if error != self.focus_error:
            self.focus_error = error
            self.changed()

    def read_trades(self):
        trades = defaultdict(list)
        for row in self.db.execute('SELECT symbol,side,ts,day FROM trade_markers ORDER BY ts DESC,order_id'):
            trades[row['symbol']].append({'day': row['day'], 'time': row['ts'], 'kind': row['side'].title()})
        if trades != self.trades:
            self.trades = dict(trades)
            self.changed(events=True)

    def archive(self, account, transactions, now):
        success = self.metadata('trade_sync')
        if success and session_day(datetime.fromisoformat(success).timestamp()) == now.astimezone(ET).date():
            return
        account = sha256(account.encode()).hexdigest()
        with self.db:
            self.db.executemany('''INSERT INTO trade_markers VALUES (?,?,?,?,?,?)
                ON CONFLICT(account,order_id,symbol,side) DO UPDATE SET ts=excluded.ts,day=excluded.day''',
                ((account, order, symbol, side, int(at.timestamp()), day.isoformat())
                 for order, symbol, side, at, day in review_trades(transactions, TRADE_START)))
            self.db.execute('INSERT OR REPLACE INTO metadata VALUES (?,?)', ('trade_sync', updated_at(now.timestamp())))
        self.trade_error = None
        self.read_trades()
        self.changed()

    def archive_failed(self, error):
        self.trade_error = f'Schwab history unavailable ({type(error).__name__})'
        self.changed()

    def metadata(self, key):
        row = self.db.execute('SELECT value FROM metadata WHERE key=?', (key,)).fetchone()
        return row[0] if row else None

    def read_searches(self):
        self.searches = {row[0]: date.fromisoformat(row[1]) for row in self.db.execute('SELECT * FROM searches')}

    def search(self, ticker, through, *, add):
        ticker = normalize_ticker(ticker)
        symbol = ticker + '.US'
        if symbol not in self.symbols:
            if not self.daily.contains(symbol):
                raise ValueError('US ticker not found')
            if add:
                with self.db:
                    self.db.execute('INSERT INTO searches VALUES (?,?)', (symbol, through.isoformat()))
                self.read_searches()
                self.urgent.add(symbol)
                self.changed(events=True)
        return {'ticker': ticker, 'name': ''}

    def refresh(self, target):
        with self.db:
            self.db.execute('UPDATE searches SET through=? WHERE through<?', (target.isoformat(), target.isoformat()))
        self.read_searches()
        self.errors.clear()
        self.more = True
        self.changed()

    def stock_range(self, symbol):
        return [(date.fromisoformat(row[0]), date.fromisoformat(row[1])) for row in self.db.execute(
            'SELECT start,end FROM coverage WHERE symbol=? ORDER BY start', (symbol,))]

    async def prepare(self, target):
        snapshot = read_existing(self.splits_path)
        if snapshot is None or snapshot['end_date'] < target:
            raise ValueError('Review is waiting for Massive split coverage')
        self.factors = split_factors(snapshot)
        today = datetime.now(ET)
        floor = shift_year(today.date(), -2)
        earliest = self.calendar.session(floor)
        if earliest and earliest[0] < today.replace(year=floor.year, month=floor.month, day=floor.day).timestamp():
            floor += DAY
        self.floor = max(floor, snapshot['start_date'])
        for symbol, saved in self.db.execute('SELECT * FROM adjustments').fetchall():
            factors = self.factors.get(symbol.removesuffix('.US'), ())
            if json.dumps(factors) == saved:
                continue
            rows = self.db.execute('SELECT * FROM raw_5m WHERE symbol=? ORDER BY ts', (symbol,)).fetchall()
            pending = self.db.execute('SELECT start,end FROM downloads WHERE symbol=?', (symbol,)).fetchone()
            if pending:
                opened, closed = interval_timestamps(*(date.fromisoformat(day) for day in pending))
                rows = [row for row in rows if not opened <= row['ts'] < closed]
            bars, _ = await asyncio.to_thread(derive_bars, rows, self.calendar, factors, int(time.time()))
            with self.db:
                self.db.execute('DELETE FROM bars WHERE symbol=?', (symbol,))
                self.db.executemany('INSERT INTO bars VALUES (?,?,?,?,?,?,?,?,?)', bars)
                self.db.execute('UPDATE adjustments SET factors=? WHERE symbol=?', (json.dumps(factors), symbol))
            self.intraday_versions[symbol] += 1
        self.target, self.error = target, None
        self.errors.clear()
        self.more = True
        self.changed()

    def next_interval(self):
        candidates = []
        downloads = {row['symbol']: (date.fromisoformat(row['start']), date.fromisoformat(row['end']))
                     for row in self.db.execute('SELECT symbol,start,end FROM downloads')}
        for symbol in self.symbols - self.errors.keys():
            events = self.trades.get(symbol, [])[:1] + self.focus.get(symbol, [])[:1]
            if events:
                latest = max(date.fromisoformat(event['day']) for event in events)
                end = min(self.target, latest + timedelta(days=self.post_event_days))
            else:
                latest = self.searches[symbol]
                end = min(self.target, latest)
            if end < self.floor:
                continue
            gap = downloads.get(symbol)
            if gap is None:
                gap = next(reversed(list(missing_ranges(self.floor, end, self.stock_range(symbol)))), None)
            if gap:
                left, right = gap
                priority = (symbol not in self.urgent, right != end, symbol not in self.trades, -latest.toordinal(), symbol)
                candidates.append((priority, symbol, left, right))
        if candidates:
            return min(candidates)[1:]
        self.more = False
        return None

    async def fill_page(self, interval, fetch_json):
        symbol, start, end = interval
        self.job = symbol
        self.changed()
        try:
            pending = self.db.execute('SELECT next_url,last_ts FROM downloads WHERE symbol=?', (symbol,)).fetchone()
            cursor, last = pending if pending is not None else (None, None)
            first = max(start, self.floor)
            if first <= end and (pending is None or cursor is not None):
                if first > start and (last is None or session_day(last) < first):
                    cursor = None
                try:
                    rows, cursor, last = await fetch_regular_5m_page(
                        symbol, first, end, self.calendar, fetch_json, cursor=cursor, since=last)
                except RequestFailure as error:
                    if cursor is None or error.status not in (400, 404, 410):
                        raise
                    rows, cursor, last = await fetch_regular_5m_page(
                        symbol, first, end, self.calendar, fetch_json, since=last)
                with self.db:
                    self.db.executemany('INSERT OR REPLACE INTO raw_5m VALUES (?,?,?,?,?,?,?,?)', rows)
                    self.db.execute('INSERT OR REPLACE INTO downloads VALUES (?,?,?,?,?)',
                                    (symbol, str(start), str(end), cursor, last))
                if cursor is not None:
                    return
            await self.finish_interval(symbol, start, end)
        except (RequestFailure, ValueError, KeyError, TypeError, OSError, sqlite3.Error) as error:
            self.errors[symbol] = str(error) if isinstance(error, (RequestFailure, ValueError)) else 'Review history could not be saved'
            log.warning('Review history failed for %s: %s', symbol, self.errors[symbol])
        finally:
            self.job = None
            self.changed()

    async def finish_interval(self, symbol, start, end):
        opened, closed = interval_timestamps(start, end)
        rows = self.db.execute('SELECT * FROM raw_5m WHERE symbol=? AND ts>=? AND ts<? ORDER BY ts',
                               (symbol, opened, closed)).fetchall()
        factors = self.factors.get(symbol.removesuffix('.US'), ())
        bars, anomalies = await asyncio.to_thread(derive_bars, rows, self.calendar, factors, int(time.time()))
        combined = self.stock_range(symbol)
        first = max(start, self.floor)
        if first <= end:
            combined = sorted(combined + [(first, end)])
        merged = []
        for left, right in combined:
            if merged and left <= merged[-1][1] + DAY:
                merged[-1] = merged[-1][0], max(merged[-1][1], right)
            else:
                merged.append((left, right))
        with self.db:
            self.db.executemany('INSERT OR REPLACE INTO bars VALUES (?,?,?,?,?,?,?,?,?)', bars)
            self.db.execute('DELETE FROM coverage WHERE symbol=?', (symbol,))
            self.db.executemany('INSERT INTO coverage VALUES (?,?,?)', ((symbol, str(a), str(b)) for a, b in merged))
            self.db.execute('INSERT OR REPLACE INTO adjustments VALUES (?,?)', (symbol, json.dumps(factors)))
            self.db.execute('DELETE FROM downloads WHERE symbol=?', (symbol,))
        append_ohlc_log(self.path.parent / 'invalid_ohlc.jsonl', anomalies)
        if bars:
            self.intraday_versions[symbol] += 1
        self.urgent.discard(symbol)

    def list_state(self):
        def board(events):
            return [{'symbol': symbol, 'events': items} for symbol, items in sorted(events.items())]

        return {'session': self.session, 'revision': self.revision, 'events_revision': self.events_revision,
                'daily_error': self.daily.error,
                'chart_revisions': dict(self.intraday_versions),
                'trades': board(self.trades), 'focus': board(self.focus),
                'unclassified': sorted(self.searches.keys() - self.trades.keys() - self.focus.keys()),
                'job': self.job, 'errors': self.errors, 'error': self.error, 'trade_error': self.trade_error,
                'focus_error': self.focus_error,
                'trade_sync': self.metadata('trade_sync')}

    def _read_chart(self, symbol, period, revision):
        chart = {'revision': revision, 'active': None, 'indicator_preview': {}}
        with closing(connect_readonly(self.path, timeout=0)) as db:
            bars = read_bars(db, symbol, period, limit=None)
        rows = [bar_row(bar) for bar in bars]
        base = closed_series(rows, period, self.calendar)
        return {**chart, 'bars': rows, 'indicators': base['series']}, None, None

    def keep_active(self, symbol, period=None):
        if symbol != self.active_symbol:
            self.active_symbol = symbol
            self.active_charts.clear()
        if period and period != '1d':
            revision = self.intraday_versions.get(symbol, 0)
            if (period, revision) not in self.active_charts:
                asyncio.create_task(self.chart(symbol, period, revision))

    async def _load_chart(self, symbol, period, revision):
        try:
            part = await asyncio.to_thread(self._chart, symbol, period, revision)
            if symbol == self.active_symbol and revision == self.intraday_versions.get(symbol, 0):
                for key in list(self.active_charts):
                    if key[0] == period:
                        del self.active_charts[key]
                self.active_charts[period, revision] = part
            return part
        finally:
            self.chart_reads.pop((symbol, period, revision), None)

    async def chart(self, symbol, period, revision):
        try:
            if period == '1d':
                return await asyncio.to_thread(self.daily.chart, symbol, self.daily.completed_date, revision)
            if symbol == self.active_symbol and (period, revision) in self.active_charts:
                return self.active_charts[period, revision]
            key = symbol, period, revision
            if key not in self.chart_reads:
                self.chart_reads[key] = asyncio.create_task(self._load_chart(*key))
            return await asyncio.shield(self.chart_reads[key])
        except (OSError, sqlite3.Error, ValueError):
            log.exception('Review chart unavailable for %s %s', symbol, period)
            chart = {'revision': revision, 'active': None, 'indicator_preview': {}}
            return chart, None, 'History unavailable'

    def view_payload(self, symbol, period, parts):
        charts = {tf: chart for tf, (chart, _, _) in parts.items()}
        warnings = {tf: warning for tf, (_, _, warning) in parts.items() if warning}
        summary = parts['1d'][1] if '1d' in parts else None
        return {'app_mode': 'review', 'mode': 'review', 'symbol': symbol, 'timeframe': period,
                'run_id': self.session, 'history_id': self.session, 'server_time': int(time.time()), 'charts': charts,
                **({'summary': summary} if summary is not None else {}),
                'quote': {'regular': None, 'extended': {}, 'latest': None, 'connection_health': 'OFFLINE'},
                'status': {'stage': 'full' if any(chart.get('bars') for chart in charts.values()) else 'loading',
                           'errors': [], 'warnings': warnings}}

    async def view(self, symbol, period, *, only=False):
        versions = self.chart_versions(symbol, period)
        if only:
            versions = {period: versions[period]}
        charts = await asyncio.gather(*(self.chart(symbol, tf, revision) for tf, revision in versions.items()))
        return self.view_payload(symbol, period, dict(zip(versions, charts)))

    def close(self):
        self.db.close()
