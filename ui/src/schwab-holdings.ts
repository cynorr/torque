import { $, dayKey, nyTime, money } from './types.js';
import { adjacentSymbol, detailLabel, detailToggle, extendedPercentText, listCells, listHeader, listMinimumWidth, revealSymbolRow, setListColumns, symbolRow, updateSymbolRow, EXT_LIST_MIN_WIDTH, INTRADAY_LIST_COLUMNS, type ListColumn } from './symbol-row.js';
import { attentionState, autoAlertButton } from './attention.js';
import { compareRank, type IntradayState } from './intraday-state.js';
import type { TodayFill } from './trade-feedback.js';
import { isExit, numeric, openPercent, entryAmount, holdingTag, holdingDetails, type SchwabState, type AccountRow, type Position, type HoldingDetail } from './schwab-data.js';
import { warningCapsule } from './warnings.js';
import { beginKeyboardNavigation } from './list-controls.js';
import { post } from './api.js';

const FILL_EMPHASIS = { filledMs: 4000, outlinedMs: 4000 };
const MAX_FILL_AGE_MS = 30_000;
const lastExit = (row: AccountRow) => row.sold_today?.executions.reduce((last, e) => Math.max(last, Date.parse(e.time)), 0) ?? 0;

export function soldText(row: AccountRow) {
    if (row.kind === 'sold') {
        const time = lastExit(row);
        return time ? nyTime.format(time).slice(0, 5) : '';
    }
    const sold = numeric(row.sold_percent);
    return !sold ? '' : sold < .5 ? '<1%' : Math.round(sold) + '%';
}

export class FillEmphasis {
    private seen = new Map<string, { qty: number; filled: boolean }>();
    private baseline = true;
    private recent = new Map<string, { expires: number; start?: number }>();
    private day = '';
    reconnect() { this.baseline = true; this.recent.clear(); }

    update(fills: TodayFill[], now: number) {
        const day = dayKey(now / 1000);
        if (day !== this.day) { this.day = day; this.seen.clear(); this.recent.clear(); }
        for (const { order, legs, qty } of fills) {
            const id = order.order_id, time = Date.parse(legs[0].time);
            if (!id || !order.symbol || time < now - MAX_FILL_AGE_MS || dayKey(time / 1000) !== day) continue;
            const previous = this.seen.get(id), filled = order.status === 'FILLED';
            if (previous && qty <= previous.qty && (!filled || previous.filled)) continue;
            this.seen.set(id, { qty, filled });
            if (!this.baseline) this.recent.set(order.symbol + (isExit(order) ? ':exit' : ':open'), { expires: time + MAX_FILL_AGE_MS });
        }
        this.baseline = false;
    }

    stage(key: string, visible: boolean, now: number) {
        const event = this.recent.get(key);
        if (!event) return;
        // Positions and FIFO fields can arrive after the execution.
        if (event.start == null && visible && now <= event.expires) event.start = now;
        if (event.start != null) {
            const middle = event.start + FILL_EMPHASIS.filledMs, end = middle + FILL_EMPHASIS.outlinedMs;
            if (now < end) return { name: now < middle ? 'filled' : 'outlined', next: now < middle ? middle : end };
        } else if (now <= event.expires) return;
        this.recent.delete(key);
    }
}

