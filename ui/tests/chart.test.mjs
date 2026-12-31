import test from 'node:test';
import assert from 'node:assert/strict';

// Exercise Panel's event handling; rendering and gesture layout are checked in the real browser.
const nodes = new Map();
function node(id) {
    if (!nodes.has(id)) nodes.set(id, {
        textContent: '', style: {}, dataset: {}, listeners: {}, hidden: false,
        classList: { toggle() {}, remove() {} },
        addEventListener(type, handler) { this.listeners[type] = handler; },
        querySelector(selector) { return node(id + selector); },
    });
    return nodes.get(id);
}
globalThis.document = { getElementById: node, addEventListener() {} };
globalThis.ResizeObserver = class { observe() {} };

function chart(_host, chartOptions) {
    const series = [], panes = [0, 1].map(() => ({
        setStretchFactor() {}, getHeight: () => 240, getHTMLElement: () => null, attachPrimitive() {},
    }));
    const timeOptions = { ...chartOptions.timeScale };
    const scale = {
        getVisibleRange: () => null, scrollPosition: () => 0, scrollToPosition() {},
        scrollToRealTime() {}, getVisibleLogicalRange: () => null,
        options: () => timeOptions, applyOptions: options => Object.assign(timeOptions, options), subscribeVisibleLogicalRangeChange() {},
    };
    return {
        addCustomSeries(_view, options) { return this.addSeries('candle', options); },
        addSeries(kind, options) {
            const item = { kind, options: () => options, rows: [], priceLines: [], applyOptions(next) { Object.assign(options, next); }, coordinateToPrice: y => y / 10,
                seriesType() { return kind === 'candle' ? 'Custom' : kind; },
                attachPrimitive() {},
                createPriceLine(options) {
                    const line = { options: { ...options }, applyOptions(next) { Object.assign(this.options, next); } };
                    this.priceLines.push(line); return line;
                },
                removePriceLine(line) { this.priceLines.splice(this.priceLines.indexOf(line), 1); },
                data() {
                    // Match the public library's field order and omission of whitespace.
                    return this.rows.filter(row => this.kind === 'candle' || row.value !== undefined).map(row =>
                        this.kind === 'candle' ? { open: row.open, high: row.high, low: row.low, close: row.close, time: row.time }
                            : { value: row.value, time: row.time, ...(row.color ? { color: row.color } : {}) });
                },
                setData(data) { this.rows = data; },
                update(row, historicalUpdate = false) {
                    const index = this.rows.findIndex(item => item.time === row.time);
                    if (index < 0) this.rows.push(row); else this.rows[index] = row;
                },
            };
            series.push(item);
            return item;
        },
        panes: () => panes, priceScale: () => ({ width: () => 55, applyOptions() {} }), timeScale: () => scale,
        applyOptions() {},
        options: () => ({ crosshair: { mode: 0, vertLine: { visible: true }, horzLine: { visible: true } } }),
        subscribeCrosshairMove(handler) { this.crosshair = handler; }, subscribeClick(handler) { this.click = handler; },
        move(time, mouse = false, y = 88, paneIndex = 0) {
            const seriesData = new Map();
            for (const item of series) {
                const row = item.rows.find(row => row.time === time);
                if (row) seriesData.set(item, row);
            }
            this.crosshair({ time, seriesData, point: { x: 100, y }, paneIndex, sourceEvent: mouse ? {} : undefined });
        },
        // The real programmatic API updates the crosshair without emitting a move event.
        setCrosshairPosition(price, time, series) { this.crosshairTime = time; this.crosshairPrice = price; this.crosshairSeries = series; },
        clearCrosshairPosition() { this.crosshairTime = undefined; this.crosshairPrice = undefined; },
    };
}
globalThis.window = { addEventListener() {}, LightweightCharts: {
    createChart: chart, ColorType: { Solid: 0 }, CrosshairMode: { Normal: 0 }, LineStyle: { LargeDashed: 3 },
    customSeriesDefaultOptions: {}, LineSeries: 'line', HistogramSeries: 'volume',
} };
const { Panel, linkTradingDay } = await import('../public/chart.js');

