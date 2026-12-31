"""Scan reads completed Alpaca sessions through the selected Massive day."""
import asyncio
import logging
import sqlite3
from contextlib import closing
from datetime import date, datetime
from functools import lru_cache
from threading import Event

from . import alpaca
from .calendar import ET
from .intraday_history import covered_sessions, read_intraday
from .storage import connect_readonly

log = logging.getLogger(__name__)


class ScanIntraday:
    def __init__(self, paths, calendar):
        self.path = paths.alpaca_db
        self.splits = paths.splits_file
        self.calendar = calendar
        self.signature = None
        self.checked = set()
        self.versions = {}
        self.coverage = {}
        self.task = self.target = self.error = None
        self.stop = Event()
        self.revision = 0
        self.chart = lru_cache(maxsize=12)(self._chart)
        self.events = lru_cache(maxsize=2)(lambda start, end, version: alpaca.split_events(self.splits, start, end))

    def start(self, end):
        return self.calendar.previous_days(end, 49)[0]

    def refresh(self, value, symbols):
        # Coverage is append-only and committed with the bars. A WAL change (even
        # from Review or the CLI) only warrants checking the selected 50 sessions.
        def stamp(path):
            try:
                return path.stat().st_mtime_ns
            except OSError:
                return None

        signature = value, stamp(self.splits), stamp(self.path), stamp(self.path.with_name(self.path.name + '-wal'))
        if self.signature != signature:
            if not self.signature or self.signature[:2] != signature[:2]:
                self.coverage.clear()
                self.versions.clear()
            self.signature = signature
            self.revision += 1
            self.checked.clear()
        missing = set(symbols) - self.checked
        if not missing:
            return
        counts = {}
        if signature[2] is not None:
            start = str(self.start(date.fromisoformat(value)))
            try:
                with closing(connect_readonly(self.path, timeout=0)) as db:
                    counts = {s: covered_sessions(db, s, start, value) for s in missing}
            except sqlite3.Error:
                # A new store may still be opening. Retry on the next list update.
                return
        for symbol in missing:
            count = counts.get(symbol, 0)
            if self.coverage.get(symbol) != count:
                self.coverage[symbol] = count
                self.versions[symbol] = self.revision
        self.checked.update(missing)

    @property
    def loading(self):
        return self.task is not None and not self.task.done()

    async def prepare(self, core, extra, end):
        # Review refresh also runs the Daily pipeline. Reuse the same Scan work.
        target = end, core | extra
        if target == self.target and (self.loading or not self.error):
            return
        if self.loading:
            await self.task
        self.target, self.error = target, None
        self.task = asyncio.create_task(self._prepare(core, extra, end))

    async def _prepare(self, core, extra, end):
        for symbols in (core, extra):
            if not symbols or self.stop.is_set():
                continue
            try:
                await asyncio.to_thread(alpaca.ensure, symbols, self.start(end), end, '5m', stop=self.stop)
            except Exception:
                log.exception('Alpaca Scan preparation failed')
                self.error = 'Alpaca download failed'

    def _chart(self, symbol, value, period, revision):
        empty = {'revision': revision, 'active': None, 'indicator_preview': {}, 'bars': [], 'indicators': {}}
        try:
            if not self.path.is_file():
                return empty, None, 'No Alpaca history'
            end = date.fromisoformat(value)
            start = self.start(end)
            factors = self.events(start, end, self.splits.stat().st_mtime_ns).get(symbol.removesuffix('.US'), ())
            days = self.calendar.days(start, end)
            chart, covered, count = read_intraday(self.path, symbol, period, self.calendar, days, factors, revision)
            if not count:
                return empty, None, 'No Alpaca history'
            expected = sum(len(self.calendar.grid(day, '5m')) for day in days)
            warning = None
            if covered < len(days) or count < expected:
                last = datetime.fromtimestamp(chart['as_of'], ET).strftime('%Y-%m-%d %H:%M')
                warning = (f'Alpaca through {last} ET · {covered}/{len(days)} sessions queried · '
                           f'{count}/{expected} regular 5m bars')
            return chart, None, warning
        except (OSError, sqlite3.Error, ValueError) as exc:
            log.warning('Scan intraday unavailable for %s: %s', symbol, exc)
            return empty, None, 'Alpaca history unavailable'
