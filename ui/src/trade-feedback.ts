import { $, dayKey, money, nyTime } from './types.js';
import { flattenOrders, type Execution, type Order, type SchwabState } from './schwab-data.js';

export type TradeNotice = {
    status: string; order_id?: string; order?: Order | null; symbol?: string | null;
    instruction?: string | null; quantity?: string | null; stop_price?: string | null;
};
const sides: Record<string, string> = { BUY: 'Buy', SELL: 'Sell', SELL_SHORT: 'Short', BUY_TO_COVER: 'Cover' };
const newest = (a: Execution, b: Execution) => Date.parse(b.time) - Date.parse(a.time);

function totals(legs: Execution[]) {
    const qty = legs.reduce((sum, leg) => sum + Number(leg.quantity), 0);
    const amount = legs.reduce((sum, leg) => sum + Number(leg.quantity) * Number(leg.price), 0);
    return { qty, amount, price: amount / qty };
}

export function todayFills(orders: Order[], day: string) {
    return flattenOrders(orders).flatMap(order => {
        if ((order.asset_type !== 'EQUITY' && order.asset_type !== 'ETF' && order.asset_type !== 'COLLECTIVE_INVESTMENT') || !sides[order.instruction ?? '']) return [];
        const legs = order.executions.filter(e => Number(e.quantity) > 0 && Number(e.price) > 0 &&
            dayKey(Date.parse(e.time) / 1000) === day).sort(newest);
        return legs.length ? [{ order, legs, ...totals(legs) }] : [];
    }).sort((a, b) => newest(a.legs[0], b.legs[0]));
}

export function tradeHealth(state: SchwabState | null, connected: boolean, now: number) {
    if (!connected || state?.health.auth_status === 'auth_required') return 'Offline';
    if (!state?.account_updated_at || !state.orders_updated_at) return state?.account_refresh_failed ? 'Offline' : 'Syncing';
    const h = state.health;
    const oldest = Math.min(Date.parse(state.account_updated_at), Date.parse(state.orders_updated_at));
    if (state.account_refresh_failed || h.schwab_rest !== 'connected' || now - oldest > 15000 ||
        h.schwab_stream !== 'connected' || !h.last_stream_message || now - Date.parse(h.last_stream_message) > 40000) return 'Delayed';
    if (h.auth_status !== 'valid' || !h.subscribed_at || oldest < Date.parse(h.subscribed_at)) return 'Syncing';
    return 'Live';
}

export type TodayFill = ReturnType<typeof todayFills>[number];

function span(text: string, className = '') {
    const node = document.createElement('span');
    node.textContent = text;
    node.className = className;
    return node;
}

function side(instruction?: string | null) {
    const name = sides[instruction ?? ''] ?? '';
    return span(name, name === 'Buy' || name === 'Cover' ? 'fill-buy' : 'fill-sell');
}

function fillRow({ order, legs, qty, amount, price }: TodayFill) {
    const multi = legs.length > 1;
    const row = document.createElement(multi ? 'details' : 'div');
    row.dataset.order = order.order_id ?? '';
    row.title = order.order_id ? 'Order ' + order.order_id : '';
    const line = document.createElement(multi ? 'summary' : 'div');
    line.className = 'fill-line';
    line.append(span(nyTime.format(Date.parse(legs[0].time))), span(order.symbol ?? '—', 'fill-symbol'),
        side(order.instruction), span(String(qty)), span(money(price)), span(money(amount)));
    row.append(line);
    if (multi) for (const leg of legs) {
        const detail = document.createElement('div');
        detail.className = 'fill-line fill-leg';
        detail.append(span(nyTime.format(Date.parse(leg.time))), span(leg.quantity), span(money(Number(leg.price))),
            span(money(Number(leg.quantity) * Number(leg.price))));
        row.append(detail);
    }
    return row;
}

const receipts = new Set(['Accepted', 'Change accepted', 'Canceling']);
const finalStates = new Set(['Canceled', 'Rejected', 'Expired', 'Filled']);

export class TradeFeedback {
    private state: SchwabState | null = null;
    private day = '';
    today: TodayFill[] = [];
    private fills = '';
    private cards = new Map<string, { node: HTMLElement; timer: number; notice: TradeNotice }>();

    constructor() {
        document.addEventListener('keydown', event => {
            if (event.key === 'Escape' && $('trade-fills').matches(':popover-open')) event.stopPropagation();
        }, true);
    }

