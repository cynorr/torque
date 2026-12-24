import json
import sqlite3
from datetime import date, datetime, timezone

import pytest

from data_service import alpaca
from data_service.additional_info.symbol_directory import make_snapshot
from data_service.calendar import TradingCalendar
from data_service.paths import RuntimePaths
from data_service.research.__main__ import parser, run
from data_service.research.alpaca import collect
from data_service.research.history import history
from data_service.research.market import facts, load, snapshot
from data_service.research.query import query
from data_service.storage import BAR_SCHEMA, Bar, atomic_json

DAY = date(2025, 11, 28)  # Friday early close


@pytest.fixture
def market(tmp_path):
    paths = RuntimePaths(tmp_path)
    paths.daily_dir.mkdir(parents=True)
    cal = TradingCalendar()
    dates = (*cal.previous_days(DAY, 62), DAY)
    with sqlite3.connect(paths.daily_db) as db:
        db.executescript(BAR_SCHEMA + 'CREATE TABLE metadata (key TEXT PRIMARY KEY,value TEXT);')
        db.executemany('INSERT INTO metadata VALUES (?,?)', [
            ('completed_date', str(DAY)), ('input_revision', 'a'), ('adjustment', 'split_adjusted')])
        for symbol, count in [('TEST', 63), ('QQQ', 63), ('NEW', 1), ('UNKNOWN', 63)]:
            for i, day in enumerate(dates[-count:]):
                p = 20 + i
                db.execute('INSERT INTO bars VALUES (?,?,?,?,?,?,?,?,?)',
                           (symbol + '.US', '1d', cal.grid(day, '1d')[0][0], p, p+5, p-2, p, 10**6, p*10**6))
        db.execute('INSERT INTO bars VALUES (?,?,?,?,?,?,?,?,?)',
                   ('TEST.US', '1d', cal.grid(date(2025, 12, 1), '1d')[0][0], 900, 950, 850, 900, 1, 900))
    atomic_json(paths.symbol_directory, make_snapshot({
        s + '.US': {'etf': s == 'QQQ'} for s in ('TEST', 'QQQ', 'NEW')}))
    return paths, cal, snapshot(paths)


def test_market_without_workspace_and_custom_windows(market):
    paths, cal, meta = market
    assert meta['target_session'] == '2025-12-01' and '13:00' in meta['as_of']
    assert meta['summary']['eligible'] == 1 and meta['summary']['total'] == 4
    assert snapshot(paths) == meta
    args = parser().parse_args(['--runtime', str(paths.root), 'snapshot', '--date', str(DAY), '--windows', '2'])
    updated = json.loads(run(args))
    assert meta['snapshot_id'] != updated['snapshot_id']
    _, frame = load(paths.root / 'scan-v2' / updated['snapshot_id'])
    row = frame[frame.eligible].iloc[0]
    assert row.symbol == 'TEST.US' and row.close == 82 and row.ret2 == pytest.approx(2.5)
    assert row.ret21 == pytest.approx((82/61-1)*100)
    assert row.rfl1m == pytest.approx((82/60-1)*100)
    assert row.ret63 is None and row.momentum
    assert query(frame, pool='context')[1] == query(frame, pool='etf')[1] == ['QQQ.US']
    assert query(frame, pool='unknown')[1] == ['UNKNOWN.US']
    assert not paths.days.exists()
    with pytest.raises(ValueError, match='completed'):
        snapshot(paths, '2025-12-01')


def test_queries_and_full_evidence(market):
    paths, _, meta = market
    folder = paths.root / 'scan-v2' / meta['snapshot_id']
    _, frame = load(folder)
    info, hits = query(frame, where=['ret21>0', 'inside=false'], limit=1)
    assert info['conditions'][0]['unknown'] == 1
    assert info['unknown'] == 1 and info['matches'] == len(hits) == 3 and info['next_offset'] == 1
    assert query(frame, where=['ret21=null'])[1] == ['NEW.US']
    stats = query(frame, stats=True, fields='ret21')[0]['statistics']['ret21']
    assert stats['samples'] == 3 and stats['missing'] == 1
    args = parser().parse_args(['--runtime', str(paths.root), 'query', meta['snapshot_id'],
                                '--where', 'ret21>0', '--limit', '1'])
    output = json.loads(run(args))
    evidence = json.loads((folder / 'evidence' / (output['evidence'] + '.json')).read_text())
    assert evidence['matches'] == hits
    assert json.loads((folder / 'snapshot.jsonl').read_text())['bytes'] > 0
    assert json.loads(run(args))['evidence'] == output['evidence']
    with pytest.raises(ValueError):
        query(frame, where=['__import__("os")'])


