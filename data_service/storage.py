"""Shared bars, serialization, diagnostics and local persistence."""
from __future__ import annotations

import json
import math
import logging
import os
import sqlite3
import tempfile
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from .calendar import ET, NATIVE_PERIODS, TradingCalendar

log = logging.getLogger(__name__)

BAR_SCHEMA = '''CREATE TABLE IF NOT EXISTS bars (
    symbol TEXT NOT NULL, timeframe TEXT NOT NULL, ts INTEGER NOT NULL,
    open REAL NOT NULL, high REAL NOT NULL, low REAL NOT NULL,
    close REAL NOT NULL, volume INTEGER NOT NULL, turnover REAL,
    PRIMARY KEY(symbol, timeframe, ts));'''


def connect_readonly(path, *, timeout=5.0):
    db = sqlite3.connect(f'{Path(path).resolve().as_uri()}?mode=ro', uri=True, timeout=timeout)
    db.row_factory = sqlite3.Row
    return db


def validate_ohlc(values):
    if any(not math.isfinite(v) or v <= 0 for v in values):
        raise ValueError('OHLC must be finite and positive')


@dataclass(frozen=True)
class Bar:
    symbol: str
    timeframe: str
    ts: int
    open: float
    high: float
    low: float
    close: float
    volume: int
    turnover: float | None = None

    @property
    def invalid_range(self) -> bool:
        return self.low > min(self.open, self.close) or self.high < max(self.open, self.close) or self.high < self.low

    def validate(self, calendar: TradingCalendar, now: int, *, closed=True) -> None:
        validate_ohlc((self.open, self.high, self.low, self.close))
        if not isinstance(self.volume, int) or isinstance(self.volume, bool) or self.volume < 0:
            raise ValueError('Volume must be a nonnegative integer')
        if self.turnover is not None and (not math.isfinite(self.turnover) or self.turnover < 0):
            raise ValueError('Turnover must be finite and nonnegative')
        end = calendar.bar_end(self.ts, self.timeframe)
        if self.ts > now:
            raise ValueError('Candle timestamp is in the future')
        if closed and end > now:
            raise ValueError('Forming candle cannot be persisted')


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    name = None
    try:
        with tempfile.NamedTemporaryFile('w', dir=path.parent, delete=False) as file:
            name = file.name
            json.dump(value, file, ensure_ascii=False, indent=2, allow_nan=False)
            file.write('\n')
            file.flush()
            os.fsync(file.fileno())
        os.replace(name, path)
    finally:
        if name and os.path.exists(name):
            os.unlink(name)


