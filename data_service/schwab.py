"""Native Schwab account, history and explicit trading workflows; no local execution ledger."""
from __future__ import annotations

import asyncio
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from itertools import groupby
from operator import itemgetter
import json
import logging
import sqlite3
from typing import Literal

from pydantic import field_validator

from .calendar import ET
from . import schwab_backend as broker
from .schwab_history import transaction_fills, display_fills, analyze

ACTIVE = {'WORKING', 'AWAITING_STOP_CONDITION', 'AWAITING_PARENT_ORDER',
          'AWAITING_RELEASE_TIME',
          'PENDING_ACTIVATION', 'QUEUED', 'PENDING_REPLACE', 'PENDING_CANCEL',
          'PARTIALLY_FILLED', 'ACCEPTED', 'PENDING_ACKNOWLEDGEMENT'}


ENTRY = ('BUY', 'SELL_SHORT')
EXIT = ('SELL', 'BUY_TO_COVER')
Timing = Literal['gtc', 'close30']


class ReduceRequest(broker.MarketRequest):
    position: Decimal  # Signed snapshot from the ticket.


class NewStopRequest(broker.MarketRequest):
    position: Decimal
    price: broker.StopPrice
    timing: Timing


class EditStopRequest(broker.ReplaceRequest):
    timing: Timing | None = None


class PositionStopRequest(broker.StrictRequest):
    symbol: str
    price: broker.StopPrice | None = None
    ema: Literal[10, 20] = 10

    @field_validator('symbol')
    @classmethod
    def validate_symbol(cls, value):
        return broker.symbol_value(value)


class ReplaceBreakoutRequest(broker.StrictRequest):
    buy_stop: broker.StopPrice | None = None
    sell_stop: broker.StopPrice | None = None
    child_id: str | None = None


@dataclass(frozen=True)
class PendingBreakout:
    parent: dict
    child: dict
    symbol: str
    quantity: int
    short: bool
    entry: Decimal
    protection: Decimal


def position_stops(orders, symbol, short=False):
    """Current-position Stops, excluding protective children of unfilled entries."""
    flat = list({o['order_id']: o for o in broker.flatten_orders(orders) if o['order_id']}.values())
    entries = {o['order_id'] for o in flat if o['instruction'] in ENTRY and o['status'] in ACTIVE}
    return [o for o in flat if o['symbol'] == symbol and o['instruction'] == ('BUY_TO_COVER' if short else 'SELL')
            and o['order_type'] == 'STOP' and o['strategy_type'] == 'SINGLE'
            and o.get('session') == 'NORMAL' and o['status'] in ACTIVE
            and o['status'] != 'AWAITING_PARENT_ORDER' and o['parent_order_id'] not in entries]


def symbol_key(symbol):
    return symbol if symbol.endswith('.US') else symbol + '.US'


def portfolio(positions, orders, day):
    """Show signed positions, active orders and fully filled exits on the last execution day."""
    rows = {}
    last_exit = {}
    def row(symbol):
        return rows.setdefault(symbol, {'symbol': symbol_key(symbol), 'ticker': symbol,
                                       'position': None, 'orders': [], 'sold_today': None})
    for position in positions:
        if (broker.decimal_value(position['quantity']) or 0) != 0:
            row(position['symbol'])['position'] = position
    seen = set()
    for order in broker.flatten_orders(orders):
        oid, symbol = order['order_id'], order['symbol']
        if not symbol or (oid is not None and oid in seen):
            continue
        if oid is not None:
            seen.add(oid)
        if (asset_type := order.get('asset_type')) is not None and asset_type not in broker.HOLDINGS_ASSET_TYPES:
            continue
        if order['status'] in ACTIVE:
            row(symbol)['orders'].append(order)
        fills = order['executions']
        if oid is None or order['instruction'] not in EXIT or order['status'] != 'FILLED' or not fills:
            continue
        last = max(datetime.fromisoformat(f['time'].replace('Z', '+00:00')) for f in fills)
        quantity = broker.positive(order['filled_quantity'])
        if last.astimezone(ET).date().isoformat() != day or quantity is None:
            continue
        item = row(symbol)
        last_exit[symbol] = max(last_exit.get(symbol, last), last)
        sold = item['sold_today'] or {'quantity': Decimal(0), 'amount': Decimal(0), 'executions': []}
        sold['quantity'] += quantity
        sold['amount'] += sum(Decimal(f['quantity']) * Decimal(f['price']) for f in fills)
        sold['executions'].extend({**f, 'order_id': oid} for f in fills)
        item['sold_today'] = sold
    result = []
    for item in rows.values():
        item['kind'] = 'holding' if item['position'] else 'entry' if any(
            o['instruction'] in ENTRY for o in item['orders']) else 'sold' if item['sold_today'] else 'order'
        sold = item['sold_today']
        if sold:
            sold['average_price'] = broker.decimal_text(sold['amount'] / sold['quantity'])
            sold['quantity'], sold['amount'] = broker.decimal_text(sold['quantity']), broker.decimal_text(sold['amount'])
        result.append(item)
    def sort_key(item):
        kind, ticker = item['kind'], item['ticker']
        return ({'entry': 0, 'holding': 1, 'order': 2, 'sold': 3}[kind],
                -last_exit[ticker].timestamp() if kind == 'sold' else 0, ticker)
    return sorted(result, key=sort_key)


