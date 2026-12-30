import test from 'node:test';
import assert from 'node:assert/strict';
import { Watchlist } from '../public/list.js';
import { ScanControls } from '../public/scan.js';
import { SchwabHoldings } from '../public/schwab-holdings.js';

const ticker = (name, status = 'discover', section = 'unclassified') =>
    ({ ticker: name, symbol: name + '.US', status, section });
function listFixture() {
    const list = Object.create(Watchlist.prototype);
    Object.assign(list, { editable: true, busy: false, keyboardEnabled: true, search: null,
        scan: { enabled: true, activeList: 'discover', available: rows => rows }, tickers: [ticker('A')], selected: 'A.US', collapsed: new Set() });
    return list;
}
const key = (key, extra = {}) => ({ key, target: { closest: () => null }, preventDefault() {}, ...extra });

test('keyboard routes Scan removal, directional admission, swap and Command pin independently', () => {
    const list = listFixture(), calls = [];
    list.actOnTicker = (item, action) => calls.push(action);
    list.swapSelected = direction => calls.push(['swap', direction]);
    list.togglePin = (item, pinned) => calls.push(['pin', pinned]);
    list.handleKey(key('Backspace')); list.handleKey(key('Delete'));
    list.handleKey(key('ArrowRight', { shiftKey: true }));
    list.handleKey(key('ArrowLeft', { shiftKey: true }));
    list.handleKey(key('ArrowUp', { shiftKey: true }));
    list.handleKey(key('ArrowDown', { shiftKey: true, metaKey: true }));
    assert.deepEqual(calls, ['remove', 'remove', 'focus', ['swap', -1], ['pin', false]]);
    calls.length = 0; list.tickers[0].status = 'excluded';
    list.handleKey(key('ArrowLeft', { shiftKey: true }));
    list.handleKey(key('ArrowRight', { shiftKey: true }));
    assert.deepEqual(calls, ['focus']);
    calls.length = 0; list.scan.enabled = false;
    list.handleKey(key('Delete')); list.handleKey(key('Backspace'));
    list.handleKey(key('ArrowLeft', { shiftKey: true }));
    list.handleKey(key('ArrowUp', { shiftKey: true, metaKey: true }));
    assert.deepEqual(calls, [['pin', true]]);
    calls.length = 0; list.tickers[0].status = 'focus';
    const focusedList = { target: { closest: selector => selector === '#symbols' } };
    for (const scan of [false, true]) {
        list.scan.enabled = scan;
        list.handleKey(key('Backspace'));
        list.handleKey(key('Backspace', focusedList));
        list.handleKey(key('Delete', focusedList));
        list.handleKey(key('Delete', { ...focusedList, repeat: true }));
    }
    assert.deepEqual(calls, ['remove', 'remove', 'remove', 'remove']);
    calls.length = 0; list.editable = false;
    list.handleKey(key('ArrowUp', { shiftKey: true, metaKey: true }));
    list.handleKey(key('ArrowDown', { shiftKey: true }));
    list.scan.enabled = true;
    list.handleKey(key('Backspace', { target: { closest: () => ({}) } }));
    assert.deepEqual(calls, []);
});

test('single-row actions only advance for the agreed whitelist; machine release and repeated pin do nothing', async () => {
    const list = listFixture(), calls = [];
    list.mutate = async (payload, advance) => { calls.push([payload, advance?.ticker]); };
    const a = list.tickers[0];
    await list.actOnTicker(a, 'remove');
    a.status = 'focus'; await list.actOnTicker(a, 'remove');
    a.status = 'excluded'; a.section = 'broken'; await list.actOnTicker(a, 'remove');
    await list.actOnTicker(a, 'focus');
    a.section = 'hidden'; await list.actOnTicker(a, 'remove');
    await list.togglePin(a, true); // Excluded cannot be pinned.
    a.status = 'discover'; a.pinned = true; await list.togglePin(a, true); await list.togglePin(a, false);
    assert.deepEqual(calls.map(([p, a]) => [p.action, p.target ?? p.pinned, a]),
        [['hide', undefined, 'A'], ['move', 'discover', 'A'], ['move', 'focus', 'A'], ['move', 'discover', 'A'], ['pin', false, 'A']]);
    calls.length = 0; list.scan.enabled = false; a.status = 'focus'; a.section = 'unclassified';
    await list.actOnTicker(a, 'remove');
    assert.deepEqual(calls, [[{ action: 'move', ticker: 'A', target: 'discover' }, 'A']]);
});