const at = value => Date.parse(value) / 1000;
const first = at('2026-10-01T13:30:00Z'), latest = at('2026-10-02T13:30:00Z');
const row = (time, volume) => ({ time, open: 10, high: 12, low: 9, close: 11, volume, turnover: volume == null ? null : volume * 10 });
const snapshot = (bars, active = null) => ({ revision: 1, bars, active, indicators: {}, indicator_preview: {} });
const readout = panel => [node(panel.id + '-turnover').textContent, node(panel.id + '-volume-comparison').textContent];

test('trade candle selection consumes the click before day link, and rejects volume or blank space', () => {
    const panel = new Panel('intraday',false);
    panel.candles.priceToCoordinate = price => 200-price*10;
    const bar = row(first,100), seriesData = new Map([[panel.candles,bar]]);
    const snaps=[], linked=[];
    panel.onTradeCandle = candle => { snaps.push(candle); return true; };
    panel.onSelect = candle => linked.push(candle.time);
    const click = (y,paneIndex) => panel.chart.click({seriesData,point:{x:100,y},paneIndex});
    click(90,0);
    click(55,0);
    click(90,1);
    assert.deepEqual(snaps,[bar,undefined,undefined]);
    assert.deepEqual(linked,[]);
    panel.onTradeCandle = () => false;
    click(90,0);
    assert.deepEqual(linked,[first]);
});

test('Daily uses one fixed percentage scale across symbols and horizontal zoom', () => {
    const panel = new Panel('fixed-scale', true);
    const closed = row(first, 100);
    panel.render(snapshot([closed], { ...row(latest, 100), close: 17 }));
    const range = () => panel.candles.options().autoscaleInfoProvider(() => null).priceRange;
    const closeTo = (actual, expected) => assert.ok(Math.abs(actual - expected) < 1e-9, `${actual} ≈ ${expected}`);
    const verifyScale = anchor => {
        const { minValue, maxValue } = range();
        const span = maxValue - minValue;
        closeTo((anchor - minValue) / span, .75);
        closeTo((panel.chart.panes()[0].getHeight() - 1) * .01 * anchor / span, 8);
    };
    verifyScale(closed.close);

    const initial = range();
    panel.chart.timeScale().applyOptions({ barSpacing: 6 });
    assert.deepEqual(range(), initial);

    const higher = { ...closed, open: 200, high: 240, low: 180, close: 220 };
    panel.chart.panes()[0].getHeight = () => 1200;
    panel.render(snapshot([higher]));
    verifyScale(higher.close);
    assert.ok(range().minValue < 0);
});

test('both panels restore the shared spacing on Reset and a new chart target', () => {
    for (const daily of [true, false]) {
        const panel = new Panel(daily ? 'daily-spacing' : 'intraday-spacing', daily);
        const scale = panel.chart.timeScale();
        assert.equal(scale.options().barSpacing, 4.5);
        assert.equal(scale.options().minBarSpacing, 4.5);
        scale.applyOptions({ barSpacing: 7 });
        panel.resetLatest();
        assert.equal(scale.options().barSpacing, 4.5);
        scale.applyOptions({ barSpacing: 8 });
        panel.reset('new-target', snapshot([row(first, 100)]));
        assert.equal(scale.options().barSpacing, 4.5);
    }
});