def sold_performance(row, day, previous):
    """Gross realized returns and change since yesterday's close for a flat symbol."""
    trades = [t for t in row['trades'] if t['date'] == day]
    exits = [t for t in trades if t['side'] in EXIT]
    if sum(Decimal(t['quantity']) for t in exits) != Decimal(row['sold_today']['quantity']):
        return {}
    result = {}
    if all(t['pnl'] is not None for t in exits):
        pnl = sum(Decimal(t['pnl']) for t in exits)
        cost = sum(Decimal(t['amount']) + (1 if t['side'] == 'BUY_TO_COVER' else -1) * Decimal(t['pnl'])
                   for t in exits)
        result['pnl'] = broker.decimal_text(pnl)
        result['pnl_percent'] = broker.decimal_text(pnl / cost * 100) if cost > 0 else None
    # Ending quantity is zero, so net shares sold equal the signed overnight position.
    cash = overnight = Decimal(0)
    for trade in trades:
        sign = 1 if trade['side'] in ('SELL', 'SELL_SHORT') else -1
        cash += sign * Decimal(trade['amount'])
        overnight += sign * Decimal(trade['quantity'])
    if not overnight or previous is not None:
        result['day_pnl'] = broker.decimal_text(cash - overnight * previous if overnight else cash)
    return result


def day_reference(regular, day, calendar):
    if not regular or not regular.get('timestamp'):
        return None
    date = datetime.fromtimestamp(regular['timestamp'], ET).date()
    if date == day and calendar.session(day):
        return broker.positive(regular.get('prev_close'))
    if date in calendar.previous_days(day, 1):
        return broker.positive(regular.get('last_price'))


def day_orders(runtime, day):
    state = runtime.state
    if runtime.initialization_error or not all(
            stamp and datetime.fromisoformat(stamp).astimezone(ET).date() == day
            for stamp in (state.account_updated_at, state.orders_updated_at)):
        return None
    orders = defaultdict(list)
    seen = set()
    for order in broker.flatten_orders(state.orders):
        oid = order['order_id']
        if order['asset_type'] not in broker.HOLDINGS_ASSET_TYPES or (oid and oid in seen):
            continue
        seen.add(oid)
        if order['executions'] or broker.positive(order['filled_quantity']) or order['status'] == 'FILLED':
            orders[order['symbol']].append(order)
    return orders