def test_weekly_and_revision(market):
    paths, cal, meta = market
    weekly = history(paths, meta, 'TEST', '1w', limit=1)
    last = dict(zip(weekly['columns'], weekly['rows'][0]))
    assert last['close'] == 82 and last['volume'] == 4_000_000 and not last['partial']
    earlier = snapshot(paths, '2025-11-26')
    weekly = history(paths, earlier, 'TEST', '1w', limit=1)
    assert dict(zip(weekly['columns'], weekly['rows'][0]))['partial']
    daily = history(paths, meta, 'TEST', limit=1, anchor='2025-11-26')
    assert daily['avwap']['price'] == 81.5 and daily['rows'][0][0] == str(DAY)
    assert history(paths, earlier, 'NEW')['last'] is None
    with pytest.raises(ValueError, match='Anchor'):
        history(paths, meta, 'TEST', anchor='2025-12-01')
    with sqlite3.connect(paths.daily_db) as db:
        db.execute("UPDATE metadata SET value='b' WHERE key='input_revision'")
    with pytest.raises(ValueError, match='revision'):
        history(paths, meta, 'TEST')


def test_reclaim_must_follow_latest_break_and_retest_uses_old_level():
    def rows(prices):
        return [Bar('S.US', '1d', i, p, p+1, p-1, p, 10, p*10) for i, p in enumerate(prices)]
    prices = [20]*20 + [18, 22, 19]
    last = facts(rows(prices))
    assert last['ema20_down_age'] == 0 and last['ema20_recover_age'] is None
    assert facts(rows(prices+[22]))['ema20_recover_age'] == 0
    assert facts(rows([20]*5 + [22, 21]))['retest5']


def test_alpaca_sparse_session_without_copy_or_fallback(market):
    paths, cal, meta = market
    slots = cal.grid(DAY, '5m')
    paths.alpaca_db.parent.mkdir()
    atomic_json(paths.splits_file, dict(status='OK', resultsCount=0, results=[],
                                        start_date=str(DAY), end_date=str(DAY)))
    with sqlite3.connect(paths.alpaca_db) as db:
        alpaca.setup(db)
        db.execute('INSERT INTO coverage VALUES (?,?,?,?)', ('TEST.US', '5m', str(DAY), 'test'))
        db.executemany('INSERT INTO raw_5m VALUES (?,?,?,?,?,?,?,?,?)',
                       [('TEST.US', t, 20, 21, 19, 20, 10, 20, 2) for t, _ in slots[1:]])
    hourly = history(paths, meta, 'TEST', '1h', source='alpaca')
    assert hourly['coverage'][0]['incomplete_hours'] == ['09:30'] and len(hourly['rows']) == 3
    assert len(history(paths, meta, 'TEST', '5m', source='alpaca')['rows']) == 41
    assert not (paths.research_dir / meta['snapshot_id'] / 'alpaca').exists()
    with pytest.raises(ValueError, match='Choose alpaca'):
        history(paths, meta, 'TEST', '5m', source='review')
    with pytest.raises(ValueError, match='SIP'):
        history(paths, meta, 'TEST', '5m', source='sip')
    with pytest.raises(ValueError, match='ticker'):
        history(paths, meta, '../name', '5m', source='alpaca')


async def test_sip_pages_early_close_and_missing_symbol(tmp_path):
    cal = TradingCalendar()
    grid = cal.grid(DAY, '5m')
    def item(ts):
        return dict(t=datetime.fromtimestamp(ts, timezone.utc).isoformat(), o=20, h=21, l=19, c=20, v=8, vw=20.5)

    async def fetch(params):
        assert params['feed'] == 'sip' and params['adjustment'] == 'split' and params['timeframe'] == '5Min'
        assert params['end'] == '2025-11-28T17:59:59+00:00'
        if 'page_token' not in params:
            return {'bars': {'QQQ': [item(grid[0][0])]}, 'next_page_token': 'second'}
        return {'bars': {'QQQ': [item(grid[-1][0])]}}
    rows, pages = await collect(['QQQ.US', 'TEST.US'], DAY, cal, fetch, tmp_path / 'log')
    assert pages == 2 and len(rows['QQQ.US']) == 2 and not rows['TEST.US']
    assert rows['QQQ.US'][0]['turnover'] == 164

    async def late(params):
        return {'bars': {'QQQ': [item(grid[-1][1])]}}
    with pytest.raises(ValueError, match='outside'):
        await collect(['QQQ.US'], DAY, cal, late, tmp_path / 'log')