test('next uses pre-action visible order, stays at the tail, clears empty and never overrides another selection', () => {
    const list = listFixture(), choices = [];
    list.selected = 'B.US';
    list.advancing = { symbol: 'B.US', list: 'discover', scan: true, order: ['A.US', 'B.US', 'C.US'] };
    list.onSelect = symbol => choices.push(symbol);
    const rows = names => new Map(names.map(n => [n + '.US', { focus() {}, scrollIntoView() {} }]));
    list.rows = rows(['B', 'A', 'C']); list.advanceSelection(); // Pin B before A.
    list.rows = rows(['A']); list.advanceSelection(); // Last survivor; no wrap to unrelated list.
    list.rows = rows([]); list.advanceSelection();
    assert.deepEqual(choices, ['C.US', 'A.US', '']);
    list.selected = 'A.US'; list.advanceSelection();
    assert.equal(choices.length, 3);
    list.selected = 'B.US'; list.scan.activeList = 'focus'; list.advanceSelection();
    assert.equal(choices.length, 3);
});

test('Page navigation unfolds the next section and does not wrap', () => {
    const list = listFixture(), choices = [], commands = [];
    const groups = ['A', 'B'].map(name => ({ dataset: { section: name, firstSymbol: name + '.US' },
        querySelector: () => ({ dataset: { toggle: 'scan:' + name } }) }));
    list.rows = new Map(groups.map((group, i) => [[...['A.US', 'B.US']][i], { closest: () => group, focus() {}, scrollIntoView() {} }]));
    list.collapsed.add('scan:B'); list.render = () => {};
    list.onSelect = symbol => { list.selected = symbol; choices.push(symbol); };
    globalThis.document = { getElementById: id => id === 'workspace' ? { classList: { add: value => commands.push(value) } } :
        ({ querySelectorAll: () => groups }) };
    try {
        list.handleKey(key('PageUp')); assert.deepEqual(choices, []);
        list.handleKey(key('PageDown')); assert.equal(list.collapsed.has('scan:B'), false);
        list.handleKey(key('PageDown')); assert.deepEqual(choices, ['B.US']);
        list.handleKey(key('PageUp')); assert.deepEqual(choices, ['B.US', 'A.US']);
        assert.deepEqual(commands, ['keyboard-row-nav', 'keyboard-row-nav']);
    } finally { delete globalThis.document; }
});

test('saving skips transient first-row fallback; failure and ordinary edits do not advance', async () => {
    const list = listFixture(), choices = [];
    const nodes = new Map();
    globalThis.document = { getElementById: id => { if (!nodes.has(id)) nodes.set(id, {}); return nodes.get(id); } };
    list.tickers.push(ticker('B')); list.visible = () => list.tickers;
    list.render = () => { list.rows = new Map(list.tickers.map(t => [t.symbol, { focus() {}, scrollIntoView() {} }])); };
    list.onSelect = symbol => { list.selected = symbol; choices.push(symbol); };
    list.onUpdate = data => list.update(data); list.render();
    const a = list.tickers[0];
    globalThis.fetch = async () => ({ ok: true, json: async () => ({ board: [ticker('B')], editable: true }) });
    try {
        await list.mutate({ action: 'hide', ticker: 'A' }, a);
        assert.deepEqual(choices, ['B.US']);
        choices.length = 0;
        await list.mutate({ action: 'move', ticker: 'B', list_name: 'discover', section: 'unclassified', index: 0 });
        assert.deepEqual(choices, []);
        globalThis.fetch = async () => ({ ok: false, json: async () => ({ error: 'Could not save' }) });
        await list.mutate({ action: 'hide', ticker: 'B' }, list.tickers[0]);
        assert.deepEqual(choices, []); assert.equal(list.selected, 'B.US');
        assert.equal(list.advancing, undefined);
    } finally { delete globalThis.document; delete globalThis.fetch; }
});

