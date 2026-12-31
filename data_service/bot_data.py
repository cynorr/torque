"""Local, read-only inputs for both Torque skills. No broker imports or refreshes."""
from collections import defaultdict
from contextlib import closing
from datetime import datetime
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import time

from .calendar import ET, NATIVE_PERIODS, TradingCalendar
from .paths import RuntimePaths
from .research_list import published_research
from .storage import Bar, connect_readonly
from .workspace import Workspace, persistent_workspace

MAX_AGE = 25
MAX_SPREAD = Decimal('0.7')


def workspace_hash(workspace):
    data = [workspace.date, persistent_workspace(workspace.data)]
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def local_json(path):
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return {}


def stamp(value):
    if isinstance(value, str):
        try:
            dt = datetime.fromisoformat(value)
            if dt.tzinfo:
                return dt.timestamp()
        except ValueError:
            pass
    return 0


def period(calendar, now):
    dt = datetime.fromtimestamp(now, ET)
    session = calendar.session(dt.date())
    if not session or not 4 <= dt.hour < 20:
        return 'closed'
    return 'pre' if now < session[0] else 'regular' if now < session[1] else 'post'


def fresh(value, now):
    return bool(value and 0 <= now - value <= MAX_AGE)


def spreads(market, symbols, calendar, now):
    return stream_spreads(market.get('schwab', {}), symbols, calendar, now, stamp(market.get('as_of')))


def stream_spreads(stream, symbols, calendar, now, sample):
    start = stamp(stream.get('stream_connected_at'))
    last = stamp(stream.get('last_message_at'))
    phase = period(calendar, now)
    day = datetime.fromtimestamp(now, ET).date()

    def current(ts):
        return datetime.fromtimestamp(ts, ET).date() == day and period(calendar, ts) == phase

    def check(row):
        if not fresh(sample, now) or not current(sample):
            return 'stale_snapshot'
        if stream.get('stream_status') != 'connected' or not 0 < start <= last <= sample:
            return 'offline'
        if phase == 'closed':
            return 'closed'
        for side in ('bid', 'ask'):
            ts = stamp(row.get(side + '_received_at'))
            if not ts or row.get(side) is None:
                return 'missing_' + side
            if not start <= ts <= sample or not current(ts):
                return 'unconfirmed_' + side
            row[side + '_age_s'] = int(now - ts)
        try:
            bid, ask = Decimal(str(row['bid'])), Decimal(str(row['ask']))
            if bid.is_finite() and ask.is_finite() and 0 < bid <= ask:
                pct = (ask - bid) * 100 / bid
                row['spread_pct'] = str(pct)
                return 'wide' if phase == 'regular' and pct > MAX_SPREAD else 'ok'
        except InvalidOperation:
            pass
        return 'invalid'

    result = {}
    for symbol in symbols:
        row = dict(stream.get('symbols', {}).get(symbol, {}))
        row['status'] = check(row)
        result[symbol] = row
    return result


def closed_bars(path, symbols, timeframe, start, cutoff, calendar):
    """One bounded SQLite read. Missing slots remain explicit, including an absent store."""
    if timeframe not in NATIVE_PERIODS or start > cutoff:
        raise ValueError('Invalid bar window')
    grid = calendar.expected(timeframe, start, cutoff, cutoff)
    result = {s: {'bars': [], 'invalid': []} for s in symbols}
    if grid and result and path.is_file():
        marks = ','.join('?' for _ in result)
        with closing(connect_readonly(path)) as db:
            for row in db.execute(f'SELECT * FROM bars WHERE timeframe=? AND ts BETWEEN ? AND ? '
                                  f'AND symbol IN ({marks}) ORDER BY ts', (timeframe, grid[0], grid[-1], *result)):
                item = result[row['symbol']]
                try:
                    Bar(**dict(row)).validate(calendar, cutoff)
                except (ValueError, TypeError):
                    item['invalid'].append(row['ts'])
                else:
                    item['bars'].append(dict(row))
    for item in result.values():
        item['missing'] = sorted(set(grid) - {r['ts'] for r in item['bars']})
    return result


def focus_pins(ws):
    return [t for t in ws.data['pinned'] if ws.section(t) == 'focus']


def focus_list(ws):
    return dict(date=ws.date, expected_hash=workspace_hash(ws), focus_sections=ws.focus_sections(),
                pinned=focus_pins(ws))