def test_daily_ema_periods_do_not_change_workbench_metrics(market):
    paths, _, meta = market
    base = history(paths, meta, 'TEST', limit=1)
    result = history(paths, meta, 'TEST', ema=[9, 21, 10], limit=1)
    assert result['columns'] == base['columns'] + ['ema9', 'ema21']
    assert result['rows'][0][:-2] == base['rows'][0]
    import pandas as pd
    prices = pd.Series(range(20, 83))
    for n, value in zip((9, 21), result['rows'][0][-2:]):
        assert value == pytest.approx(prices.ewm(span=n, adjust=False).mean().iloc[-1])
    assert history(paths, meta, 'NEW', ema=[9, 21])['rows'][0][-2:] == [None, None]
    with pytest.raises(ValueError, match='Daily'):
        history(paths, meta, 'TEST', '1h', source='alpaca', ema=[9])


def test_context_index_is_not_its_proxy(market):
    paths, _, meta = market
    args = parser().parse_args(['--runtime', str(paths.root), 'query', meta['snapshot_id'], '--pool', 'context'])
    output = json.loads(run(args))
    assert output['index_proxies'] == [dict(index='IXIC', proxy='ONEQ.US', proxy_present=False,
                                            index_series='not_loaded')]
    assert output['rows'][0][0] == 'QQQ.US'


def test_knowledge_partitions_and_versioned_practice(tmp_path):
    from shutil import copytree, copyfile
    from data_service.research.knowledge import ROOT, knowledge
    guide = json.loads(run(parser().parse_args(['knowledge'])))
    assert 'PRCH' not in guide['prompt'] and '历史示例' not in guide['prompt']
    assert 'exercises' not in guide
    assert all('review' not in rule and 'symbol' not in rule
               for rules in guide['principles'].values() for rule in rules)
    assert set(knowledge('martin')['principles']) == {'martin'}
    blind = knowledge(mode='practice')
    reveal = knowledge(mode='review')
    assert blind['practice_version'] == reveal['practice_version']
    assert blind['knowledge_version'] == guide['knowledge_version'] == reveal['knowledge_version']
    for task, solution in zip(blind['exercises'], reveal['exercises'], strict=True):
        assert set(task) == {'scenario', 'question', 'exercise'}
        assert task['exercise'] == solution['exercise']
        assert solution['symbol'] not in json.dumps(task)
        assert solution['review'] and solution['teaching']
    copytree(ROOT / 'knowledge', tmp_path / 'knowledge')
    copyfile(ROOT / 'Single-stock-review.md', tmp_path / 'Single-stock-review.md')
    path = tmp_path / 'knowledge' / 'kk.json'
    book = json.loads(path.read_text())
    book['cases'][0]['review'] += ' revised'
    path.write_text(json.dumps(book))
    revised = knowledge(mode='practice', root=tmp_path)
    assert revised['knowledge_version'] != blind['knowledge_version']
    assert revised['mentor_versions']['martin'] == blind['mentor_versions']['martin']
    assert revised['exercises'] == blind['exercises']
    assert revised['practice_version'] == blind['practice_version']
    book['cases'][0]['principle'] = 'missing'
    path.write_text(json.dumps(book))
    with pytest.raises(ValueError, match='principle'):
        knowledge(root=tmp_path)


def test_knowledge_audit_rejects_changed_subtitles(tmp_path):
    from data_service.research.knowledge import knowledge
    source = knowledge('kk', 'review')['exercises'][0]['source']
    (tmp_path / source).write_text('revised')
    with pytest.raises(ValueError, match='Changed'):
        knowledge('kk', 'verify', tmp_path)


@pytest.fixture
def study(market):
    paths, _, meta = market

    def command(*args):
        return json.loads(run(parser().parse_args(['--runtime', str(paths.root), *args])))

    sid = meta['snapshot_id']
    info = command('start', sid, '--source', 'GPT', '--model', 'local-test')
    rid = info['run_id']

    def lookup(name, *args):
        return command(name, sid, '--run', rid, '--reason', 'test', *args)

    return command, lookup, rid, paths.research_dir / meta['target_session'] / rid


def sample_watch(ref):
    def predicate(field, op, level):
        return dict(field=field, op=op, level=level, bars=1)
    return dict(symbol='TEST', verdict='watch', setup='breakout', thesis='base', why_now='near high',
                counterargument='weak volume', opportunity_id='test-1', evidence_refs=[ref],
                key_levels={k: dict(day=str(DAY), ref=ref, field=k) for k in ['low', 'high']},
                confirm_in_order=[predicate('close', '>', 'high')],
                invalidation=predicate('close', '<', 'low'), cancel_at_open=predicate('open', '>', 'high'))


