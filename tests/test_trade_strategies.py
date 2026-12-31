"""Financial request sequencing only: dummy credentials/transport, no live writes."""
import json
from datetime import datetime, timezone

import httpx
import pytest

from data_service import schwab_backend as broker
from data_service.schwab import SchwabService, PositionStopRequest
from pydantic import ValidationError
from test_schwab_backend import Broker, MemoryStore, credentials, raw_order


class StrategyBroker(Broker):
    def __init__(self, stops):
        super().__init__()
        self.order_list = stops
        self.account['securitiesAccount']['positions'][0]['longQuantity'] = 100
        self.reject_replace = False
        self.unknown_replace = False
        self.pending_cancel = False
        self.after_cancel = None
        self.after_replace = None

    async def __call__(self, request):
        if request.method == 'PUT' and self.reject_replace:
            self.requests.append(request)
            return httpx.Response(400, json={'message': 'Replacement unsupported'})
        if request.method == 'PUT' and self.unknown_replace:
            self.requests.append(request)
            raise httpx.ReadTimeout('uncertain', request=request)
        result = await super().__call__(request)
        if request.method == 'PUT' and result.status_code == 201 and self.after_replace:
            return self.after_replace(request)
        if request.method == 'DELETE':
            oid = request.url.path.rsplit('/', 1)[1]
            for stop in self.order_list:
                if str(stop['orderId']) == oid:
                    stop['status'] = 'PENDING_CANCEL' if self.pending_cancel else 'CANCELED'
                    if not self.pending_cancel:
                        for child in stop.get('childOrderStrategies', []):
                            if child['status'] == 'AWAITING_PARENT_ORDER':
                                child['status'] = 'CANCELED'
                    if self.after_cancel:
                        self.after_cancel(stop)
        if request.method == 'GET' and '/orders/' in request.url.path:
            oid = request.url.path.rsplit('/', 1)[1]
            order = next((o for o in self.order_list if str(o['orderId']) == oid), None)
            return httpx.Response(200, json=order) if order else httpx.Response(404, json={})
        return result


@pytest.fixture
async def strategy():
    server = StrategyBroker([raw_order(quantity=100, orderLegCollection=raw_order()['orderLegCollection'])])
    http = httpx.AsyncClient(transport=httpx.MockTransport(server))
    runtime = broker.Runtime(http=http, store=MemoryStore(credentials()))
    await runtime.rest.initialize_account()
    trade = SchwabService(runtime)
    # Static reference values test payload construction, not market-data computation.
    now = int(datetime(2026, 11, 17, 15, tzinfo=timezone.utc).timestamp())
    trade.reference = lambda symbol: {'high': 100, 'atr20': 5, 'ema10': 94, 'ema20': 95,
                                     'server_time': now, 'session_close': now + 21600,
                                     'release_at': now + 19800}
    yield trade, server
    await runtime.close()


def payloads(server):
    return [(r.method, json.loads(r.content) if r.content else None) for r in server.writes()]


@pytest.mark.asyncio
@pytest.mark.parametrize('asset_type', ['ETF', 'COLLECTIVE_INVESTMENT'])
async def test_reduce_etf_by_half_resizes_stop_before_sale(strategy, asset_type):
    trade, server = strategy
    position = server.account['securitiesAccount']['positions'][0]
    position.update(longQuantity=50, instrument={'symbol': 'BUG', 'assetType': asset_type})
    stop = server.order_list[0]
    stop.update(quantity=50, stopPrice=62.26)
    stop['orderLegCollection'][0].update(quantity=50, instrument=position['instrument'])
    server.quote['BUG'] = dict(server.quote['NVDA'], assetMainType=asset_type)
    server.after_replace = confirm_resize(server)
    result = await trade.action('reduce', {'symbol': 'BUG', 'qty': 25, 'position': 50})
    assert result['result'] == 'accepted' and result['protection_changed']
    writes = payloads(server)
    assert [(method, body['orderType']) for method, body in writes] == [('PUT', 'STOP'), ('POST', 'MARKET')]
    assert writes[0][1]['stopPrice'] == '62.26'
    for _, body in writes:
        leg, = body['orderLegCollection']
        assert leg['instruction'] == 'SELL' and leg['quantity'] == 25
        assert leg['instrument'] == {'symbol': 'BUG', 'assetType': 'EQUITY'}


