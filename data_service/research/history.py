"""Read evidence ending at the frozen Daily cutoff, without contacting a provider."""
from __future__ import annotations

import json
import time
from contextlib import closing
from datetime import date, datetime, timedelta
from itertools import groupby

import pandas as pd

from ..alpaca import read_adjusted
from ..calendar import ET, TradingCalendar
from ..indicators import add_indicators, ema_step
from ..massive.history import checked_history
from ..storage import aggregate_bar, bar_row, connect_readonly
from .market import normalize


def local(ts):
    return datetime.fromtimestamp(ts, ET)


def weekly(rows, calendar, target):
    for _, group in groupby(rows, lambda r: local(r['time']).date().isocalendar()[:2]):
        parts = list(group)
        first = local(parts[0]['time']).date()
        monday = first - timedelta(days=first.weekday())
        days = calendar.days(monday, monday + timedelta(days=6))
        yield dict(**aggregate_bar(parts[0]['time'], parts), through=str(local(parts[-1]['time']).date()),
                   partial=days[-1] > target, missing=sum(d <= target for d in days) - len(parts))


def daily(paths, metadata, symbol, period, calendar, target, limit, anchor=None, ema=None):
    cutoff, _ = calendar.grid(target, '1d')[0]
    with closing(connect_readonly(paths.daily_db)) as db:
        db.execute('BEGIN')
        current = dict(db.execute('SELECT key,value FROM metadata'))
        if any(current[k] != metadata[k] for k in ('input_revision', 'adjustment')):
            raise ValueError('Daily revision changed. Use saved evidence or build a new snapshot.')
        bars = checked_history(db, symbol, cutoff, calendar, int(time.time()), 1000, paths.root / 'invalid_ohlc.jsonl')
    rows = [bar_row(b) for b in bars]
    dates = [local(b.ts).date() for b in bars]
    info = dict(source='massive_daily', adjustment=metadata['adjustment'], revision=metadata['input_revision'],
                samples=len(bars), start=str(dates[0]) if dates else None, last=str(dates[-1]) if dates else None,
                present_on_target=bool(dates and dates[-1] == target))
    if anchor:
        start = date.fromisoformat(anchor)
        if start not in dates or start > target:
            raise ValueError('Anchor requires an observed Daily bar through T')
        segment = bars[dates.index(start):]
        volume = sum(b.volume for b in segment)
        complete = len(segment) == len(calendar.days(start, target)) and all(b.turnover is not None for b in segment)
        info['avwap'] = dict(anchor=anchor, samples=len(segment), volume=volume,
                             price=sum(b.turnover for b in segment) / volume if volume and complete else None)
    if rows and period == '1w':
        rows = list(weekly(rows, calendar, target))
    elif rows:
        frame = add_indicators(pd.DataFrame(rows))
        for i, row in enumerate(rows):
            for key, n in [('ema10', 10), ('ema20', 20), ('sma50', 50), ('atr20', 20)]:
                row[key] = float(frame[key].iat[i]) if i >= n-1 else None
        for n in sorted(set(ema or ()) - {10, 20}):
            value = None
            for i, row in enumerate(rows):
                value = ema_step(value, row['close'], n)
                row[f'ema{n}'] = value if i >= n-1 else None
        swings = []
        for i in range(2, len(rows)-2):
            for key, sign in [('high', 1), ('low', -1)]:
                value = rows[i][key]
                if all(sign * (value - rows[j][key]) > 0 for j in (i-2, i-1, i+1, i+2)):
                    swings.append(dict(kind=key, price=value, day=str(dates[i]), confirmed=str(dates[i+2])))
        info['swings'] = [s for s in swings if s['confirmed'] >= str(dates[-limit:][0])]
    info['available'] = len(rows)
    if rows:
        start = local(rows[-limit:][0]['time']).date()
        info['missing_days'] = sorted(map(str, set(calendar.days(start, target)) - set(dates)))
    return info, rows[-limit:]


def frozen_sip(folder, symbol, day):
    path = folder / 'sip' / str(day) / (symbol + '.json')
    if not path.exists():
        raise ValueError(f'No frozen SIP data for {symbol} on {day}. Request sip explicitly.')
    payload = json.loads(path.read_text())
    if (payload['symbol'], payload['day'], payload['feed'], payload['adjustment']) != (symbol, str(day), 'sip', 'split'):
        raise ValueError('Intraday source mismatch')
    rows = payload.pop('bars')
    return payload, {row['time']: row for row in rows}