def test_publish_decisions_freezes_results(study, market, monkeypatch):
    from io import StringIO
    command, lookup, rid, folder = study
    assert (folder / 'guide.json').is_file()
    lookup('query', '--pool', 'context')
    assert command('status', rid)['pending'] == []
    lookup('query', '--assess', '--pool', 'base')
    lookup('query', '--assess', '--pool', 'base')
    assert command('status', rid)['pending'] == ['TEST.US']
    ref = lookup('history', 'TEST', '--limit', '5')['evidence']
    decision = sample_watch(ref)
    monkeypatch.setattr('sys.stdin', StringIO(json.dumps([decision])))
    assert command('decide', rid)['coverage']['assessed'] == 1
    monkeypatch.setattr('sys.stdin', StringIO(json.dumps([decision])))
    with pytest.raises(ValueError, match='Duplicate'):
        command('decide', rid)
    output = command('publish', rid, '--summary', 'local validation')
    assert output['schema'] == 'research/0.5' and output['historical_only']
    assert output == json.loads((folder / 'research.json').read_text())
    assert output['recommendations'][0]['key_levels']['high']['price'] == 87
    assert output['recommendations'][0]['expires_at'] == '2025-12-01T16:00:00-05:00'
    assert output['coverage']['complete'] and output['coverage']['unselected'] == 3
    assert 'TEST.US' in (folder / 'daily.md').read_text()
    with pytest.raises(ValueError, match='frozen'):
        command('publish', rid, '--summary', 'cannot overwrite')
    assert not market[0].days.exists()


def test_assessment_includes_unseen_pages_and_failure(study, market):
    from data_service.research.session import Research
    command, lookup, rid, folder = study
    page = lookup('query', '--assess', '--limit', '1')
    assert page['next_offset'] == 1 and command('status', rid)['coverage']['pending'] == 4
    run_state = Research(market[0], rid)
    run_state.decide([dict(symbol='TEST', setup='breakout', verdict='failed', thesis='missing data')])
    with pytest.raises(ValueError, match='Incomplete'):
        command('publish', rid, '--summary', 'incomplete')
    assert not (folder / 'research.json').exists()
    output = command('publish', rid, '--summary', 'incomplete', '--partial')
    assert not output['coverage']['complete'] and output['recommendations'] == []
    assert output['failed'] == ['TEST.US'] and len(output['pending']) == 3


def test_reject_foreign_evidence_and_price_errors(study, market):
    from data_service.research.session import Research
    _, lookup, rid, folder = study
    lookup('query', '--pool', 'all', '--assess')
    wrong = lookup('history', 'QQQ')['evidence']
    ref = lookup('history', 'TEST')['evidence']
    state = Research(market[0], rid)
    for bad in [sample_watch(wrong), sample_watch('a'*24), dict(sample_watch(wrong), symbol='QQQ'),
                dict(sample_watch(ref), symbol='ABSENT'), dict(sample_watch(ref), confirm_in_order=[])]:
        with pytest.raises(ValueError):
            state.decide([bad])
    for change in [dict(price=87.01), dict(day='2025-12-01'), dict(field='volume')]:
        bad = sample_watch(ref)
        bad['key_levels']['high'].update(change)
        with pytest.raises(ValueError, match='rice'):
            state.decide([bad])
    assert not (folder / 'decisions.jsonl').exists()


def test_retry_and_no_watch_result(study, market):
    from data_service.research.session import Research
    command, lookup, rid, folder = study
    ref = lookup('history', 'TEST', '--assess')['evidence']
    state = Research(market[0], rid)
    item = dict(symbol='TEST', setup='breakout', verdict='failed', thesis='failed')
    state.decide([item])
    state.decide([dict(item, verdict='skip', thesis='too wide', counterargument='uptrend', evidence_refs=[ref])])
    result = command('publish', rid, '--summary', 'no active plans')
    assert result['coverage']['complete'] and result['recommendations'] == []
    assert result['verdicts'] == {'skip': 1}
    assert len((folder / 'decisions.jsonl').read_text().splitlines()) == 2


