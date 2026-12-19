import { attentionAppearance } from './attention.js';
import { adrText, adrTitle, stateAppearance, volumeBadge } from './intraday-state.js';
import { setWarning, warningButton } from './warnings.js';
export const EXT_LIST_MIN_WIDTH = 68;
export const INTRADAY_LIST_COLUMNS = [
    { field: 'state-adr', label: 'ADR', minWidth: 64 },
    { field: 'cum-vol', label: 'CumVol', minWidth: 62 },
    { field: 'local-vol', label: 'LocalVol', minWidth: 62 },
];
export function extendedPercentText(value) {
    if (value == null)
        return '';
    const magnitude = Math.abs(value).toFixed(2);
    return magnitude === '0.00' ? '' : `${value < 0 ? '-' : '+'}${magnitude}%`;
}
export function setListColumns(host, columns, priceEnd) {
    host.style.setProperty('--list-columns', columns.map(({ field, width }) => `[col-${field}] ${width}`).join(' '));
    if (priceEnd)
        host.style.setProperty('--price-end', `col-${priceEnd}`);
    else
        host.style.removeProperty('--price-end');
}
export function listMinimumWidth(grid, content = grid, extraWidth) {
    const viewport = content.parentElement;
    const { marginLeft, marginRight } = getComputedStyle(content);
    grid.style.width = 'min-content';
    const width = grid.getBoundingClientRect().width + (extraWidth?.() ?? 0);
    grid.style.removeProperty('width');
    return Math.ceil(width + parseFloat(marginLeft) + parseFloat(marginRight) + viewport.offsetWidth - viewport.clientWidth);
}
function listCell(field) {
    const cell = document.createElement('div');
    cell.dataset.field = field;
    cell.style.gridColumn = `col-${field}`;
    return cell;
}
export function listCells(row, columns, semantic = false) {
    if (semantic)
        row.setAttribute('role', 'row');
    const cells = {};
    for (const { field } of columns) {
        const cell = listCell(field);
        if (semantic)
            cell.setAttribute('role', 'cell');
        row.append(cell);
        cells[field] = cell;
    }
    return cells;
}
export function listHeader(row, columns, customize) {
    row.replaceChildren(...columns.map(column => {
        const cell = listCell(column.field);
        cell.textContent = column.label;
        customize(cell, column);
        return cell;
    }));
}
export function symbolRow(ticker, columns, priceEnd, semantic = false) {
    const row = document.createElement('div');
    row.className = 'list-grid-row symbol-row';
    row.tabIndex = -1;
    const cells = listCells(row, columns, semantic);
    const name = document.createElement('button');
    name.className = 'ticker';
    name.type = 'button';
    name.textContent = ticker;
    name.setAttribute('aria-label', `Select ${ticker}`);
    cells.symbol.append(name);
    if (priceEnd) {
        const priceEndIndex = columns.findIndex(column => column.field === priceEnd);
        for (const { field } of columns.slice(0, priceEndIndex))
            cells[field].classList.add('price-cell');
        warningButton(cells.symbol, ticker + ' quote warning');
        const surface = document.createElement('span');
        surface.className = 'price-surface';
        surface.setAttribute('aria-hidden', 'true');
        const wave = document.createElement('span');
        wave.className = 'price-wave';
        surface.append(wave);
        row.append(surface);
    }
    return { row, cells };
}
export function updateSymbolRow(row, symbol, active, state, attention, quoteWarning) {
    selectSymbolRow(row, active);
    stateAppearance(row, state);
    attentionAppearance(row, symbol, attention);
    setWarning(row.querySelector('.warning-icon'), quoteWarning);
    const adr = row.querySelector('[data-field="state-adr"]');
    if (adr) {
        adr.textContent = adrText(state);
        adr.title = adrTitle(state);
    }
    for (const [field, value] of [['cum-vol', state?.cum_vol], ['local-vol', state?.local_vol]]) {
        const cell = row.querySelector(`[data-field="${field}"]`);
        if (cell)
            volumeBadge(cell, value);
    }
}
export function selectSymbolRow(row, active) {
    row.classList.toggle('active', active);
    row.querySelector('.ticker').setAttribute('aria-pressed', String(active));
}
export function detailToggle(button, ticker, expanded, hasDetails) {
    button.type = 'button';
    button.className = 'symbol-disclosure list-chevron';
    button.hidden = !hasDetails;
    button.setAttribute('aria-label', `Toggle ${ticker} details`);
    button.setAttribute('aria-expanded', String(expanded));
}
export function detailLabel(label, kind) {
    label.className = 'holding-detail-label';
    for (const name of ['outgoing', 'node']) {
        const branch = document.createElement('span');
        branch.className = 'holding-detail-' + name;
        branch.setAttribute('aria-hidden', 'true');
        label.append(branch);
    }
    const value = document.createElement('span');
    value.dataset.part = 'kind';
    value.textContent = kind;
    label.append(value);
    return value;
}
export function adjacentSymbol(symbols, selected, direction) {
    const ordered = Array.from(symbols);
    const index = Math.max(0, Math.min(ordered.length - 1, ordered.indexOf(selected) + direction));
    return ordered[index];
}
export function revealSymbolRow(row, scroll = true) {
    row?.focus({ preventScroll: true });
    if (scroll)
        row?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
}
