import { attentionState } from './attention.js';
import { installPalette } from './palette.js';
import { $, dayKey, money, mdvText, nyTime, scanProgress, selectionRequest } from './types.js';
import { Panel, linkTradingDay } from './chart.js';
import { ChartHistory } from './chart-history.js';
import { ChartViewport } from './chart-viewport.js';
import { CHART_WINDOW_BARS } from './chart-settings.js';
import { Watchlist } from './list.js';
import { initLayout } from './layout.js';
import { ScanControls } from './scan.js';
import { post } from './api.js';
import { TradeController } from './trade.js';
import { TradeFeedback } from './trade-feedback.js';
import { SchwabHoldings } from './schwab-holdings.js';
import { AlertController } from './alerts.js';
import { AdditionalInfoDisplay, acceptsAdditional } from './additional-info.js';
import { setWarning, warningButton, warningCapsule } from './warnings.js';
import { ReviewList, reviewProgress } from './review.js';
import { ReviewCharts } from './review-charts.js';
installPalette();
const layout = initLayout();
const daily = new Panel('daily', true), intraday = new Panel('intraday', false);
const history = new ChartHistory();
const dailyWindow = new ChartViewport(daily, history, chartWindowChanged);
const intradayWindow = new ChartViewport(intraday, history, chartWindowChanged);
const dayLink = linkTradingDay(daily, intraday, () => { if (appMode === 'review')
    review.clearEvent(); }, (panel, time) => { if (activeTimeframe() !== '1d')
    void (panel === daily ? dailyWindow : intradayWindow).seek(time, undefined, dayKey(time)); });
const additional = new AdditionalInfoDisplay();
const dailyWarning = warningButton($('daily-warning'), 'Daily data warning');
const intradayWarning = warningButton($('intraday-warning'), 'Intraday data warning');
const earningsWarning = warningButton($('earnings-warning'), 'Earnings coverage warning');
let symbol = '', epoch = 0;
const intradayTimeframes = new Map();
const intradayOverrides = new Set();
let socket = null;
let appDisconnected = false, quoteHealth = null;
let reconnectTimer, lastMessage = 0, reconnectDelay = 1000, currentView = null;
let readyKey = '', readySince = 0, lastStage = '';
let selectionSource = 'watchlist', holdingKey = '';
const watchlist = new Watchlist(next => select(next, 'watchlist', ''), applyList, toggleAutoPause, layout.setWatchlistWidth);
let appMode = 'monitor', scanDate = '', modePending = false;
const modes = ['scan', 'monitor', 'review'];
const intradayPeriods = ['1h', '30m', '15m', '5m', '1m'];
const modeLists = new Map();
const modeSelections = new Map();
const entryLoads = new Set();
let intradaySymbol = '';
const review = new ReviewList((next, position) => select(next, 'review', '', position), () => ({
    daily: daily.position(), intraday: intraday.position(),
}), () => watchlist.render(), applyList, layout.setWatchlistWidth);
const reviewCharts = new ReviewCharts(dailyWindow, intradayWindow, dayLink, review);
const feedback = new TradeFeedback();
const trade = new TradeController([daily, intraday], () => modePending || symbol.startsWith('index:') || !dailyWindow.ready || !intradayWindow.ready ? 'review' : appMode, notice => feedback.notice(notice));
const intradayReset = $('intraday-latest');
function resetIntraday() {
    intraday.resetLatest();
    if (appMode === 'monitor')
        void trade.refreshQuote(true);
}
$('daily-latest').addEventListener('click', () => daily.resetLatest());
intradayReset.addEventListener('click', resetIntraday);
const schwab = new SchwabHoldings((next, key) => select(next, 'holdings', key), () => appMode === 'monitor' && selectionSource === 'holdings', id => { if (!modePending)
    void trade.cancel(id); }, layout.setHoldingsWidth, toggleAutoPause);
const scan = new ScanControls(applyList, () => { watchlist.render(); const rows = scan.visible(watchlist.tickers); if (selectionSource === 'watchlist' && !rows.some(row => row.symbol === symbol))
    select(rows[0]?.symbol ?? ''); });
