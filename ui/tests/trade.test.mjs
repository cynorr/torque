import test from 'node:test';
import assert from 'node:assert/strict';
import { quantityScale, quantityStep, suggestedBuy, tradeRequest, TradeError, TradeController } from '../public/trade.js';
import { AlertController } from '../public/alerts.js';
import { horizontalLines } from '../public/price-lines.js';
import { orderedAccountRows } from '../public/schwab-holdings.js';
import { openPercent, editableStop } from '../public/schwab-data.js';
import { todayFills, TradeFeedback, tradeHealth } from '../public/trade-feedback.js';

test('automatic buy combines the day High and Schwab Ask; share steps follow the dollar scale', () => {
    assert.equal(suggestedBuy(101, 100), '101.00');
    assert.equal(suggestedBuy(100, 101), '101.01');
    assert.equal(suggestedBuy(null, 100), '');
    for (const [price, step] of [[10, 50], [50, 10], [100, 5], [250, 2], [500, 1], [1000, 1]]) assert.equal(quantityStep(price), step);
});
test('native P/L percentage does not use the chart price; sold rows stay at the tail', () => {
    assert.equal(openPercent({quantity:'10', average_price:'20', open_profit_loss:'10'}), 5);
    assert.equal(openPercent({quantity:'10', average_price:null, open_profit_loss:'10'}), null);
    const rows = [{ticker:'ZZZ',symbol:'ZZZ.US',kind:'sold'}, {ticker:'AAA',symbol:'AAA.US',kind:'holding'}, {ticker:'BBB',symbol:'BBB.US',kind:'entry'}];
    assert.deepEqual(orderedAccountRows(rows, 'symbol', {enabled:false,symbols:{}}).map(r => r.kind), ['entry','holding','sold']);
});
test('only supported NORMAL stops get edit exceptions, and a parent ID alone is insufficient', () => {
    const stop = {order_id:'1',parent_order_id:'2',supported_asset:true,session:'NORMAL',editable:false,
        instruction:'SELL',order_type:'STOP',strategy_type:'SINGLE',child_orders:[],status:'WORKING'};
    assert.equal(editableStop(stop),false);
    assert.equal(editableStop({...stop,released_child:true}),true);
    assert.equal(editableStop({...stop,editable:true,status:'AWAITING_PARENT_ORDER'}),false);
    for (const editable of [true,false]) assert.equal(editableStop({...stop,editable,status:'PENDING_ACTIVATION'}),true);
    assert.equal(editableStop({...stop,editable:true,supported_asset:false}),false);
    assert.equal(editableStop({...stop,released_child:true,session:'SEAMLESS'}),false);
});
test('quantity slots start at one and end at the exact maximum', () => {
    for (const [max,step,expected] of [[30,10,[1,10,20,30]], [23,5,[1,5,10,15,20,23]], [3,1,[1,2,3]], [1,5,[1]]]) {
        const scale = quantityScale(max,step);
        assert.equal(scale.lastSlot,expected.length-1);
        expected.forEach((qty,slot)=>{
            assert.equal(scale.quantityAt(slot),qty);
            assert.equal(scale.slotFor(qty),slot);
        });
    }
    assert.equal(quantityScale(0,5).lastSlot,0);
});
test('a disconnected write is unknown and is never automatically resent', async () => {
    globalThis.window = globalThis;
    let calls = 0;
    globalThis.fetch = async () => { calls++; throw new TypeError('disconnected'); };
    await assert.rejects(tradeRequest('orders/market-buy', 'POST', {symbol:'XYZ',qty:1}), error => error instanceof TradeError && error.unknown && error.message === 'Order result unknown');
    assert.equal(calls, 1);
});
test('known offline writes report Not sent and do not attempt the request', async () => {
    globalThis.window=globalThis;
    const navigator = Object.getOwnPropertyDescriptor(globalThis,'navigator');
    Object.defineProperty(globalThis,'navigator',{value:{onLine:false},configurable:true});
    let calls=0; globalThis.fetch=async()=>{calls++;};
    try {
        await assert.rejects(tradeRequest('orders/market-buy','POST',{symbol:'XYZ',qty:1}), error=>!error.unknown && error.message==='Not sent · offline');
        assert.equal(calls,0);
    } finally { if (navigator) Object.defineProperty(globalThis,'navigator',navigator); else delete globalThis.navigator; }
});

test('unstructured write failures and malformed success stay unknown; explicit preflight rejection does not', async () => {
    globalThis.window = globalThis;
    for (const response of [
        {ok:false,status:504,json:async()=>{throw new Error('html');}},
        {ok:true,status:201,json:async()=>({})},
    ]) {
        globalThis.fetch = async () => response;
        await assert.rejects(tradeRequest('orders/market-buy','POST',{symbol:'XYZ',qty:1}), error => error.unknown);
    }
    globalThis.fetch = async () => ({ok:false,status:503,json:async()=>({result:'error',error:{code:'SCHWAB_UNAVAILABLE'}})});
    await assert.rejects(tradeRequest('orders/market-buy','POST',{symbol:'XYZ',qty:1}), error => !error.unknown);
});