test('Scan price axis follows the latest quote source without changing candles', () => {
    const panel = new Panel('sessions', true);
    panel.render(snapshot([row(first, 100)]));
    const bars = panel.candles.data();
    const pre = { latest: { last_price: 16.5, trade_session: 'Pre' } };
    panel.setQuotePrice(pre);
    const [marker] = panel.candles.priceLines;
    assert.equal(panel.candles.priceLines.length, 1);
    assert.equal(marker.options.axisLabelColor, '#e4b400');
    assert.equal(marker.options.axisLabelTextColor, '#171b20');
    assert.ok(marker.options.axisLabelVisible);
    assert.equal(marker.options.lineVisible, false);
    assert.equal(panel.candles.options().lastValueVisible, false);
    const fixedRange = panel.candles.options().autoscaleInfoProvider(() => ({ priceRange: { minValue: 10, maxValue: 12 } }));
    assert.ok(fixedRange.priceRange.maxValue < 16.5);
    pre.latest.last_price = 17;
    panel.setQuotePrice(pre);
    assert.equal(marker.options.price, 17);
    panel.setQuotePrice({ latest: { last_price: 13, prev_close: 12, trade_session: 'Intraday' } });
    assert.deepEqual(panel.candles.priceLines, [marker]);
    assert.equal(marker.options.price, 13);
    assert.equal(marker.options.axisLabelColor, '#26a69a');
    assert.equal(marker.options.axisLabelTextColor, '#ffffff');
    panel.setQuotePrice({ latest: { last_price: 11, prev_close: 12, trade_session: 'Intraday' } });
    assert.equal(marker.options.axisLabelColor, '#ef5350');
    panel.setQuotePrice({ latest: null });
    assert.equal(panel.candles.priceLines.length, 0);
    assert.equal(panel.candles.options().lastValueVisible, true);
    panel.setQuotePrice({ latest: { last_price: 8.75, trade_session: 'Post' } });
    const [post] = panel.candles.priceLines;
    assert.equal(post.options.axisLabelColor, '#2962ff');
    assert.equal(post.options.axisLabelTextColor, '#ffffff');
    assert.deepEqual(panel.candles.options().autoscaleInfoProvider(() => ({ priceRange: { minValue: 10, maxValue: 12 } })), fixedRange);
    assert.deepEqual(panel.candles.data(), bars);
    panel.reset('another-symbol');
    assert.equal(panel.candles.priceLines.length, 0);
    assert.equal(panel.candles.options().lastValueVisible, true);
});

test('Monitor Daily and Intraday use the latest extended quote without replacing candles or volume', () => {
    for (const daily of [true, false]) {
        const panel = new Panel(daily ? 'monitor-daily-session' : 'monitor-intraday-session', daily);
        panel.render(snapshot([row(first, 100)]));
        const candles = panel.candles.data(), volume = panel.volume.data();
        const quote = { latest: { last_price: 16.5, trade_session: 'Pre' } };
        panel.setQuotePrice(quote, true);
        const [marker] = panel.candles.priceLines;
        assert.equal(marker.options.price, 16.5);
        assert.equal(marker.options.axisLabelColor, '#e4b400');
        panel.setQuotePrice({ latest: { last_price: 9, trade_session: 'Post' } }, true);
        assert.equal(marker.options.price, 9);
        assert.equal(marker.options.axisLabelColor, '#2962ff');
        panel.setQuotePrice({ latest: { last_price: 2.3, trade_session: 'Overnight' } }, true);
        assert.equal(marker.options.price, 2.3);
        assert.equal(marker.options.axisLabelColor, '#000000');
        assert.equal(marker.options.axisLabelTextColor, '#ffffff');
        panel.setQuotePrice({ latest: { last_price: 11, trade_session: 'Intraday' } }, true);
        assert.equal(panel.candles.priceLines.length, 0);
        assert.equal(panel.candles.options().lastValueVisible, true);
        panel.setQuotePrice(quote, true);
        panel.setQuotePrice({ latest: null }, true);
        assert.equal(panel.candles.priceLines.length, 0);
        assert.deepEqual(panel.candles.data(), candles);
        assert.deepEqual(panel.volume.data(), volume);
    }
});

