"""Unadjusted Massive 5m history for completed Regular sessions."""
from datetime import datetime
from urllib.parse import quote

from .daily import check_number
from .pages import fetch_page
from ..calendar import ET
from ..storage import validate_ohlc

LIMIT = 50_000


async def fetch_regular_5m_page(symbol, start, end, calendar, fetch_json, *, cursor=None, since=None):
    sessions = calendar.days(start, end)
    if not sessions:
        return [], None, since
    opened = calendar.session(sessions[0])[0]
    closed = calendar.session(sessions[-1])[1]
    ticker = quote(symbol.removesuffix('.US'), safe='')
    url = (f'https://api.massive.com/v2/aggs/ticker/{ticker}/range/5/minute/'
           f'{max(opened, since or opened) * 1000}/{closed * 1000 - 1}?adjusted=false&sort=asc&limit={LIMIT}')
    page = await fetch_page(url, cursor or url, fetch_json)
    if page.get('status') not in ('OK', 'DELAYED') or page.get('adjusted') is not False:
        raise ValueError('Expected successful unadjusted Massive 5m data')
    results = page.get('results', [])
    if not isinstance(results, list) or page.get('resultsCount') != len(results):
        raise ValueError('Massive 5m result count does not match its rows')
    rows = {}
    last = since
    for item in results:
        ts, remainder = divmod(item['t'], 1000)
        if type(ts) is not int or remainder:
            raise ValueError('Invalid Massive 5m timestamp')
        day = datetime.fromtimestamp(ts, ET).date()
        session = calendar.session(day)
        if opened <= ts < closed and (last is None or ts > last):
            last = ts
        if not (start <= day <= end and session and session[0] <= ts < session[1]):
            continue
        calendar.bar_end(ts, '5m')
        values = [item[key] for key in ('o', 'h', 'l', 'c', 'v')]
        for key, value in zip(('open', 'high', 'low', 'close', 'volume'), values):
            check_number(value, key)
        validate_ohlc(values[:4])
        if values[4] < 0:
            raise ValueError('Massive 5m volume must be nonnegative')
        vwap = item.get('vw')
        if vwap is not None:
            check_number(vwap, 'VWAP')
        rows[ts] = (symbol, ts, *values, vwap)
    return list(rows.values()), page.get('next_url'), last