const settle = () => new Promise(resolve => setImmediate(resolve));
async function ticket() {
    const nodes = new Map(), modes = ['long', 'short', 'reduce', 'stop'];
    const node = id => {
        if (!nodes.has(id)) { const classes = new Set(); nodes.set(id, {
            value: '', textContent: '', hidden: false, disabled: false, active: false, style: { setProperty(key,value) { this[key]=value; } }, dataset: {}, attributes: {}, listeners: {},
            classList: { toggle(name,on) { on ? classes.add(name) : classes.delete(name); }, contains:name=>classes.has(name) }, closest: () => null,
            setAttribute(key, value) { this.attributes[key] = value; },
            addEventListener(key, handler) { (this.listeners[key] ??= []).push(handler); },
            matches(selector) { return selector === ':active' && this.active; },
            setPointerCapture() {}, releasePointerCapture() {}, focus() {},
        }); }
        return nodes.get(id);
    };
    const buttons = modes.map(mode => Object.assign(node(mode), {dataset:{tradeMode:mode}}));
    const presets = [25,30,50,100].map(percent => Object.assign(node('percent-'+percent), {dataset:{sellPercent:String(percent)}}));
    const selectors = {
        '[data-trade-mode]': buttons, '[data-sell-percent]': presets,
        '[data-level]': ['day','be','atr','ema10','ema20'].map(level=>Object.assign(node(level),{dataset:{level}})),
        '[data-timing]': ['gtc','close30'].map(timing=>Object.assign(node(timing),{dataset:{timing}})),
    };
    globalThis.document = { getElementById: node, querySelectorAll: selector => selectors[selector],
        addEventListener(key, handler) { node('document').addEventListener(key,handler); } };
    globalThis.window = globalThis;
    const writes = [];
    globalThis.fetch = async (path, options) => {
        if (options.method !== 'GET') writes.push({path, method:options.method, body:options.body && JSON.parse(options.body)});
        return {ok:true,json:async()=>options.method === 'GET' ? {ask:'100',bid:'99',updated_at:'2026-10-27T14:00:00Z'} : {result:'accepted',new_order_id:'replacement'}};
    };
    const panels = ['daily','intraday'].map(id => {
        const axes = [], primitives = [], bounds = {top:0,left:0};
        const scale = {autoScale:true, options(){return this;},setAutoScale(value){this.autoScale=value;}};
        return { id, daily:id==='daily', axes, primitives, scale, chart:{priceScale:()=>scale,panes:()=>[{getHTMLElement:()=>({getBoundingClientRect:()=>bounds})}],paneSize:()=>({width:400,height:400})},
            candles:{attachPrimitive(primitive) { primitives.push(primitive); primitive.attached({requestUpdate(){}}); },
                priceToCoordinate:price=>300-price*2, coordinateToPrice:y=>(300-y)/2,
                createPriceLine(options) { const axis={options,applyOptions(next){Object.assign(this.options,next);}};axes.push(axis);return axis; },
                removePriceLine(axis) { axes.splice(axes.indexOf(axis),1); }},
        };
    });
    const stop = {symbol:'XYZ',order_id:'stop-1',supported_asset:true,session:'NORMAL',stop_price:'80',quantity:'23',editable:true,instruction:'SELL',order_type:'STOP',strategy_type:'SINGLE',child_orders:[],status:'WORKING'};
    const state = {rows:[{symbol:'XYZ.US',ticker:'XYZ',position:{quantity:'23'},orders:[stop]}],orders:[stop],health:{account_initialized:true,orders_initialized:true,auth_status:'valid',schwab_rest:'connected',schwab_stream:'connected'},limits:{buy_amount:'45000',loss:'2000',stop_ratio:'.15'}};
    const notices = [];
    const controller = new TradeController(panels, ()=>'monitor', notice => notices.push(notice));
    controller.update(state); controller.setSymbol('XYZ.US'); await settle();
    const timestamp=Date.parse('2026-10-27T14:00:00Z')/1000;
    controller.view({symbol:'XYZ.US',server_time:timestamp,quote:{regular:{timestamp,high:102,low:95}}});
    const pointer = (panel, type, y, shiftKey=false) => {
        const host = node(panel.id+'-chart');
        const event={button:0,clientX:100,clientY:y,shiftKey,pointerId:1,target:host,preventDefault(){},stopImmediatePropagation(){}};
        for (const handler of host.listeners[type]) handler(event);
    };
    const drag = (panel, price, dy) => {
        for (const [type,y] of [['pointerdown',300-price*2],['pointermove',300-price*2+dy],['pointerup',300-price*2+dy]]) {
            pointer(panel,type,y);
        }
    };
    const key = (key, shiftKey=false) => {
        let consumed=false;
        for (const fn of node('document').listeners.keydown) fn({key,shiftKey,target:node('daily-chart'),
            preventDefault(){},stopImmediatePropagation(){consumed=true;}});
        return consumed;
    };
    return {node, panels, drag, pointer, key, writes, controller, state, notices};
}
test('price drag preserves grab offset, locks Intraday and switches Shift without jumps', async () => {
    const {node,panels:[daily,intra],pointer,writes}=await ticket();
    node('long').onclick();
    pointer(intra,'pointerdown',98); // 2px below 102
    assert.equal(intra.scale.autoScale,false);
    assert.ok(intra.tradeDragging && daily.tradeDragging);
    pointer(intra,'pointermove',88);
    assert.equal(daily.tradePrices[1],107);
    pointer(intra,'pointermove',78,true);
    assert.equal(daily.tradePrices[1],108);
    pointer(intra,'pointermove',82);
    assert.equal(daily.tradePrices[1],106);
    pointer(intra,'pointerup',82);
    assert.equal(intra.scale.autoScale,true);
    assert.ok(!intra.tradeDragging && !daily.tradeDragging);
    intra.scale.autoScale=false;
    pointer(daily,'pointerdown',88);
    pointer(daily,'pointermove',78,true);
    pointer(daily,'pointercancel',78);
    assert.equal(intra.tradePrices[1],106);
    assert.equal(intra.scale.autoScale,false);
    assert.ok(!intra.tradeDragging && !daily.tradeDragging);
    assert.deepEqual(writes,[]);
});
test('arrows edit only the selected line and candle snaps work across both charts and sides', async () => {
    const {node,controller,state,panels:[daily,intra],drag,key,writes}=await ticket();
    controller.update({...state,rows:[],orders:[]});
    node('long').onclick();
    assert.equal(key('ArrowUp'),false);
    drag(intra,102,0);
    assert.equal(key('ArrowUp'),true);
    assert.deepEqual(daily.tradePrices,[102.01,95]);
    assert.equal(key('ArrowDown',true),false);
    assert.ok(daily.onTradeCandle({high:98,low:91}));
    assert.deepEqual(intra.tradePrices,[100.01,95]);
    intra.onTradeCandle({high:105,low:90});
    drag(daily,95,0);
    intra.onTradeCandle({high:106,low:92});
    assert.deepEqual(daily.tradePrices,[105.01,91.99]);
    daily.onTradeCandle();
    assert.equal(key('ArrowDown'),false);
    node('short').onclick();
    drag(intra,95,0);
    daily.onTradeCandle({high:103,low:100});
    assert.deepEqual(intra.tradePrices,[98.99,102]);
    daily.onTradeCandle({high:103,low:91});
    drag(daily,102,0);
    intra.onTradeCandle({high:106,low:92});
    assert.deepEqual(daily.tradePrices,[90.99,106.01]);
    node('trade-bracket').onclick();
    assert.equal(key('ArrowUp'),false);
    assert.equal(daily.onTradeCandle({high:102,low:95}),false);
    assert.deepEqual(writes,[]);
});
test('working Stop requires a draft before snap and invalid snapped prices keep Send disabled', async () => {
    const {node,panels:[daily,intra],drag,key,writes}=await ticket();
    drag(intra,80,0);
    assert.equal(daily.onTradeCandle({low:86,high:92}),false);
    assert.deepEqual(intra.tradePrices,[80]);
    drag(daily,80,0);
    assert.equal(key('ArrowDown'),true);
    assert.deepEqual(intra.tradePrices,[79.99]);
    intra.onTradeCandle({low:102,high:108});
    assert.deepEqual(daily.tradePrices,[101.99]);
    assert.equal(node('trade-submit').disabled,true);
    key('Escape');
    assert.deepEqual(intra.tradePrices,[80]);
    assert.deepEqual(writes,[]);
});
function tradeDashes(panel) {
    const dashes = [];
    const context = {
        setLineDash(pattern) { this.pattern = pattern; },
        beginPath() {}, moveTo() {}, lineTo() {},
        stroke() { dashes.push(this.pattern); },
    };
    panel.primitives[0].paneViews()[0].renderer().draw({
        useBitmapCoordinateSpace: draw => draw({
            context, bitmapSize: {width: 800, height: 800}, horizontalPixelRatio: 2, verticalPixelRatio: 2,
        }),
    });
    return dashes;
}
test('browse is draft-free; both charts edit the same prices and either drag unlocks Auto', async () => {
    const {node,panels,drag,controller,state}=await ticket();
    const remainder={...state.orders[0],status:'PARTIALLY_FILLED'};
    controller.update({...state,orders:[remainder],rows:[{...state.rows[0],orders:[remainder]}]});
    assert.equal(node('trade-size').attributes['aria-hidden'],'true');
    assert.equal(node('trade-submit').hidden,true);
    for (const panel of panels) {
        assert.deepEqual(panel.tradePrices,[80]);
        assert.deepEqual(tradeDashes(panel),[[]]);
    }
    node('long').onclick();
    assert.equal(node('trade-size').attributes['aria-hidden'],'false');
    assert.equal(node('trade-auto').hidden,true);
    assert.equal(node('trade-submit').hidden,false);
    for (const panel of panels) assert.deepEqual(tradeDashes(panel),[[],[24,12],[24,12]]);
    drag(panels[0],102,-8);
    for (const panel of panels) assert.deepEqual(panel.tradePrices,[80,106,95]);
    assert.equal(node('trade-auto').hidden,false);
    assert.equal(node('trade-auto').disabled,false);
    node('trade-auto').onclick();
    drag(panels[1],95,6);
    for (const panel of panels) assert.deepEqual(panel.tradePrices,[80,102,92]);
    assert.equal(node('trade-auto').disabled,false);
    node('trade-auto').onclick();
    for (const panel of panels) assert.deepEqual(panel.tradePrices,[80,102,95]);
    node('long').onclick();
    for (const panel of panels) assert.deepEqual(panel.tradePrices,[80]);
});
test('market references never become order prices; the Sell ruler can select all remaining shares', async () => {
    const {node,panels,writes}=await ticket();
    node('long').onclick(); node('trade-bracket').onclick();
    assert.deepEqual(panels[0].tradePrices,[80,100]);
    assert.deepEqual(tradeDashes(panels[0]),[[],[24,12]]);
    node('trade-submit').onclick(); await settle();
    assert.deepEqual(writes,[{path:'/v1/trade/orders/market-buy',method:'POST',body:{symbol:'XYZ',qty:200}}]);
    assert.equal(node('trade-size').attributes['aria-hidden'],'true');
    node('reduce').onclick();
    assert.deepEqual(panels[0].tradePrices,[80,99]);
    assert.equal(node('trade-qty').textContent,'6');
    assert.equal(node('trade-percent').textContent,'26.1%');
    assert.equal(node('trade-exit').textContent,'Sell · Market');
    assert.equal(node('percent-30').attributes['aria-pressed'],'true');
    node('percent-50').onclick();
    assert.equal(node('trade-qty').textContent,'11');
    assert.equal(node('percent-50').attributes['aria-pressed'],'true');
    node('trade-ruler').value=node('trade-ruler').max; node('trade-ruler').oninput();
    assert.equal(node('trade-ruler').style['--fraction'],'1');
    assert.equal(node('percent-100').attributes['aria-pressed'],'true');
    assert.equal(node('percent-50').attributes['aria-pressed'],'false');
    assert.equal(node('trade-qty').textContent,'23');
    node('trade-submit').onclick(); await settle();
    assert.deepEqual(writes[1],{path:'/v1/trade/orders/reduce',method:'POST',body:{symbol:'XYZ',position:23,qty:23}});
});

