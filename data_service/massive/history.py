"""Shared Massive Daily publication and chart reads for Scan and Review."""
from contextlib import closing
from datetime import date
from functools import lru_cache
from pathlib import Path
import sqlite3

from .build import metadata
from ..indicators import closed_series, daily_summary
from ..storage import bar_row, connect_readonly, read_bars


def day_start(calendar, value):
    grid = calendar.grid(date.fromisoformat(value), '1d')
    if not grid:
        raise ValueError('Choose a trading date')
    return grid[0][0]


def latest_completed_date(path):
    value = metadata(path).get('completed_date')
    if not value:
        raise ValueError('Upstream daily database must publish metadata.completed_date')
    return value


def read_daily_chart(path, symbol, value, calendar):
    cutoff = day_start(calendar, value)
    with closing(connect_readonly(path, timeout=0)) as db:
        bars = read_bars(db, symbol, '1d', end=cutoff)
    rows = [bar_row(bar) for bar in bars]
    base = closed_series(rows, '1d', calendar)
    summary = daily_summary(bars, calendar, calendar.bar_end(cutoff, '1d'))
    return {'bars': rows, 'indicators': base['series'], 'active': None, 'indicator_preview': {}}, summary


class MassiveDaily:
    def __init__(self, path, calendar):
        self.path, self.calendar = Path(path), calendar
        self.completed_date, self.error = None, None
        self.revision = 0
        self._chart = lru_cache(maxsize=128)(self._read_chart)
        self.refresh()

    def refresh(self):
        """Re-read the publication after the bars stage ends, including failed builds."""
        was_published = self.completed_date is not None or self.error is not None
        self.completed_date, self.error = None, None
        try:
            if self.path.is_file():
                self.completed_date = date.fromisoformat(latest_completed_date(self.path)).isoformat()
            elif was_published:
                self.error = 'Massive Daily unavailable'
        except (OSError, ValueError, sqlite3.Error):
            self.error = 'Massive Daily unavailable'
        self.revision += 1
        self._chart.cache_clear()

    def _read_chart(self, symbol, value, revision):
        chart = {'revision': revision, 'active': None, 'indicator_preview': {}}
        try:
            data, summary = read_daily_chart(self.path, symbol, value, self.calendar)
        except (OSError, sqlite3.Error):
            return chart, None, 'Massive Daily unavailable'
        return {**chart, **data}, summary, None

    def chart(self, symbol, value, revision, known=None):
        if value is None:
            return {'revision': revision, 'active': None, 'indicator_preview': {}}, None, self.error
        chart, summary, warning = self._chart(symbol, value, revision)
        if known == revision and 'bars' in chart:
            chart = {key: val for key, val in chart.items() if key not in ('bars', 'indicators')}
        return chart, summary, warning

    def contains(self, symbol, value=None):
        cutoff = day_start(self.calendar, value) if value else 2**62
        with closing(connect_readonly(self.path, timeout=0)) as db:
            return db.execute("SELECT 1 FROM bars WHERE symbol=? AND timeframe='1d' AND ts<=? LIMIT 1",
                              (symbol, cutoff)).fetchone() is not None
