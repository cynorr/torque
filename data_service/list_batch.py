"""One Focus edit, validated against the local workspace before publishing."""
import asyncio
from copy import copy, deepcopy
import time

from .bot_data import focus_pins, local_json, period, spreads, workspace_hash
from .list_rules import apply_rules
from .paths import RuntimePaths
from .preferences import tag_role
from .scan import candidates, enrich_snapshot
from .storage import atomic_json
from .workspace import Workspace, normalize_ticker, persistent_workspace, prune_focus_sections, resolve_latest_workspace


def tickers(items):
    if not isinstance(items, list):
        raise ValueError('Expected an ordered list of tickers')
    result = [normalize_ticker(t) for t in items]
    if len(set(result)) != len(result):
        raise ValueError('Duplicate ticker')
    return result


def pin_targets(target, old, prices):
    accepted, skipped = [], {}
    verified = 0
    for ticker in target:
        status = prices[ticker + '.US']['status']
        if status in ('ok', 'wide'):
            verified += 1
        if status == 'ok':
            accepted.append(ticker)
        elif status == 'wide' or ticker not in old:
            skipped[ticker] = status
        else:
            accepted.append(ticker)
            skipped[ticker] = 'retained_unverified:' + status
    if not verified:
        raise ValueError('No target spread could be verified; pins unchanged')
    return accepted, skipped


def update_pins(app, draft, payload):
    if not isinstance(payload, dict) or set(payload) != {'operation', 'tickers'}:
        raise ValueError('Expected pin operation and tickers')
    op, target = payload['operation'], tickers(payload['tickers'])
    old = focus_pins(draft)
    if (op == 'clear' and target) or (op != 'clear' and (op not in ('add', 'remove', 'replace') or not target)):
        raise ValueError('Use clear explicitly for empty Pinned')
    if any(draft.section(t) != 'focus' for t in target):
        raise ValueError('Only Focus members can be pinned here')
    skipped = {}
    if op in ('add', 'replace'):
        now = time.time()
        if period(app.calendar, now) == 'regular':
            market = local_json(RuntimePaths(app.runtime).snapshots_dir / 'market.json')
            if market.get('instance_id') != app.instance_id:
                raise ValueError('No current Workbench quote snapshot')
            prices = spreads(market, [t + '.US' for t in target], app.calendar, now)
            target, skipped = pin_targets(target, old, prices)
            if op == 'replace' and not target:
                raise ValueError('All targets excluded; use clear explicitly')
        if op == 'add':
            target += [t for t in old if t not in target]
    elif op == 'remove':
        target = [t for t in old if t not in target]
    draft.data['pinned'] = target + [t for t in draft.data['pinned'] if draft.section(t) != 'focus']
    return skipped


def update_sections(ws, changes, preferences):
    """Replace named groups in order; leave unrelated groups and real classifications alone."""
    if not isinstance(changes, list) or not changes:
        raise ValueError('Expected named Focus sections')
    reserved = {'index', 'pinned', 'in play', 'unclassified', 'from gpt', 'from gemini'} | {
        tag['name'].casefold() for tag in preferences['tags'] if tag_role(tag) == 'setup'}
    groups = {g['name'].casefold(): g for g in ws.data.get('focus_sections', [])}
    names, assigned = set(), set()
    for change in changes:
        if not isinstance(change, dict) or set(change) != {'name', 'tickers'} or not isinstance(change['name'], str):
            raise ValueError('Expected section name and tickers')
        name = change['name'].strip()
        key = name.casefold()
        if (not name or len(name) > 24 or not name.isascii() or not name.isprintable() or key in names
                or key in reserved and key not in groups):
            raise ValueError('Use a unique English Focus section name of 1–24 printable ASCII characters')
        members = tickers(change['tickers'])
        if assigned.intersection(members):
            raise ValueError('A ticker cannot be assigned to multiple sections')
        outside = [t for t in members if ws.section(t) != 'focus']
        if outside:
            raise ValueError('Not in Focus: ' + ', '.join(outside))
        names.add(key)
        assigned.update(members)
        groups[key] = dict(name=name, tickers=members)
    for key, group in groups.items():
        if key not in names:
            group['tickers'] = [t for t in group['tickers'] if t not in assigned]
    ws.data['focus_sections'] = list(groups.values())
    prune_focus_sections(ws.data)