test('buy and sell left endpoints preview and submit the same single share', async () => {
    const {node,writes} = await ticket();
    for (const [mode, estimate, fields] of [
        ['market-buy', '100', {}],
        ['breakout-buy', '102', {buy_stop:'102.00',sell_stop:'95.00'}],
        ['reduce', '99', {position:23}],
    ]) {
        node(mode === 'reduce' ? 'reduce' : 'long').onclick();
        if (mode === 'market-buy') node('trade-bracket').onclick();
        const ruler = node('trade-ruler');
        assert.equal(ruler.hidden,false);
        ruler.value = '0'; ruler.oninput();
        assert.equal(node('trade-qty').textContent, '1');
        assert.equal(node('trade-estimate').textContent, estimate);
        assert.equal(ruler.attributes['aria-valuetext'], '1 share');
        node('trade-submit').onclick(); await settle();
        assert.deepEqual(writes.at(-1), {path:'/v1/trade/orders/'+mode,method:'POST',body:{symbol:'XYZ',qty:1,...fields}});
    }
});

test('single-share positions keep every sell preset at one and no position disables Send', async () => {
    const {node,controller,state,writes} = await ticket();
    const account = quantity => ({...state, orders:[], rows:[{...state.rows[0], orders:[], position:{quantity}}]});
    controller.update(account('1'));
    node('reduce').onclick();
    assert.equal(node('trade-qty').textContent, '1');
    assert.equal(node('trade-percent').textContent, '100%');
    assert.equal(node('trade-ruler').disabled, true);
    assert.equal(node('trade-ruler').hidden, true);
    assert.equal(node('trade-submit').disabled, false);
    for (const percent of [25,30,50,100]) {
        node('percent-'+percent).onclick();
        assert.equal(node('trade-qty').textContent, '1');
        assert.equal(node('trade-percent').textContent, '100%');
    }
    controller.update(account('0'));
    assert.equal(node('trade-qty').textContent, '');
    assert.equal(node('trade-ruler').hidden, true);
    assert.equal(node('trade-submit').disabled, true);
    assert.equal(node('percent-25').disabled, true);
    node('trade-submit').onclick(); await settle();
    assert.deepEqual(writes, []);
});

