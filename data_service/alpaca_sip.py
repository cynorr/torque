"""Explicit historical US SIP data fetch. No account endpoints or automatic fallback."""
from __future__ import annotations

import asyncio
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone

import aiohttp

from .calendar import ET
from .config import DEFAULT_CREDENTIALS, credential_values
from .network import create_session, proxy_url
from .storage import Bar, append_ohlc_log, bar_row, ohlc_comparison

URL = 'https://data.alpaca.markets/v2/stocks/bars'
PAGE_LIMIT = 10_000


async def collect_bars(symbols, days, timeframe, adjustment, calendar, fetch, log_path):
    opened = calendar.session(days[0])[0]
    closed = calendar.session(days[-1])[1]
    now = int(time.time())
    if closed > now:
        raise ValueError('Only completed SIP sessions can be requested')
    # Alpaca end is inclusive. Disable vendor symbol remapping.
    params = dict(symbols=','.join(s.removesuffix('.US') for s in symbols),
                  start=datetime.fromtimestamp(opened, timezone.utc).isoformat(),
                  end=datetime.fromtimestamp(closed-1, timezone.utc).isoformat(),
                  timeframe=timeframe[:-1] + 'Min', feed='sip', adjustment=adjustment, asof='-', limit=PAGE_LIMIT, sort='asc')
    result = {s: {} for s in symbols}
    seen = set()
    pages = 0
    while True:
        page = await fetch(params)
        pages += 1
        if not isinstance(page, dict) or not isinstance(page.get('bars'), dict):
            raise ValueError('Invalid SIP bars response')
        for ticker, items in page['bars'].items():
            symbol = ticker + '.US'
            if symbol not in result:
                raise ValueError('Unexpected SIP symbol')
            if not isinstance(items, list):
                raise ValueError('Invalid SIP bars list')
            for item in items:
                if not isinstance(item, dict) or not {'t', 'o', 'h', 'l', 'c', 'v'} <= item.keys():
                    raise ValueError('Incomplete SIP bar')
                stamp = datetime.fromisoformat(item['t'])
                if stamp.tzinfo is None or stamp.microsecond or not opened <= stamp.timestamp() < closed:
                    raise ValueError('SIP timestamp outside requested session')
                ts = int(stamp.timestamp())
                # Multi-session queries also return extended hours between sessions.
                if len(days) > 1:
                    session = calendar.session(stamp.astimezone(ET).date())
                    if not session or not session[0] <= ts < session[1]:
                        continue
                vwap = item.get('vw')
                bar = Bar(symbol, timeframe, ts, item['o'], item['h'], item['l'], item['c'], item['v'],
                          None if vwap is None else vwap * item['v'])
                bar.validate(calendar, now)
                if bar.invalid_range:
                    append_ohlc_log(log_path, [ohlc_comparison(bar, calendar, now, 'Regular', bar_row(bar))])
                if ts in result[symbol]:
                    raise ValueError('Duplicate SIP bar')
                trades = item.get('n')
                if trades is not None and (type(trades) is not int or trades < 0):
                    raise ValueError('Invalid SIP trade count')
                result[symbol][ts] = (bar, vwap, trades)
        token = page.get('next_page_token')
        if not token:
            break
        if token in seen:
            raise ValueError('Repeated SIP page token')
        seen.add(token)
        params['page_token'] = token
    return {s: [bars[t] for t in sorted(bars)] for s, bars in result.items()}, pages


@asynccontextmanager
async def sip_client():
    try:
        key, secret = credential_values(DEFAULT_CREDENTIALS, 'alpaca', 'api_key', 'api_secret')
    except (KeyError, OSError, ValueError):
        raise ValueError('Alpaca configuration unavailable') from None
    headers = {'APCA-API-KEY-ID': key, 'APCA-API-SECRET-KEY': secret}
    async with create_session(25) as session:
        last_request = 0.0

        async def fetch(params):
            nonlocal last_request
            # Keep request starts below 200 per minute, including continuation pages.
            await asyncio.sleep(max(0, last_request + 0.31 - time.monotonic()))
            last_request = time.monotonic()
            try:
                async with session.get(URL, headers=headers, params=params,
                                       proxy=proxy_url(), allow_redirects=False) as response:
                    if response.status != 200:
                        raise ValueError(f'Alpaca historical bars HTTP {response.status}')
                    return await response.json()
            except (aiohttp.ClientError, TimeoutError) as exc:
                raise ValueError(f'Alpaca SIP unavailable ({type(exc).__name__})') from None

        yield fetch
