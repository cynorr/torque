"""Explicit historical US SIP data fetch. No account endpoints or automatic fallback."""
from __future__ import annotations

import time
from datetime import datetime, timezone

import aiohttp

from ..calendar import ET
from ..config import DEFAULT_CREDENTIALS, credential_values
from ..network import create_session, proxy_url
from ..storage import Bar, append_ohlc_log, atomic_json, bar_row, ohlc_comparison

URL = 'https://data.alpaca.markets/v2/stocks/bars'


async def collect(symbols, day, calendar, fetch, log_path):
    opened, closed = calendar.session(day)
    now = int(time.time())
    if closed > now:
        raise ValueError('Only completed SIP sessions can be requested')
    # Alpaca end is inclusive. Disable vendor symbol remapping.
    params = dict(symbols=','.join(s.removesuffix('.US') for s in symbols),
                  start=datetime.fromtimestamp(opened, timezone.utc).isoformat(),
                  end=datetime.fromtimestamp(closed-1, timezone.utc).isoformat(),
                  timeframe='5Min', feed='sip', adjustment='split', asof='-', limit=10000, sort='asc')
    result = {s: {} for s in symbols}
    seen = set()
    pages = 0
    while True:
        page = await fetch(params)
        pages += 1
        if not isinstance(page.get('bars'), dict):
            raise ValueError('Invalid SIP bars response')
        for ticker, items in page['bars'].items():
            symbol = ticker + '.US'
            if symbol not in result:
                raise ValueError('Unexpected SIP symbol')
            for item in items:
                stamp = datetime.fromisoformat(item['t'])
                if stamp.tzinfo is None or stamp.microsecond or not opened <= stamp.timestamp() < closed:
                    raise ValueError('SIP timestamp outside requested session')
                ts = int(stamp.timestamp())
                vwap = item.get('vw')
                bar = Bar(symbol, '5m', ts, item['o'], item['h'], item['l'], item['c'], item['v'],
                          None if vwap is None else vwap * item['v'])
                bar.validate(calendar, now)
                if bar.invalid_range:
                    append_ohlc_log(log_path, [ohlc_comparison(bar, calendar, now, 'Regular', bar_row(bar))])
                if ts in result[symbol]:
                    raise ValueError('Duplicate SIP bar')
                result[symbol][ts] = bar_row(bar)
        token = page.get('next_page_token')
        if not token:
            break
        if token in seen:
            raise ValueError('Repeated SIP page token')
        seen.add(token)
        params['page_token'] = token
    return {s: [bars[t] for t in sorted(bars)] for s, bars in result.items()}, pages


async def download(paths, folder, symbols, day, calendar):
    if any((folder / 'sip' / str(day) / (s + '.json')).exists() for s in symbols):
        raise ValueError('SIP evidence already frozen. Request only new symbols.')
    try:
        key, secret = credential_values(DEFAULT_CREDENTIALS, 'alpaca', 'api_key', 'api_secret')
    except (KeyError, OSError, ValueError):
        raise ValueError('Alpaca configuration unavailable') from None
    headers = {'APCA-API-KEY-ID': key, 'APCA-API-SECRET-KEY': secret}
    async with create_session(25) as session:
        async def fetch(params):
            try:
                async with session.get(URL, headers=headers, params=params,
                                       proxy=proxy_url(), allow_redirects=False) as response:
                    if response.status != 200:
                        raise ValueError(f'Alpaca historical bars HTTP {response.status}')
                    return await response.json()
            except (aiohttp.ClientError, TimeoutError) as exc:
                raise ValueError(f'Alpaca SIP unavailable ({type(exc).__name__})') from None

        result, pages = await collect(symbols, day, calendar, fetch, paths.root / 'invalid_ohlc.jsonl')
    received = datetime.now(ET).isoformat()
    expected = len(calendar.grid(day, '5m'))
    for symbol, bars in result.items():
        path = folder / 'sip' / str(day) / (symbol + '.json')
        atomic_json(path, dict(symbol=symbol, day=str(day), feed='sip', adjustment='split',
                               received_at=received, bars=bars))
    return dict(pages=pages, date=str(day), expected=expected, received_at=received,
                counts={s: len(b) for s, b in result.items()})