@pytest.mark.asyncio
@pytest.mark.parametrize('reserved,expected', [(50, ['POST']), (100, ['PUT', 'POST'])])
async def test_reduce_resizes_protection_only_when_needed(strategy, reserved, expected):
    trade, server = strategy
    server.order_list[0].update(quantity=reserved, duration='DAY', releaseTime='2026-11-17T20:30:00Z')
    server.after_replace = confirm_resize(server)
    result = await trade.action('reduce', {'symbol': 'NVDA', 'qty': 30, 'position': 100})
    if reserved == 100:
        body = payloads(server)[0][1]
        assert body['orderLegCollection'][0]['quantity'] == 70
        assert body['stopPrice'] == '90.00' and body['releaseTime'] == '2026-11-17T20:30:00Z'
        assert result['protection_changed']
    writes = payloads(server)
    assert result['result'] == 'accepted'
    assert [method for method, _ in writes] == expected
    assert writes[-1][1]['orderLegCollection'][0]['quantity'] == 30
    assert writes[-1][1]['orderType'] == 'MARKET'


@pytest.mark.asyncio
async def test_active_entry_child_does_not_reserve_current_holding(strategy):
    trade, server = strategy
    child = raw_order(124, status='AWAITING_PARENT_ORDER')
    parent = raw_order(123, orderStrategyType='TRIGGER', childOrderStrategies=[child])
    parent['orderLegCollection'][0]['instruction'] = 'BUY'
    server.order_list = [parent]
    await trade.action('market-sell', {'symbol': 'NVDA', 'qty': 30})
    assert [m for m, _ in payloads(server)] == ['POST']


@pytest.mark.asyncio
@pytest.mark.parametrize('asset_type', ['EQUITY', 'ETF', 'COLLECTIVE_INVESTMENT'])
async def test_released_stop_edit_with_standalone_copy(strategy, asset_type):
    trade, server = strategy
    stop = raw_order(124, status='WORKING', stopPrice='62.26', editable=False)
    parent = raw_order(123, orderStrategyType='TRIGGER', status='FILLED', childOrderStrategies=[stop])
    parent['orderLegCollection'][0]['instruction'] = 'BUY'
    for order in (parent, stop):
        order['orderLegCollection'][0]['instrument']['assetType'] = asset_type
    server.order_list = [stop, parent]
    await trade.action('stop', {'new_stop': '63.00'}, '124')
    copies = [o for o in broker.flatten_orders(trade.runtime.state.orders) if o['order_id'] == '124']
    assert len(copies) == 2 and all(o['supported_asset'] and o['released_child'] for o in copies)
    assert [method for method, _ in payloads(server)] == ['PUT']


