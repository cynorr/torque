import { positionWarning, setWarning, warningButton } from './warnings.js';
import { chartSymbol, isResearch, researchCells, researchDetails, researchSections, rowId, type Research, type ResearchRow } from './research.js';
import { $, money, mdvText, extendedQuote, type AppMode, type Ticker } from './types.js';
import { discoverGroup, listCount, type ScanControls } from './scan.js';
import type { MassiveState } from './types.js';
import type { Preferences } from './tags.js';
import { tagLogo } from './tag-appearance.js';
import { post } from './api.js';
import { collapseKey, countBadge, growthTitle, growthValue, growthFields, growthLabels, listColumns, listSections, rowTags, scanSetup, sectionKey, type ListSection } from './board.js';
import { attentionState, autoAlertButton } from './attention.js';
import { extendedPercentText, listHeader, listMinimumWidth, revealSymbolRow, setListColumns, symbolRow, updateSymbolRow, type ListColumn } from './symbol-row.js';
import { SPREAD_WARNING_PERCENT } from './schwab-data.js';
import { rankedRows, type IntradayState } from './intraday-state.js';
import { listSection, navigateList, nearbyListSymbols, searchCandidate, type Candidate } from './list-controls.js';
import type { ReviewList, ReviewState } from './review.js';

type FocusSection = { source?: string; name: string; tickers: string[] };
export type ListState = { monitor_day?: string; default_timeframe?: string; spreads?: Record<string, number>; index_rows?: Ticker[] | null; focus_sections?: FocusSection[]; research?: Research; schwab?: import('./schwab-data.js').SchwabState | null; trading_enabled?: boolean; type?: string; board: Ticker[]; editable: boolean; mode?: string; app_mode?: AppMode; run_id?: string; history_id?: string; daily_revision?: number; intraday_revisions?: Record<string, number>; intraday_loading?: boolean; intraday_error?: string | null; mock?: boolean; date?: string; dates?: string[]; preferences?: Preferences; workspace_error?: string | null; notice?: string; holding_symbols?: string[]; current_regular_session?: boolean; massive?: MassiveState | null; scan_running?: boolean; intraday?: IntradayState; quote_health?: string | null; quote_warnings?: Record<string, string>; earnings_warning?: boolean; review_available?: boolean; review_error?: string | null; review?: ReviewState };

type Search = { list: string; section: string; candidate?: Candidate; message: string; lookup?: Promise<Candidate | null> };

const canPin = (item: Ticker) => item.status === 'focus' || item.status === 'discover';

function focusMinimumWidth(content: HTMLElement, intraday: boolean) {
    const probe = document.createElement('div');
    probe.className = 'list-grid-row';
    probe.style.position = 'absolute';
    probe.style.visibility = 'hidden';
    content.append(probe);
    setListColumns(probe, listColumns(false, false));
    const extended = listMinimumWidth(probe, content);
    setListColumns(probe, listColumns(false, true, intraday));
    const regular = listMinimumWidth(probe, content);
    probe.remove();
    return Math.max(extended, regular);
}

export class Watchlist {
    scan?: ScanControls;
    tickers: Ticker[] = [];
    quoteWarnings: Record<string, string> = {};
    selected = '';
    keyboardEnabled = true;
    private editable = false;
    private listDate?: string;
    private hasIndex = false;
    private collapsed = new Set(['scan:research:GPT-excluded', 'scan:research:Gemini-excluded',
        'scan:discover:other-trends', 'scan:discover:waiting', 'scan:discover:unknown', 'scan:discover:no-setup']);
    private researchSelection = '';
    private expanded = new Set<string>();
    private get researching() { return this.scan?.activeList === 'research'; }
    private get selectedId() { return this.researching ? this.researchSelection : this.selected; }
    private preferences?: Preferences;
    private focusSections?: FocusSection[];
    private rows = new Map<string, HTMLElement>();
    private key = '';
    private dragged = '';
    private input = $('search') as HTMLInputElement;
    private search: Search | null = null;
    private lookupTimer?: number;
    private lookupController?: AbortController;
    private busy = false;
    private advancing?: { symbol: string; list: string; scan: boolean; order: string[] };
    private dragStart: { symbol: string; x: number; y: number } | null = null;
    private suppressClick = false;
    spreads?: Record<string, number>;
    private wide(t: Ticker) { return (this.spreads?.[t.symbol] ?? 0) > SPREAD_WARNING_PERCENT; }
    private regularSession = false;
    private columnsKey = '';
    private widthKey = '';
    private readonly focusCount = countBadge(0);
    private intraday: IntradayState = { enabled: false, symbols: {} };
    private review?: ReviewList;
    attention = attentionState();
    private get stateVisible() { return this.intraday.enabled && this.regularSession && (!this.scan?.enabled || this.scan.activeList === 'focus'); }
    private get inPlayActive() { return this.stateVisible && !this.search; }
    private get priceEnd() { return this.stateVisible ? 'cum-vol' : 'tags'; }
    canPause(symbol: string) {
        return !this.researching && this.editable && this.attention.eligible.has(symbol) && this.tickers.some(t => t.symbol === symbol && t.status === 'focus');
    }

