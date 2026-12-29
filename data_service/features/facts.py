"""Completed-day facts. Indices are private; all persisted coordinates use session dates."""
from math import fsum
from statistics import median


def pivots(values, *, high=False, start=2):
    """Strict two-sided extrema. The final two centres cannot yet be observed."""
    sign = 1 if high else -1
    return [p for p in range(max(2, start), len(values)-2)
            if all(sign*(values[p]-values[q]) > 0 for q in (p-2, p-1, p+1, p+2))]


def high_context(high, dates, close, coverage):
    """A short contiguous series has a visible high. An interior gap has no reliable high."""
    span = min(252, len(high))
    if not span or coverage < span:
        return None
    peak = max(range(len(high)-span, len(high)), key=lambda k: (high[k], k))
    price = high[peak]
    return dict(day=dates[peak], price=price, sessions=span, drawdown=100*(1-close/price))


def recent_high(high, dates, close, atr, coverage):
    start = len(high) - coverage
    visible = None
    for k in range(len(high)-1, max(start, len(high)-15)-1, -1):
        if k <= start or high[k] <= max(high[max(start, k-252):k]):
            continue
        event = dict(day=dates[k], price=high[k], age=len(high)-1-k,
                     distance=(high[k]-close)/atr if atr else None)
        if k-start >= 252:
            return dict(hit=True, **event)
        if visible is None:
            visible = event
    return dict(hit=False if coverage >= 267 else None, visible=visible)


def segment(high, low, close, dates, coverage):
    if coverage < 86:
        return {'state': 'unknown', 'reason': 'Incomplete peak window'}
    t = len(high)-1
    j = next((k for k in range(t-1, t-66, -1) if high[k] > max(high[k-20:k])), None)
    if j is None:
        return {'state': 'absent'}
    if j-63 < len(high)-coverage:
        return {'state': 'unknown', 'reason': 'Incomplete run window'}
    i = min(range(j-63, j), key=lambda k: (low[k], -k))
    floor = min(range(j+1, t+1), key=lambda k: (low[k], -k))
    cleared = next((dates[k] for k in range(j+1, t+1) if close[k] > high[j]), None)
    height = high[j]-low[i]
    return dict(state='cleared' if cleared else 'active', cleared=cleared,
                start=dates[i], low=low[i], peak=dates[j], high=high[j], age=t-j,
                floor=low[floor], floor_day=dates[floor], run=100*(high[j]/low[i]-1),
                depth=100*(high[j]-low[floor])/height if height > 0 else None)


def lows(low, dates, j):
    points = pivots(low, start=j+1)
    pair = None
    if len(points) >= 2:
        a, b = (low[k] for k in points[-2:])
        pair = 'HL' if b > a else 'LL' if b < a else 'Equal'
    cut = next((dates[k] for k in range(points[-1]+1, len(low))
                if low[k] < low[points[-1]]), None) if points else None
    return dict(points=[dict(day=dates[p], price=low[p], confirmed=dates[p+2]) for p in points[-2:]],
                pair=pair, undercut=cut, valid=pair == 'HL' and not cut,
                block=min(low[-5:]) > min(low[-10:-5]) if len(low)-1-j >= 10 else None)


def tightness(high, low, tr, age, atr):
    return dict(width3=(max(high[-3:])-min(low[-3:]))/atr if age >= 3 else None,
                width5=(max(high[-5:])-min(low[-5:]))/atr if age >= 5 else None,
                last_tr=median(tr[-5:]) if age >= 5 else None,
                prev_tr=median(tr[-10:-5]) if age >= 10 else None)


