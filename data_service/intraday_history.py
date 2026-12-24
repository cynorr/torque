"""Closed Regular charts from unadjusted five-minute bars."""
from bisect import bisect_left
from datetime import datetime
from itertools import groupby

from .calendar import ET, INTRADAY
from .indicators import closed_series
from .massive.build import round_volume
from .massive.splits import split_factor
from .storage import Bar, aggregate_bar, bar_row, ohlc_comparison


def session_day(ts):
    return datetime.fromtimestamp(ts, ET).date()


def derive_bars(rows, calendar, factors, now, periods=INTRADAY):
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
        for period in periods:
            for start, end in calendar.grid(day, period):
                left, right = bisect_left(times, start), bisect_left(times, end)
                if left == right:
                    continue
                row = aggregate_bar(start, parts[left:right])
                bar = Bar(symbol, period, start, *(row[key] * factor for key in ('open', 'high', 'low', 'close')),
                          round_volume(row['volume'] / factor), row['turnover'])
                bar.validate(calendar, now)
                bars.append(bar)
    return bars, anomalies


def intraday_chart(bars, period, calendar, revision):
    rows = [bar_row(bar) for bar in bars]
    base = closed_series(rows, period, calendar)
    return {'revision': revision, 'active': None, 'indicator_preview': {},
            'bars': rows, 'indicators': base['series']}