    constructor(private onSelect: (symbol: string) => void, private onUpdate: (data: ListState) => void,
                private toggleAutoPause: (symbol: string) => void, private width: (value: number) => void) {
        this.input.addEventListener('focus', () => { if (!this.search) this.beginSearch(); });
        this.input.addEventListener('input', () => this.changeSearch());
        $('symbols').addEventListener('click', event => {
            if (this.suppressClick) return;
            const target = event.target as HTMLElement;
            if (target.closest('[data-candidate]')) { void this.commitSearch(); return; }
            if (this.review) {
                const symbol = target.closest<HTMLElement>('[data-symbol]')?.dataset.symbol;
                if (this.search && symbol && !target.closest('.symbol-disclosure')) this.endSearch();
                this.review.click(target);
                return;
            }
            const pin = target.closest<HTMLElement>('[data-pin]');
            if (pin) {
                void this.togglePin(this.tickers.find(t => t.symbol === pin.dataset.pin)!); return;
            }
            const add = target.closest<HTMLElement>('[data-add]');
            if (add) { this.beginSearch(add.dataset.add!, add.dataset.list ?? 'focus'); return; }
            const toggle = target.closest<HTMLElement>('[data-toggle]');
            if (toggle) {
                const section = toggle.dataset.toggle!;
                if (this.collapsed.has(section)) this.collapsed.delete(section); else this.collapsed.add(section);
                this.render(); return;
            }
            const row = target.closest<HTMLElement>('[data-symbol]');
            if (!row) return;
            if (this.researching) {
                const item = this.scan?.research?.rows.find(t => rowId(t) === row.dataset.researchId);
                if (!item) return;
                const action = target.closest<HTMLElement>('[data-research-action]')?.dataset.researchAction;
                if (action === 'focus') void this.addResearch(item);
                else if (action === 'excluded') void this.openExcluded(item);
                else if (target.closest('.symbol-disclosure')) {
                    const id = rowId(item);
                    if (this.expanded.has(id)) this.expanded.delete(id); else this.expanded.add(id);
                    this.render();
                    this.rows.get(id)?.querySelector<HTMLButtonElement>('.symbol-disclosure')?.focus({ preventScroll: true });
                } else {
                    if (this.search) this.endSearch();
                    this.selectResearch(rowId(item));
                }
                return;
            }
            if (target.closest('[data-list-action]')) {
                const item = this.tickers.find(t => t.symbol === row.dataset.symbol)!;
                void this.actOnTicker(item, target.closest<HTMLElement>('[data-list-action]')!.dataset.listAction as 'remove' | 'focus');
            } else {
                if (this.search) this.endSearch(row.dataset.symbol!);
                else this.selectRow(row.dataset.symbol!);
            }
        });
        $('symbols').addEventListener('pointerdown', event => {
            const target = event.target as HTMLElement;
            const row = target.closest<HTMLElement>('[data-symbol]');
            if (this.researching || !row || row.dataset.fixed === 'true' || target.closest('button:not(.ticker),input') || !this.editable || this.busy || event.button !== 0 ||
                (row.dataset.list !== 'index' && row.dataset.pinned !== 'true' && row.dataset.list === 'excluded')) return;
            this.dragStart = { symbol: row.dataset.symbol!, x: event.clientX, y: event.clientY };
        });
        $('symbols').addEventListener('pointermove', event => {
            if (!this.dragStart) return;
            if (event.buttons !== 1) { this.endDrag(); return; }
            if (!this.dragged) {
                if (Math.hypot(event.clientX - this.dragStart.x, event.clientY - this.dragStart.y) < 5) return;
                this.dragged = this.dragStart.symbol;
                $('symbols').setPointerCapture(event.pointerId);
                const row = [...this.rows.values()].find(row => row.dataset.symbol === this.dragged);
                row?.classList.add('dragging');
            }
            event.preventDefault();
            const scroller = $('list-body');
            const bounds = scroller.getBoundingClientRect();
            if (event.clientY < bounds.top + $('list-columns').offsetHeight + 24) scroller.scrollTop -= 18;
            if (event.clientY > bounds.bottom - 24) scroller.scrollTop += 18;
            const target = document.elementFromPoint(event.clientX, event.clientY) as HTMLElement | null;
            const section = target?.closest<HTMLElement>('[data-section]');
            this.clearDrop();
            if (!section || !this.canDrop(section)) return;
            const row = target?.closest<HTMLElement>('[data-symbol]');
            if (row) row.classList.add(event.clientY < row.getBoundingClientRect().top + row.offsetHeight / 2 ? 'drop-before' : 'drop-after');
            else section.classList.add('drop-section');
        });
        $('symbols').addEventListener('pointerup', event => {
            const dragged = this.tickers.find(t => t.symbol === this.dragged);
            this.dragStart = null;
            if (!dragged) return;
            const ticker = dragged.ticker;
            event.preventDefault();
            this.suppressClick = true;
            window.setTimeout(() => { this.suppressClick = false; }, 0);
            const target = document.elementFromPoint(event.clientX, event.clientY) as HTMLElement | null;
            const group = target?.closest<HTMLElement>('[data-section]');
            const section = group?.dataset.section, list = group?.dataset.list;
            const row = target?.closest<HTMLElement>('[data-symbol]');
            const allowed = group && this.canDrop(group);
            const pinned = group?.dataset.pinned === 'true';
            this.endDrag();
            if (!section || !list || !allowed || row?.dataset.ticker === ticker) return;
            const items = this.tickers.filter(t => t.status === list && (pinned ? t.pinned : (t.section ?? 'unclassified') === section) && t.ticker !== ticker)
                .sort((a,b) => Number(pinned ? a.pin_index : a.order_index) - Number(pinned ? b.pin_index : b.order_index));
            let index = items.length;
            if (row) index = items.findIndex(t => t.symbol === row.dataset.symbol) + (event.clientY >= row.getBoundingClientRect().top + row.offsetHeight / 2 ? 1 : 0);
            else if (target?.closest('.group')) index = 0;
            void this.mutate(pinned ? { action: 'pin_move', ticker, index } : { action: 'move', ticker, list_name: list, section, index });
        });
        $('symbols').addEventListener('pointercancel', () => this.endDrag());
        document.addEventListener('keydown', event => this.handleKey(event));
    }

    private selectResearch(id: string) {
        this.researchSelection = id;
        const symbol = chartSymbol(id);
        if (symbol !== this.selected) this.onSelect(symbol); else this.render();
        revealSymbolRow(this.rows.get(id), false);
    }

