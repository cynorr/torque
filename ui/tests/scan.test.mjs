import { chartSymbol, researchSections, researchStatus, rowId } from '../public/research.js';
import test from 'node:test';
import assert from 'node:assert/strict';
import { scanProgress, selectionRequest, extendedQuote, mdvText } from '../public/types.js';
import { collapseKey, growthValue, listColumns, listSections, sectionKey } from '../public/board.js';
import { ScanControls } from '../public/scan.js';
import { Watchlist } from '../public/list.js';
import { extendedPercentText } from '../public/symbol-row.js';

test('extended prices use the same server-selected latest quote as the chart', () => {
    const pre = { last_price: 11, timestamp: 100, trade_session: 'Pre' };
    const post = { last_price: 12, timestamp: 99, trade_session: 'Post' };
    const overnight = { last_price: 2.3, timestamp: 1792727736, trade_session: 'Overnight' };
    for (const latest of [pre, post, overnight]) assert.equal(extendedQuote({ latest }), latest);
    assert.equal(extendedQuote({ latest: { last_price: 10, trade_session: 'Intraday' } }), undefined);
    assert.equal(extendedQuote({ latest: null }), undefined);
});

test('Ext hides missing and rounded zero values and keeps signed two-place percentages', () => {
    for (const value of [null, 0, -0, 0.0049, -0.0049]) assert.equal(extendedPercentText(value), '');
    assert.equal(extendedPercentText(0.005), '+0.01%');
    assert.equal(extendedPercentText(-0.005), '-0.01%');
    assert.equal(extendedPercentText(1.2), '+1.20%');
});

test('Scan global search reuses add into Discover; explicit Focus section targets remain unchanged', async () => {
    const list = Object.create(Watchlist.prototype);
    list.input = { value: '', focus() {} };
    list.endDrag = () => {};
    let destination;
    list.changeSearch = (section, target) => { destination = [section, target]; };
    list.scan = { enabled: true };
    list.beginSearch();
    assert.deepEqual(destination, ['unclassified', 'discover']);
    list.beginSearch('surf', 'focus');
    assert.deepEqual(destination, ['surf', 'focus']);
    list.scan.enabled = false;
    list.beginSearch();
    assert.deepEqual(destination, ['unclassified', 'focus']);

    const calls = [];
    list.scan = { enabled: true, available: () => [], showList: async target => calls.push(['show', target]) };
    list.search = { list: 'discover', section: 'unclassified', candidate: { ticker: 'GLOBAL' } };
    list.query = () => 'GLOBAL';
    list.mutate = async payload => { calls.push(payload); return { board: [{ ticker: 'GLOBAL', symbol: 'GLOBAL.US' }] }; };
    list.endSearch = symbol => calls.push(['select', symbol]);
    await list.commitSearch();
    assert.deepEqual(calls, [
        { action: 'add', ticker: 'GLOBAL', list_name: 'discover', section: 'unclassified' },
        ['show', 'discover'], ['select', 'GLOBAL.US'],
    ]);
    calls.length = 0;
    list.scan.available = () => [{ ticker: 'GLOBAL', symbol: 'GLOBAL.US', status: 'discover', pinned: false }];
    await list.commitSearch();
    assert.deepEqual(calls, [
        { action: 'pin', ticker: 'GLOBAL', pinned: true }, ['show', 'discover'], ['select', 'GLOBAL.US'],
    ]);
});

test('scan progress hides Ready and shows only target-date preparation or errors', () => {
    const stage = { status: 'ready', target: '2026-10-02', updated_at: null, error: null };
    const state = { target_date: '2026-10-02', running: false, ready: true,
        daily: { ...stage }, splits: { ...stage }, bars: { ...stage, input_revision: 'old' },
        features: { ...stage, date: '2026-10-02', input_revision: 'old', updated_at: '2026-10-02T23:01:02+00:00' } };
    assert.equal(scanProgress(state).text, '');
    assert.equal(scanProgress(state).running, false);
    state.ready = false;
    state.features.date = '2026-10-01';
    assert.equal(scanProgress(state).text, 'Scan not ready · 2026-10-02');
    state.running = true;
    state.daily.status = 'running';
    assert.equal(scanProgress(state).text, 'Downloading daily · 2026-10-02');
    assert.equal(scanProgress(state).running, true);
    state.running = false;
    state.daily.status = 'error';
    state.daily.error = 'daily: Massive HTTP 503';
    assert.equal(scanProgress(state).warning, 'Daily download failed');
    assert.equal(scanProgress(state).running, false);
    assert.equal(scanProgress(state).text, '');
    state.daily.status = 'ready';
    state.daily.error = null;
    state.error = 'Pipeline status could not be saved';
    assert.equal(scanProgress(state).warning, 'Pipeline status could not be saved');
});

