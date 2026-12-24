"""Read split-adjusted history or fill missing Regular sessions in the Alpaca SIP store."""
import argparse
import asyncio
import fcntl
import json
import sqlite3
import time
from contextlib import closing
from datetime import date, datetime
from itertools import batched, groupby
from pathlib import Path

from .alpaca_sip import PAGE_LIMIT, collect_bars, sip_client
from .calendar import ET, PERIODS, TradingCalendar
from .config import normalize_symbol
from .massive.build import split_adjusted_bar
from .massive.splits import read_existing, split_factor, split_factors
from .paths import RuntimePaths
from .storage import bar_row, connect_readonly

ROOT = Path(__file__).resolve().parents[1] / 'runtime' / 'alpaca'
TIMEFRAMES = ('5m', '1m')


def main_checkout():
    return not (ROOT.parents[1] / '.git').is_file()


def split_events(path, start, basis):
    snapshot = read_existing(path)
    if not snapshot or snapshot['start_date'] > start or snapshot['end_date'] < basis:
        raise ValueError(f'Massive split coverage required from {start} through {basis}')
    cutoff = basis.isoformat()
    snapshot['results'] = [row for row in snapshot['results'] if row['execution_date'] <= cutoff]
    return split_factors(snapshot)


def read_adjusted(symbol, start, end, timeframe, *, basis=None, paths=None):
    """Read one ticker in share units at basis (default end), without fetching or writing."""
    symbol = normalize_symbol(symbol)
    basis = basis or end
    if timeframe not in TIMEFRAMES or not start <= end <= basis:
        raise ValueError('Expected 1m or 5m and start <= end <= basis')
    paths = paths or RuntimePaths(ROOT.parent)
    events = split_events(paths.splits_file, start, basis).get(symbol.removesuffix('.US'), ())
    calendar = TradingCalendar()
    now = int(time.time())
    bars, factors, missing, empty = [], {}, [], []
    with closing(connect_readonly(paths.alpaca_db)) as db:
        db.execute('BEGIN')
        covered = {r[0] for r in db.execute(
            'SELECT day FROM coverage WHERE symbol=? AND timeframe=? AND day BETWEEN ? AND ?',
            (symbol, timeframe, str(start), str(end)))}
        for day in calendar.days(start, end):
            key = day.isoformat()
            if key not in covered:
                missing.append(key)
                continue
            factor = factors[key] = split_factor(events, key)
            before = len(bars)
            for row in db.execute(f'SELECT * FROM raw_{timeframe} WHERE symbol=? AND ts>=? AND ts<? ORDER BY ts',
                                  (symbol, *calendar.session(day))):
                vwap = row['vwap']
                ohlc = row['open'], row['high'], row['low'], row['close']
                bar = split_adjusted_bar(symbol, timeframe, row['ts'], ohlc, row['volume'], vwap, factor)
                bar.validate(calendar, now)
                bars.append(dict(bar_row(bar), trades=row['trades'],
                                 vwap=vwap * factor if bar.turnover is not None else None))
            if len(bars) == before:
                empty.append(key)
    return dict(symbol=symbol, timeframe=timeframe, source='alpaca', feed='sip',
                adjustment='torque_massive_events', basis=str(basis), factors=factors,
                missing=missing, empty=empty, bars=bars)


def setup(db):
    db.execute('PRAGMA journal_mode=WAL')
    for tf in TIMEFRAMES:
        db.execute(f'''CREATE TABLE IF NOT EXISTS raw_{tf} (
            symbol TEXT NOT NULL, ts INTEGER NOT NULL, open REAL NOT NULL,
            high REAL NOT NULL, low REAL NOT NULL, close REAL NOT NULL,
            volume INTEGER NOT NULL, vwap REAL, trades INTEGER,
            PRIMARY KEY(symbol, ts)) WITHOUT ROWID''')
    db.execute('''CREATE TABLE IF NOT EXISTS coverage (
        symbol TEXT NOT NULL, timeframe TEXT NOT NULL, day TEXT NOT NULL,
        received_at TEXT NOT NULL, PRIMARY KEY(symbol, timeframe, day)) WITHOUT ROWID''')


