import { CHART_WINDOW_BARS } from './chart-settings.js';
import type { AppMode, ChartData, View } from './types.js';

export type ChartTarget = { mode: AppMode; historyId: string; symbol: string; timeframe: string; only?: boolean };
export type ChartSnapshot = { charts: Record<string, ChartData>; warnings: Record<string, string>; summary?: View['summary'] };

type ModeHistory = { id: string; symbols: Map<string, ChartSnapshot>; intraday?: Record<string, number> };

export class ChartHistory {
    private readonly modes = new Map<AppMode, ModeHistory>();
    private preload = new AbortController();
    private readonly reading = new Set<string>();
    private readonly queue = new Map<string, ChartTarget>();

    use(mode: AppMode, id: string) {
        if (this.modes.get(mode)?.id !== id)
            this.modes.set(mode, { id, symbols: new Map() });
    }

    get(mode: AppMode, symbol: string) { return this.modes.get(mode)?.symbols.get(symbol); }

    known(mode: AppMode, symbol: string, timeframe: string, runId?: string) {
        const snapshot = this.get(mode, symbol);
        if (!runId || !snapshot) return;
        const revisions: Record<string, number> = {};
        for (const period of ['1d', timeframe]) {
            const chart = snapshot.charts[period];
            if (chart) revisions[period] = chart.revision;
        }
        return { run_id: runId, revisions };
    }

    retain(mode: AppMode, periods: ReadonlyMap<string, string>, active?: string) {
        const symbols = this.modes.get(mode)?.symbols;
        if (!symbols) return;
        for (const [symbol, snapshot] of symbols) {
            if (symbol === active) continue;
            const period = periods.get(symbol);
            if (period === undefined) {
                symbols.delete(symbol);
                continue;
            }
            for (const tf of Object.keys(snapshot.charts)) {
                if (tf === '1d' || tf === period) continue;
                delete snapshot.charts[tf];
                delete snapshot.warnings[tf];
            }
        }
    }

    invalidate(mode: AppMode, daily?: number, intraday?: Record<string, number>) {
        const bucket = this.modes.get(mode);
        if (!bucket) return;
        bucket.intraday = intraday;
        for (const [symbol, snapshot] of bucket.symbols) {
            if (symbol.startsWith('index:')) continue;
            if (daily !== undefined && snapshot.charts['1d']?.revision !== daily)
                delete snapshot.charts['1d'];
            const revision = intraday?.[symbol];
            if (revision === undefined) continue;
            for (const [period, chart] of Object.entries(snapshot.charts)) {
                if (period !== '1d' && chart.revision < revision) {
                    delete snapshot.charts[period];
                    delete snapshot.warnings[period];
                }
            }
        }
    }

    receive(mode: AppMode, view: View, preload = false) {
        const bucket = this.modes.get(mode);
        if (!bucket || bucket.id !== (view.history_id ?? view.run_id)) return;
        const snapshot: ChartSnapshot = bucket.symbols.get(view.symbol) ?? { charts: {}, warnings: {} };
        const daily = view.charts['1d'];
        const acceptsSummary = daily && (!snapshot.charts['1d'] || snapshot.charts['1d'].revision <= daily.revision);
        for (const [period, chart] of Object.entries(view.charts)) {
            // A preload may finish after the list has already published a newer window.
            if (period !== '1d' && chart.revision < (bucket.intraday?.[view.symbol] ?? 0)) continue;
            const previous = snapshot.charts[period];
            if (previous && (previous.revision > chart.revision || preload && previous.revision === chart.revision)) continue;
            const warning = view.status.warnings?.[period];
            if (chart.bars !== undefined) snapshot.charts[period] = chart;
            else if (previous?.revision === chart.revision && (mode === 'monitor' || !warning))
                snapshot.charts[period] = { ...previous, ...chart };
            if (warning) snapshot.warnings[period] = warning;
            else delete snapshot.warnings[period];
        }
        if (acceptsSummary && view.summary) snapshot.summary = view.summary;
        bucket.symbols.set(view.symbol, snapshot);
        return snapshot;
    }

    has(target: ChartTarget) {
        const snapshot = this.get(target.mode, target.symbol);
        return !!snapshot?.charts[target.timeframe] && (target.only || !!snapshot.charts['1d']);
    }

    stopPreload() {
        this.preload.abort();
        this.preload = new AbortController();
        this.reading.clear();
        this.queue.clear();
    }

    warm(targets: ChartTarget[], changed: (target: ChartTarget) => void) {
        this.queue.clear();
        for (const target of targets) {
            if (this.has(target)) continue;
            const { mode, historyId, symbol, timeframe } = target;
            const key = [mode, historyId, symbol, timeframe].join('/');
            if (!this.reading.has(key)) this.queue.set(key, target);
        }
        // Leave connections free for the selected chart and user actions.
        while (this.reading.size < 3 && this.queue.size)
            void this.readQueue(this.preload.signal, changed);
    }

    private async readQueue(signal: AbortSignal, changed: (target: ChartTarget) => void) {
        for (const [key, target] of this.queue) {
            this.queue.delete(key);
            if (this.has(target)) continue;
            this.reading.add(key);
            try {
                const view = await this.read(target, signal);
                if (!signal.aborted && view && this.receive(target.mode, view, true)) changed(target);
            } catch {
                // Visible selections receive errors from their own stream.
            }
            if (signal.aborted) return;
            this.reading.delete(key);
        }
    }

    async read(target: ChartTarget, signal: AbortSignal, page: number | 'full' = 0, at?: number): Promise<View | undefined> {
        const { mode, symbol, timeframe, historyId, only } = target;
        const query = new URLSearchParams({ mode, symbol, timeframe });
        if (page !== 'full') query.set('limit', String(CHART_WINDOW_BARS));
        if (only) query.set('only', '1');
        if (at !== undefined) query.set('at', String(at));
        else if (page && page !== 'full') query.set('page', String(page));
        const response = await fetch('/v1/chart?' + query, { cache: 'no-store', signal });
        if (!response.ok) throw new Error('Chart history unavailable');
        const view: View = await response.json();
        if (!signal.aborted && this.modes.get(mode)?.id === historyId && (view.history_id ?? view.run_id) === historyId &&
            view.app_mode === mode && view.symbol === symbol && view.timeframe === timeframe) return view;
    }
}