test('hovered closed volume survives quote updates and refreshes from the same candle', () => {
    const panel = new Panel('hover', true);
    const format = panel.volume.options().priceFormat.formatter;
    assert.equal(format(1_380_000), '1.4M');
    assert.equal(format(12_000_000), '12.0M');
    const firstBar = { ...row(first, 100), turnover_comparison: { average: 795, samples: 5, percent: 125.8 } };
    const comparisonValue = node(panel.id + '-volume-comparison');
    panel.render(snapshot([firstBar, row(latest, 200)], row(latest + 300, 300)));
    panel.chart.move(first, true);
    assert.deepEqual(readout(panel), ['1.0K', '125%']);
    assert.equal(comparisonValue.dataset.aboveAverage, 'true');
    panel.render({ revision: 1, active: row(latest + 300, 400), indicator_preview: {} });
    assert.deepEqual(readout(panel), ['1.0K', '125%']);
    assert.equal(comparisonValue.dataset.aboveAverage, 'true');
    const correctedBar = { ...row(first, 150), turnover_comparison: { average: 1488, samples: 5, percent: 100.8 } };
    panel.render(snapshot([correctedBar, row(latest, 200)], row(latest + 300, 400)));
    assert.deepEqual(readout(panel), ['1.5K', '100%']);
    assert.equal(comparisonValue.dataset.aboveAverage, 'false');
    node(panel.id + '-chart').listeners.mouseleave();
    assert.deepEqual(readout(panel), ['4.0K', '—']);
    assert.equal(comparisonValue.dataset.aboveAverage, 'false');
});

test('price remains linked without a matching date; time and price clear independently', () => {
    const daily = new Panel('independent-daily', true), intraday = new Panel('independent-intraday', false);
    daily.render(snapshot([row(first, 1000), row(latest, 2000)]));
    intraday.render(snapshot([row(latest, 30)]));
    const link = linkTradingDay(daily, intraday);
    daily.chart.move(first, true);
    assert.equal(intraday.chart.crosshairTime, undefined);
    assert.equal(intraday.candles.priceLines.length, 1);
    const priceLine = intraday.candles.priceLines[0];
    assert.equal(priceLine.options.price, 8.8);
    assert.deepEqual(readout(intraday), ['300.0', '—']);
    daily.chart.move(first, true, 93);
    assert.equal(intraday.candles.priceLines[0], priceLine);
    assert.equal(priceLine.options.price, 9.3);
    // Matching time still reaches the chart even when the price is outside its scale.
    daily.chart.move(latest, true, 400);
    assert.equal(intraday.candles.priceLines.length, 0);
    assert.equal(intraday.chart.crosshairTime, latest);
    assert.equal(intraday.chart.crosshairPrice, 40);
    daily.chart.move(first, true, 75, 1);
    assert.equal(intraday.chart.crosshairTime, undefined);
    assert.equal(intraday.volume.priceLines[0].options.price, 7.5);
    node(daily.id + '-chart').listeners.mouseleave();
    assert.equal(intraday.volume.priceLines.length, 0);
    daily.chart.move(undefined, true, 91);
    assert.equal(intraday.candles.priceLines[0].options.price, 9.1);
    link.clear();
    assert.equal(intraday.candles.priceLines.length, 0);
    assert.equal(intraday.chart.crosshairTime, undefined);
});

test('hovered active volume updates and an unknown volume stays absent', () => {
    const panel = new Panel('active', false);
    panel.render(snapshot([row(first, 100)], row(latest, 200)));
    panel.chart.move(latest, true);
    panel.render({ revision: 1, active: row(latest, 250), indicator_preview: {} });
    assert.deepEqual(readout(panel), ['2.5K', '—']);
    panel.render({ revision: 1, active: row(latest, null), indicator_preview: {} });
    assert.deepEqual(readout(panel), ['—', '—']);
});

