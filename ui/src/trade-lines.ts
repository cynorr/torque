import type { IPrimitivePaneRenderer, IPriceLine, ISeriesPrimitive, PrimitiveHoveredItem, SeriesAttachedParameter } from 'lightweight-charts';
import type { Panel } from './chart.js';
import type { Order } from './schwab-data.js';
import { $ } from './types.js';
import { palette } from './palette.js';
import { horizontalLines, nearPriceLine, panePoint, priceAtPointer } from './price-lines.js';

export type TradeLine = { key: string; price: number; color: string; editable: boolean; order?: Order; draft?: boolean };
export type FillLine = { price: number; color: string; preview: boolean };
export class TradeLines implements ISeriesPrimitive {
    private lines = new Map<string, { axis: IPriceLine; value: TradeLine }>();
    private drag: { key: string; pointer: number; original: number; y: number; price: number; moved: boolean } | null = null;
    private suppressed = false;
    private selected = '';
    requestUpdate = () => {};
    private history: FillLine[] = [];
    private axisRenderer: IPrimitivePaneRenderer = { draw: target => {
        if (!this.history.length) return;
        target.useMediaCoordinateSpace(({ context: ctx, mediaSize }) => {
            const { fontSize, fontFamily } = this.panel.chart.options().layout;
            // Match native price labels at 12px: 2.5px vertical padding, 5px horizontal padding.
            const padding = fontSize * 5 / 12;
            const height = fontSize + padding;
            const inset = 5 + padding;
            ctx.save();
            ctx.font = `${fontSize}px ${fontFamily}`;
            ctx.textBaseline = 'middle';
            const occupied = this.panel.tradePrices.map(price => this.panel.candles.priceToCoordinate(price)).filter(y => y != null);
            for (const line of this.history) {
                const y = this.coordinate(line);
                if (y == null || y < 0 || y > mediaSize.height) continue;
                if (occupied.some(other => Math.abs(y - other) < height)) continue;
                occupied.push(y);
                const label = line.price.toFixed(this.panel.precision);
                const width = Math.min(mediaSize.width, Math.ceil(ctx.measureText(label).width) + inset + padding + 1);
                ctx.save();
                ctx.translate(0, Math.round(y - height / 2));
                ctx.beginPath(); ctx.roundRect(0, 0, width, height, [0, 2, 2, 0]); ctx.clip();
                // Mask the underlying axis ticks before blending the stripes.
                ctx.fillStyle = palette.white; ctx.fillRect(0, 0, width, height);
                ctx.save();
                ctx.globalAlpha = .25;
                if (line.color === palette.red) {
                    ctx.fillStyle = palette.paneDivider; ctx.fillRect(0, 0, width, height);
                }
                ctx.filter = `blur(${15 * ctx.getTransform().a}px)`;
                ctx.strokeStyle = line.color; ctx.lineWidth = 2;
                ctx.beginPath();
                for (let x = -height; x < width; x += 7) { ctx.moveTo(x, height); ctx.lineTo(x + height, 0); }
                ctx.stroke();
                ctx.restore();
                ctx.fillStyle = '#242c38'; ctx.fillText(label, inset, height / 2, width - inset - padding);
                ctx.restore();
            }
            ctx.restore();
        });
    } };
    // Above the scale ticks, below native working-order labels.
    private axisView = { zOrder: () => 'normal' as const, renderer: () => this.axisRenderer };
    priceAxisPaneViews() { return [this.axisView]; }
    private renderer = horizontalLines(() => [
        ...this.history.map(line => ({ y: this.coordinate(line), color: line.preview ? line.color : line.color + '99' })),
        ...[...this.lines.values()].map(({ value }) => ({
            y: this.coordinate(value), color: value.color, dash: value.draft ? 'trade' as const : undefined, selected: value.key === this.selected,
        })),
    ]);
    private view = { zOrder: () => 'bottom' as const, renderer: () => this.renderer };
    constructor(private panel: Panel, private change: (line: TradeLine, price: string) => void,
                private select: (line: TradeLine) => void, private dragging: (active: boolean) => void) {
        panel.candles.attachPrimitive(this);
        const host = $(panel.id + '-chart');
        host.addEventListener('pointerdown', event => {
            this.suppressed = false;
            if (event.button !== 0 || (event.metaKey && event.altKey) || (event.target as HTMLElement).closest('.alert-line-controls')) return;
            const point = panePoint(panel, event), hits = point ? this.hits(point.y) : [];
            if (!hits.length) return;
            const index = hits.findIndex(line => line.key === this.selected), line = hits[(index + 1) % hits.length];
            this.stop(event);
            host.tabIndex = -1;
            host.focus({ preventScroll: true });
            this.dragging(true);
            this.select(line);
            this.drag = { key: line.key, pointer: event.pointerId, original: line.price, y: event.clientY, price: line.price, moved: false };
            host.setPointerCapture(event.pointerId);
        }, true);
        host.addEventListener('pointermove', event => {
            if (!this.drag || this.drag.pointer !== event.pointerId) return;
            this.stop(event);
            const drag = this.drag, line = this.lines.get(drag.key)?.value;
            if (!drag.moved && Math.abs(event.clientY - drag.y) < 3) return;
            const before = priceAtPointer(panel, { clientY: drag.y }), after = priceAtPointer(panel, event);
            if (!line?.editable || before == null || after == null) return;
            // Preserve the grab offset and sub-cent motion when Shift changes mid-drag.
            drag.moved = true;
            drag.price = Math.max(.01, drag.price + (after - before) * (event.shiftKey ? .2 : 1));
            drag.y = event.clientY;
            const price = drag.price.toFixed(2);
            if (Number(price) !== line.price) this.change(line, price);
        }, true);
        host.addEventListener('pointerup', event => {
            if (this.drag?.pointer !== event.pointerId) return;
            this.stop(event); this.endDrag(false); host.releasePointerCapture(event.pointerId);
        }, true);
        host.addEventListener('pointercancel', () => this.endDrag(true), true);
        host.addEventListener('lostpointercapture', () => this.endDrag(true), true);
        for (const name of ['mousedown', 'mouseup', 'click', 'touchstart']) host.addEventListener(name, event => {
            if (this.suppressed) { event.preventDefault(); event.stopImmediatePropagation(); if (name === 'click') this.suppressed = false; }
        }, true);
    }
    attached(parameter: SeriesAttachedParameter) { this.requestUpdate = parameter.requestUpdate; }
    detached() { this.requestUpdate = () => {}; }
    paneViews() { return [this.view]; }
    private coordinate(line: { price: number }) { return this.panel.candles.priceToCoordinate(line.price); }
    private hits(y: number) {
        if (this.panel.dailyView?.isPreviewing) return [];
        return [...this.lines.values()].map(item => item.value).reverse().filter(line => line.editable && nearPriceLine(this.coordinate(line), y));
    }
    hitTest(_x: number, y: number): PrimitiveHoveredItem | null {
        const line = this.hits(y)[0];
        return line ? { externalId: 'trade-' + line.key, zOrder: 'bottom', cursorStyle: 'ns-resize', distance: Math.abs(y - this.coordinate(line)!) } : null;
    }
    private stop(event: PointerEvent) { event.preventDefault(); event.stopImmediatePropagation(); this.suppressed = true; }
    update(values: TradeLine[], selected = '', history: FillLine[] = []) {
        this.history = this.panel.comparing ? [] : history;
        if (this.panel.comparing) values = [];
        this.selected = selected;
        if (this.drag && this.drag.key !== selected) this.endDrag(false);
        const keys = new Set(values.map(v => v.key));
        for (const [key, item] of this.lines) if (!keys.has(key)) { this.panel.candles.removePriceLine(item.axis); this.lines.delete(key); }
        for (const value of values) {
            let item = this.lines.get(value.key);
            if (!item) {
                const axis = this.panel.candles.createPriceLine({ price: value.price, color: value.color, lineVisible: false, axisLabelVisible: true, title: '' });
                item = { axis, value }; this.lines.set(value.key, item);
            }
            item.value = value; item.axis.applyOptions({ price: value.price, color: value.color });
        }
        this.panel.tradePrices = values.map(v => v.price);
        this.requestUpdate();
    }
    endDrag(restore: boolean) {
        const drag = this.drag;
        if (!drag) return;
        this.drag = null;
        this.dragging(false);
        const line = this.lines.get(drag.key)?.value;
        if (restore && drag.moved && line) this.change(line, drag.original.toFixed(2));
    }
}