def account_snapshot(path, now):
    # None means unavailable. An empty mapping is a valid snapshot with no rows.
    try:
        data = local_json(path)
    except (OSError, ValueError):
        return {}, None
    if not isinstance(data, dict):
        return {}, None
    times = {key: data.get(key) for key in ('as_of', 'orders_updated_at', 'account_updated_at')}
    if not all(fresh(stamp(t), now) for t in times.values()) or not isinstance(data.get('rows'), list):
        return times, None
    portfolio = {}
    for row in data['rows']:
        if not isinstance(row, dict):
            return times, None
        symbol, orders = row.get('symbol'), row.get('orders', [])
        if (not isinstance(symbol, str) or not symbol.endswith('.US') or symbol in portfolio
                or not isinstance(orders, list) or not all(isinstance(o, dict) for o in orders)
                or not isinstance(row.get('position', {}), dict)):
            return times, None
        portfolio[symbol] = row
    return times, portfolio


def focus_snapshot(runtime=Path('runtime'), *, workspace=None, account=False, now=None, calendar=None):
    paths = RuntimePaths(Path(runtime))
    ws = Workspace(workspace, root=paths.days)
    data = ws.data
    calendar = calendar or TradingCalendar()
    market = local_json(paths.snapshots_dir / 'market.json')
    now = time.time() if now is None else now
    day = datetime.fromtimestamp(now, ET).date()
    symbols = [t + '.US' for t in data['orders']['focus']]
    prices = spreads(market, symbols, calendar, now)
    scan = local_json(ws.path.with_name('scan.json'))
    features = {r['symbol']: r for r in scan.get('rows', [])}
    alerts = defaultdict(list)
    if paths.alerts_db.is_file():
        with closing(connect_readonly(paths.alerts_db)) as db:
            for row in db.execute('SELECT * FROM alerts WHERE expires_at > ?', (now,)):
                alerts[row['symbol']].append(dict(row))
    research = published_research(paths.research_dir, calendar, ws.date, True)
    plans = defaultdict(list)
    for report in research['reports']:
        if not report['historical_only'] and stamp(report['published_at']) <= now:
            for symbol, items in report['plans'].items():
                plans[symbol].extend(dict(p, source=report['source'], run_id=report['run_id']) for p in items
                                     if stamp(p['expires_at']) > now)
    midnight = int(datetime.combine(day, datetime.min.time(), ET).timestamp())
    bars = closed_bars(paths.bars_db, symbols, '5m', midnight, int(now), calendar)
    listing = focus_list(ws)
    portfolio = {}
    if account:
        times, positions = account_snapshot(paths.snapshots_dir / 'holdings.json', now)
        listing.update(account_times=times, account_fresh=positions is not None)
        portfolio = positions or {}
    gaps = defaultdict(list)
    rows = {}
    for symbol in symbols:
        ticker = symbol.removesuffix('.US')
        quote = market.get('symbols', {}).get(symbol, {})
        feed = quote.get('quote', {})
        row = dict(membership=data['statuses'][ticker], pinned=ticker in listing['pinned'],
                   market=quote, schwab=prices[symbol], scan=features.get(symbol),
                   plans=plans[symbol], alerts=alerts[symbol], **bars[symbol])
        rows[symbol] = row
        item = portfolio.get(symbol)
        if item and (item.get('position') or item.get('orders') or item.get('sold_today')):
            orders = [{k: order.get(k) for k in ('instruction', 'order_type', 'status')}
                      for order in item.get('orders', [])]
            row['account'] = dict(position=bool(item.get('position')), sold=bool(item.get('sold_today')),
                                  kind=item.get('kind'), orders=orders)
        for key, missing in [('missing_bars', row['missing']), ('no_plan', not row['plans']),
                             ('missing_quote', not feed.get('regular')),
                             ('quote_unhealthy', feed.get('connection_health') != 'CONNECTED' or feed.get('error')),
                             ('missing_scan', not row['scan']),
                             ('spread_unknown', prices[symbol]['status'] not in ('ok', 'wide'))]:
            if missing:
                gaps[key].append(symbol)
    iso_now = datetime.fromtimestamp(now, ET).isoformat()
    grid = calendar.grid(day, '5m')
    stream = market.get('schwab', {})
    return dict(workspace=str(ws.path), **listing,
                instance_id=market.get('instance_id'), checked_at=iso_now,
                as_of=market.get('as_of'), fresh=fresh(stamp(market.get('as_of')), now),
                period=period(calendar, now), stream={k: v for k, v in stream.items() if k != 'symbols'},
                boundary=max((end for _, end in grid if end <= now), default=None),
                research_target=research['target_session'], research_errors=research['errors'],
                alerts_available=paths.alerts_db.is_file(), bars_available=paths.bars_db.is_file(),
                gaps=dict(gaps),
                coverage=dict(total=len(symbols), processed=len(rows), unprocessed=len(symbols)-len(rows)), rows=rows)
