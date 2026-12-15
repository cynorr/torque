import { $ } from './types.js';
import { listMinimumWidth } from './symbol-row.js';
// One chart group and one list; every visible chart has the same width.
const LIST_WIDTH_ALLOWANCE = 16;
const CHART_MIN_WIDTH = 320;
const DIVIDER_WIDTH = 12;
const WORKSPACE_PADDING = 20;
export function initLayout() {
    const root = $('workspace');
    const toolbars = Array.from(root.querySelectorAll('.list-heading, .scan-navigation, .list-tools, .holdings-heading'));
    let listRatio = null, watchlistWidth = 0, holdingsWidth = 0;
    function widths() {
        const charts = Array.from(root.querySelectorAll('.chart-panel')).filter(panel => !panel.hidden);
        const count = charts.length;
        const chartMin = Math.max(CHART_MIN_WIDTH, ...charts.map(panel => Number(panel.dataset.minWidth ?? CHART_MIN_WIDTH)));
        const toolbarWidth = Math.max(...toolbars.map(row => row.getClientRects().length ? listMinimumWidth(row) : 0));
        const listMin = Math.max(toolbarWidth, watchlistWidth, root.dataset.mode === 'monitor' ? holdingsWidth : 0) + LIST_WIDTH_ALLOWANCE;
        const minimum = chartMin * count + listMin;
        const available = Math.max(minimum, root.parentElement.clientWidth - WORKSPACE_PADDING - DIVIDER_WIDTH * count);
        const list = listRatio === null ? listMin : Math.max(listMin, Math.min(available * listRatio, available - chartMin * count));
        return { count, chartMin, listMin, minimum, available, list };
    }
    function paint() {
        const { count, minimum, available, list } = widths();
        root.style.minWidth = `${minimum + WORKSPACE_PADDING + DIVIDER_WIDTH * count}px`;
        root.style.gridTemplateColumns = [...Array(count).fill((available - list) / count), list].map(value => `${value}px`).join(` ${DIVIDER_WIDTH}px `);
    }
    function resized(initial, delta) {
        listRatio = Math.max(initial.listMin, Math.min(initial.list - delta, initial.available - initial.chartMin * initial.count)) / initial.available;
        paint();
    }
    const handle = $('divider-1');
    handle.addEventListener('pointerdown', event => {
        const start = event.clientX, initial = widths();
        handle.setPointerCapture(event.pointerId);
        document.body.classList.add('resizing');
        const move = (e) => resized(initial, e.clientX - start);
        const end = () => { handle.removeEventListener('pointermove', move); document.body.classList.remove('resizing'); };
        handle.addEventListener('pointermove', move);
        handle.addEventListener('lostpointercapture', end, { once: true });
    });
    handle.addEventListener('dblclick', () => { listRatio = null; paint(); });
    handle.addEventListener('keydown', event => {
        if (!['ArrowLeft', 'ArrowRight'].includes(event.key))
            return;
        event.preventDefault();
        event.stopPropagation();
        resized(widths(), event.key === 'ArrowRight' ? 12 : -12);
    });
    new ResizeObserver(() => paint()).observe(root);
    paint();
    return { setMode(mode) {
            if (root.dataset.mode === mode)
                return;
            root.dataset.mode = mode;
            listRatio = null;
            $('intraday-panel').dataset.minWidth = String(mode === 'monitor' ? 540 : CHART_MIN_WIDTH);
            handle.setAttribute('aria-label', 'Resize charts and watchlist');
            paint();
        }, setWatchlistWidth(width) {
            if (watchlistWidth === width)
                return;
            watchlistWidth = width;
            paint();
        }, setHoldingsWidth(width) {
            if (holdingsWidth === width)
                return;
            holdingsWidth = width;
            if (root.dataset.mode === 'monitor')
                paint();
        } };
}
