import type { Panel } from './chart.js';
import { $, dayKey, type View } from './types.js';
import { numeric, editableStop, activeOrders, flattenOrders, pendingBreakout, type SchwabState, type Order } from './schwab-data.js';
import { palette } from './palette.js';
import { TradeLines, type TradeLine } from './trade-lines.js';
import { warningCapsule } from './warnings.js';

const SPREAD_WARNING_PERCENT = 0.5;

export function quantityStep(price: number) {
    const target = Math.max(1, 500 / price), magnitude = 10 ** Math.floor(Math.log10(target));
    return Math.max(1, [1, 2, 5, 10].map(n => n * magnitude).reduce((a, b) => Math.abs(a - target) < Math.abs(b - target) ? a : b));
}
export function suggestedBuy(high: number | null, ask: number | null) {
    return high != null && ask != null ? Math.max(high, Math.round((ask + .01) * 100) / 100).toFixed(2) : '';
}

export function quantityScale(maximum: number, step: number) {
    // Single-share steps start at 1. Coarser steps keep their existing whole multiples.
    const offset = step === 1 ? 1 : 0;
    const lastSlot = maximum > 1 ? Math.ceil((maximum - offset) / step) : 0;
    return {
        maximum,
        lastSlot,
        quantityAt: (slot: number) => Math.min(maximum, Math.max(1, offset + slot * step)),
        slotFor: (quantity: number) => quantity <= 1 ? 0 : Math.min(lastSlot, Math.ceil((quantity - offset) / step)),
    };
}

export function quantityTicks({ maximum, lastSlot: count, quantityAt }: ReturnType<typeof quantityScale>, width: number) {
    if (maximum < 1) return [];
    if (!count) return [{ quantity: quantityAt(0), position: 0, label: true }];
    const spacing = Math.max(28, String(maximum).length * 5 + 8), slots = Math.max(1, Math.floor(width / spacing));
    const target = count / slots, magnitude = 10 ** Math.floor(Math.log10(target));
    const stride = Math.max(1, [1, 2, 5, 10].find(n => n * magnitude >= target)! * magnitude);
    return Array.from({ length: count + 1 }, (_, index) => ({ quantity: quantityAt(index), position: index / count * 100,
        label: index === 0 || index === count || (index % stride === 0 && (count - index) / count * width >= spacing) }));
}
type Replacement = { old_order_id: string; new_order_id: string };
type WriteResult = { new_order_id?: string; replacements?: Replacement[] };
type Breakout = NonNullable<ReturnType<typeof pendingBreakout>>;
type TradeLimits = SchwabState['limits'];

function riskWarning(reason?: string, limits?: TradeLimits) {
    const amount = (value?: string) => value == null ? 'the limit' : `${Number(value).toLocaleString('en-US')} USD`;
    switch (reason) {
        case '单笔买入金额超过限制': return `Buy amount exceeds ${amount(limits?.buy_amount)}`;
        case '估算价差风险超过限制': return `Estimated risk exceeds ${amount(limits?.loss)}`;
        case '止损比例超过限制': {
            const ratio = numeric(limits?.stop_ratio);
            const limit = ratio == null ? 'the limit' : ratio.toLocaleString('en-US', { style: 'percent', maximumFractionDigits: 2 });
            return `Stop distance exceeds ${limit}`;
        }
        case '必须满足 0 < sell_stop < buy_stop': return 'Sell Stop must be below Buy Stop';
        case 'Buy Stop 必须高于 Ask，Sell Stop 必须低于 Bid': return 'Buy Stop must be above Ask · Sell Stop must be below Bid';
        case '卖出数量超过当前多头持仓':
        case 'Sell quantity exceeds holding': return 'Sell quantity exceeds current holdings';
        default: return reason || 'Trading limit exceeded';
    }
}

