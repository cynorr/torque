import type { Ticker } from './types.js';
import type { Tag } from './tags.js';
import { EXT_LIST_MIN_WIDTH, INTRADAY_LIST_COLUMNS, type ListColumn } from './symbol-row.js';

export type ListSection = { list: string; id: string; name: string; key: string; pinned?: boolean; inPlay?: boolean; temporary?: boolean };
export function listColumns(scan: boolean, regular: boolean, intraday = false): ListColumn[] {
    const symbol = { field: 'symbol', label: 'Symbol', width: 'minmax(84px,1.1fr)' };
    const price = { field: 'price', label: scan ? 'Price' : 'Last', width: 'minmax(62px,.7fr)' };
    const tags = { field: 'tags', label: scan ? 'Setup' : '', width: scan ? 'minmax(132px,1.5fr)' : 'minmax(80px,.45fr)' };
    const actions = { field: 'actions', label: '', width: '98px' };
    const state = intraday ? INTRADAY_LIST_COLUMNS.map(({ field, label, minWidth }) => ({ field, label, width: `${minWidth}px` })) : [];
    if (scan) return [symbol, price, { field: 'adr', label: 'ADR20', width: 'minmax(64px,.7fr)' },
        { field: 'mdv', label: 'MDV20', width: 'minmax(68px,.8fr)' },
        { field: 'growth', label: 'Base / 1M / 3M / 6M', width: 'minmax(202px,2fr)' }, ...state, tags, actions];
    return [symbol, price, { field: 'change', label: 'Chg%', width: 'minmax(64px,.7fr)' },
        regular ? { field: 'spread', label: 'Spread', width: '68px' } :
            { field: 'ext', label: 'Ext', width: `minmax(${EXT_LIST_MIN_WIDTH}px,.8fr)` }, ...state, tags, actions];
}
export const rowTags = (row: Ticker) => row.tags ?? [];
export const potentialTags = (tags: Tag[]) => tags.filter(tag => tag.role === 'setup');
export const collapseKey = (scan: boolean, key: string) => `${scan ? 'scan' : 'monitor'}:${key}`;
export const sectionKey = (row: Ticker) => `${row.status}:${row.section ?? 'unclassified'}`;
export function listSections(scan: boolean, list: string, tags: Tag[]): ListSection[] {
    const sections = (name: string) => potentialTags(tags).map(tag => ({ list: name, id: tag.id, name: tag.name, key: `${name}:${tag.id}` }))
        .concat({ list: name, id: 'unclassified', name: 'Unclassified', key: `${name}:unclassified` });
    if (!scan) return sections('focus');
    if (list === 'focus') return sections(list);
    if (list === 'excluded') return ['earnings', 'hidden'].map(id => ({ list, id,
        name: id === 'earnings' ? 'In 14 Days' : 'Hidden', key: list + ':' + id }));
    return ['Setups', 'Momentum', 'Stocks', 'ETF', 'Other trends', 'Waiting', 'Unknown', 'No Setup', 'Unclassified'].map(name => {
        const id = name.toLowerCase().replace(' ', '-');
        return { list, id, name, key: list + ':' + id };
    });
}

export const horizons = ['21', '63', '126'];
export function growthValue(value: unknown) {
    if (typeof value !== 'number' || !Number.isFinite(value)) return '';
    return value.toFixed(Math.abs(value) >= 100 ? 0 : 1).replace(/\.0$/, '') + '%';
}

export const growthFields = ['base', ...horizons];
export const growthLabels = ['Base', '1M', '3M', '6M'];

export function growthTitle(row: Ticker) {
    const item = row.triage;
    const base = item?.base == null ? '' : 'Base ' + growthValue(item.base) + ' · Mean of ' + item.periods + '/3 periods';
    const periods = horizons.map((n, i) => {
        const net = growthValue(row.returns?.[n]), market = item?.ranks?.[n], peer = item?.peers?.[n];
        const period = growthLabels[i + 1];
        const rfl = growthValue(row['rfl' + period.toLowerCase()]);
        const values = [net && 'Return ' + net, market && 'Market ' + market.join(' / '),
            peer && 'Peer ' + peer.join(' / '), rfl && 'RFL ' + rfl];
        return values.some(Boolean) ? [period, ...values].filter(Boolean).join(' · ') : '';
    });
    return [base, ...periods].filter(Boolean).join('\n');
}

export function scanSetup(row: Ticker) {
    const item = row.triage;
    if (!item) return;
    const high = item.high_context;
    const risk = [item.ll && 'LL', item.undercut && 'Undercut'].filter(Boolean).join(' · ');
    const flags = [risk, item.periods === 2 && '2/3', item.hl && 'HL', item.recent && '52W High'].filter(Boolean);
    const detail = [item.run != null && 'Run ' + growthValue(item.run), item.depth != null && 'Depth ' + growthValue(item.depth),
        item.age != null && item.age + 'd since peak', item.width3 != null && '3d range ' + item.width3.toFixed(2) + ' ATR',
        item.width5 != null && '5d range ' + item.width5.toFixed(2) + ' ATR',
        item.contraction != null && (item.contraction ? '5d median TR contracting' : '5d median TR not contracting'),
        item.leader && 'Market leader', ...flags];
    const paths = Object.values(item.paths).map(p => [p.name, p.matched && 'In range',
        ...Object.entries(p.levels).map(([key, price]) => key + ' ' + price.toFixed(2)), ...p.reasons].filter(Boolean).join(' · '));
    const nearby = item.nearby?.map(p => [p.source, p.price.toFixed(2), p.side, p.distance.toFixed(2) + ' ATR'].join(' · ')) ?? [];
    const pivots = item.pivots?.map(p => 'Low ' + p.day + ' · ' + p.price.toFixed(2) + ' · Confirmed ' + p.confirmed);
    const momentum = item.review === 'momentum';
    const periods = item.momentum_windows?.map(n => growthLabels[growthFields.indexOf(n)]).join(' / ');
    const fund = item.underlying && item.multiple != null ? item.multiple + '× ' + item.underlying : 'ETF';
    const name = row.etf ? fund : momentum ? 'Momentum' : item.name;
    const reason = item.cleared ? 'High cleared' : item.reasons[0];
    const off = high && growthValue(high.drawdown) + (high.sessions < 252 ? ' off*' : ' off');
    const hint = [...flags, reason || off].filter(Boolean).join(' · ');
    const title = [name, name !== item.name && item.name, ...item.reasons,
        periods && 'Positive peer top 10% · ' + periods, item.cleared && 'Closed above high · ' + item.cleared,
        high && [high.sessions < 252 ? 'Limited History' : '52W', high.day, high.price.toFixed(2),
            growthValue(high.drawdown) + ' below high'].join(' · '),
        detail.filter(Boolean).join(' · '), ...paths,
        !pivots ? 'Swing lows unavailable' : pivots.length < 2 ? 'Fewer than two confirmed lows' : '',
        ...(pivots ?? []), item.undercut && 'Low undercut · ' + item.undercut,
        ...nearby, ...(item.missing?.map(m => m + ' unavailable') ?? [])].filter(Boolean).join('\n');
    return { name, title, risk, hint };
}

export function countBadge(count: number) {
    const badge = document.createElement('span'); badge.className = 'count-badge'; badge.textContent = String(count);
    return badge;
}
