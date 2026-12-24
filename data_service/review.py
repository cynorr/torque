"""Local review archive, historical coverage and read-only chart views."""
from __future__ import annotations

import asyncio
from collections import defaultdict
from datetime import date, datetime, timedelta
from functools import lru_cache
from hashlib import sha256
import json
import logging
import sqlite3
import time
from threading import Event
from uuid import uuid4

from . import alpaca
from .calendar import ET, INTRADAY
from .config import workspace_tickers
from .intraday_history import read_intraday, session_day
from .massive.daily import shift_year
from .massive.pipeline import updated_at
from .massive.settings import post_event_days
from .massive.splits import read_existing, split_factors
from .schwab_history import review_trades
from .workspace import normalize_ticker

TRADE_START = date(2026, 9, 1)
DAY = timedelta(days=1)
log = logging.getLogger(__name__)


class Review:
    def __init__(self, paths, daily, workspace_root):
        self.path, self.daily, self.workspace_root = paths.review_db, daily, workspace_root
        self.calendar = daily.calendar
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.splits_path = paths.splits_file
        self.bars_path = paths.alpaca_db
        self.stop = Event()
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
        self.factors = None
        self.job = None
        self.more = False
        self.errors = {}
        self.error = self.trade_error = self.focus_error = None
        self.urgent = set()
        try:
            self.post_event_days = post_event_days()
            self.setup_storage()
            self.windows = {s: (date.fromisoformat(start), date.fromisoformat(end))
                            for s, start, end in self.db.execute('SELECT symbol,start,end FROM windows')}
            if self.windows:
                # Offline readers can open published windows before Daily preparation finishes.
                try:
                    self.load_splits(read_existing(self.splits_path))
                except (OSError, ValueError):
                    self.error = 'Review split coverage unavailable'
            self.read_trades()
            self.read_searches()
            self.read_focus()
        except Exception:
            self.db.close()
            raise

    def setup_storage(self):
        self.db.row_factory = sqlite3.Row
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.executescript('''
            CREATE TABLE IF NOT EXISTS windows (
                symbol TEXT PRIMARY KEY, start TEXT NOT NULL, end TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS trade_markers (
                account TEXT NOT NULL, order_id TEXT NOT NULL, symbol TEXT NOT NULL, side TEXT NOT NULL,
                ts INTEGER NOT NULL, day TEXT NOT NULL, PRIMARY KEY(account,order_id,symbol,side));
            CREATE TABLE IF NOT EXISTS searches (symbol TEXT PRIMARY KEY, through TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        ''')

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

    def load_splits(self, snapshot):
        if not snapshot or any(start < snapshot['start_date'] or end > snapshot['end_date']
                               for start, end in self.windows.values()):
            raise ValueError('Review is waiting for Massive split coverage')
        factors = split_factors(snapshot)
        for symbol in self.windows:
            ticker = symbol.removesuffix('.US')
            if self.factors is None or self.factors.get(ticker) != factors.get(ticker):
                self.intraday_versions[symbol] += 1
        self.factors = factors

    async def prepare(self, target):
        snapshot = await asyncio.to_thread(read_existing, self.splits_path)
        if not snapshot or snapshot['end_date'] < target:
            raise ValueError('Review is waiting for Massive split coverage')
        self.load_splits(snapshot)
        self.floor = max(shift_year(target, -2), snapshot['start_date'])
        self.target, self.error = target, None
        self.errors.clear()
        self.more = True
        self.changed()

    def next_batch(self):
        # Windows bound what Review shows, including older history kept across restarts.
        # Only the shared Alpaca store decides which stock-days need a request.
        batches = defaultdict(list)
        for symbol in sorted(self.symbols - self.errors.keys()):
            events = self.trades.get(symbol, [])[:1] + self.focus.get(symbol, [])[:1]
            if events:
                latest = max(date.fromisoformat(event['day']) for event in events)
                end = min(self.target, latest + timedelta(days=self.post_event_days))
            else:
                end = min(self.target, self.searches[symbol])
            saved = self.windows.get(symbol)
            start = saved[1] + DAY if saved else self.floor
            if start <= end:
                batches[symbol not in self.urgent, saved is None, start, end].append(symbol)
        if batches:
            key = min(batches)
            return batches[key], *key[2:]
        self.more = False

    async def fill_next(self):
        batch = self.next_batch()
        if not batch:
            return
        symbols, start, end = batch
        self.job = symbols[0] if len(symbols) == 1 else f'{len(symbols)} symbols'
        self.changed()
        try:
            if self.bars_path.resolve().parent != alpaca.ROOT or not alpaca.main_checkout():
                raise ValueError('Use the main Torque checkout to prepare Alpaca history')
            report = await asyncio.to_thread(alpaca.ensure, symbols, start, end, '5m', stop=self.stop)
            if report['remaining']:
                return
            with self.db:
                self.db.executemany("""INSERT INTO windows VALUES (?,?,?)
                    ON CONFLICT(symbol) DO UPDATE SET end=excluded.end""",
                    ((s, str(start), str(end)) for s in symbols))
            for s in symbols:
                self.windows[s] = (self.windows[s][0] if s in self.windows else start, end)
                self.intraday_versions[s] += 1
                self.urgent.discard(s)
        except (ValueError, OSError, sqlite3.Error) as error:
            log.warning('Review Alpaca history failed: %s', error)
            for s in symbols:
                self.errors[s] = 'Alpaca history unavailable'
        finally:
            self.job = None
            self.changed()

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
        if period not in INTRADAY:
            raise ValueError('Invalid Review period')
        if symbol not in self.windows or self.factors is None:
            return dict(revision=revision, active=None, indicator_preview={}, bars=[], indicators={}), None, None
        days = self.calendar.days(*self.windows[symbol])
        factors = self.factors.get(symbol.removesuffix('.US'), ())
        chart, covered, count = read_intraday(self.bars_path, symbol, period, self.calendar, days, factors, revision)
        warning = None
        if covered < len(days):
            warning = f'Alpaca: {covered}/{len(days)} sessions queried'
        elif not count:
            warning = 'No Alpaca history'
        return chart, None, warning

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
        self.stop.set()
        self.db.close()
