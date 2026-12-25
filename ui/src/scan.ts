import { researchStatus, type Research } from './research.js';
import { $, type Ticker } from './types.js';
import { post } from './api.js';
import type { Preferences } from './tags.js';
import type { ListState } from './list.js';
import { listNavigation } from './list-controls.js';

const rank = (row: Ticker, field: string) => typeof row[field] === 'number' ? row[field] as number : Infinity;

export class ScanControls {
    enabled = false;
    research?: Research;
    private researchOpen = false;
    readonly sortControl = document.createElement('select');
    preferences?: Preferences;
    private rows: Ticker[] = [];
    private saved?: Preferences;
    private pending = false;
    private serverRunning = false;
    private holdingSymbols = new Set<string>();
    constructor(private updateList: (data: ListState) => void, private changed: () => void) {
        this.sortControl.id = 'scan-sort';
        this.sortControl.setAttribute('aria-label', 'Scan sort');
        this.sortControl.title = 'Sort by return from low · values show 1M / 3M / 6M';
        this.sortControl.replaceChildren(...[
            ['default', 'Default order'], ['rfl1m', 'RFL 1M'], ['rfl3m', 'RFL 3M'], ['rfl6m', 'RFL 6M'],
        ].map(([value, name]) => new Option(name, value)));
        this.sortControl.addEventListener('change', event => {
            this.preferences!.sort = (event.target as HTMLSelectElement).value; this.changed(); void this.persist(this.preferences!);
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

    visible(rows: Ticker[], list = this.activeList) {
        if (this.enabled && list === 'research') return this.research?.rows ?? [];
        rows = this.available(rows);
        const sort = this.enabled ? this.preferences?.sort ?? 'default' : 'default';
        const inList = (row: Ticker) => row.status === list || (list === 'focus' && row.status === 'index');
        return rows.filter(inList)
            .sort((a,b) => Number(!!b.pinned) - Number(!!a.pinned) ||
                (a.pinned && b.pinned ? rank(a, 'pin_index') - rank(b, 'pin_index') :
                    (sort === 'default' ? 0 : rank(a, sort + '_rank') - rank(b, sort + '_rank')) || rank(a,'order_index') - rank(b,'order_index')));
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
    get manualOrder() { return !this.enabled || this.preferences?.sort === 'default'; }

    private async persist({ activeList, sort }: Preferences) {
        if (!await this.action('preferences', { activeList, sort }) && this.saved) {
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
        const tabs = ['Discover', 'Focus', 'Excluded'].map(label => {
            const id = label.toLowerCase();
            return { id, label, count: available.filter(row => row.status === id).length };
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
        this.sortControl.value = this.preferences.sort;
        this.sortControl.disabled = this.pending;
        ($('scan-date') as HTMLSelectElement).disabled = this.pending;
    }
}
