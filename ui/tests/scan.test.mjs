import { chartSymbol, researchSections, researchStatus, rowId } from '../public/research.js';
import test from 'node:test';
import assert from 'node:assert/strict';
import { scanProgress, selectionRequest, extendedQuote, mdvText } from '../public/types.js';
import { collapseKey, growthTitle, growthValue, listColumns, listSections, scanSetup, sectionKey } from '../public/board.js';
import { listCount, ScanControls } from '../public/scan.js';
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
    list.editable = true;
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
    assert.deepEqual(excluded.map(section => section.id), ['earnings','hidden']);
    assert.equal(excluded[0].name, 'In 14 Days');
    assert.deepEqual(listSections(true, 'discover', tags).map(s => s.id),
        ['setups','momentum','stocks','etf','other-trends','waiting','unknown','no-setup','unclassified']);
    assert.deepEqual(listSections(false, 'discover', tags).map(section => section.list), ['focus','focus','focus']);
    assert.equal(sectionKey({ status: 'focus', section: 'second', tags: ['first','second'] }), 'focus:second');
});

test('the Tag track is shared by both modes and MDV20 uses rounded compact amounts', () => {
    const tagColumn = columns => columns.find(column => column.field === 'tags');
    const monitor = tagColumn(listColumns(false, false));
    assert.equal(monitor.label, '');
    assert.deepEqual(tagColumn(listColumns(false, true, true)), monitor);
    assert.equal(tagColumn(listColumns(true, true, true)).label, 'Setup');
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

test('Scan uses net returns, showing the ranking denominator and separate RFL in details', () => {
    assert.equal(growthValue(0), '0%');
    assert.equal(growthValue(-12.34), '-12.3%');
    assert.equal(growthValue(130), '130%');
    for (const value of [null, undefined, NaN, Infinity, -Infinity, '130']) assert.equal(growthValue(value), '');
    assert.equal(growthTitle({ returns: { 21: -12 }, rfl1m: 37, triage: { base: 10, periods: 2, ranks: {21:[7,500]}, peers: {21:[3,80]} } }),
        'Base 10% · Mean of 2/3 periods\n1M · Return -12% · Market 7 / 500 · Peer 3 / 80 · RFL 37%');
});

test('Discover counts available active members once and keeps the backend order after pins', () => {
    const scan = Object.create(ScanControls.prototype);
    Object.assign(scan, { enabled: true, holdingSymbols: new Set(['HELD']), preferences: { activeList: 'discover' } });
    const rows = ['B','A','ETF','LATE','HELD','PIN'].map((symbol, i) =>
        ({ symbol, status:'discover', order_index:i, rfl1m_rank:10-i, candidate: !['LATE','PIN'].includes(symbol),
            pinned:symbol==='PIN', pin_index:0 }));
    const visible = scan.visible(rows.reverse());
    assert.deepEqual(visible.map(x => x.symbol), ['PIN','B','A','ETF','LATE']);
    assert.equal(listCount(visible, 'discover'), 3);
    assert.equal(listCount([{status:'focus',candidate:false}], 'focus'), 1);
});

test('Research keeps per-source rows on one chart and respects the original Scan preference', () => {
    const scan = Object.create(ScanControls.prototype);
    const rows = ['GPT', 'Gemini'].map(source => ({ symbol: 'A.US', ticker: 'A', source, status: 'research', section: source }));
    rows.push({ ...rows[0], symbol: 'B.US', ticker: 'B', reason: 'extended', section: 'GPT-excluded' });
    Object.assign(scan, { enabled: true, researchOpen: true, research: { rows }, holdingSymbols: new Set(),
        preferences: { activeList: 'discover', tags: [] } });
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

test('Scan shows a shared setup, exposes rank and range, and prioritizes low warnings', () => {
    const triage = { name: 'Breakout + Pullback', tier: 'setups', run: 35, depth: 28, periods: 3, contraction:false,
        high_context: { day:'2026-12-03', price:102, drawdown:4.5, sessions:252 },
        reasons: [], paths: {
            B:{ name:'Breakout',matched:true,reasons:[],levels:{High:102} },
            P:{ name:'Pullback',matched:true,reasons:[],levels:{EMA10:99} },
        }, nearby:[{source:'Peak AVWAP',side:'above',price:100,distance:0.25}] };
    const setup = scanSetup({ triage });
    assert.equal(setup.name, 'Breakout + Pullback');
    assert.equal(setup.hint, '4.5% off');
    const hl = scanSetup({triage:{...triage,hl:true, recent:true, periods:2,
        pivots:[{day:'2026-12-05', price:99, confirmed:'2026-12-07'}]}});
    assert.equal(hl.hint, '2/3 · HL · 52W High · 4.5% off');
    assert.match(hl.title,/Low 2026-12-05 .*Confirmed 2026-12-07/);
    const watch = scanSetup({triage:{...triage, review:'momentum', momentum_windows:['63'], paths:{},
        name:'Waiting', cleared:'2026-12-21', reasons:['High cleared']}});
    assert.equal(watch.name, 'Momentum');
    assert.match(watch.title, /Positive peer top 10% · 3M/);
    assert.equal(watch.hint, 'High cleared');
    assert.equal(scanSetup({etf:true,triage:{...triage,underlying:'ABC',multiple:2}}).name, '2× ABC');
    assert.match(setup.title, /High 102.00.*\nPullback.*EMA10 99.00/);
    assert.match(setup.title, /Peak AVWAP.*above/);
    assert.match(setup.title, /5d median TR not contracting/);
    assert.equal(scanSetup({triage:{...triage,ll:true,undercut:'2026-12-28'}}).hint,'LL · Undercut · 4.5% off');
    assert.equal(scanSetup({}), undefined);
});

test('Discover projections share one Base order, with separate pins, manual order and temporary filters', () => {
    const scan = Object.assign(Object.create(ScanControls.prototype), { enabled:true, preferences:{ activeList:'discover' },
        holdingSymbols:new Set(['HELD']), view:'setups', sort:'base' });
    const list = Object.assign(Object.create(Watchlist.prototype), {scan});
    const row = (symbol, review, order, r, mdv=50e6) => ({symbol, status:'discover', pinned:false, adr20:5, mdv20:mdv,
        returns:{21:r}, candidate:review==='setups'||review==='etf', order_index:order,
        section:review==='momentum'||!review?'waiting':review, triage:{review, trend:true, order}});
    const rows = [row('A','setups',3,80), row('B','setups',2,10,49e6), row('C','momentum',1,20),
        row('ETF','etf',0,100), row('OTHER',null,4,35), row('HELD','momentum',5,90), row('PIN','momentum',6,0,15e6)];
    rows[0].order_index=1;
    rows[0].adr20=4.99;
    rows[6].pinned=true;
    rows[2].returns={63:20};
    const show = () => list.sections(scan.visible(rows),'discover',false).map(({group,items}) =>
        [group.id, ...items.map(r=>r.symbol)]);
    assert.deepEqual(show(),[['pinned','PIN'],['setups','A','B'],['etf','ETF'],['other-trends','OTHER']]);
    assert.equal(listCount(scan.available(rows),'discover'),5);
    assert.ok(scan.canMove(rows[0]));
    scan.view='momentum';
    assert.deepEqual(show()[1],['momentum','C']);
    assert.ok(!scan.canMove(rows[2]));
    scan.view='all';
    assert.deepEqual(show()[1],['stocks','C','B','A']);
    assert.ok(!scan.canMove(rows[0]));
    scan.sort='21';
    assert.deepEqual(show()[1],['stocks','A','B','C']);
    scan.mdv=true;
    assert.deepEqual(show()[1],['stocks','A','C']);
    scan.adr=true;
    assert.deepEqual(show(),[['pinned','PIN'],['stocks','C'],['etf','ETF'],['other-trends','OTHER']]);
    scan.view='momentum';
    assert.ok(scan.visible(rows, 'discover', true).includes(rows[1]));
    scan.render=()=>{};
    scan.reveal(rows[1]);
    assert.equal(scan.viewKey,'setups/21/false/true');
    scan.adr=false;
    scan.sort='base';
    assert.deepEqual(show()[1],['setups','A','B']);
    assert.deepEqual(scan.preferences,{activeList:'discover'});
});