test('unread Focus navigation shares section order, includes folded symbols and skips holdings', async () => {
    const list = listFixture(), choices = [], scrolls = [];
    const scan = Object.create(ScanControls.prototype);
    const tags = ['surf', 'bounce'].map(id => ({ id, name: id, role: 'setup' }));
    Object.assign(scan, { enabled: true, holdingSymbols: new Set(['HELD.US']),
        preferences: { activeList: 'discover', tags } });
    scan.render = () => {};
    scan.persist = async () => {};
    list.scan = scan;
    list.preferences = scan.preferences;
    list.tickers = [ticker('NORMAL', 'focus', 'surf'), ticker('UP', 'focus', 'bounce'),
        { ...ticker('PIN', 'focus', 'bounce'), pinned: true, pin_index: 0 }, ticker('HELD', 'focus', 'surf'), ticker('OTHER')];
    list.intraday = { enabled: true, symbols: { 'UP.US': { rank: [3, 0, 0] } } }; list.regularSession = true;
    list.attention = { unread: new Map(list.tickers.map(t => [t.symbol, {symbol:t.symbol,direction:'up',level:1,fired_at:1}])), playing: new Map() };
    list.collapsed = new Set(['scan:focus:pinned', 'scan:focus:in-play', 'scan:focus:surf']);
    list.onSelect = symbol => { choices.push(symbol); list.selected = symbol; list.attention.unread.delete(symbol); };
    list.render = () => { list.rows = new Map([['PIN.US', { scrollIntoView() { scrolls.push('PIN'); } }]]); };
    await list.jumpUnread(); await list.jumpUnread(); await list.jumpUnread(); await list.jumpUnread();
    assert.deepEqual(choices, ['PIN.US', 'UP.US', 'NORMAL.US']);
    assert.deepEqual(scrolls, ['PIN']);
    assert.equal(scan.activeList, 'focus');
    assert.equal(list.collapsed.size, 0);
    assert.ok(list.attention.unread.has('HELD.US') && list.attention.unread.has('OTHER.US'));
});

test('Index precedes pinned Focus, stays independent of holdings and only reorders internally', async () => {
    const list = listFixture(), calls = [];
    const scan = Object.create(ScanControls.prototype);
    Object.assign(scan, { enabled: true, holdingSymbols: new Set(['QQQ.US']),
        preferences: { activeList: 'focus', tags: [] } });
    const index = ['IXIC','QQQ'].map((ticker, order_index) => ({
        ticker, order_index, symbol: 'index:' + ticker, status: 'index', section: 'index' }));
    Object.assign(list, { scan, hasIndex: true, intraday: { enabled: false }, selected: 'index:QQQ', rows: new Map(),
        tickers: [{ ...ticker('PIN', 'focus'), pinned: true }, ticker('QQQ','focus'), ...index],
        mutate: async payload => calls.push(payload) });
    const groups = list.sections(list.visible());
    assert.deepEqual(groups.map(s => s.group.id), ['index','pinned']);
    assert.deepEqual(groups[0].items, index);
    assert.equal(list.sections([], 'focus')[0].group.name, 'Index');
    list.dragged = 'index:QQQ';
    assert.equal(list.canDrop({ dataset: { list: 'focus' } }), false);
    await list.swapSelected(-1);
    await list.togglePin(index[1]);
    await list.actOnTicker(index[1], 'remove');
    assert.deepEqual(calls, [
        { action: 'move', list_name: 'index', ticker: 'QQQ', section: 'index', index: 0 },
        { action: 'remove', list_name: 'index', ticker: 'QQQ' },
    ]);
});