watchlist.scan = scan;
const alerts = new AlertController([daily, intraday], panel => {
    if (symbol.startsWith('index:') || panel.comparing)
        return '';
    const ready = panel === daily ? dailyWindow.ready : appMode === 'monitor' && intradayWindow.ready;
    if (appMode === 'scan' && !watchlist.tickers.some(row => row.symbol === symbol))
        return '';
    return !modePending && ready ? symbol : '';
}, () => appMode, value => {
    watchlist.attention = schwab.attention = attentionState(value);
    watchlist.render();
    schwab.render();
});
trade.onEditing = active => alerts.setTradeEditing(active);
schwab.onPreview = id => trade.previewFill(id);
function toggleAutoPause(next) { void alerts.toggleAutoPause(next); }
function showConnection() {
    warningCapsule($('connection-warning'), appDisconnected ? 'App disconnected' :
        quoteHealth === 'DISCONNECTED' ? 'Longbridge disconnected' : '');
}
function streamReady() {
    return !appDisconnected && socket?.readyState === WebSocket.OPEN && Date.now() - lastMessage <= 15000;
}
function applyList(data, preview = false) {
    const nextMode = data.app_mode ?? 'monitor';
    const reviewState = nextMode === 'review' ? data.review : undefined;
    const modeChanged = nextMode !== appMode;
    const previousContext = modeLists.get(appMode);
    const previousTimeframe = activeTimeframe();
    const previousEpoch = epoch;
    const changed = modeChanged || (nextMode === 'scan' && data.date !== scanDate) ||
        (!!previousContext && listId(previousContext) !== listId(data)) ||
        (!!reviewState && reviewState.session !== review.data?.session);
    if (appMode === 'review' && nextMode !== 'review')
        review.remember();
    if (changed || !data.index_rows?.some(row => row.symbol === 'index:IXIC'))
        stopComparison();
    if (changed)
        history.stopPreload();
    const entry = changed ? entryFor(nextMode, data) : undefined;
    if (!preview)
        storeList(nextMode, data);
    appMode = nextMode;
    scanDate = data.date ?? '';
    quoteHealth = data.quote_health ?? null;
    showConnection();
    if (changed)
        intraday.showPriceDayMarkers(false);
    $('daily-state').hidden = appMode !== 'monitor';
    $('intraday-state').hidden = appMode === 'review';
    if (modeChanged) {
        $('intraday-state').textContent = '';
        $('intraday-state').className = 'state';
    }
    intradayReset.title = appMode === 'monitor' ? 'Reset view & refresh Bid/Ask' : 'Reset view & go to latest';
    intradayReset.setAttribute('aria-label', 'Intraday: ' + intradayReset.title);
    layout.setMode(appMode);
    if (modeChanged)
        daily.resetLatest(false);
    document.querySelectorAll('[data-app-mode]').forEach(button => {
        button.classList.toggle('active', button.dataset.appMode === appMode);
        const reviewError = button.dataset.appMode === 'review' ? data.review_error : undefined;
        button.hidden = (button.dataset.appMode === 'monitor' && data.mock === true) ||
            (button.dataset.appMode === 'review' && !data.review_available && !reviewError);
        button.disabled = modePending || data.mode === 'simulation' || !!reviewError;
        if (button.dataset.appMode === 'review')
            button.title = reviewError ?? '';
    });
    $('mock-data').hidden = !data.mock;
    $('symbol-count').hidden = appMode !== 'scan';
    const progress = $('scan-progress');
    const status = reviewState ? reviewProgress(reviewState) : appMode === 'scan' && data.massive ? scanProgress(data.massive) : null;
    progress.hidden = !status?.text;
    if (progress.textContent !== (status?.text ?? ''))
        progress.textContent = status?.text ?? '';
    warningCapsule($('scan-warning'), status?.warning ?? '');
    setWarning(earningsWarning, appMode === 'scan' && data.earnings_warning ? 'Earnings data may be stale' : '');
    $('list-divider').dataset.running = String(!!status?.running);
    scan.update(data);
    watchlist.useReview(reviewState ? review : undefined);
    if (changed) {
        symbol = '';
        watchlist.selected = '';
        selectionSource = 'watchlist';
        holdingKey = '';
        schwab.selected = '';
        ++epoch;
    }
    feedback.update(preview ? null : data.schwab ?? null, streamReady());
    trade.update(preview ? null : data.schwab ?? null, feedback.today);
    watchlist.quoteWarnings = schwab.quoteWarnings = appDisconnected ? {} : data.quote_warnings ?? {};
    schwab.update(data.schwab ?? null, data.current_regular_session === true, data.intraday, preview ? undefined : feedback.today);
    if (reviewState) {
        $('workspace-error').textContent = '';
        $('simulation').hidden = true;
        review.update(reviewState);
        if (changed)
            review.restore();
        else if (review.selected !== symbol)
            select(review.selected, 'review');
        else {
            watchlist.render();
            renderSelection();
        }
        if (!preview)
            warmCharts();
        return;
    }
    watchlist.update(data, !entry && selectionSource === 'watchlist', !entry);
    if (entry) {
        const valid = entry.source === 'holdings' ? schwab.has(entry.symbol) : scan.visible(watchlist.tickers).some(row => row.symbol === entry.symbol);
        if (valid)
            select(entry.symbol, entry.source, entry.symbol);
        else {
            const first = scan.visible(watchlist.tickers)[0];
            if (first)
                select(first.symbol, 'watchlist');
        }
    }
    if (selectionSource === 'holdings' && !schwab.has(holdingKey)) {
        const first = schwab.first();
        if (first)
            select(first.symbol, 'holdings', first.key);
        else
            select(scan.visible(watchlist.tickers)[0]?.symbol ?? '', 'watchlist');
    }
    else if (!symbol && schwab.first()) {
        const first = schwab.first();
        select(first.symbol, 'holdings', first.key);
    }
    if (changed && !symbol)
        select('');
    if (symbol && previousEpoch === epoch && previousTimeframe !== activeTimeframe())
        select(symbol);
    if (!preview) {
        trade.setSymbol(symbol);
        warmCharts();
    }
}
function state(text, kind = '') {
    if (appMode !== 'monitor')
        return;
    for (const id of ['daily', 'intraday']) {
        const node = $(id + '-state');
        node.textContent = text;
        node.className = 'state ' + kind;
    }
}
function showState(view) {
    const warnings = appDisconnected ? undefined : view.status.warnings;
    if (!comparison)
        setWarning(dailyWarning, warnings?.['1d']);
    const timeframe = view.timeframe === '1h' ? '30m' : view.timeframe;
    if (!comparison && appMode === 'monitor')
        setWarning(intradayWarning, warnings?.[timeframe]);
    if (appMode !== 'monitor')
        return;
    const key = view.run_id + '/' + symbol;
    if (key !== readyKey || lastStage !== view.status.stage) {
        readyKey = key;
        lastStage = view.status.stage;
        readySince = Date.now();
    }
    if (appDisconnected || quoteHealth === 'DISCONNECTED')
        state('');
    else if (view.quote.connection_health === 'CONNECTING')
        state('Loading');
    else if (view.status.refreshing)
        state('Refreshing');
    else if (view.status.stage === 'loading')
        state('Loading');
    else if (view.status.stage === 'basic')
        state('Ready', 'basic');
    else
        state(Date.now() - readySince < 3000 ? 'Ready' : '', 'full');
}
function showDailyMdv(value) {
    const formatted = mdvText(value);
    const unit = formatted.match(/[KMBT]$/)?.[0] ?? '';
    $('daily-mdv-value').textContent = unit ? formatted.slice(0, -1) : formatted;
    $('daily-mdv-unit').textContent = unit;
}
function activeTimeframe() { return rememberedTimeframe(appMode, symbol); }
function showIntraday() {
    const visible = (appMode === 'monitor') !== intradayOverrides.has(timeframeKey());
    layout.setIntraday(visible && activeTimeframe() !== '1d');
}
function rememberedTimeframe(mode, ticker, tab = review.tab) {
    const data = modeLists.get(mode);
    if (mode === 'scan' && (ticker.startsWith('index:') || !data?.intraday_revisions))
        return '1d';
    return intradayTimeframes.get(timeframeKey(mode, ticker, tab)) ?? data?.default_timeframe ?? '1h';
}
function timeframeKey(mode = appMode, ticker = symbol, tab = review.tab) {
    const scope = mode === 'monitor' ? 'monitor/' + modeLists.get(mode)?.monitor_day : mode === 'review' ? tab : mode;
    return scope + '/' + ticker;
}
function listId(data) { return data.history_id ?? data.run_id ?? data.review?.session ?? ''; }
function storeList(mode, data) {
    modeLists.set(mode, data);
    history.use(mode, listId(data));
    history.invalidate(mode, data.daily_revision, data.review?.chart_revisions ?? data.intraday_revisions);
}
function entryFor(mode, data) {
    if (mode === 'review' && data.review) {
        const ticker = review.entry(data.review);
        return ticker ? { symbol: ticker, source: 'review' } : undefined;
    }
    const remembered = modeSelections.get(mode);
    const list = mode === 'scan' ? data.preferences?.activeList ?? 'discover' : 'focus';
    const holdings = new Set(data.holding_symbols ?? []);
    const members = data.board.filter(row => row.status === list && !holdings.has(row.symbol));
    if (list === 'focus')
        members.push(...(data.index_rows ?? []));
    if (remembered?.source === 'holdings' && data.schwab?.rows.some(row => row.symbol === remembered.symbol))
        return remembered;
    const ticker = members.find(row => row.symbol === remembered?.symbol) ?? members[0];
    if (ticker)
        return { symbol: ticker.symbol, source: 'watchlist' };
    const holding = data.schwab?.rows[0];
    return holding ? { symbol: holding.symbol, source: 'holdings' } : undefined;
}
function chartTarget(mode, data, ticker, timeframe, only = false) {
    return { mode, symbol: ticker, timeframe, historyId: listId(data), only };
}
function modePeriods(mode, data) {
    const periods = new Map();
    if (mode === 'review' && data.review) {
        const other = review.tab === 'trades' ? 'focus' : 'trades';
        for (const tab of [other, review.tab]) {
            for (const row of data.review[tab])
                periods.set(row.symbol, rememberedTimeframe(mode, row.symbol, tab));
        }
        for (const ticker of data.review.unclassified)
            periods.set(ticker, rememberedTimeframe(mode, ticker));
    }
    else {
        const holdings = new Set(data.holding_symbols ?? []);
        for (const row of data.research?.rows ?? [])
            periods.set(row.symbol, rememberedTimeframe(mode, row.symbol));
        for (const row of [...data.board, ...(data.index_rows ?? [])])
            if (!holdings.has(row.symbol))
                periods.set(row.symbol, rememberedTimeframe(mode, row.symbol));
        for (const row of data.schwab?.rows ?? [])
            periods.set(row.symbol, rememberedTimeframe(mode, row.symbol));
    }
    return periods;
}
function loadEntries(current) {
    for (const mode of modes) {
        if (mode === appMode || modeLists.has(mode) || entryLoads.has(mode) || current.mode === 'simulation' ||
            (mode === 'monitor' && current.mock) || (mode === 'review' && !current.review_available))
            continue;
        entryLoads.add(mode);
        void fetch('/v1/scan?mode=' + mode).then(async (response) => {
            if (!response.ok)
                return;
            const data = await response.json();
            if (mode === appMode || modeLists.has(mode))
                return;
            storeList(mode, data);
            warmCharts();
        }).catch(() => { }).finally(() => entryLoads.delete(mode));
    }
}
function warmCharts() {
    const data = modeLists.get(appMode);
    if (!data || modePending || document.hidden || appDisconnected ||
        socket?.readyState !== WebSocket.OPEN)
        return;
    loadEntries(data);
    const targets = [];
    const periods = modePeriods(appMode, data);
    history.retain(appMode, periods, symbol);
    const neighbors = selectionSource === 'holdings' ? schwab.nearbySymbols() : watchlist.nearbySymbols();
    for (const ticker of neighbors) {
        const timeframe = periods.get(ticker);
        if (timeframe)
            targets.push(chartTarget(appMode, data, ticker, timeframe));
    }
    for (const [mode, list] of modeLists) {
        if (mode === appMode)
            continue;
        const entry = entryFor(mode, list);
        const timeframe = entry && rememberedTimeframe(mode, entry.symbol);
        history.retain(mode, entry && timeframe ? new Map([[entry.symbol, timeframe]]) : new Map());
        if (entry && timeframe)
            targets.push(chartTarget(mode, list, entry.symbol, timeframe));
    }
    if (symbol && dailyWindow.ready && intradayWindow.ready && activeTimeframe() !== '1d') {
        for (const timeframe of intradayPeriods)
            if (timeframe !== activeTimeframe() && (timeframe !== '1m' || appMode === 'monitor'))
                targets.push(chartTarget(appMode, data, symbol, timeframe, true));
    }
    for (const [ticker, timeframe] of periods)
        if (ticker !== symbol)
            targets.push(chartTarget(appMode, data, ticker, timeframe));
    history.warm(targets, target => {
        if (target.mode === appMode && target.symbol === symbol)
            renderSelection();
    });
}
function showClock(time) {
    document.querySelectorAll('.clock').forEach(node => node.textContent = nyTime.format(new Date(time * 1000)) + ' ET');
}
function showSummary(summary) {
    document.querySelectorAll('.adr').forEach(node => node.textContent = summary?.adr20 == null ? '—' : summary.adr20.toFixed(2) + '%');
    showDailyMdv(summary?.mdv20);
}
function chartWindowChanged() {
    if (appMode === 'review' && symbol)
        reviewCharts.draw(symbol, activeTimeframe());
    else
        dayLink.restore();
}
function renderSelection() {
    const timeframe = activeTimeframe();
    const snapshot = history.get(appMode, symbol);
    const dayChanged = dailyWindow.receive(snapshot?.charts['1d']);
    const intraChanged = timeframe !== '1d' && intradayWindow.receive(snapshot?.charts[timeframe]);
    if (dailyWindow.ready) {
        document.querySelectorAll('.symbol').forEach(node => node.textContent = symbol.replace(/^index:/, '').replace('.US', '') || '—');
        if (dailyWindow.comparing)
            $('daily-panel').querySelector('.symbol').textContent = 'IXIC';
        else
            showSummary(snapshot?.summary);
    }
    if (intradayWindow.ready && timeframe !== '1d')
        intradaySymbol = symbol;
    if (appMode === 'monitor') {
        $('intraday-empty').textContent = (timeframe === '1m' && snapshot?.warnings[timeframe]) || 'Loading';
    }
    else if (symbol && timeframe !== '1d') {
        if (intradayWindow.ready && !intradayWindow.comparing)
            $('intraday-panel').querySelector('.last-price').textContent = money(snapshot?.charts[timeframe]?.bars?.at(-1)?.close);
        if (appMode === 'scan') {
            const data = modeLists.get('scan');
            const cutoff = snapshot?.charts[timeframe]?.as_of;
            const stamp = cutoff ? dayKey(cutoff) + ' ' + nyTime.format(cutoff * 1000).slice(0, 5) + ' ET' : '';
            $('intraday-state').textContent = stamp ? 'Alpaca · ' + stamp : 'Alpaca';
            const error = snapshot?.charts[timeframe]?.bars?.length === 0 ? data?.intraday_error : null;
            setWarning(intradayWarning, error || snapshot?.warnings[timeframe]);
            $('intraday-empty').textContent = error || (data?.intraday_loading ? 'Preparing Alpaca history' : snapshot?.warnings[timeframe] || 'Loading');
        }
        else {
            const dailyError = snapshot?.warnings['1d'] ?? review.data?.daily_error ?? undefined;
            const intradayError = snapshot?.warnings[timeframe] ?? review.data?.errors[symbol];
            setWarning(dailyWarning, dailyError);
            setWarning(intradayWarning, intradayError);
            $('daily-empty').textContent = dailyError ? 'History unavailable' : dailyWindow.ready ? 'No Daily history' : 'Waiting for Daily data';
            $('intraday-empty').textContent = intradayError ? 'History unavailable' : 'Waiting for intraday history';
        }
    }
    if (dayChanged || intraChanged || appMode === 'review')
        chartWindowChanged();
}
function apply(view) {
    const timeframe = activeTimeframe();
    if (modePending || view.symbol !== symbol || view.timeframe !== timeframe || (view.app_mode && view.app_mode !== appMode))
        return;
    const data = modeLists.get(appMode);
    if (!data || !history.receive(appMode, view))
        return;
    renderSelection();
    if (view.charts['1d']?.bars !== undefined || view.charts[timeframe]?.bars !== undefined)
        warmCharts();
    if (appMode === 'review') {
        showClock(view.server_time);
        return;
    }
    currentView = view;
    if (dailyWindow.ready && !dailyWindow.comparing)
        daily.setQuotePrice(view.quote, appMode !== 'scan');
    if (appMode !== 'scan' && intradayWindow.ready && !intradayWindow.comparing)
        intraday.setQuotePrice(view.quote, true);
    const quote = appMode === 'scan' || !intradayWindow.ready ? null : view.quote.latest;
    if (appMode === 'monitor' && intradayWindow.ready && !intradayWindow.comparing)
        document.querySelectorAll('.last-price').forEach(node => node.textContent = money(quote?.last_price));
    showClock(view.server_time);
    const bid = quote?.bid_price, ask = quote?.ask_price;
    document.querySelectorAll('.spread').forEach(node => { node.hidden = !bid && !ask; const sell = node.querySelector('.bid'), buy = node.querySelector('.ask'); sell.hidden = !bid; buy.hidden = !ask; sell.textContent = `Sell ${money(bid)}`; buy.textContent = `Buy ${money(ask)}`; });
    $('simulation').hidden = view.mode !== 'simulation';
    showState(view);
    trade.setSymbol(symbol);
    if (!symbol.startsWith('index:'))
        trade.view(view);
    alerts.redraw();
    if (!symbol.startsWith('index:'))
        void alerts.read(view.symbol);
}
function select(next, source = selectionSource, key = holdingKey, position) {
    stopComparison();
    if (appMode !== 'review' && !modePending && !next.startsWith('index:'))
        void alerts.read(next);
    if (next !== symbol || source !== selectionSource || position)
        dayLink.clear();
    symbol = next;
    showIntraday();
    if (next)
        modeSelections.set(appMode, { symbol: next, source });
    alerts.changeSymbol();
    selectionSource = source;
    holdingKey = source === 'holdings' ? key : '';
    const timeframe = activeTimeframe();
    ++epoch;
    currentView = null;
    const data = modeLists.get(appMode);
    const context = appMode + '/' + (data ? listId(data) : scanDate) + '/' + symbol + '/';
    const target = (period) => data && symbol ? chartTarget(appMode, data, symbol, period, true) : undefined;
    dailyWindow.setTarget(target('1d'), context + '1d');
    intradayWindow.setTarget(timeframe === '1d' ? undefined : target(timeframe), context + timeframe);
    if (appMode === 'scan' && !symbol)
        $('intraday-state').textContent = '';
    if (source === 'review')
        reviewCharts.select(position);
    sendSelection();
    additional.update(null);
    document.querySelectorAll('.last-price').forEach(node => node.textContent =
        !intradayWindow.ready && intradaySymbol ? intradaySymbol.replace(/^index:/, '').replace('.US', '') : '—');
    document.querySelectorAll('.spread').forEach(node => node.hidden = true);
    setWarning(dailyWarning);
    setWarning(intradayWarning);
    document.querySelectorAll('[data-tf]').forEach(button => { button.classList.toggle('active', button.dataset.tf === timeframe); button.setAttribute('aria-pressed', String(button.dataset.tf === timeframe)); });
    for (const id of ['daily', 'intraday'])
        $(id + '-empty').textContent = symbol ? 'Loading' : 'No symbol selected';
    renderSelection();
    trade.setSymbol(next);
    state(symbol ? 'Loading' : '');
    watchlist.selected = source === 'watchlist' ? symbol : '';
    watchlist.keyboardEnabled = source !== 'holdings';
    schwab.selected = source === 'holdings' ? holdingKey : '';
    schwab.render();
    watchlist.render();
    warmCharts();
}
function sendSelection() {
    if (!modePending && symbol && socket?.readyState === WebSocket.OPEN) {
        const timeframe = activeTimeframe();
        const data = modeLists.get(appMode);
        const selection = selectionRequest(symbol, timeframe, epoch, appMode, selectionSource, history.known(appMode, symbol, timeframe, data?.run_id));
        socket.send(JSON.stringify({ ...selection, limit: CHART_WINDOW_BARS }));
    }
}
function connect() {
    clearTimeout(reconnectTimer);
    const current = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/v1/stream`);
    socket = current;
    current.onopen = () => { if (socket !== current)
        return; lastMessage = Date.now(); reconnectDelay = 1000; sendSelection(); };
    current.onmessage = event => {
        if (socket !== current)
            return;
        lastMessage = Date.now();
        try {
            const data = JSON.parse(event.data);
            if (data.type === 'trade_notice') {
                feedback.notice(data);
                return;
            }
            if (data.type === 'list') {
                appDisconnected = false;
                if (!modePending)
                    applyList(data);
                return;
            }
            if (data.type === 'schwab_quote') {
                if (!modePending && appMode === 'monitor' && data.mode === appMode && data.symbol === symbol && data.request_id === epoch && data.source === selectionSource)
                    trade.updateQuote(data.quote);
                return;
            }
            if (data.type === 'additional_info') {
                const info = data;
                if (acceptsAdditional(info, { symbol, request_id: epoch, mode: appMode, source: selectionSource }))
                    additional.update(info);
                return;
            }
            if (data.type === 'alerts') {
                if (appMode !== 'review')
                    alerts.update(data);
                return;
            }
            const view = data;
            if (view.type === 'view' && view.request_id === epoch)
                apply(view);
        }
        catch {
            current.close();
        }
    };
    current.onclose = () => {
        if (socket !== current)
            return;
        schwab.emphasis.reconnect();
        history.stopPreload();
        for (const mode of modes)
            if (mode !== appMode)
                modeLists.delete(mode);
        if (!appDisconnected) {
            appDisconnected = true;
            feedback.tick(false);
            showConnection();
            watchlist.spreads = undefined;
            watchlist.quoteWarnings = schwab.quoteWarnings = {};
            watchlist.render();
            schwab.render();
        }
        if (currentView)
            showState(currentView);
        else if (appMode !== 'review')
            state('Loading');
        reconnectTimer = window.setTimeout(connect, reconnectDelay);
        reconnectDelay = Math.min(reconnectDelay * 2, 10000);
    };
    current.onerror = () => current.close();
}
document.querySelectorAll('[data-tf]').forEach(button => button.addEventListener('click', () => {
    const timeframe = button.dataset.tf;
    if (!symbol || activeTimeframe() === '1d')
        return;
    const current = activeTimeframe();
    intradayTimeframes.set(timeframeKey(), timeframe);
    if (timeframe === current)
        return;
    select(symbol);
}));
const workspace = $('workspace');
let mousePosition;
let comparison;
async function compareIndex() {
    if (comparison || modePending || appMode === 'review' || !dailyWindow.ready || !daily.rows.length ||
        symbol === 'index:IXIC' || daily.tradeDragging || intraday.tradeDragging || alerts.preview ||
        !modeLists.get(appMode)?.index_rows?.some(row => row.symbol === 'index:IXIC'))
        return;
    const request = comparison = new AbortController();
    const timeframe = activeTimeframe();
    const target = chartTarget(appMode, modeLists.get(appMode), 'index:IXIC', timeframe);
    try {
        const view = await history.read(target, request.signal, 'full');
        if (!view || request.signal.aborted || daily.tradeDragging || intraday.tradeDragging || alerts.preview)
            return;
        const data = view.charts['1d'];
        if (!data?.bars?.length)
            throw new Error();
        dailyWindow.compare(data);
        if (!dailyWindow.comparing)
            throw new Error();
        daily.setQuotePrice(view.quote, appMode !== 'scan');
        showSummary(view.summary);
        if (timeframe !== '1d') {
            const intra = view.charts[timeframe];
            if (intra?.bars?.length && !(appMode === 'scan' && view.status.warnings?.[timeframe]))
                intradayWindow.compare(intra);
            if (intradayWindow.comparing) {
                if (appMode === 'monitor')
                    intraday.setQuotePrice(view.quote, true);
                $('intraday-last-price').textContent = money(appMode === 'monitor' ? view.quote?.latest?.last_price : intra?.bars?.at(-1)?.close);
            }
            $('intraday-panel').classList.toggle('comparison-missing', !intradayWindow.comparing);
            $('intraday-panel').classList.add('comparing');
        }
        $('daily-panel').classList.add('comparing');
        $('trade-ticket').inert = true;
        $('daily-panel').querySelector('.symbol').textContent = 'IXIC';
        setWarning(dailyWarning, view.status.warnings?.['1d']);
        alerts.redraw();
        trade.render();
    }
    catch {
        if (!request.signal.aborted)
            setWarning(dailyWarning, 'IXIC history unavailable');
    }
}
function stopComparison() {
    if (!comparison)
        return;
    comparison.abort();
    comparison = undefined;
    $('daily-panel').classList.remove('comparing');
    $('intraday-panel').classList.remove('comparing', 'comparison-missing');
    intradayWindow.compare();
    $('trade-ticket').inert = false;
    dailyWindow.compare();
    renderSelection();
    if (currentView) {
        daily.setQuotePrice(currentView.quote, appMode !== 'scan');
        if (appMode === 'monitor')
            intraday.setQuotePrice(currentView.quote, true);
    }
    if (appMode === 'monitor' && intradayWindow.ready)
        $('intraday-last-price').textContent = money(currentView?.quote?.latest?.last_price);
    setWarning(dailyWarning, currentView?.status.warnings?.['1d']);
    alerts.redraw();
    trade.render();
}
window.addEventListener('blur', stopComparison);
document.addEventListener('visibilitychange', () => { if (document.hidden)
    stopComparison(); });
document.addEventListener('keyup', event => { if (event.code === 'KeyQ')
    stopComparison(); });
document.addEventListener('keydown', event => {
    if (comparison && ['Delete', 'Backspace'].includes(event.key)) {
        event.preventDefault();
        event.stopImmediatePropagation();
        return;
    }
    if (event.code !== 'KeyQ' || event.repeat || event.ctrlKey || event.altKey || event.metaKey || event.shiftKey ||
        event.isComposing || event.target.closest('input,textarea,select,[contenteditable]'))
        return;
    event.preventDefault();
    void compareIndex();
}, true);
function restoreRowHover(event) {
    if (event.pointerType !== 'mouse')
        return;
    const moved = event.clientX !== mousePosition?.[0] || event.clientY !== mousePosition?.[1];
    mousePosition = [event.clientX, event.clientY];
    if (moved || event.type === 'pointerdown')
        workspace.classList.remove('keyboard-row-nav');
}
document.addEventListener('pointermove', restoreRowHover, { passive: true });
document.addEventListener('pointerdown', restoreRowHover, { capture: true, passive: true });
document.addEventListener('keydown', event => {
    if (event.ctrlKey || event.altKey || event.shiftKey || event.isComposing ||
        event.target.closest('input,textarea,select,[contenteditable]'))
        return;
    if (!event.metaKey && event.code === 'KeyI' && !modePending && symbol && activeTimeframe() !== '1d') {
        event.preventDefault();
        if (event.repeat || alerts.preview)
            return;
        if (intraday.tradeDragging)
            trade.cancelDrag();
        const key = timeframeKey();
        if (!intradayOverrides.delete(key))
            intradayOverrides.add(key);
        showIntraday();
        return;
    }
    if (!event.metaKey && event.code === 'KeyD' && appMode === 'monitor') {
        event.preventDefault();
        if (!event.repeat && !$('intraday-panel').inert)
            intraday.showPriceDayMarkers(true);
        return;
    }
    if (!event.metaKey && event.code === 'KeyM' &&
        (selectionSource === 'holdings' ? schwab.canPause(symbol) : watchlist.canPause(symbol))) {
        event.preventDefault();
        if (!event.repeat)
            toggleAutoPause(symbol);
        return;
    }
    if (!event.metaKey && event.code === 'KeyR') {
        event.preventDefault();
        if (!event.repeat) {
            daily.resetLatest();
            if (!$('intraday-panel').inert)
                resetIntraday();
        }
        return;
    }
    if (appMode === 'review')
        return;
    const key = event.metaKey ? event.key.toLowerCase()
        : event.key === 'Home' ? 'u' : event.key === 'End' ? 'g' : '';
    if (!event.metaKey && key)
        event.preventDefault();
    if (key === 'g') {
        event.preventDefault();
        void watchlist.jumpUnread();
    }
    if (key === 'u' && appMode !== 'scan') {
        event.preventDefault();
        schwab.jumpUnread();
    }
});
document.addEventListener('keyup', event => {
    if (event.code === 'KeyD')
        intraday.showPriceDayMarkers(false);
});
window.addEventListener('blur', () => { trade.cancelDrag(); intraday.showPriceDayMarkers(false); });
document.querySelectorAll('[data-app-mode]').forEach(button => button.addEventListener('click', async () => {
    const mode = button.dataset.appMode;
    if (mode === appMode || modePending)
        return;
    const previous = modeLists.get(appMode);
    const preview = modeLists.get(mode);
    const entry = preview && entryFor(mode, preview);
    modePending = true;
    history.stopPreload();
    document.querySelectorAll('[data-app-mode]').forEach(node => { node.disabled = true; });
    if (preview && entry && history.has(chartTarget(mode, preview, entry.symbol, rememberedTimeframe(mode, entry.symbol))))
        applyList({ ...preview, spreads: undefined, editable: false, trading_enabled: false }, true);
    try {
        const data = await post('mode', { mode });
        modePending = false;
        applyList(data);
        sendSelection();
    }
    catch (error) {
        modePending = false;
        if (previous)
            applyList(previous);
        $('list-notice').textContent = error.message;
    }
}));
setInterval(() => {
    additional.tick();
    schwab.tick();
    feedback.tick(streamReady());
    warmCharts();
    if (appMode === 'review')
        showClock(Date.now() / 1000);
    if (socket?.readyState === WebSocket.OPEN && Date.now() - lastMessage > 15000)
        socket.close();
    if (currentView && socket?.readyState === WebSocket.OPEN)
        showState(currentView);
}, 1000);
document.addEventListener('visibilitychange', () => {
    if (document.hidden) {
        intraday.showPriceDayMarkers(false);
        history.stopPreload();
    }
    else if (symbol && socket?.readyState === WebSocket.OPEN) {
        sendSelection();
        warmCharts();
    }
});
select('');
connect();