def interaction(close, low, line, dates, start):
    previous = None
    lost = reclaimed = None
    for k in range(start, len(close)):
        if close[k] == line[k]:
            continue
        above = close[k] > line[k]
        if previous is True and not above:
            lost, reclaimed = dates[k], None
        elif previous is False and above:
            reclaimed = dates[k]
        previous = above
    delta = close[-1]-line[-1]
    old = close[-2]-line[-2]
    wick = low[-1] <= line[-1] < close[-1]
    approaching = old > 0 and ((close[-1] <= close[-2] and 0 <= delta < old) or wick)
    return dict(lost=lost, reclaimed=reclaimed, wick=wick, approaching=approaching)


def levels(bars, high, low, close, dates, run, lines, atr):
    """Keep origins distinct. Contact is neither support nor overhead."""
    result = []
    missing = []
    c = close[-1]

    def add(source, k, price, family, bottom=None, **meta):
        side = 'below' if price < c else 'above' if (bottom if bottom is not None else price) > c else 'contact'
        result.append(dict(source=source, day=dates[k], price=price, family=family, side=side,
                           bottom=bottom, distance=(price-c)/atr, **meta))

    for name, line in lines.items():
        if line['change'] > 0 and name != 'sma50' and line['price'] <= c:
            add(name.upper(), -1, line['price'], 'ema')
        if line['change'] < 0 and name != 'ema10' and line['price'] >= c:
            add(name.upper(), -1, line['price'], 'ma')
    for key, label in [('start', 'Run AVWAP'), ('peak', 'Peak AVWAP')]:
        anchor = dates.index(run[key])
        span = bars[anchor:]
        if any(b.turnover is None or b.volume <= 0 for b in span):
            missing.append(label)
            continue
        price = fsum(b.turnover for b in span) / sum(b.volume for b in span)
        add(label, anchor, price, 'avwap', age=len(span)-1)
    for p in pivots(high, high=True, start=len(high)-60):
        h = high[p]
        crossed = next((k for k in range(len(close)-2, p+2, -1)
                        if close[k-1] <= h < close[k]), None)
        if crossed is not None and min(close[crossed:]) >= h:
            add('Prior High', p, h, 'high', confirmed=dates[p+2], crossed=dates[crossed])
        elif max(close[p+1:]) <= h and dates[p] != run['peak']:
            add('Prior High', p, h, 'high', confirmed=dates[p+2])
    for k in range(max(1, len(low)-60), len(low)-1):
        if low[k] > high[k-1]:
            top = min(low[k:])
            if top > high[k-1]:
                add('Gap', k, top, 'gap', bottom=high[k-1])
    return dict(points=result, missing=missing)


def structure(bars, indicators, dates, coverage, *, position_only=False):
    high, low, close = ([getattr(b, key) for b in bars] for key in ('high', 'low', 'close'))
    atr = float(indicators.atr20.iat[-1]) if coverage >= 20 else None
    lines = {}
    for key, period in [('ema10', 10), ('ema20', 20), ('sma50', 50)]:
        values = indicators[key].tolist()
        change = values[-1]-values[-6] if coverage >= period+5 else None
        line = lines[key] = dict(price=values[-1] if coverage >= period else None, change=change)
        if not position_only and change is not None and key != 'sma50':
            line.update(interaction(close, low, values, dates, max(period-1, len(close)-coverage)))
    ma50 = lines['sma50']
    weak = (ma50['change'] < 0 and max(close[-1], lines['ema10']['price'], lines['ema20']['price']) <
            ma50['price']) if ma50['change'] is not None else None
    run = segment(high, low, close, dates, coverage)
    result = dict(through=dates[-1], coverage=coverage, close=close[-1], atr=atr, lines=lines, run=run)
    if position_only:
        return result
    result.update(weak=weak, high_context=high_context(high, dates, close[-1], coverage),
                  recent=recent_high(high, dates, close[-1], atr, coverage))
    if 'age' in run and atr and atr > 0:
        result.update(lows=lows(low, dates, len(bars)-1-run['age']),
                      tight=tightness(high, low, indicators.tr.tolist(), run['age'], atr),
                      levels=levels(bars, high, low, close, dates, run, lines, atr))
    return result
