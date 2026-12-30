"""List regression checks using the installed real Daily snapshots and workspace."""
from copy import deepcopy
from datetime import date, timedelta
import json
from pathlib import Path

import pytest

from data_service.list_rules import apply_rules, focus_classification, in_pool
from data_service.preferences import tag_role, validate_preferences
from data_service.scan import candidates, publish_day, workspace_scope
from data_service.workspace import Workspace, inherit_workspace, is_hidden, persistent_workspace

RUNTIME = Path(__file__).resolve().parents[1] / 'runtime'


@pytest.fixture(scope='module')
def real_data():
    files = sorted((RUNTIME / 'days').glob('*/scan.json'))
    if not files:
        pytest.skip('Real Scan data is required')
    folder = files[-1].parent
    return (json.loads((folder / 'workspace.json').read_text()),
            json.loads((folder / 'scan.json').read_text()),
            validate_preferences(json.loads((RUNTIME / 'preferences.json').read_text())))


@pytest.fixture
def saved_real_workspace(tmp_path, real_data):
    data, snapshot, preferences = real_data
    folder = tmp_path / 'days' / snapshot['date']
    folder.mkdir(parents=True)
    (folder / 'workspace.json').write_text(json.dumps(data))
    (folder / 'scan.json').write_text(json.dumps(snapshot))
    (tmp_path / 'preferences.json').write_text(json.dumps(preferences))
    ws = Workspace(folder / 'workspace.json', root=folder.parent)
    ws.reclassify(snapshot, preferences)
    return ws


def test_machine_exclusions_belong_only_to_current_real_candidates(real_data):
    data, snapshot, preferences = real_data
    before = deepcopy(data)
    result = apply_rules(data, snapshot, preferences)
    current = {row['symbol'].removesuffix('.US') for row in snapshot['rows'] if in_pool(row)}
    for ticker, state in result['statuses'].items():
        if state['status'] == 'excluded' and state['section'] != 'hidden':
            assert ticker in current
    assert data == before
    assert apply_rules(result, snapshot, preferences) == result
    saved = persistent_workspace(result)
    assert all(s['section'] == 'hidden' for s in saved['statuses'].values() if s.get('status') == 'excluded')


def test_new_date_inherits_only_focus_and_unexpired_hidden(real_data):
    data, snapshot, _ = real_data
    day = (date.fromisoformat(snapshot['date']) + timedelta(days=1)).isoformat()
    inherited = inherit_workspace(data, day)
    expected = {t for t, s in data['statuses'].items() if s['status'] == 'focus' or is_hidden(s, day)}
    assert set(inherited['statuses']) == expected
    assert inherited['pinned'] == data['pinned']
    assert all(not any(k in s for k in ('kept_date', 'manual_discover_date'))
               for s in inherited['statuses'].values())


def test_real_focus_retains_technically_weak_members(real_data):
    data, snapshot, preferences = real_data
    inherited = inherit_workspace(data, snapshot['date'])
    focus = set(inherited['orders']['focus'])
    result = apply_rules(inherited, snapshot, preferences)
    assert set(result['orders']['focus']) == focus
    assert result['orders']['focus'] == inherited['orders']['focus']


def test_real_hidden_expires_after_seven_calendar_days(real_data):
    _, snapshot, preferences = real_data
    source = json.loads((RUNTIME / 'days/2026-10-08/workspace.json').read_text())
    assert source['statuses']['AVAH']['excluded_at'] == '2026-10-08'
    assert 'AVAH' in inherit_workspace(source, '2026-10-14')['statuses']
    assert 'AVAH' not in inherit_workspace(source, '2026-10-15')['statuses']
    assert 'AVAH' not in candidates(snapshot)
    result = apply_rules(source, snapshot, preferences)
    assert 'AVAH' not in result['statuses']


def test_saved_rules_recompute_machine_sections_without_old_identity(real_data):
    data, snapshot, preferences = real_data
    preferences = deepcopy(preferences)
    preferences['tags'] = [t for t in preferences['tags'] if tag_role(t) != 'earnings']
    result = apply_rules(data, snapshot, preferences)
    assert not any(s['status'] == 'excluded' and s['section'] != 'hidden' for s in result['statuses'].values())