async def apply_batch(app, payload):
    allowed = {'action', 'mode', 'date', 'expected_hash', 'add', 'release', 'move', 'pins', 'sections', 'research_by_ticker'}
    if set(payload) - allowed or not {'add', 'release', 'move', 'pins', 'sections'}.intersection(payload):
        raise ValueError('Invalid Focus batch')
    add, release = tickers(payload.get('add', [])), tickers(payload.get('release', []))
    move = payload.get('move', {})
    research = payload.get('research_by_ticker', {})
    if not isinstance(move, dict) or not isinstance(research, dict) or not set(research) <= set(add):
        raise ValueError('Invalid move or research batch')
    moved = tickers(move.get('tickers', []))
    if set(move) - {'section', 'tickers'} or any(not isinstance(t, dict) for t in research.values()):
        raise ValueError('Invalid batch arguments')
    if set(release) & (set(add) | set(moved)) or set(moved) & set(research):
        raise ValueError('Conflicting Focus operations')
    ws, expected = app.workspace, payload.get('expected_hash')
    day = ws.date
    sources = {}

    def check():
        if (app.mode not in ('monitor', 'scan') or payload.get('mode') != app.mode or app.switching
                or app.only is not None or app.mock or app.generating or day != payload.get('date')
                or ws.date != day or app.mode == 'scan' and (app.selected_date != day or not app.has_snapshot() or app.scan_mock)
                or ws.follow_latest and resolve_latest_workspace(ws.root) != ws.path
                or expected != workspace_hash(ws) or expected != workspace_hash(Workspace(ws.path))):
            raise ValueError('Workspace changed or unavailable; read again')
        if move and (not moved or move.get('section') not in {'unclassified'} | {
                tag['id'] for tag in app.preferences['tags'] if tag_role(tag) == 'setup'}):
            raise ValueError('Invalid Focus section')
        if set(add + release + moved) & {s.removesuffix('.US') for s in app.holding_symbols()}:
            raise ValueError('Holding or order conflicts with Focus edit')
        if research:
            if app.mode != 'scan':
                raise ValueError('Research requires Scan')
            state = app.list_state()
            for ticker, token in research.items():
                sources[ticker] = app.check_research_add({'research': token}, ticker, state)

    check()
    if any(ws.section(t) != 'focus' for t in release):
        raise ValueError('Release requires current Focus membership')
    incoming = [t for t in add if ws.section(t) != 'focus']
    outside = [t for t in incoming if ws.section(t) is None]
    if outside:
        if not app.has_snapshot(day) or any(not app.daily.contains(t + '.US', day) for t in outside):
            raise ValueError('Not in local Daily')
        original = app.snapshot(day)
        updated = await asyncio.to_thread(enrich_snapshot, app.daily_path, original, app.calendar,
                                          tracked_tickers=outside, log_path=app.runtime / 'invalid_ohlc.jsonl')
        check()
        if original is not app.snapshot(day) or any(t + '.US' not in updated['feature_scope'] for t in outside):
            raise ValueError('Daily features changed or unavailable')
        if updated != original:
            atomic_json(ws.root / day / 'scan.json', updated)
            app.snapshot_cache.pop(day, None)

    # Reuse the same membership operations on a detached copy. No awaits through commit.
    draft = copy(ws)
    draft.data = deepcopy(ws.data)
    snapshot = app.list_snapshot(day, extra=incoming) if (incoming or release or moved) and app.has_snapshot(day) else None
    pool = candidates(snapshot) if snapshot else set()
    for ticker in reversed(release):
        draft._transfer(ticker, 'discover', pool)
    classifications = app.focus_classifications(incoming) if incoming else {}
    for ticker in reversed(incoming):
        if ticker in sources:
            classifications[ticker]['research_source'] = sources[ticker]
        draft._transfer(ticker, 'focus', pool, classifications[ticker])
    for ticker in reversed(moved):
        draft._place(ticker, move['section'], 0, 'focus')
    if snapshot:
        draft.data = apply_rules(draft.data, snapshot, app.preferences, day)
    if 'sections' in payload:
        update_sections(draft, payload['sections'], app.preferences)
    elif release:
        prune_focus_sections(draft.data)
    skipped = update_pins(app, draft, payload['pins']) if 'pins' in payload else {}
    check()
    if draft.data != ws.data:
        atomic_json(ws.path, persistent_workspace(draft.data))
        ws.data, ws.error = draft.data, None
        # The list stream reads groups directly. A display-only edit needs no subscription refresh.
        if incoming or release or moved or 'pins' in payload:
            ws.on_change()
    actual = Workspace(ws.path)
    if workspace_hash(actual) != workspace_hash(ws):
        raise ValueError('Workspace changed after commit; inspect before continuing')
    return dict(added=incoming, released=release, moved=moved, pinned=focus_pins(actual), skipped=skipped,
                focus_sections=actual.focus_sections(), expected_hash=workspace_hash(actual))
