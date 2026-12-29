import { CHART_WINDOW_BARS, LATEST_BAR_OFFSET } from './chart-settings.js';
import { $, dayKey } from './types.js';
const EDGE_BARS = CHART_WINDOW_BARS / 4;
function tailForDisplay(data) {
    if (!data.active || !data.bars || data.bars.length < CHART_WINDOW_BARS || !data.window)
        return data;
    const bars = data.bars.slice(1);
    const indicators = Object.fromEntries(Object.entries(data.indicators ?? {}).map(([name, points]) => [name, points[0]?.time < bars[0].time ? points.slice(1) : points]));
    return { ...data, bars, indicators, window: { ...data.window, offset: data.window.offset + 1 } };
}
export class ChartViewport {
    panel;
    history;
    redraw;
    target;
    key = '';
    tail;
    displayed;
    pages = new Map();
    reading = new Map();
    controller = new AbortController();
    frame = 0;
    newest = 0;
    oldest = 0;
    lastFrom;
    lastInput = -Infinity;
    pointer;
    deferredTail;
    moving = false;
    reloading = false;
    backfilling = false;
    historyComplete = false;
    jump = 0;
    constructor(panel, history, redraw) {
        this.panel = panel;
        this.history = history;
        this.redraw = redraw;
        const host = $(panel.id + '-chart');
        const markInput = () => { this.lastInput = performance.now(); };
        host.addEventListener('wheel', markInput, { capture: true, passive: true });
        host.addEventListener('pointerdown', event => {
            if (event.button === 0 && event.isPrimary)
                this.pointer = event.pointerId;
        }, { passive: true });
        host.addEventListener('pointermove', event => {
            if (event.buttons === 1 || event.pointerType === 'touch')
                markInput();
        }, { passive: true });
        const release = (event) => {
            if (this.pointer === undefined || (event && event.pointerId !== this.pointer))
                return;
            this.pointer = undefined;
            const tail = this.deferredTail;
            this.deferredTail = undefined;
            if (tail)
                this.receive(tail);
            this.scheduleWindow();
        };
        window.addEventListener('pointerup', release, { passive: true });
        window.addEventListener('pointercancel', release, { passive: true });
        window.addEventListener('blur', () => release());
        panel.chart.timeScale().subscribeVisibleLogicalRangeChange(range => this.rangeChanged(range));
        panel.onLatest = () => this.latest();
    }
    // Swap series on the same native time scale. Keep the stock pages and pointer capture intact.
    get comparing() { return this.panel.comparing; }
    compare(index) {
        const panel = this.panel;
        if (!this.ready || !this.displayed || !this.tail || !!index === panel.comparing)
            return;
        const scale = panel.chart.timeScale(), range = scale.getVisibleLogicalRange();
        const anchor = range && panel.rows.length ? this.visibleHistory(range)?.position : undefined;
        const data = index ?? (this.newest ? this.displayed : { ...this.displayed,
            active: this.tail.active, indicator_preview: this.tail.indicator_preview });
        const rows = data.bars ?? [];
        const offset = scale.scrollPosition();
        const i = anchor ? rows.findIndex(row => row.time >= anchor.lastTime) : -1;
        if (index && anchor && anchor.lastTime < rows[0]?.time)
            return;
        const right = anchor && i >= 0 ? anchor.offset + i - rows.length + Number(!data.active) : offset;
        ++this.jump;
        panel.comparing = !!index;
        const latest = index ?? this.tail;
        panel.dailyAnchor = latest.bars;
        panel.latestCandle = latest.active ?? latest.bars?.at(-1);
        panel.setQuotePrice();
        this.moving = true;
        try {
            panel.render(data, true, right);
        }
        finally {
            this.moving = false;
        }
        if (!index) {
            this.lastFrom = scale.getVisibleLogicalRange()?.from;
            if (anchor && (i < 0 || anchor.lastTime < rows[0]?.time))
                void this.seek(anchor.lastTime, anchor);
            this.scheduleWindow();
        }
    }
    get ready() { return this.panel.key === this.key; }
    get loading() { return this.backfilling; }
    setTarget(target, key) {
        if (key === this.key)
            return;
        this.target = target;
        this.key = key;
        this.clearPages();
        this.tail = this.displayed = undefined;
        this.pointer = this.deferredTail = undefined;
        this.newest = this.oldest = 0;
        this.lastFrom = undefined;
        if (!target)
            this.panel.reset(key);
    }
    clearPages() {
        this.controller.abort();
        this.controller = new AbortController();
        this.pages.clear();
        this.reading.clear();
        this.reloading = false;
        this.backfilling = false;
        this.historyComplete = false;
        ++this.jump;
        cancelAnimationFrame(this.frame);
        this.frame = 0;
    }
    receive(data) {
        if (this.comparing || !data || !this.target || data === this.tail)
            return false;
        const previous = this.tail;
        const sameHistory = previous?.revision === data.revision;
        if (previous && this.pointer !== undefined &&
            (!sameHistory || previous.active?.time !== data.active?.time)) {
            this.deferredTail = data;
            return false;
        }
        this.tail = data;
        this.panel.dailyAnchor = data.bars;
        this.panel.latestCandle = data.active ?? data.bars?.at(-1);
        if (data.window)
            this.pages.set(0, data);
        if (!this.ready) {
            this.displayed = tailForDisplay(data);
            this.moving = true;
            try {
                this.panel.reset(this.key, this.displayed);
            }
            finally {
                this.moving = false;
            }
            const range = this.panel.chart.timeScale().getVisibleLogicalRange();
            this.lastFrom = range?.from;
            if (range && range.from < 0)
                this.scheduleWindow();
            return true;
        }
        if (sameHistory) {
            if (this.displayed?.revision === data.revision && this.newest === 0 && (data.active || previous?.active)) {
                const activeChanged = data.active?.time !== previous?.active?.time;
                if (activeChanged)
                    this.show(this.newest, this.oldest, this.panel.chart.timeScale().scrollPosition() < 0);
                else
                    this.panel.render({ ...data, bars: undefined, indicators: undefined });
            }
            return false;
        }
        this.clearPages();
        if (data.window)
            this.pages.set(0, data);
        if (data.window && this.panel.rows.length &&
            (this.newest !== 0 || this.panel.chart.timeScale().scrollPosition() < 0)) {
            this.scheduleWindow();
            return false;
        }
        this.show(0, 0, false);
        return true;
    }
    rangeChanged(range) {
        if (this.comparing || !range || this.moving || !this.ready || !this.tail?.window)
            return;
        const wentBack = this.lastFrom !== undefined && range.from < this.lastFrom - .01;
        this.lastFrom = range.from;
        if (wentBack && this.displayed?.revision === this.tail.revision && performance.now() - this.lastInput < 200)
            this.backfill();
        this.scheduleWindow();
    }
    scheduleWindow() {
        if (this.comparing || this.frame || this.reloading || !this.ready)
            return;
        this.frame = requestAnimationFrame(() => {
            this.frame = 0;
            if (this.comparing)
                return;
            const range = this.panel.chart.timeScale().getVisibleLogicalRange();
            if (!range || !this.displayed?.window)
                return;
            if (this.displayed.revision !== this.tail?.revision) {
                if (this.pointer === undefined)
                    void this.reloadVisible(range);
                return;
            }
            let { newest, oldest } = this;
            if (range.from < EDGE_BARS && this.pages.has(oldest + 1))
                ++oldest;
            else if (range.from < 0)
                void this.load(oldest + 1);
            // The native drag keeps the offset at pointer-down. Prepending leaves that anchor intact.
            if (this.pointer === undefined) {
                if (range.to > this.panel.rows.length - EDGE_BARS && newest > 0) {
                    if (this.pages.has(newest - 1))
                        --newest;
                    else
                        void this.load(newest - 1);
                }
                const from = this.displayed.window.offset + range.from;
                const to = this.displayed.window.offset + range.to;
                const runway = Math.max(EDGE_BARS, range.to - range.from);
                while (oldest - newest > 2) {
                    const right = this.pages.get(newest).window.offset;
                    const left = this.pages.get(oldest);
                    if (to < right - runway)
                        ++newest;
                    else if (from > left.window.offset + left.bars.length + EDGE_BARS)
                        --oldest;
                    else
                        break;
                }
            }
            if (newest !== this.newest || oldest !== this.oldest)
                this.show(newest, oldest);
        });
    }
    visibleHistory(range) {
        const offset = this.panel.chart.timeScale().scrollPosition();
        if ((this.comparing || this.newest === 0) && offset >= 0)
            return;
        const { rows, active } = this.panel;
        const last = rows.length - Number(!active);
        const index = (value) => Math.max(0, Math.min(last, value));
        const timeAt = (index) => (rows[index] ?? active).time;
        const anchor = index(Math.round((range.from + range.to) / 2));
        return {
            from: timeAt(index(Math.floor(range.from))),
            to: timeAt(index(Math.ceil(range.to))),
            position: { lastTime: timeAt(anchor), offset: offset + last - anchor },
        };
    }
    async reloadVisible(range) {
        const visible = this.visibleHistory(range);
        if (!visible) {
            this.latest();
            return;
        }
        const signal = this.controller.signal;
        const jump = ++this.jump;
        this.reloading = true;
        let reschedule = false;
        try {
            const first = await this.pageAt(visible.from);
            if (!first || signal.aborted || jump !== this.jump)
                return;
            const last = await this.pageAt(visible.to);
            if (!last || signal.aborted || jump !== this.jump)
                return;
            const newest = last.window.page, oldest = first.window.page;
            const pages = await Promise.all(Array.from({ length: oldest - newest + 1 }, (_, index) => this.load(newest + index)));
            if (signal.aborted || jump !== this.jump || this.pointer !== undefined || pages.some(page => !page))
                return;
            const range = this.panel.chart.timeScale().getVisibleLogicalRange();
            const current = range && this.visibleHistory(range);
            if (!current) {
                this.latest();
                return;
            }
            if (current.from >= visible.from && current.to <= visible.to)
                this.show(newest, oldest, true, current.position);
            reschedule = true;
        }
        finally {
            if (!signal.aborted) {
                this.reloading = false;
                if (reschedule)
                    this.scheduleWindow();
            }
        }
    }
    show(newest, oldest, preserve = true, position) {
        const tail = this.tail;
        if (!tail || this.comparing)
            return;
        let data = tailForDisplay(tail);
        if (oldest || newest) {
            const bars = [];
            const indicators = {};
            const first = this.pages.get(oldest);
            const last = this.pages.get(newest);
            for (let page = oldest; page >= newest; --page) {
                const item = this.pages.get(page);
                bars.push(...item.bars);
                for (const [name, points] of Object.entries(item.indicators ?? {}))
                    (indicators[name] ??= []).push(...points);
            }
            data = { ...last, bars, indicators, window: first.window };
        }
        const scale = this.panel.chart.timeScale();
        const oldOffset = this.displayed?.window?.offset ?? 0;
        const oldBase = oldOffset + this.panel.rows.length + Number(!!this.panel.active);
        const count = (data.bars?.length ?? 0) + Number(!!data.active);
        const newBase = (data.window?.offset ?? 0) + count;
        let right = preserve ? scale.scrollPosition() + oldBase - newBase : LATEST_BAR_OFFSET;
        if (position) {
            const index = data.bars?.findIndex(row => row.time >= position.lastTime) ?? -1;
            right = position.offset + (index >= 0 ? index - count + 1 : 0);
        }
        this.newest = newest;
        this.oldest = oldest;
        this.displayed = data;
        this.moving = true;
        try {
            this.panel.render(data, true, right);
        }
        finally {
            this.moving = false;
        }
        this.lastFrom = scale.getVisibleLogicalRange()?.from;
        if (this.lastFrom !== undefined && this.lastFrom < 0 && (oldest + 1) * CHART_WINDOW_BARS < (tail.window?.total ?? 0))
            this.scheduleWindow();
        this.redraw();
    }
    load(page) {
        const cached = this.pages.get(page);
        if (cached)
            return Promise.resolve(cached);
        const pending = this.reading.get(page);
        if (pending)
            return pending;
        const target = this.target;
        const signal = this.controller.signal;
        if (!target || !this.tail?.window || page * CHART_WINDOW_BARS >= this.tail.window.total)
            return Promise.resolve(undefined);
        const request = this.history.read(target, signal, page).then(view => {
            const data = view?.charts[target.timeframe];
            if (!signal.aborted && data?.window && data.window.page === page && data.revision === this.tail?.revision) {
                this.pages.set(page, data);
                this.scheduleWindow();
                return data;
            }
        }).catch(() => undefined).finally(() => {
            if (!signal.aborted)
                this.reading.delete(page);
        });
        this.reading.set(page, request);
        return request;
    }
    backfill() {
        if (this.historyComplete || this.backfilling || !this.tail?.window || this.tail.window.total <= CHART_WINDOW_BARS)
            return;
        const signal = this.controller.signal;
        const count = Math.ceil(this.tail.window.total / CHART_WINDOW_BARS);
        this.history.stopPreload();
        this.backfilling = true;
        void (async () => {
            try {
                for (let page = 1; page < count && !signal.aborted; ++page) {
                    if (!await this.load(page))
                        return;
                }
                if (!signal.aborted)
                    this.historyComplete = true;
            }
            finally {
                if (!signal.aborted)
                    this.backfilling = false;
            }
        })();
    }
    async pageAt(time) {
        const target = this.target, tail = this.tail, signal = this.controller.signal;
        if (!target || !tail?.window)
            return;
        const cached = [...this.pages.values()].find(page => page.active?.time === time ||
            page.bars?.length && page.bars[0].time <= time && page.bars.at(-1).time >= time);
        if (cached)
            return cached;
        const data = await this.history.read(target, signal, 0, time)
            .then(view => view?.charts[target.timeframe]).catch(() => undefined);
        if (!signal.aborted && data?.window && data.revision === tail.revision) {
            const page = data.window.page;
            if (!this.pages.has(page))
                this.pages.set(page, data);
            return this.pages.get(page);
        }
    }
    async seek(time, position, day) {
        const target = this.target;
        const tail = this.tail;
        if (this.comparing || !target || !tail?.window || !this.ready)
            return;
        const signal = this.controller.signal;
        const jump = ++this.jump;
        const displayed = this.displayed;
        if (displayed?.revision !== tail.revision || (!this.panel.rowAt(time) && displayed.bars?.length &&
            (time < displayed.bars[0].time || time > displayed.bars.at(-1).time))) {
            const loaded = await this.pageAt(time);
            if (signal.aborted || jump !== this.jump || !loaded?.window)
                return;
            const { page } = loaded.window;
            const [older, newer] = await Promise.all([this.load(page + 1), page ? this.load(page - 1) : undefined]);
            if (signal.aborted || jump !== this.jump || (day && ![loaded, older, newer].some(item => item?.bars?.some(row => dayKey(row.time) === day))))
                return;
            this.show(newer ? page - 1 : page, older ? page + 1 : page, false);
        }
        if (position)
            this.panel.restorePosition(position);
        else {
            const rows = day ? this.panel.days.get(day) ?? [] : this.panel.rows;
            const row = rows.find(row => row.time >= time) ?? rows.at(-1);
            if (row)
                this.panel.reveal(row);
        }
        if (!position || position.offset < 0)
            this.backfill();
    }
    latest() {
        if (!this.comparing && this.ready && this.tail && (this.newest || this.oldest || this.displayed?.revision !== this.tail.revision)) {
            ++this.jump;
            this.show(0, 0, false);
        }
    }
}