test('without a trigger, the quote sizes the draft and its last slot without enabling a Stop order', async () => {
    const {node,controller,state,panels,writes} = await ticket();
    controller.update({...state,rows:[],orders:[]});
    controller.view({symbol:'XYZ.US',server_time:Date.parse('2026-10-28T22:00:00Z')/1000,quote:{regular:null}});
    controller.updateQuote({ask:'19.44',bid:'19.40',updated_at:'2026-10-28T22:00:00Z'});
    const ruler = node('trade-ruler');
    node('long').onclick();
    assert.equal(node('trade-qty').textContent,'1020');
    assert.equal(node('trade-estimate').textContent,'19,829');
    assert.equal(ruler.value,'51');
    assert.equal(node('trade-submit').disabled,true);
    assert.deepEqual(panels[0].tradePrices,[]);
    ruler.value=ruler.max; ruler.oninput();
    assert.equal(node('trade-qty').textContent,'2314');
    assert.equal(node('trade-estimate').textContent,'44,984');
    node('trade-bracket').onclick();
    assert.equal(node('trade-qty').textContent,'2314');
    assert.equal(node('trade-submit').disabled,false);
    node('short').onclick();
    assert.equal(node('trade-estimate').textContent,'19,788');
    assert.equal(node('trade-submit').disabled,true);
    controller.updateQuote({ask:null,bid:null,updated_at:'2026-10-28T22:00:01Z'});
    assert.equal(ruler.hidden,true);
    assert.equal(node('trade-estimate').textContent,'');
    assert.equal(node('trade-qty').textContent,'');
    assert.deepEqual(writes,[]);
});

test('the buy amount cap can leave one selectable share or no valid quantity', async () => {
    const {node,controller,state,writes} = await ticket();
    const withLimit = buy_amount => ({...state, limits:{...state.limits, buy_amount}});
    controller.update(withLimit('100'));
    node('long').onclick(); node('trade-bracket').onclick();
    assert.equal(node('trade-qty').textContent, '1');
    assert.equal(node('trade-ruler').hidden, true);
    assert.equal(node('trade-ruler').disabled, true);
    assert.equal(node('trade-submit').disabled, false);
    controller.update(withLimit('99'));
    assert.equal(node('trade-qty').textContent, '');
    assert.equal(node('trade-ruler').disabled, true);
    assert.equal(node('trade-submit').disabled, true);
    node('trade-submit').onclick(); await settle();
    assert.deepEqual(writes, []);
});

test('a single existing Stop takes EMA presets with independent timing and no writes until Send', async () => {
    const {node,controller,writes,panels,drag}=await ticket();
    const timestamp=Date.parse('2026-10-27T14:00:00Z')/1000;
    node('stop').onclick();
    controller.view({symbol:'XYZ.US',server_time:timestamp,quote:{regular:{timestamp,high:102,low:95}},
        trade_reference:{atr20:5,ema10:91,ema20:94,server_time:timestamp,session_close:timestamp+20000,release_at:timestamp+18200}});
    node('ema20').onclick();
    assert.equal(node('close30').classList.contains('active'),true);
    assert.equal(node('trade-qty').textContent,'23');
    assert.equal(node('trade-ruler').disabled,false);
    assert.deepEqual(panels[0].tradePrices,[94]);
    node('ema10').onclick(); node('gtc').onclick();
    assert.deepEqual(panels[1].tradePrices,[91]);
    assert.equal(node('trade-auto').hidden,true);
    drag(panels[0],91,6);
    assert.equal(node('trade-auto').hidden,false);
    node('trade-auto').onclick();
    assert.equal(node('trade-auto').hidden,true);
    assert.deepEqual(panels[1].tradePrices,[91]);
    assert.equal(node('gtc').attributes['aria-pressed'],'true');
    assert.deepEqual(writes,[]);
    node('trade-submit').onclick(); await settle();
    assert.deepEqual(writes,[{path:'/v1/trade/orders/stop-1/stop',method:'PUT',body:{new_stop:'91.00',qty:23,timing:'gtc'}}]);
});

test('ATR below Bid is required before Send and a manual line remains the submitted target', async () => {
    const {node,controller,writes,panels,drag}=await ticket();
    const timestamp=Date.parse('2026-10-27T14:00:00Z')/1000;
    controller.view({symbol:'XYZ.US',server_time:timestamp,quote:{regular:{timestamp,high:102,low:95}},
        trade_reference:{atr20:1,ema10:91,ema20:94,server_time:timestamp,session_close:timestamp+20000,release_at:timestamp+18200}});
    node('stop').onclick(); node('atr').onclick();
    assert.equal(node('trade-submit').disabled,true);
    drag(panels[0],100.9,12);
    assert.equal(node('trade-submit').disabled,false);
    node('trade-submit').onclick(); await settle();
    assert.deepEqual(writes,[{path:'/v1/trade/orders/stop-1/stop',method:'PUT',body:{new_stop:'94.90',qty:23,timing:'gtc'}}]);
});

