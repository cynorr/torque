"""Local commands. Only the explicit sip command makes a network request."""
import argparse
import asyncio
import json
import re
import sqlite3
import sys
from datetime import date, datetime
from pathlib import Path

from ..calendar import ET, TradingCalendar
from ..paths import RuntimePaths
from ..storage import atomic_json
from .alpaca import download
from .history import brief_daily, history
from .knowledge import MENTORS, knowledge
from .market import load, normalize, snapshot
from .query import POOLS, query
from .session import Research, compact, reference, start, usage


def parser():
    root = argparse.ArgumentParser(description=__doc__)
    root.add_argument('--runtime', type=Path, default=Path('runtime'))
    commands = root.add_subparsers(dest='command', required=True)
    course = commands.add_parser('knowledge', help='Independent review guide and offline course exercises')
    course.add_argument('--mentor', choices=['all', *MENTORS], default='all')
    course.add_argument('--mode', choices=['guide', 'practice', 'review', 'verify'], default='guide')
    course.add_argument('--source-root', type=Path)
    market = commands.add_parser('snapshot')
    market.add_argument('--date', dest='value')
    market.add_argument('--windows', type=int, nargs='+', default=[])
    begin = commands.add_parser('start')
    begin.add_argument('snapshot_id')
    begin.add_argument('--source', choices=['GPT', 'Gemini'], required=True)
    begin.add_argument('--model', required=True)
    for name in ('status', 'decide', 'publish'):
        sub = commands.add_parser(name)
        sub.add_argument('run_id')
        if name == 'publish':
            sub.add_argument('--summary', required=True)
            sub.add_argument('--partial', action='store_true')
    search = commands.add_parser('query')
    bars = commands.add_parser('history')
    sip = commands.add_parser('sip')
    for cmd in (search, bars):
        cmd.add_argument('--run')
        cmd.add_argument('--reason')
        cmd.add_argument('--assess', action='store_true')
    for cmd in (search, bars, sip):
        cmd.add_argument('snapshot_id')
    search.add_argument('--pool', choices=POOLS, default='all')
    search.add_argument('--where', action='append', default=[])
    search.add_argument('--symbols', nargs='+', default=[])
    search.add_argument('--fields', help='Comma-separated fields or *')
    search.add_argument('--sort', default='symbol')
    search.add_argument('--descending', action='store_true')
    search.add_argument('--stats', action='store_true')
    search.add_argument('--offset', type=int, default=0)
    search.add_argument('--limit', type=int)
    bars.add_argument('ticker')
    bars.add_argument('--period', choices=['1d', '1w', '5m', '1h'], default='1d')
    bars.add_argument('--source', choices=['review', 'sip'])
    bars.add_argument('--limit', type=int)
    bars.add_argument('--sessions', type=int)
    bars.add_argument('--anchor')
    bars.add_argument('--ema', type=int, nargs='+', help='Extra Daily EMA periods')
    bars.add_argument('--brief', type=int, help='Display recent Daily OHLCV, retaining the full evidence slice')
    sip.add_argument('symbols', nargs='+')
    sip.add_argument('--date')
    return root


def run(args, *, loaded=None):
    options = vars(args).copy()
    paths = RuntimePaths(options.pop('runtime'))
    command = options.pop('command')
    if command == 'knowledge':
        return compact(knowledge(**options))
    if command == 'snapshot':
        return compact(snapshot(paths, **options))
    if command in ('status', 'decide', 'publish'):
        study = Research(paths, options.pop('run_id'))
        if command == 'status':
            return compact(study.status())
        if command == 'decide':
            return compact(study.decide(json.load(sys.stdin)))
        return compact(study.publish(**options))
    run_id = options.pop('run', None)
    reason = options.pop('reason', None)
    assess = options.pop('assess', False)
    if bool(run_id) != bool(reason) or (assess and not run_id):
        raise ValueError('Use --run and --reason together, also required for --assess')
    key = options.pop('snapshot_id')
    if not re.fullmatch(r'\d{4}-\d\d-\d\d-[a-f0-9]{16}', key):
        raise ValueError('Expected a snapshot ID')
    folder = paths.research_dir / key
    meta, frame = loaded if loaded is not None else load(folder)
    if meta['snapshot_id'] != key:
        raise ValueError('Snapshot identity mismatch')
    if command == 'start':
        return compact(start(paths, meta, **options))
    study = Research(paths, run_id) if run_id else None
    if study:
        study.writable()
        if study.meta['snapshot_id'] != key:
            raise ValueError('Run snapshot mismatch')
    brief = options.pop('brief', None)
    matches = None
    if command == 'query':
        result, matches = query(frame, **options)
        if options['pool'] == 'context':
            result['index_proxies'] = [
                dict(index=index, proxy=ticker + '.US', proxy_present=(frame.symbol == ticker + '.US').any().item(),
                     index_series='not_loaded')
                for index, ticker in meta['context']['index_proxies'].items()]
    elif command == 'history':
        result = history(paths, meta, **options)
    else:
        calendar = TradingCalendar()
        day = date.fromisoformat(options['date'] or meta['date'])
        if str(day) > meta['date'] or not calendar.session(day):
            raise ValueError('SIP date must be a trading day through T')
        symbols = list(dict.fromkeys(normalize(s) for s in options['symbols']))
        result = asyncio.run(download(paths, folder, symbols, day, calendar))
    view = brief_daily(result, brief) if brief is not None else result
    evidence = dict(snapshot_id=key, command=command, options=options, result=result, matches=matches)
    ref = reference(evidence)
    path = folder / 'evidence' / (ref + '.json')
    if not path.exists():
        atomic_json(path, evidence)
    output = compact(dict(snapshot_id=key, as_of=meta['as_of'], mode=meta['mode'], evidence=ref, **view))
    cost = usage(output)
    if brief is not None:
        cost['brief'] = brief
    if study:
        study.record(evidence, ref, reason, assess, cost)
    with (folder / 'snapshot.jsonl').open('a') as f:
        f.write(compact(dict(time=datetime.now(ET).isoformat(), command=command, evidence=ref, **cost)) + '\n')
    print(compact(cost), file=sys.stderr)
    return output


if __name__ == '__main__':
    cli = parser()
    try:
        print(run(cli.parse_args()))
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error) as error:
        cli.error(str(error))