test('Holdings unread navigation opens the list and includes Entries in account-row order', () => {
    const list = Object.create(SchwabHoldings.prototype), choices = [], revealed = [];
    Object.assign(list, { collapsed: true, sort: 'market_value', regular: false, states: { enabled: false, symbols: {} },
        attention: { unread: new Map(['A.US', 'B.US', 'ENTRY.US', 'SOLD.US'].map(symbol => [symbol, {symbol,direction:'up',level:1,fired_at:1}])),
            playing: new Map(), eligible: new Set(['ENTRY.US', 'SOLD.US']) },
        nodes: new Map([['ENTRY.US', { row: { focus: () => revealed.push('focus'), scrollIntoView: () => revealed.push('scroll') } }]]),
        data: { rows: [
            { ticker: 'A', symbol: 'A.US', kind: 'holding', position: { market_value: '3' } },
            { ticker: 'B', symbol: 'B.US', kind: 'holding', position: { market_value: '2' } },
            { ticker: 'ENTRY', symbol: 'ENTRY.US', kind: 'entry', position: null },
            { ticker: 'SOLD', symbol: 'SOLD.US', kind: 'sold', position: null },
        ] } });
    list.select = (symbol, key) => { choices.push([symbol, key]); list.attention.unread.delete(symbol); };
    list.render = () => {};
    list.jumpUnread(); list.jumpUnread(); list.jumpUnread(); list.jumpUnread();
    assert.deepEqual(choices, [['ENTRY.US', 'ENTRY.US'], ['A.US', 'A.US'], ['B.US', 'B.US']]);
    assert.deepEqual(revealed, ['focus', 'scroll']);
    assert.equal(list.canPause('ENTRY.US'), true);
    assert.equal(list.canPause('SOLD.US'), false);
    assert.equal(list.collapsed, false);
});

test('Research keyboard uses the selected source and never edits an overlapping Discover row', () => {
    const list = listFixture();
    const rows = ['GPT', 'Gemini'].map(source => ({ ...ticker('A', 'research', source), source, can_add: true }));
    list.scan.activeList = 'research';
    list.scan.research = { version: 'date/version', reports: rows.map(r => ({ source: r.source, run_id: r.source + '-run' })), rows };
    list.researchSelection = 'Gemini:A.US';
    list.rows = new Map([['GPT:A.US', {}], ['Gemini:A.US', {}]]);
    const writes = [];
    list.mutate = payload => writes.push(payload);
    const add = key('ArrowRight', { shiftKey: true });
    list.handleKey(add);
    list.handleKey(key('Delete'));
    list.handleKey(key('ArrowUp', { shiftKey: true, metaKey: true }));
    list.handleKey(key('ArrowDown', { shiftKey: true }));
    list.handleKey({ ...add, repeat: true });
    rows[1].can_add = false;
    list.handleKey(add);
    assert.deepEqual(writes, [{ action: 'add', list_name: 'focus', ticker: 'A',
        research: { source: 'Gemini', run_id: 'Gemini-run', version: 'date/version' } }]);
    assert.equal(list.canLookup('A'), false);
});

test('Focus review batches follow pins and collect In Play in Bot order, then restore normal grouping', () => {
    const list = listFixture();
    list.scan.activeList = 'focus';
    const rows = [...'ABCDE'].map(name => ({ ...ticker(name, 'focus'), pinned: 'AC'.includes(name) }));
    list.intraday = { symbols: { 'B.US': { rank: [2] }, 'D.US': { rank: [1] } } };
    const show = items => list.sections(items, 'focus', true).map(({ group, items }) =>
        [group.name, items.map(t => t.ticker).join('')]);
    for (const enabled of [false, true]) {
        list.scan.enabled = enabled;
        list.focusSections = [{ name: 'Review 1', tickers: ['B', 'A'] }, { name: 'Review 2', tickers: ['E'] }];
        assert.deepEqual(show(rows), [['Pinned', 'AC'], ['Review 1', 'B'], ['Review 2', 'E'], ['In Play', 'D']]);
        assert.deepEqual(show(rows.slice(1, 4)), [['Pinned', 'C'], ['Review 1', 'B'], ['In Play', 'D']]);
        assert.deepEqual(list.sections(rows, 'focus', false).map(s => s.group.name),
            ['Pinned', 'Review 1', 'Review 2', 'Unclassified']);
        list.focusSections = [];
        assert.deepEqual(show(rows), [['Pinned', 'AC'], ['In Play', 'BD'], ['Unclassified', 'E']]);
    }
});