test('setup sections preserve Tag order; renamed negative and helper labels remain outside setup sections', () => {
    const tags = [
        { id: 'first', name: 'Surf-20', role: 'setup' },
        { id: 'negative', name: 'Too far', role: 'extended' },
        { id: 'under', name: 'Below long MA', role: 'under50' },
        { id: 'helper', name: 'Higher lows', role: 'label' },
        { id: 'second', name: 'Bounce-10', role: 'setup' },
    ];
    assert.deepEqual(listSections(true, 'focus', tags).map(section => section.id), ['first','second','unclassified']);
    const excluded = listSections(true, 'excluded', tags);
    assert.deepEqual(excluded.map(section => section.id), ['earnings','broken','extended','under50','hidden']);
    assert.equal(excluded[0].name, 'In 14 Days');
    assert.equal(excluded[3].name, 'Under-50');
    assert.deepEqual(listSections(false, 'discover', tags).map(section => section.list), ['focus','focus','focus']);
    assert.equal(sectionKey({ status: 'focus', section: 'second', tags: ['first','second'] }), 'focus:second');
});

test('the Tag track is shared by both modes and MDV20 uses rounded compact amounts', () => {
    const tagColumn = columns => columns.find(column => column.field === 'tags');
    const monitor = tagColumn(listColumns(false, false));
    assert.equal(monitor.label, '');
    assert.deepEqual(tagColumn(listColumns(false, true, true)), monitor);
    assert.deepEqual(tagColumn(listColumns(true, true, true)), monitor);
    assert.equal(mdvText(15_600_000), '16M');
    assert.equal(mdvText(999_950), '1M');
    assert.equal(mdvText(null), '—');
});


test('Scan and Monitor fold independently; selection retains Holdings identity', () => {
    const folded = new Set([collapseKey(false, 'focus:surf')]);
    assert.equal(folded.has(collapseKey(true, 'focus:surf')), false);
    const selection = selectionRequest('XYZ.US', '5m', 2, 'monitor', 'holdings');
    assert.equal(selection.symbol, 'XYZ.US');
    assert.equal(selection.source, 'holdings');
    assert.equal(selection.request_id, 2);
});

test('Growth formats the raw return percentage without changing its meaning at the multiple threshold', () => {
    assert.equal(growthValue(0), '0%');
    assert.equal(growthValue(12), '12%');
    assert.equal(growthValue(12.34), '12.3%');
    assert.equal(growthValue(99.9), '99.9%');
    assert.equal(growthValue(100), '2.0x');
    assert.equal(growthValue(130), '2.3x');
    assert.equal(growthValue(234), '3.3x');
    for (const value of [null, undefined, NaN, Infinity, -Infinity, '130']) assert.equal(growthValue(value), '—');
});

test('Research keeps per-source rows on one chart and respects the original Scan preference', () => {
    const scan = Object.create(ScanControls.prototype);
    const rows = ['GPT', 'Gemini'].map(source => ({ symbol: 'A.US', ticker: 'A', source, status: 'research', section: source }));
    rows.push({ ...rows[0], symbol: 'B.US', ticker: 'B', reason: 'extended', section: 'GPT-excluded' });
    Object.assign(scan, { enabled: true, researchOpen: true, research: { rows }, holdingSymbols: new Set(),
        preferences: { activeList: 'discover', sort: 'rfl1m', tags: [] } });
    const board = [{ symbol: 'X.US', status: 'discover', close: 100 }];
    assert.equal(scan.activeList, 'research');
    assert.deepEqual(scan.visible(board), rows);
    assert.deepEqual(researchSections(rows).map(s => s.group.name), ['From GPT', 'From Gemini', 'From GPT · Excluded']);
    assert.equal(new Set(rows.map(rowId)).size, 3);
    assert.deepEqual(rows.map(t => chartSymbol(rowId(t))), ['A.US', 'A.US', 'B.US']);
    scan.researchOpen = false;
    assert.equal(scan.activeList, 'discover');
    assert.deepEqual(scan.visible(board), board);
});

test('Research distinguishes absent, partial, masked, empty and retrospective publications', () => {
    const data = { reports: [], target_session: '2026-12-22', version: 'current', errors: 0 };
    assert.match(researchStatus(data), /Not published/);
    const report = { source: 'GPT', published_at: '2026-12-22T08:36:00-05:00', assessed: 4, selected: 6, visible: 0 };
    data.reports.push(report);
    assert.match(researchStatus(data), /08:36 ET · Partial 4\/6 · No recommendations/);
    Object.assign(report, { hidden: 1, holdings: 2, historical_only: true, complete: true });
    assert.match(researchStatus(data), /Historical only · 1 hidden · 2 held/);
    assert.doesNotMatch(researchStatus(data), /No recommendations/);
});
