import test from 'node:test';
import assert from 'node:assert/strict';
import { stateAppearance, rankedRows, compareRank, adrText, adrTitle, volumeBadge } from '../public/intraday-state.js';
import { orderedAccountRows } from '../public/schwab-holdings.js';
import { listColumns } from '../public/board.js';
import { attentionAppearance, attentionState } from '../public/attention.js';

const row = (ticker, extra = {}) => ({ ticker, symbol: ticker + '.US', status: 'focus', ...extra });
const state = (rank, extra = {}) => ({ rank, state: 'up-notice', up_adr: .7, down_adr: .2, adr20: 5, ...extra });

test('only holding drawdowns color the price cells', () => {
    const row = { dataset: {} };
    for (const state of ['up-notice', 'up-urgent', 'neutral', 'down-notice', 'down-urgent']) {
        stateAppearance(row, { state });
        assert.equal(row.dataset.intraday, state.startsWith('down') ? state : 'neutral');
    }
});

test('volume-only state leaves ADR empty until its own inputs arrive', () => {
    const partial = state([0, 2, 1], { state: null, up_adr: null, down_adr: null, adr20: null });
    assert.equal(adrText(partial), '');
    assert.match(adrTitle(partial), /Waiting/);
    assert.ok(compareRank(partial, state([0, 0, 0])) < 0);
});

test('pins keep owner order; price, cumulative and local discrete tiers precede stable original order', () => {
    const rows = [row('A'), row('PIN2', { pinned: true, pin_index: 1 }), row('B'), row('C'), row('PIN1', { pinned: true, pin_index: 0 }), row('D')];
    const states = { 'A.US': state([2, 2, 1]), 'B.US': state([3, 0, 0]), 'C.US': state([2, 2, 3]), 'D.US': state([2, 2, 1]) };
    const original = structuredClone(rows);
    assert.deepEqual(rankedRows(rows, states).map(r => r.ticker), ['PIN1', 'PIN2', 'B', 'C', 'A', 'D']);
    assert.deepEqual(rows, original);
    assert.equal(compareRank(state([2, 1, 1], { up_adr: .61 }), state([2, 1, 1], { up_adr: .99 })), 0);
});

test('holdings risk sorts ahead of potential while sold symbols remain at the tail', () => {
    const holding = (ticker, kind = 'holding') => ({ ticker, symbol: ticker + '.US', kind });
    const data = [holding('UP'), holding('RISK'), holding('SOLD', 'sold'), holding('NOTICE'), holding('E1', 'entry'), holding('E2', 'entry')];
    const states = { 'UP.US': state([2, 3, 3]), 'RISK.US': state([4, 0, 0]), 'NOTICE.US': state([3, 0, 0]), 'E2.US': state([3, 0, 0]) };
    assert.deepEqual(orderedAccountRows(data, '', { enabled: true, symbols: states }).map(r => r.ticker), ['E1', 'E2', 'RISK', 'NOTICE', 'UP', 'SOLD']);
    assert.deepEqual(orderedAccountRows(data, '', { enabled: false, symbols: {} }).map(r => r.ticker), ['E1', 'E2', 'UP', 'RISK', 'NOTICE', 'SOLD']);
});

test('ADR label describes the displayed direction while tooltip keeps both values and percentage units', () => {
    assert.equal(adrText(state([2, 0, 0])), '↑0.70×');
    assert.equal(adrText(state([4, 0, 0], { state: 'down-urgent', down_adr: 1.05 })), '↓1.05×');
    assert.match(adrTitle(state([2, 0, 0])), /ADR20 5.00%/);
    assert.equal(adrText(), '');
});

test('state columns are confined to an enabled current Focus presentation', () => {
    assert.deepEqual(listColumns(false, true, true).filter(c => ['state-adr', 'cum-vol', 'local-vol'].includes(c.field)).map(c => c.label), ['ADR', 'CumVol', 'LocalVol']);
    assert.equal(listColumns(false, true)[3].field, 'spread');
    assert.equal(listColumns(false, false)[3].field, 'ext');
    assert.ok(!listColumns(true, true).some(c => c.field === 'spread'));
    assert.ok(!listColumns(true, true).some(c => c.field === 'state-adr'));
});

