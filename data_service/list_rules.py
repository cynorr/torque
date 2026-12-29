"""One daily manual queue with independent list policy and user overrides."""
from copy import deepcopy

from .additional_info.etfs import FUNDS
from .features.triage import ACTIVE, PRIORITY
from .preferences import tag_role
from .workspace import is_hidden, migrate_workspace, prune_focus_sections


def earnings_window(offset):
    return offset is not None and 0 <= offset <= 14


def focus_classification(row, preferences):
    tags = [tag['id'] for tag in preferences['tags'] if tag_role(tag) == 'earnings'
            and earnings_window(row.get('days_to_earnings'))]
    return {'tags': tags, 'section': 'unclassified'}


def in_pool(row):
    return row.get('candidate') or 'triage' in row


def needs_live_data(row):
    """A folded scan result alone grants no quote or intraday download scope."""
    return (row.get('candidate') or row.get('status') == 'focus' or row.get('pinned')
            or row.get('manual_discover_date') or 'triage' not in row)


def automatic_underlying(ticker, state, day):
    if state['status'] == 'discover' and state.get('manual_discover_date') != day:
        return FUNDS.get(ticker, {}).get('underlying')


def apply_rules(workspace, snapshot, preferences, selected_date=None):
    """Return a new workspace; only Focus joins full Monitor data and Alert scope."""
    selected_date = selected_date or snapshot['date']
    result = migrate_workspace(workspace, selected_date)
    states = result['statuses']
    previous_states = deepcopy(states)
    rows = {row['symbol'].removesuffix('.US'): row for row in snapshot['rows']}
    candidates = {ticker for ticker, row in rows.items() if in_pool(row)}
    definitions = preferences['tags']
    setup_sections = {'unclassified'} | {tag['id'] for tag in definitions if tag_role(tag) == 'setup'}
    manual_discover = {ticker for ticker, state in states.items()
                       if state.get('status') == 'discover' and state.get('manual_discover_date') == selected_date}
    discover_pool = candidates | manual_discover
    scope = discover_pool | {ticker for ticker, state in states.items()
                             if state.get('status') == 'focus' or is_hidden(state, selected_date)}
    states = result['statuses'] = {ticker: state for ticker, state in states.items() if ticker in scope}

    for ticker in sorted(scope):
        state = states.setdefault(ticker, {'status': 'discover', 'section': 'unclassified', 'status_at': selected_date})
        state.setdefault('status', 'discover')
        if is_hidden(state, selected_date):
            state['tags'] = []
            continue

        if state.get('status') == 'excluded' and state.get('section') == 'hidden':
            state.update(status='discover', section='unclassified')
            state.pop('excluded_at', None)

        row = rows.get(ticker, {})
        state['tags'] = focus_classification(row, preferences)['tags']
        negative = 'earnings' if earnings_window(row.get('days_to_earnings')) else None
        section = (row.get('triage', {}).get('tier', 'unclassified')
                   if state.get('status') != 'focus' else 'unclassified')
        manual_focus = state.get('status') == 'focus' and state.get('manual_focus_date') == selected_date

        keep_order = (state.get('section') in setup_sections if state['status'] == 'focus'
                      else section in ACTIVE and state.get('section') == section)
        if negative and not manual_focus and ticker not in manual_discover:
            state.pop('research_source', None)
            state.update(status='excluded', section=negative)
            state.pop('excluded_at', None)
            state.pop('manual_section_date', None)
        elif state.get('status') == 'excluded':
            state.update(status='discover', section=section)
            state.pop('excluded_at', None)
            state.pop('manual_section_date', None)
            state.pop('manual_focus_date', None)
        elif state.get('manual_section_date') != selected_date or not keep_order:
            state['section'] = section
            state.pop('manual_section_date', None)

        # Retained identities are Focus/Hidden; every other member belongs to today's candidates.
        if state.get('status') != 'focus' and ticker not in discover_pool:
            del states[ticker]
        else:
            state.setdefault('status_at', selected_date)

    # Use final membership (including all exclusions), never the parent's ADR or rank.
    for ticker in candidates & states.keys():
        if automatic_underlying(ticker, states[ticker], selected_date) in states:
            del states[ticker]

    # Keep explicit moves and Focus order. A fresh Discover uses the backend ranking.
    orders = {}
    for status in ('discover', 'focus', 'excluded'):
        members = {ticker for ticker, state in states.items() if state.get('status') == status}
        unchanged = [ticker for ticker in result['orders'].get(status, []) if ticker in members and
                     previous_states.get(ticker, {}).get('status') == status and
                     previous_states.get(ticker, {}).get('section') == states[ticker].get('section')]
        if status == 'focus':
            unchanged = [t for t in result['orders'].get(status, []) if t in members]
        incoming = sorted(members - set(unchanged))
        order = incoming + unchanged
        if status == 'discover':
            manual = {states[t]['section'] for t in order if states[t].get('manual_section_date') == selected_date}
            def queue_key(t):
                section = states[t]['section']
                rank = rows.get(t, {}).get('triage', {}).get('order', 0)
                return PRIORITY.get(section, -1), 0 if section in manual else rank
            order.sort(key=queue_key)
        orders[status] = order
    result['orders'] = orders
    result['pinned'] = [ticker for ticker in result['pinned'] if ticker in states and
                        (previous_states.get(ticker, {}).get('status') in (None, states[ticker].get('status')))]
    prune_focus_sections(result)
    return result