def test_real_machine_rejects_pin_and_allows_hidden_release_and_focus(saved_real_workspace, real_data):
    ws = saved_real_workspace
    _, snapshot, preferences = real_data
    snapshot = deepcopy(snapshot)
    active = candidates(snapshot)
    ticker = next(t for t in ws.data['orders']['discover'] if t in active)
    next(r for r in snapshot['rows'] if r['symbol'] == ticker + '.US')['days_to_earnings'] = 5
    ws.reclassify(snapshot, preferences)
    original_rows = deepcopy(snapshot['rows'])
    with pytest.raises(ValueError):
        ws.pin_ticker(ticker, True)
    before = deepcopy(ws.data)
    ws.reload()
    assert ws.data == before  # Own file writes must not discard the in-memory projection.
    restored = Workspace(ws.path, root=ws.root)
    restored.reclassify(snapshot, preferences)
    assert ticker not in restored.data['pinned']
    assert restored.section(ticker) == 'excluded'
    assert restored.data['statuses'][ticker]['tags'] == before['statuses'][ticker]['tags']
    restored.hide_ticker(ticker)
    restored.reclassify(snapshot, preferences)
    assert json.loads(ws.path.read_text())['statuses'][ticker]['section'] == 'hidden'
    restored.move_member(ticker, 'discover', candidates(snapshot))
    restored.reclassify(snapshot, preferences)
    assert restored.section(ticker) == 'excluded'
    row = next(r for r in snapshot['rows'] if r['symbol'] == ticker + '.US')
    restored.add_ticker(ticker, classification=focus_classification(row, preferences))
    restored.reclassify(snapshot, preferences)
    assert restored.section(ticker) == 'focus'
    assert 'kept_date' not in restored.data['statuses'][ticker]
    assert snapshot['rows'] == original_rows


def test_real_publication_and_feature_scope(saved_real_workspace, real_data):
    ws = saved_real_workspace
    _, snapshot, preferences = real_data
    expected = set(ws.data['pinned']) | {t for t, s in ws.data['statuses'].items() if s['status'] == 'focus' or is_hidden(s, ws.date) or
                (s['status'] == 'discover' and s.get('manual_discover_date') == ws.date)}
    assert workspace_scope(ws.root, ws.date) == expected
    publish_day(ws.root, snapshot)
    saved = json.loads(ws.path.read_text())
    assert saved == persistent_workspace(ws.data)
    assert all(s['section'] == 'hidden' for s in saved['statuses'].values() if s.get('status') == 'excluded')
    loaded = Workspace(ws.path, root=ws.root)
    loaded.reclassify(snapshot, preferences)
    assert {t: (s['status'], s['section'], s['tags']) for t, s in loaded.data['statuses'].items()} == {
        t: (s['status'], s['section'], s['tags']) for t, s in ws.data['statuses'].items()}
    assert persistent_workspace(loaded.data) == saved


def test_real_publication_discards_legacy_annotations(saved_real_workspace, real_data):
    ws = saved_real_workspace
    _, snapshot, _ = real_data
    saved = json.loads(ws.path.read_text())
    member = next(t for t, state in saved['statuses'].items() if state['status'] == 'focus')
    machine = next(row['symbol'].removesuffix('.US') for row in snapshot['rows']
                   if row['symbol'].removesuffix('.US') not in saved['statuses'])
    former_tag = 'old-manual-label'
    annotation = {'manual_tags': [former_tag], 'manual_tags_date': ws.date}
    saved['statuses'][member]['tags'].append(former_tag)
    saved['statuses'][member].update(annotation)
    saved['statuses'][machine] = annotation
    ws.path.write_text(json.dumps(saved))

    imported = Workspace(ws.path, root=ws.root)
    assert machine not in imported.data['statuses']
    assert not imported.data['statuses'][member]['tags']
    publish_day(ws.root, snapshot)
    cleaned = json.loads(ws.path.read_text())
    assert cleaned == persistent_workspace(ws.data)