test('wide spreads override pins, batches and In Play without changing their order on recovery', () => {
    const list = listFixture();
    list.scan.enabled = false;
    const rows = [...'ABCDE'].map(name => ({ ...ticker(name, 'focus'), pinned: name === 'A' }));
    list.intraday = { symbols: { 'B.US': { rank: [2] } } };
    list.focusSections = [{ name: 'Review 1', tickers: ['C'] }];
    const show = () => list.sections(rows, 'focus', true).map(({ group, items }) =>
        [group.name, items.map(t => t.ticker).join('')]);
    const initial = show();
    list.spreads = { 'A.US': .8, 'B.US': .501, 'C.US': .7, 'D.US': .5 };
    assert.deepEqual(show(), [['Unclassified', 'DE'], ['Wide Spread', 'BCA']]);
    list.spreads['B.US'] = .5;
    assert.deepEqual(show(), [['In Play', 'B'], ['Unclassified', 'DE'], ['Wide Spread', 'CA']]);
    list.spreads = undefined;
    assert.deepEqual(show(), initial);
});

test('Focus review keeps its next row after pin and release, with no underlying manual reorder', async () => {
    const list = listFixture(), choices = [];
    list.scan.activeList = 'focus';
    list.tickers = [...'ABC'].map(t => ticker(t, 'focus'));
    list.focusSections = [{ name: 'Review 1', tickers: ['A', 'C'] }, { name: 'Review 2', tickers: ['B'] }];
    list.visible = () => list.tickers;
    list.render = () => {
        list.rows = new Map(list.sections(list.tickers, 'focus', false).flatMap(s =>
            s.items.map(t => [t.symbol, { focus() {}, scrollIntoView() {} }])));
    };
    list.render();
    list.onSelect = symbol => { list.selected = symbol; choices.push(symbol); };
    list.onUpdate = data => list.update(data);
    globalThis.document = { getElementById: () => ({}) };
    const [a, b, c] = list.tickers;
    let board = [{ ...a, pinned: true }, b, c];
    globalThis.fetch = async () => ({ ok: true, json: async () => ({ board, editable: true, focus_sections: list.focusSections }) });
    try {
        await list.swapSelected(1);
        assert.deepEqual(choices, []);
        await list.togglePin(a, true);
        assert.equal(list.selected, 'C.US');
        board = board.slice(0, 2);
        await list.actOnTicker(c, 'remove');
        assert.deepEqual(choices, ['C.US', 'B.US']);
        assert.deepEqual([...list.rows.keys()], ['A.US', 'B.US']);
    } finally { delete globalThis.document; delete globalThis.fetch; }
});

test('Focus admission sources precede pins and review, with GPT winning overlap', () => {
    const list = listFixture();
    list.focusSections = [{ name: 'From GPT', source: 'GPT', tickers: ['A'] },
        { name: 'From Gemini', source: 'Gemini', tickers: ['A', 'B'] },
        { name: 'Review 1', tickers: ['A', 'C', 'D'] }];
    const rows = [...'ABCD'].map(t => ({ ...ticker(t, 'focus'), pinned: t !== 'D' }));
    for (const enabled of [true, false]) {
        list.scan.enabled = enabled;
        assert.deepEqual(list.sections(rows, 'focus', false).map(s => [s.group.name, s.items.map(t => t.ticker)]),
            [['From GPT', ['A']], ['From Gemini', ['B']], ['Pinned', ['C']], ['Review 1', ['D']]]);
    }
});

test('Focus Today follows entry and list dates, independently of Discover NEW', () => {
    const list = listFixture();
    const row = { ...ticker('A', 'focus'), status_at: '2026-12-29', is_new: false };
    list.listDate = row.status_at;
    assert.equal(list.rowLabel(row), 'Today');
    const sameDay = list.rowKey(row);
    row.is_new = true;
    assert.equal(list.rowKey(row), sameDay);
    list.listDate = '2026-12-30';
    assert.equal(list.rowLabel(row), '');
    assert.notEqual(list.rowKey(row), sameDay);
    assert.equal(list.rowLabel({ ...row, status: 'discover' }), 'NEW');
    assert.equal(list.rowLabel({ ...row, status: 'excluded' }), 'NEW');
    row.status_at = list.listDate;
    assert.equal(list.rowLabel(row), 'Today');
    assert.equal(list.rowLabel({ ...row, pinned: true, section: 'bounce' }), 'Today');
    assert.equal(list.rowLabel({ ...row, status_at: undefined }), '');
    list.listDate = undefined;
    assert.equal(list.rowLabel(ticker('B', 'focus')), '');
});
