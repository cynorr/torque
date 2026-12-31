import type { ISeriesPrimitive, IPrimitivePaneRenderer, IPrimitivePaneView, SeriesAttachedParameter, PrimitiveHoveredItem } from 'lightweight-charts';
import type { Panel } from './chart.js';
import { $, type AppMode } from './types.js';
import { post } from './api.js';
import { palette } from './palette.js';
import { horizontalLines, nearPriceLine, panePoint, priceAtPointer } from './price-lines.js';
import { warningCapsule } from './warnings.js';

export type PriceAlert = { id: string; symbol: string; price_cents: number; generation: number; state: 'active' | 'triggered'; expires_at: number };
export type AlertNotice = { symbol: string; direction: 'up' | 'down'; level: 1 | 2; fired_at: number };
export type AlertPlayback = { symbol: string; fired_at: number; pulse_at: number };
export type AlertState = { revision: number; alerts: PriceAlert[]; unread: AlertNotice[]; eligible_symbols: string[]; paused_auto_symbols: string[]; scope_known: boolean; error: string | null; sound: { enabled: boolean; error: string | null; playing: AlertPlayback[] } };
export const alertPrice = (cents: number) => (cents / 100).toFixed(2);
const previewCents = (price: number) => {
    const [digits, exponent = '0'] = price.toString().split('e');
    return Math.round(Number(`${digits}e${Number(exponent) + 2}`));
};
class AlertPrimitive implements ISeriesPrimitive {
    requestUpdate = () => {};
    constructor(private layer: AlertChart) {}
    attached(parameter: SeriesAttachedParameter) { this.requestUpdate = parameter.requestUpdate; }
    detached() { this.requestUpdate = () => {}; }
    updateAllViews() { this.layer.updateControls(); }
    private renderer = horizontalLines(() => this.layer.rows().map(alert => ({ y: this.layer.coordinate(alert), color: alert.state === 'active' ? palette.ink : palette.muted, dash: 'alert' })));
    private arrowRenderer: IPrimitivePaneRenderer = { draw: target => target.useMediaCoordinateSpace(({ context: ctx, mediaSize }) => {
        for (const alert of this.layer.rows()) {
            const y = this.layer.coordinate(alert);
            if (y == null || y < 0 || y > mediaSize.height) continue;
            ctx.fillStyle = alert.state === 'active' ? palette.ink : palette.muted;
            // x=0 is the price-axis canvas edge and the native price-label edge.
            ctx.beginPath(); ctx.moveTo(0, y - 3); ctx.lineTo(6, y); ctx.lineTo(0, y + 3); ctx.closePath(); ctx.fill();
        }
    }) };
    private view: IPrimitivePaneView = { zOrder: () => 'top', renderer: () => this.renderer };
    private arrowView: IPrimitivePaneView = { zOrder: () => 'top', renderer: () => this.arrowRenderer };
    paneViews() { return [this.view]; }
    priceAxisPaneViews() { return [this.arrowView]; }
    hitTest(x: number, y: number): PrimitiveHoveredItem | null {
        const alert = this.layer.hits(y)[0];
        return alert ? { externalId: alert.id, zOrder: 'top', cursorStyle: 'ns-resize', distance: Math.abs(y - this.layer.coordinate(alert)!) } : null;
    }
}

