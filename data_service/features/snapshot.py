"""One closed cross section. Coverage is checked against sessions, not row counts."""
from datetime import date, datetime

import pandas as pd

from .facts import structure
from ..calendar import ET
from ..indicators import add_indicators, return_from_low


WINDOWS = (21, 63, 126)


def sessions(calendar, value):
    day = date.fromisoformat(value)
    return tuple(calendar.grid(d, '1d')[0][0] for d in (*calendar.previous_days(day, 267), day))


def coverage(bars, expected):
    count = 0
    for bar, stamp in zip(reversed(bars), reversed(expected)):
        if bar.ts != stamp:
            break
        count += 1
    return count


def returns(bars, expected):
    count = coverage(bars, expected)
    return {str(n): 100*(bars[-1].close/bars[-1-n].close-1) for n in WINDOWS if count > n}


def market_ranks(changes):
    ranks = {symbol: {} for symbol in changes}
    counts = {}
    for window in WINDOWS:
        key = str(window)
        members = sorted((s for s in changes if key in changes[s]), key=lambda s: (-changes[s][key], s))
        counts[key] = len(members)
        for rank, symbol in enumerate(members, 1):
            ranks[symbol][key] = rank
    return ranks, counts


def feature_row(bars, expected, *, market=None):
    frame = add_indicators(pd.DataFrame({key: [getattr(b, key) for b in bars]
                                        for key in ('high', 'low', 'close')}))
    dates = [datetime.fromtimestamp(b.ts, ET).date().isoformat() for b in bars]
    count = coverage(bars, expected)
    facts = structure(bars, frame, dates, count)
    result = {key: (float(frame[key].iat[-1]) if len(bars) >= period else None)
              for key, period in [('ema10', 10), ('ema20', 20), ('sma50', 50), ('atr20', 20)]}
    result.update(return_from_low(frame))
    averages = [result[k] for k in ('ema10', 'ema20', 'sma50')]
    result['ma_arrangement'] = ('missing' if None in averages else 'others' if len(set(averages)) < 3
                                else 'under50' if max(averages) == averages[2]
                                else 'straddle' if min(averages) != averages[2]
                                else 'ema10_lead' if averages[0] > averages[1] else 'ema20_lead')
    result['extended_k'] = ((bars[-1].close-max(averages[:2]))/facts['atr'] if facts['atr'] else None)
    result['facts'] = facts
    if market is None:
        facts['returns'] = returns(bars, expected)
    else:
        changes, ranks = market
        facts.update(returns=changes, ranks=ranks)
        facts['previous'] = (structure(bars[:-1], frame.iloc[:-1], dates[:-1], count-1, position_only=True)
                             if count >= 87 else None)
    return result