    private async openExcluded(item: ResearchRow) {
        if (this.search) this.endSearch();
        await this.scan!.showList('excluded');
        if (this.scan?.activeList === 'excluded') this.showSymbol(item.symbol);
    }

    private async addResearch(item: ResearchRow) {
        const research = this.scan?.research;
        const report = research?.reports.find(r => r.source === item.source);
        if (!item.can_add || this.busy || this.scan?.busy || !research || !report) return;
        if (this.search) this.endSearch();
        await this.mutate({ action: 'add', ticker: item.ticker, list_name: 'focus',
            research: { version: research.version, source: item.source, run_id: report.run_id } });
    }

    private handleKey(event: KeyboardEvent) {
        if (event.ctrlKey || event.altKey || event.isComposing) return;
        const arrow = event.key === 'ArrowUp' || event.key === 'ArrowDown';
        const pin = event.metaKey && event.shiftKey && arrow;
        if (event.metaKey && !pin) return;
        if (event.key === '/') { event.preventDefault(); this.beginSearch(); return; }
        if (this.search && ['Escape', 'Enter'].includes(event.key)) {
            event.preventDefault();
            if (event.key === 'Escape') this.endSearch(); else void this.commitSearch();
            return;
        }
        if ((event.target as HTMLElement).closest('input,textarea,select,[contenteditable],.warning-icon') ||
            !this.keyboardEnabled || this.search) return;
        if (this.review) { this.review.keydown(event); return; }
        if (this.researching) {
            if (event.shiftKey && event.key === 'ArrowRight') {
                event.preventDefault();
                const item = this.scan?.research?.rows.find(t => rowId(t) === this.selectedId);
                if (item && !event.repeat && this.rows.has(this.selectedId)) void this.addResearch(item);
            } else navigateList(event, this.rows, this.selectedId, (id, section) => {
                if (section) { this.collapsed.delete(section); this.render(); }
                this.selectResearch(id);
            });
            return;
        }
        const ticker = this.tickers.find(t => t.symbol === this.selected);
        const canEdit = this.editable && !this.busy && !this.scan?.busy;
        if (pin) {
            event.preventDefault();
            if (canEdit && ticker) void this.togglePin(ticker, event.key === 'ArrowUp');
            return;
        }
        if (['Delete', 'Backspace'].includes(event.key) && !event.shiftKey && ticker &&
            (['focus', 'index'].includes(ticker.status) ? (event.target as HTMLElement).closest('#symbols') : this.scan?.enabled)) {
            event.preventDefault();
            if (canEdit && !event.repeat) void this.actOnTicker(ticker, 'remove');
            return;
        }
        if (this.scan?.enabled && event.shiftKey && ['ArrowLeft', 'ArrowRight'].includes(event.key)) {
            event.preventDefault();
            if (canEdit && ticker && ((ticker.status === 'discover' && event.key === 'ArrowRight') ||
                (ticker.status === 'excluded' && event.key === 'ArrowLeft'))) void this.actOnTicker(ticker, 'focus');
            return;
        }
        if (arrow && event.shiftKey) {
            event.preventDefault();
            if (canEdit) void this.swapSelected(event.key === 'ArrowDown' ? 1 : -1);
            return;
        }
        navigateList(event, this.rows, this.selected, (symbol, section) => {
            if (section) { this.collapsed.delete(section); this.render(); }
            this.onSelect(symbol);
        });
    }

    private selectRow(symbol: string, scroll = false) {
        this.onSelect(symbol);
        revealSymbolRow(this.rows.get(symbol), scroll);
    }

    nearbySymbols() {
        return this.review?.nearbySymbols() ?? nearbyListSymbols(this.rows, this.selectedId).map(id => this.researching ? chartSymbol(id) : id);
    }

    async jumpUnread() {
        const rows = this.scan?.visible(this.tickers, 'focus') ?? this.tickers.filter(t => t.status === 'focus');
        const sections = this.sections(rows, 'focus', this.intraday.enabled && this.regularSession);
        for (const { group, items } of sections) {
            const next = items.find(t => this.attention.unread.has(t.symbol));
            if (!next) continue;
            this.collapsed.delete(collapseKey(this.scan?.enabled === true, group.key));
            this.onSelect(next.symbol);
            if (this.scan?.enabled && this.scan.activeList !== 'focus') await this.scan.showList('focus');
            this.render();
            this.rows.get(next.symbol)?.scrollIntoView({ block: 'nearest' });
            return;
        }
    }

    private async actOnTicker(item: Ticker, action: 'remove' | 'focus') {
        if (!this.editable || this.busy || this.scan?.busy) return;
        if (item.status === 'index') {
            if (action === 'remove') await this.mutate({ action, ticker: item.ticker, list_name: 'index' }, item);
            return;
        }
        if (action === 'focus') {
            if (item.status === 'focus') return;
            await this.mutate({ action: 'move', ticker: item.ticker, target: 'focus' }, item);
        } else if (item.status === 'excluded' && item.section !== 'hidden') return;
        else if (item.section === 'hidden' || item.status === 'focus')
            await this.mutate({ action: 'move', ticker: item.ticker, target: 'discover' }, item);
        else await this.mutate({ action: 'hide', ticker: item.ticker }, this.scan?.enabled ? item : undefined);
    }

    private query() { return this.input.value.trim().toUpperCase(); }
    private visible() { return this.scan ? this.scan.visible(this.tickers, this.scan.activeList, !!this.search) : this.tickers; }
    private matches() {
        const indexOnly = this.search?.list === 'index';
        return this.visible().filter(t => (!indexOnly || t.status === 'index') && t.ticker.includes(this.query()));
    }
    private canLookup(term: string) {
        if (this.researching) return false;
        if (this.search?.list === 'index') return this.editable;
        return this.review ? !this.review.find(term) : this.editable && !this.scan?.isHolding(term + '.US');
    }

