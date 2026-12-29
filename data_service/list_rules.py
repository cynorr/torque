"""Pure daily Tag matching and three-list classification; no market-data requests."""
from copy import deepcopy
import math

from .additional_info.etfs import FUNDS
from .preferences import tag_role
from .workspace import is_hidden, migrate_workspace, prune_focus_sections

NEGATIVE_ROLES = ('earnings', 'broken', 'extended', 'under50')


def matches_filters(row, filters):
    """Active bounds are inclusive unless maxExclusive is set."""
    for key, rule in filters.items():
        if not any(bound in rule for bound in ('min', 'max', 'values')):
            continue
        value = row.get(key)
        if value is None:
            return False
        if 'values' in rule:
            if value not in rule['values']:
                return False
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            return False
        if 'min' in rule and value < rule['min']:
            return False
        if 'max' in rule and (value >= rule['max'] if rule.get('maxExclusive') else value > rule['max']):
            return False
    return True


def active_tag(tag):
    return any(any(bound in rule for bound in ('min', 'max', 'values'))
                                        for rule in tag.get('filters', {}).values())


def matched_tags(row, definitions):
    return [tag for tag in definitions
            if active_tag(tag) and matches_filters(row, tag['filters'])]


def focus_classification(row, preferences):
    matched = matched_tags(row, preferences['tags'])
    return {'tags': [tag['id'] for tag in matched],
            'section': next((tag['id'] for tag in matched if tag_role(tag) == 'setup'), 'unclassified')}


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
    candidates = {ticker for ticker, row in rows.items() if row.get('candidate')}
    definitions = preferences['tags']
    setup_sections = {'unclassified'} | {tag['id'] for tag in definitions if tag_role(tag) == 'setup'}
    manual_discover = {ticker for ticker, state in states.items()
                       if state.get('status') == 'discover' and state.get('manual_discover_date') == selected_date}
    scope = candidates | manual_discover | {ticker for ticker, state in states.items()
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
        matched = matched_tags(row, definitions)
        state['tags'] = [tag['id'] for tag in matched]
        potential = [tag['id'] for tag in matched if tag_role(tag) == 'setup']
        negative = next((role for role in NEGATIVE_ROLES if any(tag_role(tag) == role for tag in matched)), None)
        manual_focus = state.get('status') == 'focus' and state.get('manual_focus_date') == selected_date

        if negative and not manual_focus and ticker not in manual_discover:
            state.pop('research_source', None)
            state.update(status='excluded', section=negative)
            state.pop('excluded_at', None)
            state.pop('manual_section_date', None)
        elif state.get('status') == 'excluded':
            state.update(status='discover', section=potential[0] if potential else 'unclassified')
            state.pop('excluded_at', None)
            state.pop('manual_section_date', None)
            state.pop('manual_focus_date', None)
        elif state.get('manual_section_date') != selected_date or state.get('section') not in setup_sections:
            state['section'] = potential[0] if potential else 'unclassified'
            state.pop('manual_section_date', None)

        # Retained identities are Focus/Hidden; every other member belongs to today's candidates.
        if state.get('status') != 'focus' and ticker not in candidates | manual_discover:
            del states[ticker]
        else:
            state.setdefault('status_at', selected_date)

    # Use final membership (including all exclusions), never the parent's ADR or rank.
    for ticker in candidates & states.keys():
        if automatic_underlying(ticker, states[ticker], selected_date) in states:
            del states[ticker]

    # Moved/new members lead their section; unchanged members retain manual order.
    orders = {}
    for status in ('discover', 'focus', 'excluded'):
        members = {ticker for ticker, state in states.items() if state.get('status') == status}
        unchanged = [ticker for ticker in result['orders'].get(status, []) if ticker in members and
                     previous_states.get(ticker, {}).get('status') == status and
                     previous_states.get(ticker, {}).get('section') == states[ticker].get('section')]
        incoming = sorted(members - set(unchanged))
        orders[status] = incoming + unchanged
    result['orders'] = orders
    result['pinned'] = [ticker for ticker in result['pinned'] if ticker in states and
                        (previous_states.get(ticker, {}).get('status') in (None, states[ticker].get('status')))]
    prune_focus_sections(result)
    return result
