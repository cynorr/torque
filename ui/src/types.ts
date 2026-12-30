export const $ = (id: string) => document.getElementById(id)!;
export const money = (n?: number | null) => n == null ? '—' : n.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: n < 1 ? 4 : 2 });
function compactFormat(maximumFractionDigits: number, minimumFractionDigits = 0) {
    const formatter = new Intl.NumberFormat('en-US', { notation: 'compact', maximumFractionDigits, minimumFractionDigits });
    return (n?: number | null) => n == null ? '—' : formatter.format(n);
}
export const compact = compactFormat(2);
export const mdvText = compactFormat(0);
export const dollarVolText = compactFormat(1, 1);
const dayFormat = new Intl.DateTimeFormat('en-CA', { timeZone: 'America/New_York', year: 'numeric', month: '2-digit', day: '2-digit' });
export const dayKey = (time: number) => dayFormat.format(new Date(time * 1000));
export const nyTime = new Intl.DateTimeFormat('en-GB', { timeZone: 'America/New_York', hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23' });
export type PipelineStage = {
    status: 'idle' | 'running' | 'ready' | 'error';
    target: string | null;
    updated_at: string | null;
    error: string | null;
};
export type MassiveState = {
    target_date: string;
    ready: boolean;
    running: boolean;
    error?: string;
    daily: PipelineStage;
    splits: PipelineStage;
    bars: PipelineStage & { input_revision: string | null };
    features: PipelineStage & { date: string | null; input_revision: string | null };
};
export function scanProgress(value: MassiveState) {
    const labels = {
        daily: { active: 'Downloading daily', failed: 'Daily download failed' },
        splits: { active: 'Updating splits', failed: 'Split update failed' },
        bars: { active: 'Building daily bars', failed: 'Daily bar build failed' },
        features: { active: 'Building features', failed: 'Feature build failed' },
    };
    const stages = Object.keys(labels) as (keyof typeof labels)[];
    const active = stages.find(key => value[key].status === 'running');
    const failed = stages.find(key => value[key].status === 'error' || value[key].error);
    const warning = failed ? labels[failed].failed : value.error ? 'Pipeline status could not be saved' : '';
    const progress = active ? labels[active].active : value.running ? 'Preparing scan' : !value.ready && !warning ? 'Scan not ready' : '';
    const text = progress ? progress + ' · ' + value.target_date : '';
    return { text, running: !!active || value.running, warning };
}
export type Row = {
    time: number;
    open: number;
    high: number;
    low: number;
    close: number;
    volume: number | null;
    turnover?: number | null;
    turnover_comparison?: {
        average: number | null;
        samples: number;
        percent: number | null;
    };
};
export type Point = {
    time: number;
    value: number;
};
export type AppMode = 'scan' | 'monitor' | 'review';
export type SelectionSource = 'watchlist' | 'holdings' | 'review';
export type ChartData = {
    as_of?: number;
    revision: number;
    bars?: Row[];
    indicators?: Record<string, Point[]>;
    active: Row | null;
    indicator_preview: Record<string, Point>;
    volume_mode?: 'turnover' | 'shares';
    window?: { page: number; offset: number; total: number };
};
export type QuoteValue = {
    last_price: number;
    cumulative_volume: number;
    timestamp: number;
    trade_session: string;
    high?: number | null;
    low?: number | null;
    prev_close?: number | null;
    bid_price?: number;
    ask_price?: number;
};
export type Quote = {
    regular: QuoteValue | null;
    extended: Record<string, QuoteValue>;
    latest: QuoteValue | null;
    connection_health: string;
    error: string | null;
    current_regular_session?: boolean;
};
export type Ticker = {
    [key: string]: unknown;
    symbol: string;
    ticker: string;
    status: string;
    status_at?: string;
    is_new?: boolean;
    section?: string;
    tags?: string[];
    candidate?: boolean;
    etf?: boolean;
    returns?: Record<string, number>;
    triage?: {
        tier: string; name: string; reasons: string[]; order: number;
        review?: 'setups' | 'momentum' | 'etf' | null; trend?: boolean | null;
        base?: number | null; periods?: number; momentum_windows?: string[];
        peers?: Record<string, [number, number]>; underlying?: string; multiple?: number;
        cleared?: string | null; pivots?: { day: string; price: number; confirmed: string }[] | null;
        recent?: boolean; hl?: boolean; ll?: boolean; undercut?: string | null; leader?: boolean;
        run?: number | null; depth?: number | null; age?: number | null; width3?: number | null;
        width5?: number | null; contraction?: boolean | null;
        high_context?: { day: string; price: number; drawdown: number; sessions: number } | null;
        ranks?: Record<string, [number, number]>;
        paths: Record<string, { name: string; matched: boolean; levels: Record<string, number>; reasons: string[] }>;
        nearby?: { source: string; side: string; distance: number; price: number }[];
        missing?: string[];
    };
    pinned?: boolean;
    pin_index?: number;
    excluded_at?: string;
    quote?: Quote;
    close?: number | null;
    adr20?: number | null;
    mdv20?: number | null;
    earnings_warning_days?: number;
    days_to_earnings?: number | null;
};
export type View = {
    trade_reference?: { atr20: number | null; ema10: number | null; ema20: number | null;
        high: number | null; low: number | null; server_time: number; session_close: number | null; release_at: number | null };
    type?: string;
    request_id?: number;
    symbol: string;
    timeframe: string;
    server_time: number;
    run_id: string;
    history_id?: string;
    mode?: string;
    app_mode?: AppMode;
    mock?: boolean;
    charts: Record<string, ChartData>;
    quote: Quote;
    summary?: {
        adr20: number | null;
        mdv20: number | null;
        samples: number;
    };
    status: {
        stage: 'loading' | 'basic' | 'full';
        errors: string[];
        refreshing?: boolean;
        warnings?: Record<string, string>;
    };
};
export function extendedQuote(quote?: Quote) {
    const latest = quote?.latest;
    return latest && latest.trade_session !== 'Intraday' ? latest : undefined;
}

export const selectionRequest = (symbol: string, timeframe: string, request_id: number, mode: AppMode, source: SelectionSource,
    cached?: { run_id: string; revisions: Record<string, number> }) => ({ type: 'select', symbol, timeframe, request_id, mode, source, ...cached });