    useReview(review?: ReviewList) {
        if (review === this.review) return;
        this.cancelLookup();
        this.search = null;
        this.input.value = '';
        this.input.blur();
        $('list-notice').textContent = '';
        this.endDrag();
        this.editable = false;
        this.key = this.columnsKey = this.widthKey = '';
        this.review = review;
    }

    private cancelLookup() {
        clearTimeout(this.lookupTimer);
        this.lookupController?.abort();
        this.lookupController = undefined;
    }

    private beginSearch(section = 'unclassified', list = this.scan?.enabled ? 'discover' : 'focus') {
        this.endDrag();
        this.input.value = '';
        this.changeSearch(section, list);
        this.input.focus();
    }

    private searchMember(t: Ticker, term: string) {
        return t.ticker === term && (t.status === 'index') === (this.search?.list === 'index');
    }

    private changeSearch(section = this.search?.section ?? 'unclassified', list = this.search?.list ?? (this.scan?.enabled ? 'discover' : 'focus')) {
        this.cancelLookup();
        const search: Search = { list, section, message: '' };
        this.search = search;
        this.render();
        const term = this.query();
        if (term && this.canLookup(term) && (this.review || !this.tickers.some(t => this.searchMember(t, term))))
            this.lookupTimer = window.setTimeout(() => { void this.lookup(search, term); }, 1000);
    }

    private lookup(search: Search, term: string): Promise<Candidate | null> {
        clearTimeout(this.lookupTimer);
        if (search.lookup) return search.lookup;
        if (!this.canLookup(term)) return Promise.resolve(null);
        search.message = 'Searching…'; this.render();
        this.lookupController = new AbortController();
        search.lookup = post<Candidate>('list', { action: 'lookup', ticker: term, list_name: search.list }, this.lookupController.signal)
            .then(candidate => {
                if (this.search !== search) return null;
                search.candidate = candidate; search.message = '';
                return candidate;
            })
            .catch(error => {
                if (this.search === search) {
                    const message = error instanceof Error ? error.message : 'Search unavailable';
                    search.message = message === 'US ticker not found' ? '' : message;
                }
                return null;
            })
            .finally(() => { if (this.search === search) this.render(); });
        return search.lookup;
    }

    private displayKey(ticker: Ticker) {
        return ticker.status === 'discover' ? 'discover:' + discoverGroup(ticker, this.search ? undefined : this.scan?.view)
            : sectionKey(ticker);
    }

    private endSearch(symbol?: string) {
        this.endDrag();
        this.cancelLookup(); this.search = null;
        this.input.value = ''; this.input.blur();
        $('list-notice').textContent = '';
        if (this.review) {
            this.render();
            if (symbol) this.review.locate(symbol);
            return;
        }
        if (this.researching) {
            const match = this.scan?.research?.rows.find(t => t.symbol === symbol);
            if (match) this.collapsed.delete(collapseKey(true, sectionKey(match)));
            this.render();
            if (match) this.selectResearch(rowId(match));
            this.rows.get(this.selectedId)?.scrollIntoView({ block: 'nearest' });
            return;
        }
        const ticker = this.tickers.find(t => t.symbol === symbol);
        if (ticker) {
            const group = this.reviewGroup(ticker);
            if (this.scan?.enabled) this.scan.reveal(ticker);
            const key = group ? 'focus:review:' + group.name : ticker.pinned ? ticker.status + ':pinned' : this.displayKey(ticker);
            this.collapsed.delete(collapseKey(this.scan?.enabled === true, key));
        }
        this.render();
        if (symbol) this.onSelect(symbol);
        this.rows.get(symbol ?? this.selected)?.scrollIntoView({ block: 'nearest' });
    }
    showSymbol(symbol: string) { this.endSearch(symbol); }

    private async commitSearch() {
        const search = this.search, term = this.query();
        if (!search || !term || this.busy) return;
        if (this.review) {
            const local = this.review.find(term);
            if (local) { this.endSearch(local); return; }
            const candidate = search.candidate ?? await this.lookup(search, term);
            if (this.search !== search || !candidate) return;
            const result = await this.mutate({ action: 'add', ticker: candidate.ticker });
            if (result && this.search === search) this.endSearch(candidate.ticker + '.US');
            return;
        }
        if (this.researching) {
            const match = this.matches().find(t => t.ticker === term) ?? this.matches()[0];
            if (match) this.endSearch(match.symbol);
            return;
        }
        // Enter selects the exact local ticker, or the first currently displayed local match.
        const local = this.scan?.available(this.tickers).find(t => this.searchMember(t, term)) ?? (search.list !== 'index' && !search.candidate ? this.matches()[0] : undefined);
        if (local) {
            if (this.scan?.enabled && search.list === 'discover' && local.status === 'discover') {
                if (this.editable && !local.pinned) await this.mutate({ action: 'pin', ticker: local.ticker, pinned: true });
                await this.scan.showList('discover');
            }
            this.endSearch(local.symbol); return;
        }
        const candidate = search.candidate ?? await this.lookup(search, term);
        if (this.search !== search || !candidate) return;
        const result = await this.mutate({ action: 'add', ticker: candidate.ticker, list_name: search.list, section: search.section });
        if (result && this.search === search) {
            if (this.scan?.enabled && search.list === 'discover') await this.scan.showList('discover');
            const added = (search.list === 'index' ? result.index_rows : result.board)?.find(t => t.ticker === candidate.ticker);
            if (added) this.endSearch(added.symbol);
        }
    }

    private reviewGroup(ticker: Ticker) {
        return ticker.status === 'focus' && this.focusSections?.find(g => (g.source || !ticker.pinned) && g.tickers.includes(ticker.ticker));
    }

