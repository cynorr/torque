"""Scan reads completed Alpaca sessions through the selected Massive day."""
import asyncio
import logging
import sqlite3
from datetime import date, datetime
from functools import lru_cache
from threading import Event

from . import alpaca
from .calendar import ET
from .intraday_history import read_intraday

log = logging.getLogger(__name__)


class ScanIntraday:
    def __init__(self, paths, calendar):
        self.path = paths.alpaca_db
        self.splits = paths.splits_file
        self.calendar = calendar
        self.task = self.error = self.signature = None
        self.stop = Event()
        self.revision = 0
        self.chart = lru_cache(maxsize=12)(self._chart)
        self.events = lru_cache(maxsize=2)(lambda start, end, version: alpaca.split_events(self.splits, start, end))

    def start(self, end):
        return self.calendar.previous_days(end, 49)[0]

    def refresh(self):
        # The CLI can also commit new coverage while the app is open.
        files = (self.path, self.path.with_name(self.path.name + '-wal'), self.splits)
        if self.task and not self.task.done():
            return
        signature = []
        for path in files:
            try:
                stat = path.stat()
                signature.append(stat.st_mtime_ns if stat.st_size else 0)
            except OSError:
                signature.append(0)
        if signature != self.signature:
            self.signature = signature
            self.revision += 1

    def prepare(self, symbols, end):
        if not symbols or self.task and not self.task.done():
            return
        self.task = asyncio.create_task(self._prepare(symbols, end))

    async def _prepare(self, symbols, end):
        self.error = None
        try:
            await asyncio.to_thread(alpaca.ensure, symbols, self.start(end), end, '5m', stop=self.stop)
        except Exception as exc:
            log.warning('Alpaca Scan preparation failed: %s', exc)
            self.error = 'Alpaca download failed'
        finally:
            self.signature = None

    def _chart(self, symbol, value, period, revision):
        empty = {'revision': revision, 'active': None, 'indicator_preview': {}, 'bars': [], 'indicators': {}}
        try:
            if not self.path.is_file():
                return empty, None, self.error or 'No Alpaca history'
            end = date.fromisoformat(value)
            start = self.start(end)
            factors = self.events(start, end, revision).get(symbol.removesuffix('.US'), ())
            days = self.calendar.days(start, end)
            chart, covered, count = read_intraday(self.path, symbol, period, self.calendar, days, factors, revision)
            if not count:
                return empty, None, self.error or 'No Alpaca history'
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