test('linked crosshair volume follows the peer candle and clears to each latest candle', () => {
    const daily = new Panel('linked-daily', true), intraday = new Panel('linked-intraday', false);
    daily.render(snapshot([row(first, 1000), row(latest, 2000)]));
    intraday.render(snapshot([row(first, 10), row(first + 300, 20), row(latest, 30)]));
    linkTradingDay(daily, intraday);
    daily.chart.move(first, true);
    assert.deepEqual(readout(daily), ['10.0K', '—']);
    assert.deepEqual(readout(intraday), ['100.0', '—']);
    assert.equal(intraday.chart.crosshairPrice, 8.8);
    assert.equal(intraday.chart.crosshairTime, first);
    assert.equal(intraday.chart.crosshairSeries, intraday.candles);
    intraday.render({ revision: 1, active: row(latest + 300, 40), indicator_preview: {} });
    assert.deepEqual(readout(intraday), ['100.0', '—']);
    assert.equal(intraday.chart.crosshairPrice, 8.8);
    node(daily.id + '-chart').listeners.mouseleave();
    assert.deepEqual(readout(daily), ['20.0K', '—']);
    assert.deepEqual(readout(intraday), ['400.0', '—']);
    assert.equal(intraday.chart.crosshairPrice, undefined);
    intraday.chart.move(first + 300, true, 103);
    assert.deepEqual(readout(daily), ['10.0K', '—']);
    assert.deepEqual(readout(intraday), ['200.0', '—']);
    assert.equal(daily.chart.crosshairPrice, 10.3);
    assert.equal(daily.chart.crosshairTime, first);
    intraday.chart.move(first + 300, false, 110);
    assert.equal(daily.chart.crosshairPrice, 10.3);
    intraday.chart.move(first + 300, true, 75, 1);
    assert.equal(daily.chart.crosshairPrice, 7.5);
    assert.equal(daily.chart.crosshairSeries, daily.volume);
});

test('Scan refreshes Alpaca windows independently of Massive Daily', async () => {
    const { ChartHistory } = await import('../public/chart-history.js');
    const history = new ChartHistory();
    history.use('scan', 'day');
    const daily = { revision: 2, bars: [] };
    const intraday = { revision: 5, bars: [] };
    const snapshot = history.receive('scan', {
        symbol: 'AAON.US', history_id: 'day', charts: { '1d': daily, '5m': intraday, '1h': intraday },
        status: { warnings: { '5m': 'missing' } },
    });
    history.invalidate('scan', 2, { 'OTHER.US': 6 });
    assert.equal(snapshot.charts['1h'], intraday);
    history.invalidate('scan', 2, { 'AAON.US': 6 });
    history.receive('scan', { symbol: 'AAON.US', history_id: 'day', charts: { '1h': intraday }, status: {} }, true);
    assert.deepEqual(snapshot.charts, { '1d': daily });
    assert.deepEqual(snapshot.warnings, {});
    history.use('scan', 'older day');
    assert.equal(history.get('scan', 'AAON.US'), undefined);
});

for (const daily of [true, false]) test(`Q swaps ${daily ? 'Daily' : 'Intraday'} during a drag and restores the panned date`, async () => {
    const { ChartViewport } = await import('../public/chart-viewport.js');
    const panel = new Panel('comparison', daily);
    const scale = panel.chart.timeScale();
    let offset = -1;
    scale.scrollPosition = () => offset;
    scale.scrollToPosition = value => { offset = value; };
    scale.getVisibleLogicalRange = () => ({ from: panel.rows.length + offset - 3, to: panel.rows.length + offset - 1 });
    const stock = snapshot([0,1,2,3,4,5].map(n => row(first + n * 86400, 10)));
    const index = snapshot([-2,-1,0,1,2,3,4,5,6].map(n => row(first + n * 86400, 99)));
    const viewport = new ChartViewport(panel, {}, () => {});
    viewport.scheduleWindow = () => {};
    viewport.key = 'stock'; viewport.target = { symbol: 'A.US' };
    viewport.receive(stock);
    offset = -1;
    panel.dailyView?.preview();
    node('comparison-chart').listeners.pointerdown({ button: 0, isPrimary: true, pointerId: 7 });
    viewport.compare(index);
    assert.equal(panel.rows.at(-1).volume, 99);
    assert.equal(offset, -2);
    assert.equal(viewport.receive({ ...stock, revision: 2 }), false);
    offset -= 1;
    viewport.compare();
    assert.equal(offset, -2);
    assert.equal(viewport.pointer, 7);
    assert.equal(panel.rows.at(-1).volume, 10);
    assert.equal(panel.comparing, false);
    if (!daily) return;
    assert.equal(panel.dailyView.isPreviewing, true);
    panel.dailyView.restore();
    assert.equal(panel.dailyView.isPreviewing, false);
});