test('clicking an existing Stop loads its quantity and supports a quantity-only PUT', async () => {
    const {node,panels,writes}=await ticket();
    const host=node('daily-chart');
    for (const type of ['pointerdown','pointerup']) for (const handler of host.listeners[type]) handler({button:0,clientX:100,clientY:140,pointerId:1,target:host,preventDefault(){},stopImmediatePropagation(){}});
    assert.equal(node('trade-qty').textContent,'23');
    assert.equal(node('trade-submit').disabled,true);
    node('trade-ruler').value='0'; node('trade-ruler').oninput();
    assert.equal(node('trade-qty').textContent,'1');
    assert.equal(node('trade-submit').disabled,false);
    assert.deepEqual(panels[0].tradePrices,[80]);
    node('trade-submit').onclick(); await settle();
    assert.deepEqual(writes,[{path:'/v1/trade/orders/stop-1/stop',method:'PUT',body:{new_stop:'80',qty:1}}]);
});
test('dragging an existing stop switches Send to one explicit replacement without a new order', async () => {
    const {node,panels,drag,writes,controller,state}=await ticket();
    const protection={...state.orders[0],parent_order_id:'parent',released_child:true,editable:false};
    controller.update({...state,orders:[protection],rows:[{...state.rows[0],orders:[protection]}]});
    node('long').onclick(); drag(panels[0],80,-10);
    assert.equal(writes.length,0);
    assert.equal(node('trade-ticket').dataset.editing,'stop');
    assert.equal(node('trade-submit').attributes['aria-label'],'Send stop change');
    assert.equal(node('trade-submit').disabled,false);
    for (const panel of panels) {
        assert.deepEqual(panel.tradePrices,[85]);
        assert.deepEqual(tradeDashes(panel),[[24,12]]);
    }
    node('trade-submit').onclick(); await settle();
    assert.deepEqual(writes,[{path:'/v1/trade/orders/stop-1/stop',method:'PUT',body:{new_stop:'85.00',qty:23}}]);
    assert.equal(node('trade-submit').disabled,true);
    for (const panel of panels) assert.deepEqual(tradeDashes(panel),[[]]);
});
test('either line of a pending Buy Stop can be edited and Send keeps only the changed legs', async () => {
    const {node,panels,drag,writes,controller,state}=await ticket();
    const child={...state.orders[0],order_id:'child',parent_order_id:'parent',stop_price:'90',
        status:'AWAITING_PARENT_ORDER',editable:false};
    const replaced={...child,order_id:'old-child',status:'REPLACED',stop_price:'86'};
    const parent={...child,order_id:'parent',parent_order_id:null,stop_price:'106',child_orders:[replaced,child],
        instruction:'BUY',strategy_type:'TRIGGER',status:'WORKING'};
    controller.update({...state,orders:[parent],rows:[{...state.rows[0],position:null,orders:[parent,child]}]});
    drag(panels[1],90,-8);
    assert.equal(node('trade-qty').textContent,'23');
    assert.equal(node('trade-ruler').disabled,true);
    assert.equal(node('trade-ruler').hidden,true);
    assert.equal(node('trade-submit').disabled,false);
    for (const panel of panels) assert.deepEqual(tradeDashes(panel),[[],[24,12]]);
    node('trade-submit').onclick(); await settle();
    assert.deepEqual(writes[0],{path:'/v1/trade/orders/parent/breakout',method:'PUT',body:{sell_stop:'94.00',child_id:'child'}});
    drag(panels[0],106,-8);
    assert.equal(node('trade-auto').hidden,false);
    drag(panels[1],90,-8);
    for (const panel of panels) assert.deepEqual(panel.tradePrices,[110,94]);
    const fetchOrder = globalThis.fetch;
    globalThis.fetch = async (...args) => {
        await fetchOrder(...args);
        return {ok:true,json:async()=>({result:'accepted',replacements:[{old_order_id:'parent',new_order_id:'next-parent'}]})};
    };
    node('trade-submit').onclick(); await settle();
    assert.deepEqual(writes[1],{path:'/v1/trade/orders/parent/breakout',method:'PUT',body:{buy_stop:'110.00',sell_stop:'94.00',child_id:'child'}});
    for (const panel of panels) {
        assert.deepEqual(panel.tradePrices,[110,94]);
        assert.deepEqual(tradeDashes(panel),[[],[]]);
    }
});
test('pending-activation Stops require a position and retain their quantity on direct edits', async () => {
    const {node,panels,drag,writes,controller,state}=await ticket();
    const stop={...state.orders[0],status:'PENDING_ACTIVATION',editable:false};
    const outside={...state,orders:[stop],rows:[{...state.rows[0],position:null,orders:[stop]}]};
    controller.update(outside);
    controller.view({symbol:'XYZ.US',server_time:Date.parse('2026-10-28T22:00:00Z')/1000,quote:{regular:null}});
    drag(panels[0],80,-10);
    assert.equal(node('trade-submit').disabled,true);
    controller.update({...outside,rows:[{...outside.rows[0],position:state.rows[0].position}]});
    drag(panels[0],80,-10);
    assert.equal(node('trade-qty').textContent,'23');
    assert.equal(node('trade-ruler').disabled,false);
    assert.equal(node('trade-submit').disabled,false);
    assert.deepEqual(panels[1].tradePrices,[85]);
    node('trade-submit').onclick(); await settle();
    assert.deepEqual(writes[0],{path:'/v1/trade/orders/stop-1/stop',method:'PUT',body:{new_stop:'85.00',qty:23}});
    const replacement={...stop,order_id:'replacement',stop_price:'85'};
    controller.update({...outside,orders:[replacement],rows:[{...state.rows[0],orders:[replacement]}]});
    drag(panels[1],85,-10);
    assert.equal(node('trade-submit').disabled,false);
    node('trade-submit').onclick(); await settle();
    assert.equal(writes[1].path,'/v1/trade/orders/replacement/stop');
});
test('native range input updates quantity and freezes its scale while dragging through quotes', async () => {
    const {node,controller}=await ticket(); node('long').onclick(); node('trade-bracket').onclick();
    const ruler=node('trade-ruler'),maximum=ruler.max;
    ruler.active=true; ruler.value='17'; ruler.oninput();
    assert.equal(node('trade-qty').textContent,'85');
    controller.updateQuote({ask:'250',bid:'249',updated_at:'2026-10-27T14:00:01Z'});
    assert.equal(ruler.max,maximum);
    assert.equal(node('trade-qty').textContent,'85');
    ruler.value='20'; ruler.oninput();
    assert.equal(node('trade-qty').textContent,'100');
    assert.equal(node('trade-estimate').textContent,'25,000');
    ruler.active=false;
    controller.updateQuote({ask:'250',bid:'249',updated_at:'2026-10-27T14:00:02Z'});
    assert.equal(node('trade-qty').textContent,'100');
    assert.equal(ruler.value,'50');
});
test('inverted manual Stop prices cannot be sent', async () => {
    const {node,panels,drag,writes}=await ticket();
    node('long').onclick(); drag(panels[1],102,44);
    assert.equal(node('trade-submit').disabled,true);
    node('trade-submit').onclick(); await settle();
    assert.deepEqual(writes,[]);
});
test('direct receipts leave the chart clear, cancellation is pending and unknown stays actionable', async () => {
    const {node,controller,notices}=await ticket();
    node('long').onclick(); node('trade-bracket').onclick(); node('trade-submit').onclick(); await settle();
    assert.equal(notices[0].status,'Accepted');
    assert.equal(notices[0].symbol,'XYZ');
    assert.equal(notices[0].instruction,'BUY');
    assert.equal(notices[0].stop_price,null);
    assert.equal(node('trade-feedback').hidden,true);
    await controller.cancel('stop-1');
    assert.equal(notices[1].status,'Canceling');
    assert.equal(notices[1].order.instruction,'SELL');
    globalThis.fetch=async()=>{throw new TypeError('disconnected');};
    node('long').onclick(); node('trade-bracket').onclick(); node('trade-submit').onclick(); await settle();
    assert.equal(notices[2].status,'Unknown');
    assert.equal(node('trade-message').textContent,'Order result unknown');
    assert.equal(node('trade-checked').hidden,false);
});
test('Schwab REST failure explains disabled Send when holdings still have a snapshot', async () => {
    const {node,controller,state}=await ticket();
    node('long').onclick(); node('trade-bracket').onclick();
    assert.equal(node('trade-submit').disabled,false);
    const health = {...state.health, account_initialized:true, orders_initialized:true, schwab_rest:'unavailable'};
    controller.update({...state,health});
    assert.equal(node('trade-submit').disabled,true);
    assert.equal(node('trade-message').textContent,'Schwab unavailable');
    controller.update(state);
    assert.equal(node('trade-message').hidden,true);
});
test('risk amount is an integer while its percentage retains precision', async () => {
    const {node}=await ticket();
    node('long').onclick();
    node('trade-ruler').value='1'; node('trade-ruler').oninput();
    assert.equal(node('trade-risk').textContent,'Risk 6.86% · 35');
});
test('trade ticket shows the rejection reason and current limit', async () => {
    const {node, controller, state} = await ticket();
    controller.update({...state, limits:{buy_amount:'40000',loss:'1750',stop_ratio:'0.12'}});
    node('long').onclick();
    for (const [reason, warning] of [
        ['估算价差风险超过限制', 'Estimated risk exceeds 1,750 USD'],
        ['止损比例超过限制', 'Stop distance exceeds 12%'],
        ['单笔买入金额超过限制', 'Entry amount exceeds 40,000 USD'],
        ['Buy Stop 必须高于 Ask，Sell Stop 必须低于 Bid', 'Buy Stop must be above Ask · Sell Stop must be below Bid'],
        ['必须满足 0 < sell_stop < buy_stop', 'Sell Stop must be below Buy Stop'],
        ['Stop must be positive and below Bid', 'Stop must be positive and below Bid'],
        ['卖出数量超过当前多头持仓', 'Sell quantity exceeds current holdings'],
    ]) {
        globalThis.fetch = async () => ({
            ok: false, status: 422, json: async () => ({result:'error',error:{code:'RISK_LIMIT_EXCEEDED',message:reason}}),
        });
        node('trade-submit').onclick();
        await settle();
        assert.equal(node('trade-message').textContent, warning);
        assert.equal(node('trade-checked').hidden, true);
    }
});
test('trade lines use one physical pixel and a longer dash than Alert on Retina', () => {
    const strokes=[];
    const ctx={setLineDash(value){this.dash=value;},beginPath(){},moveTo(){},lineTo(){},stroke(){strokes.push([this.lineWidth,this.dash]);}};
    const target={useBitmapCoordinateSpace:fn=>fn({context:ctx,bitmapSize:{width:800,height:800},horizontalPixelRatio:2,verticalPixelRatio:2})};
    horizontalLines(()=>[{y:10,color:'blue'},{y:20,color:'black',dash:'alert'},{y:30,color:'red',dash:'trade'}]).draw(target);
    assert.deepEqual(strokes,[[1,[]],[2,[12,12]],[1,[24,12]]]);
});