export function orderedAccountRows(rows: AccountRow[], sort: string, intraday: IntradayState) {
    const kind = { entry: 0, holding: 1, order: 2, sold: 3 };
    const value = (r: AccountRow) => sort === 'symbol' ? r.ticker : sort === 'percent' ? openPercent(r.position) : sort === 'holding_days' ? r.days_over_year ? Infinity : r.holding_days : numeric(sort in r ? r[sort as 'change_percent'] : r.position?.[sort as keyof Position]);
    return [...rows].sort((a, b) => {
        if (kind[a.kind] !== kind[b.kind]) return kind[a.kind] - kind[b.kind];
        if (a.kind === 'sold') return lastExit(b) - lastExit(a) || a.ticker.localeCompare(b.ticker);
        if (a.kind !== 'holding') return 0;
        if (!sort) return compareRank(intraday.symbols[a.symbol], intraday.symbols[b.symbol]);
        const x = value(a), y = value(b);
        return sort === 'symbol' ? String(y).localeCompare(String(x)) : x == null ? y == null ? 0 : 1 : y == null ? -1 : Number(y) - Number(x);
    });
}
const extendedColumns = [
    { field: 'extended_percent', label: 'Ext %', width: 'max-content', minWidth: EXT_LIST_MIN_WIDTH },
    { field: 'extended_profit_loss', label: 'Ext', width: 'max-content', minWidth: EXT_LIST_MIN_WIDTH },
] as const;
const isExtended = (field: string) => extendedColumns.some(column => column.field === field);
const intradayColumns = INTRADAY_LIST_COLUMNS.map(column => ({ ...column, width: 'max-content' }));
const columns = [
    { field: 'symbol', label: 'Symbol', width: 'max-content' },
    { field: 'sold_percent', label: '', width: 'max-content' },
    { field: 'market_value', label: 'Net Liq', width: 'max-content' },
    { field: 'holding_days', label: 'Days', width: 'max-content' },
    { field: 'percent', label: 'P/L %', width: 'max-content' },
    { field: 'open_profit_loss', label: 'P/L', width: 'max-content' },
    { field: 'change_percent', label: 'Chg%', width: 'max-content' },
    { field: 'day_profit_loss', label: 'P/L Day', width: 'max-content' },
    ...extendedColumns,
    ...intradayColumns,
    { field: 'actions', label: '', width: 'minmax(calc(var(--row-action-size) + var(--row-action-end-gap)), 1fr)' },
] as const satisfies readonly ListColumn[];
type HoldingField = typeof columns[number]['field'];
type HoldingCells = Record<HoldingField, HTMLElement>;
type HoldingRow = { row: HTMLElement; cells: HoldingCells };

export function holdingsColumns(regular: boolean, intraday: boolean) {
    return columns.filter(({ field }) =>
        isExtended(field) ? !regular :
        ['state-adr', 'cum-vol', 'local-vol'].includes(field) ? regular && intraday : true);
}

const detailFields = {
    qty: 'sold_percent', amount: 'market_value', days: 'holding_days', pnlPercent: 'percent',
    pnl: 'open_profit_loss', price: 'change_percent',
} as const;
const integer = (value: number | null) => value?.toLocaleString('en-US', { maximumFractionDigits: 0 }) ?? '';
export function formatted(value: number | null, percent = false, percentDigits = 1) {
    if (value == null) return '';
    if (!percent && Math.abs(value) < 0.5) return '0';
    const digits = percent ? percentDigits : 0;
    const text = value.toLocaleString('en-US', { maximumFractionDigits: digits, minimumFractionDigits: digits });
    return (value > 0 ? '+' : '') + text + (percent ? '%' : '');
}
export function colorProfit(cell: HTMLElement, text: string) {
    cell.classList.toggle('positive', text.startsWith('+'));
    cell.classList.toggle('negative', text.startsWith('-'));
}
const monitorsIntraday = (row: AccountRow) => row.kind === 'holding' || row.kind === 'entry';

