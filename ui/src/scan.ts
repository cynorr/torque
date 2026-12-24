import { researchStatus, type Research } from './research.js';
import { $, type Ticker } from './types.js';
import { post } from './api.js';
import { FilterPanel, matchesFilters, type Field } from './filters.js';
import { tagChanged, tagFiltersChanged, tagRole, withSavedTag, type Preferences, type Tag, type TagRole } from './tags.js';
import { TAG_ICONS, tagAppearance, tagLogo, type TagAppearance, type TagIcon } from './tag-appearance.js';
import type { ListState } from './list.js';
import { rowTags } from './board.js';
import { listNavigation } from './list-controls.js';

const rank = (row: Ticker, field: string) => typeof row[field] === 'number' ? row[field] as number : Infinity;

export const matchesTag = (row: Ticker, tag: Tag, useAssigned = true) =>
    (useAssigned && rowTags(row).includes(tag.id)) || matchesFilters(row, tag.filters);

export class ScanControls {
    enabled = false;
    research?: Research;
    private researchOpen = false;
    readonly sortControl = document.createElement('select');
    preferences?: Preferences;
    private activeTag: string | null = null;
    private session = 0;
    private draft?: Tag;
    private baseline?: Tag;
    private rows: Ticker[] = [];
    private savedKey = '';
    private panel?: FilterPanel;
    private pending = false;
    private serverRunning = false;
    private discard?: () => void;
    private deleting = false;
    private holdingSymbols = new Set<string>();
    private editorOpen = false;

    constructor(private updateList: (data: ListState) => void, private changed: () => void) {
        $('filter-toggle').addEventListener('click', () => { this.editorOpen = !this.editorOpen; this.render(); });
        ($('tag-icon') as HTMLSelectElement).replaceChildren(...TAG_ICONS.map(([id, name]) => new Option(name, id)));
        void fetch('/v1/filter-catalog').then(response => response.json()).then((catalog: Field[]) => {
            if (!Array.isArray(catalog)) return; // The standalone simulator has no Scan endpoints.
            this.panel = new FilterPanel($('filter-rules'), catalog, filters => {
                this.draft!.filters = filters; this.render(); this.changed();
            });
            this.render();
        });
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
        $('scan-tags').addEventListener('click', event => {
            const id = (event.target as HTMLElement).closest<HTMLElement>('[data-tag]')?.dataset.tag;
            if (id) this.protectDraft(() => {
                this.activeTag = this.activeTag === id ? null : id;
                this.resetDraft(); this.render(); this.changed();
            });
        });
        $('tag-add').addEventListener('click', () => this.protectDraft(() => {
            this.draft = { ...structuredClone(this.draft!), id: crypto.randomUUID(), name: '', role: 'setup' };
            this.editorOpen = true;
            this.render(); ($('tag-name') as HTMLInputElement).focus();
        }));
        $('tag-name').addEventListener('input', event => { this.draft!.name = (event.target as HTMLInputElement).value; this.render(); });
        $('tag-role').addEventListener('change', event => { this.draft!.role = (event.target as HTMLSelectElement).value as TagRole; this.render(); });
        for (const [id, key] of [['tag-icon', 'icon'], ['tag-color', 'color'], ['tag-background', 'background'], ['tag-background-color', 'backgroundColor']] as const) {
            $(id).addEventListener(id.includes('color') ? 'input' : 'change', event => {
                const appearance = this.draft!.appearance!;
                const value = (event.target as HTMLInputElement | HTMLSelectElement).value;
                if (key === 'icon') appearance.icon = value as TagIcon;
                else if (key === 'background') appearance.background = value as TagAppearance['background'];
                else appearance[key] = value;
                this.render();
            });
        }
        $('tag-save').addEventListener('click', () => { void this.saveTag(); });
        $('tag-cancel').addEventListener('click', () => { this.resetDraft(); this.discard = undefined; this.deleting = false; this.render(); this.changed(); });
        $('tag-delete').addEventListener('click', () => {
            if (!this.deleting) { this.deleting = true; this.render(); return; }
            const preferences = structuredClone(this.preferences!);
            preferences.tags = preferences.tags.filter(tag => tag.id !== this.draft!.id);
            void this.persist(preferences, null);
        });
        $('tag-discard').addEventListener('click', () => { const proceed = this.discard; this.discard = undefined; proceed?.(); });
        $('clear-filters').addEventListener('click', () => { this.draft!.filters = {}; this.render(); this.changed(); });
        window.addEventListener('beforeunload', event => { if (this.dirty()) { event.preventDefault(); event.returnValue = ''; } });
    }