test('spread warning uses the module strict threshold and browse content stays empty', async () => {
    const {node,controller}=await ticket();
    assert.equal(node('trade-qty').textContent,'');
    assert.equal(node('trade-estimate').textContent,'');
    controller.updateQuote({ask:'100.5',bid:'100',updated_at:'2026-10-27T14:00:01Z'});
    assert.equal(node('trade-spread-percent').textContent,'0.50%');
    assert.equal(node('trade-spread-value').textContent,'0.50');
    assert.equal(node('trade-spread-percent').classList.contains('spread-wide'),false);
    assert.equal(node('trade-spread-percent').title,'');
    controller.updateQuote({ask:'100.51',bid:'100',updated_at:'2026-10-27T14:00:02Z'});
    assert.equal(node('trade-spread-percent').classList.contains('spread-wide'),true);
    assert.equal(node('trade-spread-percent').title,'Bid–ask spread 0.51% exceeds 0.5%');
    node('long').onclick();
    assert.equal(node('trade-submit').disabled,false);
    assert.equal(node('trade-feedback').hidden,true);
});

test('explicit quote refresh uses REST for the current symbol and keeps the order draft', async () => {
    const {node, controller, panels, drag} = await ticket();
    node('long').onclick();
    drag(panels[0], 102, -4);
    const submittedPrices = panels[0].axes.map(axis => axis.options.price);
    const oldQuote = {ask:'100',bid:'99',updated_at:'2026-10-27T14:00:00Z'};
    const requests = [];
    globalThis.fetch = async (path, options) => {
        requests.push([path,options.method]);
        return {ok:true,json:async()=>({ask:'101',bid:'100',updated_at:'2026-10-27T14:00:01Z'})};
    };
    await controller.refreshQuote(true);
    controller.updateQuote(oldQuote);
    assert.deepEqual(requests,[['/v1/trade/quote?symbol=XYZ.US&refresh=1','GET']]);
    assert.equal(node('trade-ask').textContent,'101.00');
    assert.equal(node('trade-bid').textContent,'100.00');
    assert.deepEqual(panels[0].axes.map(axis => axis.options.price),submittedPrices);
});


test('flat Short defaults to paired stops, re-entry resets the toggle, Send mirrors actual sides', async () => {
    const {node,controller,state,writes,panels} = await ticket();
    assert.equal(node('short').disabled,true);
    controller.update({...state,rows:[],orders:[]});
    assert.equal(node('trade-manage').classList.contains('trade-inactive'),true);
    node('short').onclick();
    assert.deepEqual(panels[0].tradePrices,[95,102]);
    node('trade-bracket').onclick();
    assert.equal(node('trade-bracket').attributes['aria-checked'],'false');
    assert.equal(node('trade-exit').textContent,'Market');
    assert.equal(node('trade-levels').hidden,true);
    assert.equal(node('day').disabled,true);
    assert.equal(node('trade-risk').textContent,'');
    assert.deepEqual(panels[0].tradePrices,[99]);
    node('short').onclick(); node('short').onclick();
    assert.equal(node('trade-exit').textContent,'');
    assert.equal(node('trade-levels').hidden,false);
    assert.equal(node('trade-bracket').attributes['aria-checked'],'true');
    assert.deepEqual(writes,[]);
    node('trade-submit').onclick(); await settle();
    assert.deepEqual(writes[0],{path:'/v1/trade/orders/breakout-short',method:'POST',
        body:{symbol:'XYZ',qty:210,sell_stop:'95.00',buy_stop:'102.00'}});
    node('short').onclick(); node('trade-bracket').onclick(); node('trade-submit').onclick(); await settle();
    assert.equal(writes[1].path,'/v1/trade/orders/market-short');
    assert.deepEqual(Object.keys(writes[1].body),['symbol','qty']);
});