@pytest.mark.asyncio
@pytest.mark.parametrize('changes, fills, writes', [
    ({'buy_stop': '103'}, False, ['DELETE', 'POST']),
    ({'sell_stop': '96', 'child_id': '124'}, False, ['PUT']),
    ({'buy_stop': '103', 'sell_stop': '96', 'child_id': '124'}, False, ['DELETE', 'POST']),
    ({'buy_stop': '103', 'sell_stop': '96', 'child_id': '124'}, True, ['DELETE']),
])
@pytest.mark.parametrize('asset_type', ['EQUITY', 'ETF', 'COLLECTIVE_INVESTMENT'])
async def test_breakout_edit_reuses_child_id_or_cancels_before_recreating(strategy, changes, fills, writes, asset_type):
    trade, server = strategy
    child = raw_order(124, status='AWAITING_PARENT_ORDER', stopPrice='95', editable=False)
    parent = raw_order(123, orderStrategyType='TRIGGER', childOrderStrategies=[child],
                       duration='DAY', stopPrice='102', editable=False)
    parent['childOrderStrategies'].insert(0, raw_order(122, status='REPLACED', stopPrice='94'))
    parent['orderLegCollection'][0]['instruction'] = 'BUY'
    for order in (parent, child):
        order['orderLegCollection'][0]['instrument']['assetType'] = asset_type
    mapped = broker.map_order(parent)
    pending = mapped['child_orders'][-1]
    assert mapped['supported_asset'] and pending['supported_asset'] and not pending['released_child']
    server.order_list = [parent]

    def replace(request):
        assert request.url.path.endswith('/orders/124')
        body = json.loads(request.content)
        assert body['orderStrategyType'] == 'SINGLE'
        assert 'childOrderStrategies' not in body
        assert body['stopPrice'] == changes['sell_stop']
        child['status'] = 'REPLACED'
        parent['childOrderStrategies'].append({**child, 'orderId': 202, 'status': 'AWAITING_PARENT_ORDER',
                                              'stopPrice': body['stopPrice']})
        return httpx.Response(201, headers={'Location': '/accounts/hash/orders/202'})

    server.after_replace = replace
    if fills:
        server.after_cancel = lambda order: order.update(filledQuantity=1)
        with pytest.raises(broker.BackendError) as caught:
            await trade.action('breakout', changes, '123')
        assert caught.value.code == 'ORDER_CONFLICT'
        assert caught.value.details['cancel_requested'] == ['123']
    else:
        result = await trade.action('breakout', changes, '123')
        if 'buy_stop' in changes:
            assert result['replacements'] == [{'side': 'buy', 'old_order_id': '123', 'new_order_id': '456'}]
            assert server.writes()[0].url.path.endswith('/orders/123')
            submitted = json.loads(server.writes()[1].content)
            assert submitted['orderStrategyType'] == 'TRIGGER'
            assert submitted['orderLegCollection'][0]['quantity'] == 10
            assert submitted['stopPrice'] == changes['buy_stop']
            protection, = submitted['childOrderStrategies']
            assert protection['stopPrice'] == changes.get('sell_stop', '95')
            assert protection['duration'] == 'GOOD_TILL_CANCEL'
            assert protection['orderLegCollection'][0]['quantity'] == 10
        else:
            assert result['replacements'] == [{'side': 'sell', 'old_order_id': '124', 'new_order_id': '202'}]
            assert [item['orderId'] for item in parent['childOrderStrategies'] if item['status'] == 'AWAITING_PARENT_ORDER'] == [202]
    assert [request.method for request in server.writes()] == writes
    assert [int(req.url.path.rsplit('/', 1)[1]) for req in server.requests
            if req.method == 'GET' and '/orders/' in req.url.path] == ([123, 123] if 'buy_stop' in changes else [123])


@pytest.mark.asyncio
@pytest.mark.parametrize('count,expected', [(0, ['POST']), (1, ['PUT'])])
async def test_atr_creates_full_or_preserves_single_stop_size(strategy, count, expected):
    trade, server = strategy
    server.order_list = [raw_order(123 + i) for i in range(count)]
    await trade.action('atr-stop', {'symbol': 'NVDA'})
    writes = payloads(server)
    assert [m for m, _ in writes] == expected
    order = writes[-1][1]
    assert order['stopPrice'] == '94.50'
    assert order['orderLegCollection'][0]['quantity'] == (10 if count else 100)
    assert order['duration'] == 'GOOD_TILL_CANCEL' and 'releaseTime' not in order


@pytest.mark.asyncio
async def test_invalid_stop_stops_before_any_cancellation(strategy):
    trade, server = strategy
    with pytest.raises(broker.BackendError, match='RISK_LIMIT_EXCEEDED'):
        await trade.action('ema-stop', {'symbol': 'NVDA', 'ema': 20, 'price': '100'})
    assert server.writes() == []


@pytest.mark.asyncio
async def test_ema_day_release_replaces_stop(strategy):
    trade, server = strategy
    await trade.action('ema-stop', {'symbol': 'NVDA', 'ema': 20})
    writes = payloads(server)
    assert [m for m, _ in writes] == ['PUT']
    order = writes[-1][1]
    assert order['stopPrice'] == '95.00' and order['duration'] == 'DAY'
    assert order['session'] == 'NORMAL' and order['releaseTime'] == '2026-11-17T20:30:00Z'
    assert order['orderLegCollection'][0]['quantity'] == 100


@pytest.mark.asyncio
async def test_ema_unknown_replace_never_cancels_or_reposts(strategy):
    trade, server = strategy
    server.unknown_replace = True
    with pytest.raises(broker.BackendError, match='ORDER_RESULT_UNKNOWN'):
        await trade.action('ema-stop', {'symbol': 'NVDA', 'ema': 10})
    assert [m for m, _ in payloads(server)] == ['PUT']


