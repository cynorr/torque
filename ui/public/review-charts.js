import { palette } from './palette.js';
const seconds = { '5m': 300, '15m': 900, '30m': 1800, '1h': 3600 };
function eventCandle(panel, timeframe, event) {
    const rows = panel.days.get(event.day);
    if (panel.daily)
        return rows?.[0];
    const time = event.time;
    if (time === undefined)
        return undefined;
    return rows?.find(row => {
        const period = seconds[timeframe];
        const end = row.time + period - (timeframe === '1h' ? row.time % period : 0);
        return row.time <= time && time < end;
    });
}
function seriesMarkers(panel, timeframe, events) {
    const markers = new Map();
    for (const event of events) {
        const row = eventCandle(panel, timeframe, event);
        if (!row)
            continue;
        const time = row.time;
        const marker = event.kind === 'Focus'
            ? { time, position: 'belowBar', shape: 'circle', color: palette.tagNeutral }
            : event.kind === 'Buy'
                ? { time, position: 'belowBar', shape: 'arrowUp', color: palette.candleUp }
                : { time, position: 'aboveBar', shape: 'arrowDown', color: palette.candleDown };
        markers.set(`${time}/${event.kind}`, marker);
    }
    return [...markers.values()].sort((a, b) => Number(a.time) - Number(b.time));
}
export class ReviewCharts {
    day;
    session;
    link;
    list;
    event;
    eventTime;
    position;
    markerKey = '';
    requested = new Set();
    constructor(day, session, link, list) {
        this.day = day;
        this.session = session;
        this.link = link;
        this.list = list;
    }
    select(position) {
        this.event = undefined;
        this.eventTime = undefined;
        this.position = position && { ...position };
        this.markerKey = '';
        this.requested.clear();
    }
    draw(symbol, timeframe) {
        const day = this.day, session = this.session;
        const daily = day.panel, intraday = session.panel;
        const markerKey = [this.list.data?.session, this.list.tab, symbol, timeframe, this.list.data?.events_revision,
            ...[day, session].flatMap(({ ready, panel }) => [ready, panel.rows[0]?.time, panel.rows.at(-1)?.time])].join('/');
        if (markerKey !== this.markerKey) {
            this.markerKey = markerKey;
            const events = this.list.events(symbol);
            if (day.ready)
                daily.setMarkers(seriesMarkers(daily, '1d', events));
            if (session.ready)
                intraday.setMarkers(seriesMarkers(intraday, timeframe, events));
        }
        const event = this.list.selectedEvent;
        if (event !== this.event) {
            this.event = event;
            this.eventTime = undefined;
            this.requested.clear();
            if (event)
                this.link.select(event.day, undefined, event.time !== undefined);
        }
        if (event) {
            for (const viewport of [day, session]) {
                const panel = viewport.panel;
                if (!viewport.ready || this.requested.has(panel))
                    continue;
                this.requested.add(panel);
                const at = panel.daily ? Date.parse(event.day + 'T16:00:00Z') / 1000 : event.time;
                if (at !== undefined && !eventCandle(panel, timeframe, event))
                    void viewport.seek(at, undefined, event.day);
            }
            const time = session.ready ? eventCandle(intraday, timeframe, event)?.time : undefined;
            if (time !== undefined && time !== this.eventTime) {
                this.link.select(event.day, time, event.time !== undefined);
                this.eventTime = time;
            }
        }
        this.link.restore();
        if (this.position?.daily && day.ready) {
            const position = this.position.daily;
            this.position.daily = null;
            void day.seek(position.lastTime, position);
        }
        if (this.position?.intraday && session.ready) {
            const position = this.position.intraday;
            this.position.intraday = null;
            void session.seek(position.lastTime, position);
        }
    }
}
