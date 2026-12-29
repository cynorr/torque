"""Cross-sectional selection over a single frozen market, without eval or SQL."""
import json
import operator
import re

import pandas as pd

from .market import normalize

POOLS = ('all', 'base', 'context', 'etf', 'non_etf', 'unknown', 'momentum', 'growth_top', 'rfl_top')
OPS = {'=': operator.eq, '!=': operator.ne, '>': operator.gt, '<': operator.lt,
       '>=': operator.ge, '<=': operator.le}
DEFAULT = 'symbol,kind,close,mdv20,adr20,ret21,ret63,ret126'
STATS = 'ret1,ret5,ret21,ret63,ret126,adr20,mdv20'


def condition(frame, expression):
    parsed = re.fullmatch(r'(\w+)\s*(>=|<=|!=|=|>|<)\s*(.+)', expression.strip())
    if not parsed:
        raise ValueError('Use a field, comparison and value, e.g. ret21>0')
    key, op, raw = parsed.groups()
    series = frame[key]
    if raw == 'null' and op in ('=', '!='):
        return series.isna() if op == '=' else series.notna()
    if key in ('symbol', 'kind', 'context', 'start'):
        value = normalize(raw) if key == 'symbol' else raw
    elif raw in ('true', 'false'):
        value = raw == 'true'
    else:
        value = float(raw)
    return OPS[op](series, value).astype('boolean').mask(series.isna())


def distribution(series):
    values = pd.to_numeric(series.dropna(), errors='raise').astype(float)
    result = dict(samples=len(values), missing=int(series.isna().sum()), positive=int((values > 0).sum()))
    if len(values):
        result.update({f'p{n}': round(float(values.quantile(n / 100)), 6) for n in (0, 10, 25, 50, 75, 90, 100)})
    return result


def query(frame, *, pool='all', where=(), symbols=(), fields=None, sort='symbol', descending=False,
          offset=0, limit=None, stats=False):
    if offset < 0 or (limit is not None and limit < 1) or (stats and (offset or limit is not None)):
        raise ValueError('Use nonnegative offset and positive limit. Statistics cover all matches.')
    if pool in ('etf', 'non_etf', 'unknown'):
        base = frame[frame.kind == pool]
    elif pool == 'context':
        base = frame[frame.context.notna()]
    elif pool == 'all':
        base = frame
    elif pool in POOLS:
        base = frame[frame['eligible' if pool == 'base' else pool]]
    else:
        raise ValueError('Unknown pool')
    requested = {normalize(t) for t in symbols}
    info = dict(pool=pool, size=len(base))
    if requested:
        info['absent'] = sorted(requested - set(frame.symbol))
        info['outside_pool'] = sorted((requested & set(frame.symbol)) - set(base.symbol))
        base = base[base.symbol.isin(requested)]
    mask = pd.Series(True, index=base.index, dtype='boolean')
    counts = []
    for expr in where:
        hit = condition(base, expr)
        mask &= hit
        counts.append(dict(condition=expr, yes=int(hit.sum()), no=int((~hit).sum()),
                           unknown=int(hit.isna().sum()), intersection=int(mask.sum())))
    selected = base[mask].sort_values(sort, ascending=not descending, kind='stable', na_position='last')
    info.update(evaluated=len(base), conditions=counts, matches=len(selected), unknown=int(mask.isna().sum()))
    columns = (fields or (STATS if stats else DEFAULT)).split(',')
    if stats:
        info['statistics'] = {k: distribution(selected[k]) for k in columns}
    else:
        page = selected.iloc[offset:offset + limit if limit else None]
        columns = list(frame.columns) if fields == '*' else columns
        rows = json.loads(page[columns].to_json(orient='values', double_precision=8))
        end = offset + len(page)
        info.update(offset=offset, returned=len(page), next_offset=end if end < len(selected) else None,
                    columns=columns, rows=rows)
    return info, selected.symbol.tolist()