@pytest.mark.asyncio
async def test_edit_delayed_stop_quantity_preserves_day_and_release_time(strategy):
    trade, server = strategy
    server.order_list[0].update(duration='DAY', releaseTime='2026-11-17T20:30:00Z',
                                status='AWAITING_RELEASE_TIME', editable=False)
    await trade.action('stop', {'new_stop': '92.00', 'qty': 70}, '123')
    writes = payloads(server)
    assert len(writes) == 1 and writes[0][0] == 'PUT'
    order = writes[0][1]
    assert order['orderLegCollection'][0]['quantity'] == 70
    assert order['duration'] == 'DAY' and order['releaseTime'] == '2026-11-17T20:30:00Z'
    assert broker.map_order(server.order_list[0])['release_time'] == order['releaseTime']


@pytest.mark.asyncio
async def test_manual_atr_price_is_not_replaced_with_formula(strategy):
    trade, server = strategy
    await trade.action('atr-stop', {'symbol': 'NVDA', 'price': '93.12'})
    assert payloads(server)[0][1]['stopPrice'] == '93.12'


@pytest.mark.asyncio
async def test_ema_after_activation_is_immediate_day_and_after_close_has_no_writes(strategy):
    trade, server = strategy
    ref = trade.reference('NVDA.US')
    trade.reference = lambda symbol: {**ref, 'server_time': ref['release_at'] + 1}
    await trade.action('ema-stop', {'symbol': 'NVDA', 'ema': 10})
    assert 'releaseTime' not in payloads(server)[-1][1]
    server.requests.clear()
    trade.reference = lambda symbol: {**ref, 'server_time': ref['session_close']}
    with pytest.raises(broker.BackendError, match='ORDER_CONFLICT'):
        await trade.action('ema-stop', {'symbol': 'NVDA', 'ema': 10})
    assert server.writes() == []


@pytest.mark.asyncio
async def test_failed_market_after_cancel_reports_partial_progress(strategy):
    trade, server = strategy
    original = trade.runtime.trading.exit_market
    async def rejected(*args, **kwargs):
        raise broker.BackendError(502, 'SCHWAB_REJECTED', 'Rejected')
    trade.runtime.trading.exit_market = rejected
    try:
        with pytest.raises(broker.BackendError) as error:
            await trade.action('market-sell', {'symbol': 'NVDA', 'qty': 100})
        assert error.value.details['cancel_requested'] == ['123']
        assert 'follow-up order not accepted' in error.value.message
        assert [m for m, _ in payloads(server)] == ['DELETE']
    finally:
        trade.runtime.trading.exit_market = original


@pytest.mark.asyncio
async def test_market_waits_for_canceled_readback_before_selling(strategy):
    trade, server = strategy
    server.pending_cancel = True
    original = server.__call__
    reads = []
    async def transport(request):
        if request.method == 'GET' and '/orders/' in request.url.path:
            reads.append(request)
            assert all(r.method != 'POST' for r in server.writes())
            if len(reads) == 2:
                server.order_list[0]['status'] = 'CANCELED'
        return await original(request)
    trade.runtime.http._transport = httpx.MockTransport(transport)
    await trade.action('market-sell', {'symbol': 'NVDA', 'qty': 100})
    assert len(reads) == 2
    assert [m for m, _ in payloads(server)] == ['DELETE', 'POST']


@pytest.mark.asyncio
async def test_entry_and_duplicate_stop_projection_do_not_duplicate_cancels(strategy):
    trade, server = strategy
    stop = raw_order(124)
    parent = raw_order(123, status='FILLED', childOrderStrategies=[stop])
    parent['orderLegCollection'][0]['instruction'] = 'BUY'
    server.order_list = [parent, stop]
    await trade.action('market-sell', {'symbol': 'NVDA', 'qty': 100})
    assert [m for m, _ in payloads(server)] == ['DELETE', 'POST']


@pytest.mark.asyncio
async def test_stop_quantity_cannot_exceed_holding_or_other_reserved_stops(strategy):
    trade, server = strategy
    server.order_list = [raw_order(123), raw_order(124, quantity=80)]
    with pytest.raises(broker.BackendError, match='ORDER_CONFLICT'):
        await trade.action('stop', {'new_stop': '92.00', 'qty': 30}, '123')
    assert server.writes() == []


@pytest.mark.parametrize('qty', [0, -1, True, '10', 10.5])
def test_new_stop_quantity_keeps_strict_whole_share_contract(qty):
    with pytest.raises(ValidationError):
        broker.ReplaceRequest.model_validate({'new_stop': '92', 'qty': qty})


def test_strategy_request_does_not_accept_max_or_client_full_position_quantity():
    for payload in ({'symbol': 'NVDA', 'ema': 'Max'}, {'symbol': 'NVDA', 'qty': 10}):
        with pytest.raises(ValidationError):
            PositionStopRequest.model_validate(payload)


