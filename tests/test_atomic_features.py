"""Manual scan fact contracts, independent of membership and action policy."""
from types import SimpleNamespace

import pytest

from data_service.features.facts import (interaction, levels, lows, pivots, recent_high, segment, tightness)


def test_two_right_bars_strict_pivots_recovery_and_undercut():
    prices = [12, 11, 8, 11, 12, 7, 11, 12, 9, 13, 12]
    dates = list(range(1, 15))
    assert pivots(prices[:-1]) == [2, 5]
    assert lows(prices[:-1], dates, 0)['pair'] == 'LL'
    current = lows(prices, dates, 0)
    assert current['valid'] and current['points'][-1] == dict(day=9, confirmed=11, price=9)
    pierced = lows(prices+[8.9], dates, 0)
    assert not pierced['valid'] and pierced['undercut'] == 12
    assert not lows(prices, dates, 5)['valid']
    assert pivots([2, 2, 1, 1, 2]) == []
    assert lows([3, 2, 1, 2, 3, 1, 2, 3], dates, 0)['pair'] == 'Equal'


def test_recent_high_excludes_event_day_and_preserves_ten_day_old_high():
    dates = list(range(267))
    high = [10.]*267
    assert recent_high(high, dates, 10, 1, 266)['hit'] is None
    assert recent_high(high, dates, 10, 1, 267)['hit'] is False
    high[-11] = 12
    event = recent_high(high, dates, 9, 2, 267)
    assert event == dict(hit=True, day=256, price=12, age=10, distance=1.5)
    assert recent_high(high, dates, 9, 2, 263)['hit']
    assert recent_high(high, dates, 9, 2, 252)['visible']['day'] == 256
    high[-16], high[-11] = 12, 10
    assert recent_high(high, dates, 10, 1, 267)['hit'] is False


def test_prior_high_does_not_move_to_observation_and_uses_strictly_earlier_low():
    dates = list(range(90))
    high, low, close = [12.]*90, [10.]*90, [11.]*90
    high[85], high[-1], low[85] = 14, 18, 5
    close[-1] = 14
    s = segment(high, low, close, dates, 90)
    assert (s['start'], s['peak'], s['age'], s['high']) == (84, 85, 4, 14)
    assert s['depth'] == 100 and s['state'] == 'active'
    close[-2] = 14.01
    assert segment(high, low, close, dates, 90)['cleared'] == 88
    assert segment(high, low, close, dates, 85)['state'] == 'unknown'
    high[85], high[20] = 12, 13
    assert segment(high, low, close, dates, 90)['state'] == 'absent'
    high[25] = 14
    assert segment(high, low, close, dates, 90)['state'] == 'unknown'


def test_tightness_never_mixes_pre_peak_bars():
    h, l, tr = [40]*6+[11]*4, [1]*6+[10]*4, [10]*5+[2]*5
    assert tightness(h, l, tr, 4, 2) == dict(width3=.5, width5=None, last_tr=None, prev_tr=None)
    assert tightness(h, l, tr, 10, 2)['prev_tr'] == 10
    assert lows(l, list(range(10)), 0)['block'] is None


@pytest.mark.parametrize('prices, expected, lost, reclaimed', [
    ([98, 99, 101], False, None, 3),
    ([99, 101, 99], False, 3, None),
    ([101, 100, 99], False, 3, None),
    ([102, 101, 100.1], True, None, None),
    ([99, 101, 102], True, None, 2),
])
def test_ordered_events(prices, expected, lost, reclaimed):
    result = interaction(prices, [98, 99, 99], [100]*3, [1, 2, 3], 0)
    assert (result['approaching'], result['lost'], result['reclaimed']) == (expected, lost, reclaimed)


def test_level_polarity_avwap_missing_gap_fill_and_pivot_breakout():
    high, low, close = [99.]*70, [95.]*70, [97.]*70
    high[52] = 99.7
    high[60:], low[60:], close[60:] = [101.]*10, [99.6]*10, [100.]*10
    dates = [str(i) for i in range(70)]
    bars = [SimpleNamespace(turnover=1002, volume=10) for _ in dates]
    def calculate():
        return levels(bars, high, low, close, dates, {'start':'12','peak':'36'}, {}, 1)
    result = calculate()
    below = {p['source'] for p in result['points'] if p['side'] == 'below'}
    assert below == {'Gap', 'Prior High'}
    assert all(p['side'] == 'above' and p['price'] == pytest.approx(100.2)
               for p in result['points'] if p['family'] == 'avwap')
    bars[12].turnover = None
    low[-1] = 99
    close[-1] = 99.5
    result = calculate()
    assert result['missing'] == ['Run AVWAP']
    assert [p['source'] for p in result['points']] == ['Peak AVWAP']
    close[-1] = 100.2
    assert calculate()['points'][0]['side'] == 'contact'


def test_year_high_truncation_visible_history_and_interior_gaps():
    from data_service.features.facts import high_context
    highs = [200, 100] + [90]*251
    dates = list(range(len(highs)))
    assert high_context(highs, dates, 75, 252) == dict(day=1, price=100, drawdown=25, sessions=252)
    assert high_context(highs, dates, 75, 251) is None
    assert high_context(highs[:60], dates[:60], 75, 60)['sessions'] == 60


def test_gap_window_on_short_history_has_no_duplicate_or_wrapped_events():
    high, low, close = [11.]*45+[21.]*5, [9.]*45+[19.]*5, [10.]*45+[20.]*5
    bars = [SimpleNamespace(turnover=1002, volume=10) for _ in high]
    result = levels(bars, high, low, close, list(range(50)), {'start': 12, 'peak': 36}, {}, 1)
    assert [p['day'] for p in result['points'] if p['source']=='Gap'] == [45]