def test_brief_retains_full_evidence_and_rejects_tamper(study):
    command, lookup, rid, folder = study
    short = lookup('history', 'TEST', '--brief', '3', '--assess')
    full = lookup('history', 'TEST')
    assert short['evidence'] == full['evidence']
    assert short['rows'] == [row[:6] for row in full['rows'][-3:]]
    assert short['earlier']['high']['price'] == full['rows'][-4][2]
    assert short['latest']['ema10'] == full['rows'][-1][full['columns'].index('ema10')]
    path = folder.parents[1] / short['snapshot_id'] / 'evidence' / (short['evidence'] + '.json')
    data = json.loads(path.read_text())
    assert len(data['result']['rows']) == 60
    data['result']['rows'][0][2] = 300
    atomic_json(path, data)
    with pytest.raises(ValueError, match='identity'):
        command('publish', rid, '--summary', 'invalid evidence', '--partial')
    assert not (folder / 'research.json').exists()


def test_research_guide_is_frozen(study):
    command, lookup, rid, folder = study
    lookup('query', '--pool', 'context')
    atomic_json(folder / 'guide.json', {'prompt': 'changed'})
    with pytest.raises(ValueError, match='guide changed'):
        command('publish', rid, '--summary', 'test')
    assert not (folder / 'research.json').exists()


def test_etf_requires_verified_product_as_of_t(market):
    from data_service.research.session import Research, start
    paths, _, _ = market
    config = paths.root / 'context.json'
    for day, allowed in [('2025-12-01', False), ('2025-11-25', True)]:
        record = dict(type='plain_industry', source='fixture', verified_on=day)
        atomic_json(config, dict(context={}, index_proxies={}, verified_etfs={'QQQ.US': record}))
        meta = snapshot(paths, context_path=config)
        rid = start(paths, meta, 'Gemini', 'test')['run_id']
        ref = json.loads(run(parser().parse_args(['--runtime', str(paths.root), 'history',
            meta['snapshot_id'], 'QQQ', '--assess', '--run', rid, '--reason', 'test'])))['evidence']
        study = Research(paths, rid)
        decision = dict(sample_watch(ref), symbol='QQQ')
        if not allowed:
            with pytest.raises(ValueError, match='not verified'):
                study.decide([decision])
        else:
            study.decide([decision])
            assert study.publish('test')['recommendations'][0]['etf_verification'] == record


def test_scan_publication_versions_coverage_and_masks(study, market, monkeypatch):
    from io import StringIO
    from data_service.research_list import published_research, project_research
    command, lookup, rid, folder = study
    paths, cal, meta = market
    lookup('query', '--assess', '--pool', 'base')
    ref = lookup('history', 'TEST', '--limit', '5')['evidence']
    monkeypatch.setattr('sys.stdin', StringIO(json.dumps([sample_watch(ref)])))
    command('decide', rid)
    report = command('publish', rid, '--summary', 'check')
    root = paths.research_dir
    def published(current=True):
        return published_research(root, cal, str(DAY), current)

    late = published()
    assert late['target_session'] == '2025-12-01'
    assert not project_research(late, [], [], [], 'v', True)['rows'][0]['can_add']
    def earlier(number, source, minute, **values):
        run = meta['target_session'] + '-' + str(number).zfill(12)
        dest = folder.parent / run
        dest.mkdir()
        data = dict(report, source=source, run_id=run, historical_only=False,
                    published_at=f'2025-12-01T08:{minute}:00-05:00')
        atomic_json(dest / 'research.json', {**data, **values})
        return run
    first = earlier(1, 'GPT', '10', recommendations=[])
    watch = report['recommendations'][0]
    latest = earlier(2, 'GPT', '30', recommendations=[watch, dict(watch, setup='second')])
    earlier(3, 'Gemini', '35', coverage=dict(complete=False, assessed=1, selected=2))
    earlier(4, 'GPT', '45', as_of='2025-12-01T16:00:00-05:00')
    assert published(False)['reports'][0]['run_id'] == first
    current = published()
    assert current['errors'] == 1
    assert current['reports'][0]['run_id'] == latest
    assert not current['reports'][1]['complete']
    def view(status=None, section='unclassified', held=False):
        board = [dict(symbol='TEST.US', status=status, section=section)] if status else []
        return project_research(current, board, [], ['TEST.US'] if held else [], 'v', True)
    rows = view('discover')['rows']
    assert [r['source'] for r in rows] == ['GPT', 'Gemini']
    assert all(row['can_add'] for row in rows) and len(rows[0]['plans']) == 2
    assert not view('focus')['rows'][0]['can_add']
    assert not view('excluded', 'hidden')['rows'] and view('excluded', 'hidden')['reports'][0]['hidden'] == 1
    assert not view(held=True)['rows'] and view(held=True)['reports'][0]['holdings'] == 1
    conflict = view('excluded', 'extended')['rows'][0]
    assert not conflict['can_add'] and conflict['reason'] == 'extended'
    assert not project_research(current, [], [], [], '', False)['rows'][0]['can_add']