def day_profit(position, previous, orders, account_at):
    """FIFO leaves the newest entries. Walk today's executions backwards to price them."""
    qty = Decimal(position['quantity'])
    value = broker.decimal_value(position.get('market_value'))
    if value is None or value * qty <= 0:
        return None
    day = account_at.astimezone(ET).date()
    fills = []
    for order in orders:
        total = Decimal(0)
        for leg in order['executions']:
            amount = broker.positive(leg.get('quantity'))
            if not amount or not leg.get('time'):
                return None
            total += amount
            at = datetime.fromisoformat(leg['time'])
            if at.astimezone(ET).date() != day:
                continue
            price = broker.positive(leg.get('price'))
            if not price or not order['order_id'] or order['status'] != 'FILLED' or at > account_at:
                return None
            fills.append((at, order['instruction'], amount, price))
        # filled_quantity covers the whole GTC order, including earlier sessions.
        if not total or total != broker.positive(order['filled_quantity']):
            return None

    remaining, balance = abs(qty), qty
    fills.sort(key=itemgetter(0), reverse=True)
    for _, legs in groupby(fills, key=itemgetter(0)):
        group = list(legs)
        side = group[0][1]
        if side not in ENTRY + EXIT or any(f[1] != side for f in group):
            return None
        direction = 1 if side in ('BUY', 'SELL') else -1
        amount = sum(f[2] for f in group)
        if balance * direction < 0:
            return None
        if side in EXIT:
            balance += direction * amount
            continue
        if balance * direction < amount:
            return None
        balance -= direction * amount
        used = min(remaining, amount)
        if used == amount:
            value -= direction * sum(f[2] * f[3] for f in group)
        elif used:
            if len({f[3] for f in group}) != 1:
                return None
            value -= direction * used * group[0][3]
        remaining -= used
    if remaining:
        if previous is None:
            return None
        value -= remaining.copy_sign(qty) * previous
    return value