test('latest unread direction and grade replace the wave; old playback cannot revive it after read', () => {
    const pulses = [];
    const wave = { dataset: {}, animate: frames => { pulses.push(frames); return {}; } };
    const node = { dataset: {}, querySelector: selector => selector === '.price-wave' ? wave : null };
    const now = Date.now() / 1000;
    const notice = { symbol:'A.US', direction:'down', level:2, fired_at:now };
    const state = attentionState({ unread:[notice], sound:{ playing:[{symbol:'A.US',fired_at:now-1,pulse_at:now}] } });
    attentionAppearance(node, 'A.US', state);
    assert.equal(node.dataset.alert, 'down-urgent'); assert.equal(pulses.length, 0);
    state.playing.set('A.US', {symbol:'A.US',fired_at:now,pulse_at:now});
    attentionAppearance(node, 'A.US', state); attentionAppearance(node, 'A.US', state);
    assert.equal(pulses.length, 1);
    state.unread.set('A.US', {...notice,direction:'up',level:1});
    attentionAppearance(node, 'A.US', state); assert.equal(node.dataset.alert, 'up-notice');
    state.unread.clear(); attentionAppearance(node, 'A.US', state);
    assert.equal(node.dataset.alert, undefined); assert.equal(pulses.length, 1);
});

test('candidate and holding metrics share direction, raw visibility thresholds and blank missing values', () => {
    for (const role of ['candidate', 'holding']) {
        const value = state([0,0,0], {role, state:'neutral', up_adr:.5});
        assert.equal(adrText(value), '');
        assert.equal(adrText({...value,up_adr:.501}), '↑0.50×');
        assert.equal(adrText({...value,down_adr:.75}), '↓0.75×');
        assert.equal(adrText({...value,state:'up-notice',up_adr:.72,down_adr:.75}), '↑0.72×');
    }
    const badge = {dataset:{}}, cell = {querySelector:()=>badge, replaceChildren(){this.cleared = true;}};
    for (const value of [undefined, {ratio:null}, {ratio:.5}]) {
        cell.cleared = false;
        volumeBadge(cell, value);
        assert.ok(cell.cleared);
    }
    volumeBadge(cell, {ratio:.501, actual:501, average:1000, level:0, samples:5});
    assert.equal(badge.textContent, '0.5×');
});

test('Holdings column sorts override intraday ranks until cleared and keep other groups fixed', () => {
    const holding = (ticker, value) => ({
        ...row(ticker), kind: 'holding', holding_days: value, sold_percent: value,
        change_percent: value, extended_percent: value, extended_profit_loss: value,
        position: { quantity: '10', average_price: '10', open_profit_loss: value,
            market_value: value, day_profit_loss: value },
    });
    const data = [holding('A', 2), holding('B', null), holding('C', 10),
        { ...row('E2'), kind: 'entry' }, { ...row('E1'), kind: 'entry' }, { ...row('S'), kind: 'sold' }];
    const symbols = { 'A.US': state([4, 0, 0]), 'B.US': state([0, 3, 3]), 'C.US': state([0, 0, 0]) };
    const order = field => orderedAccountRows(data, field, { enabled: true, symbols }).map(r => r.ticker);
    assert.deepEqual(order('symbol'), ['E2', 'E1', 'C', 'B', 'A', 'S']);
    for (const field of ['sold_percent', 'market_value', 'holding_days', 'percent', 'open_profit_loss',
        'change_percent', 'extended_percent', 'extended_profit_loss', 'day_profit_loss']) {
        assert.deepEqual(order(field), ['E2', 'E1', 'C', 'A', 'B', 'S'], field);
    }
    assert.deepEqual(order(''), ['E2', 'E1', 'A', 'B', 'C', 'S']);
});