    private async swapSelected(direction: number) {
        if (!this.editable || this.busy || this.search) return;
        const ticker = this.tickers.find(t => t.symbol === this.selected);
        if (!ticker || this.wide(ticker) || this.reviewGroup(ticker) || (ticker.status !== 'index' && !ticker.pinned && ((this.inPlayActive && (this.intraday.symbols[ticker.symbol]?.rank[0] ?? 0) > 0) || ticker.status === 'excluded' || (ticker.status === 'discover' && !this.scan?.canMove(ticker))))) return;
        const items = this.visible().filter(t => !this.wide(t) && !this.reviewGroup(t)).filter(t => ticker.pinned ? t.pinned && t.status === ticker.status :
            !t.pinned && sectionKey(t) === sectionKey(ticker) && !(this.inPlayActive && (this.intraday.symbols[t.symbol]?.rank[0] ?? 0) > 0));
        if (!items.includes(ticker)) return;
        const neighbor = items[items.indexOf(ticker) + direction];
        if (!neighbor) return;
        const full = this.tickers.filter(t => t.ticker !== ticker.ticker && (ticker.pinned ? t.pinned && t.status === ticker.status : sectionKey(t) === sectionKey(ticker)))
            .sort((a,b) => Number(ticker.pinned ? a.pin_index : a.order_index) - Number(ticker.pinned ? b.pin_index : b.order_index));
        const index = full.indexOf(neighbor) + (direction > 0 ? 1 : 0);
        await this.mutate(ticker.pinned ? { action: 'pin_move', ticker: ticker.ticker, index } :
            { action: 'move', ticker: ticker.ticker, list_name: ticker.status, section: ticker.section ?? 'unclassified', index });
        this.rows.get(this.selected)?.scrollIntoView({ block: 'nearest' });
    }

    update(data: ListState, maintainSelection = true, redraw = true) {
        this.listDate = data.date;
        this.focusSections = data.focus_sections;
        this.hasIndex = !!data.index_rows;
        this.tickers = data.index_rows ? [...data.board, ...data.index_rows] : data.board;
        this.preferences = data.preferences ?? this.preferences;
        this.editable = data.editable;
        this.regularSession = data.current_regular_session === true;
        this.spreads = this.regularSession ? data.spreads : undefined;
        this.intraday = data.intraday ?? { enabled: false, symbols: {} };
        $('simulation').hidden = data.mode !== 'simulation';
        $('workspace-error').textContent = data.workspace_error ?? '';
        const visible = this.visible();
        if (maintainSelection && !this.isAdvancing() && !visible.some(t => t.symbol === this.selected) && (this.selected || visible.length))
            this.onSelect(visible[0]?.symbol ?? '');
        if (redraw) this.render();
    }

    private clearDrop() {
        document.querySelectorAll('.drop-before,.drop-after,.drop-section').forEach(node => node.classList.remove('drop-before', 'drop-after', 'drop-section'));
    }

    private canDrop(group: HTMLElement) {
        if (group.dataset.fixed === 'true') return false;
        const ticker = this.tickers.find(t => t.symbol === this.dragged);
        if (!ticker || this.wide(ticker)) return false;
        if (ticker.status === 'index' || group.dataset.list === 'index') return ticker.status === group.dataset.list;
        if (!ticker.pinned && ticker.status === 'discover') return group.dataset.list === 'discover' &&
            group.dataset.pinned !== 'true' && group.dataset.section === ticker.section && this.scan?.canMove(ticker) === true;
        return ticker.pinned ? group.dataset.pinned === 'true' && group.dataset.list === ticker.status :
            group.dataset.pinned !== 'true' && group.dataset.list !== 'excluded';
    }

    private endDrag() {
        this.dragged = ''; this.dragStart = null; this.clearDrop();
        document.querySelector('.dragging')?.classList.remove('dragging');
    }

    private async togglePin(item: Ticker, pinned = !item.pinned) {
        if (!canPin(item) || !this.editable || this.busy || this.scan?.busy || !!item.pinned === pinned) return;
        const section = pinned ? `${item.status}:pinned` : this.displayKey(item);
        if (!this.reviewGroup(item)) this.collapsed.delete(collapseKey(this.scan?.enabled === true, section));
        await this.mutate({ action: 'pin', ticker: item.ticker, pinned }, item);
    }

    private isAdvancing() {
        return this.advancing && this.keyboardEnabled && this.selected === this.advancing.symbol &&
            (this.scan?.activeList ?? 'focus') === this.advancing.list &&
            (this.scan?.enabled === true) === this.advancing.scan;
    }

    private advanceSelection() {
        if (!this.isAdvancing()) return;
        const { symbol, order } = this.advancing!;
        const after = order.slice(order.indexOf(symbol) + 1);
        const next = after.find(symbol => this.rows.has(symbol)) ?? [...this.rows.keys()].at(-1) ?? '';
        this.selectRow(next);
        this.rows.get(next)?.scrollIntoView({ block: 'nearest' });
    }

    private async mutate(payload: object, advance?: Ticker): Promise<ListState | null> {
        if (this.busy) return null;
        this.busy = true;
        if (advance?.symbol === this.selected && this.keyboardEnabled && this.rows.has(this.selected))
            this.advancing = { symbol: this.selected, list: this.scan?.activeList ?? 'focus',
                scan: this.scan?.enabled === true, order: [...this.rows.keys()] };
        const search = this.search;
        if (search) search.message = 'Saving…';
        $('list-notice').textContent = '';
        this.render();
        try {
            const data = await post<ListState>('list', payload);
            this.onUpdate(data);
            this.advanceSelection();
            if (!this.search) $('list-notice').textContent = data.notice ?? '';
            return data;
        } catch (error) {
            const message = error instanceof Error ? error.message : 'Could not save list';
            if (search && this.search === search) search.message = message;
            else $('list-notice').textContent = message;
            return null;
        } finally {
            this.advancing = undefined; this.busy = false; this.render();
        }
    }

