import type { AutoscaleInfo, ISeriesPrimitive, IPrimitivePaneRenderer, IPrimitivePaneView, SeriesAttachedParameter } from 'lightweight-charts';
import type { Panel } from './chart.js';
import type { CandleView } from './chart-candles.js';
import { $, type Row } from './types.js';
import { DAILY_ANCHOR_BARS, DAILY_ANCHOR_POSITION, DAILY_OVERFLOW_OPACITY, DAILY_PERCENT_PX,
    DAILY_PRICE_SCALE_MIN_WIDTH, NATIVE_PRICE_MARGINS } from './chart-settings.js';

const FIXED_PRICE_SCALE = {
    autoScale: true, mode: 0 as const, minimumWidth: DAILY_PRICE_SCALE_MIN_WIDTH, scaleMargins: { top: 0, bottom: 0 },
};

// Daily price scale and candle overflow share the price pane's coordinates.
export class DailyChartView implements ISeriesPrimitive {
    private anchor?: number;
    private previewing = false;
    private pointerHeld = false;
    private requestUpdate = () => {};
    private readonly card: HTMLElement;
    private readonly header: HTMLCanvasElement;

    constructor(private panel: Panel, private candleView: CandleView) {
        this.card = $(panel.id + '-panel');
        this.header = $(panel.id + '-overflow') as HTMLCanvasElement;
        panel.chart.priceScale('right').applyOptions(FIXED_PRICE_SCALE);
        const autoscale = panel.candles.options().autoscaleInfoProvider;
        panel.candles.applyOptions({ autoscaleInfoProvider: (original: () => AutoscaleInfo | null) => {
            const range = this.previewing ? null : this.fixedRange();
            if (!range) return autoscale ? autoscale(original) : original();
            return { priceRange: range };
        } });
        for (const line of Object.values(panel.lines))
            line.applyOptions({ autoscaleInfoProvider: (original: () => AutoscaleInfo | null) => this.previewing ? original() : null });
        panel.candles.attachPrimitive(this);
        const volumeViews: IPrimitivePaneView[] = [{ zOrder: () => 'bottom', renderer: () => this.volumeOverflow }];
        panel.chart.panes()[1].attachPrimitive({ paneViews: () => volumeViews });
        const host = $(panel.id + '-chart');
        host.addEventListener('pointerdown', () => { if (!this.previewing) this.pointerHeld = true; }, true);
        window.addEventListener('pointerup', () => { this.pointerHeld = false; }, true);
        window.addEventListener('pointercancel', () => { this.pointerHeld = false; }, true);
        for (const type of ['pointerdown', 'mousedown', 'touchstart', 'touchmove', 'wheel', 'click', 'dblclick']) {
            host.addEventListener(type, event => {
                if (this.previewing) { event.preventDefault(); event.stopImmediatePropagation(); }
            }, { capture: true, passive: false });
        }
        document.addEventListener('keydown', event => {
            if (event.isComposing || (event.target as HTMLElement).closest('input,textarea,select,[contenteditable]')) return;
            if (this.previewing && ['Backspace', 'Delete'].includes(event.key)) {
                event.preventDefault(); event.stopImmediatePropagation(); return;
            }
            if (event.code !== 'KeyF' || event.repeat || event.ctrlKey || event.metaKey || event.altKey || event.shiftKey || this.pointerHeld) return;
            event.preventDefault();
            this.preview();
        }, true);
        document.addEventListener('keyup', event => { if (event.code === 'KeyF') this.restore(); });
        window.addEventListener('blur', () => { this.pointerHeld = false; this.restore(); });
        document.addEventListener('visibilitychange', () => { if (document.hidden) this.restore(); });
    }
    attached(parameter: SeriesAttachedParameter) { this.requestUpdate = parameter.requestUpdate; }
    detached() { this.requestUpdate = () => {}; }
    update(closed: Row[]) {
        const closes = closed.slice(-DAILY_ANCHOR_BARS).map(row => row.close).sort((a, b) => a - b);
        const middle = Math.floor(closes.length / 2);
        this.anchor = closes.length ? (closes[middle] + closes[Math.floor((closes.length - 1) / 2)]) / 2 : undefined;
        this.sync();
    }
    private fixedRange() {
        if (this.anchor === undefined) return null;
        const height = this.panel.chart.panes()[0].getHeight() - 1;
        if (height <= 0) return null;
        const span = this.anchor * .01 * height / DAILY_PERCENT_PX;
        const from = this.anchor - span * DAILY_ANCHOR_POSITION;
        return { minValue: from, maxValue: from + span };
    }
    sync() {
        // Keep native autoScale on to disable vertical panning, but supply only our fixed range.
        if (!this.previewing && this.anchor !== undefined) this.panel.candles.applyOptions({});
    }
    reset() {
        this.restore();
        this.anchor = undefined;
        this.requestUpdate();
    }
    private preview() {
        if (this.previewing || (!this.panel.rows.length && !this.panel.active)) return;
        this.previewing = true;
        this.panel.chart.priceScale('right').applyOptions({ autoScale: true, scaleMargins: NATIVE_PRICE_MARGINS });
        this.requestUpdate();
    }
    restore() {
        if (!this.previewing) return;
        this.previewing = false;
        this.panel.chart.priceScale('right').applyOptions(FIXED_PRICE_SCALE);
        this.requestUpdate();
    }
    private overflowVisible() {
        return !this.previewing && this.anchor !== undefined && (this.panel.rows.length > 0 || this.panel.active !== null);
    }
    private paintOverflow(context: CanvasRenderingContext2D, horizontalRatio: number, verticalRatio: number, originY: number) {
        context.globalAlpha = DAILY_OVERFLOW_OPACITY;
        this.candleView.paint(context, horizontalRatio, verticalRatio, price => this.panel.candles.priceToCoordinate(price), originY);
    }
    private headerOverflow: IPrimitivePaneRenderer = { draw: target => target.useBitmapCoordinateSpace(scope => {
        const canvas = this.header, context = canvas.getContext('2d');
        if (!context) return;
        context.clearRect(0, 0, canvas.width, canvas.height);
        if (!this.overflowVisible()) return;
        const origin = this.panel.chart.panes()[0].getHTMLElement()?.getBoundingClientRect();
        if (!origin) return;
        const card = this.card.getBoundingClientRect();
        const height = origin.top - card.top;
        const bitmapHeight = Math.round(height * scope.verticalPixelRatio);
        if (bitmapHeight <= 0) return;
        if (canvas.width !== scope.bitmapSize.width) canvas.width = scope.bitmapSize.width;
        if (canvas.height !== bitmapHeight) canvas.height = bitmapHeight;
        canvas.style.left = `${origin.left - card.left}px`;
        canvas.style.width = `${scope.mediaSize.width}px`;
        canvas.style.height = `${height}px`;
        this.paintOverflow(context, scope.horizontalPixelRatio, scope.verticalPixelRatio, bitmapHeight);
    }) };
    private volumeOverflow: IPrimitivePaneRenderer = { draw: target => target.useBitmapCoordinateSpace(scope => {
        if (!this.overflowVisible()) return;
        const [price, volume] = this.panel.chart.panes();
        const priceBounds = price.getHTMLElement()?.getBoundingClientRect();
        const volumeBounds = volume.getHTMLElement()?.getBoundingClientRect();
        if (!priceBounds || !volumeBounds) return;
        const originY = Math.round((priceBounds.top - volumeBounds.top) * scope.verticalPixelRatio);
        this.paintOverflow(scope.context, scope.horizontalPixelRatio, scope.verticalPixelRatio, originY);
    }) };
    private view: IPrimitivePaneView = { renderer: () => this.headerOverflow };
    paneViews() { return [this.view]; }
}