    private savedTag() { return this.preferences!.tags.find(tag => tag.id === this.activeTag); }
    private resetDraft() {
        const tag: Tag = this.savedTag() ?? { id: crypto.randomUUID(), name: '', role: 'setup', filters: {} };
        this.baseline = { ...structuredClone(tag), role: tagRole(tag), appearance: tagAppearance(tag) };
        this.draft = structuredClone(this.baseline);
    }
    private dirty() { return !!this.draft && !!this.baseline && tagChanged(this.baseline, this.draft); }
    private useAssignedTags() {
        const saved = this.savedTag();
        return !!saved && !!this.draft && !tagFiltersChanged(saved, this.draft);
    }
    private protectDraft(proceed: () => void) {
        if (this.dirty()) { this.discard = proceed; this.render(); }
        else proceed();
    }

    update(data: ListState) {
        const enabled = data.app_mode === 'scan';
        if (this.enabled && !enabled) {
            this.session++;
            this.activeTag = null;
            this.baseline = this.draft = undefined;
            this.discard = undefined;
            this.editorOpen = this.deleting = false;
        }
        this.research = enabled ? data.research : undefined;
        if (!this.research) this.researchOpen = false;
        this.enabled = enabled; this.rows = data.board;
        this.holdingSymbols = new Set(data.holding_symbols ?? []);
        this.serverRunning = data.scan_running === true;
        $('scan-controls').hidden = $('scan-navigation').hidden = !enabled || !data.preferences;
        if (!enabled || !data.preferences) return;
        const { activeList, sort, tags } = data.preferences;
        const preferences = { activeList, sort, tags: tags.map(tag => ({ ...tag, appearance: tagAppearance(tag) })) };
        const key = JSON.stringify(preferences);
        if (key !== this.savedKey) {
            const keepDraft = this.dirty() && JSON.stringify(this.preferences?.tags) === JSON.stringify(preferences.tags);
            this.savedKey = key; this.preferences = structuredClone(preferences);
            if (!tags.some(tag => tag.id === this.activeTag)) this.activeTag = null;
            if (!keepDraft) { this.resetDraft(); }
        }
        if (!this.draft) this.resetDraft();
        const select = $('scan-date') as HTMLSelectElement;
        if (JSON.stringify(Array.from(select.options).map(option => option.value)) !== JSON.stringify(data.dates))
            select.replaceChildren(...(data.dates ?? []).map(date => new Option(date, date)));
        select.value = data.date ?? '';
        this.render();
    }

    visible(rows: Ticker[], list = this.activeList, filtered = true) {
        if (this.enabled && list === 'research') return this.research?.rows ?? [];
        rows = this.available(rows);
        const sort = this.enabled ? this.preferences?.sort ?? 'default' : 'default';
        const inList = (row: Ticker) => this.enabled ? row.status === list : row.status === 'focus';
        const draft = this.enabled && filtered ? this.draft : undefined;
        const useTags = draft && this.preferences ? this.useAssignedTags() : false;
        return rows.filter(row => inList(row) && (!draft || matchesTag(row, draft, useTags)))
            .sort((a,b) => Number(!!b.pinned) - Number(!!a.pinned) ||
                (a.pinned && b.pinned ? rank(a, 'pin_index') - rank(b, 'pin_index') :
                    (sort === 'default' ? 0 : rank(a, sort + '_rank') - rank(b, sort + '_rank')) || rank(a,'order_index') - rank(b,'order_index')));
    }

    isHolding(symbol: string) { return this.holdingSymbols.has(symbol); }
    available(rows: Ticker[]) { return rows.filter(row => !this.isHolding(row.symbol)); }

    get activeList() { return this.researchOpen ? 'research' : this.enabled ? this.preferences?.activeList ?? 'discover' : 'focus'; }
    async showList(list = 'focus', resetTag = true) {
        if (!this.enabled || !this.preferences) return;
        this.researchOpen = false;
        this.preferences.activeList = list;
        if (resetTag) { this.activeTag = null; this.resetDraft(); }
        this.render();
        await this.persist(this.preferences);
    }
    get busy() { return this.pending; }
    get manualOrder() { return !this.enabled || this.preferences?.sort === 'default'; }

