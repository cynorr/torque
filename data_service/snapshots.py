"""Latest local market and Holdings views. Never fetch data or submit actions."""
from __future__ import annotations

import asyncio
from copy import deepcopy
from datetime import datetime
import logging
from pathlib import Path
import time

from .calendar import ET, PHASES
from .storage import atomic_json

log = logging.getLogger(__name__)


def fields(row, *keys):
    return {key: row[key] for key in keys if row.get(key) is not None}


def market_snapshot(market, now):
    feed = market.quotes
    symbols = {}
    for symbol in feed.all_symbols:
        quote = feed.output(symbol, now)
        symbols[symbol] = {'quote': fields(quote, 'regular', 'extended', 'latest')}
    for symbol in market.symbols:
        active = {tf: bar for tf in PHASES if (bar := market.charts.forming(symbol, tf, now))}
        if active:
            symbols[symbol]['active'] = active
        reference = market.charts.cached_trade_reference(symbol, now, active.get('1d'))
        if reference:
            symbols[symbol]['trade_reference'] = reference
    for symbol, value in market.intraday.state()['symbols'].items():
        if symbol in symbols:
            symbols[symbol]['intraday'] = value
    # Quotes and intraday values can still change while the worker writes.
    return {'symbols': deepcopy(symbols)}


def holdings_snapshot(schwab, now):
    state = schwab.runtime.state
    rows = []
    for item in schwab.rows(now):
        row = fields(item, 'symbol', 'kind', 'holding_days', 'days_over_year', 'sold_percent', 'is_new')
        if item['position']:
            row['position'] = fields(item['position'], 'quantity', 'average_price', 'market_value',
                                     'open_profit_loss', 'day_profit_loss')
        if item['orders']:
            row['orders'] = [
                fields(order, 'instruction', 'order_type', 'status', 'quantity', 'filled_quantity',
                       'stop_price', 'duration', 'session', 'release_time')
                for order in item['orders']
            ]
        if item['sold_today']:
            row['sold_today'] = fields(item['sold_today'], 'quantity', 'amount', 'average_price')
        rows.append(row)
    return fields(vars(state), 'account_updated_at', 'orders_updated_at') | {'rows': rows}


def write_snapshot(path: Path, payload):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    atomic_json(path, payload)


async def publish_snapshot(path: Path, collect, source):
    while True:
        await asyncio.sleep(10 - time.time() % 10)
        now = int(time.time())
        try:
            payload = {'as_of': datetime.fromtimestamp(now, ET).isoformat(), **collect(source, now)}
            await asyncio.to_thread(write_snapshot, path, payload)
        except Exception as error:
            log.warning('Could not publish %s (%s)', path.name, type(error).__name__)
