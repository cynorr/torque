// Native Schwab response fields and read-only account calculations.
export const SPREAD_WARNING_PERCENT = 0.5;
export const numeric = (value) => value == null || value === '' || !Number.isFinite(Number(value)) ? null : Number(value);
export function openPercent(position) {
    const pnl = numeric(position?.open_profit_loss), qty = numeric(position?.quantity), price = numeric(position?.average_price);
    return pnl != null && qty != null && price != null && Math.abs(qty) * price > 0 ? pnl / (Math.abs(qty) * price) * 100 : null;
}
export function flattenOrders(orders) {
    const found = new Map();
    const visit = (items) => { for (const item of items) {
        const key = item.order_id ?? item;
        if (!found.has(key))
            found.set(key, item);
        visit(item.child_orders);
    } };
    visit(orders);
    return [...found.values()];
}
const active = new Set(['WORKING', 'AWAITING_STOP_CONDITION', 'AWAITING_PARENT_ORDER', 'AWAITING_RELEASE_TIME', 'PENDING_ACTIVATION', 'QUEUED', 'PENDING_REPLACE', 'PENDING_CANCEL', 'PARTIALLY_FILLED', 'ACCEPTED', 'PENDING_ACKNOWLEDGEMENT']);
export const activeOrders = (row) => flattenOrders(row.orders).filter(order => order.status != null && active.has(order.status) && order.symbol === row.ticker);
const isEntry = (order) => order.instruction === 'BUY' || order.instruction === 'SELL_SHORT';
export const isExit = (order) => order.instruction === 'SELL' || order.instruction === 'BUY_TO_COVER';
export const entryOrders = (row) => activeOrders(row).filter(isEntry);
const replaceable = new Set(['WORKING', 'AWAITING_STOP_CONDITION', 'QUEUED', 'ACCEPTED', 'PENDING_ACTIVATION', 'AWAITING_RELEASE_TIME']);
const standardStop = (order) => order.supported_asset && order.session === 'NORMAL' && order.order_type === 'STOP';
export function editableStop(order) {
    return !!order.order_id && standardStop(order) && isExit(order) && order.strategy_type === 'SINGLE' &&
        !order.child_orders.length && !Number(order.filled_quantity) && replaceable.has(order.status ?? '') &&
        (order.editable === true || order.released_child || ['PENDING_ACTIVATION', 'AWAITING_RELEASE_TIME'].includes(order.status ?? ''));
}
export function pendingBreakout(parent) {
    const children = parent.child_orders.filter(order => active.has(order.status ?? ''));
    const [child] = children, qty = numeric(parent.quantity);
    const pricedStop = (order) => standardStop(order) && (numeric(order.stop_price) ?? 0) > 0;
    if (parent.order_id && !Number(parent.filled_quantity) && pricedStop(parent) && isEntry(parent) && parent.strategy_type === 'TRIGGER' &&
        replaceable.has(parent.status ?? '') && qty != null && qty > 0 &&
        Number.isSafeInteger(qty) && children.length === 1 && pricedStop(child) && child.instruction === (parent.instruction === 'BUY' ? 'SELL' : 'BUY_TO_COVER') &&
        child.strategy_type === 'SINGLE' && child.status === 'AWAITING_PARENT_ORDER' && !child.child_orders.length &&
        child.symbol === parent.symbol && numeric(child.quantity) === qty)
        return { parent, child };
    return null;
}
function entryTerms(order) {
    const qty = numeric(order.quantity), price = numeric(order.stop_price);
    const amount = qty != null && price != null ? qty * price : null;
    return { qty, price, amount };
}
export function entryAmount(row) {
    const values = entryOrders(row).map(order => entryTerms(order).amount);
    return values.length && values.every(value => value != null) ? values.reduce((sum, value) => sum + value, 0) : null;
}
export function holdingTag(row) {
    if (Number(row.position?.quantity) < 0 || entryOrders(row).some(order => order.instruction === 'SELL_SHORT'))
        return 'Short';
    if (entryOrders(row).length)
        return row.position ? 'Add' : 'Entry';
    return row.position && row.is_new ? 'NEW' : '';
}
export function stopPnl(price, cost, qty, short) {
    if (price == null || cost == null || cost <= 0)
        return { pnlPercent: null, pnl: null };
    const difference = short ? cost - price : price - cost;
    return { pnlPercent: difference / cost * 100, pnl: qty * difference };
}
export function holdingDetails(row) {
    const result = [];
    const addStop = (order, cost, cancelId) => {
        const qty = numeric(order.quantity), price = numeric(order.stop_price);
        if (qty == null)
            return;
        result.push({ key: 'stop-' + order.order_id, kind: 'Stop', date: null, days: null, qty, price,
            amount: price != null ? qty * price : null, ...stopPnl(price, cost, qty, order.instruction === 'BUY_TO_COVER'), cancelId });
    };
    for (const trade of row.trades ?? []) {
        const sold = trade.side === 'SELL' || trade.side === 'BUY_TO_COVER';
        const kind = { BUY: 'Buy', SELL: 'Sold', SELL_SHORT: 'Short', BUY_TO_COVER: 'Cover' };
        result.push({ tradeId: trade.order_id, key: 'trade-' + trade.order_id, kind: kind[trade.side], date: trade.date,
            days: sold ? trade.holding_days : null, qty: Number(trade.quantity), price: numeric(trade.price),
            amount: numeric(trade.amount), pnlPercent: sold ? numeric(trade.pnl_percent) : null,
            pnl: sold ? numeric(trade.pnl) : null, cancelId: null });
    }
    const orders = activeOrders(row);
    const stops = new Map(orders.filter(order => isExit(order) && order.order_type === 'STOP')
        .map(order => [order.order_id ?? order, order]));
    for (const order of orders.filter(isEntry)) {
        const entry = entryTerms(order);
        if (entry.qty != null)
            result.push({ key: 'entry-' + order.order_id, kind: 'Entry', date: null, days: null,
                ...entry, qty: entry.qty, pnlPercent: null, pnl: null, cancelId: order.cancelable ? order.order_id : null });
        for (const child of flattenOrders(order.child_orders)) {
            const key = child.order_id ?? child, stop = stops.get(key);
            if (!stop)
                continue;
            addStop(stop, entry.price, null);
            stops.delete(key);
        }
    }
    const average = numeric(row.position?.average_price);
    for (const stop of stops.values())
        addStop(stop, average, stop.cancelable ? stop.order_id : null);
    return result;
}
