from __future__ import annotations

import argparse
import asyncio
import fcntl
import json
import logging
import re
import sqlite3
import time
from pathlib import Path

from .config import load_tickers, DEFAULT_CREDENTIALS, credential_section
from .paths import RuntimePaths
from .storage import atomic_json
from .workspace import Workspace, resolve_latest_workspace


def parser():
    result = argparse.ArgumentParser(description='Torque')
    result.add_argument('command', choices=('universe', 'serve', 'reconcile', 'verify', 'scan', 'massive', 'longbridge-usage'))
    result.add_argument('--workspace', type=Path, help='Pin a workspace file instead of following the latest Scan day')
    result.add_argument('--credentials', type=Path, default=DEFAULT_CREDENTIALS,
                        help='Backend credential JSON grouped by provider')
    result.add_argument('--runtime', type=Path, default=Path('runtime'))
    result.add_argument('--mode', choices=('scan', 'monitor', 'review'), default='monitor')
    result.add_argument('--daily-db', type=Path, help='Read-only external daily SQLite; disables the built-in Massive pipeline')
    result.add_argument('--date', help='Completed trading date; scan defaults to upstream metadata.completed_date')
    result.add_argument('--force', action='store_true', help='Force the Massive splits/bars/features refresh; existing raw daily files are kept')
    result.add_argument('--mock-scan', action='store_true', help='Label the explicitly supplied daily data as synthetic')
    result.add_argument('--symbols', nargs='+', help='Optional SUBSET of current Focus tickers')
    result.add_argument('--region', choices=('cn', 'global'), default='cn')
    result.add_argument('--port', type=int, default=8888)
    result.add_argument('--cors-origin', help='Optional exact origin of local frontend')
    result.add_argument('--duration', type=float, help='Stop serve after this many seconds (smoke tests)')
    return result


async def run(args, tickers):
    from .longbridge.client import LongbridgeClient
    from .http_api import start_http
    from .market import MarketService

    if args.command == 'serve':
        from .workbench import Workbench
        from .additional_info import AdditionalInfo
        paths = RuntimePaths(args.runtime)
        pipeline = None
        if not args.external_daily_db and not args.mock_scan and args.symbols is None:
            from .massive.pipeline import MassivePipeline
            pipeline = MassivePipeline(paths, credentials=args.credentials)
        from .schwab import SchwabService
        workspace = Workspace(args.workspace, root=args.days)
        review, review_error = None, None
        if pipeline:
            from .massive.history import MassiveDaily
            try:
                from .review import Review
                review = Review(paths, MassiveDaily(args.daily_db, pipeline.calendar), workspace.root)
            except Exception:
                logging.getLogger(__name__).exception('Review initialization failed')
                review_error = 'Review storage unavailable'
        if args.mode == 'review' and not pipeline:
            raise ValueError('Review requires the built-in Massive pipeline')
        service = Workbench(workspace, args.runtime, args.daily_db,
                            lambda allowed: LongbridgeClient(args.credentials, allowed, args.runtime, args.region),
                            mock=args.mock_scan, only=args.symbols,
                            pipeline=pipeline, bars_path=paths.bars_db, review=review, review_error=review_error,
                            calendar=pipeline.calendar if pipeline else None,
                            schwab_factory=SchwabService,
                            additional_info=AdditionalInfo(paths.additional_info_dir,
                                                           enabled=not args.mock_scan and args.symbols is None))
        server = None
        try:
            if args.mock_scan and args.mode != 'scan':
                raise ValueError('Use Scan mode for Scan Mock')
            service.mode = 'scan' if args.mode == 'review' and review_error else args.mode
            workspace.start_watcher()
            server = await start_http(service, args.port, args.cors_origin)
            await service.start_background()
            print(f'{service.mode.upper()}: http://127.0.0.1:{args.port}/', flush=True)
            if args.duration:
                try:
                    await asyncio.wait_for(service.run(), args.duration)
                except TimeoutError:
                    pass
            else:
                await service.run()
            if service.market:
                summary = {s: service.market.validate(s) for s in service.market.symbols}
                atomic_json(args.runtime / 'last_run_report.json', {'health': await service.api('/health', {}), 'readiness': summary})
                return 0 if summary and all(c['complete'] for s in summary.values() for c in s.values()) else 2
            return 0
        finally:
            workspace.stop_watcher()
            if server:
                await server.cleanup()
            await service.close()

    broker = None if args.command == 'verify' else LongbridgeClient(args.credentials, {t.symbol for t in tickers}, args.runtime, args.region)
    service = MarketService(tickers, args.runtime, broker, bars_path=RuntimePaths(args.runtime).bars_db)
    try:
        if args.command == 'verify':
            for symbol in service.symbols:
                service.validate(symbol)
        elif args.command == 'reconcile':
            await service.reconcile()
        summary = {s: service.validate(s) for s in service.symbols}
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0 if summary and all(c['complete'] for s in summary.values() for c in s.values()) else 2
    finally:
        service.store.close()
        if broker:
            await broker.aclose()


