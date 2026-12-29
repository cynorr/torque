import { researchStatus, type Research } from './research.js';
import { $, type Ticker } from './types.js';
import { post } from './api.js';
import type { Preferences } from './tags.js';
import type { ListState } from './list.js';
import { growthFields, growthLabels } from './board.js';
import { listNavigation } from './list-controls.js';

const mdvCut = 50e6, adrCut = 5;
const rank = (row: Ticker, field: string) => typeof row[field] === 'number' ? row[field] as number : Infinity;

type StockView = 'setups' | 'momentum' | 'all';

export function discoverGroup(row: Ticker, view?: StockView) {
    const result = row.triage;
    if (result?.review === 'setups' || result?.review === 'momentum')
        return view === 'all' ? 'stocks' : result.review;
    if (result?.trend && !row.etf && !row.candidate) return 'other-trends';
    return row.section ?? 'unclassified';
}

function groupRank(row: Ticker) {
    if (row.triage?.review === 'momentum' || row.section === 'setups') return 0;
    if (row.section === 'etf') return 1;
    if (discoverGroup(row) === 'other-trends') return 2;
    return 3;
}

export function listCount(rows: Ticker[], list: string) {
    return rows.filter(row => row.status === list && (list !== 'discover' || row.candidate === true || row.triage?.review === 'momentum')).length;
}

export class ScanControls {
    enabled = false;
    research?: Research;
    private researchOpen = false;
    view: StockView = 'setups';
    sort = 'base';
    private mdv = false;
    private adr = false;
    preferences?: Preferences;
    private rows: Ticker[] = [];
    private saved?: Preferences;
    private pending = false;
    private serverRunning = false;
    private holdingSymbols = new Set<string>();
    constructor(private updateList: (data: ListState) => void, private changed: () => void) {
        $('discover-tools').addEventListener('click', event => {
            const button = (event.target as Element).closest('button');
            if (!button) return;
            if (button.dataset.view) this.view = button.dataset.view as StockView;
            if (button.dataset.cut === 'mdv') this.mdv = !this.mdv;
            if (button.dataset.cut === 'adr') this.adr = !this.adr;
            this.refreshView();
        });
        $('scan-date').addEventListener('change', event => { void this.action('scan', { date: (event.target as HTMLSelectElement).value }); });
    }

    update(data: ListState) {
        const enabled = data.app_mode === 'scan';
        this.research = enabled ? data.research : undefined;
        if (!this.research) this.researchOpen = false;
        this.enabled = enabled; this.rows = data.board;
        this.holdingSymbols = new Set(data.holding_symbols ?? []);
        this.serverRunning = data.scan_running === true;
        $('scan-controls').hidden = $('scan-navigation').hidden = !enabled || !data.preferences;
        if (!enabled || !data.preferences) return;
        this.saved = data.preferences;
        this.preferences = { ...data.preferences };
        const select = $('scan-date') as HTMLSelectElement;
        if (JSON.stringify(Array.from(select.options).map(option => option.value)) !== JSON.stringify(data.dates))
            select.replaceChildren(...(data.dates ?? []).map(date => new Option(date, date)));
        select.value = data.date ?? '';
        this.render();
    }

    private refreshView() {
        this.render();
        this.changed();
        $('list-body').scrollTop = 0;
    }

    get viewKey() { return [this.view, this.sort, this.mdv, this.adr].join('/'); }

    canMove(row: Ticker) {
        if (row.status !== 'discover' || row.pinned) return true;
        return row.candidate === true && this.view === 'setups' && this.sort === 'base' && !this.mdv && !this.adr;
    }

    growthHeader(cell: HTMLElement) {
        cell.replaceChildren();
        cell.classList.add('growth-cell');
        growthFields.forEach((field, i) => {
            const label = growthLabels[i];
            const button = document.createElement('button');
            button.textContent = label;
            button.type = 'button';
            button.setAttribute('aria-label', 'Sort by ' + label + ' return, highest first');
            button.setAttribute('aria-pressed', String(field === this.sort));
            button.title = field === 'base' ? 'Base · Mean close-to-close return · At least two periods'
                : 'Close-to-close return · ' + field + ' sessions';
            button.onclick = () => { this.sort = field; this.refreshView(); };
            cell.append(button);
        });
    }

    private passes(row: Ticker) {
        return (!this.mdv || (row.mdv20 ?? 0) >= mdvCut) && (!this.adr || (row.adr20 ?? 0) >= adrCut);
    }