def intraday(paths, folder, symbol, period, calendar, target, sessions, source):
    if source not in ('sip', 'alpaca'):
        raise ValueError('Choose alpaca or sip for intraday bars')
    days = (*calendar.previous_days(target, sessions-1), target) if sessions > 1 else (target,)
    result, coverage = [], []
    if source == 'alpaca':
        data = read_adjusted(symbol, days[0], target, '5m', paths=paths)
        by_time = {row['time']: row for row in data['bars']}
    for day in days:
        grid = [ts for ts, _ in calendar.grid(day, '5m')]
        if source == 'alpaca':
            meta = dict(symbol=symbol, day=str(day), feed='sip', basis=data['basis'],
                        factor=data['factors'].get(str(day)), queried=str(day) not in data['missing'])
            bars = {ts: by_time[ts] for ts in grid if ts in by_time}
        else:
            meta, bars = frozen_sip(folder, symbol, day)
        missing = [local(ts).strftime('%H:%M') for ts in grid if ts not in bars]
        coverage.append(dict(**meta, expected=len(grid), received=len(bars), missing=missing))
        if period == '5m':
            result.extend(bars[t] for t in grid if t in bars)
        else:
            incomplete = []
            for start, end in calendar.grid(day, '1h'):
                slots = range(start, end, 300)
                if all(t in bars for t in slots):
                    result.append(aggregate_bar(start, [bars[t] for t in slots]))
                else:
                    incomplete.append(local(start).strftime('%H:%M'))
            coverage[-1]['incomplete_hours'] = incomplete
    adjustment = data['adjustment'] if source == 'alpaca' else 'split'
    return dict(source=source, adjustment=adjustment, coverage=coverage), result


def history(paths, metadata, ticker, period='1d', *, limit=None, sessions=None, source=None, anchor=None, ema=None):
    calendar = TradingCalendar()
    target = date.fromisoformat(metadata['date'])
    symbol = normalize(ticker)
    if ema and (period != '1d' or any(not 1 <= n <= 1000 for n in ema)):
        raise ValueError('Extra EMAs require Daily periods from 1 to 1000')
    if period in ('1d', '1w'):
        if source or sessions is not None or (limit is not None and limit < 1):
            raise ValueError('Daily and weekly use Massive and a positive limit')
        info, rows = daily(paths, metadata, symbol, period, calendar, target, limit or 60, anchor, ema)
    elif period in ('5m', '1h'):
        if limit is not None or anchor or (sessions is not None and sessions < 1):
            raise ValueError('Intraday uses positive sessions, without limit or anchor')
        folder = paths.research_dir / metadata['snapshot_id']
        info, rows = intraday(paths, folder, symbol, period, calendar, target, sessions or 1, source)
    else:
        raise ValueError('Unsupported period')
    columns = list(rows[0]) if rows else []
    for row in rows:
        stamp = local(row['time'])
        row['time'] = str(stamp.date()) if period in ('1d', '1w') else stamp.isoformat(timespec='minutes')
    return dict(symbol=symbol, period=period, **info, columns=columns, rows=[[r[k] for k in columns] for r in rows])


def brief_daily(result, count):
    """Project a Daily evidence slice for reading. Keep original prices and evidence intact."""
    if result['period'] != '1d' or count < 1:
        raise ValueError('Brief view requires a positive Daily bar count')
    rows = [dict(zip(result['columns'], row)) for row in result['rows']]
    fields = ['time', 'open', 'high', 'low', 'close', 'volume']
    info = {k: v for k, v in result.items() if k not in ('columns', 'rows', 'swings', 'revision')}
    info.update(slice_count=len(rows), columns=fields, rows=[[r[k] for k in fields] for r in rows[-count:]])
    older = rows[:-count]
    if older:
        info['earlier'] = dict(start=older[0]['time'], through=older[-1]['time'])
        for field, operation in [('high', max), ('low', min)]:
            extreme = operation(older, key=lambda r: r[field])
            info['earlier'][field] = dict(day=extreme['time'], price=extreme[field])
    if rows:
        info['latest'] = {k: v for k, v in rows[-1].items() if k.startswith(('ema', 'sma', 'atr'))}
    return info