def missing_batches(db, symbols, days, timeframe, calendar):
    missing = {day: set(symbols) for day in days}
    for symbol in symbols:
        for (day,) in db.execute('SELECT day FROM coverage WHERE symbol=? AND timeframe=? AND day BETWEEN ? AND ?',
                                 (symbol, timeframe, str(days[0]), str(days[-1]))):
            missing[date.fromisoformat(day)].discard(symbol)

    # An empty day breaks the run, so a long backfill never crosses a covered session.
    for group, run in groupby(days, key=lambda d: tuple(sorted(missing[d]))):
        if not group:
            continue
        # From the first open to the last close, budget 04:00–20:00 ET for each extra day.
        minutes = PAGE_LIMIT * PERIODS[timeframe] // len(group)
        window = 1 + max(0, minutes - 390) // 960
        for dates in batched(run, window):
            per_day = PAGE_LIMIT // len(calendar.grid(dates[0], timeframe))
            for tickers in batched(group, per_day):
                yield tickers, dates


def publish(db, timeframe, symbols, days, result):
    rows = []
    seen = set()
    for symbol, bars in result.items():
        for bar, vwap, trades in bars:
            seen.add((symbol, datetime.fromtimestamp(bar.ts, ET).date()))
            rows.append((symbol, bar.ts, bar.open, bar.high, bar.low, bar.close, bar.volume, vwap, trades))
    received = datetime.now(ET).isoformat()
    coverage = [(s, timeframe, str(d), received) for s in symbols for d in days]
    with db:
        db.executemany(f'INSERT INTO raw_{timeframe} VALUES (?,?,?,?,?,?,?,?,?)', rows)
        db.executemany('INSERT INTO coverage VALUES (?,?,?,?)', coverage)
    return len(rows), [(s, str(d)) for s in symbols for d in days if (s, d) not in seen]


async def fill(db, batches, timeframe, calendar, report, stop):
    async with sip_client() as fetch:
        for symbols, days in batches:
            if stop and stop.is_set():
                break
            try:
                result, pages = await collect_bars(symbols, days, timeframe, 'raw', calendar, fetch,
                                                   ROOT / 'invalid_ohlc.jsonl')
                count, empty = publish(db, timeframe, symbols, days, result)
            except (ValueError, OSError, sqlite3.Error) as exc:
                raise ValueError(f"{exc} ({days[0]}..{days[-1]}, {','.join(symbols)}, "
                                 f"{report['remaining']} symbol-days remaining)") from exc
            report['pages'] += pages
            report['bars'] += count
            report['empty'].extend(empty)
            report['remaining'] -= len(symbols) * len(days)


def ensure(symbols, start, end, timeframe, *, stop=None):
    symbols = sorted({normalize_symbol(s) for s in symbols})
    if not symbols or timeframe not in TIMEFRAMES or start > end:
        raise ValueError('Expected symbols, 1m or 5m, and start <= end')
    calendar = TradingCalendar()
    days = calendar.days(start, end)
    report = dict(timeframe=timeframe, start=str(start), end=str(end), symbol_days=len(days) * len(symbols),
                  cached=0, remaining=0, bars=0, pages=0, empty=[])
    if not days:
        return report
    if calendar.session(days[-1])[1] > time.time():
        raise ValueError('Only completed SIP sessions can be requested')

    ROOT.mkdir(parents=True, exist_ok=True)
    with (ROOT / 'write.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        with closing(sqlite3.connect(ROOT / 'bars.sqlite3')) as db:
            setup(db)
            batches = list(missing_batches(db, symbols, days, timeframe, calendar))
            report['remaining'] = sum(len(group) * len(dates) for group, dates in batches)
            report['cached'] = report['symbol_days'] - report['remaining']
            if batches:
                asyncio.run(fill(db, batches, timeframe, calendar, report, stop))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    fill_cmd = commands.add_parser('ensure', help='Download missing raw sessions')
    fill_cmd.add_argument('--symbols', nargs='+', required=True)
    read_cmd = commands.add_parser('read', help='Read local split-adjusted bars')
    read_cmd.add_argument('--symbol', required=True)
    read_cmd.add_argument('--basis', type=date.fromisoformat, help='Share basis date (default: end)')
    for cmd in (fill_cmd, read_cmd):
        cmd.add_argument('--start', type=date.fromisoformat, required=True)
        cmd.add_argument('--end', type=date.fromisoformat, required=True)
        cmd.add_argument('--timeframe', choices=TIMEFRAMES, required=True)
    args = parser.parse_args()
    if not main_checkout():
        parser.error('Run in the main Torque checkout to use the shared database')
    try:
        if args.command == 'read':
            result = read_adjusted(args.symbol, args.start, args.end, args.timeframe, basis=args.basis)
        else:
            result = ensure(args.symbols, args.start, args.end, args.timeframe)
        print(json.dumps(result))
    except (ValueError, OSError, sqlite3.Error) as exc:
        parser.exit(1, f'{exc}\n')


if __name__ == '__main__':
    main()
