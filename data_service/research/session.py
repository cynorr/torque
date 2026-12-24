"""One local researcher, one immutable input, one append-only decision log."""
import hashlib
import json
import re
from collections import Counter
from datetime import date, datetime
from uuid import uuid4

from ..calendar import ET, TradingCalendar
from ..storage import atomic_json
from .knowledge import knowledge
from .market import load, normalize
from .report import render


def compact(value):
    return json.dumps(value, separators=(',', ':'), ensure_ascii=False, allow_nan=False)


def usage(text):
    return dict(bytes=len(text.encode()), token_estimate=len(re.findall(r'\d{1,3}|[a-zA-Z]+|[^a-zA-Z0-9]', text)))


def reference(item):
    return hashlib.sha256(compact(item).encode()).hexdigest()[:24]


def append(path, records):
    with path.open('a') as stream:
        stream.write(''.join(compact(r) + '\n' for r in records))


def read_log(path):
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def start(paths, meta, source, model):
    if source not in ('GPT', 'Gemini') or not model.strip():
        raise ValueError('Specify source and model')
    target = meta['target_session']
    key = target + '-' + uuid4().hex[:12]
    folder = paths.research_dir / target / key
    folder.mkdir(parents=True)
    guide = knowledge()
    manifest = dict(run_id=key, source=source, model=model, snapshot_id=meta['snapshot_id'],
                    target_session=target, as_of=meta['as_of'], mode=meta['mode'],
                    started_at=datetime.now(ET).isoformat(), knowledge_version=guide['knowledge_version'],
                    prompt_version=guide['prompt_version'], guide_hash=reference(guide),
                    summary=meta['summary'])
    atomic_json(folder / 'guide.json', guide)
    atomic_json(folder / 'run.json', manifest)
    return dict(**manifest, guide=guide)