def confirm_resize(server):
    def confirm(request):
        body = json.loads(request.content)
        server.order_list = [raw_order(202, **body, quantity=body['orderLegCollection'][0]['quantity'])]
        return httpx.Response(201, headers={'Location': '/accounts/hash/orders/202'})
    return confirm


def set_short(server, shares=100):
    position = server.account['securitiesAccount']['positions'][0]
    position.update(longQuantity=0, shortQuantity=shares, shortOpenProfitLoss=40)
    server.order_list = []


@pytest.mark.asyncio
async def test_short_entry_and_bracket_use_bid_and_mirrored_legs(strategy):
    trade, server = strategy
    set_short(server, 0)
    data = {'symbol': 'NVDA', 'qty': 10}
    await trade.action('market-short', data)
    await trade.action('breakout-short', dict(data, sell_stop='98', buy_stop='102'))
    market, entry = [body for _, body in payloads(server)]
    assert market['orderType'] == 'MARKET' and market['orderLegCollection'][0]['instruction'] == 'SELL_SHORT'
    assert entry['orderStrategyType'] == 'TRIGGER' and entry['duration'] == 'DAY'
    assert entry['stopPrice'] == '98' and entry['orderLegCollection'][0]['instruction'] == 'SELL_SHORT'
    child, = entry['childOrderStrategies']
    assert child['duration'] == 'GOOD_TILL_CANCEL' and child['stopPrice'] == '102'
    assert child['orderLegCollection'][0]['instruction'] == 'BUY_TO_COVER'
    assert child['orderLegCollection'][0]['quantity'] == 10
    for trigger, stop in [('99.90', '101'), ('98', '100'), ('98', '113')]:
        with pytest.raises(broker.BackendError, match='RISK_LIMIT_EXCEEDED'):
            await trade.action('breakout-short', dict(data, sell_stop=trigger, buy_stop=stop))
    assert len(server.writes()) == 2


@pytest.mark.asyncio
async def test_direction_and_stale_position_guard(strategy):
    trade, server = strategy
    data = {'symbol': 'NVDA', 'qty': 10}
    with pytest.raises(broker.BackendError):
        await trade.action('market-short', data)
    set_short(server)
    with pytest.raises(broker.BackendError):
        await trade.action('market-buy', data)
    with pytest.raises(broker.BackendError):
        await trade.action('reduce', dict(data, position=100))
    with pytest.raises(broker.BackendError):
        await trade.action('reduce', dict(data, position=-90))
    assert trade.held_symbols() == {'NVDA.US'}
    assert trade.runtime.state.positions[0]['open_profit_loss'] == '40'
    set_short(server, 0)
    server.order_list = [raw_order()]
    server.order_list[0]['orderLegCollection'][0]['instruction'] = 'BUY'
    with pytest.raises(broker.BackendError):
        await trade.action('market-short', data)
    assert not server.writes()


@pytest.mark.asyncio
async def test_short_protection_timing_reduce_and_cover(strategy):
    trade, server = strategy
    set_short(server)
    data = dict(symbol='NVDA', position=-100, qty=100)
    with pytest.raises(broker.BackendError, match='RISK_LIMIT_EXCEEDED'):
        await trade.action('position-stop', dict(data, price='100', timing='gtc'))
    await trade.action('position-stop', dict(data, price='104', timing='close30'))
    order = payloads(server)[0][1]
    assert order['orderLegCollection'][0]['instruction'] == 'BUY_TO_COVER'
    assert order['releaseTime'] == '2026-11-17T20:30:00Z'
    server.order_list = [raw_order(123, **order, quantity=100)]
    await trade.action('stop', {'new_stop': '103', 'timing': 'gtc'}, '123')
    assert 'releaseTime' not in payloads(server)[1][1]
    server.after_replace = confirm_resize(server)
    await trade.action('reduce', dict(data, qty=30))
    assert [method for method, _ in payloads(server)] == ['POST', 'PUT', 'PUT', 'POST']
    assert all(body['orderLegCollection'][0]['instruction'] == 'BUY_TO_COVER' for _, body in payloads(server))
    set_short(server, 70)
    await trade.action('reduce', {'symbol': 'NVDA', 'position': -70, 'qty': 70})
    assert payloads(server)[-1][1]['orderLegCollection'][0]['instruction'] == 'BUY_TO_COVER'


