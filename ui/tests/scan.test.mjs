import { chartSymbol, researchSections, researchStatus, rowId } from '../public/research.js';
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { matchesFilters, sliderValues } from '../public/filters.js';
import { withSavedTag, tagChanged, tagRole } from '../public/tags.js';
import { scanProgress, selectionRequest, extendedQuote, mdvText } from '../public/types.js';
import { collapseKey, growthValue, listColumns, listSections, sectionKey } from '../public/board.js';
import { matchesTag, ScanControls } from '../public/scan.js';
import { Watchlist } from '../public/list.js';
import { extendedPercentText } from '../public/symbol-row.js';
import { tagAppearance } from '../public/tag-appearance.js';
const catalog = JSON.parse(readFileSync(new URL('../src/filter-catalog.json', import.meta.url)));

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

test('all 36 conditions have unique fields and numeric slider stops', () => {
    assert.equal(catalog.length, 36);
    assert.equal(new Set(catalog.map(field => field.key)).size, 36);
    for (const field of catalog.filter(field => field.type === 'number')) {
        const values = sliderValues(field, [], {});
        assert.ok(values.length > 1 && values.includes(field.default));
        assert.deepEqual(values, [...values].sort((a, b) => a - b));
    }
});

test('signed numeric boundaries are inclusive, conjunctive and reject active missing/nonfinite values', () => {
    const filters = { extended_k: { min: -1, max: 0 }, below_days: { max: 3 } };
    assert.ok(matchesFilters({ extended_k: -1, below_days: 3 }, filters));
    assert.ok(matchesFilters({ extended_k: 0, below_days: 0 }, filters));
    assert.equal(matchesFilters({ extended_k: 0, below_days: 4 }, filters), false);
    assert.equal(matchesFilters({ extended_k: null, below_days: 0 }, filters), false);
    assert.ok(matchesFilters({}, { extended_k: {} }));
    assert.equal(matchesFilters({ extended_k: Infinity }, { extended_k: { min: 0 } }), false);
    assert.equal(matchesFilters({ extended_k: 10 }, { extended_k: { min: 5, max: 10, maxExclusive: true } }), false);
});

test('MA classification options are OR within a field and AND with numeric conditions', () => {
    const filters = { ma_arrangement: { values: ['ema10_lead', 'ema20_lead'] }, below_days: { max: 2 } };
    assert.ok(matchesFilters({ ma_arrangement: 'ema10_lead', below_days: 2 }, filters));
    assert.ok(matchesFilters({ ma_arrangement: 'ema20_lead', below_days: 1 }, filters));
    assert.equal(matchesFilters({ ma_arrangement: 'ema20_lead', below_days: 3 }, filters), false);
    assert.equal(matchesFilters({ ma_arrangement: 'under50', below_days: 0 }, filters), false);
    assert.ok(matchesFilters({ ma_arrangement: 'missing' }, { ma_arrangement: { values: ['missing'] } }));
});

test('sliders cover outliers and preserve saved fractional thresholds in display units', () => {
    const distance = catalog.find(field => field.key === 'extended_k');
    assert.ok(sliderValues(distance, [{ extended_k: -21.5 }], {}).includes(-22));
    assert.ok(sliderValues(distance, [], { min: 12.345678 }).includes(12.345678));
});

test('draft edits leave saved filters intact until explicit save, and cancellation restores them', () => {
    const saved = { id: 'surf', name: 'Surf', filters: { below_days: { max: 2 } } };
    const draft = structuredClone(saved);
    draft.filters.below_days.max = 1;
    assert.ok(tagChanged(saved, draft));
    const result = withSavedTag([saved], draft);
    assert.equal(result[0].filters.below_days.max, 1);
    assert.equal(saved.filters.below_days.max, 2);
    assert.equal(tagChanged(saved, structuredClone(saved)), false);
});

test('new Tags have independent filters, unique names and no fixed count limit', () => {
    const tags = [{ id: 'surf', name: 'Surf-10', filters: { below_days: { min: 2 } } }];
    const result = withSavedTag(tags, { id: 'new', name: ' Bounce ', filters: tags[0].filters });
    assert.equal(result[1].name, 'Bounce');
    result[1].filters.below_days.min = 5;
    assert.equal(tags[0].filters.below_days.min, 2);
    assert.throws(() => withSavedTag(result, { id: 'other', name: 'bounce', filters: {} }));
    const ten = Array.from({ length: 10 }, (_, i) => ({ id: String(i), name: String(i), filters: {} }));
    assert.equal(withSavedTag(ten, { id: 'new', name: 'New', filters: {} }).length, 11);
});


