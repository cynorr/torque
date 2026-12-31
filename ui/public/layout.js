import { $ } from './types.js';
import { listMinimumWidth } from './symbol-row.js';
// One chart group and one list; every visible chart has the same width.
const LIST_WIDTH_ALLOWANCE = 16;
export function initLayout() {
    const root = $('workspace');
    const intraday = $('intraday-panel');
    const toolbars = Array.from(root.querySelectorAll('.list-heading, .scan-navigation, .holdings-heading'));
    let listRatio = null, watchlistWidth = 0, holdingsWidth = 0;
    function widths() {
        const count = intraday.inert ? 1 : 2;
        const style = getComputedStyle(root);
        const chartMin = parseFloat(style.getPropertyValue('--chart-panel-min-width'));
        const gap = parseFloat(style.getPropertyValue('--panel-gap'));
        const gutters = parseFloat(style.paddingLeft) + parseFloat(style.paddingRight) + gap * count;
        const toolbarWidth = Math.max(...toolbars.map(row => row.getClientRects().length ? listMinimumWidth(row) : 0));
        const listMin = Math.max(toolbarWidth, watchlistWidth, root.dataset.mode === 'monitor' ? holdingsWidth : 0) + LIST_WIDTH_ALLOWANCE;
        const minimum = chartMin * count + listMin;
        const available = Math.max(minimum, root.parentElement.clientWidth - gutters);
        const list = listRatio === null ? listMin : Math.max(listMin, Math.min(available * listRatio, available - chartMin * count));
        return { count, chartMin, listMin, minimum, available, list, gap, gutters };
    }
    function paint() {
        const { count, minimum, available, list, gap, gutters } = widths();
        root.style.minWidth = `${minimum + gutters}px`;
        // Keep the intraday canvas at its two-panel size under the expanded Daily chart.
        const chart = (available - list - (2 - count) * gap) / 2;
        root.style.gridTemplateColumns = `${chart}px ${gap}px ${chart}px ${gap}px ${list}px`;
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
        const initial = widths();
        resized(initial, event.key === 'ArrowRight' ? initial.gap : -initial.gap);
    });
    new ResizeObserver(() => paint()).observe(root);
    paint();
    return { setIntraday(visible) {
            if (intraday.inert === !visible)
                return;
            intraday.inert = $('chart-gap').hidden = !visible;
            paint();
        }, setMode(mode) {
            if (root.dataset.mode === mode)
                return;
            root.dataset.mode = mode;
            listRatio = null;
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
