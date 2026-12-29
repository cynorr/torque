"""Local Bot CLI. Only apply may contact the loopback Workbench."""
import argparse
from http.client import HTTPConnection, HTTPException
import json
from pathlib import Path
import sqlite3
import sys

from .alerts.engine import price_cents, symbol_key
from .bot_data import focus_list, focus_snapshot
from .paths import RuntimePaths
from .workspace import Workspace


def request(port, path, payload=None):
    if path not in ('/health', '/v1/alerts', '/v1/list', '/v1/scan'):
        raise ValueError('Unsupported Workbench route')
    conn = HTTPConnection('127.0.0.1', port, timeout=15)
    try:
        headers = {'Origin': f'http://127.0.0.1:{port}', 'Content-Type': 'application/json'}
        conn.request('GET' if payload is None else 'POST', path,
                     None if payload is None else json.dumps(payload, allow_nan=False), headers)
        response = conn.getresponse()
        body = json.load(response)
        if response.status != 200:
            raise ValueError(body.get('error', 'Workbench rejected request'))
        return body
    finally:
        conn.close()


def set_line(call, mode, symbol, price, *, single, reactivate, focus_only):
    cents = price_cents(price)

    def lines():
        return [a for a in call('/v1/alerts')['alerts'] if a['symbol'] == symbol]

    rows = lines()
    payload = dict(mode=mode, symbol=symbol, price=price, expected=rows)
    if len(rows) > 1:
        if not single:
            raise ValueError('Multiple lines; explicit --single required')
        payload.update(action='merge', focus_only=focus_only, reactivate=reactivate)
    else:
        scope = bool(rows[0]['focus_only']) if rows else mode == 'scan'
        if focus_only is not None and scope != focus_only:
            raise ValueError('Requested scope differs from existing line or current mode')
        if not rows:
            payload.update(action='create')
        else:
            line = rows[0]
            if line['state'] != 'active' and not reactivate:
                raise ValueError('Triggered line; explicit --reactivate required')
            if line['state'] == 'active' and line['price_cents'] == cents:
                return dict(action='unchanged', kept=line)
            payload.update(action='rearm', id=line['id'], generation=line['generation'])
    result = call('/v1/alerts', payload)
    saved = [result['kept']] if 'kept' in result else [a for a in result['alerts'] if a['symbol'] == symbol]
    actual = lines()
    # An immediate trigger changes state and updated_at, but not the saved identity.
    if (len(actual) != 1 or len(saved) != 1 or actual[0]['price_cents'] != cents
            or actual[0]['state'] not in ('active', 'triggered')
            or any(actual[0][k] != saved[0][k] for k in ('id', 'generation', 'focus_only', 'price_cents'))):
        raise ValueError('Post-write state changed; inspect before continuing')
    return dict(action=payload['action'], kept=actual[0], removed=result.get('removed', []), backup=result.get('backup'))


def apply(args):
    def call(path, payload=None):
        return request(args.port, path, payload)

    health = call('/health')
    mode = health['mode']
    if mode not in ('monitor', 'scan') or health.get('mock'):
        raise ValueError('Workbench mode unavailable')
    if args.kind == 'list':
        payload = json.load(sys.stdin)
        if not isinstance(payload, dict):
            raise ValueError('Expected a Focus batch object')
        if payload.get('research_by_ticker'):
            if mode != 'scan':
                raise ValueError('Choose Scan for Research')
            tokens = payload['research_by_ticker']
            if not isinstance(tokens, dict) or not all(isinstance(t, dict) for t in tokens.values()):
                raise ValueError('Expected a research token per ticker')
            version = call('/v1/scan')['research']['version']
            for token in tokens.values():
                token.setdefault('version', version)
        return call('/v1/list', dict(payload, action='batch', mode=mode))
    targets = {}
    for pair in args.prices:
        ticker, _, price = pair.partition('=')
        symbol = symbol_key(ticker)
        price_cents(price)
        if symbol in targets:
            raise ValueError('Duplicate symbol')
        targets[symbol] = price
    results = {}
    for symbol, price in targets.items():
        try:
            results[symbol] = set_line(call, mode, symbol, price, single=args.single,
                                       reactivate=args.reactivate, focus_only=args.focus_only)
        except ValueError as exc:
            results[symbol] = {'error': str(exc)}
        except (OSError, HTTPException):
            results[symbol] = {'error': 'Unknown result; inspect before continuing'}
            break
    return dict(mode=mode, results=results, unprocessed=[s for s in targets if s not in results])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    read = commands.add_parser('read', help='Local Focus coverage, exceptions and optional evidence')
    read.add_argument('--runtime', type=Path, default=Path('runtime'))
    read.add_argument('--workspace', type=Path)
    read.add_argument('--list-only', action='store_true', help='Read just the Focus workspace for list edits')
    read.add_argument('--account', action='store_true', help='Include local conflict flags only')
    read.add_argument('--detail', nargs='+', help='Focus tickers to expand, or all')
    write = commands.add_parser('apply', help='Explicitly requested local edits only')
    write.add_argument('--port', type=int, default=8888)
    edits = write.add_subparsers(dest='kind', required=True)
    edits.add_parser('list', help='Focus batch JSON on stdin with date and expected_hash',
                     description='Use date and expected_hash from read. Example stdin: '
                                 '{"date":"YYYY-MM-DD","expected_hash":"...","release":["AAA"],'
                                 '"pins":{"operation":"replace","tickers":["BBB","CCC"]}}. '
                                 'Pin operations: add, remove, replace, clear (empty tickers). '
                                 'For temporary Focus review groups, use "sections":[{"name":"Review 1","tickers":["AAA"]}]. '
                                 'Empty tickers dissolves that group without releasing members.')
    alert = edits.add_parser('alert', help='Set manual alert prices')
    alert.add_argument('prices', nargs='+', metavar='TICKER=PRICE')
    alert.add_argument('--single', action='store_true', help='Allow merging multiple lines')
    alert.add_argument('--reactivate', action='store_true')
    scope = alert.add_mutually_exclusive_group()
    scope.add_argument('--focus-only', dest='focus_only', action='store_true', default=None)
    scope.add_argument('--include-holdings', dest='focus_only', action='store_false')
    args = parser.parse_args()
    try:
        if args.command == 'read' and args.list_only:
            if args.account or args.detail:
                parser.error('--list-only cannot include account or detail data')
            ws = Workspace(args.workspace, root=RuntimePaths(args.runtime).days)
            result = dict(focus=ws.data['orders']['focus'], **focus_list(ws))
        elif args.command == 'read':
            result = focus_snapshot(args.runtime, workspace=args.workspace, account=args.account)
            rows = result.pop('rows')
            if args.detail:
                wanted = rows if args.detail == ['all'] else [symbol_key(t) for t in args.detail]
                result['rows'] = {s: rows[s] for s in wanted}
            else:
                result['focus'] = list(rows)
                result['wide'] = [s for s, r in rows.items() if r['schwab']['status'] == 'wide']
                if args.account:
                    result['conflicts'] = {s: a for s, r in rows.items()
                                           if (a := r.get('account')) and (a['position'] or a['orders'])}
        else:
            result = apply(args)
        print(json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(',', ':')))
        if any('error' in row for row in result.get('results', {}).values()):
            raise SystemExit(1)
    except (ValueError, KeyError, OSError, HTTPException, sqlite3.Error) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