test('short BE, ATR, EMA and cover use signed positions and independent Stop timing', async () => {
    const {node,controller,state,writes,panels} = await ticket();
    controller.update({...state,rows:[{...state.rows[0],orders:[],position:{quantity:'-23',average_price:'103'}}],orders:[]});
    const timestamp=Date.parse('2026-10-27T14:00:00Z')/1000;
    controller.view({symbol:'XYZ.US',server_time:timestamp,quote:{regular:{timestamp,high:102,low:95}},
        trade_reference:{atr20:6,ema10:104,ema20:105,server_time:timestamp,session_close:timestamp+20000,release_at:timestamp+18200}});
    assert.equal(node('long').disabled,true);
    assert.equal(node('trade-manage').classList.contains('cover'),true);
    node('stop').onclick();
    assert.deepEqual(panels[0].tradePrices,[101.6]);
    assert.equal(node('trade-exit').textContent,'Cover · 101.60');
    assert.equal(node('trade-pnl-percent').textContent,'+1.36%');
    assert.equal(node('trade-pnl').textContent,'+32');
    assert.ok(node('trade-pnl').classList.contains('positive'));
    node('ema20').onclick();
    assert.equal(node('close30').attributes['aria-pressed'],'true');
    node('be').onclick();
    assert.equal(node('gtc').attributes['aria-pressed'],'true');
    assert.deepEqual(panels[0].tradePrices,[103]);
    assert.equal(node('trade-pnl').textContent,'0');
    assert.equal(node('trade-pnl-percent').textContent,'0.00%');
    assert.deepEqual(writes,[]);
    node('trade-submit').onclick(); await settle();
    assert.deepEqual(writes[0].body,{symbol:'XYZ',qty:23,price:'103.00',timing:'gtc',position:-23});
    node('reduce').onclick();
    assert.deepEqual(panels[0].tradePrices,[100]);
    node('percent-100').onclick(); node('trade-submit').onclick(); await settle();
    assert.deepEqual(writes[1].body,{symbol:'XYZ',position:-23,qty:23});
});

test('multiple Stops require choosing a specific line, never consolidate implicitly', async () => {
    const {node,controller,state,writes,panels,pointer} = await ticket();
    const orders=[{...state.orders[0],quantity:'10'},{...state.orders[0],order_id:'stop-2',quantity:'13',stop_price:'82'}];
    controller.update({...state,orders,rows:[{...state.rows[0],orders,position:{quantity:'23',average_price:'91'}}]});
    node('stop').onclick();
    assert.equal(node('be').disabled,true);
    assert.equal(node('trade-submit').disabled,true);
    assert.equal(node('trade-pnl').textContent,'');
    pointer(panels[0],'pointerdown',136);
    pointer(panels[0],'pointermove',126);
    assert.equal(node('trade-pnl-percent').textContent,'-4.40%');
    assert.equal(node('trade-pnl').textContent,'-52');
    pointer(panels[0],'pointerup',126);
    assert.ok(node('trade-pnl').classList.contains('negative'));
    node('be').onclick();
    assert.deepEqual(panels[1].tradePrices,[80,91]);
    node('trade-submit').onclick(); await settle();
    assert.deepEqual(writes,[{path:'/v1/trade/orders/stop-2/stop',method:'PUT',body:{new_stop:'91.00',qty:13,timing:'gtc'}}]);
});


test('switching symbols, stale positions and unknown writes cannot replay market drafts', async () => {
    const {node,controller,state,writes} = await ticket();
    node('long').onclick(); node('trade-bracket').onclick();
    controller.setSymbol('ABC.US'); await settle();
    assert.equal(node('trade-submit').disabled,true);
    node('short').onclick();
    assert.equal(node('trade-bracket').attributes['aria-checked'],'true');
    controller.setSymbol('XYZ.US'); await settle();
    node('reduce').onclick();
    controller.update({...state,rows:[]});
    node('trade-submit').onclick(); await settle();
    assert.deepEqual(writes,[]);
    node('short').onclick(); node('trade-bracket').onclick();
    let count=0;
    globalThis.fetch=async()=>{count++; throw new Error('unknown');};
    node('trade-submit').onclick(); await settle();
    node('trade-submit').onclick(); await settle();
    assert.equal(count,1);
    assert.equal(node('trade-submit').disabled,true);
});

test('pending short leg edits use buy_stop for cover and preserve the selected parent', async () => {
    const {node,controller,state,writes,panels,drag} = await ticket();
    const child={...state.orders[0],order_id:'child',parent_order_id:'parent',stop_price:'103',instruction:'BUY_TO_COVER',
        status:'AWAITING_PARENT_ORDER',editable:false};
    const parent={...child,order_id:'parent',parent_order_id:null,stop_price:'95',child_orders:[child],
        instruction:'SELL_SHORT',strategy_type:'TRIGGER',status:'WORKING'};
    controller.update({...state,orders:[parent],rows:[{...state.rows[0],position:null,orders:[parent]}]});
    drag(panels[0],95,4);
    node('day').onclick();
    assert.deepEqual(panels[1].tradePrices,[93,102]);
    node('trade-submit').onclick(); await settle();
    assert.deepEqual(writes[0],{path:'/v1/trade/orders/parent/breakout',method:'PUT',
        body:{sell_stop:'93.00',buy_stop:'102.00',child_id:'child'}});
});

test('Fills uses NY executions, includes canceled partials and counts nested orders once', () => {
    const fill = (time, price, quantity) => ({time,price,quantity});
    const child = {order_id:'2',supported_asset:true,instruction:'SELL',status:'CANCELED',child_orders:[],executions:[
        fill('2026-10-28T03:59:00Z','11','1'),fill('2026-10-28T04:00:00Z','15','3')]};
    const parent = {...child,order_id:'1',instruction:'BUY',status:'FILLED',child_orders:[child],executions:[
        fill('2026-10-27T04:00:00Z','10','3'),fill('2026-10-27T04:01:00Z','12','1')]};
    assert.equal(todayFills([{...child,supported_asset:false}],'2026-10-27').length,0);
    const rows = todayFills([child,parent],'2026-10-27');
    assert.deepEqual(rows.map(r=>[r.order.order_id,r.qty,r.price,r.amount]),[['2',1,11,11],['1',4,10.5,42]]);
    assert.equal(rows[1].legs[0].price,'12');
    assert.equal(todayFills([parent],'2026-10-28')[0].amount,45);
});

