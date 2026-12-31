import test from 'node:test';
import assert from 'node:assert/strict';
import { formatted, FillEmphasis, holdingsColumns, orderedAccountRows, soldText } from '../public/schwab-holdings.js';

test('Holdings keeps the detail and Total fields aligned when the session changes', () => {
    const accountFields = ['symbol', 'sold_percent', 'market_value', 'holding_days', 'percent',
        'open_profit_loss', 'change_percent'];
    const fields = (regular, intraday) => holdingsColumns(regular, intraday).map(column => column.field);
    assert.deepEqual(fields(false, true), [...accountFields, 'day_profit_loss', 'extended_percent', 'extended_profit_loss', 'actions']);
    assert.deepEqual(fields(true, false), [...accountFields, 'day_profit_loss', 'actions']);
    assert.deepEqual(fields(true, true), [...accountFields, 'day_profit_loss', 'state-adr', 'cum-vol', 'local-vol', 'actions']);
});

test('sold tail displays New York time but sorts by full execution time under any header', () => {
    const closed = (ticker, ...times) => ({ticker, kind:'sold', sold_today:{executions:times.map(time=>({time}))}});
    const a = closed('AAA','2026-10-26T14:05:10Z');
    const b = closed('BBB','2026-10-26T14:05:59Z','2026-10-26T14:00:00Z');
    const c = closed('CCC','2026-10-26T14:05:59Z');
    assert.deepEqual(orderedAccountRows([a,c,b], 'market_value', {}),[b,c,a]);
    assert.equal(soldText(b),'10:05');
    assert.equal(soldText(closed('DDD','2026-12-01T05:03:00Z')),'00:03');
    assert.equal(soldText({sold_percent:null}),'');
    assert.equal(soldText({sold_percent:'0.25'}),'<1%');
});

test('fill stages are independent, wait for real fields and ignore repeats, stale fills and reconnects', () => {
    const t = Date.parse('2026-10-26T14:05:00Z'), flash = new FillEmphasis();
    const fill = (id, symbol, instruction, time=t, status='FILLED', qty=1) => ({
        order:{order_id:id,symbol,instruction,status}, legs:[{time:new Date(time).toISOString()}], qty
    });
    const initial = fill('1','AAA','BUY'), buy = fill('2','AAA','BUY');
    const sell = fill('3','AAA','SELL',t,'PARTIALLY_FILLED');
    const cover = fill('4','BBB','BUY_TO_COVER');
    flash.update([initial],t);
    assert.equal(flash.stage('AAA:open',true,t),undefined);
    flash.update([initial,buy,sell,cover,fill('5','CCC','SELL_SHORT',t-31000)],t);
    assert.equal(flash.stage('CCC:open',true,t),undefined);
    assert.equal(flash.stage('AAA:open',true,t).name,'filled');
    assert.equal(flash.stage('AAA:exit',false,t),undefined);
    assert.equal(flash.stage('BBB:exit',true,t).name,'filled');
    flash.update([buy,sell,cover],t+3999);
    assert.equal(flash.stage('AAA:open',true,t+4000).name,'outlined');
    flash.update([fill('3','AAA','SELL')],t+5000);
    assert.equal(flash.stage('AAA:exit',true,t+6000).name,'filled');
    assert.equal(flash.stage('AAA:open',true,t+8000),undefined);
    assert.equal(flash.stage('BBB:exit',true,t+8000),undefined);
    assert.equal(flash.stage('AAA:exit',true,t+10000).name,'outlined');
    flash.reconnect();
    flash.update([fill('6','BBB','SELL_SHORT')],t+11000);
    assert.equal(flash.stage('BBB:open',true,t+11000),undefined);
});

test('P/L amounts round to neutral zero without losing half dollars', () => {
    assert.deepEqual([null, -0.5, -0.42, 0, 0.42, 0.5].map(v => formatted(v)), ['', '-1', '0', '0', '0', '+1']);
});
