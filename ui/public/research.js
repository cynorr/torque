import { detailToggle } from './symbol-row.js';
import { listSections } from './board.js';
export const isResearch = (row) => row.status === 'research';
// Section identity is for list navigation only. Chart selection always uses the real symbol.
export const rowId = (row) => isResearch(row) ? row.source + ':' + row.symbol : row.symbol;
export const chartSymbol = (id) => id.slice(id.indexOf(':') + 1);
const stamp = (value) => value.slice(0, 16).replace('T', ' ') + ' ET';
export function researchSections(rows) {
    const groups = new Map();
    for (const item of rows) {
        if (!isResearch(item))
            continue;
        const id = item.section;
        const name = 'From ' + item.source + (item.reason ? ' · Excluded' : '');
        if (!groups.has(id))
            groups.set(id, { group: { list: 'research', id, name, key: 'research:' + id }, items: [] });
        groups.get(id).items.push(item);
    }
    return [...groups.values()];
}
export function researchStatus(data) {
    const parts = ['Target ' + (data.target_session ?? '—')];
    if (!data.version)
        parts.push('Read only');
    if (!data.reports.length && !data.errors)
        parts.push('Not published');
    if (data.errors)
        parts.push('Report unavailable');
    for (const report of data.reports) {
        const notes = [report.source, stamp(report.published_at)];
        if (report.historical_only)
            notes.push('Historical only');
        if (!report.complete)
            notes.push('Partial ' + report.assessed + '/' + report.selected);
        if (report.hidden)
            notes.push(report.hidden + ' hidden');
        if (report.holdings)
            notes.push(report.holdings + ' held');
        if (report.conflicts)
            notes.push(report.conflicts + ' excluded');
        if (!report.visible && !report.holdings && !report.hidden)
            notes.push('No recommendations');
        parts.push(notes.join(' · '));
    }
    return parts.join('　');
}
export function researchCells(cells, row, expanded) {
    const toggle = document.createElement('button');
    detailToggle(toggle, row.ticker, expanded, true);
    cells.symbol.prepend(toggle);
    cells.symbol.classList.add('scan-symbol');
    cells.growth.classList.add('research-setup');
    cells.growth.title = row.plans.map(p => p.setup).join(' · ');
    cells.growth.textContent = row.plans[0].setup + (row.plans.length > 1 ? ' +' + (row.plans.length - 1) : '');
    cells.tags.classList.add('research-origin');
    const reason = row.reason && listSections(true, 'excluded', []).find(g => g.id === row.reason)?.name;
    cells.tags.textContent = reason || (row.membership === 'focus' ? 'In Focus' : row.membership === 'discover' ? 'Discover' : '—');
    cells.actions.classList.add('row-actions');
    if (!row.can_add && !row.reason)
        return;
    const button = document.createElement('button');
    button.dataset.researchAction = row.reason ? 'excluded' : 'focus';
    button.className = row.reason ? 'research-excluded' : 'focus-ticker icon-button';
    button.textContent = row.reason ? 'Excluded ↗' : '→';
    button.title = row.reason ? 'Show ' + row.ticker + ' in Excluded' : 'Add ' + row.ticker + ' to Focus';
    button.setAttribute('aria-label', button.title);
    cells.actions.append(button);
}
export function researchDetails(item, report) {
    const details = document.createElement('div');
    details.className = 'research-details';
    for (const plan of item.plans) {
        const article = document.createElement('article');
        const title = document.createElement('strong');
        title.textContent = plan.setup;
        article.append(title);
        for (const [label, value] of [
            ['Why now', plan.why_now], ['Thesis', plan.thesis], ['Risk', plan.counterargument],
            ['Cancel at open', plan.cancel], ['Confirm', plan.confirm], ['Invalidate', plan.invalid],
        ]) {
            const line = document.createElement('div');
            const caption = document.createElement('span');
            caption.textContent = label;
            line.append(caption, value);
            article.append(line);
        }
        const note = document.createElement('small');
        note.textContent = 'Regular · 5m · consecutive closed bars, invalidation first · Expires ' + stamp(plan.expires_at);
        article.append(note);
        details.append(article);
    }
    const source = document.createElement('small');
    source.textContent = report.source + ' · Data through ' + stamp(report.as_of) + ' · ' + report.run_id;
    source.title = 'Snapshot ' + report.snapshot_id;
    details.append(source);
    return details;
}