    update(state: SchwabState | null, connected: boolean) {
        const changed = this.state?.orders_updated_at !== state?.orders_updated_at;
        if (this.state && !state) $('trade-fills').hidePopover();
        this.state = state;
        if (changed) {
            this.renderFills();
            if (state && this.cards.size) {
                const orders = flattenOrders(state.orders);
                for (const [id, card] of this.cards) {
                    const order = orders.find(o => o.order_id === id);
                    if (order?.status === 'FILLED' && card.notice.status === 'Filled') {
                        card.notice.order = order;
                        this.renderCard(card.node, card.notice);
                    }
                }
            }
        }
        this.tick(connected);
    }

    tick(connected: boolean) {
        if (!this.state) return;
        const now = Date.now();
        if (this.day !== dayKey(now / 1000)) this.renderFills();
        const health = tradeHealth(this.state, connected, now);
        const h = this.state.health;
        const label = h.fill_sound_failed ? health + ' · Sound unavailable' : health;
        const el = $('trade-health');
        if (el.textContent !== label) el.textContent = label;
        el.dataset.health = h.fill_sound_failed ? 'Delayed' : health;
        el.title = 'Schwab activity ' + (h.schwab_stream ?? '—') + ' · last message ' + (h.last_stream_message ?? '—') +
            '\nAccount ' + (this.state.account_updated_at ?? '—') + '\nOrders ' + (this.state.orders_updated_at ?? '—');
    }

    private renderFills() {
        this.day = dayKey(Date.now() / 1000);
        const updated = this.state?.orders_updated_at;
        const ready = updated && dayKey(Date.parse(updated) / 1000) === this.day;
        const rows = this.today = todayFills(this.state?.orders ?? [], this.day);
        const signature = ready ? JSON.stringify(rows.map(r => [r.order.order_id, r.legs])) : 'loading';
        if (signature === this.fills) return;
        this.fills = signature;
        $('trade-fills-count').textContent = rows.length ? String(rows.length) : '';
        const list = $('trade-fills-list');
        const open = new Set(Array.from(list.querySelectorAll<HTMLElement>('details[open]'), el => el.dataset.order));
        list.replaceChildren();
        if (!rows.length) {
            list.append(span(ready ? 'No fills today' : 'Waiting for orders', 'fills-empty'));
            return;
        }
        const header = document.createElement('div');
        header.className = 'fill-line fill-columns';
        header.append(...['Time', 'Symbol', 'Side', 'Qty', 'Avg', 'Amount'].map(label => span(label)));
        list.append(header);
        for (const fill of rows) {
            const row = fillRow(fill);
            if (open.has(row.dataset.order)) row.setAttribute('open', '');
            list.append(row);
        }
    }

    notice(next: TradeNotice) {
        const key = next.order_id ?? crypto.randomUUID();
        const previous = this.cards.get(key);
        // The stream can beat the HTTP receipt. Never downgrade a confirmed result.
        const prior = previous?.notice;
        if (previous && prior && (finalStates.has(prior.status) ||
            (receipts.has(next.status) && next.status !== 'Canceling' && !receipts.has(prior.status)))) {
            previous.notice = { ...next, ...prior, symbol: prior.symbol || next.symbol };
            this.renderCard(previous.node, previous.notice);
            return;
        }
        const notice = { ...prior, ...next, symbol: next.symbol || prior?.symbol, order: next.order ?? prior?.order };
        const node = previous?.node ?? document.createElement('div');
        this.renderCard(node, notice);
        if (previous) window.clearTimeout(previous.timer);
        this.cards.delete(key);
        this.cards.set(key, { node, notice, timer: window.setTimeout(() => this.dismiss(key), 5000) });
        $('trade-toasts').prepend(node);
        if (this.cards.size > 2) this.dismiss(this.cards.keys().next().value!);
    }

    private dismiss(key: string) {
        const card = this.cards.get(key)!;
        window.clearTimeout(card.timer);
        card.node.remove();
        this.cards.delete(key);
    }

    private renderCard(node: HTMLElement, notice: TradeNotice) {
        const { order, status } = notice;
        const symbol = order?.symbol || notice.symbol || (notice.order_id ? '#' + notice.order_id : 'Order');
        const filled = status === 'Filled';
        const actual = filled && order?.status === 'FILLED' && order.executions.length ? totals(order.executions) : null;
        const stop = order?.stop_price ?? notice.stop_price;
        const qty = actual?.qty ?? order?.quantity ?? notice.quantity;
        const price = filled ? (actual ? '@ ' + money(actual.price) : '') : stop ? 'Stop ' + money(Number(stop)) :
            (order?.order_type === 'MARKET' || notice.stop_price === null ? 'Market' : '');
        node.className = 'trade-toast';
        node.dataset.status = status;
        node.replaceChildren(span(symbol, 'fill-symbol'), side(order?.instruction ?? notice.instruction),
            span([qty, price].filter(Boolean).join(' ')), span(status, 'trade-result'));
    }
}
