"""Frozen split-adjusted SIP evidence for existing research snapshots."""
from datetime import datetime

from ..alpaca_sip import collect_bars, sip_client
from ..calendar import ET
from ..storage import atomic_json, bar_row


async def collect(symbols, day, calendar, fetch, log_path):
    result, pages = await collect_bars(symbols, [day], '5m', 'split', calendar, fetch, log_path)
    return {s: [bar_row(bar) for bar, _, _ in rows] for s, rows in result.items()}, pages


async def download(paths, folder, symbols, day, calendar):
    if any((folder / 'sip' / str(day) / (s + '.json')).exists() for s in symbols):
        raise ValueError('SIP evidence already frozen. Request only new symbols.')
    async with sip_client() as fetch:
        result, pages = await collect(symbols, day, calendar, fetch, paths.root / 'invalid_ohlc.jsonl')
    received = datetime.now(ET).isoformat()
    expected = len(calendar.grid(day, '5m'))
    for symbol, bars in result.items():
        path = folder / 'sip' / str(day) / (symbol + '.json')
        atomic_json(path, dict(symbol=symbol, day=str(day), feed='sip', adjustment='split',
                               received_at=received, bars=bars))
    return dict(pages=pages, date=str(day), expected=expected, received_at=received,
                counts={s: len(b) for s, b in result.items()})