export class TradeError extends Error {
    constructor(message: string, public unknown = false, readonly cancelRequested: string[] = []) { super(message); }
}
export async function tradeRequest<T>(path: string, method = 'GET', payload?: object, limits?: TradeLimits): Promise<T> {
    const writing = method !== 'GET', controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), 35_000);
    try {
        if (writing && window.navigator.onLine === false) throw new TradeError('Not sent · offline');
        const response = await fetch('/v1/trade/' + path, { method, signal: controller.signal,
            ...(!writing ? { cache: 'no-store' } : {}),
            ...(payload ? { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) } : {}) });
        const body = await response.json().catch(() => null);
        if (!response.ok) {
            const code = body?.error?.code;
            const labels: Record<string, string> = { AUTH_REQUIRED: 'Schwab authorization required', SCHWAB_UNAVAILABLE: 'Schwab unavailable', ORDER_CONFLICT: 'Order conflict', VALIDATION_FAILED: 'Invalid order parameters', SCHWAB_REJECTED: 'Schwab rejected the request', NOT_FOUND: 'Order not found' };
            const unknown = body?.result === 'unknown' || code === 'ORDER_RESULT_UNKNOWN' || (writing && !code && response.status >= 500);
            const details = body?.error?.details;
            const message = code === 'RISK_LIMIT_EXCEEDED' ? riskWarning(body.error.message, limits) : labels[code] ?? 'Request failed';
            throw new TradeError(unknown ? 'Order result unknown' : message, unknown, details?.cancel_requested);
        }
        if (!body || (writing && body.result !== 'accepted')) throw new TradeError(writing ? 'Order result unknown' : 'Invalid account response', writing);
        return body;
    } catch (error) {
        if (error instanceof TradeError) throw error;
        throw new TradeError(writing ? 'Order result unknown' : 'Cannot read Schwab quote', writing);
    } finally { window.clearTimeout(timeout); }
}

export type OrderMode = 'breakout-buy' | 'market-buy' | 'market-sell' | 'atr-stop' | 'ema-stop';
export function orderFieldsComplete(mode: OrderMode | null, qty: string, buy: string, stop: string) {
    if (!mode || !Number.isSafeInteger(Number(qty)) || Number(qty) <= 0) return false;
    const price = (value: string) => Number.isFinite(Number(value)) && Number(value) > 0;
    return mode === 'breakout-buy' ? price(buy) && price(stop) : ['atr-stop', 'ema-stop'].includes(mode) ? price(stop) : true;
}