test('setup sections preserve Tag order; renamed negative and helper labels remain outside setup sections', () => {
    const tags = [
        { id: 'first', name: 'Surf-20', role: 'setup', filters: {} },
        { id: 'negative', name: 'Too far', role: 'extended', filters: {} },
        { id: 'under', name: 'Below long MA', role: 'under50', filters: {} },
        { id: 'helper', name: 'Higher lows', role: 'label', filters: {} },
        { id: 'second', name: 'Bounce-10', role: 'setup', filters: {} },
    ];
    assert.deepEqual(listSections(true, 'focus', tags).map(section => section.id), ['first','second','unclassified']);
    const excluded = listSections(true, 'excluded', tags);
    assert.deepEqual(excluded.map(section => section.id), ['earnings','broken','extended','under50','hidden']);
    assert.equal(excluded[0].name, 'In 14 Days');
    assert.equal(excluded[3].name, 'Under-50');
    assert.deepEqual(listSections(false, 'discover', tags).map(section => section.list), ['focus','focus','focus']);
    assert.equal(sectionKey({ status: 'focus', section: 'second', tags: ['first','second'] }), 'focus:second');
    assert.equal(tagRole(tags[1]), 'extended');
    assert.equal(tagRole(tags[2]), 'under50');
    assert.equal(tagRole({ id: 'under', name: 'Under-50', filters: {} }), 'under50');
    assert.equal(tagRole({ id: 'under', name: 'Under-50', role: 'label', filters: {} }), 'label');
});

test('saved Tag filtering uses computed matches; draft preview requires the edited conditions', () => {
    const tag = { id: 'surf', name: 'Surf', filters: { below_days: { max: 1 } } };
    const row = { tags: ['surf'] };
    assert.ok(matchesTag(row, tag));
    assert.equal(matchesTag(row, tag, false), false);
    assert.ok(matchesTag({ below_days: 1 }, tag, false));
    assert.equal(matchesTag({ tags: ['other'], below_days: null }, tag), false);
    assert.ok(tagChanged(tag, { ...tag, role: 'label' }));
});

test('appearance edits save independently, survive renaming, and preserve computed filter members', () => {
    const saved = { id: 'surf', name: 'Surf-20', filters: { below_days: { max: 1 } } };
    saved.appearance = tagAppearance(saved);
    assert.equal(saved.appearance.icon, 'surf');
    assert.equal(saved.appearance.color, '#e4b400');
    const draft = structuredClone(saved);
    draft.appearance.color = '#123456';
    draft.appearance.background = 'transparent';
    assert.ok(tagChanged(saved, draft));
    const result = withSavedTag([saved], { ...draft, name: 'My setup' })[0];
    assert.deepEqual(result.appearance, draft.appearance);
    assert.equal(tagAppearance(result).icon, 'surf');
    assert.equal(saved.appearance.color, '#e4b400');
    const controls = Object.create(ScanControls.prototype);
    controls.enabled = true;
    controls.activeTag = saved.id;
    controls.holdingSymbols = new Set();
    controls.preferences = { activeList: 'focus', sort: 'default', tags: [saved] };
    controls.draft = draft;
    const row = { status: 'focus', tags: ['surf'] };
    assert.deepEqual(controls.visible([row]), [row]);
    draft.filters.below_days.max = 2;
    assert.deepEqual(controls.visible([row]), []);
});

test('Scan selection and an open draft end when switching modes', () => {
    const controls = Object.create(ScanControls.prototype);
    controls.render = () => {};
    controls.session = 0;
    const date = { options: [], value: '' };
    const filter = {}, navigation = {};
    const nodes = { 'scan-controls': filter, 'scan-navigation': navigation, 'scan-date': date };
    const data = { board: [{ symbol: 'VISIBLE.US', status: 'focus', adr20: 5 }], dates: [],
        preferences: { activeList: 'focus', sort: 'default', tags: [{ id: 'tag', name: 'Tag', filters: { adr20: { min: 10 } } }] } };
    globalThis.document = { getElementById: id => nodes[id] };
    try {
        controls.update({ ...data, app_mode: 'scan' });
        controls.activeTag = 'tag'; controls.resetDraft();
        controls.draft.filters.adr20.min = 11;
        controls.editorOpen = true;
        assert.deepEqual(controls.visible(data.board), []);
        controls.update({ ...data, app_mode: 'monitor' });
        assert.equal(filter.hidden, true);
        assert.equal(navigation.hidden, true);
        assert.deepEqual(controls.visible(data.board), data.board);
        controls.update({ ...data, app_mode: 'scan' });
        assert.equal(controls.activeTag, null);
        assert.equal(controls.editorOpen, false);
        assert.deepEqual(controls.draft.filters, {});
        assert.equal(controls.preferences.tags.length, 1);
        assert.deepEqual(controls.visible(data.board), data.board);
    } finally { delete globalThis.document; }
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
        draft: { filters: { close: { min: 99 } } }, preferences: { activeList: 'discover', sort: 'rfl1m', tags: [] } });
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
