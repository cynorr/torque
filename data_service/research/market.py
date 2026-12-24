"""Freeze a market cross section independently of Scan membership."""
from __future__ import annotations

import gzip
import hashlib
import json
import os
import re
import tempfile
import time
from contextlib import closing
from dataclasses import asdict
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

from ..additional_info.symbol_directory import read_directory
from ..calendar import ET, TradingCalendar
from ..features.screening import add_rank, apply_filter, mark_candidate
from ..indicators import daily_metrics, ema_step
from ..massive.history import checked_history, day_start
from ..massive.settings import CONFIG_PATH, load_config
from ..storage import connect_readonly

CONTEXT = CONFIG_PATH.with_name('research.json')
WINDOWS = (1, 5, 21, 63, 126)


def normalize(value):
    ticker = value.removesuffix('.US').removesuffix('.us')
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.-]*', ticker):
        raise ValueError('Invalid US ticker')
    return (ticker.upper() if ticker.islower() else ticker) + '.US'


def facts(bars, windows=WINDOWS):
    """All windows end at T. Prior levels exclude the observation being tested."""
    last = bars[-1]
    highs = [b.high for b in bars]
    lows = [b.low for b in bars]
    closes = [b.close for b in bars]
    row = dict(symbol=last.symbol, count=len(bars), start=datetime.fromtimestamp(bars[0].ts, ET).date().isoformat(),
               open=last.open, high=last.high, low=last.low, close=last.close, volume=last.volume,
               turnover=last.turnover, **daily_metrics(dict(high=highs, low=lows, close=closes,
                                                            turnover=[b.turnover for b in bars[-20:]])))
    row['turnover_ratio'] = last.turnover / row['mdv20'] if row['mdv20'] and last.turnover is not None else None
    for n in windows:
        row[f'ret{n}'] = (last.close / closes[-n-1] - 1) * 100 if len(bars) > n else None
    for n in (5, 20):
        if len(bars) >= n:
            level = max(highs[-n:])
            row[f'high{n}'] = level
            row[f'to_high{n}'] = (level / last.close - 1) * 100
            row[f'low{n}'] = min(lows[-n:])
    if len(bars) >= 2:
        row['inside'] = last.high <= highs[-2] and last.low >= lows[-2]
        row['gap'] = (last.open / closes[-2] - 1) * 100
    if len(bars) >= 3:
        row['higher_lows3'] = lows[-3] < lows[-2] < last.low
        row['range3_adr'] = (sum((b.high-b.low) / b.low * 100 for b in bars[-3:])
                             / 3 / row['adr20'] if row['adr20'] > 0 else None)
    if len(bars) >= 6:
        prior = sum(b.volume for b in bars[-6:-3])
        row['vol3_ratio'] = sum(b.volume for b in bars[-3:]) / prior if prior else None
        row['break5'] = last.close > max(highs[-6:-1])
    if len(bars) >= 7:
        pivot = max(highs[-7:-2])
        row['prior_pivot'] = pivot
        row['retest5'] = closes[-2] > pivot and last.low <= pivot <= last.high
    if len(bars) >= 10:
        row['low5_change'] = (row['low5'] / min(lows[-10:-5]) - 1) * 100
    if len(bars) >= 50:
        row['sma50'] = sum(closes[-50:]) / 50
    for n in (10, 20):
        if len(bars) < n:
            continue
        ema = previous = down = recovered = None
        for i, c in enumerate(closes):
            ema = ema_step(ema, c, n)
            if i < n - 1:
                continue
            above = c >= ema
            if previous is True and not above:
                down = i
                recovered = None
            if previous is False and above and down is not None:
                recovered = i
            previous = above
        key = f'ema{n}'
        row[key] = ema
        row[f'{key}_pct'] = (last.close / ema - 1) * 100
        row[f'{key}_down_age'] = len(bars)-1-down if down is not None else None
        row[f'{key}_recover_age'] = len(bars)-1-recovered if recovered is not None else None
        row[f'{key}_wick_reclaim'] = last.low < ema <= last.close
    return row


