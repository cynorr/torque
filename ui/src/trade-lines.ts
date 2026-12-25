import type { IPriceLine, ISeriesPrimitive, PrimitiveHoveredItem, SeriesAttachedParameter } from 'lightweight-charts';
import type { Panel } from './chart.js';
import type { Order } from './schwab-data.js';
import { $ } from './types.js';
import { horizontalLines, nearPriceLine, panePoint, priceAtPointer } from './price-lines.js';

export type TradeLine = { key: string; price: number; color: string; editable: boolean; order?: Order; draft?: boolean };
export class TradeLines implements ISeriesPrimitive {
    private lines = new Map<string, { axis: IPriceLine; value: TradeLine }>();
    private drag: { key: string; pointer: number; original: number; y: number; price: number; moved: boolean } | null = null;
    private suppressed = false;
    private selected = '';
    requestUpdate = () => {};
    private renderer = horizontalLines(() => [...this.lines.values()].map(({ value }) => ({
        y: this.coordinate(value), color: value.color, dash: value.draft ? 'trade' : undefined, selected: value.key === this.selected,
    })));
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
    private coordinate(line: TradeLine) { return this.panel.candles.priceToCoordinate(line.price); }
    private hits(y: number) {
        if (this.panel.dailyView?.isPreviewing) return [];
        return [...this.lines.values()].map(item => item.value).reverse().filter(line => line.editable && nearPriceLine(this.coordinate(line), y));
    }
    hitTest(_x: number, y: number): PrimitiveHoveredItem | null {
        const line = this.hits(y)[0];
        return line ? { externalId: 'trade-' + line.key, zOrder: 'bottom', cursorStyle: 'ns-resize', distance: Math.abs(y - this.coordinate(line)!) } : null;
    }
    private stop(event: PointerEvent) { event.preventDefault(); event.stopImmediatePropagation(); this.suppressed = true; }
    update(values: TradeLine[], selected = '') {
        if (this.panel.dailyView?.comparing) values = [];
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
