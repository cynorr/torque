"""Closed Regular charts from unadjusted five-minute bars."""
from bisect import bisect_left
from contextlib import closing
from datetime import datetime
from itertools import groupby
import time

from .calendar import ET
from .indicators import closed_series
from .massive.build import round_volume
from .massive.splits import split_factor
from .storage import Bar, aggregate_bar, bar_row, connect_readonly


def session_day(ts):
    return datetime.fromtimestamp(ts, ET).date()


def derive_bars(rows, calendar, factors, period):
    now = int(time.time())
    for day, daily_rows in groupby(rows, key=lambda row: session_day(row[1])):
        parts = []
        for symbol, ts, opened, high, low, closed, volume, vwap in daily_rows:
            parts.append({'time': ts, 'open': opened, 'high': high, 'low': low, 'close': closed,
                          'volume': volume, 'turnover': vwap * volume if vwap and vwap > 0 else None})
        times = [part['time'] for part in parts]
        factor = split_factor(factors, day.isoformat())
        for start, end in calendar.grid(day, period):
            left, right = bisect_left(times, start), bisect_left(times, end)
            if left == right:
                continue
            row = aggregate_bar(start, parts[left:right])
            bar = Bar(symbol, period, start, *(row[key] * factor for key in ('open', 'high', 'low', 'close')),
                      round_volume(row['volume'] / factor), row['turnover'])
            bar.validate(calendar, now)
            yield bar_row(bar)


def covered_sessions(db, symbol, start, end):
    return db.execute("SELECT count(*) FROM coverage WHERE symbol=? AND timeframe='5m' AND day BETWEEN ? AND ?",
                      (symbol, start, end)).fetchone()[0]


def read_intraday(path, symbol, period, calendar, days, factors, revision):
    """Read one consistent Alpaca window and adjust after aggregating raw volume."""
    with closing(connect_readonly(path)) as db:
        db.execute('BEGIN')
        covered = covered_sessions(db, symbol, str(days[0]), str(days[-1]))
        raw = db.execute('SELECT symbol,ts,open,high,low,close,volume,vwap FROM raw_5m '
                         'WHERE symbol=? AND ts>=? AND ts<? ORDER BY ts',
                         (symbol, calendar.session(days[0])[0], calendar.session(days[-1])[1])).fetchall()
    rows = list(derive_bars(raw, calendar, factors, period))
    chart = {'revision': revision, 'active': None, 'indicator_preview': {}, 'bars': rows, 'indicators': {}}
    if raw:
        chart['as_of'] = calendar.bar_end(raw[-1]['ts'], '5m')
        chart['indicators'] = closed_series(rows, period, calendar)['series']
    return chart, covered, len(raw)