@pytest.mark.asyncio
@pytest.mark.parametrize('status', ['missing', 'rejected', 'uncertain', 'changed'])
async def test_resize_must_be_confirmed_before_reduce(strategy, status):
    trade, server = strategy
    server.reject_replace = status == 'rejected'
    server.unknown_replace = status == 'uncertain'
    if status == 'changed':
        def change(request):
            server.account['securitiesAccount']['positions'][0]['longQuantity'] = 99
            return confirm_resize(server)(request)
        server.after_replace = change
    with pytest.raises(broker.BackendError):
        await trade.action('reduce', {'symbol': 'NVDA', 'qty': 30, 'position': 100})
    assert [m for m, _ in payloads(server)] == ['PUT']


@pytest.mark.asyncio
async def test_multi_stop_requires_selection_and_no_rejected_replace_fallback(strategy):
    trade, server = strategy
    server.order_list = [raw_order(i, quantity=50) for i in (123, 124)]
    for operation, payload in [('reduce', dict(qty=30, position=100)), ('atr-stop', {})]:
        with pytest.raises(broker.BackendError):
            await trade.action(operation, dict(symbol='NVDA', **payload))
    assert not server.writes()
    server.order_list.pop()
    server.reject_replace = True
    with pytest.raises(broker.BackendError):
        await trade.action('ema-stop', {'symbol': 'NVDA'})
    assert [m for m, _ in payloads(server)] == ['PUT']


@pytest.mark.asyncio
async def test_pending_short_child_and_parent_edits(strategy):
    trade, server = strategy
    set_short(server, 0)
    child = raw_order(124, status='AWAITING_PARENT_ORDER', stopPrice='105', editable=False)
    parent = raw_order(123, orderStrategyType='TRIGGER', childOrderStrategies=[child], duration='DAY', stopPrice='98')
    parent['orderLegCollection'][0]['instruction'] = 'SELL_SHORT'
    child['orderLegCollection'][0]['instruction'] = 'BUY_TO_COVER'
    server.order_list = [parent]
    await trade.action('breakout', {'buy_stop': '104', 'child_id': '124'}, '123')
    await trade.action('breakout', {'sell_stop': '97', 'child_id': '124'}, '123')
    assert [m for m, _ in payloads(server)] == ['PUT', 'DELETE', 'POST']
    assert payloads(server)[0][1]['orderLegCollection'][0]['instruction'] == 'BUY_TO_COVER'
    entry = payloads(server)[-1][1]
    assert entry['stopPrice'] == '97' and entry['orderLegCollection'][0]['instruction'] == 'SELL_SHORT'
    assert entry['childOrderStrategies'][0]['stopPrice'] == '105'


@pytest.mark.asyncio
async def test_reduce_does_not_overwrite_external_stop_edit(strategy):
    trade, server = strategy
    original = server.__call__

    async def transport(request):
        if request.method == 'GET' and request.url.path.endswith('/orders/123'):
            server.order_list[0]['stopPrice'] = '91.00'
        return await original(request)

    trade.runtime.http._transport = httpx.MockTransport(transport)
    with pytest.raises(broker.BackendError, match='ORDER_CONFLICT'):
        await trade.action('reduce', {'symbol': 'NVDA', 'qty': 30, 'position': 100})
    assert not server.writes()


@pytest.mark.asyncio
async def test_full_cover_waits_for_all_active_stops_and_ignores_pending_child(strategy):
    trade, server = strategy
    set_short(server)
    stops = [raw_order(i, quantity=50, stopPrice='105') for i in (123, 124)]
    child = raw_order(126, status='AWAITING_PARENT_ORDER', stopPrice='104')
    for order in stops + [child]:
        order['orderLegCollection'][0]['instruction'] = 'BUY_TO_COVER'
    parent = raw_order(125, orderStrategyType='TRIGGER', childOrderStrategies=[child])
    parent['orderLegCollection'][0]['instruction'] = 'SELL_SHORT'
    server.order_list = [*stops, parent]
    await trade.action('reduce', {'symbol': 'NVDA', 'qty': 100, 'position': -100})
    assert [method for method, _ in payloads(server)] == ['DELETE', 'DELETE', 'POST']
    assert child['status'] == 'AWAITING_PARENT_ORDER'
    assert payloads(server)[-1][1]['orderLegCollection'][0]['instruction'] == 'BUY_TO_COVER'