def main(argv=None):
    args = parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s %(message)s')
    try:
        paths = RuntimePaths(args.runtime)
        if args.command == 'longbridge-usage':
            from .longbridge.usage import SymbolUsage, month_of, MONTH_ZONE
            accounts = credential_section(args.credentials, 'longbridge')['accounts']
            usage = SymbolUsage(paths.longbridge_usage, [account['id'] for account in accounts])
            counts = usage.counts()
            print(json.dumps({'month': month_of(time.time()), 'timezone': str(MONTH_ZONE),
                              'accounts': counts, 'total_symbols': sum(counts.values()),
                              'path': str(paths.longbridge_usage)}, indent=2))
            return 0
        args.external_daily_db = args.daily_db is not None
        args.daily_db = args.daily_db or (args.runtime / 'daily.sqlite3' if args.mock_scan else paths.daily_db)
        args.days = args.workspace.parent.parent if args.workspace and re.fullmatch(r'\d{4}-\d{2}-\d{2}', args.workspace.parent.name) else args.runtime / 'days'
        if args.command == 'massive':
            if args.mock_scan or args.symbols or args.external_daily_db:
                raise ValueError('massive requires its own runtime without --mock-scan, --symbols or --daily-db')
            from .massive.pipeline import MassivePipeline
            args.runtime.mkdir(parents=True, exist_ok=True)
            with (args.runtime / 'service.lock').open('a') as lock:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    raise ValueError('Stop the service before running the Massive command') from None
                async def prepare():
                    pipeline = MassivePipeline(paths, credentials=args.credentials)
                    try:
                        await pipeline.run(force=args.force)
                        return pipeline.state()
                    finally:
                        await pipeline.close()
                state = asyncio.run(prepare())
            print(json.dumps(state, ensure_ascii=False, indent=2))
            return 0 if state['ready'] else 2
        if args.command == 'scan':
            from .calendar import TradingCalendar
            from .massive.history import latest_completed_date
            from .scan import build_day, publish_day, workspace_scope
            args.date = args.date or latest_completed_date(args.daily_db)
            args.runtime.mkdir(parents=True, exist_ok=True)
            with (args.runtime / 'service.lock').open('a') as lock:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    raise ValueError('Stop the service before rebuilding a Scan date') from None
                tracked = workspace_scope(args.days, args.date)
                snapshot = build_day(args.daily_db, args.date, TradingCalendar(),
                                     log_path=args.runtime / 'invalid_ohlc.jsonl', mock=args.mock_scan,
                                     tracked_tickers=tracked,
                                     directory_path=paths.symbol_directory)
                if not args.external_daily_db and not args.mock_scan:
                    from .massive.build import metadata
                    from .massive.pipeline import updated_at
                    snapshot.update(input_revision=metadata(args.daily_db)['input_revision'], updated_at=updated_at())
                publish_day(args.days, snapshot)
            print(f"{snapshot['date']}: {sum(row['candidate'] for row in snapshot['rows'])} candidates")
            return 0
        path = args.workspace or resolve_latest_workspace(args.days)
        tickers = load_tickers(path, args.symbols, allow_empty=args.command == 'serve')
        if args.command == 'universe':
            print(json.dumps([{'symbol': t.symbol, 'status': t.status} for t in tickers], indent=2))
            return 0
        if args.duration is not None and args.duration <= 0:
            raise ValueError('duration must be positive')
        args.runtime.mkdir(parents=True, exist_ok=True)
        with (args.runtime / 'service.lock').open('a') as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise ValueError('A service already uses this runtime directory') from None
            logging.info('Service start symbols=%d workspace=%s', len(tickers), path.resolve())
            return asyncio.run(run(args, tickers))
    except KeyboardInterrupt:
        return 0
    except (ValueError, OSError, sqlite3.Error) as exc:
        logging.error('%s', exc)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