    private createRow(ticker: Ticker, columns: ListColumn[], scan: boolean) {
        const { row, cells } = symbolRow(ticker.ticker, columns, this.priceEnd);
        row.dataset.renderKey = this.rowKey(ticker);
        row.dataset.symbol = ticker.symbol; row.dataset.ticker = ticker.ticker; row.dataset.list = ticker.status;
        row.dataset.pinned = String(!!ticker.pinned);
        if (isResearch(ticker)) {
            row.dataset.researchId = rowId(ticker);
            researchCells(cells, ticker, this.expanded.has(rowId(ticker)));
            return row;
        }
        const tags = this.preferences?.tags ?? [];
        const definitions = new Map(tags.map(tag => [tag.id, tag]));
        for (const column of columns) {
            const cell = cells[column.field];
            if (column.field === 'symbol') {
                cell.classList.add('scan-symbol');
                const days = ticker.earnings_warning_days;
                if (days !== undefined) {
                    row.classList.add('earnings-risk');
                    const reason = days === 0 ? 'Earnings today' : days === 1 ? 'Earnings tomorrow' : `Earnings in ${days} days`;
                    const warning = warningButton(cell, `${ticker.ticker}: ${reason}`, this.editable ? () => {
                        if (this.editable && !this.scan?.busy) void this.mutate({ action: 'keep', ticker: ticker.ticker });
                    } : undefined);
                    warning.classList.add('earnings-icon');
                    warning.innerHTML = '<svg viewBox="0 0 16 16" aria-hidden="true"><path fill="currentColor" d="M7 2Q8 0 9 2L15 13Q16 15 14 15H2Q0 15 1 13Z"/><path stroke="white" stroke-width="1.5" stroke-linecap="round" d="M8 6v4m0 2v.1"/></svg>';
                    setWarning(warning, reason);
                }
                const label = this.rowLabel(ticker);
                if (label) {
                    const flag = document.createElement('span'); flag.className = 'symbol-flag new';
                    flag.textContent = label; cell.append(flag);
                }
            } else if (column.field === 'growth') {
                cell.classList.add('growth-cell');
                for (const field of growthFields) {
                    const value = document.createElement('span'); value.dataset.growth = field; cell.append(value);
                }
            } else if (column.field === 'tags') {
                const setup = scan && scanSetup(ticker);
                if (setup) {
                    cell.classList.add('scan-setup');
                    cell.dataset.tier = ticker.triage!.tier;
                    cell.classList.toggle('setup-risk', !!setup.risk);
                    cell.title = setup.title;
                    cell.setAttribute('aria-label', setup.title);
                    for (const text of [setup.name, setup.hint]) {
                        const line = document.createElement('span'); line.textContent = text; cell.append(line);
                    }
                    continue;
                }
                cell.classList.add('row-tags');
                for (const id of rowTags(ticker).slice(0, 4)) cell.append(tagLogo(definitions.get(id) ?? { name: id }));
            } else if (column.field === 'actions') {
                cell.classList.add('row-actions'); cell.hidden = !this.editable;
                if (canPin(ticker)) {
                    const pin = document.createElement('button'); pin.className = 'pin-ticker icon-button'; pin.dataset.pin = ticker.symbol;
                    pin.title = `${ticker.pinned ? 'Unpin' : 'Pin'} ${ticker.ticker}`;
                    pin.setAttribute('aria-label', pin.title); pin.setAttribute('aria-pressed', String(!!ticker.pinned));
                    pin.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 4h16${ticker.pinned ? 'M12 8v12M6 14l6 6 6-6' : 'M12 20V8M6 14l6-6 6 6'}"/></svg>`;
                    cell.append(pin);
                }
                if (scan && ticker.status !== 'focus' && ticker.status !== 'index') {
                    const focus = document.createElement('button'); focus.className = 'focus-ticker icon-button';
                    focus.dataset.listAction = 'focus'; focus.textContent = ticker.status === 'discover' ? '→' : '←';
                    focus.title = `Add ${ticker.ticker} to Focus`; focus.setAttribute('aria-label', focus.title); cell.append(focus);
                }
                if (ticker.status !== 'excluded' || ticker.section === 'hidden') {
                    const action = document.createElement('button');
                    action.dataset.listAction = 'remove';
                    if (ticker.status === 'index') {
                        action.className = 'release-ticker icon-button'; action.textContent = '−';
                        action.title = 'Remove from Index';
                    } else if (ticker.section === 'hidden' || ticker.status === 'focus') {
                        action.className = 'release-ticker icon-button';
                        action.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M11 5H4v14h7M8 9h3M8 15h3M11 12h9m-4-4 4 4-4 4"/></svg>';
                        action.title = ticker.status === 'focus' ? 'Release from Focus' : 'Release from Hidden';
                    } else {
                        action.className = 'hide-ticker icon-button';
                        action.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7M14 10v7"/></svg>';
                        action.title = `Move ${ticker.ticker} to Hidden for 7 days`;
                    }
                    action.setAttribute('aria-label', action.title); cell.append(action);
                }
                if (ticker.status === 'focus') cell.append(autoAlertButton(ticker.symbol, this.toggleAutoPause));
            }
        }
        return row;
    }