export class SchwabHoldings {
    selected = '';
    readonly emphasis = new FillEmphasis();
    private emphasisTimer?: number;
    private preview = '';
    onPreview?: (orderId: string) => void;
    quoteWarnings: Record<string, string> = {};
    attention = attentionState();
    private data: SchwabState | null = null;
    private states: IntradayState = { enabled: false, symbols: {} };
    private regular = false;
    private expanded = new Set<string>();
    private collapsed = false;
    private sort = '';
    private nodes = new Map<string, HoldingRow>();
    private details = new Map<string, HoldingRow>();
    private order = '';
    private visibleFields = new Set<HoldingField>();
    private minimumWidth = 0;
    private widthSignature = '';
    private readonly grid = $('schwab-grid');
    private readonly body = $('schwab-rows');
    private readonly total = listCells($('schwab-total'), columns, true);
    private readonly authButton = $('schwab-reauthorize') as HTMLButtonElement;
    private readonly authForm = $('schwab-auth') as HTMLFormElement;
    private readonly authCallback = $('schwab-auth-callback') as HTMLInputElement;
    private readonly authSubmit = $('schwab-auth-submit') as HTMLButtonElement;
    private readonly authError = $('schwab-auth-error');
    private get stateVisible() { return this.regular && this.states.enabled; }
    private ordered() { return orderedAccountRows(this.data?.rows ?? [], this.sort, this.regular && this.states.enabled ? this.states : { enabled: false, symbols: {} }); }
    constructor(private select: (symbol: string, key: string) => void, private active: () => boolean,
                private cancel: (id: string) => void, private width: (value: number) => void,
                private toggleAutoPause: (symbol: string) => void) {
        try { this.collapsed = localStorage.getItem('schwab-holdings-collapsed') === 'true'; } catch { }
        $('schwab-toggle').onclick = () => { this.collapsed = !this.collapsed; try { localStorage.setItem('schwab-holdings-collapsed', String(this.collapsed)); } catch { } this.render(); };
        this.authButton.onclick = () => { void this.reauthorize(); };
        this.authForm.onsubmit = event => {
            event.preventDefault();
            const callback = this.authCallback.value.trim();
            this.authCallback.value = '';
            if (callback) void this.reauthorize(callback);
        };
        this.total.symbol.textContent = 'Total';
        this.total.day_profit_loss.title = 'Open positions since previous close or entry, excluding realized sales';
        this.total.extended_profit_loss.title = 'Extended price change × current shares across open positions';
        document.addEventListener('keydown', event => {
            if (event.key === 'Escape' && this.preview) this.setPreview('');
            if (!this.active() || this.collapsed || event.ctrlKey || event.metaKey || event.altKey || event.shiftKey ||
                event.isComposing || (event.target as HTMLElement).closest('input,textarea,select,button:not(.ticker),[contenteditable]')) return;
            if (!['ArrowUp', 'ArrowDown'].includes(event.key)) return;
            const next = adjacentSymbol(this.ordered().map(row => row.symbol), this.selected, event.key === 'ArrowDown' ? 1 : -1);
            if (!next || next === this.selected) return;
            event.preventDefault();
            beginKeyboardNavigation();
            this.selectRow(next, true);
        });
    }
    has(key: string) { return this.data?.rows.some(r => r.symbol === key) ?? false; }
    canPause(symbol: string) {
        return this.attention.eligible.has(symbol) && this.data?.rows.some(row => row.symbol === symbol && monitorsIntraday(row));
    }
    first() { const row = this.ordered()[0]; return row ? { symbol: row.symbol, key: row.symbol } : null; }
    nearbySymbols() {
        if (this.collapsed) return [];
        const order = this.ordered().map(row => row.symbol);
        return [adjacentSymbol(order, this.selected, 1), adjacentSymbol(order, this.selected, -1)]
            .filter((symbol): symbol is string => !!symbol && symbol !== this.selected);
    }
    jumpUnread() {
        const row = this.ordered().find(r => monitorsIntraday(r) && this.attention.unread.has(r.symbol));
        if (row) {
            this.collapsed = false;
            this.select(row.symbol, row.symbol);
            this.render();
            revealSymbolRow(this.nodes.get(row.symbol)?.row);
        }
    }
    update(data: SchwabState | null, regular: boolean, states?: IntradayState, fills?: TodayFill[]) {
        if (fills && data?.orders_updated_at) this.emphasis.update(fills, Date.now());
        this.data = data; this.regular = regular; this.states = states ?? { enabled: false, symbols: {} }; this.render();
    }
    tick() {
        const accountTime = this.data?.account_updated_at, ordersTime = this.data?.orders_updated_at;
        const authRequired = this.data?.health.auth_status === 'auth_required';
        const warning = !authRequired && this.data?.account_refresh_failed ? 'Schwab account or orders unavailable' : '';
        const hasWarning = authRequired || !!warning;
        const time = hasWarning && ordersTime && (!accountTime || ordersTime < accountTime) ? ordersTime : accountTime;
        const node = $('schwab-updated');
        this.authButton.hidden = !authRequired;
        if (!authRequired) this.clearAuthForm();
        warningCapsule($('schwab-warning'), warning);
        node.hidden = !hasWarning && !!time && Date.now() - Date.parse(time) < 60_000;
        node.textContent = time ? new Date(time).toLocaleTimeString('en-GB', { hour12: false }) : 'Loading…';
        node.title = `Schwab account ${accountTime ?? 'not initialized'} · orders ${ordersTime ?? 'not initialized'}`;
    }