class SchwabService:
    def __init__(self, runtime=None):
        # Root INFO logging must not print account hashes in HTTP request URLs.
        for name in ('httpx', 'aiohttp.access'):
            logging.getLogger(name).setLevel(logging.WARNING)
        self.runtime = runtime or broker.Runtime()
        self.reference = None  # Bound to Workbench's existing Longbridge chart cache.
        self.history = []
        self.history_ready = False
        self.history_updated_at = None
        self.history_attempt_day = None
        self.history_task = None
        self.review = None
        self.trade_watchers = set()
        self.awaiting = {}

    def portfolio_rows(self, now):
        day = datetime.fromtimestamp(now, ET).date().isoformat()
        return portfolio(self.runtime.state.positions, self.runtime.state.orders, day)

    def rows(self, now, quotes, calendar):
        day = datetime.fromtimestamp(now, ET).date()
        fills = display_fills(self.history, self.runtime.state.orders, day)
        rows = self.portfolio_rows(now)
        orders = day_orders(self.runtime, day)
        account_at = datetime.fromisoformat(self.runtime.state.account_updated_at) if orders is not None else None
        for row in rows:
            selected = [f for f in fills if f.symbol == row['ticker']]
            qty = Decimal(row['position']['quantity']) if row['position'] else Decimal(0)
            row.update(analyze(selected, qty, day, self.history_ready))
            regular = quotes.get(row['symbol'], {}).get('regular')
            previous = day_reference(regular, day, calendar)
            if row['position']:
                pnl = None if orders is None else day_profit(row['position'], previous, orders[row['ticker']], account_at)
                # The standalone gateway retains Schwab's original amount and percentage.
                row['position'] = {**row['position'], 'day_profit_loss': broker.decimal_text(pnl)}
                row['position'].pop('day_profit_loss_percent', None)
            elif row['kind'] == 'sold':
                row['sold_today'].update(sold_performance(row, day.isoformat(), previous))
        return rows

    def symbols(self, now):
        return [row['symbol'] for row in self.portfolio_rows(now)]

    def held_symbols(self):
        return {symbol_key(p['symbol']) for p in self.runtime.state.positions
                if (broker.decimal_value(p['quantity']) or 0) != 0}

    def subscribe(self, symbols):
        wanted = {s.removesuffix('.US') for s in symbols}
        added = wanted - self.runtime.state.subscribed_symbols
        self.runtime.state.subscribed_symbols.update(wanted)
        if added and self.runtime.stream.logged_in:
            self.runtime.background(self.runtime.stream.subscribe_symbols())

    def quote(self, symbol):
        ticker = symbol.removesuffix('.US')
        fallback = self.runtime.state.quotes.get(ticker, {})
        stream = self.runtime.state.stream_quotes.get(ticker, {}) if self.runtime.state.stream_status == 'connected' else {}
        return {'symbol': symbol, 'bid': stream.get('bid', fallback.get('bid')),
                'ask': stream.get('ask', fallback.get('ask')),
                'updated_at': stream.get('updated_at', fallback.get('updated_at'))}

    def state(self, now, quotes, calendar):
        rows = self.rows(now, quotes, calendar)
        amounts = []
        day_total = Decimal(0) if self.runtime.state.account is not None else None
        complete = True
        for item in rows:
            quote = quotes.get(item['symbol'], {})
            regular, latest = quote.get('regular'), quote.get('latest')
            previous = broker.positive(regular.get('prev_close')) if regular else None
            price = broker.positive(regular.get('last_price')) if regular else None
            item['change_percent'] = broker.decimal_text((price / previous - 1) * 100) if price and previous else None
            ext = broker.positive(latest.get('last_price')) if latest else None
            item['extended_percent'] = broker.decimal_text((ext / price - 1) * 100) if (
                ext and price and regular.get('timestamp') and latest.get('timestamp')
                and latest['trade_session'] != 'Intraday' and latest['timestamp'] > regular['timestamp']) else None
            item['extended_profit_loss'] = None
            if item['position']:
                pnl = broker.decimal_value(item['position']['day_profit_loss'])
                day_total = day_total + pnl if day_total is not None and pnl is not None else None
                if (not price or not regular.get('timestamp') or quote.get('error')
                        or quote.get('connection_health') != 'CONNECTED' or not ext or not latest.get('timestamp')):
                    complete = False
                elif item['extended_percent'] is not None:
                    amount = (ext - price) * Decimal(item['position']['quantity'])
                    item['extended_profit_loss'] = broker.decimal_text(amount)
                    amounts.append(amount)
        return {'day_profit_loss_total': broker.decimal_text(day_total),
                'extended_profit_loss_total': broker.decimal_text(sum(amounts)) if complete and amounts else None,
                'account': self.runtime.state.account, 'rows': rows, 'orders': self.runtime.state.orders,
                'history_updated_at': self.history_updated_at,
                'account_updated_at': self.runtime.state.account_updated_at,
                'orders_updated_at': self.runtime.state.orders_updated_at,
                'account_refresh_failed': self.runtime.initialization_error is not None,
                'health': self.runtime.health(),
                'limits': {'buy_amount': str(broker.MAX_ORDER_AMOUNT_USD),
                           'loss': str(broker.MAX_LOSS_PER_TRADE_USD), 'stop_ratio': str(broker.MAX_STOP_LOSS_RATIO)}}

    async def run(self, changed):
        await self.runtime.start()
        last_orders = None
        async for event in self.runtime.events.listen(self.runtime.snapshot()):
            if event.startswith('event: order_filled'):
                fill = json.loads(event.split('data: ', 1)[1])
                oid = fill['order_id']
                self.awaiting.pop(oid, None)
                order = next((o for o in broker.flatten_orders(self.runtime.state.orders) if o['order_id'] == oid), None)
                self.notify(oid, 'Filled', order, fill['symbol'])
            elif event.startswith('event: stream_status') and self.runtime.state.stream_status != 'connected':
                self.awaiting.clear()
            now = datetime.now(timezone.utc)
            day = now.astimezone(ET).date()
            if (self.runtime.rest.account_hash and self.runtime.state.orders_updated_at
                    and self.history_attempt_day != day
                    and (self.history_task is None or self.history_task.done())):
                self.history_attempt_day = day
                self.history_task = self.runtime.background(self.refresh_history(now, changed))
            if event.startswith('event: snapshot_updated'):
                if last_orders != self.runtime.state.orders_updated_at:
                    last_orders = self.runtime.state.orders_updated_at
                    self.confirm_actions()
                changed()

    def notify(self, oid, status, order, symbol=None):
        notice = {'type': 'trade_notice', 'order_id': oid, 'status': status,
                  'symbol': order['symbol'] if order else symbol, 'order': order}
        for send in self.trade_watchers:
            send(notice)

    def confirm_actions(self):
        """Only follow explicit Torque writes. Disappearing from the list never confirms a cancel."""
        if not self.awaiting:
            return
        now = asyncio.get_running_loop().time()
        orders = {o['order_id']: o for o in broker.flatten_orders(self.runtime.state.orders)}
        for oid, (intent, deadline) in list(self.awaiting.items()):
            order = orders.get(oid)
            state = order['status'] if order else None
            # Only the runtime's deduplicated fill event drives Filled and its sound.
            if now > deadline or state == 'FILLED' or oid in self.runtime.state.notified_fills:
                self.awaiting.pop(oid)
                continue
            if state in ('CANCELED', 'REJECTED', 'EXPIRED'):
                status = state.title()
            elif intent != 'cancel' and state in ('WORKING', 'AWAITING_STOP_CONDITION', 'AWAITING_RELEASE_TIME',
                                                  'AWAITING_PARENT_ORDER', 'PENDING_ACTIVATION', 'QUEUED'):
                status = 'Replaced' if intent == 'replace' else 'Working' if state == 'WORKING' else 'Waiting'
            else:
                continue
            self.awaiting.pop(oid)
            self.notify(oid, status, order)

    async def refresh_history(self, now, changed):
        try:
            raw = await self.runtime.rest.transactions(now - timedelta(days=365), now)
            if len(raw) >= 3000:
                raise broker.conflict('Transaction history reached the response limit')
        except (broker.BackendError, KeyError, TypeError, ValueError) as error:
            logging.getLogger(__name__).warning('Schwab history read failed: %s', type(error).__name__)
            if self.review:
                self.review.archive_failed(error)
            return
        finally:
            # This optional display read must not poison the trading REST health.
            if self.runtime.rest.account_hash:
                self.runtime.rest.failures.discard(self.runtime.rest.account_path('/transactions'))
        if self.review:
            try:
                self.review.archive(self.runtime.rest.account_hash, raw, now)
            except (sqlite3.Error, ValueError, ArithmeticError, KeyError, TypeError) as error:
                self.review.archive_failed(error)
        try:
            history = transaction_fills(raw)
        except (KeyError, TypeError, ValueError, ArithmeticError) as error:
            logging.getLogger(__name__).warning('Schwab history normalization failed: %s', type(error).__name__)
            return
        self.history, self.history_ready = history, True
        self.history_updated_at = now.isoformat().replace('+00:00', 'Z')
        changed()

    def held(self, symbol):
        return sum((Decimal(p['quantity']) for p in self.runtime.state.positions
                    if p['symbol'] == symbol), Decimal(0))

    async def check_entry(self, symbol, short):
        await self.runtime.refresh_both()
        held = self.held(symbol)
        opposite = 'BUY' if short else 'SELL_SHORT'
        if (held and (held < 0) != short) or any(
                o['symbol'] == symbol and o['status'] in ACTIVE and o['instruction'] == opposite
                for o in broker.flatten_orders(self.runtime.state.orders)):
            raise broker.conflict('Opposite position or entry order. Check Schwab.')

    async def account_orders(self, symbol, expected=None):
        await self.runtime.refresh_both()
        held = self.held(symbol)
        if not held or (expected is not None and held != expected):
            raise broker.conflict('Position changed. Refresh holdings.')
        orders = self.runtime.state.orders
        stops = position_stops(orders, symbol, held < 0)
        ids = {o['order_id'] for o in stops}
        for order in broker.flatten_orders(orders):
            if (order['symbol'] != symbol or order['status'] not in ACTIVE or
                    order['status'] == 'AWAITING_PARENT_ORDER' or order['instruction'] not in EXIT):
                continue
            if (order['order_id'] not in ids or order['status'] not in broker.STOP_REPLACE_STATUSES
                    or broker.positive(order['quantity']) is None or broker.positive(order['filled_quantity'])):
                raise broker.conflict('Other exit pending or partially filled. Check Schwab.')
        return held, stops

    async def validate_stop(self, symbol, price, short):
        gateway = self.runtime.trading
        quote = await gateway.trade_quote(symbol)
        limit = gateway.require_price(quote, 'askPrice' if short else 'bidPrice')
        if price is None or price <= 0 or (price <= limit if short else price >= limit):
            rule = 'above Ask' if short else 'below Bid'
            raise broker.BackendError(422, 'RISK_LIMIT_EXCEEDED', f'Stop must be positive and {rule}')

    def stop_timing(self, symbol, timing):
        if timing is None:  # Native replace preserves the original duration and release time.
            return {}
        if timing == 'gtc':
            return {'duration': 'GOOD_TILL_CANCEL'}
        ref = self.reference(symbol_key(symbol)) if self.reference else {}
        now, closed, release = (ref.get(k) for k in ('server_time', 'session_close', 'release_at'))
        if now is None or closed is None or release is None or now >= closed:
            raise broker.conflict('Today\'s timed Stop is unavailable outside the session calendar')
        return {'duration': 'DAY', 'release_time': (
            datetime.fromtimestamp(release, timezone.utc).isoformat().replace('+00:00', 'Z') if now < release else None)}

    def released_child(self, order_id):
        return any(o['instruction'] in ENTRY and o['strategy_type'] == 'TRIGGER' and o['status'] == 'FILLED'
                   and any(child['order_id'] == order_id for child in o['child_orders'])
                   for o in broker.flatten_orders(self.runtime.state.orders))

    async def cancel_orders(self, orders, completed, *, entry_child_id=None):
        for order in orders:
            if not order['order_id'] or not order['cancelable']:
                raise broker.conflict('Order cannot be canceled; check current orders')
        for order in orders:
            await self.runtime.trading.cancel_order(order['order_id'])
            completed.append(order['order_id'])
        pending = set(completed)
        deadline = asyncio.get_running_loop().time() + 5
        while pending:
            for oid in tuple(pending):
                raw = await self.runtime.rest.order(oid)
                if raw.get('status') == 'CANCELED' and str(raw.get('orderId')) == oid:
                    if broker.decimal_value(raw.get('filledQuantity')) != 0:
                        raise broker.conflict('Cannot confirm zero fills before cancellation')
                    if entry_child_id is not None:
                        children = raw.get('childOrderStrategies', [])
                        if (any(child.get('status') in ACTIVE for child in children)
                                or not any(str(child.get('orderId')) == entry_child_id and child.get('status') == 'CANCELED'
                                           for child in children)):
                            continue
                    pending.remove(oid)
                elif raw.get('status') != 'PENDING_CANCEL':
                    raise broker.conflict('Order cancellation not confirmed; check current orders')
            if pending:
                if asyncio.get_running_loop().time() >= deadline:
                    raise broker.conflict('Order cancellation pending; no follow-up order sent')
                await asyncio.sleep(.25)

    async def reduce(self, data, completed):
        expected = data.position if isinstance(data, ReduceRequest) else None
        held, stops = await self.account_orders(data.symbol, expected)
        short = held < 0
        remaining = abs(held) - data.qty
        if remaining < 0 or (expected is None and short):
            raise broker.conflict('Reduce quantity or side does not match the position')
        gateway = self.runtime.trading
        reserved = sum(Decimal(o['quantity']) for o in stops)
        resized = False
        try:
            if remaining < reserved:
                if not remaining:
                    await self.cancel_orders(stops, completed)
                elif len(stops) == 1 and remaining == int(remaining):
                    stop = stops[0]
                    price = broker.positive(stop['stop_price'])
                    await self.validate_stop(data.symbol, price, short)
                    oid = stop['order_id']
                    raw = await self.runtime.rest.order(oid)
                    latest = broker.map_order(raw)
                    if (latest['status'] not in broker.STOP_REPLACE_STATUSES or
                            any(latest[k] != stop[k] for k in ('symbol', 'quantity', 'filled_quantity', 'stop_price',
                                                              'duration', 'release_time'))):
                        raise broker.conflict('Stop changed. Check Schwab.')
                    replacement = await gateway.replace_equity_stop(
                        oid, price, int(remaining), short=short, released_child=self.released_child(oid), source_order=raw)
                    resized = True
                else:
                    raise broker.conflict('Adjust the individual Stops before reducing')
                _, current = await self.account_orders(data.symbol, held)
                if resized:
                    if (len(current) != 1 or current[0]['order_id'] != replacement['new_order_id']
                            or current[0]['status'] == 'ACCEPTED' or Decimal(current[0]['quantity']) != remaining
                            or broker.positive(current[0]['stop_price']) != price
                            or current[0]['duration'] != stop['duration']
                            or current[0]['release_time'] != stop['release_time']):
                        raise broker.conflict('Stop replacement not confirmed')
                elif current:
                    raise broker.conflict('Stop cancellation not confirmed')
            result = await gateway.exit_market(data.symbol, data.qty, short=short, expected=held)
            return {**result, 'protection_changed': bool(completed or resized)}
        except broker.BackendError as error:
            if resized or completed or error.code == 'ORDER_RESULT_UNKNOWN':
                error.details = {**(error.details or {}), 'protection_changed': True}
                error.message = 'Check fills and Stop coverage in Schwab before retrying. ' + error.message
            raise

    async def position_stop(self, operation, data):
        new = isinstance(data, NewStopRequest)
        held, stops = await self.account_orders(data.symbol, data.position if new else None)
        short = held < 0
        if len(stops) > 1 or (new and stops):
            raise broker.conflict('Select an existing Stop to edit')
        if not new and short:
            raise broker.conflict('Use a directional Stop ticket for shorts')
        qty = data.qty if new else Decimal(stops[0]['quantity']) if stops else abs(held)
        if qty > abs(held) or qty != int(qty):
            raise broker.conflict('Stop requires whole shares within the position')
        price = data.price
        if price is None:
            ref = self.reference(symbol_key(data.symbol)) if self.reference else {}
            if operation == 'ema-stop':
                price = broker.positive(ref.get(f'ema{data.ema}'))
            else:
                high, atr = broker.positive(ref.get('high')), broker.positive(ref.get('atr20'))
                if high and atr:
                    price = high - Decimal('1.1') * atr
            if price is not None:
                price = price.quantize(Decimal('.01'), rounding=ROUND_HALF_UP)
        timing = data.timing if new else 'close30' if operation == 'ema-stop' else 'gtc'
        settings = self.stop_timing(data.symbol, timing)
        await self.validate_stop(data.symbol, price, short)
        if stops:
            oid = stops[0]['order_id']
            return await self.runtime.trading.replace_equity_stop(
                oid, price, int(qty), released_child=self.released_child(oid), **settings)
        return await self.runtime.trading.place_stop(data.symbol, int(qty), price, short=short, **settings)

    async def pending_breakout(self, parent_id):
        parent = await self.runtime.rest.order(parent_id)
        children = [child for child in parent.get('childOrderStrategies', []) if child.get('status') in ACTIVE]
        if (str(parent.get('orderId')) != parent_id or parent.get('orderStrategyType') != 'TRIGGER'
                or broker.decimal_value(parent.get('filledQuantity')) != 0 or len(children) != 1):
            raise broker.conflict('Entry parent is no longer an unfilled order with one protective child')
        child = children[0]
        if (parent.get('status') not in broker.STOP_REPLACE_STATUSES or child.get('status') != 'AWAITING_PARENT_ORDER'
                or child.get('orderStrategyType') != 'SINGLE' or child.get('childOrderStrategies')):
            raise broker.conflict('Entry is no longer working with a waiting protective child')
        short = broker.map_order(parent)['instruction'] == 'SELL_SHORT'
        entry = broker.stop_replacement_payload(parent, 'SELL_SHORT' if short else 'BUY')
        protection = broker.stop_replacement_payload(child, 'BUY_TO_COVER' if short else 'SELL')
        first, second = entry['orderLegCollection'][0], protection['orderLegCollection'][0]
        if first['instrument'] != second['instrument'] or first['quantity'] != second['quantity']:
            raise broker.conflict('Entry and protective child have different symbols or quantities')
        return PendingBreakout(parent, child, first['instrument']['symbol'], first['quantity'], short,
                               Decimal(entry['stopPrice']), Decimal(protection['stopPrice']))

    async def replace_breakout(self, order_id, data, completed):
        if data.buy_stop is None and data.sell_stop is None:
            raise broker.BackendError(422, 'VALIDATION_FAILED', 'Choose at least one Stop price to change')
        gateway = self.runtime.trading
        try:
            async with asyncio.timeout(30):
                order_id = broker.order_id_value(order_id)
                order = await self.pending_breakout(order_id)
                child_id = broker.order_id_value(order.child.get('orderId'))
                short = order.short
                trigger, stop = (data.sell_stop, data.buy_stop) if short else (data.buy_stop, data.sell_stop)
                if (stop is not None or data.child_id is not None) and data.child_id != child_id:
                    raise broker.conflict('The protective child changed; refresh the current orders')
                entry, protection = trigger or order.entry, stop or order.protection
                if (entry, protection) == (order.entry, order.protection):
                    return {'result': 'accepted', 'replacements': []}
                buy, sell = (protection, entry) if short else (entry, protection)
                gateway.validate_breakout_risk(order.quantity, buy, sell, short=short)
                await self.check_entry(order.symbol, short)
                gateway.validate_breakout_quote(await gateway.trade_quote(order.symbol), buy, sell)
                if entry == order.entry:
                    result = await gateway.replace_equity_stop(child_id, protection, short=short, source_order=order.child)
                    change = {'side': 'buy' if short else 'sell', 'old_order_id': child_id,
                              'new_order_id': result['new_order_id']}
                else:
                    payload = broker.breakout_payload(
                        broker.stop_replacement_payload(order.parent, 'SELL_SHORT' if short else 'BUY', entry),
                        broker.stop_replacement_payload(order.child, 'BUY_TO_COVER' if short else 'SELL', protection),
                    )
                    await self.cancel_orders([broker.map_order(order.parent)], completed, entry_child_id=child_id)
                    await self.check_entry(order.symbol, short)
                    gateway.validate_breakout_quote(await gateway.trade_quote(order.symbol), buy, sell)
                    result = await gateway.submit(payload)
                    change = {'side': 'sell' if short else 'buy', 'old_order_id': order_id,
                              'new_order_id': result['order_id']}
                return {'result': 'accepted', 'replacements': [change]}
        except TimeoutError as error:
            raise broker.unknown() from error

    async def action(self, operation, payload, order_id=None):
        completed = []
        # One explicit financial workflow at a time, including its intermediate writes.
        async with self.runtime.trading.operation(('trade',)):
            try:
                result = await self._action(operation, payload, order_id, completed)
                change = next(iter(result.get('replacements', [])), result)
                oid = change.get('new_order_id') or change.get('order_id')
                if oid:
                    intent = 'cancel' if operation == 'cancel' else 'replace' if 'new_order_id' in change else 'place'
                    self.awaiting[oid] = (intent, asyncio.get_running_loop().time() + 15)
                return result
            except broker.BackendError as error:
                if completed:
                    error.details = {**(error.details or {}), 'cancel_requested': completed}
                    target = 'Entry' if operation == 'breakout' else 'Stop'
                    error.message = (f'{target} cancellation requested; follow-up result unknown. Check Schwab.'
                                     if error.code == 'ORDER_RESULT_UNKNOWN' else
                                     f'{target} cancellation requested; follow-up order not accepted. Check Schwab.')
                    if target == 'Stop':
                        error.message += ' Verify remaining Stop coverage.'
                raise

    async def _action(self, operation, payload, order_id, completed):
        gateway = self.runtime.trading
        if operation in ('atr-stop', 'ema-stop', 'position-stop'):
            model = NewStopRequest if operation == 'position-stop' else PositionStopRequest
            return await self.position_stop(operation, model.model_validate(payload))
        if operation in ('reduce', 'market-sell'):
            model = ReduceRequest if operation == 'reduce' else broker.MarketRequest
            return await self.reduce(model.model_validate(payload), completed)
        if operation in ('market-buy', 'market-short', 'breakout-buy', 'breakout-short'):
            short = operation.endswith('-short')
            model = broker.BreakoutRequest if operation.startswith('breakout-') else broker.MarketRequest
            data = model.model_validate(payload)
            await self.check_entry(data.symbol, short)
            if isinstance(data, broker.BreakoutRequest):
                return await gateway.enter_breakout(data.symbol, data.qty, data.buy_stop, data.sell_stop, short=short)
            return await gateway.enter_market(data.symbol, data.qty, short=short)
        if operation == 'breakout':
            return await self.replace_breakout(order_id, ReplaceBreakoutRequest.model_validate(payload), completed)
        if operation == 'stop':
            data = EditStopRequest.model_validate(payload)
            order_id = broker.order_id_value(order_id)
            raw = await self.runtime.rest.order(order_id)
            order = broker.map_order(raw)
            held, stops = await self.account_orders(order['symbol'])
            if (order['order_id'] != order_id or order['status'] not in broker.STOP_REPLACE_STATUSES
                    or not any(o['order_id'] == order_id for o in stops)):
                raise broker.conflict('Stop no longer belongs to this position')
            qty = data.qty if data.qty is not None else broker.positive(order['quantity'])
            reserved = sum(Decimal(o['quantity']) for o in stops if o['order_id'] != order_id)
            if qty is None or qty > abs(held) - reserved:
                raise broker.conflict('Stop quantity exceeds unreserved holding')
            await self.validate_stop(order['symbol'], data.new_stop, held < 0)
            return await gateway.replace_equity_stop(
                order_id, data.new_stop, data.qty, short=held < 0, released_child=self.released_child(order_id),
                source_order=raw, **self.stop_timing(order['symbol'], data.timing))
        if operation == 'cancel':
            return await gateway.cancel_order(order_id)
        raise broker.conflict('Unknown trade operation')