def test_real_search_pin_retains_discover_without_a_candidate(saved_real_workspace, real_data):
    ws = saved_real_workspace
    _, snapshot, preferences = real_data
    ticker = next(r['symbol'].removesuffix('.US') for r in snapshot['rows'] if not r['candidate'] and
                  r['symbol'].removesuffix('.US') not in ws.data['statuses'])
    ws.add_ticker(ticker, 'discover')
    ws.reclassify(snapshot, preferences)
    restored = Workspace(ws.path, root=ws.root)
    restored.reclassify(snapshot, preferences)
    assert restored.section(ticker) == 'discover' and ticker in restored.data['pinned']
    assert ticker in workspace_scope(ws.root, ws.date)
    tomorrow = (date.fromisoformat(ws.date) + timedelta(days=1)).isoformat()
    following = inherit_workspace(restored.data, tomorrow)
    assert ticker in workspace_scope(ws.root, tomorrow)
    rebuilt = apply_rules(following, {'date': tomorrow, 'rows': []}, preferences)
    assert rebuilt['statuses'][ticker]['status'] == 'discover'
    assert rebuilt['pinned'] == restored.data['pinned']


def test_explicit_refresh_resets_real_manual_state_like_new_day(saved_real_workspace, real_data, monkeypatch):
    """Reuse real cached data; only the copied workspace may change."""
    import asyncio
    from data_service.workbench import Workbench
    ws = saved_real_workspace
    _, snapshot, preferences = real_data
    # Candidate ETFs can be absent after underlying deduplication.
    active = candidates(snapshot)
    machine, hidden = [t for t in ws.data['orders']['discover'] if t in active][:2]
    extra = next(r['symbol'].removesuffix('.US') for r in snapshot['rows']
                 if not r['candidate'] and r['symbol'].removesuffix('.US') not in ws.data['statuses'])
    rows = {r['symbol'].removesuffix('.US'): r for r in snapshot['rows']}
    ws.move_member(machine, 'focus', candidates(snapshot), classification=focus_classification(rows[machine], preferences))
    ws.hide_ticker(hidden)
    ws.add_ticker(extra, 'discover')
    ws.pin_ticker(machine, True)
    setup = next(t['id'] for t in preferences['tags'] if tag_role(t) == 'setup')
    ws.move_ticker(machine, setup, 0)
    ws.reclassify(snapshot, preferences)
    snapshot = deepcopy(snapshot)
    next(r for r in snapshot['rows'] if r['symbol'] == machine+'.US')['days_to_earnings'] = 5
    expiry = ws.data['statuses'][hidden]['excluded_at']
    before = deepcopy(ws.data)
    expected = apply_rules(inherit_workspace(before, ws.date), snapshot, preferences)
    cached = (ws.path.parent / 'scan.json').read_bytes()
    app = Workbench(ws, ws.root.parent, RUNTIME / 'massive/daily.sqlite3',
                    lambda *_: pytest.fail('No broker is needed for List Refresh'))
    monkeypatch.setattr(app, 'list_snapshot', lambda *args, **kwargs: snapshot)
    monkeypatch.setattr('data_service.workbench.latest_completed_date', lambda _: ws.date)
    monkeypatch.setattr('data_service.workbench.build_day', lambda *a, **kw: pytest.fail('Do not rebuild ready data'))

    async def scenario():
        try:
            state = await app.action('scan', {'generate': True})
            assert state['date'] == ws.date
            assert ws.data['statuses'] == expected['statuses']
            assert ws.data['orders'] == expected['orders']
            assert ws.data['carried'] == before['carried']  # Same-day Refresh is not a new trading date.
            assert ws.data['pinned'] == before['pinned']
            assert machine in ws.data['orders']['focus']
            assert ws.section(extra) == 'discover'
            assert ws.data['statuses'][hidden]['excluded_at'] == expiry
            assert all(not any(k.startswith('manual_') for k in s) for s in ws.data['statuses'].values())
            assert (ws.path.parent / 'scan.json').read_bytes() == cached
            first = ws.path.read_bytes()
            await app.action('scan', {'generate': True})
            assert ws.path.read_bytes() == first
            assert next(r for r in app.scan_board() if r['ticker'] == machine)['earnings_warning_days'] == 5
            await app.list_action({'action': 'keep', 'ticker': machine})
            assert 'earnings_warning_days' not in next(r for r in app.scan_board() if r['ticker'] == machine)
        finally:
            await app.close()
    asyncio.run(scenario())