    visible(rows: Ticker[], list = this.activeList, searching = false) {
        if (this.enabled && list === 'research') return this.research?.rows ?? [];
        rows = this.available(rows);
        const inList = (row: Ticker) => row.status === list || (list === 'focus' && row.status === 'index');
        const discover = this.enabled && list === 'discover';
        const sort = this.sort ?? 'base';
        const view = this.view ?? 'setups';
        const periodValue = (r: Ticker) => r.returns?.[sort] ?? -Infinity;
        return rows.filter(inList).filter(row => {
            if (!discover || searching || row.pinned) return true;
            const source = row.triage?.review;
            if (source !== 'setups' && source !== 'momentum') return true;
            return (view === 'all' || source === view) && this.passes(row);
        }).sort((a, b) => {
            if (a.pinned || b.pinned) return Number(!!b.pinned) - Number(!!a.pinned)
                || rank(a, 'pin_index') - rank(b, 'pin_index');
            if (discover) {
                const group = groupRank(a);
                const diff = group - groupRank(b);
                if (diff) return diff;
                if (sort !== 'base') return periodValue(b) - periodValue(a) || (a.symbol < b.symbol ? -1 : a.symbol > b.symbol ? 1 : 0);
                if (group === 2 || (group === 0 && (searching || view !== 'setups')))
                    return (a.triage?.order ?? Infinity) - (b.triage?.order ?? Infinity);
            }
            return rank(a, 'order_index') - rank(b, 'order_index');
        });
    }

    reveal(row: Ticker) {
        const source = row.triage?.review;
        if (row.pinned || row.status !== 'discover' || (source !== 'setups' && source !== 'momentum')) return;
        if (this.view !== 'all') this.view = source;
        if (this.mdv && (row.mdv20 ?? 0) < mdvCut) this.mdv = false;
        if (this.adr && (row.adr20 ?? 0) < adrCut) this.adr = false;
        this.render();
    }

    private renderViews(rows: Ticker[]) {
        const tools = $('discover-tools');
        const stocks = rows.filter(row => row.status === 'discover' &&
            (row.triage?.review === 'setups' || row.triage?.review === 'momentum'));
        tools.hidden = this.activeList !== 'discover' || !stocks.length;
        if (tools.hidden) return;
        for (const button of Array.from(tools.querySelectorAll<HTMLButtonElement>('button'))) {
            const { view, cut } = button.dataset;
            const active = view ? view === this.view : cut === 'mdv' ? this.mdv : this.adr;
            button.classList.toggle('active', active);
            button.setAttribute('aria-pressed', String(active));
            if (view) {
                const group = stocks.filter(r => view === 'all' || r.triage?.review === view);
                const count = group.filter(r => r.pinned || this.passes(r)).length;
                button.querySelector('span')!.textContent = this.mdv || this.adr ? count + '/' + group.length : String(count);
            }
        }
    }

    isHolding(symbol: string) { return this.holdingSymbols.has(symbol); }
    available(rows: Ticker[]) { return rows.filter(row => !this.isHolding(row.symbol)); }

    get activeList() { return this.researchOpen ? 'research' : this.enabled ? this.preferences?.activeList ?? 'discover' : 'focus'; }
    async showList(list = 'focus') {
        if (!this.enabled || !this.preferences) return;
        this.researchOpen = false;
        this.preferences.activeList = list;
        this.render();
        await this.persist(this.preferences);
    }
    get busy() { return this.pending; }

    private async persist({ activeList }: Preferences) {
        if (!await this.action('preferences', { activeList }) && this.saved) {
            this.preferences = { ...this.saved }; this.render(); this.changed();
        }
    }

    private async action(resource: string, payload: object) {
        this.pending = true; this.render(); $('scan-error').textContent = '';
        try { this.updateList(await post<ListState>(resource, payload)); return true; }
        catch (error) { $('scan-error').textContent = (error as Error).message; return false; }
        finally { this.pending = false; this.render(); }
    }

    private render() {
        if (!this.enabled || !this.preferences) return;
        $('research-status').hidden = !this.researchOpen;
        if (this.researchOpen) $('research-status').textContent = researchStatus(this.research!);
        const available = this.available(this.rows);
        this.renderViews(available);
        const tabs = ['Discover', 'Focus', 'Excluded'].map(label => {
            const id = label.toLowerCase();
            return { id, label, count: listCount(available, id) };
        });
        if (this.research) tabs.splice(1, 0, { id: 'research', label: 'Research', count: this.research.rows.length });
        listNavigation('Scan list', tabs, this.activeList, group => {
            this.researchOpen = group === 'research';
            if (this.researchOpen) { this.render(); this.changed(); return; }
            this.preferences!.activeList = group;
            this.render(); this.changed(); void this.persist(this.preferences!);
        }, () => { void this.action('scan', { generate: true }); }, {
            date: true, pending: this.pending, running: this.serverRunning,
            title: 'Refresh latest lists from automatic rules; clear daily manual adjustments; reuse prepared data',
        });
        ($('scan-date') as HTMLSelectElement).disabled = this.pending;
    }
}
