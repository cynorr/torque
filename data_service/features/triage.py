"""Manual Scan: trend admits, location selects, cross-sectional returns order."""
from math import ceil, fsum, inf

from .snapshot import WINDOWS, market_ranks

VERSION = 3
PEER_TOP = 10
MAX_DRAWDOWN = 25
RUN_PCT, MAX_DEPTH = 30, 50
BREAKOUT_DISTANCE, SUPPORT_DISTANCE = 1., .5
MIN_BASE, MIN_PULLBACK = 4, 2
ACTIVE = ('setups', 'etf')
FOLDED = ('waiting', 'unknown', 'no-setup')
SECTIONS = {'setups': 'Setups', 'etf': 'ETF', 'waiting': 'Waiting',
            'unknown': 'Unknown', 'no-setup': 'No Setup'}
PRIORITY = {key: i for i, key in enumerate(SECTIONS)}


def leader(ranks, counts):
    hits = [ranks.get(str(n)) <= ceil(counts[str(n)] * .02)
            for n in WINDOWS if ranks.get(str(n)) is not None]
    return True if any(hits) else False if len(hits) == len(WINDOWS) else None


def base_return(returns):
    """Equal-weight observed close-to-close returns, including negative periods."""
    return fsum(returns.values()) / len(returns) if len(returns) >= 2 else None


def position(facts):
    """Use the same location test for T and T−1. No today's anchors in yesterday's test."""
    run, a, c = facts['run'], facts['atr'], facts['close']
    if run['state'] == 'unknown' or not a:
        return None
    if run['state'] != 'active':
        return {'B': False, 'P': False}
    return {'B': run['age'] >= MIN_BASE and 0 <= run['high']-c <= BREAKOUT_DISTANCE*a,
            'P': run['age'] >= MIN_PULLBACK and any(
                line['change'] > 0 and 0 <= c-line['price'] <= SUPPORT_DISTANCE*a
                for key, line in facts['lines'].items() if key in ('ema10', 'ema20'))}


def routes(facts, previous):
    run, c, a = facts['run'], facts['close'], facts['atr']
    near = position(facts)
    b_wait = []
    if run['age'] < MIN_BASE:
        b_wait.append('Base forming')
    elif not near['B']:
        b_wait.append('Far from high')
    p_wait = []
    # Require approach and proximity on the same line. Keep both if both qualify.
    targets = {key.upper(): line['price'] for key, line in facts['lines'].items()
               if key in ('ema10', 'ema20') and line['change'] > 0 and line['approaching']
               and 0 <= c-line['price'] <= SUPPORT_DISTANCE*a}
    if run['age'] < MIN_PULLBACK:
        p_wait.append('First pullback day')
    elif not near['P']:
        p_wait.append('Await rising EMA')
    elif not targets:
        p_wait.append('No approach')

    def path(key, name, levels, wait):
        return dict(name=name, matched=not wait, levels=levels, reasons=wait,
                    new=not wait and previous is not None and not previous[key])

    return {'B': path('B', 'Breakout', {'High': run['high']}, b_wait),
            'P': path('P', 'Pullback', targets, p_wait)}


def pending(tier, *reasons):
    return dict(tier=tier, name=SECTIONS[tier], reasons=list(reasons), paths={})


def classify(facts, leader_hit, base, *, etf=False):
    high, ma = facts['high_context'], facts['lines']['sma50']
    if high is None or ma['change'] is None or base is None:
        reason = 'Incomplete high history' if high is None else 'Insufficient history'
        return dict(pending('unknown', reason), trend=None)
    wait = []
    if facts['close'] <= ma['price']:
        wait.append('Below or at SMA50')
    if ma['change'] < 0:
        wait.append('Falling SMA50')
    if high['drawdown'] > MAX_DRAWDOWN:
        wait.append('Far from high range')
    if wait:
        return dict(pending('waiting', *wait), trend=False)
    if etf:
        positive = sum(value > 0 for value in facts['returns'].values())
        result = pending('etf') if positive >= 2 else pending('waiting', 'Fewer than two positive periods')
    else:
        result = stock_setup(facts, leader_hit)
    return dict(result, trend=True)


def stock_setup(facts, leader_hit):
    run, c, lines = facts['run'], facts['close'], facts['lines']
    wait = []
    if run['state'] == 'unknown':
        return pending('unknown', run['reason'])
    if run['state'] == 'absent':
        return pending('waiting' if leader_hit else 'no-setup', 'No event high')
    if not facts['atr'] or run['depth'] is None:
        return pending('unknown', 'Missing scale')
    if run['run'] < RUN_PCT and not leader_hit:
        return pending('no-setup', 'No prior run')
    if run['state'] == 'cleared':
        return pending('waiting', 'High cleared')
    if not (lines['ema20']['change'] > 0 and c > lines['ema20']['price']):
        wait.append('Await rising EMA20 below price')
    if run['depth'] > MAX_DEPTH:
        wait.append('Deep pullback')
    if wait:
        return pending('waiting', *wait)

    previous = facts['previous']
    paths = routes(facts, position(previous) if previous else None)
    hits = [p for p in paths.values() if p['matched']]
    if not hits:
        return {**pending('waiting', *(p['reasons'][0] for p in paths.values())), 'paths': paths}
    return dict(tier='setups', name=' + '.join(p['name'] for p in hits),
                new=any(p['new'] for p in hits), paths=paths, reasons=[])


def order_key(row):
    base = row['triage']['base']
    return (-base if base is not None else inf, row['symbol'])


def grade_pool(rows, counts):
    """Rank peers before trend/list policy. Review visibility grants no trading or data scope."""
    pool = [r for r in rows if r['eligible']]
    peers, peer_counts = market_ranks({r['symbol']: r['facts']['returns'] for r in pool if not r['etf']})
    for row in pool:
        facts, etf = row['facts'], row['etf']
        returns = facts['returns']
        base = base_return(returns)
        hit = None if etf else leader(facts['ranks'], counts)
        result = classify(facts, hit, base, etf=etf)
        result.update(base=base, periods=len(returns))
        candidate = result['tier'] in ACTIVE
        review = result['tier'] if candidate else None
        if not etf:
            ranks = peers[row['symbol']]
            strong = [n for n, rank in ranks.items()
                      if returns[n] > 0 and 100 * rank <= PEER_TOP * peer_counts[n]]
            result.update(leader=hit, peer_ranks=ranks, momentum_windows=strong)
            if result['trend'] and strong and not candidate:
                review = 'momentum'
        result['review'] = review
        row.update(triage=result, candidate=candidate)
    for index, row in enumerate(sorted(pool, key=order_key)):
        row['triage']['order'] = index
    return peer_counts