export class AlertChart {
    primitive = new AlertPrimitive(this);
    private drag?: { alert: PriceAlert; pointer: number; startY: number; price: number; moved: boolean };
    private suppressed = false;
    private hovered = '';
    private controls = document.createElement('div');
    private priceLabel = document.createElement('span');
    private remove = document.createElement('button');
    constructor(private panel: Panel, public controller: AlertController) {
        const host = $(panel.id + '-chart');
        this.controls.className = 'alert-line-controls';
        this.controls.hidden = true;
        const capsule = document.createElement('div'); capsule.className = 'alert-price-capsule';
        this.remove.type = 'button'; this.remove.className = 'alert-line-delete';
        this.remove.setAttribute('aria-label', 'Delete alert'); this.remove.title = 'Delete alert';
        this.remove.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7M14 10v7"/></svg>';
        this.remove.addEventListener('click', () => {
            if (this.hovered && !this.panel.dailyView?.isPreviewing) void this.controller.mutate({ action: 'delete', id: this.hovered });
        });
        capsule.append(this.priceLabel, this.remove); this.controls.append(capsule); host.append(this.controls);
        panel.candles.attachPrimitive(this.primitive);
        host.addEventListener('pointerdown', event => this.down(event), true);
        host.addEventListener('pointermove', event => this.move(event), true);
        host.addEventListener('pointerup', event => this.up(event), true);
        host.addEventListener('pointercancel', () => this.cancel(), true);
        host.addEventListener('lostpointercapture', () => { if (this.drag) this.cancel(); }, true);
        host.addEventListener('pointerleave', () => { if (!this.drag) this.hover(''); });
        for (const name of ['mousedown', 'mouseup', 'click', 'touchstart']) host.addEventListener(name, event => {
            if (this.suppressed) { event.preventDefault(); event.stopImmediatePropagation(); if (name === 'click') this.suppressed = false; }
        }, true);
    }
    rows() {
        const symbol = this.controller.symbol(this.panel);
        return symbol ? this.controller.value?.alerts.filter(alert => alert.symbol === symbol) ?? [] : [];
    }
    cents(alert: PriceAlert) { return this.controller.preview?.id === alert.id ? this.controller.preview.cents : alert.price_cents; }
    coordinate(alert: PriceAlert) { return this.panel.candles.priceToCoordinate(this.cents(alert) / 100); }
    hits(y: number) {
        return this.panel.dailyView?.isPreviewing ? [] : this.rows().filter(alert => nearPriceLine(this.coordinate(alert), y));
    }
    updateControls() {
        if (this.panel.dailyView?.isPreviewing) { this.controls.hidden = true; return; }
        const alert = this.rows().find(alert => alert.id === (this.drag?.alert.id ?? this.hovered));
        const pane = this.panel.chart.panes()[0].getHTMLElement();
        const y = alert ? this.coordinate(alert) : null, size = this.panel.chart.paneSize(0);
        if (!pane || !alert || y == null || y < 0 || y > size.height) { this.controls.hidden = true; return; }
        this.controls.hidden = false;
        const bounds = pane.getBoundingClientRect(), host = $(this.panel.id + '-chart').getBoundingClientRect();
        this.controls.style.left = `${bounds.left - host.left + size.width * 2 / 3}px`;
        this.controls.style.top = `${bounds.top - host.top + y}px`;
        this.controls.classList.toggle('triggered', alert.state === 'triggered');
        this.priceLabel.textContent = alertPrice(this.cents(alert));
        this.remove.setAttribute('aria-label', `Delete alert ${this.priceLabel.textContent}`);
    }
    private hover(id: string) {
        if (this.hovered === id) return;
        this.hovered = id; this.primitive.requestUpdate();
    }
    private stop(event: PointerEvent) { event.preventDefault(); event.stopImmediatePropagation(); this.suppressed = true; }
    private down(event: PointerEvent) {
        this.suppressed = false;
        if (this.panel.dailyView?.isPreviewing) return;
        const symbol = this.controller.symbol(this.panel);
        if (event.button !== 0 || !symbol) return;
        const point = panePoint(this.panel, event);
        if (!point) return;
        // Pointerdown precedes the chart's mouse listeners, so alert gestures own this press.
        if (event.metaKey && event.altKey) {
            this.panel.onTradeCandle?.();
            const price = this.panel.candles.coordinateToPrice(point.y);
            if (price != null) { this.stop(event); void this.controller.create(symbol, price); }
            return;
        }
        if (this.remove.contains(event.target as Node)) {
            this.stop(event);
            void this.controller.mutate({ action: 'delete', id: this.hovered });
            return;
        }
        const hits = this.hits(point.y);
        const capsule = this.controls.contains(event.target as Node);
        if (!hits.length && !capsule) { this.controller.choose(''); return; }
        this.panel.onTradeCandle?.();
        const previous = hits.findIndex(alert => alert.id === this.controller.selected);
        const alert = capsule ? this.rows().find(alert => alert.id === this.hovered)! : hits[(previous + 1) % hits.length];
        const host = event.currentTarget as HTMLElement;
        host.tabIndex = -1;
        host.focus({ preventScroll: true });
        this.controller.choose(alert.id);
        this.hover(alert.id);
        this.stop(event);
        this.drag = { alert, pointer: event.pointerId, startY: event.clientY, price: alert.price_cents / 100, moved: false };
        this.controller.preview = { id: alert.id, cents: alert.price_cents };
        host.setPointerCapture(event.pointerId);
    }
    private move(event: PointerEvent) {
        if (!this.controller.active()) return;
        if (!this.drag) {
            if (this.controls.contains(event.target as Node)) return;
            const point = panePoint(this.panel, event), hits = point ? this.hits(point.y) : [];
            const alert = hits.find(alert => alert.id === this.controller.selected) ?? hits.find(alert => alert.id === this.hovered) ?? hits[0];
            this.hover(alert?.id ?? '');
            return;
        }
        if (event.pointerId !== this.drag.pointer) return;
        this.stop(event);
        const price = priceAtPointer(this.panel, event);
        if (price != null && Number.isFinite(price) && price > 0) this.drag.price = price;
        this.controller.preview = { id: this.drag.alert.id, cents: previewCents(this.drag.price) };
        this.drag.moved ||= Math.abs(event.clientY - this.drag.startY) >= 3;
        this.controller.redraw();
    }
    private up(event: PointerEvent) {
        if (!this.drag || event.pointerId !== this.drag.pointer) return;
        this.stop(event);
        const drag = this.drag; this.drag = undefined;
        this.controller.preview = undefined;
        (event.currentTarget as HTMLElement).releasePointerCapture(event.pointerId);
        if (drag.moved) void this.controller.mutate({ action: 'rearm', id: drag.alert.id, generation: drag.alert.generation, price: drag.price });
        this.controller.redraw();
    }
    cancel() { if (this.drag) this.controller.preview = undefined; this.drag = undefined; this.hovered = ''; this.controls.hidden = true; this.suppressed = false; this.controller.redraw(); }
}