    private clearAuthForm() {
        this.authForm.hidden = true;
        this.authCallback.value = '';
        this.authError.textContent = '';
    }

    private async reauthorize(callback?: string) {
        if (this.authButton.hidden || this.authButton.disabled) return;
        const starting = callback === undefined;
        if (starting) this.clearAuthForm();
        else this.authError.textContent = '';
        this.authButton.disabled = this.authSubmit.disabled = this.authCallback.readOnly = true;
        try {
            await post('schwab/auth', starting ? { action: 'start' } : { action: 'complete', callback });
            if (starting && !this.authButton.hidden) {
                this.authForm.hidden = false;
                this.authCallback.focus();
            } else this.clearAuthForm();
        } catch (error) {
            if (!this.authButton.hidden) {
                this.authError.textContent = error instanceof Error ? error.message : 'Authorization request failed';
            }
        } finally {
            this.authButton.disabled = this.authSubmit.disabled = this.authCallback.readOnly = false;
        }
    }
    private selectRow(symbol: string, scroll = false) {
        this.select(symbol, symbol);
        revealSymbolRow(this.nodes.get(symbol)?.row, scroll);
    }

    private showFields(cells: HoldingCells) {
        for (const { field } of columns) cells[field].hidden = !this.visibleFields.has(field);
    }

    private renderColumns() {
        const visible = holdingsColumns(this.regular, this.stateVisible);
        if (visible.length === this.visibleFields.size && visible.every(({ field }) => this.visibleFields.has(field))) return;
        this.visibleFields = new Set(visible.map(({ field }) => field));
        setListColumns(this.grid, visible, this.stateVisible ? 'cum-vol' : 'actions');
        listHeader($('schwab-head'), visible, (cell, column) => {
            const { field, label } = column;
            cell.setAttribute('role', 'columnheader');
            if ('minWidth' in column) cell.style.minWidth = `${column.minWidth}px`;
            if (['state-adr', 'cum-vol', 'local-vol', 'actions'].includes(field)) return;
            const button = document.createElement('button');
            button.type = 'button';
            button.textContent = label;
            button.setAttribute('aria-label', label || 'Sold percentage');
            button.onclick = () => { this.sort = this.sort === field ? '' : field; this.render(); };
            cell.replaceChildren(button);
        });
        this.showFields(this.total);
        for (const { cells } of this.nodes.values()) this.showFields(cells);
        for (const { cells } of this.details.values()) this.showFields(cells);
        this.widthSignature = '';
    }

    private measureWidth() {
        if (this.collapsed) return;
        const cells = this.grid.querySelectorAll<HTMLElement>('[data-field]:not([hidden])');
        const signature = `${this.states.enabled}:${Array.from(cells,
            cell => `${cell.textContent?.length ?? 0}${cell.querySelector('.warning-icon:not([hidden])') ? '!' : ''}`).join(',')}`;
        if (signature === this.widthSignature) return;
        this.widthSignature = signature;
        const header = $('schwab-head');
        const gap = parseFloat(getComputedStyle(this.grid).columnGap);
        const sessionColumns = [extendedColumns, this.states.enabled ? intradayColumns : []];
        const width = listMinimumWidth(this.grid, this.grid, () => {
            let visibleWidth = 0;
            const sessionWidths = sessionColumns.map(group => group.reduce((sum, { field, minWidth }) => {
                const cell = header.querySelector<HTMLElement>(`[data-field="${field}"]`);
                const track = (cell?.getBoundingClientRect().width ?? minWidth) + gap;
                if (cell) visibleWidth += track;
                return sum + track;
            }, 0));
            return Math.max(...sessionWidths) - visibleWidth;
        });
        this.minimumWidth = Math.max(this.minimumWidth, width);
        this.width(this.minimumWidth);
    }

