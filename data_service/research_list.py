"""Read published research for Scan without creating workspace membership."""
from datetime import date, datetime, timedelta
from functools import lru_cache
import json
import re

from .calendar import ET
from .workspace import normalize_ticker


@lru_cache(maxsize=64)
def target_session(calendar, value):
    day = date.fromisoformat(value)
    return str(calendar.days(day + timedelta(days=1), day + timedelta(days=14))[0])


def condition(rule, levels):
    price = levels[rule['level']]['price']
    count = f"{rule['bars']} × " if rule['bars'] > 1 else ''
    return f"{count}{rule['field']} {rule['op']} {price}"


def plan_details(plan):
    levels = plan['key_levels']
    text = {name: plan[name] for name in ('setup', 'thesis', 'why_now', 'counterargument', 'expires_at')}
    if not all(isinstance(v, str) and v for v in text.values()) or not plan['confirm_in_order']:
        raise ValueError('Incomplete research plan')
    return dict(**text, confirm=' → '.join(condition(step, levels) for step in plan['confirm_in_order']),
                cancel=condition(plan['cancel_at_open'], levels), invalid=condition(plan['invalidation'], levels))


@lru_cache(maxsize=64)
def read_report(path, stamp, value, target, opening):
    # A new publication is atomic. Cache the parsed projection, never the workspace overlay.
    report = json.loads(path.read_text())
    published = datetime.fromisoformat(report['published_at'])
    cutoff = datetime.fromisoformat(report['as_of'])
    coverage = report['coverage']
    if (report['schema'] != 'research/0.5' or report['source'] not in ('GPT', 'Gemini')
            or report['run_id'] != path.parent.name or report['target_session'] != target
            or not published.tzinfo or not cutoff.tzinfo or str(cutoff.astimezone(ET).date()) != value
            or published < cutoff or not isinstance(report['recommendations'], list)
            or not isinstance(report['historical_only'], bool) or not isinstance(coverage['complete'], bool)
            or not isinstance(report['snapshot_id'], str) or not report['snapshot_id'].startswith(value + '-')):
        raise ValueError('Invalid research publication')
    plans = {}
    for plan in report['recommendations']:
        symbol = plan['symbol']
        if normalize_ticker(symbol.removesuffix('.US')) + '.US' != symbol:
            raise ValueError('Invalid research symbol')
        plans.setdefault(symbol, []).append(plan_details(plan))
    return dict(source=report['source'], run_id=report['run_id'], snapshot_id=report['snapshot_id'],
                published_at=published.astimezone(ET).isoformat(), as_of=cutoff.astimezone(ET).isoformat(),
                historical_only=report['historical_only'] or published.timestamp() >= opening,
                complete=coverage['complete'], assessed=int(coverage['assessed']), selected=int(coverage['selected']),
                plans=plans)


def published_research(root, calendar, value, current):
    try:
        target = target_session(calendar, value)
        opening, _ = calendar.session(date.fromisoformat(target))
        paths = list((root / target).glob('*/research.json'))
    except (IndexError, OSError, TypeError, ValueError):
        return dict(target_session=None, reports=[], errors=1)
    sources = {}
    errors = 0
    for path in paths:
        if not re.fullmatch(target + '-[a-f0-9]{12}', path.parent.name):
            continue
        try:
            item = read_report(path, path.stat().st_mtime_ns, value, target, opening)
        except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError):
            errors += 1
            continue
        sources.setdefault(item['source'], []).append(item)
    reports = []
    for source in sorted(sources):
        versions = sorted(sources[source], key=lambda item: (item['published_at'], item['run_id']))
        timely = [v for v in versions if not v['historical_only']]
        # Never let an after-open reconstruction displace a pre-open decision.
        reports.append(timely[-1] if current and timely else (timely or versions)[0])
    return dict(target_session=target, reports=reports, errors=errors)


def project_research(publication, board, snapshot, holdings, version, editable):
    membership = {row['symbol']: row for row in board}
    wanted = {s for report in publication['reports'] for s in report['plans']}
    daily = {row['symbol']: row for row in snapshot if row['symbol'] in wanted} if wanted else {}
    rows, reports = [], []
    for report in publication['reports']:
        source = report['source']
        info = {k: v for k, v in report.items() if k != 'plans'}
        info.update(hidden=0, holdings=0, conflicts=0, visible=0)
        for symbol, plans in report['plans'].items():
            member = membership.get(symbol, {})
            status = member.get('status')
            if symbol in holdings:
                info['holdings'] += 1
                continue
            if status == 'excluded' and member.get('section') == 'hidden':
                info['hidden'] += 1
                continue
            excluded = status == 'excluded'
            info['conflicts'] += int(excluded)
            info['visible'] += 1
            fields = daily.get(symbol, {})
            rows.append(dict(symbol=symbol, ticker=symbol.removesuffix('.US'), status='research',
                             section=source + ('-excluded' if excluded else ''), source=source, plans=plans,
                             membership=status, reason=member.get('section') if excluded else None,
                             can_add=editable and not report['historical_only'] and status in (None, 'discover'),
                             **{name: fields.get(name) for name in ('close', 'adr20', 'mdv20')}))
        reports.append(info)
    rows.sort(key=lambda row: (row['membership'] == 'excluded', row['source'] != 'GPT', row['symbol']))
    return {**publication, 'reports': reports, 'rows': rows, 'version': version}
