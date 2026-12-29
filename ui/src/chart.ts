import { palette } from './palette.js';
import type { IChartApi, ISeriesApi, IPriceLine, IPanePrimitivePaneView, IPrimitivePaneRenderer, UTCTimestamp, Time, CandlestickData, LineData, AutoscaleInfo, ISeriesMarkersPluginApi, SeriesMarker } from 'lightweight-charts';
import type * as ChartLibrary from 'lightweight-charts';
import { $, money, compact, dollarVolText, dayKey, type Row, type Point, type ChartData, type Quote } from './types.js';
import { DEFAULT_BAR_SPACING, LATEST_BAR_OFFSET, NATIVE_PRICE_MARGINS, VOLUME_PANE_RATIO } from './chart-settings.js';
import { candleCenter, candleWidths, CandleView } from './chart-candles.js';
import { DailyChartView } from './daily-chart-view.js';
declare global {
    interface Window {
        LightweightCharts: typeof ChartLibrary;
    }
}
const L = window.LightweightCharts;
const dateFormat = new Intl.DateTimeFormat('en-US', { timeZone: 'America/New_York', month: 'short', day: 'numeric' });
const timeFormat = new Intl.DateTimeFormat('en-GB', { timeZone: 'America/New_York', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
function dateOf(t: Time) { return typeof t === 'number' ? new Date(t * 1000) : typeof t === 'string' ? new Date(t) : new Date(Date.UTC(t.year, t.month - 1, t.day, 12)); }
function candleColor(row: Row) { return row.close >= row.open ? palette.candleUp : palette.candleDown; }
function drawDayMarker(context: CanvasRenderingContext2D, x: number, tip: number, halfWidth: number, height: number, color: string) {
    const bottom = tip + height;
    context.strokeStyle = color;
    context.beginPath();
    context.moveTo(x - halfWidth, bottom);
    context.lineTo(x, tip);
    context.lineTo(x + halfWidth, bottom);
    context.stroke();
}
function syncSeries<T extends 'Custom' | 'Histogram' | 'Line'>(series: ISeriesApi<T>, rows: ReturnType<ISeriesApi<T>['data']>) {
    const previous = series.data();
    if (!previous.length && !rows.length) return false;
    // A new window needs setData; replacing a provisional tail uses update.
    if (!previous.length || rows.length < previous.length || previous.some((row, i) => row.time !== rows[i].time)) {
        series.setData([...rows]);
        return true;
    }
    // The custom series data() returns OHLC without its derived color.
    const custom = series.seriesType() === 'Custom';
    for (let i = 0; i < rows.length; i++) {
        const old = previous[i] as unknown as Record<string, unknown> | undefined;
        const row = rows[i] as unknown as Record<string, unknown>;
        if (!old || Object.keys({ ...old, ...row }).some(key => (!custom || key !== 'color') && old[key] !== row[key]))
            series.update(rows[i], i < previous.length - 1);
    }
    return false;
}

export type ChartPosition = { lastTime: number; offset: number };

export class Panel {
    chart: IChartApi;
    candles: ISeriesApi<'Custom'>;
    volume: ISeriesApi<'Histogram'>;
    lines: Record<string, ISeriesApi<'Line'>> = {};
    rows: Row[] = [];
    indicators: Record<string, Point[]> = {};
    days = new Map<string, Row[]>();
    active: Row | null = null;
    key = '';
    fitted = false;
    hoveredTime?: number;
    precision = 2;
    tradePrices: number[] = [];
    tradeDragging = false;
    onTradeCandle?: (row?: Pick<Row, 'high' | 'low'>) => boolean;
    comparing = false;
    dailyView?: DailyChartView;
    private priceDayMarkersVisible = false;
    private redrawDayMarkers?: () => void;
    private linkedPrice?: { series: ISeriesApi<'Custom'> | ISeriesApi<'Histogram'>; line: IPriceLine };
    private quotePrice?: { line: IPriceLine; price: number };
    private readonly indices = new Map<number, number>();
    private snapshotRevision?: number;
    private volumeMode: 'turnover' | 'shares' = 'turnover';
    private markers?: ISeriesMarkersPluginApi<Time>;
    onHover: (row?: Row, price?: number, paneIndex?: number, time?: number) => void = () => { };
    onSelect: (row: Row) => void = () => { };
    onLatest: () => void = () => { };
    dailyAnchor?: Row[];
    latestCandle?: Row;
    constructor(public id: string, public daily: boolean) {
        const handleScale = { mouseWheel: false, pinch: true, axisPressedMouseMove: { price: !daily, time: true },
            axisDoubleClickReset: { price: !daily, time: !daily } };
        this.chart = L.createChart($(id + '-chart'), {
            autoSize: true,
            layout: { background: { type: L.ColorType.Solid, color: '#ffffff' }, textColor: '#727b88', fontSize: 12, attributionLogo: false, panes: { separatorColor: palette.paneDivider, separatorHoverColor: '#a8afb8' } },
            grid: { vertLines: { visible: false }, horzLines: { visible: false } },
            rightPriceScale: { borderVisible: false, minimumWidth: 55, scaleMargins: NATIVE_PRICE_MARGINS },
            timeScale: { borderColor: '#171b20', timeVisible: !daily, secondsVisible: false, rightOffset: LATEST_BAR_OFFSET, rightBarStaysOnScroll: true, barSpacing: DEFAULT_BAR_SPACING, minBarSpacing: DEFAULT_BAR_SPACING, fixLeftEdge: false, lockVisibleTimeRangeOnResize: false, tickMarkFormatter: (t: Time, type: number) => (daily || type < 3 ? dateFormat : timeFormat).format(dateOf(t)) },
            handleScale,
            localization: { locale: 'en-US', timeFormatter: (t: Time) => daily ? dayKey(Number(t)) : `${dayKey(Number(t))} ${timeFormat.format(dateOf(t))}` },
            crosshair: { mode: L.CrosshairMode.Normal, vertLine: { width: 1, style: L.LineStyle.LargeDashed, color: '#737d8c', labelBackgroundColor: '#4c5667' }, horzLine: { width: 1, style: L.LineStyle.LargeDashed, color: '#737d8c', labelBackgroundColor: '#4c5667' } },
        });
        const candleView = new CandleView(L.customSeriesDefaultOptions);
        this.candles = this.chart.addCustomSeries(candleView, { priceLineVisible: false,
            autoscaleInfoProvider: (original: () => AutoscaleInfo | null) => {
                const info = original();
                if (!info?.priceRange) return info;
                const prices = [...this.tradePrices, ...(this.quotePrice ? [this.quotePrice.price] : [])];
                if (!prices.length) return info;
                return { ...info, priceRange: { minValue: Math.min(info.priceRange.minValue, ...prices), maxValue: Math.max(info.priceRange.maxValue, ...prices) } };
            } });
        const colors = { ema10: palette.blue, ema20: palette.yellow, [daily ? 'sma50' : 'sma65']: palette.red };
        for (const [name, color] of Object.entries(colors))
            this.lines[name] = this.chart.addSeries(L.LineSeries, { color, lineWidth: 1, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
        this.volume = this.chart.addSeries(L.HistogramSeries, { priceFormat: { type: 'custom', minMove: .01, formatter: dollarVolText }, priceLineVisible: false, lastValueVisible: false }, 1);
        this.chart.panes()[0].setStretchFactor(1 - VOLUME_PANE_RATIO);
        this.chart.panes()[1].setStretchFactor(VOLUME_PANE_RATIO);
        if (daily) this.dailyView = new DailyChartView(this, candleView, handleScale);
        else this.attachDayMarkers();
        let observedPane: HTMLElement | null = null;
        const volumePosition = () => {
            const pane = this.chart.panes()[0].getHTMLElement();
            if (pane && pane !== observedPane) {
                if (observedPane) observer.unobserve(observedPane);
                observer.observe(pane);
                observedPane = pane;
            }
            const label = $(id + '-volume');
            label.style.top = `${this.chart.panes()[0].getHeight() + 5}px`;
            label.style.setProperty('--volume-axis-width', `${this.chart.priceScale('right').width()}px`);
            this.dailyView?.sync();
        };
        const observer = new ResizeObserver(volumePosition);
        observer.observe($(id + '-chart'));
        this.chart.subscribeCrosshairMove(param => {
            const candle = param.seriesData.get(this.candles) as CandlestickData | undefined;
            // The library supplies the time; the original row owns turnover and its comparison.
            const time = candle ? Number(candle.time) : undefined;
            const row = this.rowAt(time);
            this.showHover(row);
            // Link the pointer's value, never the candle close or histogram value.
            if (param.sourceEvent) {
                const crosshair = this.chart.options().crosshair;
                $(id + '-chart').classList.toggle('chart-inspecting', !!param.point && !!(this.rows.length || this.active) &&
                    crosshair.mode !== L.CrosshairMode.Hidden && (crosshair.vertLine.visible || crosshair.horzLine.visible));
                const paneIndex = param.paneIndex ?? 0;
                const series = paneIndex === 1 ? this.volume : this.candles;
                const price = param.point ? series.coordinateToPrice(param.point.y) : null;
                this.onHover(row, price ?? undefined, paneIndex, typeof param.time === 'number' ? param.time : undefined);
            }
        });
        this.chart.subscribeClick(param => {
            if (this.dailyView?.isPreviewing) return;
            const row = param.seriesData.get(this.candles) as CandlestickData | undefined;
            if (this.onTradeCandle) {
                const y = param.point?.y;
                const hit = row && (param.paneIndex ?? 0) === 0 && y != null &&
                    y >= this.candles.priceToCoordinate(row.high)! - 3 && y <= this.candles.priceToCoordinate(row.low)! + 3;
                if (this.onTradeCandle(hit ? row : undefined)) return;
            }
            if (row) this.onSelect({ ...row, time: Number(row.time), volume: null });
        });
        $(id + '-chart').addEventListener('mouseleave', () => {
            $(id + '-chart').classList.remove('chart-inspecting');
            this.showHover();
            this.onHover();
        });
    }
    private attachDayMarkers() {
        const scale = this.chart.timeScale();
        for (const [index, pane] of this.chart.panes().entries()) {
            const turnoverPane = index === 1;
            const renderer: IPrimitivePaneRenderer = { draw: target => target.useMediaCoordinateSpace(({ context, mediaSize }) => {
                if (!turnoverPane && !this.priceDayMarkersVisible) return;
                const latest = this.latestCandle ?? this.active ?? this.rows.at(-1);
                if (!latest) return;
                const latestDay = dayKey(latest.time);
                const baseline = turnoverPane ? this.volume.priceToCoordinate(this.volume.options().base) : null;
                const ratio = context.getTransform().a;
                const { body, wick } = candleWidths(scale.options().barSpacing, ratio);
                const side = body / ratio;
                context.lineWidth = Math.min(1, side / 3);
                context.lineCap = 'round';
                context.lineJoin = 'round';
                const halfWidth = (side - context.lineWidth) / 2;
                const height = Math.sqrt(3) * halfWidth;
                const gap = turnoverPane ? 3 : 12;
                const visible = scale.getVisibleRange();
                for (const [day, [first]] of this.days) {
                    if (visible && (first.time < Number(visible.from) || first.time > Number(visible.to))) continue;
                    const x = scale.timeToCoordinate(first.time as UTCTimestamp);
                    if (x == null || x - side / 2 < 0 || x + side / 2 > mediaSize.width) continue;
                    const anchor = turnoverPane ? baseline : this.candles.priceToCoordinate(Math.min(first.low, first.open, first.close));
                    if (anchor == null || anchor < 0 || anchor + gap + height + context.lineWidth > mediaSize.height) continue;
                    const color = day === latestDay ? palette.blue : candleColor(first);
                    drawDayMarker(context, candleCenter(x * ratio, wick) / ratio,
                        anchor + gap + context.lineWidth / 2, halfWidth, height, color);
                }
            }) };
            const views: IPanePrimitivePaneView[] = [{ renderer: () => renderer }];
            pane.attachPrimitive({
                attached: ({ requestUpdate }) => { this.redrawDayMarkers = requestUpdate; },
                paneViews: () => views,
            });
        }
    }
    showPriceDayMarkers(visible: boolean) {
        if (visible === this.priceDayMarkersVisible) return;
        this.priceDayMarkersVisible = visible;
        this.redrawDayMarkers?.();
    }
    resetLatest(returnToLatest = true) {
        if (returnToLatest) this.onLatest();
        if (this.dailyView) this.dailyView.restore();
        else this.chart.priceScale('right').applyOptions({ autoScale: true });
        const scale = this.chart.timeScale();
        scale.applyOptions({ barSpacing: DEFAULT_BAR_SPACING });
        scale.scrollToPosition(LATEST_BAR_OFFSET, false);
        this.dailyView?.sync();
    }
    position(): ChartPosition | null {
        const latest = this.active ?? this.rows.at(-1);
        return latest ? { lastTime: latest.time, offset: this.chart.timeScale().scrollPosition() } : null;
    }
    restorePosition(position: ChartPosition) {
        const lastIndex = this.rows.length - (this.active ? 0 : 1);
        const anchor = this.active?.time === position.lastTime ? lastIndex : this.indices.get(position.lastTime);
        this.chart.timeScale().scrollToPosition(position.offset + (anchor ?? lastIndex) - lastIndex, false);
    }
    reset(key: string, data?: ChartData) {
        if (this.key === key)
            return;
        this.dailyView?.reset();
        this.chart.timeScale().applyOptions({ barSpacing: DEFAULT_BAR_SPACING });
        this.key = key;
        this.rows = [];
        this.days.clear();
        this.indices.clear();
        this.snapshotRevision = undefined;
        this.volumeMode = 'turnover';
        this.indicators = {};
        this.active = null;
        this.setQuotePrice();
        this.fitted = false;
        this.hoveredTime = undefined;
        $(this.id + '-chart').classList.remove('chart-inspecting');
        this.clearLinkedPrice();
        this.chart.clearCrosshairPosition();
        this.setMarkers([]);
        if (data) { this.render(data, true); return; }
        this.candles.setData([]);
        this.volume.setData([]);
        Object.values(this.lines).forEach(line => line.setData([]));
        $(this.id + '-empty').hidden = false;
        this.showCandleInfo();
        for (const name of Object.keys(this.lines)) {
            const node = $(this.id + '-legend').querySelector<HTMLElement>('.' + name)!;
            node.hidden = true;
        }
    }
    rowAt(time?: number) {
        if (time === undefined) return undefined;
        if (time === this.active?.time) return this.active;
        const index = this.indices.get(time);
        return index === undefined ? undefined : this.rows[index];
    }
    setMarkers(markers: SeriesMarker<Time>[]) {
        if (this.markers) this.markers.setMarkers(markers);
        else if (markers.length) this.markers = L.createSeriesMarkers(this.candles, markers, { autoScale: false });
    }
    candle(row: Row): CandlestickData {
        return { time: row.time as UTCTimestamp, open: row.open, high: row.high, low: row.low, close: row.close, color: candleColor(row) };
    }
    setQuotePrice(quote?: Quote, extendedOnly = false) {
        const latest = quote?.latest;
        const value = extendedOnly && latest?.trade_session === 'Intraday' ? undefined : latest;
        const current = this.quotePrice;
        this.candles.applyOptions({ lastValueVisible: !value });
        if (!value) {
            if (current) this.candles.removePriceLine(current.line);
            this.quotePrice = undefined;
            return;
        }
        const price = value.last_price;
        const session = value.trade_session, pre = session === 'Pre';
        const color = session === 'Intraday' ? (price >= (value.prev_close ?? price) ? palette.candleUp : palette.candleDown)
            : pre ? palette.yellow : session === 'Post' ? palette.blue : palette.ink;
        const options = { price, color, lineVisible: false, axisLabelVisible: true, axisLabelColor: color, axisLabelTextColor: pre ? '#171b20' : '#ffffff', title: '' };
        if (current) { current.price = price; current.line.applyOptions(options); }
        else this.quotePrice = { line: this.candles.createPriceLine(options), price };
    }
    histogram(row: Row) {
        const value = this.volumeMode === 'shares' ? row.volume : row.turnover;
        return value == null ? { time: row.time as UTCTimestamp } : { time: row.time as UTCTimestamp, value, color: candleColor(row) + '99' };
    }
    render(data: ChartData, snapshot = false, rightOffset?: number) {
        if (snapshot) {
            if (rightOffset === undefined && this.snapshotRevision === data.revision) return;
            this.snapshotRevision = data.revision;
        }
        if (snapshot || data.bars !== undefined || data.volume_mode !== undefined)
            this.volumeMode = data.volume_mode === 'shares' ? 'shares' : 'turnover';
        const next = data.active;
        const rebuild = data.bars !== undefined || this.active?.time !== next?.time;
        const scale = this.chart.timeScale();
        const position = rightOffset === undefined && rebuild && this.fitted && scale.scrollPosition() < 0 ? this.position() : null;
        if (data.bars !== undefined) {
            this.rows = data.bars;
            this.indicators = data.indicators ?? {};
            this.indices.clear();
            this.rows.forEach((row, index) => this.indices.set(row.time, index));
        }
        this.active = next;
        const latest = next ?? this.rows.at(-1);
        if (latest) {
            const precision = latest.close < 1 ? 4 : 2;
            if (precision !== this.precision) {
                this.candles.applyOptions({ priceFormat: { type: 'price', precision, minMove: 10 ** -precision } });
                this.precision = precision;
            }
        }
        if (rebuild) {
            const rows = [...this.rows, ...(next ? [next] : [])];
            this.days.clear();
            for (const row of rows) {
                const day = dayKey(row.time);
                const items = this.days.get(day) ?? [];
                items.push(row);
                this.days.set(day, items);
            }
            const candles = rows.map(row => this.candle(row)), volumes = rows.map(row => this.histogram(row));
            let replaced = true;
            if (snapshot) {
                this.candles.setData(candles);
                this.volume.setData(volumes);
            } else {
                replaced = syncSeries(this.candles, candles);
                syncSeries(this.volume, volumes);
            }
            for (const [name, line] of Object.entries(this.lines)) {
                const points = [...(this.indicators[name] ?? []), ...(data.indicator_preview[name] ? [data.indicator_preview[name]] : [])] as LineData[];
                if (snapshot) line.setData(points);
                else syncSeries(line, points);
            }
            if (rightOffset !== undefined) {
                if (Math.abs(scale.scrollPosition() - rightOffset) > 0.001) scale.scrollToPosition(rightOffset, false);
            } else if (replaced && position)
                this.restorePosition(position);
            else if (replaced && this.fitted)
                scale.scrollToPosition(LATEST_BAR_OFFSET, false);
        }
        else if (next) {
            const items = this.days.get(dayKey(next.time));
            if (items)
                items[items.length - 1] = next;
            this.candles.update(this.candle(next));
            this.volume.update(this.histogram(next));
            for (const [name, line] of Object.entries(this.lines)) {
                const value = data.indicator_preview[name];
                if (value) line.update(value as LineData);
            }
        }
        if (!this.fitted && latest) {
            scale.scrollToPosition(LATEST_BAR_OFFSET, false);
            this.fitted = true;
        }
        this.dailyView?.update(this.dailyAnchor ?? this.rows);
        $(this.id + '-empty').hidden = !!latest;
        this.showCandleInfo(this.rowAt(this.hoveredTime) ?? latest);
        for (const name of Object.keys(this.lines)) {
            const point = data.indicator_preview[name] ?? this.indicators[name]?.at(-1);
            const node = $(this.id + '-legend').querySelector<HTMLElement>('.' + name)!;
            node.hidden = !point;
        }
    }
    showCandleInfo(row?: Row) {
        const volume = $(this.id + '-volume');
        const shares = this.volumeMode === 'shares';
        const comparison = row?.turnover_comparison;
        const percent = comparison?.percent == null ? null : Math.trunc(comparison.percent);
        const comparisonValue = $(this.id + '-volume-comparison');
        $(this.id + '-volume-title').textContent = shares ? 'Volume' : 'Dollar Vol';
        $(this.id + '-turnover').textContent = dollarVolText(shares ? row?.volume : row?.turnover);
        comparisonValue.textContent = percent == null ? '—' : `${percent}%`;
        comparisonValue.dataset.aboveAverage = String(percent != null && percent > 100);
        if (shares) {
            volume.title = row?.time === this.active?.time && row ? (row.volume == null ? 'Current candle volume unavailable'
                : this.daily ? 'Current daily cumulative volume' : 'Volume for the current intraday candle') : 'Volume for this candle';
            if (row?.turnover != null && row.turnover > 0) volume.title += `\nTurnover ${dollarVolText(row.turnover)}`;
            volume.title += comparison ? `\nPrevious 5 trading days${this.daily ? '' : ', same regular-session time slot'}: average ${dollarVolText(comparison.average)}, ${comparison.samples} available sample${comparison.samples === 1 ? '' : 's'}. 100% = average volume.`
                : '\nPrevious 5 trading days: comparison unavailable.';
        } else {
            volume.title = row?.time === this.active?.time && row ? (row.turnover == null ? 'Current candle turnover unavailable'
                : this.daily ? 'Current daily cumulative turnover' : 'Turnover for the current intraday candle') : 'Turnover for this candle';
            volume.title += `\nShares ${compact(row?.volume)}`;
            volume.title += comparison ? `\nPrevious 5 trading days${this.daily ? '' : ', same regular-session time slot'}: average ${dollarVolText(comparison.average)}, ${comparison.samples} available sample${comparison.samples === 1 ? '' : 's'}. 100% = average turnover.`
                : '\nPrevious 5 trading days: comparison unavailable.';
        }
        const node = $(this.id + '-ohlc');
        if (!row) { node.textContent = '—'; return; }
        const range = row.low > 0 ? ((row.high - row.low) / row.low * 100).toFixed(2) + '%' : '—';
        node.innerHTML = `<span>O ${money(row.open)}</span><span>H <b>${money(row.high)}</b></span><span>L <b>${money(row.low)}</b></span><span>C ${money(row.close)}</span><span title="(H − L) / L">Range <b>${range}</b></span>`;
    }
    showHover(row?: Row) {
        this.hoveredTime = row?.time;
        this.showCandleInfo(row ?? this.active ?? this.rows.at(-1));
    }
    private clearLinkedPrice() {
        if (this.linkedPrice) this.linkedPrice.series.removePriceLine(this.linkedPrice.line);
        this.linkedPrice = undefined;
    }
    showLinkedHover(row?: Row, price?: number, paneIndex = 0) {
        const series = paneIndex === 1 ? this.volume : this.candles;
        if (row && price !== undefined) {
            this.clearLinkedPrice();
            this.chart.setCrosshairPosition(price, row.time as UTCTimestamp, series);
        } else {
            this.chart.clearCrosshairPosition();
            if (price === undefined) this.clearLinkedPrice();
            else {
                if (this.linkedPrice?.series !== series) {
                    this.clearLinkedPrice();
                    this.linkedPrice = { series, line: series.createPriceLine({ price, color: '#737d8c', lineWidth: 1,
                        lineStyle: L.LineStyle.LargeDashed, axisLabelColor: '#4c5667', axisLabelTextColor: '#ffffff', axisLabelVisible: true }) };
                } else this.linkedPrice.line.applyOptions({ price });
            }
        }
        // No matching date still allows a price line; OHLC/Vol stay at latest.
        this.showHover(row);
    }
    reveal(row: Row) {
        const logical = this.indices.get(row.time) ?? this.rows.length;
        const scale = this.chart.timeScale(), range = scale.getVisibleLogicalRange();
        if (!range || (logical >= range.from && logical <= range.to))
            return;
        scale.scrollToPosition(scale.scrollPosition() + logical - (range.from + range.to) / 2, false);
    }
}
export function linkTradingDay(daily: Panel, intraday: Panel, onChartSelect?: () => void,
        loadDay?: (panel: Panel, time: number) => void) {
    let linking = false, selectedTime: number | undefined, selectedDay: string | undefined;
    let exactIntraday = false;
    const restored = new Map<Panel, string>();
    function target(peer: Panel, day: string, exact = false) {
        const items = peer.days.get(day);
        return items?.find(item => item.time === selectedTime) ?? (exact && !peer.daily ? undefined : items?.[0]);
    }
    function select(day: string, time?: number, source?: Panel, exact = false) {
        selectedDay = day; selectedTime = time;
        exactIntraday = exact;
        restored.clear();
        for (const panel of [daily, intraday]) {
            $(panel.id + '-panel').dataset.selectedDay = day;
            const match = target(panel, day, exactIntraday);
            if (source === panel || match) {
                if (match && source !== panel) panel.reveal(match);
                restored.set(panel, panel.key);
            }
            else if (source && time !== undefined) loadDay?.(panel, time);
        }
    }
    for (const [source, peer] of [[daily, intraday], [intraday, daily]]) {
        source.onHover = (row, price, paneIndex = 0, time = row?.time) => {
            if (linking)
                return;
            linking = true;
            try {
                const match = time === undefined ? undefined : target(peer, dayKey(time));
                peer.showLinkedHover(match, price, paneIndex);
            }
            finally {
                linking = false;
            }
        };
        source.onSelect = row => { onChartSelect?.(); select(dayKey(row.time), row.time, source); };
    }
    return {
        select(day: string, time?: number, exact = false) { select(day, time, undefined, exact); },
        clear() { selectedTime = undefined; selectedDay = undefined; restored.clear(); for (const panel of [daily, intraday]) {
            panel.showLinkedHover(); delete $(panel.id + '-panel').dataset.selectedDay;
        } },
        restore() {
            if (selectedDay === undefined)
                return;
            for (const panel of [daily, intraday]) {
                if (restored.get(panel) === panel.key)
                    continue;
                const match = target(panel, selectedDay, exactIntraday);
                if (match) {
                    panel.reveal(match);
                    restored.set(panel, panel.key);
                }
            }
        },
    };
}