    private updateRow(ticker: Ticker, row: HTMLElement, scan: boolean) {
        const state = this.stateVisible ? this.intraday.symbols[ticker.symbol] : undefined;
        updateSymbolRow(row, ticker.symbol, rowId(ticker) === this.selectedId, state, this.attention, this.quoteWarnings[ticker.symbol]);
        row.querySelectorAll<HTMLButtonElement>('.row-actions button').forEach(button => { button.disabled = this.busy || this.scan?.busy === true; });
        const value = (field: string, text: string, title = '', change?: number | null) => {
            const cell = row.querySelector<HTMLElement>(`[data-field="${field}"]`);
            if (!cell) return;
            cell.textContent = text; cell.title = title;
            if (field === 'change' || field === 'ext') {
                cell.classList.toggle('positive', change != null && change > 0);
                cell.classList.toggle('negative', change != null && change < 0);
            }
        };
        if (scan) {
            value('price', money(ticker.close));
            if (ticker.status === 'index') return;
            value('adr', ticker.adr20 == null ? '' : ticker.adr20.toFixed(1) + '%');
            value('mdv', mdvText(ticker.mdv20));
            const growth = row.querySelector<HTMLElement>('.growth-cell');
            if (growth) {
                growth.title = growthTitle(ticker);
                growth.querySelectorAll<HTMLElement>('[data-growth]').forEach(cell => {
                    const net = cell.dataset.growth === 'base' ? ticker.triage?.base : ticker.returns?.[cell.dataset.growth!];
                    cell.textContent = growthValue(net);
                    cell.classList.toggle('negative', net != null && net < 0);
                });
            }
            return;
        }
        const spread = this.spreads?.[ticker.symbol];
        value('spread', spread == null ? '' : spread.toFixed(2) + '%');
        const regular = ticker.quote?.regular, extended = extendedQuote(ticker.quote);
        const change = !regular?.prev_close ? null : (regular.last_price / regular.prev_close - 1) * 100;
        const ext = !extended || !regular?.last_price ? null : (extended.last_price / regular.last_price - 1) * 100;
        value('price', money(regular?.last_price), 'Regular last price');
        value('change', change == null ? '—' : `${change > 0 ? '+' : ''}${change.toFixed(2)}%`, '', change);
        const extendedText = extendedPercentText(ext);
        value('ext', extendedText, extended ? `${extended.trade_session}: change from regular close` : '', extendedText ? ext : null);
    }

    private rowLabel(ticker: Ticker) {
        if (ticker.status === 'focus')
            return this.listDate && ticker.status_at === this.listDate ? 'Today' : '';
        return ticker.is_new ? 'NEW' : '';
    }

    private rowKey(ticker: Ticker) {
        if (isResearch(ticker)) return JSON.stringify([ticker, this.expanded.has(rowId(ticker))]);
        return JSON.stringify([ticker.symbol, ticker.status, ticker.section, ticker.pinned, ticker.earnings_warning_days, this.editable, rowTags(ticker), this.rowLabel(ticker), ticker.triage]);
    }

    private sections(original: Ticker[], list = this.scan?.activeList ?? 'focus', inPlay = this.inPlayActive) {
        if (list === 'research') return researchSections(original);
        const indices = original.filter(t => t.status === 'index').sort((a,b) => Number(a.order_index) - Number(b.order_index));
        original = original.filter(t => t.status !== 'index');
        const wide = this.spreads ? original.filter(t => this.wide(t)) : [];
        if (wide.length) original = original.filter(t => !this.wide(t));
        // Source groups precede pins. Temporary batches only collect unpinned rows.
        const batches = list === 'focus' ? this.focusSections : undefined;
        const review: { group: ListSection; items: Ticker[] }[] = [];
        let sourceCount = 0;
        if (batches?.length) {
            const remaining = new Map(original.map(t => [t.ticker, t]));
            for (const { name, tickers, source } of batches) {
                const items = tickers.flatMap(t => remaining.get(t) ?? []).filter(t => source || !t.pinned);
                if (!items.length) continue;
                for (const t of items) remaining.delete(t.ticker);
                if (source) sourceCount++;
                const id = 'review:' + name;
                review.push({ group: { list, id, name, key: list + ':' + id, temporary: true }, items });
            }
            original = [...remaining.values()];
        }
        const visible = inPlay ? rankedRows(original, this.intraday.symbols) : original;
        const extracted = new Set(inPlay ? visible.filter(t => !t.pinned && (this.intraday.symbols[t.symbol]?.rank[0] ?? 0) > 0).map(t => t.symbol) : []);
        const seen = new Set<string>();
        const sections: ListSection[] = listSections(this.scan?.enabled === true, list, this.preferences?.tags ?? []).flatMap(group => {
            const pinned = !seen.has(group.list) && visible.some(t => t.pinned && t.status === group.list);
            seen.add(group.list);
            return pinned ? [{ list: group.list, id: 'pinned', key: `${group.list}:pinned`, name: 'Pinned', pinned: true }, group] : [group];
        });
        if (extracted.size) sections.splice(sections[0]?.pinned ? 1 : 0, 0,
            { list: 'focus', id: 'in-play', key: 'focus:in-play', name: 'In Play', inPlay: true });
        const grouped = sections.map(group => ({ group, items: visible.filter(t => group.pinned ? t.pinned && t.status === group.list :
            group.inPlay ? extracted.has(t.symbol) : !t.pinned && !extracted.has(t.symbol) && this.displayKey(t) === group.key) }))
            .filter(section => section.items.length);
        if (review.length) {
            if (grouped[0]?.group.pinned) review.splice(sourceCount, 0, grouped.shift()!);
            grouped.unshift(...review);
        }
        if (list === 'focus' && (indices.length || (this.hasIndex && !this.search)))
            grouped.unshift({ group: { list: 'index', id: 'index', key: 'index:index', name: 'Index' }, items: indices });
        if (wide.length) grouped.push({
            group: { list, id: 'wide-spread', key: 'focus:wide-spread', name: 'Wide Spread', temporary: true },
            items: wide.sort((a, b) => this.spreads![a.symbol] - this.spreads![b.symbol]),
        });
        return grouped;
    }

