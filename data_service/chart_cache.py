"""One candle view: today's SDK values, overlaid by authoritative closed history."""
from __future__ import annotations

import time
from datetime import datetime
from itertools import groupby
import math
import pandas as pd

from .calendar import ET
from .indicators import closed_series, preview, daily_summary, turnover_comparison, true_range, wilder_atr
from .storage import Bar, aggregate_bar, bar_row


def volume_mode(symbol: str) -> str:
    return 'shares' if symbol.startswith('.') else 'turnover'


class ChartCache:
    def __init__(self, store, calendar, clock=time.time):
        self.store, self.calendar, self.now = store, calendar, clock
        self.live, self.live_revisions = {}, {}
        self.history, self.dependencies, self.summaries = {}, {}, {}
        self.trade_atrs = {}
        self.revision = 0

    def apply_candle(self, symbol, tf, row):
        return self.apply_candles(symbol, tf, [row])

    def apply_candles(self, symbol, tf, rows, *, replace=False):
        key, now = (symbol, tf), int(self.now())
        previous = self.live.get(key, {})
        incoming = {row['time']: row for row in rows}
        if not replace and len(incoming) == 1:
            ts, row = next(iter(incoming.items()))
            if self.calendar.bar_end(ts, tf) > now:
                if previous.get(ts) == row:
                    return False
                self.live.setdefault(key, {})[ts] = row
                return True
        updated = incoming if replace else previous | incoming
        if updated == previous:
            return False
        self.live[key] = updated
        closed_before = {ts: row for ts, row in previous.items() if self.calendar.bar_end(ts, tf) <= now}
        closed_after = {ts: row for ts, row in updated.items() if self.calendar.bar_end(ts, tf) <= now}
        if closed_before != closed_after:
            self.live_revisions[key] = self.live_revisions.get(key, 0) + 1
        return True

    def new_day(self):
        self.live.clear()
        self.live_revisions.clear()
        self.dependencies.clear()

    def remove(self, symbol):
        for cache in (self.live, self.live_revisions, self.history, self.dependencies, self.summaries, self.trade_atrs):
            for key in list(cache):
                if key == symbol or isinstance(key, tuple) and key[0] == symbol:
                    cache.pop(key)

    def closed(self, symbol, tf):
        key, now = (symbol, tf), int(self.now())
        if tf == '1m':
            now = min(now, self.calendar.minute_cutoff(now))
        target = self.calendar.latest_closed(tf, now)
        source = self.closed(symbol, '30m') if tf == '1h' else None
        dependency = ((source[0], target) if source is not None else
                      (self.store.revisions.get(key, 0), self.live_revisions.get(key, 0), target))
        if self.dependencies.get(key) != dependency:
            if source is not None:
                rows = list(self._closed_hours(source[1], now))
            else:
                today = datetime.fromtimestamp(now, ET).date()
                merged = {ts: row for ts, row in self.live.get(key, {}).items()
                          if datetime.fromtimestamp(ts, ET).date() == today and self.calendar.bar_end(ts, tf) <= now}
                merged.update((bar.ts, bar_row(bar)) for bar in self.store.window(symbol, tf))
                rows = [dict(merged[ts]) for ts in sorted(merged)]
            previous = self.history.get(key)
            volume_field = 'volume' if volume_mode(symbol) == 'shares' else 'turnover'
            base = closed_series(rows, tf, self.calendar, previous[1] if previous else None, volume_field=volume_field)
            if base is not None:
                self.revision += 1
                bars = [Bar(symbol, tf, row['time'], row['open'], row['high'], row['low'],
                            row['close'], row['volume'], row.get('turnover')) for row in rows]
                self.history[key] = self.revision, rows, base, bars
            self.dependencies[key] = dependency
        return self.history[key]

    def _closed_hours(self, rows, now):
        for day, session_rows in groupby(rows, key=lambda row: datetime.fromtimestamp(row['time'], ET).date()):
            halves = {row['time']: row for row in session_rows}
            for start, end in self.calendar.grid(day, '1h'):
                if end > now:
                    break
                parts = [halves.get(ts) for ts in range(start, end, 30 * 60)]
                if all(parts):
                    yield aggregate_bar(start, parts)

    def forming(self, symbol, tf, now):
        if tf == '1m' and now >= self.calendar.minute_cutoff(now):
            return None
        start = self.calendar.active_start(tf, now)
        row = self._forming_hour(symbol, start, now) if tf == '1h' else self.live.get((symbol, tf), {}).get(start)
        return {**row, 'provisional': True} if row is not None else None

    def _forming_hour(self, symbol, start, now):
        if start is None:
            return None
        half_start = self.calendar.active_start('30m', now)
        active = self.live.get((symbol, '30m'), {}).get(half_start)
        if half_start == start:
            return active
        _, halves, _, _ = self.closed(symbol, '30m')
        if not halves or halves[-1]['time'] != start:
            return None
        parts = [halves[-1], active] if active is not None else [halves[-1]]
        return aggregate_bar(start, parts)

    def chart(self, symbol, tf, now, known_revision=None):
        revision, rows, base, _ = self.closed(symbol, tf)
        active = self.forming(symbol, tf, now)
        if active:
            active['turnover_comparison'] = turnover_comparison(active, tf, self.calendar, base['turnover_context'])
        result = {'symbol': symbol, 'timeframe': tf, 'revision': revision,
                  'active': active, 'indicator_preview': preview(base, active),
                  **({'volume_mode': 'shares'} if volume_mode(symbol) == 'shares' else {})}
        if known_revision != revision:
            result.update(bars=rows, indicators=base['series'])
        return result

    def summary(self, symbol, now):
        revision, _, _, bars = self.closed(symbol, '1d')
        key = revision, self.calendar.latest_closed('1d', now)
        if symbol not in self.summaries or self.summaries[symbol][0] != key:
            self.summaries[symbol] = key, daily_summary(bars, self.calendar, now)
        return self.summaries[symbol][1]

    def trade_reference(self, symbol, now):
        """Same Daily EMA as the chart; ATR excludes today's session, even after close."""
        revision, rows, base, _ = self.closed(symbol, '1d')
        day = datetime.fromtimestamp(now, ET).date()
        key = revision, day
        if symbol not in self.trade_atrs or self.trade_atrs[symbol][0] != key:
            previous = [row for row in rows if datetime.fromtimestamp(row['time'], ET).date() < day]
            value = wilder_atr(true_range(pd.DataFrame(previous))).iloc[-1] if len(previous) >= 20 else None
            self.trade_atrs[symbol] = key, float(value) if value is not None and math.isfinite(value) else None
        latest = preview(base, self.forming(symbol, '1d', now))
        result = {'atr20': self.trade_atrs[symbol][1]}
        for period in (10, 20):
            name = f'ema{period}'
            points = base['series'][name]
            result[name] = latest[name]['value'] if name in latest else points[-1]['value'] if points else None
        return result

    def cached_daily(self, symbol, now):
        # closed() and trade_reference() can load history or build a missing ATR.
        key = symbol, '1d'
        dependency = (self.store.revisions.get(key, 0), self.live_revisions.get(key, 0),
                      self.calendar.latest_closed('1d', now))
        return self.history[key] if self.dependencies.get(key) == dependency else None

    def cached_trade_reference(self, symbol, now, daily):
        history = self.cached_daily(symbol, now)
        if history is None:
            return {}
        revision, _, base, _ = history
        result = {}
        atr = self.trade_atrs.get(symbol)
        if atr and atr[0] == (revision, datetime.fromtimestamp(now, ET).date()) and atr[1] is not None:
            result['atr20'] = atr[1]
        latest = preview(base, daily)
        for name in ('ema10', 'ema20'):
            points = base['series'][name]
            if name in latest:
                result[name] = latest[name]['value']
            elif points:
                result[name] = points[-1]['value']
        return result
