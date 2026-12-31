"""Latest local market and Holdings views. Never fetch data or submit actions."""
from __future__ import annotations

import asyncio
from copy import deepcopy
from datetime import datetime
import logging
from pathlib import Path
import time

from .calendar import ET, NATIVE_PERIODS
from .storage import atomic_json

log = logging.getLogger(__name__)


def fields(row, *keys):
    return {key: row[key] for key in keys if row.get(key) is not None}


def stream_snapshot(schwab):
    if not schwab:
        return {'stream_status': 'disabled', 'symbols': {}}
    state, stream = schwab.runtime.state, schwab.runtime.stream
    result = {'stream_status': state.stream_status, 'symbols': {}}
    if state.stream_status == 'connected':
        result.update(stream_connected_at=datetime.fromtimestamp(stream.connected_at, ET).isoformat(),
                      last_message_at=stream.last_message_at, subscribed=len(stream.active_symbols))
        for ticker, quote in state.stream_quotes.items():
            if ticker in stream.active_symbols:
                result['symbols'][ticker + '.US'] = fields(quote, 'bid', 'ask', 'bid_received_at', 'ask_received_at')
    return result


def market_snapshot(market, now, *, schwab=None, instance_id=None):
    feed = market.quotes
    symbols = {}
    for symbol in feed.all_symbols:
        quote = feed.output(symbol, now)
        value = fields(quote, 'regular', 'extended', 'latest', 'connection_health')
        if quote.get('error'):
            value['error'] = True
        symbols[symbol] = {'quote': value}
    for symbol in market.symbols:
        active = {tf: bar for tf in NATIVE_PERIODS if (bar := market.charts.forming(symbol, tf, now))}
        if active:
            symbols[symbol]['active'] = active
        reference = market.charts.cached_trade_reference(symbol, now, active.get('1d'))
        if reference:
            symbols[symbol]['trade_reference'] = reference
    for symbol, value in market.intraday.state()['symbols'].items():
        if symbol in symbols:
            symbols[symbol]['intraday'] = value
    # Quotes and intraday values can still change while the worker writes.
    symbols = deepcopy(symbols)
    for row in symbols.values():
        quote = row['quote']
        for item in (quote.get('regular'), quote.get('latest'), *quote.get('extended', {}).values()):
            if item:
                item.pop('bid_price', None)
                item.pop('ask_price', None)
    return {'instance_id': instance_id, 'symbols': symbols, 'schwab': stream_snapshot(schwab)}


def holdings_snapshot(schwab, now, *, market):
    state = schwab.runtime.state
    rows = []
    quotes = {symbol: market.quote(symbol, now, cached_only=True) for symbol in schwab.held_symbols()}
    for item in schwab.rows(now, quotes, market.calendar):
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
        try:
            payload = collect(source, int(time.time()))
            payload['as_of'] = datetime.now(ET).isoformat()
            await asyncio.to_thread(write_snapshot, path, payload)
        except Exception as error:
            log.warning('Could not publish %s (%s)', path.name, type(error).__name__)