    render() {
        if (this.review) {
            if (this.search) $('list-notice').textContent = this.search.message;
            this.review.render(this.query(), this.search?.candidate, this.busy);
            return;
        }
        const original = this.search ? this.matches() : this.visible();
        if (this.researching) {
            const rows = this.scan!.research!.rows;
            if (!rows.some(t => rowId(t) === this.researchSelection && t.symbol === this.selected)) {
                const first = rows.find(t => t.symbol === this.selected);
                this.researchSelection = first ? rowId(first) : '';
            }
        }
        const sections = this.sections(original);
        const visible = sections.flatMap(section => section.items);
        const count = !this.search && this.scan?.activeList === 'discover'
            ? listCount(this.scan.available(this.tickers), 'discover') : visible.filter(t => t.status !== 'index').length;
        $('symbol-count').textContent = this.focusCount.textContent = String(count);
        const scan = this.scan?.enabled === true;
        const columns = listColumns(scan, this.regularSession, this.stateVisible);
        const discover = this.scan?.activeList === 'discover';
        const columnsKey = JSON.stringify([columns, this.researching, discover && this.scan?.sort]);
        const previousColumnsKey = this.columnsKey;
        const content = $('list-content'), header = $('list-columns');
        if (columnsKey !== this.columnsKey) {
            this.columnsKey = columnsKey;
            setListColumns(content, columns, this.priceEnd);
            listHeader(header, columns, (cell, column) => {
                if (this.researching && column.field === 'growth') cell.textContent = 'Setup';
                else if (this.researching && column.field === 'tags') cell.textContent = 'List';
                else if (column.field === 'growth' && discover) this.scan!.growthHeader(cell);
                else if (column.field === 'growth') {
                    cell.classList.add('growth-cell');
                    cell.title = 'Mean and close-to-close returns · 21 / 63 / 126 sessions';
                    cell.replaceChildren(...growthLabels.map(label => {
                        const span = document.createElement('span'); span.textContent = label; return span;
                    }));
                }
                else if (!scan && column.field === 'symbol') {
                    cell.append(' ', this.focusCount);
                }
            });
            header.hidden = false;
        }
        const widthKey = scan ? JSON.stringify(columns) : `monitor:${this.intraday.enabled}`;
        if (widthKey !== this.widthKey) {
            this.widthKey = widthKey;
            this.width(scan ? listMinimumWidth(header, content) : focusMinimumWidth(content, this.intraday.enabled));
        }
        const candidate = this.search?.candidate;
        const showCandidate = !this.researching && candidate && this.canLookup(candidate.ticker) && !this.tickers.some(t => this.searchMember(t, candidate.ticker));
        const tags = this.preferences?.tags ?? [];
        const extracted = new Set(sections.filter(section => section.group.inPlay).flatMap(section => section.items.map(t => t.symbol)));
        header.hidden = !!this.search && !visible.length;
        if (this.search) $('list-notice').textContent = this.search.message;
        const key = JSON.stringify([visible.map(t => [this.rowKey(t), extracted.has(t.symbol), this.wide(t)]), columnsKey,
            this.researching && this.scan?.research?.reports, [...this.collapsed], this.editable, this.hasIndex, this.scan?.activeList, discover && this.scan?.viewKey, tags, this.focusSections, this.search?.section, showCandidate ? candidate : null]);
        if (key !== this.key) {
            const scroller = $('list-body'), top = scroller.scrollTop;
            const focused = document.activeElement as HTMLElement | null;
            const oldRows = new Map(this.rows), reuse = this.key && columnsKey === previousColumnsKey;
            this.key = key; this.rows.clear();
            const fragment = document.createDocumentFragment();
            if (showCandidate) fragment.append(searchCandidate(candidate, this.busy));
            for (const { group, items } of sections) {
                const foldKey = collapseKey(scan, group.key);
                const collapsed = !this.search && this.collapsed.has(foldKey);
                const { section, heading } = listSection(foldKey, group.name, items.length, collapsed, items.length ? rowId(items[0]) : '');
                section.dataset.section = group.id; section.dataset.list = group.list;
                section.dataset.pinned = String(!!group.pinned);
                section.dataset.fixed = String(!!group.inPlay || !!group.temporary ||
                    (group.list === 'discover' && !group.pinned && (!!this.search || !this.scan?.canMove(items[0]))));
                const add = document.createElement('button'); add.dataset.add = group.id; add.dataset.list = group.list; add.textContent = '+';
                add.className = 'add-button';
                add.setAttribute('aria-label', `Add ticker to ${group.name}`); add.disabled = !this.editable;
                add.hidden = !['index', 'focus'].includes(group.list) || !!group.pinned || section.dataset.fixed === 'true';
                heading.append(add);
                if (!collapsed) {
                    for (const ticker of items) {
                        const old = oldRows.get(rowId(ticker));
                        const row = reuse && old?.dataset.renderKey === this.rowKey(ticker) ? old : this.createRow(ticker, columns, scan);
                        row.dataset.fixed = section.dataset.fixed;
                        this.rows.set(rowId(ticker), row); section.append(row);
                        if (isResearch(ticker) && this.expanded.has(rowId(ticker))) {
                            const report = this.scan!.research!.reports.find(r => r.source === ticker.source)!;
                            section.append(researchDetails(ticker, report));
                        }
                    }
                }
                fragment.append(section);
            }
            $('symbols').replaceChildren(fragment);
            if (!sections.length && !showCandidate) {
                const empty = document.createElement('div'); empty.className = 'empty-list'; empty.textContent = this.researching && !this.search ? 'No visible recommendations' : 'No symbols'; $('symbols').append(empty);
            }
            if (focused?.isConnected) focused.focus({ preventScroll: true });
            scroller.scrollTop = top;
            positionWarning();
        }
        const result = $('symbols').querySelector<HTMLButtonElement>('[data-candidate]');
        if (result) result.disabled = this.busy;
        for (const ticker of visible) {
            const row = this.rows.get(rowId(ticker));
            if (row) this.updateRow(ticker, row, scan);
        }
    }
}
