export const $ = (id) => document.getElementById(id);
export const money = (n) => n == null ? '—' : n.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: n < 1 ? 4 : 2 });
function compactFormat(maximumFractionDigits, minimumFractionDigits = 0) {
    const formatter = new Intl.NumberFormat('en-US', { notation: 'compact', maximumFractionDigits, minimumFractionDigits });
    return (n) => n == null ? '—' : formatter.format(n);
}
export const compact = compactFormat(2);
export const mdvText = compactFormat(0);
export const dollarVolText = compactFormat(1, 1);
const dayFormat = new Intl.DateTimeFormat('en-CA', { timeZone: 'America/New_York', year: 'numeric', month: '2-digit', day: '2-digit' });
export const dayKey = (time) => dayFormat.format(new Date(time * 1000));
export const nyTime = new Intl.DateTimeFormat('en-GB', { timeZone: 'America/New_York', hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23' });
export function scanProgress(value) {
    const labels = {
        daily: { active: 'Downloading daily', failed: 'Daily download failed' },
        splits: { active: 'Updating splits', failed: 'Split update failed' },
        bars: { active: 'Building daily bars', failed: 'Daily bar build failed' },
        features: { active: 'Building features', failed: 'Feature build failed' },
    };
    const stages = Object.keys(labels);
    const active = stages.find(key => value[key].status === 'running');
    const failed = stages.find(key => value[key].status === 'error' || value[key].error);
    const warning = failed ? labels[failed].failed : value.error ? 'Pipeline status could not be saved' : '';
    const progress = active ? labels[active].active : value.running ? 'Preparing scan' : !value.ready && !warning ? 'Scan not ready' : '';
    const text = progress ? progress + ' · ' + value.target_date : '';
    return { text, running: !!active || value.running, warning };
}
export function extendedQuote(quote) {
    const latest = quote?.latest;
    return latest && latest.trade_session !== 'Intraday' ? latest : undefined;
}
export const selectionRequest = (symbol, timeframe, request_id, mode, source, cached) => ({ type: 'select', symbol, timeframe, request_id, mode, source, ...cached });