def test_etf_dedup_uses_final_membership_not_parent_metrics_or_tag_ids():
    from data_service.workspace import empty_workspace
    day = '2026-12-24'
    prefs = {'tags': [{'id': 'future', 'role': 'broken', 'filters': {'broken_k': {'min': 1}}}]}
    fund = dict(symbol='TSLL.US', candidate=True, etf=True)
    parent = dict(symbol='TSLA.US', candidate=False, adr_pass=True, rfl1m_rank=90)
    def classify(data, **fields):
        rows = [fund, {**parent, **fields}]
        return apply_rules(data, dict(date=day, rows=rows), prefs)

    data = classify(empty_workspace())
    assert data['orders']['discover'] == ['TSLL']
    assert classify(data, adr_pass=False)['orders']['discover'] == ['TSLL']
    assert classify(data, candidate=True)['orders']['discover'] == ['TSLA']
    assert classify(data, candidate=True, broken_k=1)['orders']['discover'] == ['TSLA']
    excluded = classify(data, candidate=True, days_to_earnings=0)
    assert excluded['orders']['excluded'] == ['TSLA'] and not excluded['orders']['discover']
    assert classify(excluded)['orders']['discover'] == ['TSLL']
    data['statuses']['TSLA'] = dict(status='excluded', section='hidden', excluded_at=day)
    assert not classify(data)['orders']['discover']
    data['statuses']['TSLA'] = dict(status='focus')
    assert not classify(data)['orders']['discover']
    data['statuses']['TSLL']['manual_discover_date'] = day
    assert classify(data)['orders']['discover'] == ['TSLL']
    data['statuses']['TSLL'] = dict(status='focus')
    assert set(classify(data)['orders']['focus']) == {'TSLL', 'TSLA'}


def test_folded_discover_projection_and_independent_pins_survive_restart(tmp_path):
    from data_service.list_rules import needs_live_data
    from data_service.workspace import empty_workspace
    tiers = ['setups','setups','etf','waiting','unknown','no-setup']
    rows = [dict(symbol=code+'.US', candidate=i<3, triage=dict(tier=tier, order=i))
            for i, (code, tier) in enumerate(zip('ABCDEF', tiers))]
    rows[3]['triage']['review'] = 'momentum'
    snapshot = dict(date='2026-12-28', rows=rows)
    prefs = {'tags':[]}
    path = tmp_path / snapshot['date'] / 'workspace.json'
    path.parent.mkdir()
    path.write_text(json.dumps(empty_workspace()))
    ws = Workspace(path)
    ws.reclassify(snapshot, prefs)
    assert ws.data['orders']['discover'] == list('ABCDEF')
    assert not needs_live_data(rows[3])
    ws.pin_ticker('D', True)
    ws.move_ticker('B', 'setups', 0, 'discover')
    with pytest.raises(ValueError, match='Automatic'):
        ws.move_ticker('E', 'setups', 0, 'discover')
    saved = json.loads(path.read_text())
    assert saved['orders']['discover'] == list('BAC')
    assert set(saved['statuses']) == set('ABC') and saved['pinned'] == ['D']
    ws.reload()
    assert ws.section('D') == 'discover'
    restored = Workspace(path)
    stamp = path.stat().st_mtime_ns
    changes = []
    restored.on_change = lambda: changes.append(restored.section('D'))
    restored.reclassify(snapshot, prefs)
    assert changes == ['discover'] and path.stat().st_mtime_ns == stamp
    assert restored.data['orders']['discover'] == list('BACDEF') and restored.data['pinned'] == ['D']
    restored.add_ticker('D', 'focus')
    restored.hide_ticker('E')
    restored.reclassify(snapshot, prefs)
    assert restored.section('D') == 'focus' and restored.section('E') == 'excluded'
    assert set(json.loads(path.read_text())['statuses']) == set('ABCDE')