export class AlertController {
    value?: AlertState;
    selected = '';
    preview?: { id: string; cents: number };
    private layers: AlertChart[];
    private error = '';
    constructor(panels: Panel[], private displayedSymbol: (panel: Panel) => string, private mode: () => AppMode,
                private changed: (value: AlertState) => void) {
        this.layers = panels.map(panel => new AlertChart(panel, this));
        document.addEventListener('keydown', event => {
            if (this.editing || !this.active() || (event.target as HTMLElement).closest('input,textarea,select,[contenteditable]')) return;
            if (event.key === 'Escape') { this.layers.forEach(layer => layer.cancel()); this.choose(''); }
            if (event.key === 'Backspace' && this.mode() !== 'scan' && this.selected &&
                !(event.target as HTMLElement).closest('#symbols')) {
                event.preventDefault(); event.stopImmediatePropagation();
                if (!event.repeat) void this.mutate({ action: 'delete', id: this.selected });
            }
        }, true);
    }
    active() { return this.mode() !== 'review'; }
    private editing = false;
    setTradeEditing(editing: boolean) {
        if (this.editing === editing) return;
        this.editing = editing;
        if (editing) {
            this.selected = '';
            this.layers.forEach(layer => layer.cancel());
        } else this.redraw();
    }
    symbol(panel: Panel) { return !this.editing && this.active() ? this.displayedSymbol(panel) : ''; }
    update(value: AlertState) {
        this.value = value;
        if (!value.alerts.some(alert => alert.id === this.selected)) this.selected = '';
        this.redraw(); this.render(); this.changed(value);
    }
    choose(id: string) { this.selected = id; this.redraw(); }
    changeSymbol() { this.layers.forEach(layer => layer.cancel()); this.choose(''); this.error = ''; this.render(); }
    redraw() { this.layers.forEach(layer => layer.primitive.requestUpdate()); }
    async mutate(payload: object) {
        if (!this.active()) return;
        try {
            const value = await post<AlertState>('alerts', payload);
            this.update(value);
            this.error = ''; this.render();
        } catch (error) { this.error = (error as Error).message; this.render(); }
    }
    create(symbol: string, price: number) {
        return this.mutate({ action: 'create', symbol, price, mode: this.mode() });
    }
    async read(symbol: string) {
        if (this.value?.unread.some(notice => notice.symbol === symbol)) await this.mutate({ action: 'read', symbol });
    }
    async toggleAutoPause(symbol: string) {
        if (this.value?.eligible_symbols.includes(symbol)) {
            const paused = this.value.paused_auto_symbols?.includes(symbol) ?? false;
            await this.mutate({ action: 'pause_auto', symbol, paused: !paused });
        }
    }
    private render() {
        warningCapsule($('alert-trigger-warning'), this.active() && this.value?.error ? 'Alert trigger could not be saved' : '');
        warningCapsule($('alert-sound-warning'), this.active() && this.value?.sound.error ? 'Alert sound unavailable' : '');
        warningCapsule($('alert-action-error'), this.active() ? this.error : '');
    }
}
