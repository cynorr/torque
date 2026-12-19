"""Project bounded chart pages from the same completed series used by the full view."""

from bisect import bisect_left, bisect_right
from operator import itemgetter


_time = itemgetter('time')


def chart_window(chart, size, page=0, at=None):
    if not size or 'bars' not in chart:
        return chart
    rows = chart['bars']
    total = len(rows)
    if at is not None and rows:
        target = max(0, bisect_right(rows, at, key=_time) - 1)
        page = (total - 1 - target) // size
    page = min(page, max(0, (total - 1) // size))
    end = total - page * size
    offset = max(0, end - size)
    indicators = {}
    for name, points in chart.get('indicators', {}).items():
        start_index = bisect_left(points, rows[offset]['time'], key=_time) if rows else 0
        end_index = bisect_right(points, rows[end - 1]['time'], key=_time) if rows else 0
        indicators[name] = points[start_index:end_index]
    result = {**chart, 'bars': rows[offset:end], 'indicators': indicators,
              'window': {'page': page, 'offset': offset, 'total': total}}
    if page:
        result.update(active=None, indicator_preview={})
    return result


def window_view(view, size, page=0, at=None):
    if not size:
        return view
    return {**view, 'charts': {period: chart_window(chart, size, page, at)
                               for period, chart in view['charts'].items()}}
