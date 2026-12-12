import { post } from './api.js';
import type { ChartPosition } from './chart.js';
import type { ListState } from './list.js';
import { listNavigation, listSection, navigateList, nearbyListSymbols, searchCandidate, type Candidate } from './list-controls.js';
import { detailLabel, detailToggle, listCells, listHeader, listMinimumWidth, revealSymbolRow, selectSymbolRow, setListColumns, symbolRow } from './symbol-row.js';
import { $, dayKey } from './types.js';

const labels = { trades: 'Trades', focus: 'Focus' } as const;
const tradeDate = new Intl.DateTimeFormat('en-US', { timeZone: 'UTC', month: 'short', day: 'numeric' });
const tradeTime = new Intl.DateTimeFormat('en-GB', { timeZone: 'America/New_York', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
const columns = [
    { field: 'symbol', label: 'Symbol', width: 'minmax(max-content, 1fr)' },
] as const;
type Tab = keyof typeof labels;
export type ReviewEvent = { day: string; time?: number; kind: 'Buy' | 'Sell' | 'Focus' };
type ReviewItem = { symbol: string; events: ReviewEvent[] };
export type ReviewState = Record<Tab, ReviewItem[]> & {
    session: string; events_revision: number;
    chart_revisions?: Record<string, number>;
    daily_error: string | null;
    unclassified: string[]; job: string | null; errors: Record<string, string>;
    error: string | null; focus_error: string | null; trade_error: string | null; trade_sync: string | null;
};
export type ReviewPosition = { daily: ChartPosition | null; intraday: ChartPosition | null };

function monday(day: string) {
    const date = new Date(day + 'T12:00:00Z');
    date.setUTCDate(date.getUTCDate() - (date.getUTCDay() + 6) % 7);
    return date.toISOString().slice(0, 10);
}

function tabState() {
    return { symbol: '', event: undefined as ReviewEvent | undefined, position: undefined as ReviewPosition | undefined,
        scroll: 0, collapsed: new Set<string>() };
}

function reviewItems(data: ReviewState, tab: Tab) {
    return [...data[tab]].sort((a, b) => b.events[0].day.localeCompare(a.events[0].day) ||
        (b.events[0].time ?? 0) - (a.events[0].time ?? 0) || a.symbol.localeCompare(b.symbol))
        .concat(data.unclassified.map(symbol => ({ symbol, events: [] })));
}

export class ReviewList {
    readonly tabs = { trades: tabState(), focus: tabState() };
    tab: Tab = 'trades';
    data?: ReviewState;
    private readonly rows = new Map<string, HTMLElement>();
    private readonly expandedTrades = new Set<string>();
    private readonly items: Record<Tab, ReviewItem[]> = { trades: [], focus: [] };
    private contentKey = '';
    private pending = false;

    constructor(private readonly select: (symbol: string, position?: ReviewPosition) => void,
                private readonly capture: () => ReviewPosition, private readonly redraw: () => void,
                private readonly apply: (data: ListState) => void, private readonly width: (value: number) => void) {}

    get selected() { return this.tabs[this.tab].symbol; }
    get selectedEvent() { return this.tabs[this.tab].event; }
    entry(data: ReviewState) {
        const items = reviewItems(data, this.tab);
        return items.some(item => item.symbol === this.selected) ? this.selected : items[0]?.symbol ?? '';
    }
    events(symbol: string) { return this.items[this.tab].find(item => item.symbol === symbol)?.events ?? []; }
    clearEvent() { this.tabs[this.tab].event = undefined; }

    update(data: ReviewState) {
        const previous = this.data;
        this.data = data;
        if (previous?.session !== data.session || previous.events_revision !== data.events_revision) {
            for (const tab of Object.keys(labels) as Tab[]) {
                this.items[tab] = reviewItems(data, tab);
                if (!this.items[tab].some(item => item.symbol === this.tabs[tab].symbol)) {
                    this.tabs[tab].symbol = this.items[tab][0]?.symbol ?? '';
                    this.tabs[tab].event = undefined;
                    this.tabs[tab].position = undefined;
                }
            }
        }
        this.navigation();
    }

    remember() {
        this.tabs[this.tab].scroll = $('list-body').scrollTop;
        this.tabs[this.tab].position = this.capture();
    }

    restore() {
        this.contentKey = '';
        this.redraw();
        $('list-body').scrollTop = this.tabs[this.tab].scroll;
        this.select(this.selected, this.tabs[this.tab].position);
    }

    private switchTo(tab: Tab) {
        if (tab === this.tab) return;
        this.remember();
        this.tab = tab;
        this.navigation();
        this.restore();
    }

    private navigation() {
        if (!this.data) return;
        const tabs = (Object.keys(labels) as Tab[]).map(id => ({ id, label: labels[id], count: this.data![id].length }));
        listNavigation('Review list', tabs, this.tab, id => this.switchTo(id), () => void this.refresh(), {
            pending: false, running: this.pending, date: false, title: 'Refresh Review and update Unclassified to the latest available day',
            syncDate: this.data.trade_sync ? dayKey(Date.parse(this.data.trade_sync) / 1000) : undefined,
        });
    }

    private async refresh() {
        this.pending = true;
        this.navigation();
        $('list-notice').textContent = '';
        try { this.apply(await post<ListState>('review', { action: 'refresh' })); }
        catch (error) { $('list-notice').textContent = (error as Error).message; }
        finally {
            this.pending = false;
            if ($('workspace').dataset.mode === 'review') this.navigation();
        }
    }

    find(ticker: string) {
        const symbol = ticker.endsWith('.US') ? ticker : ticker + '.US';
        return this.items[this.tab].some(item => item.symbol === symbol) ||
            this.items[this.tab === 'trades' ? 'focus' : 'trades'].some(item => item.symbol === symbol) ? symbol : undefined;
    }

    locate(symbol: string) {
        if (!this.items[this.tab].some(item => item.symbol === symbol)) {
            this.remember();
            this.tab = this.tab === 'trades' ? 'focus' : 'trades';
            this.navigation();
            this.contentKey = '';
        }
        const item = this.items[this.tab].find(item => item.symbol === symbol);
        if (!item) return;
        this.tabs[this.tab].collapsed.delete(item.events.length ? monday(item.events[0].day) : 'Unclassified');
        this.choose(symbol);
        revealSymbolRow(this.rows.get(symbol));
    }

    private choose(symbol: string, event?: ReviewEvent) {
        const state = this.tabs[this.tab];
        if (state.symbol !== symbol || event) state.position = undefined;
        state.symbol = symbol;
        state.event = event;
        this.redraw();
        this.select(symbol);
    }

    click(target: HTMLElement) {
        const toggle = target.closest<HTMLElement>('[data-toggle]');
        if (toggle) {
            const key = toggle.dataset.toggle!;
            const collapsed = this.tabs[this.tab].collapsed;
            if (collapsed.has(key)) collapsed.delete(key); else collapsed.add(key);
            this.redraw();
            $('symbols').querySelector<HTMLButtonElement>(`[data-toggle="${key}"]`)?.focus({ preventScroll: true });
            return;
        }
        const event = target.closest<HTMLElement>('[data-review-event]');
        if (event) {
            const symbol = event.dataset.symbol!;
            this.choose(symbol, this.events(symbol)[Number(event.dataset.reviewEvent)]);
            return;
        }
        const row = target.closest<HTMLElement>('.symbol-row[data-symbol]');
        if (!row) return;
        const symbol = row.dataset.symbol!;
        if (target.closest('.symbol-disclosure')) {
            const expanded = this.expandedTrades;
            if (expanded.has(symbol)) expanded.delete(symbol); else expanded.add(symbol);
            this.redraw();
            this.rows.get(symbol)?.querySelector<HTMLButtonElement>('.symbol-disclosure')?.focus({ preventScroll: true });
        } else {
            this.choose(symbol);
            revealSymbolRow(this.rows.get(symbol), false);
        }
    }

    keydown(event: KeyboardEvent) {
        navigateList(event, this.rows, this.selected, (symbol, section) => {
            if (section) this.tabs[this.tab].collapsed.delete(section);
            this.choose(symbol);
        });
    }

    nearbySymbols() { return nearbyListSymbols(this.rows, this.selected); }

    render(query: string, candidate: Candidate | undefined, busy: boolean) {
        if (!this.data) return;
        const { session, events_revision } = this.data;
        const { collapsed } = this.tabs[this.tab];
        const expanded = this.tab === 'trades' ? [...this.expandedTrades] : [];
        const key = JSON.stringify([session, events_revision, this.tab, [...collapsed], expanded, query, candidate, busy]);
        if (this.contentKey !== key) {
            this.contentKey = key;
            const scroller = $('list-body'), top = scroller.scrollTop;
            const header = $('list-columns'), content = $('list-content'), host = $('symbols');
            const groups = new Map<string, ReviewItem[]>();
            const result = document.createDocumentFragment();
            this.rows.clear();
            if (candidate && !this.find(candidate.ticker)) result.append(searchCandidate(candidate, busy));
            for (const item of this.items[this.tab]) {
                if (!item.symbol.replace(/\.US$/, '').includes(query)) continue;
                const group = item.events.length ? monday(item.events[0].day) : 'Unclassified';
                const items = groups.get(group) ?? [];
                items.push(item);
                groups.set(group, items);
            }
            for (const [group, items] of groups) {
                const folded = !query && collapsed.has(group);
                const { section } = listSection(group, group, undefined, folded, items[0].symbol);
                if (!folded) for (const item of items) this.appendItem(section, item);
                result.append(section);
            }
            if (!result.childNodes.length) {
                const empty = document.createElement('div');
                empty.className = 'empty-list';
                empty.textContent = 'No symbols';
                result.append(empty);
            }
            setListColumns(content, columns);
            listHeader(header, columns, () => {});
            header.hidden = !!query && !groups.size;
            host.replaceChildren(result);
            scroller.scrollTop = top;
            this.width(listMinimumWidth(header, content));
        }
        for (const [symbol, row] of this.rows) selectSymbolRow(row, symbol === this.selected);
    }

    private appendItem(section: HTMLElement, item: ReviewItem) {
        const ticker = item.symbol.replace(/\.US$/, '');
        const { row, cells } = symbolRow(ticker, columns);
        row.dataset.symbol = item.symbol;
        section.append(row);
        this.rows.set(item.symbol, row);
        if (this.tab !== 'trades' || !item.events.length) return;
        const toggle = document.createElement('button');
        const expanded = this.expandedTrades.has(item.symbol);
        detailToggle(toggle, ticker, expanded, true);
        cells.symbol.prepend(toggle);
        if (!expanded) return;
        item.events.forEach((event, index) => {
            const detail = document.createElement('div');
            detail.className = 'list-grid-row holding-trade holding-history review-trade';
            detail.dataset.detailKind = event.kind;
            const cells = listCells(detail, columns);
            detailLabel(cells.symbol, event.kind);
            const button = document.createElement('button');
            button.type = 'button';
            button.dataset.part = 'date';
            button.dataset.symbol = item.symbol;
            button.dataset.reviewEvent = String(index);
            const date = document.createElement('span');
            const time = document.createElement('span');
            date.textContent = tradeDate.format(new Date(event.day + 'T00:00:00Z'));
            time.textContent = event.time == null ? '' : tradeTime.format(event.time * 1000);
            button.append(date, time);
            button.setAttribute('aria-label', `Show ${ticker} ${event.kind} · ${date.textContent} ${time.textContent} ET`);
            cells.symbol.append(button);
            section.append(detail);
        });
    }
}

export function reviewProgress(data: ReviewState) {
    return { text: data.job ? 'Downloading ' + data.job.replace(/\.US$/, '') : '', running: !!data.job,
        warning: data.error ?? data.trade_error ?? data.focus_error ?? (Object.keys(data.errors).length ? 'Some Review history is unavailable' : '') };
}