test('explicit shares volume_mode renders volume histogram and label without affecting turnover symbols', () => {
    const panel = new Panel('index-vol', false);
    const equityBar = { ...row(first, 100), turnover: 1500, turnover_comparison: { average: 1000, samples: 5, percent: 150 } };
    panel.render(snapshot([equityBar]), true);
    assert.equal(node('index-vol-volume-title').textContent, 'Dollar Vol');
    assert.equal(panel.volume.data()[0].value, 1500);
    assert.deepEqual(readout(panel), ['1.5K', '150%']);

    const indexBar = { ...row(first, 585_000_000), turnover: 0, turnover_comparison: { average: 500_000_000, samples: 5, percent: 117 } };
    panel.render({ ...snapshot([indexBar]), volume_mode: 'shares', revision: 2 }, true);
    assert.equal(node('index-vol-volume-title').textContent, 'Volume');
    assert.equal(panel.volume.data()[0].value, 585_000_000);
    assert.deepEqual(readout(panel), ['585.0M', '117%']);
    assert.match(node('index-vol-volume').title, /100% = average volume/);

    panel.render({ ...snapshot([equityBar]), revision: 3 }, true);
    assert.equal(node('index-vol-volume-title').textContent, 'Dollar Vol');
    assert.equal(panel.volume.data()[0].value, 1500);
});

test('a slow chart does not block or duplicate independent preloads', async () => {
    const { ChartHistory } = await import('../public/chart-history.js');
    const history = new ChartHistory();
    history.use('scan', 'day');
    const targets = ['A', 'B', 'C', 'D'].map(symbol => ({ mode: 'scan', historyId: 'day', symbol, timeframe: '1h' }));
    const slow = Promise.withResolvers(), calls = [];
    history.read = async ({ symbol }) => {
        calls.push(symbol);
        if (symbol === 'A') await slow.promise;
        return { symbol, history_id: 'day', charts: { '1d': { bars: [] }, '1h': { bars: [] } }, status: {} };
    };
    history.warm(targets, () => {});
    history.warm(targets, () => {});
    await new Promise(setImmediate);
    assert.equal(history.has(targets[0]), false);
    assert.ok(targets.slice(1).every(target => history.has(target)));
    assert.deepEqual(calls, ['A', 'B', 'C', 'D']);
    history.stopPreload();
    slow.resolve();
    await new Promise(setImmediate);
    assert.equal(history.has(targets[0]), false);
});

test('Monitor keeps updating the live minute during a history warning', async () => {
    const { ChartHistory } = await import('../public/chart-history.js');
    const history = new ChartHistory();
    history.use('monitor', 'day');
    const receive = chart => history.receive('monitor', {
        symbol: 'XYZ.US', history_id: 'day', charts: { '1m': chart },
        status: { warnings: { '1m': 'History update failed' } },
    });
    receive({ revision: 1, bars: [], active: { close: 10 } });
    const updated = receive({ revision: 1, active: { close: 11 } });
    assert.equal(updated.charts['1m'].active.close, 11);
    assert.equal(updated.warnings['1m'], 'History update failed');
    assert.equal(receive({ revision: 1, active: null }).charts['1m'].active, null);
});
