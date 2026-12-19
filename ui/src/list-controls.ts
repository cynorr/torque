import { countBadge } from './board.js';
import { adjacentSymbol, revealSymbolRow } from './symbol-row.js';
import { $ } from './types.js';

export function listNavigation<T extends string>(label: string, tabs: { id: T; label: string; count: number }[], active: T,
        select: (id: T) => void, refresh: () => void,
        options: { pending: boolean; running: boolean; title: string; date: boolean; syncDate?: string }) {
    $('scan-navigation').hidden = false;
    const host = $('scan-lists');
    host.setAttribute('aria-label', label);
    const old = new Map(Array.from(host.querySelectorAll<HTMLButtonElement>('[data-list]')).map(button => [button.dataset.list, button]));
    const buttons = tabs.map(tab => {
        const button = old.get(tab.id) ?? document.createElement('button');
        button.type = 'button';
        button.dataset.list = tab.id;
        button.replaceChildren(tab.label, countBadge(tab.count));
        button.classList.toggle('active', tab.id === active);
        button.setAttribute('aria-pressed', String(tab.id === active));
        button.disabled = options.pending;
        button.onclick = () => select(tab.id);
        return button;
    });
    if (buttons.some((button, index) => host.children[index] !== button) || host.children.length !== buttons.length)
        host.replaceChildren(...buttons);
    const button = $('scan-refresh') as HTMLButtonElement;
    button.onclick = refresh;
    button.disabled = options.pending || options.running;
    button.title = options.title;
    $('scan-date').parentElement!.hidden = !options.date;
    const sync = $('review-sync-date') as HTMLTimeElement;
    sync.hidden = options.date || !options.syncDate;
    sync.dateTime = sync.textContent = options.syncDate ?? '';
}

export function listSection(key: string, name: string, count: number | undefined, collapsed: boolean, first: string) {
    const section = document.createElement('section');
    section.dataset.section = key;
    section.dataset.firstSymbol = first;
    const heading = document.createElement('div');
    heading.className = 'group';
    const toggle = document.createElement('button');
    toggle.type = 'button';
    toggle.className = 'section-toggle';
    toggle.dataset.toggle = key;
    toggle.setAttribute('aria-expanded', String(!collapsed));
    const arrow = document.createElement('span');
    arrow.className = 'list-chevron';
    arrow.setAttribute('aria-hidden', 'true');
    toggle.append(arrow, name);
    if (count !== undefined) toggle.append(countBadge(count));
    heading.append(toggle);
    section.append(heading);
    return { section, heading };
}

type ListTarget = { symbol?: string; section?: string };
const listKeys = ['ArrowDown', 'ArrowUp', 'PageDown', 'PageUp'] as const;

function listTargets(rows: Map<string, HTMLElement>, selected: string): Record<typeof listKeys[number], ListTarget> {
    const groups = Array.from($('symbols').querySelectorAll<HTMLElement>('[data-section][data-first-symbol]'));
    const current = rows.get(selected)?.closest<HTMLElement>('[data-section]');
    const index = current ? groups.indexOf(current) : -1;
    function groupTarget(direction: number) {
        const group = groups[index < 0 ? 0 : index + direction];
        return { symbol: group?.dataset.firstSymbol, section: group?.querySelector<HTMLElement>('[data-toggle]')?.dataset.toggle };
    }
    return { ArrowDown: { symbol: adjacentSymbol(rows.keys(), selected, 1) },
        ArrowUp: { symbol: adjacentSymbol(rows.keys(), selected, -1) }, PageDown: groupTarget(1), PageUp: groupTarget(-1) };
}

export function nearbyListSymbols(rows: Map<string, HTMLElement>, selected: string) {
    return Object.values(listTargets(rows, selected)).flatMap(({ symbol }) => symbol && symbol !== selected ? [symbol] : []);
}

export function beginKeyboardNavigation() {
    $('workspace').classList.add('keyboard-row-nav');
}

export function navigateList(event: KeyboardEvent, rows: Map<string, HTMLElement>, selected: string,
        select: (symbol: string, section?: string) => void) {
    const key = listKeys.find(value => value === event.key);
    if (!key || event.metaKey || event.shiftKey) return;
    event.preventDefault();
    const target = listTargets(rows, selected)[key];
    if (target.symbol && target.symbol !== selected) {
        beginKeyboardNavigation();
        select(target.symbol, target.section);
        revealSymbolRow(rows.get(target.symbol));
    }
}

export type Candidate = { ticker: string; name: string };

export function searchCandidate(candidate: Candidate, disabled: boolean) {
    const result = document.createElement('button');
    result.className = 'search-result';
    result.dataset.candidate = candidate.ticker;
    result.disabled = disabled;
    const name = document.createElement('strong');
    name.textContent = candidate.ticker;
    const action = document.createElement('span');
    action.textContent = 'Add';
    const company = document.createElement('span');
    company.className = 'security-name';
    company.textContent = candidate.name;
    result.append(name, action, company);
    return result;
}