export class TradeController {
    private state: SchwabState | null = null;
    private enabled = false;
    private symbol = '';
    private quote: { bid: string | null; ask: string | null; updated_at?: string | null } = { bid: null, ask: null };
    private high: number | null = null; private low: number | null = null;
    private reference: View['trade_reference'];
    private ema: 10 | 20 = 10;
    private emaInitialized = false;
    private selectedOrder: string | null = null;
    private quantityInitialized = false;
    private auto = true; private buy = ''; private stop = ''; private qty = '';
    private busy = false; private unknown = false; private message = ''; private sequence = 0;
    private cancelRequested: string[] = [];
    private quoteFailed = false;
    private acceptedTimer: number | undefined;
    private previews = new Map<string, string>();
    private replacements = new Map<string, string>();
    private mode: OrderMode | null = null;
    private lines: TradeLines[];
    private rulerScale = quantityScale(0, 1);
    private tickSignature = '';
    constructor(panels: Panel[], private appMode: () => string) {
        this.lines = panels.map(panel => new TradeLines(panel, (line, price) => {
            if (this.busy) return;
            if (line.order) {
                this.selectOrder(line.order);
                if (Number(price) !== Number(line.order.stop_price)) this.previews.set(line.key, price);
                else this.previews.delete(line.key);
            } else {
                this.auto = false;
                if (line.key === 'buy') this.buy = price; else this.stop = price;
            }
            this.render();
        }, line => { if (line.order && !this.busy) { this.selectOrder(line.order); this.render(); } }));
        const ruler = $('trade-ruler') as HTMLInputElement;
        new ResizeObserver(() => this.renderTicks()).observe(ruler);
        ruler.oninput = () => {
            if (ruler.disabled) return;
            this.quantityInitialized = true;
            this.qty = String(this.rulerScale.quantityAt(Number(ruler.value)));
            this.render();
        };
        $('trade-auto').onclick = () => { this.auto = true; this.follow(); this.render(); };
        document.querySelectorAll<HTMLButtonElement>('[data-trade-mode]').forEach(button => {
            button.onclick = () => {
                const mode = button.dataset.tradeMode as OrderMode;
                this.mode = this.mode === mode ? null : mode;
                this.selectedOrder = null;
                if (mode === 'ema-stop') this.emaInitialized = false;
                this.auto = true; this.buy = this.stop = this.qty = ''; this.quantityInitialized = false; this.previews.clear();
                this.follow(); this.render();
            };
        });
        document.querySelectorAll<HTMLButtonElement>('[data-sell-percent]').forEach(button => {
            button.onclick = () => { this.qty = this.sellPresetQuantity(Number(button.dataset.sellPercent)); this.render(); };
        });
        document.querySelectorAll<HTMLButtonElement>('[data-ema-period]').forEach(button => {
            button.onclick = () => { this.ema = Number(button.dataset.emaPeriod) as 10 | 20; this.emaInitialized = true; this.auto = true; this.follow(); this.render(); };
        });
        $('trade-submit').onclick = () => void this.submit();
        $('trade-checked').onclick = () => { this.unknown = false; this.message = ''; this.cancelRequested = []; this.render(); };
        $('trade-refresh').onclick = () => { void tradeRequest('orders').catch(error => { if (!this.unknown) this.message = (error as Error).message; this.render(); }); };
        document.addEventListener('keydown', event => { if (event.key === 'Escape') { this.lines.forEach(layer => layer.cancelDrag()); this.previews.clear(); this.selectedOrder = null; this.render(); } });
    }
    private row() { return this.state?.rows.find(r => r.symbol === this.symbol); }
    private orders() { const row = this.row(); return row ? activeOrders(row) : []; }
    private held() { return Math.floor(Number(this.row()?.position?.quantity ?? 0)); }
    private sellPresetQuantity(percent: number) {
        const held = this.held();
        return held > 0 ? String(Math.max(1, Math.floor(held * percent / 100))) : '';
    }
    private buyMaximum(reference: number) {
        return Math.floor(Number(this.state?.limits.buy_amount ?? 45000) / reference);
    }
    private selectOrder(order: Order) {
        const parent = this.orders().find(item => pendingBreakout(item)?.child.order_id === order.order_id);
        const id = parent?.order_id ?? order.order_id;
        if (!id || this.selectedOrder === id) return;
        this.mode = null; this.selectedOrder = id; this.previews.clear();
        this.qty = order.quantity ?? ''; this.quantityInitialized = true;
    }
    setSymbol(symbol: string) {
        const enabled = this.appMode() === 'monitor' && this.state !== null;
        if (symbol === this.symbol && enabled === this.enabled) return;
        this.enabled = enabled;
        ++this.sequence; this.symbol = symbol; this.quote = { bid: null, ask: null }; this.quoteFailed = false; this.high = this.low = null;
        this.mode = null; this.selectedOrder = null; this.reference = undefined; this.quantityInitialized = false; this.auto = true; this.buy = this.stop = this.qty = ''; this.previews.clear(); this.render();
        void this.refreshQuote();
    }
    async refreshQuote(reset = false) {
        if (!this.symbol || !this.enabled || this.appMode() !== 'monitor') return;
        const request = this.sequence;
        const query = new URLSearchParams({ symbol: this.symbol });
        if (reset) query.set('refresh', '1');
        try {
            const quote = await tradeRequest<typeof this.quote>('quote?' + query);
            if (request === this.sequence && this.appMode() === 'monitor') this.updateQuote(quote);
        } catch {
            if (request === this.sequence && this.appMode() === 'monitor' && (reset || !this.quote.updated_at)) {
                this.quoteFailed = true;
                this.render();
            }
        }
    }
    update(state: SchwabState | null) {
        this.state = state;
        if (state && this.replacements.size) {
            const orders = flattenOrders(state.orders);
            for (const [old, next] of this.replacements) {
                const replacement = orders.find(order => order.order_id === next);
                if (!replacement || ['PENDING_REPLACE', 'PENDING_ACKNOWLEDGEMENT'].includes(replacement.status ?? '')) continue;
                const wasPreview = this.previews.delete(old);
                this.replacements.delete(old);
                if (this.selectedOrder === old || wasPreview) {
                    this.selectedOrder = null;
                    this.previews.clear();
                }
                if (replacement.status === 'REJECTED' && !this.unknown) this.message = 'Replacement rejected by Schwab';
            }
        }
        this.follow(); this.render();
    }
    updateQuote(quote: { bid: string | null; ask: string | null; updated_at?: string | null }) {
        if (quote.updated_at && quote.updated_at !== this.quote.updated_at &&
            (!this.quote.updated_at || Date.parse(quote.updated_at) >= Date.parse(this.quote.updated_at))) {
            this.quote = quote; this.quoteFailed = false;
        }
        this.follow(); this.render();
    }
    view(view: View) {
        if (view.symbol !== this.symbol || this.appMode() !== 'monitor') return;
        const regular = view.quote.regular;
        const today = regular && dayKey(regular.timestamp) === dayKey(view.server_time);
        this.high = today ? numeric(regular.high) : null; this.low = today ? numeric(regular.low) : null;
        this.reference = view.trade_reference;
        this.follow(); this.render();
    }
    private follow() {
        if (this.busy || !this.mode) return;
        if (this.mode === 'ema-stop' && !this.emaInitialized && (this.reference?.ema10 != null || this.reference?.ema20 != null)) {
            this.ema = (this.reference.ema20 ?? -Infinity) > (this.reference.ema10 ?? -Infinity) ? 20 : 10;
            this.emaInitialized = true;
        }
        if (this.auto && this.mode !== 'market-buy' && this.mode !== 'market-sell') {
            this.buy = this.mode === 'breakout-buy' ? suggestedBuy(this.high, numeric(this.quote.ask)) : '';
            const atr = this.reference?.atr20;
            const price = this.mode === 'atr-stop' ? this.high != null && atr != null ? this.high - 1.1 * atr : null :
                this.mode === 'ema-stop' ? this.reference?.[this.ema === 10 ? 'ema10' : 'ema20'] : this.low;
            this.stop = price?.toFixed(2) ?? '';
        }
        if (this.mode === 'atr-stop' || this.mode === 'ema-stop') { this.qty = String(this.held()); this.quantityInitialized = true; }
        const reference = this.mode === 'breakout-buy' ? numeric(this.buy) : numeric(this.quote.ask);
        if (!this.quantityInitialized) {
            if (this.mode === 'market-sell') {
                this.quantityInitialized = true;
                this.qty = this.sellPresetQuantity(30);
            } else if (reference && reference > 0) {
                const maximum = this.buyMaximum(reference);
                if (maximum > 0) {
                    this.quantityInitialized = true;
                    this.qty = String(Math.min(maximum, Math.max(1, Math.floor(20_000 / reference))));
                }
            }
        }
    }
    private async write(path: string, method: string, payload?: object) {
        if (this.busy || this.appMode() !== 'monitor') return null;
        window.clearTimeout(this.acceptedTimer);
        this.busy = true;
        if (!this.unknown) { this.message = ''; this.cancelRequested = []; }
        this.render();
        try {
            const result = await tradeRequest<WriteResult>(path, method, payload, this.state?.limits);
            this.rememberReplacements(result.replacements ?? []);
            if (!this.unknown) {
                this.message = 'Accepted';
                this.acceptedTimer = window.setTimeout(() => {
                    if (this.message === 'Accepted') { this.message = ''; this.render(); }
                }, 2000);
            }
            return result;
        } catch (error) {
            if (!this.unknown) {
                const failure = error instanceof TradeError ? error : new TradeError('Request failed');
                this.unknown = failure.unknown;
                this.message = failure.message;
                this.cancelRequested = failure.cancelRequested;
            }
            return null;
        } finally { this.busy = false; this.render(); }
    }
    private rememberReplacements(changes: Replacement[]) {
        if (!changes.length) return;
        const orders = flattenOrders(this.state?.orders ?? []);
        for (const change of changes) {
            const status = orders.find(order => order.order_id === change.new_order_id)?.status;
            if (!status || ['PENDING_REPLACE', 'PENDING_ACKNOWLEDGEMENT'].includes(status)) {
                this.replacements.set(change.old_order_id, change.new_order_id);
            }
        }
    }
    private selected(orders = this.orders()) {
        const order = this.selectedOrder ? orders.find(order => order.order_id === this.selectedOrder) : undefined;
        return { entry: order ? pendingBreakout(order) : null, stop: order && this.canSendStop(order) ? order : undefined };
    }
    private canSendStop(order: Order) {
        const protective = order.parent_order_id != null && order.session === 'NORMAL' && order.asset_type === 'EQUITY';
        return editableStop(order, protective || order.editable);
    }
    private orderPrice(order: Order) { return this.previews.get(order.order_id ?? '') ?? order.stop_price ?? ''; }
    private replacingEntry(entry: Breakout) {
        return this.replacements.has(entry.parent.order_id!) || (entry.child.order_id != null && this.replacements.has(entry.child.order_id));
    }
    private breakoutChanges(entry: Breakout) {
        const buy = this.orderPrice(entry.parent), sell = this.orderPrice(entry.child), ask = numeric(this.quote.ask);
        const movedBuy = Number(buy) !== Number(entry.parent.stop_price);
        const movedSell = entry.child.order_id != null && Number(sell) !== Number(entry.child.stop_price);
        if (this.unknown || this.replacingEntry(entry) || (!movedBuy && !movedSell) ||
            ask == null || Number(buy) <= ask || !this.stopValid(sell) || Number(sell) >= Number(buy)) return null;
        return { ...(movedBuy ? { buy_stop: buy } : {}), ...(movedSell ? { sell_stop: sell, child_id: entry.child.order_id } : {}) };
    }
    private quantityAvailable(order?: Order) {
        const qty = Number(this.qty);
        // An existing Stop can keep its original quantity when only the price is edited.
        return this.rulerScale.maximum > 0 || (qty > 0 && qty === Number(order?.quantity));
    }
    private stopChanged(order: Order) { return this.previews.has(order.order_id!) || Number(this.qty) !== Number(order.quantity); }
    private stopChanges(order: Order) {
        return this.stopChanged(order) && this.stopValid(this.orderPrice(order)) &&
            !this.replacements.has(order.order_id!) && Number.isSafeInteger(Number(this.qty)) && Number(this.qty) > 0;
    }
    private stopValid(price: string) { const bid = numeric(this.quote.bid), value = numeric(price); return value != null && value > 0 && bid != null && value < bid; }
    private fieldsValid() {
        if (!orderFieldsComplete(this.mode, this.qty, this.buy, this.stop)) return false;
        if (this.mode === 'atr-stop' || this.mode === 'ema-stop') {
            if (!this.stopValid(this.stop)) return false;
            if (this.mode === 'ema-stop' && (!this.reference?.session_close || this.reference.server_time >= this.reference.session_close)) return false;
        }
        return true;
    }
    private async submit() {
        const { entry, stop } = this.selected();
        if (!this.ready() || !this.symbol) return;
        if (entry) {
            const payload = this.breakoutChanges(entry);
            if (!payload) return;
            const result = await this.write('orders/' + encodeURIComponent(entry.parent.order_id!) + '/breakout', 'PUT', payload);
            if (this.selectedOrder === entry.parent.order_id && (!result || !this.replacingEntry(entry))) {
                this.selectedOrder = null;
                this.previews.clear();
                this.render();
            }
            return;
        }
        if (!this.quantityAvailable(stop)) return;
        if (stop) { await this.applyStop(stop); return; }
        if (!this.fieldsValid()) return;
        const selection = this.sequence;
        const positionStop = this.mode === 'atr-stop' || this.mode === 'ema-stop';
        const payload = { symbol: this.symbol.replace(/\.US$/, ''), ...(positionStop ? {
            ...(this.mode === 'ema-stop' ? { ema: this.ema } : {}), ...(!this.auto ? { price: this.stop } : {})
        } : { qty: Number(this.qty), ...(this.mode === 'breakout-buy' ? { buy_stop: this.buy, sell_stop: this.stop } : {}) }) };
        const result = await this.write('orders/' + this.mode, 'POST', payload);
        if (result && selection === this.sequence) { this.mode = null; this.qty = ''; this.render(); }
    }
    async cancel(id: string) { await this.write('orders/' + encodeURIComponent(id), 'DELETE'); }
    private async applyStop(order: Order) {
        if (!this.stopChanges(order)) return;
        const result = await this.write('orders/' + encodeURIComponent(order.order_id!) + '/stop', 'PUT', { new_stop: this.orderPrice(order), qty: Number(this.qty) });
        if (result?.new_order_id) this.replacements.set(order.order_id!, result.new_order_id);
        this.render();
    }
    private ready() { return !!this.state && this.state.health.auth_status === 'valid' && this.state.health.schwab_rest === 'connected' && !this.busy; }
    private renderTicks() {
        const ticks = quantityTicks(this.rulerScale, $('trade-ruler').clientWidth);
        const signature = JSON.stringify(ticks);
        if (signature === this.tickSignature) return;
        this.tickSignature = signature;
        const labeled = ticks.filter(tick => tick.label);
        $('trade-ruler-ticks').replaceChildren(...labeled.map((tick, index) => {
            const span = document.createElement('span'); span.className = 'trade-tick' + (index === 0 ? ' first' : index === labeled.length - 1 ? ' last' : '');
            span.style.left = tick.position + '%'; span.textContent = String(tick.quantity); return span;
        }));
    }
    render() {
        const snapshot = this.state;
        const visible = this.appMode() === 'monitor' && snapshot !== null;
        const ask = numeric(this.quote.ask), bid = numeric(this.quote.bid);
        const showQuotes = visible && ask != null && ask > 0 && bid != null && bid > 0;
        $('trade-quotes').hidden = !showQuotes;
        $('intraday-last-price').hidden = showQuotes;
        const size = $('trade-size');
        $('trade-ticket').hidden = size.hidden = !visible;
        if (!visible) { $('trade-feedback').hidden = true; this.lines.forEach(layer => layer.update([])); return; }
        const orders = this.orders();
        const { entry, stop: pending } = this.selected(orders);
        const active = this.mode != null || !!pending || !!entry, breakout = this.mode === 'breakout-buy';
        const positionStop = this.mode === 'atr-stop' || this.mode === 'ema-stop';
        const marketBuy = this.mode === 'market-buy', marketSell = this.mode === 'market-sell';
        const held = this.held();
        size.classList.toggle('trade-inactive', !active);
        size.setAttribute('aria-hidden', String(!active));
        $('trade-ticket').dataset.editing = pending ? 'stop' : entry ? 'breakout-buy' : this.mode ?? 'browse';
        $('trade-sell-presets').hidden = this.mode !== 'market-sell';
        $('trade-ema-periods').hidden = this.mode !== 'ema-stop';
        document.querySelectorAll<HTMLButtonElement>('[data-sell-percent]').forEach(button => { button.disabled = this.busy || held < 1; });
        document.querySelectorAll<HTMLButtonElement>('[data-ema-period]').forEach(button => {
            button.classList.toggle('active', Number(button.dataset.emaPeriod) === this.ema);
            button.setAttribute('aria-pressed', String(Number(button.dataset.emaPeriod) === this.ema)); button.disabled = this.busy;
        });
        document.querySelectorAll<HTMLButtonElement>('[data-trade-mode]').forEach(button => {
            const selected = button.dataset.tradeMode === this.mode;
            button.classList.toggle('active', selected); button.setAttribute('aria-pressed', String(selected));
            button.disabled = this.busy || !this.symbol || (['market-sell', 'atr-stop', 'ema-stop'].includes(button.dataset.tradeMode!) && held < 1);
        });
        ($('trade-auto') as HTMLButtonElement).disabled = this.busy || !this.mode || this.auto;
        const selling = pending || marketSell || positionStop;
        const reference = pending ? numeric(this.orderPrice(pending)) : entry ? numeric(this.orderPrice(entry.parent)) : breakout ? numeric(this.buy) : selling ? bid : ask;
        const ruler = $('trade-ruler') as HTMLInputElement;
        if (!ruler.matches(':active')) {
            const scalePrice = reference && reference > 0 ? reference : 100;
            this.rulerScale = selling ? quantityScale(held, 1) : quantityScale(this.buyMaximum(scalePrice), quantityStep(scalePrice));
            ruler.max = String(this.rulerScale.lastSlot);
        }
        const quantityAvailable = this.quantityAvailable(entry?.parent ?? pending);
        const qty = quantityAvailable ? numeric(this.qty) : null;
        ruler.value = String(this.rulerScale.slotFor(qty ?? 0));
        ruler.disabled = this.busy || !active || !this.symbol || !!entry || positionStop || !this.rulerScale.lastSlot;
        this.renderTicks();
        ruler.setAttribute('aria-valuetext', qty == null ? 'No quantity selected' : qty === 1 ? '1 share' : `${qty} shares`);
        $('trade-qty').textContent = active && qty != null ? this.qty : '';
        $('trade-percent').textContent = active && qty != null && selling && held > 0 ? `${(qty / held * 100).toFixed(1).replace(/\.0$/, '')}%` : '';
        const spread = ask != null && bid != null ? ask - bid : null;
        $('trade-ask').textContent = ask?.toFixed(2) ?? '—'; $('trade-bid').textContent = bid?.toFixed(2) ?? '—';
        const spreadPercent = spread != null && bid && bid > 0 ? spread / bid * 100 : null;
        const spreadLabel = $('trade-spread-percent'), spreadText = spreadPercent != null ? spreadPercent.toFixed(2) + '%' : '';
        const wide = spreadPercent != null && spreadPercent > SPREAD_WARNING_PERCENT;
        spreadLabel.textContent = spreadText;
        spreadLabel.classList.toggle('spread-wide', wide);
        spreadLabel.title = wide ? `Bid–ask spread ${spreadText} exceeds ${SPREAD_WARNING_PERCENT}%` : '';
        spreadLabel.setAttribute('aria-label', spreadLabel.title || 'Bid ask spread');
        $('trade-spread-value').textContent = spread?.toFixed(2) ?? '';
        const stop = numeric(entry ? this.orderPrice(entry.child) : this.stop);
        const distance = (breakout || entry || positionStop) && reference != null && reference > 0 && stop != null ? reference - stop : null;
        const estimatePrice = reference ?? (breakout && ask != null && ask > 0 ? ask : null);
        $('trade-estimate').textContent = active && estimatePrice != null && qty != null ? Math.round(estimatePrice * qty).toLocaleString('en-US') : '';
        $('trade-risk').textContent = active && distance != null && qty != null ? `Risk ${(distance / reference! * 100).toFixed(2)}% ｜ ${Math.round(distance * qty).toLocaleString('en-US')}` : '';
        const invalidStop = positionStop && !this.stopValid(this.stop) || pending && !this.stopValid(this.orderPrice(pending));
        const health = snapshot.health;
        const accountWarning = health.auth_status === 'auth_required' || snapshot.account_refresh_failed;
        const restUnavailable = health.auth_status === 'valid' && health.account_initialized &&
            health.orders_initialized && health.schwab_rest !== 'connected';
        const status = accountWarning ? '' : this.quoteFailed ? 'Schwab quote unavailable' :
            restUnavailable ? 'Schwab unavailable' : invalidStop ? 'Invalid Stop price' :
            this.mode === 'ema-stop' && !this.fieldsValid() ? 'Today’s EMA order unavailable' : '';
        const duplicate = this.message === 'Schwab authorization required' && health.auth_status === 'auth_required';
        const message = (duplicate ? '' : this.message) || status;
        const feedback = $('trade-message'), cancellations = $('trade-cancellations');
        feedback.title = message;
        warningCapsule(feedback, message);
        feedback.classList.toggle('warning-critical', !!message && message !== 'Accepted');
        cancellations.title = this.cancelRequested.length ? 'Cancellation requested: ' + this.cancelRequested.join(', ') : '';
        warningCapsule(cancellations, cancellations.title);
        $('trade-feedback').hidden = !message && !this.cancelRequested.length && !this.unknown;
        $('trade-checked').hidden = !this.unknown;
        $('trade-refresh').hidden = !this.unknown;
        const submit = $('trade-submit') as HTMLButtonElement;
        submit.setAttribute('aria-busy', String(this.busy));
        submit.disabled = !this.ready() || !this.symbol || !quantityAvailable ||
            (entry ? !this.breakoutChanges(entry) : pending ? !this.stopChanges(pending) : !this.fieldsValid());
        submit.setAttribute('aria-label', pending ? 'Send stop change' : entry ? 'Send Buy Stop changes' : 'Send order');
        const values: TradeLine[] = [];
        const entryReplacing = entry ? this.replacingEntry(entry) : false;
        const entryLines = new Set<string>();
        for (const parent of orders) {
            const pair = pendingBreakout(parent);
            if (!pair || this.replacingEntry(pair)) continue;
            entryLines.add(parent.order_id!);
            if (pair.child.order_id) entryLines.add(pair.child.order_id);
        }
        for (const order of orders) if (order.stop_price && numeric(order.stop_price)! > 0) {
            const key = order.order_id ?? `${order.parent_order_id}-awaiting`;
            const editing = entry ? order === entry.parent || order.order_id != null && order.order_id === entry.child.order_id : order === pending;
            const price = Number(editing ? this.orderPrice(order) : order.stop_price);
            const replacing = this.replacements.has(key);
            values.push({ key, price, color: order.instruction === 'BUY' ? palette.blue : palette.red,
                editable: (entryLines.has(key) || this.canSendStop(order)) && !this.busy && !replacing,
                draft: price !== Number(order.stop_price) && !replacing && !(editing && entryReplacing), order });
        }
        if (marketBuy || marketSell) {
            if (reference != null && reference > 0) values.push({ key: 'market', price: reference, color: marketBuy ? palette.blue : palette.red, editable: false, draft: true });
        } else {
            if (breakout && reference != null && reference > 0) values.push({ key: 'buy', price: reference, color: palette.blue, editable: !this.busy, draft: true });
            if ((breakout || positionStop) && stop != null && stop > 0) values.push({ key: 'stop', price: stop, color: palette.red, editable: !this.busy, draft: true });
        }
        this.lines.forEach(layer => layer.update(values));
    }
}
