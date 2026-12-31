import type { Panel } from './chart.js';
import { $, dayKey, type Row, type View } from './types.js';
import { colorProfit, formatted } from './schwab-holdings.js';
import { stopPnl, SPREAD_WARNING_PERCENT, isExit, numeric, editableStop, activeOrders, flattenOrders, pendingBreakout, type SchwabState, type Order } from './schwab-data.js';
import { palette } from './palette.js';
import { TradeLines, type FillLine, type TradeLine } from './trade-lines.js';
import { warningCapsule } from './warnings.js';
import type { TodayFill, TradeNotice } from './trade-feedback.js';

const tradeColor = (side: string | null) => side === 'BUY' || side === 'BUY_TO_COVER' ? palette.blue : palette.red;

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

type Replacement = { old_order_id: string; new_order_id: string };
type WriteResult = { protection_changed?: boolean; order_id?: string; new_order_id?: string; replacements?: Replacement[] };
type Breakout = NonNullable<ReturnType<typeof pendingBreakout>>;
type TradeLimits = SchwabState['limits'];

function riskWarning(reason?: string, limits?: TradeLimits) {
    const amount = (value?: string) => value == null ? 'the limit' : `${Number(value).toLocaleString('en-US')} USD`;
    switch (reason) {
        case '单笔买入金额超过限制': return `Entry amount exceeds ${amount(limits?.buy_amount)}`;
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
            const message = code === 'ORDER_CONFLICT' || details?.protection_changed ? body.error.message :
                code === 'RISK_LIMIT_EXCEEDED' ? riskWarning(body.error.message, limits) : labels[code] ?? 'Request failed';
            throw new TradeError(unknown ? (details?.protection_changed ? 'Result unknown · check Stop coverage' : 'Order result unknown') : message, unknown, details?.cancel_requested);
        }
        if (!body || (writing && body.result !== 'accepted')) throw new TradeError(writing ? 'Order result unknown' : 'Invalid account response', writing);
        return body;
    } catch (error) {
        if (error instanceof TradeError) throw error;
        throw new TradeError(writing ? 'Order result unknown' : 'Cannot read Schwab quote', writing);
    } finally { window.clearTimeout(timeout); }
}

type OrderMode = 'long' | 'short' | 'reduce' | 'stop';
type Level = 'day' | 'be' | 'atr' | 'ema10' | 'ema20';
type Timing = 'gtc' | 'close30';

function highlight(button: HTMLButtonElement, active: boolean) {
    button.classList.toggle('active', active);
    button.setAttribute('aria-pressed', String(active));
}