    private mainRow(item: AccountRow) {
        const existing = this.nodes.get(item.symbol);
        if (existing) return existing;
        const { row, cells } = symbolRow(item.ticker, columns, 'cum-vol', true);
        row.dataset.holding = item.symbol;
        this.showFields(cells);
        const toggle = document.createElement('button'); toggle.className = 'symbol-disclosure';
        toggle.type = 'button';
        toggle.onclick = event => { event.stopPropagation(); this.expanded.has(item.symbol) ? this.expanded.delete(item.symbol) : this.expanded.add(item.symbol); this.render(); };
        const tag = document.createElement('small'); tag.className = 'symbol-flag holding-tag'; tag.hidden = true;
        cells.symbol.prepend(toggle); cells.symbol.append(tag);
        cells.sold_percent.append(document.createElement('span'));
        cells.actions.classList.add('row-actions');
        cells.actions.append(autoAlertButton(item.symbol, this.toggleAutoPause));
        row.onclick = () => this.selectRow(item.symbol);
        const entry = { row, cells };
        this.nodes.set(item.symbol, entry); return entry;
    }
    private setPreview(key: string, orderId = '') {
        this.details.get(this.preview)?.row.setAttribute('aria-pressed', 'false');
        this.preview = key;
        this.details.get(key)?.row.setAttribute('aria-pressed', 'true');
        this.onPreview?.(orderId);
    }
    private detailRow(symbol: string, value: HoldingDetail, closed: boolean) {
        const key = symbol + '/' + value.key;
        let entry = this.details.get(key);
        if (!entry) {
            const row = document.createElement('div'); row.className = 'list-grid-row holding-trade'; row.dataset.detail = key;
            const cells = listCells(row, columns, true);
            this.showFields(cells);
            entry = { row, cells };
            this.details.set(key, entry);
            detailLabel(cells.symbol, '');
            const orderId = value.tradeId;
            if (orderId && value.price != null && value.price > 0) {
                row.tabIndex = 0;
                row.setAttribute('role', 'button');
                row.setAttribute('aria-pressed', 'false');
                row.onclick = () => {
                    if (this.selected !== symbol) this.selectRow(symbol);
                    if (this.preview === key) this.setPreview('');
                    else this.setPreview(key, orderId);
                };
                row.onkeydown = event => {
                    if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); row.click(); }
                };
            }
            for (const [part, field] of Object.entries(detailFields)) cells[field].dataset.part = part;
            const cancel = document.createElement('button'); cancel.className = 'icon-button holding-cancel'; cancel.type = 'button';
            cancel.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg>';
            const date = document.createElement('time'); date.dataset.part = 'date';
            cells.day_profit_loss.append(cancel, date);
        }
        const { row, cells } = entry;
        row.classList.toggle('holding-closed', closed);
        const history = value.kind !== 'Stop' && value.kind !== 'Entry';
        row.classList.toggle('holding-history', history); row.dataset.detailKind = value.kind;
        const values = { kind: value.kind, date: value.date ?? '', days: value.days == null ? '' : String(value.days), qty: value.qty.toLocaleString('en-US', { maximumFractionDigits: 6 }), price: value.price == null ? '' : money(value.price), amount: integer(value.amount), pnlPercent: formatted(value.pnlPercent, true), pnl: formatted(value.pnl) };
        const estimate = value.kind === 'Stop' ? 'Estimated P/L at stop' : '';
        const titles = { kind: '', date: '', days: '', qty: 'Quantity', price: value.kind === 'Stop' ? 'Stop price' : 'Price', amount: value.kind === 'Buy' ? 'Cost' : 'Value', pnlPercent: estimate, pnl: estimate };
        row.querySelectorAll<HTMLElement>('[data-part]').forEach(span => {
            const part = span.dataset.part as keyof typeof values; span.textContent = values[part]; span.title = titles[part];
            if (part === 'pnl' || part === 'pnlPercent') colorProfit(span, values[part]);
        });
        const date = row.querySelector<HTMLTimeElement>('[data-part="date"]')!;
        date.hidden = !value.date; date.dateTime = value.date ?? '';
        const cancel = row.querySelector<HTMLButtonElement>('button')!;
        cancel.hidden = !value.cancelId; cancel.setAttribute('aria-label', `Cancel ${value.kind.toLowerCase()} order for ${symbol.replace('.US', '')}`); cancel.title = 'Cancel order';
        cancel.onclick = event => { event.stopPropagation(); if (value.cancelId) this.cancel(value.cancelId); };
        return row;
    }
    render() {
        clearTimeout(this.emphasisTimer);
        if (this.preview && (!this.data || this.collapsed || !this.preview.startsWith(this.selected + '/'))) this.setPreview('');
        $('schwab-holdings').hidden = !this.data;
        this.tick();
        if (!this.data) {
            this.minimumWidth = 0;
            this.widthSignature = '';
            this.width(0);
            return;
        }
        this.renderColumns();
        $('schwab-content').hidden = this.collapsed;
        $('schwab-toggle').setAttribute('aria-expanded', String(!this.collapsed));
        $('schwab-count').textContent = String(this.data.rows.length);
        const account = this.data.account, buyingPower = numeric(account?.stock_buying_power), funds = numeric(account?.available_funds);
        $('schwab-account').textContent = integer(numeric(account?.liquidation_value));
        $('schwab-account').title = ['Schwab liquidationValue', buyingPower != null && 'Stock BP ' + money(buyingPower),
            funds != null && 'Available ' + money(funds)].filter(Boolean).join(' · ');
        if (this.regular && isExtended(this.sort)) this.sort = '';
        $('schwab-head').querySelectorAll<HTMLElement>('[data-field]').forEach(cell => {
            if (cell.dataset.field === this.sort) cell.setAttribute('aria-sort', 'descending');
            else cell.removeAttribute('aria-sort');
        });
        const desired: HTMLElement[] = [], keep = new Set<string>(), detailKeys = new Set<string>();
        const now = Date.now();
        let next = Infinity;
        const emphasize = (node: HTMLElement, key: string, visible: boolean) => {
            const stage = this.emphasis.stage(key, visible, now);
            if (stage && visible) {
                if (node.dataset.fill !== stage.name) node.dataset.fill = stage.name;
                if (node.dataset.label !== node.textContent) node.dataset.label = node.textContent!;
                next = Math.min(next, stage.next);
            } else if (node.dataset.fill) {
                delete node.dataset.fill;
                delete node.dataset.label;
            }
        };
        for (const item of this.ordered()) {
            keep.add(item.symbol);
            const { row, cells } = this.mainRow(item), detail = holdingDetails(item);
            row.dataset.holdingKind = item.kind;
            row.classList.toggle('holding-closed', item.kind === 'sold');
            const toggle = cells.symbol.querySelector<HTMLButtonElement>('.symbol-disclosure')!;
            detailToggle(toggle, item.ticker, this.expanded.has(item.symbol), !!detail.length);
            const tag = row.querySelector<HTMLElement>('.holding-tag')!, nextTag = holdingTag(item);
            if (tag.textContent !== nextTag) tag.textContent = nextTag;
            tag.hidden = !nextTag;
            const p = item.position, value = p ? numeric(p.market_value) : item.kind === 'entry' ? entryAmount(item) : item.kind === 'sold' ? numeric(item.sold_today?.amount) : null;
            cells.market_value.textContent = integer(value);
            cells.market_value.title = item.kind === 'entry' ? 'Entry value' : item.kind === 'sold' ? 'Today’s closing value' : 'Schwab account snapshot';
            const closed = item.kind === 'sold' ? item.sold_today : null;
            const values = {
                percent: closed ? numeric(closed.pnl_percent) : openPercent(p),
                open_profit_loss: numeric(closed ? closed.pnl : p?.open_profit_loss), change_percent: numeric(item.change_percent),
                extended_percent: numeric(item.extended_percent), extended_profit_loss: numeric(item.extended_profit_loss),
                day_profit_loss: numeric(closed ? closed.day_pnl : p?.day_profit_loss),
            };
            for (const field of Object.keys(values) as (keyof typeof values)[]) {
                const cell = cells[field], number = values[field];
                const fromQuote = field === 'change_percent' || field === 'extended_percent';
                const text = field === 'extended_percent' ? extendedPercentText(number) : formatted(number, field === 'percent' || fromQuote);
                cell.textContent = field === 'extended_profit_loss' && text === '0' && !extendedPercentText(values.extended_percent) ? '' : text;
                colorProfit(cell, text);
                cell.title = field === 'extended_profit_loss' ? 'Extended price change × current shares' :
                    field === 'day_profit_loss' && !closed ? 'Change since previous close or entry' :
                    fromQuote ? 'Longbridge quote' : !closed ? 'Schwab account snapshot' :
                    field === 'day_profit_loss' ? 'Today’s realized change from previous close or entry' : 'Today’s realized FIFO P/L';
            }
            cells.holding_days.textContent = item.days_over_year ? '>1y' : item.holding_days == null ? '' : String(item.holding_days);
            const sold = cells.sold_percent.querySelector('span')!;
            const text = soldText(item);
            if (sold.textContent !== text) sold.textContent = text;
            sold.classList.toggle('sold-today', !!p && !!item.sold_today);
            sold.title = closed ? 'Last exit (ET)' : '';
            emphasize(tag, item.ticker + ':open', !!p && !!nextTag);
            emphasize(sold, item.ticker + ':exit', !!sold.textContent);
            const monitored = monitorsIntraday(item);
            const state = this.regular && (monitored || closed) ? this.states.symbols[item.symbol] : undefined;
            updateSymbolRow(row, monitored ? item.symbol : '', item.symbol === this.selected, state, this.attention, this.quoteWarnings[item.symbol]);
            desired.push(row);
            if (this.expanded.has(item.symbol)) {
                for (const value of detail) {
                    const child = this.detailRow(item.symbol, value, item.kind === 'sold');
                    desired.push(child); detailKeys.add(child.dataset.detail!);
                }
            }
        }
        if (next < Infinity) this.emphasisTimer = window.setTimeout(() => this.render(), Math.max(0, next - Date.now()));
        if (this.preview && !detailKeys.has(this.preview)) this.setPreview('');
        for (const key of this.nodes.keys()) if (!keep.has(key)) { this.nodes.delete(key); this.expanded.delete(key); }
        for (const key of this.details.keys()) if (!detailKeys.has(key)) this.details.delete(key);
        const order = desired.map(row => row.dataset.detail ?? row.dataset.holding).join('|');
        if (order !== this.order) { const focused = document.activeElement as HTMLElement | null; this.body.replaceChildren(...desired); this.order = order; if (focused && this.body.contains(focused)) focused.focus({ preventScroll: true }); }
        $('schwab-empty').hidden = this.data.rows.length > 0; $('schwab-empty').textContent = this.data.account ? 'No holdings or orders' : 'Waiting for Schwab account';
        const positions = this.data.rows.flatMap(row => row.position ? [row.position] : []);
        const sum = (field: keyof Position) => { if (!this.data?.account) return null; const values = positions.map(position => numeric(position[field])); return values.every(value => value != null) ? values.reduce<number>((sum, value) => sum + value!, 0) : null; };
        const costs = positions.map(position => numeric(position.quantity) != null && numeric(position.average_price) != null ? Math.abs(Number(position.quantity)) * Number(position.average_price) : null);
        const cost = costs.every(value => value != null) ? costs.reduce<number>((sum, value) => sum + value!, 0) : null, pnl = sum('open_profit_loss');
        this.total.market_value.textContent = integer(sum('market_value')); this.total.open_profit_loss.textContent = formatted(pnl);
        this.total.percent.textContent = formatted(pnl != null && cost && cost > 0 ? pnl / cost * 100 : null, true);
        this.total.extended_profit_loss.textContent = formatted(numeric(this.data.extended_profit_loss_total));
        this.total.day_profit_loss.textContent = formatted(numeric(this.data.day_profit_loss_total));
        this.measureWidth();
    }
}