class BarStore:
    def __init__(self, path: Path, calendar: TradingCalendar, allowed: set[str]):
        self.calendar, self.allowed = calendar, frozenset(allowed)
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.execute('PRAGMA synchronous=NORMAL')
        self.db.executescript(BAR_SCHEMA + '''
            CREATE TABLE IF NOT EXISTS batches (
                symbol TEXT NOT NULL, timeframe TEXT NOT NULL,
                payload TEXT NOT NULL,
                PRIMARY KEY(symbol, timeframe)
            );
        ''')
        # Remove obsolete provider windows before they can participate in cache or batch recovery.
        periods = ', '.join('?' for _ in NATIVE_PERIODS)
        with self.db:
            self.db.execute(f'DELETE FROM bars WHERE timeframe NOT IN ({periods})', NATIVE_PERIODS)
            self.db.execute(f'DELETE FROM batches WHERE timeframe NOT IN ({periods})', NATIVE_PERIODS)
        self.revisions: dict[tuple[str, str], int] = {}

    def check(self, symbol: str) -> None:
        if symbol not in self.allowed:
            raise ValueError(f'Symbol outside Focus and Holdings: {symbol}')

    def upsert(self, bars: list[Bar], now: int, batch: dict | None = None, *, replace=False) -> None:
        for bar in bars:
            self.check(bar.symbol)
            if bar.timeframe not in NATIVE_PERIODS:
                raise ValueError('Only official periods may be persisted')
            bar.validate(self.calendar, now)
        keys = {(b.symbol, b.timeframe) for b in bars}
        if batch:
            self.check(batch['symbol'])
            keys.add((batch['symbol'], batch['timeframe']))
        # Only changed market values invalidate chart history/indicator caches.
        changed = set()
        with self.db:
            for key in keys:
                before = self.db.total_changes
                if replace:
                    self.db.execute('DELETE FROM bars WHERE symbol=? AND timeframe=?', key)
                self.db.executemany("""INSERT INTO bars (symbol,timeframe,ts,open,high,low,close,volume,turnover)
                    VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(symbol,timeframe,ts) DO UPDATE SET
                    open=excluded.open,high=excluded.high,low=excluded.low,
                    close=excluded.close,volume=excluded.volume,turnover=excluded.turnover
                    WHERE bars.open IS NOT excluded.open OR bars.high IS NOT excluded.high
                       OR bars.low IS NOT excluded.low OR bars.close IS NOT excluded.close
                       OR bars.volume IS NOT excluded.volume OR bars.turnover IS NOT excluded.turnover""",
                    [tuple(asdict(bar).values()) for bar in bars if (bar.symbol, bar.timeframe) == key])
                if self.db.total_changes != before:
                    changed.add(key)
            if batch is not None:
                self.db.execute("""INSERT INTO batches VALUES (?,?,?)
                    ON CONFLICT(symbol,timeframe) DO UPDATE SET
                    payload=excluded.payload""",
                    (batch['symbol'], batch['timeframe'], json.dumps(batch)))
        for key in changed:
            self.revisions[key] = self.revisions.get(key, 0) + 1

    def bars(self, symbol: str, timeframe: str, start: int = 0, end: int = 2**62,
             limit: int | None = None) -> list[Bar]:
        self.check(symbol)
        return read_bars(self.db, symbol, timeframe, start, end, limit)

    def batch(self, symbol: str, timeframe: str) -> dict | None:
        self.check(symbol)
        row = self.db.execute('SELECT payload FROM batches WHERE symbol=? AND timeframe=?',
                              (symbol, timeframe)).fetchone()
        return json.loads(row[0]) if row else None

    def window(self, symbol: str, timeframe: str) -> list[Bar]:
        return self.bars(symbol, timeframe)

    def latest(self, symbol: str, timeframe: str) -> int | None:
        self.check(symbol)
        return self.db.execute('SELECT MAX(ts) FROM bars WHERE symbol=? AND timeframe=?',
                               (symbol, timeframe)).fetchone()[0]

    def close(self) -> None:
        self.db.close()


def read_bars(db, symbol, timeframe, start=0, end=2**62, limit=1000):
    sql = 'SELECT * FROM bars WHERE symbol=? AND timeframe=? AND ts BETWEEN ? AND ? ORDER BY ts'
    args = [symbol, timeframe, start, end]
    if limit is not None:
        sql += ' DESC LIMIT ?'
        args.append(limit)
    rows = list(db.execute(sql, args))
    if limit is not None:
        rows.reverse()
    return [Bar(**dict(row)) for row in rows]


def ohlc_comparison(bar, calendar, as_of, session, ohlcv):
    end = calendar.bar_end(bar.ts, bar.timeframe)
    return {'symbol': bar.symbol, 'timeframe': bar.timeframe, 'session': session,
            'start': bar.ts, 'end': end,
            'start_et': datetime.fromtimestamp(bar.ts, ET).isoformat(),
            'end_et': datetime.fromtimestamp(end, ET).isoformat(),
            'fetched_at': as_of, 'fetched_at_et': datetime.fromtimestamp(as_of, ET).isoformat(),
            'ohlcv': ohlcv}


def append_ohlc_log(path, anomalies):
    if not anomalies:
        return
    try:
        with path.open('a') as file:
            for anomaly in anomalies:
                file.write(json.dumps(anomaly, allow_nan=False) + '\n')
    except OSError as exc:
        log.warning('Could not append OHLC comparison log: %s', exc)


def bar_row(bar):
    return {'time': bar.ts, 'open': bar.open, 'high': bar.high, 'low': bar.low,
            'close': bar.close, 'volume': bar.volume, 'turnover': bar.turnover}


def aggregate_bar(start, parts):
    amounts = [part.get('turnover') for part in parts]
    return {'time': start, 'open': parts[0]['open'], 'close': parts[-1]['close'],
            'high': max(part['high'] for part in parts), 'low': min(part['low'] for part in parts),
            'volume': sum(part['volume'] for part in parts),
            'turnover': sum(amounts) if None not in amounts else None}