export class TradeController {
    private state: SchwabState | null = null;
    private enabled = false;
    private symbol = '';
    private quote: { bid: string | null; ask: string | null; updated_at?: string | null } = { bid: null, ask: null };
    private high: number | null = null; private low: number | null = null;
    private reference: View['trade_reference'];
    private bracket = true;
    private level: Level | null = null;
    private timing: Timing | null = null;
    private selectedOrder: string | null = null;
    private manualQuantity = false;
    private reducePercent = 30;
    private manualTrigger = false;
    private manualStop = false;
    private trigger = ''; private stop = ''; private qty = '';
    private reduction: { id: string; symbol: string } | null = null;
    private busy = false; private unknown = false; private message = ''; private sequence = 0;
    private cancelRequested: string[] = [];
    private quoteFailed = false;
    private previews = new Map<string, string>();
    private replacements = new Map<string, string>();
    private mode: OrderMode | null = null;
    private lines: TradeLines[];
    private activeLine?: TradeLine;
    onEditing?: (editing: boolean) => void;
    private fills: TodayFill[] = [];
    private previewId = '';
    previewFill(orderId: string) { this.previewId = orderId; this.render(); }
    private fillLines(): FillLine[] {
        const row = this.row();
        if (!row) return [];
        const lines: FillLine[] = [];
        const preview = row.trades?.find(t => t.order_id === this.previewId);
        for (const { order, price } of this.fills) {
            if (order.symbol !== row.ticker || order.order_type !== 'STOP' || !isExit(order) || order.order_id === preview?.order_id) continue;
            lines.push({ price, color: tradeColor(order.instruction), preview: false });
        }
        if (preview && Number(preview.price) > 0) lines.unshift({ price: Number(preview.price),
            color: tradeColor(preview.side), preview: true });
        return lines;
    }
    private rulerScale = quantityScale(0, 1);
    constructor(private panels: Panel[], private appMode: () => string, private notify?: (notice: TradeNotice) => void) {
        const intraday = panels.find(panel => !panel.daily)!;
        const scale = intraday.chart.priceScale('right');
        let restoreAuto = false;
        const dragging = (active: boolean) => {
            if (active) restoreAuto = scale.options().autoScale;
            if (restoreAuto) scale.setAutoScale(!active);
            for (const panel of panels) panel.tradeDragging = active;
            if (!active) this.lines.forEach(layer => layer.requestUpdate());
        };
        this.lines = panels.map(panel => {
            panel.onTradeCandle = row => this.snap(row);
            return new TradeLines(panel, (line, price) => this.changeLine(line, price), line => {
                if (line.order) this.selectOrder(line.order);
                this.activeLine = line;
                this.render();
            }, dragging);
        });
        document.addEventListener('keydown', event => {
            const line = this.activeLine;
            if (!line || this.appMode() !== 'monitor' || event.isComposing || event.metaKey || event.ctrlKey ||
                event.altKey || event.shiftKey || !['ArrowUp', 'ArrowDown'].includes(event.key) ||
                (event.target as HTMLElement).closest('input,textarea,select,[contenteditable]')) return;
            event.preventDefault();
            event.stopImmediatePropagation();
            if (intraday.tradeDragging || panels.some(panel => panel.dailyView?.isPreviewing)) return;
            const cents = Math.round(line.price * 100) + (event.key === 'ArrowUp' ? 1 : -1);
            if (cents > 0) this.changeLine(line, (cents / 100).toFixed(2));
        }, true);
        document.addEventListener('pointerdown', event => {
            if (this.activeLine && !(event.target as Element).closest('#daily-chart,#intraday-chart')) this.snap();
        }, true);
        const ruler = $('trade-ruler') as HTMLInputElement;
        ruler.oninput = () => {
            if (ruler.disabled) return;
            this.manualQuantity = true;
            this.qty = String(this.rulerScale.quantityAt(Number(ruler.value)));
            this.render();
        };
        $('trade-auto').onclick = () => {
            this.manualTrigger = this.manualStop = false;
            this.previews.clear(); this.follow(); this.render();
        };
        document.querySelectorAll<HTMLButtonElement>('[data-trade-mode]').forEach(button => {
            button.onclick = () => {
                if (button.disabled) return;
                const mode = button.dataset.tradeMode as OrderMode;
                this.reset(this.mode === mode ? null : mode);
                if (this.mode === 'stop') {
                    const stops = this.positionStops();
                    if (stops.length === 1 && editableStop(stops[0])) this.selectOrder(stops[0]);
                    if (!stops.length) { this.level = 'atr'; this.timing = 'gtc'; }
                }
                this.follow(); this.render();
            };
        });
        $('trade-bracket').onclick = () => {
            if (!this.entering() || this.busy) return;
            this.bracket = !this.bracket;
            if (!this.manualQuantity) this.qty = '';
            this.follow(); this.render();
        };
        document.querySelectorAll<HTMLButtonElement>('[data-sell-percent]').forEach(button => {
            button.onclick = () => {
                this.reducePercent = Number(button.dataset.sellPercent);
                this.manualQuantity = false;
                this.qty = this.sellPresetQuantity(this.reducePercent);
                this.render();
            };
        });
        document.querySelectorAll<HTMLButtonElement>('[data-level]').forEach(button => {
            button.onclick = () => {
                if (button.disabled) return;
                this.level = button.dataset.level as Level;
                this.manualStop = false;
                if (this.mode === 'stop') this.timing = this.level === 'ema10' || this.level === 'ema20' ? 'close30' : 'gtc';
                this.follow(); this.render();
            };
        });
        document.querySelectorAll<HTMLButtonElement>('[data-timing]').forEach(button => {
            button.onclick = () => { if (!button.disabled) { this.timing = button.dataset.timing as Timing; this.render(); } };
        });
        $('trade-submit').onclick = () => void this.submit();
        $('trade-checked').onclick = () => { this.unknown = false; this.message = ''; this.cancelRequested = []; this.render(); };
        $('trade-refresh').onclick = () => { void tradeRequest('orders').catch(error => { if (!this.unknown) this.message = (error as Error).message; this.render(); }); };
        document.addEventListener('keydown', event => { if (event.key === 'Escape') { this.reset(); this.render(); } });
    }
    cancelDrag() { this.lines.forEach(layer => layer.endDrag(true)); }
    private changeLine(line: TradeLine, price: string) {
        if (this.busy) return;
        if (line.order) {
            this.selectOrder(line.order);
            const changed = Number(price) !== Number(line.order.stop_price);
            if (this.selected().entry?.parent.order_id === line.order.order_id) this.manualTrigger = changed;
            else this.manualStop = changed || this.level !== null;
            if (changed) this.previews.set(line.key, price);
            else this.previews.delete(line.key);
        } else {
            if (line.key === 'entry') { this.manualTrigger = true; this.trigger = price; }
            else { this.manualStop = true; this.stop = price; }
        }
        this.render();
    }
    private snap(row?: Pick<Row, 'high' | 'low'>) {
        const line = this.activeLine;
        if (!line) return false;
        if (!row || !line.draft || this.appMode() !== 'monitor') {
            this.activeLine = undefined;
            this.render();
            return !row;
        }
        const order = line.order;
        const entry = order ? ['BUY', 'SELL_SHORT'].includes(order.instruction ?? '') : line.key === 'entry';
        const short = order ? ['SELL_SHORT', 'BUY_TO_COVER'].includes(order.instruction ?? '') :
            this.entering() ? this.mode === 'short' : this.position() < 0;
        let price = short ? row.high + .01 : row.low - .01;
        if (entry) {
            const quote = numeric(short ? this.quote.bid : this.quote.ask);
            if (quote == null || quote <= 0) return true;
            price = short ? Math.min(row.low, quote) - .01 : Math.max(row.high, quote) + .01;
        }
        if (price >= .01) this.changeLine(line, price.toFixed(2));
        return true;
    }
    private row() { return this.state?.rows.find(r => r.symbol === this.symbol); }
    private orders() { const row = this.row(); return row ? activeOrders(row) : []; }
    private position() { return Number(this.row()?.position?.quantity ?? 0); }
    private held() { return Math.floor(Math.abs(this.position())); }
    private entering() { return this.mode === 'long' || this.mode === 'short'; }
    private positionStops() {
        const side = this.position() < 0 ? 'BUY_TO_COVER' : 'SELL';
        return this.orders().filter(o => o.instruction === side && o.order_type === 'STOP' && o.status !== 'AWAITING_PARENT_ORDER');
    }
    private sellPresetQuantity(percent: number) {
        const held = this.held();
        return held > 0 ? String(Math.max(1, Math.floor(held * percent / 100))) : '';
    }
    private reset(mode: OrderMode | null = null) {
        this.activeLine = undefined;
        this.mode = mode;
        this.selectedOrder = null;
        this.bracket = true;
        this.timing = null;
        this.level = this.entering() ? 'day' : null;
        this.reducePercent = 30;
        this.manualQuantity = this.manualStop = this.manualTrigger = false;
        this.trigger = this.stop = this.qty = '';
        this.previews.clear();
    }
    private selectOrder(order: Order) {
        const parent = pendingBreakout(order) ? order : this.orders().find(item => pendingBreakout(item)?.child.order_id === order.order_id);
        const id = parent?.order_id ?? order.order_id;
        if (!id || this.selectedOrder === id) return;
        this.reset(parent ? null : 'stop');
        this.selectedOrder = id;
        this.qty = order.quantity ?? '';
    }
    setSymbol(symbol: string) {
        const enabled = this.appMode() === 'monitor' && this.state !== null;
        if (symbol === this.symbol && enabled === this.enabled) return;
        this.enabled = enabled;
        ++this.sequence; this.symbol = symbol; this.quote = { bid: null, ask: null }; this.quoteFailed = false; this.high = this.low = null;
        this.reference = undefined; this.reset(); this.render();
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
    update(state: SchwabState | null, fills: TodayFill[] = []) {
        this.fills = fills;
        const position = this.position(), child = this.selected().entry?.child.order_id;
        this.state = state;
        if (!state || this.position() !== position || (this.selectedOrder && (
            !this.orders().some(o => o.order_id === this.selectedOrder) ||
            child !== this.selected().entry?.child.order_id))) this.reset();
        if (state && this.reduction) {
            const reduction = this.reduction;
            const order = flattenOrders(state.orders).find(o => o.order_id === reduction.id);
            if (order && ['FILLED', 'CANCELED', 'REJECTED', 'EXPIRED', 'PARTIALLY_FILLED'].includes(order.status ?? '')) {
                if (order.status !== 'FILLED' && !this.unknown) this.message = reduction.symbol + ' · check Stop coverage in Schwab';
                if (order.status === 'FILLED' && this.message === reduction.symbol + ' · verify fills and Stop coverage') this.message = '';
                if (order.status !== 'PARTIALLY_FILLED') this.reduction = null;
            }
        }
        if (state && this.replacements.size) {
            const orders = flattenOrders(state.orders);
            for (const [old, next] of this.replacements) {
                const replacement = orders.find(order => order.order_id === next);
                if (!replacement || ['PENDING_REPLACE', 'PENDING_ACKNOWLEDGEMENT'].includes(replacement.status ?? '')) continue;
                const wasPreview = this.previews.delete(old);
                this.replacements.delete(old);
                if (this.selectedOrder === old || wasPreview) {
                    this.reset();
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
        if (view.timeframe !== '1d') this.reference = view.trade_reference;
        this.follow(); this.render();
    }
    private levelPrice(level: Level, short: boolean) {
        const extreme = short ? this.low : this.high, atr = this.reference?.atr20;
        switch (level) {
            case 'day': return short ? this.high : this.low;
            case 'be': return numeric(this.row()?.position?.average_price);
            case 'atr': return extreme != null && atr != null ? extreme + (short ? 1 : -1) * 1.1 * atr : null;
            default: return this.reference?.[level] ?? null;
        }
    }
    private follow() {
        if (this.busy) return;
        const { entry, stop } = this.selected();
        const short = entry ? entry.parent.instruction === 'SELL_SHORT' : this.entering() ? this.mode === 'short' : this.position() < 0;
        if (this.level && !this.manualStop) {
            const price = this.levelPrice(this.level, short);
            this.stop = price?.toFixed(2) ?? '';
            const target = entry?.child ?? stop;
            if (target?.order_id) {
                if (this.stop && Number(this.stop) !== Number(target.stop_price)) this.previews.set(target.order_id, this.stop);
                else this.previews.delete(target.order_id);
            }
        }
        if (this.entering() && !this.manualTrigger) {
            const quote = numeric(short ? this.quote.bid : this.quote.ask);
            this.trigger = short ? (this.low != null && quote != null ? Math.min(this.low, quote - .01).toFixed(2) : '')
                : suggestedBuy(this.high, quote);
        } else if (!this.qty && this.held()) {
            if (this.mode === 'reduce') this.qty = this.sellPresetQuantity(this.reducePercent);
            if (this.mode === 'stop' && !this.positionStops().length) this.qty = String(this.held());
        }
    }
    private async write(path: string, method: string, context: Omit<TradeNotice, 'status'>, payload?: object) {
        if (this.busy || this.unknown || this.appMode() !== 'monitor') return null;
        const symbol = this.symbol;
        this.busy = true;
        if (!this.unknown) { this.message = ''; this.cancelRequested = []; }
        this.render();
        let result: WriteResult;
        try {
            result = await tradeRequest<WriteResult>(path, method, payload, this.state?.limits);
            this.rememberReplacements(result.replacements ?? []);
            if (!this.unknown && result.protection_changed && result.order_id) {
                this.reduction = { id: result.order_id, symbol };
                this.message = symbol + ' · verify fills and Stop coverage';
            }
        } catch (error) {
            if (!this.unknown) {
                const failure = error instanceof TradeError ? error : new TradeError('Request failed');
                this.unknown = failure.unknown;
                this.message = failure.message;
                this.cancelRequested = failure.cancelRequested;
                this.notify?.({ ...context, status: failure.unknown ? 'Unknown' : 'Failed' });
            }
            return null;
        } finally { this.busy = false; this.render(); }
        const order_id = result.replacements?.[0]?.new_order_id ?? result.new_order_id ?? result.order_id ?? context.order_id;
        const status = method === 'DELETE' ? 'Canceling' : method === 'PUT' ?
            (result.replacements?.length === 0 ? 'Unchanged' : 'Change accepted') : 'Accepted';
        this.notify?.({ ...context, order_id, status });
        return result;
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
        return { entry: order ? pendingBreakout(order) : null, stop: order && editableStop(order) ? order : undefined };
    }
    private orderPrice(order: Order) { return this.previews.get(order.order_id ?? '') ?? order.stop_price ?? ''; }
    private replacingEntry(entry: Breakout) {
        return this.replacements.has(entry.parent.order_id!) || (entry.child.order_id != null && this.replacements.has(entry.child.order_id));
    }
    private stopValid(price: string, short: boolean) {
        const limit = numeric(short ? this.quote.ask : this.quote.bid), value = numeric(price);
        return value != null && value > 0 && limit != null && limit > 0 && (short ? value > limit : value < limit);
    }
    private canTime() {
        const ref = this.reference;
        return !!ref?.session_close && ref.server_time < ref.session_close;
    }
    private ready() {
        const state = this.state;
        return !!state && state.health.auth_status === 'valid' && state.health.schwab_rest === 'connected' &&
            state.health.account_initialized && state.health.orders_initialized &&
            !state.account_refresh_failed && !this.busy && !this.unknown;
    }
    private request() {
        if (!this.ready() || !this.symbol) return null;
        if (this.selectedOrder && this.level && !this.manualStop && !this.stop) return null;
        const { entry, stop } = this.selected();
        const qty = Number(this.qty), position = this.position();
        if (!Number.isSafeInteger(qty) || qty <= 0 || (this.selectedOrder && !stop && !entry)) return null;
        const base = { symbol: this.symbol.replace(/\.US$/, ''), qty };
        if (entry || this.entering()) {
            const short = entry ? entry.parent.instruction === 'SELL_SHORT' : this.mode === 'short';
            if (short ? position > 0 : position < 0) return null;
            const side = short ? 'short' : 'buy';
            if (!entry && this.rulerScale.maximum < 1) return null;
            if (!entry && !this.bracket) {
                const quote = numeric(short ? this.quote.bid : this.quote.ask);
                return quote && quote > 0 ? { path: 'market-' + side, payload: base } : null;
            }
            const trigger = entry ? this.orderPrice(entry.parent) : this.trigger;
            const protection = entry ? this.orderPrice(entry.child) : this.stop;
            if (!this.stopValid(trigger, !short) || !this.stopValid(protection, short) ||
                (short ? Number(trigger) >= Number(protection) : Number(trigger) <= Number(protection))) return null;
            const first = short ? 'sell_stop' : 'buy_stop', second = short ? 'buy_stop' : 'sell_stop';
            if (!entry) return { path: 'breakout-' + side, payload: { ...base, [first]: trigger, [second]: protection } };
            const moved = Number(trigger) !== Number(entry.parent.stop_price);
            const changed = Number(protection) !== Number(entry.child.stop_price);
            if ((!moved && !changed) || !entry.child.order_id || this.replacingEntry(entry)) return null;
            return { path: entry.parent.order_id + '/breakout', payload: { child_id: entry.child.order_id,
                ...(moved ? { [first]: trigger } : {}), ...(changed ? { [second]: protection } : {}) } };
        }
        if (qty > this.held()) return null;
        if (this.mode === 'reduce') return { path: 'reduce', payload: { ...base, position } };
        if (this.mode !== 'stop' || (this.timing === 'close30' && !this.canTime())) return null;
        const price = stop ? this.orderPrice(stop) : this.stop;
        if (!this.stopValid(price, position < 0)) return null;
        const stops = this.positionStops();
        if (!stop) {
            if (this.selectedOrder || stops.length || !this.timing) return null;
            return { path: 'position-stop', payload: { ...base, position, price, timing: this.timing } };
        }
        const reserved = stops.reduce((sum, o) => sum + (o.order_id === stop.order_id ? 0 : Number(o.quantity)), 0);
        if (!stops.includes(stop) || qty + reserved > Math.abs(position) || this.replacements.has(stop.order_id!) ||
            (Number(price) === Number(stop.stop_price) && qty === Number(stop.quantity) && !this.timing)) return null;
        return { path: stop.order_id + '/stop', payload: { new_stop: price, qty, ...(this.timing ? { timing: this.timing } : {}) } };
    }
    private async submit() {
        const request = this.request();
        if (!request) return;
        const selection = this.sequence, editing = this.selectedOrder;
        const { entry, stop } = this.selected();
        const target = entry ? Number(this.orderPrice(entry.parent)) === Number(entry.parent.stop_price) ? entry.child : entry.parent : stop;
        const instruction = target?.instruction ?? (this.mode === 'long' ? 'BUY' : this.mode === 'short' ? 'SELL_SHORT' :
            this.position() < 0 ? 'BUY_TO_COVER' : 'SELL');
        const price = target ? this.orderPrice(target) : this.mode === 'stop' ? this.stop : this.entering() && this.bracket ? this.trigger : null;
        const context = { symbol: this.symbol.replace(/\.US$/, ''), instruction, quantity: this.qty, stop_price: price };
        const result = await this.write('orders/' + request.path, editing ? 'PUT' : 'POST', context, request.payload);
        if (result?.new_order_id && editing && request.path.endsWith('/stop')) this.rememberReplacements([{ old_order_id: editing, new_order_id: result.new_order_id }]);
        if (selection !== this.sequence) return;
        const pair = this.selected().entry;
        if (result && (!editing || !(pair ? this.replacingEntry(pair) : this.replacements.has(editing)))) this.reset();
        this.render();
    }
    async cancel(id: string) {
        const order = flattenOrders(this.state?.orders ?? []).find(item => item.order_id === id);
        await this.write('orders/' + encodeURIComponent(id), 'DELETE', { order_id: id, order });
    }
    render() {
        const snapshot = this.state;
        const visible = this.appMode() === 'monitor' && snapshot !== null;
        const comparing = this.panels.some(panel => panel.comparing);
        const ask = numeric(this.quote.ask), bid = numeric(this.quote.bid);
        const showQuotes = visible && !comparing && ask != null && ask > 0 && bid != null && bid > 0;
        $('trade-quotes').hidden = !showQuotes;
        $('intraday-last-price').hidden = showQuotes;
        const ticket = $('trade-ticket');
        ticket.hidden = !visible;
        if (!visible) { this.onEditing?.(false); this.activeLine = undefined; $('trade-feedback').hidden = true; this.lines.forEach(layer => layer.update([])); return; }
        const orders = this.orders();
        const { entry, stop: pending } = this.selected(orders);
        const active = this.mode != null || !!entry, entering = this.entering(), positionStop = this.mode === 'stop';
        this.onEditing?.(active);
        const breakout = entering && this.bracket, reduce = this.mode === 'reduce';
        const position = this.position(), held = this.held(), managing = positionStop || reduce;
        const short = entry ? entry.parent.instruction === 'SELL_SHORT' : entering ? this.mode === 'short' : position < 0;
        const chooseStop = positionStop && !pending && this.positionStops().length > 0;
        const size = $('trade-size');
        size.classList.toggle('trade-inactive', !active || chooseStop);
        size.setAttribute('aria-hidden', String(!active || chooseStop));
        ticket.dataset.editing = entry ? 'breakout' : this.mode ?? 'browse';
        $('trade-manage').classList.toggle('trade-inactive', !position);
        $('trade-manage').classList.toggle('cover', position < 0);
        $('trade-sell-presets').hidden = !reduce;
        $('trade-levels').hidden = !(breakout || positionStop || entry);
        $('trade-timing').hidden = !positionStop;
        const bracket = $('trade-bracket') as HTMLButtonElement;
        bracket.hidden = !entering; bracket.disabled = this.busy;
        bracket.setAttribute('aria-checked', String(this.bracket));
        document.querySelectorAll<HTMLButtonElement>('[data-sell-percent]').forEach(button => {
            button.disabled = this.busy || held < 1;
            const percent = Number(button.dataset.sellPercent);
            highlight(button, reduce && (this.manualQuantity ? Number(this.qty) * 100 === held * percent : this.reducePercent === percent));
        });
        document.querySelectorAll<HTMLButtonElement>('[data-level]').forEach(button => {
            const level = button.dataset.level as Level;
            button.hidden = level === (positionStop ? 'day' : 'be');
            button.disabled = this.busy || chooseStop || (entering && !breakout) || this.levelPrice(level, short) == null;
            highlight(button, !this.manualStop && this.level === level && !button.disabled);
        });
        const timing = this.timing ?? (pending?.duration === 'GOOD_TILL_CANCEL' ? 'gtc' :
            pending?.duration === 'DAY' && pending.release_time ? 'close30' : null);
        document.querySelectorAll<HTMLButtonElement>('[data-timing]').forEach(button => {
            button.disabled = this.busy || chooseStop || (button.dataset.timing === 'close30' && !this.canTime());
            highlight(button, timing === button.dataset.timing);
        });
        document.querySelectorAll<HTMLButtonElement>('[data-trade-mode]').forEach(button => {
            const mode = button.dataset.tradeMode;
            highlight(button, mode === this.mode);
            button.disabled = !this.ready() || !this.symbol ||
                (mode === 'long' ? position < 0 : mode === 'short' ? position > 0 : !held);
        });
        const auto = $('trade-auto') as HTMLButtonElement;
        auto.hidden = !(breakout || positionStop || entry) || !(this.manualTrigger || this.manualStop);
        auto.disabled = this.busy || auto.hidden;
        const marketBuy = (reduce && short) || (entering && !this.bracket && !short);
        const marketSell = (reduce && !short) || (entering && !this.bracket && short);
        const reference = entry ? numeric(this.orderPrice(entry.parent)) : breakout ? numeric(this.trigger) :
            positionStop ? numeric(pending ? this.orderPrice(pending) : this.stop) : marketSell ? bid : ask;
        // A quote can size a draft while the Stop trigger is unavailable, but cannot replace it in an order.
        const estimatePrice = reference ?? (breakout ? (short ? bid : ask) : null);
        const ruler = $('trade-ruler') as HTMLInputElement;
        if (!ruler.matches(':active')) {
            if (entering && estimatePrice != null && estimatePrice > 0) {
                const maximum = Math.floor(Number(snapshot.limits.buy_amount) / estimatePrice);
                const step = quantityStep(estimatePrice);
                this.rulerScale = quantityScale(maximum, step);
                if (!this.qty && maximum > 0) {
                    const initial = Math.floor(20_000 / estimatePrice / step) * step;
                    this.qty = String(Math.min(maximum, Math.max(1, initial)));
                }
            } else {
                this.rulerScale = quantityScale(managing ? held : 0, 1);
            }
            ruler.max = String(this.rulerScale.lastSlot);
        }
        const quantityAvailable = !chooseStop && (this.rulerScale.maximum > 0 || !!entry);
        const qty = quantityAvailable ? numeric(this.qty) : null;
        const slot = this.rulerScale.slotFor(qty ?? 0);
        ruler.value = String(slot);
        ruler.hidden = !!entry || chooseStop || !this.rulerScale.lastSlot;
        ruler.disabled = ruler.hidden || this.busy || !active || !this.symbol;
        ruler.style.setProperty('--fraction', String(this.rulerScale.lastSlot ? slot / this.rulerScale.lastSlot : 0));
        ruler.setAttribute('aria-valuetext', qty == null ? 'No quantity selected' : qty === 1 ? '1 share' : `${qty} shares`);
        $('trade-qty').textContent = active && qty != null ? String(qty) : '';
        $('trade-percent').textContent = active && qty != null && managing && held > 0 ? `${(qty / held * 100).toFixed(1).replace(/\.0$/, '')}%` : '';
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
        const stop = numeric(entry ? this.orderPrice(entry.child) : pending ? this.orderPrice(pending) : this.stop);
        const distance = (breakout || entry) && reference != null && reference > 0 && stop != null ? (reference - stop) * (short ? -1 : 1) : null;
        $('trade-estimate').textContent = active && estimatePrice != null && qty != null ? Math.round(estimatePrice * qty).toLocaleString('en-US') : '';
        $('trade-risk').textContent = active && distance != null && qty != null ? `Risk ${(distance / reference! * 100).toFixed(2)}% · ${Math.round(distance * qty).toLocaleString('en-US')}` : '';
        $('trade-exit').textContent = entering && !this.bracket ? 'Market' : managing && !chooseStop && reference != null
            ? `${short ? 'Cover' : 'Sell'} · ${reduce ? 'Market' : reference.toFixed(2)}` : '';
        const preview = positionStop && held && !chooseStop && qty != null && stop != null && stop > 0
            ? stopPnl(stop, numeric(this.row()?.position?.average_price), qty, short) : null;
        const percent = document.getElementById('trade-pnl-percent')!, amount = document.getElementById('trade-pnl')!;
        percent.textContent = formatted(preview?.pnlPercent ?? null, true, 2);
        amount.textContent = formatted(preview?.pnl ?? null);
        colorProfit(percent, percent.textContent);
        colorProfit(amount, amount.textContent);
        const invalidStop = (positionStop || breakout || entry) && !this.stopValid(String(stop ?? ''), short);
        const invalidTrigger = (breakout || entry) && !this.stopValid(String(reference ?? ''), !short);
        const health = snapshot.health;
        const accountWarning = health.auth_status === 'auth_required' || snapshot.account_refresh_failed;
        const restUnavailable = health.auth_status === 'valid' && health.account_initialized &&
            health.orders_initialized && health.schwab_rest !== 'connected';
        const status = accountWarning ? '' : this.quoteFailed ? 'Schwab quote unavailable' :
            restUnavailable ? 'Schwab unavailable' : chooseStop ? 'Select a Stop line' :
            this.timing === 'close30' && !this.canTime() ? 'Timed Stop unavailable' :
            invalidTrigger ? 'Invalid entry trigger' : invalidStop ? 'Invalid Stop price' : '';
        const duplicate = this.message === 'Schwab authorization required' && health.auth_status === 'auth_required';
        const message = (duplicate ? '' : this.message) || status;
        const feedback = $('trade-message'), cancellations = $('trade-cancellations');
        feedback.title = message;
        warningCapsule(feedback, message);
        feedback.classList.toggle('warning-critical', !!message);
        cancellations.title = this.cancelRequested.length ? 'Cancellation requested: ' + this.cancelRequested.join(', ') : '';
        warningCapsule(cancellations, cancellations.title);
        $('trade-feedback').hidden = !message && !this.cancelRequested.length && !this.unknown;
        $('trade-checked').hidden = !this.unknown;
        $('trade-refresh').hidden = !this.unknown;
        const submit = $('trade-submit') as HTMLButtonElement;
        submit.hidden = !active;
        submit.setAttribute('aria-busy', String(this.busy));
        submit.disabled = !this.request();
        submit.setAttribute('aria-label', pending ? 'Send stop change' : entry ? 'Send entry changes' :
            marketBuy || marketSell ? 'Send market order' : 'Send order');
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
            values.push({ key, price, color: tradeColor(order.instruction),
                editable: (entryLines.has(key) || editableStop(order)) && !this.busy && !replacing,
                draft: price !== Number(order.stop_price) && !replacing && !(editing && entryReplacing), order });
        }
        if (marketBuy || marketSell) {
            if (reference != null && reference > 0) values.push({ key: 'market', price: reference, color: marketBuy ? palette.blue : palette.red, editable: false, draft: true });
        } else {
            if (breakout && reference != null && reference > 0) values.push({ key: 'entry', price: reference, color: short ? palette.red : palette.blue, editable: !this.busy, draft: true });
            if ((breakout || (positionStop && !pending && !chooseStop)) && stop != null && stop > 0) values.push({ key: 'stop', price: stop, color: short ? palette.blue : palette.red, editable: !this.busy, draft: true });
        }
        this.activeLine = values.find(line => line.editable && line.key === this.activeLine?.key);
        const history = active ? [] : this.fillLines();
        this.lines.forEach(layer => layer.update(values, this.activeLine?.key, history));
    }
}