test('Live needs a current socket, fresh snapshots after subscription and a recent stream message', () => {
    const now = Date.parse('2026-10-27T14:00:00Z');
    const ago = seconds => new Date(now-seconds*1000).toISOString();
    const state = {account_updated_at:ago(3),orders_updated_at:ago(5),health:{auth_status:'valid',schwab_stream:'connected',
        schwab_rest:'connected',subscribed_at:ago(8),last_stream_message:ago(1)}};
    assert.equal(tradeHealth(state,true,now),'Live');
    assert.equal(tradeHealth(state,false,now),'Offline');
    assert.equal(tradeHealth({...state,orders_updated_at:ago(9)},true,now),'Syncing');
    assert.equal(tradeHealth({...state,account_updated_at:ago(16)},true,now),'Delayed');
    state.health.last_stream_message=ago(41);
    assert.equal(tradeHealth(state,true,now),'Delayed');
    state.health.auth_status='auth_required';
    assert.equal(tradeHealth(state,true,now),'Offline');
});

test('one 5s card per order, no trigger as fill price, no downgrade on a late receipt', async t => {
    const {node}=await ticket();
    t.mock.timers.enable({apis:['setTimeout']});
    const cards=new Set();
    node('trade-toasts').prepend=el=>cards.add(el);
    document.createElement=()=>({dataset:{},replaceChildren(...items){this.items=items;},remove(){cards.delete(this);}});
    const feedback=new TradeFeedback();
    const order = {order_id:'1',symbol:'ABC',instruction:'BUY',status:'WORKING',quantity:'4',stop_price:'11'};
    feedback.notice({order_id:'1',order,status:'Accepted'});
    t.mock.timers.tick(4000);
    feedback.notice({order_id:'1',order,status:'Filled'});
    feedback.notice({order_id:'1',order,status:'Accepted'});
    t.mock.timers.tick(4999);
    assert.equal(cards.size,1);
    const [card]=cards;
    assert.deepEqual(card.items.map(n=>n.textContent),['ABC','Buy','4','Filled']);
    t.mock.timers.tick(1);
    assert.equal(cards.size,0);
    feedback.notice({order_id:'4',order:null,symbol:null,status:'Filled'});
    feedback.notice({order_id:'4',symbol:'ABC',instruction:'BUY',quantity:'4',stop_price:'11',status:'Accepted'});
    const [early]=cards;
    assert.deepEqual(early.items.map(n=>n.textContent),['ABC','Buy','4','Filled']);
    node('trade-fills-list').querySelectorAll=()=>[];
    node('trade-fills-list').replaceChildren=()=>{};
    node('trade-fills-list').append=()=>{};
    feedback.update({health:{},orders_updated_at:new Date().toISOString(),orders:[{...order,order_id:'4',status:'FILLED',
        child_orders:[],executions:[{quantity:'4',price:'11.25',time:'2026-10-27T14:00:00Z'}]}]},true);
    assert.deepEqual(early.items.map(n=>n.textContent),['ABC','Buy','4 @ 11.25','Filled']);
    for (const order_id of ['1','2','3']) feedback.notice({order_id,status:'Working'});
    assert.equal(cards.size,2);
    t.mock.timers.tick(5000);
    assert.equal(cards.size,0);
});

test('Q comparison hides Schwab quotes and restores intraday last-price slot without clearing draft state', async () => {
    const { controller, node, panels } = await ticket();
    assert.equal(node('trade-quotes').hidden, false);
    assert.equal(node('intraday-last-price').hidden, true);
    panels[0].comparing = panels[1].comparing = true;
    controller.render();
    assert.equal(node('trade-quotes').hidden, true);
    assert.equal(node('intraday-last-price').hidden, false);
    panels[0].comparing = panels[1].comparing = false;
    controller.render();
    assert.equal(node('trade-quotes').hidden, false);
    assert.equal(node('intraday-last-price').hidden, true);
});

test('stop executions and selected fills share read-only lines outside editing and autoscale', async () => {
    const {controller, state, panels, node, drag, key, writes} = await ticket();
    const fills = [
        {order:{order_id:'s',symbol:'XYZ',order_type:'STOP',instruction:'SELL'},price:88.25},
        {order:{order_id:'b',symbol:'XYZ',order_type:'STOP',instruction:'BUY'},price:100},
        {order:{order_id:'c',symbol:'XYZ',order_type:'MARKET',instruction:'SELL'},price:99},
    ];
    state.rows[0].trades = [{order_id:'s',side:'SELL',price:'88.25'},{order_id:'b',side:'BUY',price:'100'}];
    const editing = [];
    controller.onEditing = active => editing.push(active);
    controller.update(state,fills);
    for (const panel of panels) {
        assert.deepEqual(panel.tradePrices,[80]);
        assert.equal(panel.axes.length,1);
        assert.equal(panel.primitives[0].priceAxisPaneViews().length,1);
        assert.equal(panel.primitives[0].hitTest(0,300-88.25*2),null);
        assert.deepEqual(tradeDashes(panel),[[],[]]);
    }
    controller.previewFill('s');
    assert.equal(tradeDashes(panels[0]).length,2);
    controller.previewFill('b');
    assert.equal(tradeDashes(panels[1]).length,3);
    node('reduce').onclick();
    assert.equal(editing.at(-1),true);
    assert.equal(tradeDashes(panels[0]).length,panels[0].tradePrices.length);
    assert.equal(panels[0].axes.length,panels[0].tradePrices.length);
    key('Escape');
    assert.equal(editing.at(-1),false);
    drag(panels[0],80,0);
    assert.equal(editing.at(-1),true);
    assert.equal(panels[1].scale.autoScale,true);
    assert.deepEqual(writes,[]);
});

test('trade editing clears alert selection and suppresses chart gestures until exit', async () => {
    const {controller, node, key, panels, writes} = await ticket();
    const alerts = new AlertController([], ()=>'XYZ.US', ()=>'monitor', ()=>{});
    controller.onEditing = editing => alerts.setTradeEditing(editing);
    alerts.choose('alert-1');
    node('long').onclick();
    assert.equal(alerts.selected,'');
    for (const panel of panels) assert.equal(alerts.symbol(panel),'');
    key('Backspace');
    key('Escape');
    for (const panel of panels) assert.equal(alerts.symbol(panel),'XYZ.US');
    assert.deepEqual(writes,[]);
});
