"""Trend, location and relative-strength contracts for the manual scan."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from data_service.features.snapshot import market_ranks, returns
from data_service.features.triage import classify, grade_pool, leader, base_return
from data_service.scan import board_row


def setup(age=4):
    return dict(close=100, atr=1, recent={'hit': True}, high_context={'drawdown': 25, 'sessions': 252},
                run=dict(state='active', run=30, depth=50, high=101, floor=98, age=age),
                lines=dict(ema20=dict(change=.5, price=99.5, approaching=True),
                           ema10=dict(change=.2, price=99.7, approaching=False),
                           sma50=dict(change=0, price=95)),
                lows=dict(valid=False, pair=None, undercut=None),
                tight=dict(width3=3), levels=dict(points=[], missing=[]),
                ranks={'21': 1, '63': 2, '126': 3}, previous=None)


def test_rank_denominators_absences_and_ties():
    ranks, counts = market_ranks({'C': {'21': 3}, 'B': {'21': 4}, 'A': {'21': 4, '63': 2}})
    assert counts == {'21': 3, '63': 1, '126': 0}
    assert ranks['A'] == {'21': 1, '63': 1}
    assert leader(ranks['A'], counts) and leader(ranks['B'], counts) is None
    assert leader({'21': 2, '63': 2, '126': 3}, dict.fromkeys(counts, 50)) is False
    bars = [SimpleNamespace(ts=i, close=i+1) for i in range(22)]
    assert returns(bars, range(22)) == {'21': 2100}
    assert returns(bars[:5]+bars[6:], range(22)) == {}

def test_base_uses_only_signed_returns():
    assert base_return({'21': -11, '63': 10, '126': 70}) == 23
    assert base_return({'21': -10, '63': -20}) == -15
    assert base_return({'21': 75}) is None
    assert base_return({}) is None


def test_trend_and_coverage_cannot_be_bypassed_by_leader_or_nearby_support():
    f = setup()
    assert classify(f, False, 99)['tier'] == 'setups'
    assert classify(f, True, None)['tier'] == 'unknown'
    f['lines']['sma50'].update(price=100, change=-.1)
    f['high_context']['drawdown'] = 25.001
    result = classify(f, True, 1)
    assert result['tier'] == 'waiting' and len(result['reasons']) == 3
    f['high_context'] = None
    assert classify(f, True, 1)['tier'] == 'unknown'


@pytest.mark.parametrize('age, paths', [(1, []), (2, ['P']), (3, ['P']), (4, ['B','P']), (65, ['B','P'])])
def test_location_boundaries_and_evidence_do_not_require_perfect_patterns(age, paths):
    f = setup(age)
    f['lows'].update(pair='LL', undercut='2026-12-28')
    f['tight'] = dict(last_tr=1, prev_tr=1.5, width5=2)
    f['levels']['points'].append(dict(source='Peak AVWAP', price=100.2, distance=.2, side='above'))
    f['levels']['points'].append(dict(source='Run AVWAP', family='avwap', price=98, distance=-2, side='below'))
    before = deepcopy(f)
    result = classify(f, False, 8)
    assert f == before
    assert [k for k,p in result['paths'].items() if p['matched']] == paths
    assert result['tier'] == ('setups' if paths else 'waiting')
    row = board_row(dict(facts=f, triage=result), dict.fromkeys(f['ranks'], 100), {})
    assert row['triage']['ll'] and row['triage']['undercut']
    assert [p['side'] for p in row['triage']['nearby']] == ['above','below']
    assert row['triage']['contraction'] and row['triage']['width5'] == 2
    assert 'facts' not in row


def test_new_position_and_approach_must_use_the_same_line():
    f = setup()
    f['previous'] = setup(3)
    result = classify(f, False, 8)
    assert result['new'] and result['paths']['B']['new'] and not result['paths']['P']['new']
    assert result['paths']['P']['levels'] == {'EMA20': 99.5}
    f['lines']['ema20']['price'] = 99.49
    f['run']['high'] = 101.01
    result = classify(f, False, 8)
    assert result['tier'] == 'waiting' and 'No approach' in result['reasons']
    f['lines']['ema10']['approaching'] = True
    assert classify(f, False, 8)['name'] == 'Pullback'


def test_shared_run_and_depth_gates():
    f = setup()
    f['run']['run'] = 29.9
    assert classify(f, False, 5)['tier'] == 'no-setup'
    assert classify(f, True, 5)['tier'] == 'setups'
    f['run']['depth'] = 50.01
    assert classify(f, True, 5)['tier'] == 'waiting'
    f['run'].update(depth=20, state='cleared')
    assert classify(f, True, 5)['tier'] == 'waiting'
    f['run']['state'] = 'active'
    f['lines']['ema20']['change'] = 0
    assert classify(f, True, 5)['tier'] == 'waiting'


def test_base_order_is_independent_of_size_structure_and_market_rank():
    rows = []
    for symbol, change, recent, hl in [('D', 30, True, True), ('C', 30, False, True),
                                        ('B', 40, False, False), ('A', -50, True, True)]:
        f = setup()
        f['returns'] = {'21': 10, '63': change, '126': 15}
        f['recent']['hit'], f['lows']['valid'] = recent, hl
        rows.append(dict(symbol=symbol, facts=f, eligible=True, etf=False, mdv20=200e6))
    rows[2]['mdv20'] = 15e6
    rows[2]['facts']['lines']['ema20']['approaching'] = False
    grade_pool(rows, dict.fromkeys(('21','63','126'),100))
    assert [x['symbol'] for x in sorted(rows,key=lambda r:r['triage']['order'])] == list('BCDA')
    assert rows[0]['triage']['name'] == 'Breakout + Pullback'
    assert rows[2]['triage']['name'] == 'Breakout'
    assert all(x['candidate'] for x in rows)


def test_momentum_requires_same_positive_peer_window_and_trend_but_not_setup():
    from data_service.list_rules import needs_live_data
    rows = []
    for i in range(10):
        facts = setup(1)
        facts['returns'] = {'21': 60-i, '63': i-9}
        rows.append(dict(symbol=str(i), facts=facts, eligible=True, etf=False))
    rows.append(dict(symbol='FUND', facts=dict(setup(), returns={'21':90,'63':100}), eligible=True, etf=True))
    rows.append(dict(symbol='THIN', eligible=False, etf=False))
    counts = {'21':100,'63':100,'126':100}
    assert grade_pool(rows, counts) == {'21':10, '63':10, '126':0}
    first = rows[0]
    assert first['triage']['tier'] == 'waiting' and first['triage']['review'] == 'momentum'
    assert first['triage']['momentum_windows'] == ['21'] and not first['candidate']
    assert not needs_live_data(first) and needs_live_data({**first,'pinned':True})
    assert rows[9]['triage']['review'] is None
    assert rows[10]['candidate'] and 'peer_ranks' not in rows[10]['triage']
    first['facts']['high_context']['drawdown'] = 26
    grade_pool(rows, counts)
    assert not first['triage']['trend'] and first['triage']['review'] is None
    first['facts']['high_context']['drawdown'] = 25
    first['facts']['run'] = {'state':'unknown','reason':'Incomplete peak window'}
    grade_pool(rows, counts)
    assert first['triage']['tier']=='unknown' and first['triage']['review']=='momentum'
    first['facts']['run'] = setup()['run']
    grade_pool(rows, counts)
    assert first['triage']['review']=='setups' and first['candidate']
    assert first['triage']['momentum_windows']==['21']


def test_etf_requires_trend_and_two_positive_returns_without_stock_setup():
    f = setup(1)
    f['returns'] = {'21': 10, '63': 0, '126': -1}
    assert classify(f, None, 3, etf=True)['tier']=='waiting'
    f['returns']['63'] = 3
    assert classify(f, None, 4, etf=True)['tier']=='etf'
    f['lines']['sma50']['change'] = -1
    assert classify(f, None, 4, etf=True)['tier']=='waiting'
    assert classify(f, None, None, etf=True)['tier']=='unknown'