    private async persist(preferences: Preferences, activeTag?: string | null) {
        const session = this.session;
        this.pending = true; $('scan-error').textContent = ''; this.render();
        try {
            const data = await post<ListState>('preferences', structuredClone(preferences));
            if (this.session === session && this.enabled && data.app_mode === 'scan' && activeTag !== undefined) {
                this.activeTag = activeTag;
                this.baseline = this.draft = undefined;
                this.editorOpen = false;
            }
            this.savedKey = ''; this.updateList(data);
            this.deleting = false;
        } catch (error) {
            this.preferences = JSON.parse(this.savedKey);
            $('scan-error').textContent = (error as Error).message;
        }
        finally { this.pending = false; this.render(); }
    }

    private async saveTag() {
        try {
            const preferences = structuredClone(this.preferences!);
            preferences.tags = withSavedTag(preferences.tags, this.draft!);
            await this.persist(preferences, this.draft!.id);
        } catch (error) { $('scan-error').textContent = (error as Error).message; }
    }

    private async action(resource: string, payload: object) {
        this.pending = true; this.render(); $('scan-error').textContent = '';
        try { this.updateList(await post<ListState>(resource, payload)); return true; }
        catch (error) { $('scan-error').textContent = (error as Error).message; return false; }
        finally { this.pending = false; this.render(); }
    }

    private render() {
        if (!this.enabled || !this.preferences || !this.draft) return;
        $('filter-editor').hidden = this.researchOpen || !this.editorOpen;
        $('filter-toggle').parentElement!.hidden = this.researchOpen;
        $('research-status').hidden = !this.researchOpen;
        if (this.researchOpen) $('research-status').textContent = researchStatus(this.research!);
        $('filter-toggle').setAttribute('aria-expanded', String(this.editorOpen));
        const available = this.available(this.rows);
        const tabs = ['Discover', 'Focus', 'Excluded'].map(label => {
            const id = label.toLowerCase();
            return { id, label, count: available.filter(row => row.status === id && matchesTag(row, this.draft!, this.useAssignedTags())).length };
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
        const displayPriority = (tag: Tag) => tagRole(tag) === 'setup' ? 0 : ['earnings', 'extended', 'broken', 'under50'].includes(tagRole(tag)) ? 2 : 1;
        $('scan-tags').replaceChildren(...[...this.preferences.tags].sort((a,b) => displayPriority(a) - displayPriority(b)).map(tag => {
            const button = document.createElement('button'); button.dataset.tag = tag.id; button.textContent = tag.name;
            button.classList.toggle('active', tag.id === this.activeTag); button.disabled = this.pending; return button;
        }));
        this.sortControl.value = this.preferences.sort;
        this.sortControl.disabled = this.pending;
        const name = $('tag-name') as HTMLInputElement;
        if (name.value !== this.draft.name) name.value = this.draft.name;
        const role = $('tag-role') as HTMLSelectElement; role.value = tagRole(this.draft); role.disabled = this.pending;
        const appearance = this.draft.appearance!;
        for (const [id, value] of [['tag-icon', appearance.icon], ['tag-color', appearance.color], ['tag-background', appearance.background], ['tag-background-color', appearance.backgroundColor]])
            ($(id) as HTMLInputElement | HTMLSelectElement).value = value;
        ($('tag-background-color') as HTMLInputElement).disabled = this.pending || appearance.background === 'transparent';
        $('tag-preview').replaceChildren(tagLogo(this.draft));
        $('tag-unsaved').hidden = !this.dirty();
        ($('tag-save') as HTMLButtonElement).disabled = this.pending || !this.dirty();
        ($('tag-add') as HTMLButtonElement).disabled = this.pending || this.preferences.tags.length >= 10;
        $('tag-delete').hidden = !this.preferences.tags.some(tag => tag.id === this.draft!.id);
        $('tag-delete').textContent = this.deleting ? 'Confirm delete' : 'Delete Tag';
        $('tag-discard').hidden = !this.discard;
        $('filter-rules').querySelectorAll<HTMLInputElement | HTMLButtonElement>('input,button').forEach(node => { node.disabled = this.pending; });
        this.panel?.render(this.draft.filters, available);
        $('filter-count').textContent = String(Object.keys(this.draft.filters).length);
        for (const id of ['scan-date', 'tag-name', 'tag-cancel', 'tag-delete', 'clear-filters', 'tag-icon', 'tag-color', 'tag-background'])
            ($(id) as HTMLInputElement | HTMLButtonElement).disabled = this.pending;
    }
}