def rank(rows, config):
    # The directory flag and unknown status remain distinct even with ETF screening off.
    df = pd.DataFrame(rows).sort_values('symbol').reset_index(drop=True)
    df['etf_pass'] = df.kind.eq('non_etf') if config.exclude_etfs else True
    df['history_pass'] = df['count'] >= config.minimum_daily_bars
    df = mark_candidate(add_rank(apply_filter(df, config)), config).rename(columns={'candidate': 'rfl_top'})
    growth = ['ret21', 'ret63', 'ret126']
    ranks = df[growth].where(df.eligible, axis=0).rank(ascending=False, method='first')
    df[[f'{k}_rank' for k in growth]] = ranks.astype('Int64')
    df['growth_top'] = ranks.le(config.momentum_top_n).any(axis=1)
    df['momentum'] = df.rfl_top | df.growth_top
    for symbol in ('SPY.US', 'QQQ.US'):
        ref = df.loc[df.symbol == symbol, 'ret21']
        df['relative_' + symbol[:3].lower()] = df.ret21 - (ref.iloc[0] if len(ref) else float('nan'))
    return df


def snapshot(paths, value=None, *, context_path=CONTEXT, config=None, windows=()):
    if any(not 1 <= n < 1000 for n in windows):
        raise ValueError('Return windows require 1 to 999 sessions')
    windows = sorted(set(WINDOWS).union(windows))
    calendar = TradingCalendar()
    config = config or load_config()
    context = json.loads(Path(context_path).read_text())
    roles = {t + '.US': k for k, symbols in context['context'].items() for t in symbols}
    roles.update({t + '.US': 'proxy:' + k for k, t in context['index_proxies'].items()})
    directory = read_directory(paths.symbol_directory)
    now = int(time.time())
    rows = []
    with closing(connect_readonly(paths.daily_db)) as db:
        db.execute('BEGIN')
        meta = dict(db.execute('SELECT key,value FROM metadata'))
        target = date.fromisoformat(value or meta['completed_date'])
        cutoff = day_start(calendar, target.isoformat())
        if target > date.fromisoformat(meta['completed_date']) or calendar.bar_end(cutoff, '1d') > now:
            raise ValueError('Research requires a completed, published session')
        if meta['adjustment'] != 'split_adjusted':
            raise ValueError('Expected split-adjusted Massive Daily')
        symbols = [r[0] for r in db.execute("SELECT symbol FROM bars WHERE timeframe='1d' AND ts=? ORDER BY symbol",
                                            (cutoff,))]
        if not symbols:
            raise ValueError('No Daily bars for this date')
        for symbol in symbols:
            bars = checked_history(db, symbol, cutoff, calendar, now, 1000, paths.root / 'invalid_ohlc.jsonl')
            info = directory['symbols'].get(symbol)
            kind = 'unknown' if info is None else 'etf' if info['etf'] else 'non_etf'
            rows.append(dict(**facts(bars, windows), kind=kind, context=roles.get(symbol)))
    frame = rank(rows, config)
    summary = {k: int(frame[k].sum()) for k in ('eligible', 'rfl_top', 'growth_top', 'momentum')}
    summary.update(total=len(frame), kinds=frame.kind.value_counts().to_dict(),
                   missing_context=sorted(roles.keys() - set(symbols)))
    metadata = dict(schema='market/0.5', date=str(target), target_session=str(calendar.days(
        target + timedelta(days=1), target + timedelta(days=14))[0]), source='massive_daily',
        input_revision=meta['input_revision'], adjustment=meta['adjustment'],
        directory_at=directory['updated_at'], scan_config=asdict(config), context=context,
        as_of=datetime.fromtimestamp(calendar.bar_end(cutoff, '1d'), ET).isoformat(),
        mode='retrospective', summary=summary)
    payload = frame.to_json(orient='records', double_precision=15)
    digest = hashlib.sha256((json.dumps(metadata, sort_keys=True) + payload).encode()).hexdigest()[:16]
    key = f'{target}-{digest}'
    folder = paths.research_dir / key
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / 'market.json.gz'
    if not path.exists():
        metadata.update(snapshot_id=key, generated_at=datetime.now(ET).isoformat())
        with tempfile.NamedTemporaryFile(dir=folder, delete=False) as f:
            with gzip.GzipFile(fileobj=f, mode='wb', compresslevel=3) as out:
                out.write(('{"metadata":' + json.dumps(metadata) + ',"rows":' + payload + '}').encode())
        os.replace(f.name, path)
    return load(folder)[0]


def load(folder):
    with gzip.open(folder / 'market.json.gz', 'rt') as f:
        obj = json.load(f)
    return obj['metadata'], pd.DataFrame(obj['rows'])