class Research:
    def __init__(self, paths, key):
        if not re.fullmatch(r'\d{4}-\d\d-\d\d-[a-f0-9]{12}', key):
            raise ValueError('Invalid run ID')
        self.folder = paths.research_dir / key[:10] / key
        self.meta = json.loads((self.folder / 'run.json').read_text())
        if self.meta['run_id'] != key:
            raise ValueError('Run identity mismatch')
        self.snapshot = paths.research_dir / self.meta['snapshot_id']
        self.events = read_log(self.folder / 'queries.jsonl')
        self.decisions = read_log(self.folder / 'decisions.jsonl')
        self.selected = {s for e in self.events for s in e['assess']}
        self._kinds = None
        self.verified_etfs = {}
        self.report = self.folder / 'research.json'

    def writable(self):
        if self.report.exists():
            raise ValueError('Published run is frozen. Start a new run.')

    @property
    def kinds(self):
        if self._kinds is None:
            metadata, frame = load(self.snapshot)
            self.verified_etfs = metadata['context'].get('verified_etfs', {})
            self._kinds = dict(zip(frame.symbol, frame.kind))
        return self._kinds

    def record(self, evidence, ref, reason, assess, cost):
        self.writable()
        if evidence['snapshot_id'] != self.meta['snapshot_id'] or not reason.strip():
            raise ValueError('Run requires matching snapshot and a research reason')
        result = evidence['result']
        symbols = evidence['matches'] if evidence['command'] == 'query' else [result['symbol']]
        entry = dict(time=datetime.now(ET).isoformat(), command=evidence['command'], evidence=ref,
                     reason=reason, for_review=assess, assess=symbols if assess else [], matched=len(symbols),
                     offset=result.get('offset', 0), next_offset=result.get('next_offset'),
                     returned=result.get('returned'), **cost)
        append(self.folder / 'queries.jsonl', [entry])
        self.events.append(entry)
        self.selected.update(entry['assess'])

    def evidence(self, ref):
        if not re.fullmatch(r'[0-9a-f]{24}', ref) or not any(e['evidence'] == ref for e in self.events):
            raise ValueError('Evidence outside this run')
        item = json.loads((self.snapshot / 'evidence' / (ref + '.json')).read_text())
        if reference(item) != ref or item['snapshot_id'] != self.meta['snapshot_id']:
            raise ValueError('Evidence identity mismatch')
        return item

    def status(self):
        latest = {(d['symbol'], d['setup']): d['verdict'] for d in self.decisions}
        failed = {s for (s, _), v in latest.items() if v == 'failed'}
        done = {s for s, _ in latest} - failed
        pending = self.selected - done - failed
        market = self.meta['summary']['total']
        coverage = dict(market=market, checked=market, selected=len(self.selected), assessed=len(done),
                        pending=len(pending), failed=len(failed), unselected=market-len(self.selected & self.kinds.keys()),
                        complete=not pending and not failed, realtime=None)
        return dict(run_id=self.meta['run_id'], published=self.report.exists(), coverage=coverage,
                    pending=sorted(pending), failed=sorted(failed))

    def validate(self, d):
        symbol = normalize(d['symbol'])
        if symbol not in self.selected:
            raise ValueError('Symbol outside assessed queries')
        verdict = d['verdict']
        if verdict not in ('watch', 'wait', 'skip', 'insufficient', 'failed'):
            raise ValueError('Unknown verdict')
        fields = ['setup', 'thesis']
        if verdict != 'failed':
            fields += ['counterargument']
        if verdict in ('wait', 'insufficient'):
            fields += ['next_step']
        if verdict == 'watch':
            fields += ['why_now']
        if not all(isinstance(d.get(k), str) and d[k].strip() for k in fields):
            raise ValueError(f'Missing assessment details for {symbol}')
        out = dict(symbol=symbol, verdict=verdict, **{k: d[k] for k in fields})
        if verdict == 'failed':
            return out
        refs = d['evidence_refs']
        if not isinstance(refs, list) or not refs:
            raise ValueError('Cite evidence from this run')
        out['evidence_refs'] = refs
        daily = {}
        for ref in refs:
            record = self.evidence(ref)
            result = record['result']
            if record['command'] == 'history':
                if result['symbol'] != symbol:
                    raise ValueError('Wrong symbol history')
                if result['period'] == '1d':
                    daily[ref] = result
            elif symbol not in record['matches'] and result['pool'] != 'context':
                raise ValueError('Wrong symbol query')
        if not daily and verdict != 'insufficient':
            raise ValueError('Individual assessment requires Daily history')
        if verdict == 'watch':
            kind = self.kinds.get(symbol)
            if kind == 'etf':
                classification = self.verified_etfs.get(symbol, {})
                cutoff = date.fromisoformat(self.meta['as_of'][:10])
                if (classification.get('type') not in ('plain_industry', 'plain_theme')
                        or not classification.get('source')
                        or date.fromisoformat(classification.get('verified_on', '')) > cutoff):
                    raise ValueError('Instrument identity or ETF subtype not verified')
                out['etf_verification'] = classification
            elif kind != 'non_etf':
                raise ValueError('Instrument identity or ETF subtype not verified')
            out.update(self.plan(d, daily))
        return out

    def plan(self, d, daily):
        levels = {}
        if not isinstance(d.get('key_levels'), dict):
            raise ValueError('Expected named price levels')
        for name, origin in d['key_levels'].items():
            data = daily[origin['ref']]
            field = origin['field']
            if (not data['present_on_target'] or not re.fullmatch(r'open|high|low|close|ema\d+|sma50', field)
                    or not re.fullmatch(r'[a-z][a-z0-9_]*', name)):
                raise ValueError('Invalid price reference')
            rows = {r[0]: dict(zip(data['columns'], r)) for r in data['rows']}
            value = rows.get(origin['day'], {}).get(field)
            if not value or origin['day'] > self.meta['as_of'][:10] or origin.get('price', value) != value:
                raise ValueError('Price not supported by evidence')
            levels[name] = dict(ref=origin['ref'], day=origin['day'], field=field, price=value)

        def predicate(item):
            if (item['field'] not in ('open', 'high', 'low', 'close') or item['op'] not in ('>', '>=', '<', '<=')
                    or item['level'] not in levels or type(item['bars']) is not int or item['bars'] < 1):
                raise ValueError('Invalid bar condition')
            return {k: item[k] for k in ('field', 'op', 'level', 'bars')}

        confirms = [predicate(p) for p in d['confirm_in_order']]
        slots = TradingCalendar().grid(date.fromisoformat(self.meta['target_session']), '5m')
        if sum(p['bars'] for p in confirms) > len(slots):
            raise ValueError('Confirmation cannot fit in target session')
        stop = predicate(d['invalidation'])
        opening = predicate(d['cancel_at_open'])
        if not confirms or opening['field'] != 'open' or opening['bars'] != 1:
            raise ValueError('Specify confirmation sequence and opening cancellation')
        if not re.fullmatch(r'[A-Za-z0-9_.-]+', d['opportunity_id']):
            raise ValueError('Invalid opportunity ID')
        return dict(opportunity_id=d['opportunity_id'], key_levels=levels, confirm_in_order=confirms,
                    invalidation=stop, cancel_at_open=opening, timeframe='5m', session='Regular',
                    verification_source='massive_review', priority='invalidation_first', sequence='consecutive')

    def decide(self, items):
        self.writable()
        if not isinstance(items, list) or not items:
            raise ValueError('Expected a non-empty JSON list of assessments')
        known = {(r['symbol'], r['setup']) for r in self.decisions if r['verdict'] != 'failed'}
        opportunities = {r['opportunity_id'] for r in self.decisions if r['verdict'] == 'watch'}
        checked = []
        for item in items:
            row = self.validate(item)
            pair = row['symbol'], row['setup']
            if pair in known:
                raise ValueError('Duplicate assessment')
            if row['verdict'] == 'watch':
                if row['opportunity_id'] in opportunities:
                    raise ValueError('Duplicate opportunity ID')
                opportunities.add(row['opportunity_id'])
            known.add(pair)
            checked.append(dict(**row, decided_at=datetime.now(ET).isoformat()))
        append(self.folder / 'decisions.jsonl', checked)
        self.decisions.extend(checked)
        return self.status()

    def publish(self, summary, partial=False):
        self.writable()
        guide = json.loads((self.folder / 'guide.json').read_text())
        if reference(guide) != self.meta['guide_hash']:
            raise ValueError('Review guide changed during research')
        status = self.status()
        if not self.events or not summary.strip() or (not status['coverage']['complete'] and not partial):
            raise ValueError('Incomplete review, missing research or empty summary')
        now = datetime.now(ET)
        started = datetime.fromisoformat(self.meta['started_at'])
        last_decision = max((datetime.fromisoformat(r['decided_at']) for r in self.decisions), default=None)
        opened, closed = TradingCalendar().session(date.fromisoformat(self.meta['target_session']))
        end = datetime.fromtimestamp(closed, ET).isoformat()
        watches = []
        for e in self.events:
            self.evidence(e['evidence'])
        for row in self.decisions:
            stamp = datetime.fromisoformat(row['decided_at'])
            if not started <= stamp <= now:
                raise ValueError('Invalid decision time')
            clean = self.validate(row)
            if clean['verdict'] == 'watch':
                clean.pop('verdict')
                if any(w['opportunity_id'] == clean['opportunity_id'] for w in watches):
                    raise ValueError('Duplicate opportunity ID')
                watches.append(dict(**clean, expires_at=end, plan_id=f"{self.meta['run_id']}-{len(watches)+1}"))
        cost = {k: sum(e[k] for e in self.events) for k in ('bytes', 'token_estimate')}
        report = dict(schema='research/0.5', **self.meta, published_at=now.isoformat(),
                      historical_only=now.timestamp() >= opened, coverage=status['coverage'],
                      pending=status['pending'], failed=status['failed'],
                      recommendations=watches, summary_text=summary, query_output=cost,
                      elapsed_seconds=round((now-started).total_seconds(), 2),
                      assessment_seconds=round((last_decision-started).total_seconds(), 2) if last_decision else None,
                      verdicts=dict(Counter(d['verdict'] for d in self.decisions if d['verdict'] != 'failed')))
        # research.json is the commit marker. Nothing consumes an orphan daily.md.
        markdown = self.folder / 'daily.md'
        temp = markdown.with_suffix('.tmp')
        temp.write_text(render(report, self.events, self.decisions))
        temp.replace(markdown)
        atomic_json(self.report, report)
        return report
