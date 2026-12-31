"""Workspace, background data preparation and application modes."""
from __future__ import annotations

import asyncio
import json
import logging
import sqlite3
import time
import uuid
from datetime import date, datetime
from copy import deepcopy
from functools import partial

from . import alpaca
from .scan_intraday import ScanIntraday
from .calendar import TradingCalendar, ET, INTRADAY
from .massive.daily import target_date
from .massive.history import MassiveDaily, latest_completed_date
from .paths import RuntimePaths
from .research_list import published_research, project_research
from .preferences import INITIAL_PREFERENCES, validate_display, validate_preferences
from .scan import board_row, candidates, previous_candidates, read_snapshot, build_day, publish_day, workspace_scope, enrich_snapshot
from .chart_cache import volume_mode
from .market import MarketService
from .workspace import can_keep, derive_day_view, normalize_ticker
from .snapshots import holdings_snapshot, market_snapshot, publish_snapshot, stream_snapshot
from .bot_data import stream_spreads, stamp
from .storage import atomic_json
from .additional_info import AdditionalInfo
from .alerts import AlertEngine
from .alerts.engine import symbol_key
from .alerts.sound import AlertSound
from .list_batch import apply_batch
from .list_rules import apply_rules, automatic_underlying, earnings_window, focus_classification, in_pool, needs_live_data
from .features.triage import ACTIVE
from .features.events import days_to_earnings

log = logging.getLogger(__name__)


def index_symbol(ticker):
    return '.IXIC.US' if ticker == 'IXIC' else normalize_ticker(ticker) + '.US'


class Workbench:
    def __init__(self, workspace, runtime, daily_path, broker_factory, *, calendar=None, mock=False, only=None,
                 pipeline=None, bars_path=None, sound=None, additional_info=None, schwab_factory=None, review=None,
                 review_error=None):
        self.workspace, self.runtime, self.daily_path = workspace, runtime, daily_path
        self.broker_factory, self.calendar = broker_factory, calendar or TradingCalendar()
        self.mock, self.only = mock, only
        self.bars_path = bars_path or RuntimePaths(runtime).bars_db
        self.pipeline = pipeline if not mock and only is None else None
        self.pipeline_task = None
        self.scan_history = ScanIntraday(RuntimePaths(runtime), self.calendar) if not mock and only is None else None
        self.review, self.review_task = review, None
        self.review_error = review_error
        self.daily = review.daily if review else MassiveDaily(daily_path, self.calendar)
        self.massive_minute, self.massive_target = None, None
        self.mode, self.market, self.market_task = 'scan', None, None
        self.schwab = schwab_factory() if schwab_factory and not mock and only is None else None
        if self.schwab:
            self.schwab.reference = self.trade_reference
            self.schwab.review = self.review
        self.schwab_task = None
        self.snapshot_tasks = []
        self.discover_eligible = set()
        self.returned_exits = {}
        self.focus = ('', '5m')
        self.instance_id = self.run_id = uuid.uuid4().hex
        self.started_at = int(time.time())
        self.selected_date = self.latest_date = workspace.date
        self.snapshot_cache, self.previous_cache = {}, {}
        self.switching = self.generating = False
        self.preferences_path = runtime / 'preferences.json'
        self.additional = additional_info or AdditionalInfo(RuntimePaths(runtime).additional_info_dir, enabled=False)
        self.additional_task = None
        self.earnings_day = datetime.fromtimestamp(self.additional.now(), ET).date()
        self.additional.on_earnings_change = self.earnings_changed
        self.preferences = validate_preferences(json.loads(self.preferences_path.read_text()) if self.preferences_path.exists() else deepcopy(INITIAL_PREFERENCES))
        self.index_path = runtime / 'index.json'
        self.indices = json.loads(self.index_path.read_text()) if self.index_path.exists() else ['IXIC', 'QQQ']
        if (not isinstance(self.indices, list) or any(normalize_ticker(t) != t for t in self.indices)
                or len(set(self.indices)) != len(self.indices)):
            raise ValueError('Invalid Index list')
        self.list_context = self._list_context()
        self.sound = sound if sound is not None else AlertSound() if not mock and only is None else None
        self.alerts = AlertEngine(RuntimePaths(runtime).alerts_db, self.calendar, sound=self.sound) if only is None else None
        workspace.on_change = self.workspace_changed
        self.workspace_changed()

    def refresh_list_quotes(self):
        if self.market:
            symbols = [row['symbol'] for row in self.scan_board(self.workspace.date)
                       if needs_live_data(row)] if (
                not self.mock and self.only is None) else []
            self.market.update_quote_symbols(symbols)

    def sold_candidate(self, row):
        return row['kind'] == 'sold' and not row['orders'] and row['ticker'] in self.discover_eligible

    def refresh_alert_scope(self):
        now = int(self.market.now()) if self.market else int(time.time())
        account_rows = self.schwab.portfolio_rows(now) if self.schwab else []
        account_symbols = {row['symbol'] for row in account_rows}
        focus = {t.symbol for t in self.workspace.tickers()}
        if self.schwab:
            self.schwab.subscribe(focus | account_symbols)
        if self.market:
            self.market.update_holdings(sorted(account_symbols))
            if self.market.intraday:
                open_symbols = self.schwab.held_symbols() if self.schwab else set()
                entries = {row['symbol'] for row in account_rows if row['kind'] == 'entry'}
                blocked = {row['symbol'] for row in account_rows if not self.sold_candidate(row)}
                sold = {row['symbol'] for row in account_rows if row['kind'] == 'sold'}
                self.market.intraday.scope((focus - blocked) | entries, open_symbols, sold)
        if self.alerts:
            known = self.schwab is None or self.schwab.runtime.state.account_updated_at is not None
            self.alerts.maintain(focus, known, holdings=account_symbols)

    def schwab_state(self):
        if not self.schwab:
            return None
        now = int(self.market.now()) if self.market else int(time.time())
        quotes = {symbol: self.market.quote(symbol, now) for symbol in self.schwab.symbols(now)} if self.market else {}
        return self.schwab.state(now, quotes, self.calendar)

    def alert_state(self):
        return self.alerts.state() if self.alerts else {'revision': 0, 'alerts': [], 'unread': [], 'paused_auto_symbols': [], 'eligible_symbols': [],
                'scope_known': True, 'sound': {'enabled': False, 'error': None, 'playing': []}, 'error': None}

    def focus_classifications(self, tickers):
        value = self.workspace.date
        snapshot = self.list_snapshot(value, extra=tickers) if self.has_snapshot(value) else {'rows': []}
        rows = {row['symbol'].removesuffix('.US'): row for row in snapshot['rows']}
        return {ticker: focus_classification(rows.get(ticker, {}), self.preferences) for ticker in tickers}

    def _list_context(self):
        states = self.workspace.data['statuses']
        return (self.workspace.date, frozenset(ticker for ticker, state in states.items() if state.get('status') == 'focus'))

    async def prepare_lists(self):
        """Refresh saved classifications from local Daily; never download on reads."""
        value = self.workspace.date
        if not self.has_snapshot(value):
            return
        if self.daily_path.is_file():
            await self.enrich_lists(value, workspace_scope(self.workspace.root, value))
        if self.workspace.date == value:
            self.workspace.reclassify(self.list_snapshot(value), self.preferences)

    async def enrich_lists(self, value, tracked, *, research_add=None):
        snapshot = self.snapshot(value)
        updated = await asyncio.to_thread(enrich_snapshot, self.daily_path, snapshot, self.calendar,
                                          tracked_tickers=tracked, log_path=self.runtime / 'invalid_ohlc.jsonl')
        if research_add:
            ticker = normalize_ticker(research_add['ticker'])
            self.check_research_add(research_add, ticker, self.list_state())
            if ticker + '.US' not in updated['feature_scope']:
                raise ValueError('Daily features unavailable for this recommendation')
        if updated != snapshot:
            atomic_json(self.workspace.root / value / 'scan.json', updated)
            self.snapshot_cache.pop(value, None)

    def earnings_changed(self):
        self.earnings_day = datetime.fromtimestamp(self.additional.now(), ET).date()
        self.workspace_changed()

    def workspace_changed(self):
        self.discover_eligible = set()
        if self.only is None and self.has_snapshot(self.workspace.date):
            snapshot = self.list_snapshot(self.workspace.date)
            if self.workspace.reclassify(snapshot, self.preferences):
                return  # The save callback publishes the completed classification.
            # Retained and manually added Focus members may not qualify for Discover.
            self.discover_eligible = {
                row['symbol'].removesuffix('.US') for row in snapshot['rows']
                if row.get('candidate') and not earnings_window(row.get('days_to_earnings'))
                and self.workspace.section(row['symbol'].removesuffix('.US')) in ('focus', 'discover')}
        if self.review:
            self.review.read_focus()
        context = self._list_context()
        if context != self.list_context:
            self.list_context = context
            self.run_id = uuid.uuid4().hex
        if self.selected_date == self.latest_date:
            self.selected_date = self.workspace.date
        self.latest_date = self.workspace.date
        if self.market:
            tickers = self.workspace.tickers()
            if self.only:
                wanted = {symbol if symbol.endswith('.US') else symbol + '.US' for symbol in self.only}
                tickers = [ticker for ticker in tickers if ticker.symbol in wanted]
            if self.only is None and not self.mock:
                self.market.update_indices([index_symbol(t) for t in self.indices])
            self.market.update_tickers(tickers)
        self.refresh_alert_scope()
        self.refresh_list_quotes()

    def check_mode(self, mode):
        if mode not in ('scan', 'monitor', 'review') or mode == 'review' and self.review is None:
            raise ValueError('Mode unavailable for this session')
        if self.mock and mode != 'scan':
            raise ValueError('Scan Mock only supports Scan mode')

    async def switch_mode(self, mode):
        self.check_mode(mode)
        if self.switching:
            raise ValueError('Mode switch in progress')
        if mode == self.mode:
            return self.list_state()
        self.switching = True
        try:
            if mode == 'monitor':
                self.start_market()
            elif self.mock:
                # Scan Mock never starts live market data.
                await self.stop_market()
            self.mode = mode
            if self.review and mode != 'review':
                self.review.keep_active('')
            self.refresh_alert_scope()
            self.refresh_list_quotes()
            self.run_id = uuid.uuid4().hex
            first = next(iter(self.symbols), '')
            state = self.list_state()
            daily_only = mode == 'scan' and ('intraday_revisions' not in state or first.startswith('index:'))
            self.focus = first, '1d' if daily_only else state.get('default_timeframe', '1h')
            return state
        finally:
            self.switching = False

    def start_market(self):
        if self.market is not None:
            return
        tickers = self.workspace.tickers()
        if self.only:
            wanted = {s if s.endswith('.US') else s + '.US' for s in self.only}
            tickers = [t for t in tickers if t.symbol in wanted]
        broker = self.broker_factory({ticker.symbol for ticker in tickers})
        self.market = MarketService(tickers, self.runtime, broker, self.calendar, bars_path=self.bars_path,
                                   alerts=self.alerts, intraday=self.only is None)
        self.market.workspace = self.workspace
        self.market.spreads = self.monitor_spreads
        self.workspace_changed()
        self.market_task = asyncio.create_task(self.market.run())

    async def start_background(self):
        if not self.mock:
            self.start_market()
        if self.only is None:
            try:
                await self.prepare_lists()
            except (OSError, ValueError, sqlite3.Error):
                self.workspace.error = 'Could not refresh List from local Daily'
                log.warning('Local List preparation failed; keeping the saved workspace')
        if self.pipeline and self.pipeline_task is None:
            self.start_massive()
        if self.schwab and self.schwab_task is None:
            self.schwab_task = asyncio.create_task(self.schwab.run(self.account_changed))
            self.refresh_alert_scope()
        if self.additional_task is None:
            self.additional_task = asyncio.create_task(self.additional.run())

        if not self.mock and self.only is None and not self.snapshot_tasks:
            directory = RuntimePaths(self.runtime).snapshots_dir
            collect = partial(market_snapshot, schwab=self.schwab, instance_id=self.instance_id)
            self.snapshot_tasks.append(asyncio.create_task(
                publish_snapshot(directory / 'market.json', collect, self.market)))
            if self.schwab:
                self.snapshot_tasks.append(asyncio.create_task(
                    publish_snapshot(directory / 'holdings.json', partial(holdings_snapshot, market=self.market), self.schwab)))

    def start_massive(self):
        if self.pipeline_task is None or self.pipeline_task.done():
            self.pipeline_task = asyncio.create_task(self.prepare_massive())
        return self.pipeline_task

    async def prepare_massive(self):
        await self.pipeline.run(on_publish=self.scan_published, on_daily=self.daily.refresh)
        state = self.pipeline.state()
        self.massive_target = date.fromisoformat(state['target_date'])
        if (state['ready'] and self.scan_history and self.runtime.resolve() == alpaca.ROOT.parent
                and alpaca.main_checkout()
                and self.workspace.date == state['features']['date'] and self.has_snapshot(self.workspace.date)
                and not self.snapshot(self.workspace.date)['mock']):
            holdings = self.holding_symbols()
            board = self.scan_board(self.workspace.date, holdings=holdings)
            eligible = [r for r in board if r['status'] in ('discover', 'focus')]
            core = {r['symbol'] for r in eligible if needs_live_data(r)}
            extra = {r['symbol'] for r in eligible}
            research = self.scan_research(board, holdings, charts_only=True, value=self.workspace.date)
            if research:
                extra.update(r['symbol'] for r in research['rows'] if r['membership'] != 'excluded')
            await self.scan_history.prepare(core, extra - core, self.massive_target)
        if self.review:
            await self.run_review(self.review.prepare, self.massive_target)

    async def run_review(self, operation, *args):
        try:
            await operation(*args)
        except Exception as error:
            log.exception('Review background task failed')
            self.review.error = str(error) if isinstance(error, ValueError) else 'Could not prepare Review history'
            self.review.more = False
            self.review.changed()

    def schedule_massive(self):
        minute = int(time.time()) // 60
        if minute != self.massive_minute:
            self.massive_minute = minute
            if target_date(self.calendar) != self.massive_target:
                self.start_massive()
        if self.review_task and self.review_task.done():
            self.review_task.result()
            self.review_task = None
        if (self.review and self.review_task is None and self.pipeline_task.done() and not self.scan_history.loading
                and self.review.target and self.review.more and not self.review.error):
            self.review_task = asyncio.create_task(self.run_review(self.review.fill_next))

    def scan_published(self, *_):
        # reload follows a new day only when the user was already following latest.
        self.workspace.reload()
        self.snapshot_cache.clear()
        if not self.pipeline:
            self.daily.refresh()
        self.previous_cache.clear()
        if self.has_snapshot(self.workspace.date):
            self.workspace.reclassify(self.list_snapshot(self.workspace.date), self.preferences)
        self.refresh_list_quotes()
        self.run_id = uuid.uuid4().hex

    async def stop_market(self):
        if self.market_task:
            self.market_task.cancel()
            await asyncio.gather(self.market_task, return_exceptions=True)
            self.market_task = None
        if self.market:
            await self.market.broker.aclose()
            self.market.store.close()
            self.market = None

    def account_changed(self):
        if self.schwab.runtime.state.account_updated_at:
            now = int(self.market.now()) if self.market else int(time.time())
            # Don't undo a user's Release on each account refresh. A later exit is a new event.
            exits = {row['ticker']: max(e['time'] for e in row['sold_today']['executions'])
                     for row in self.schwab.portfolio_rows(now) if self.sold_candidate(row)}
            incoming = [ticker for ticker, stamp in exits.items() if self.returned_exits.get(ticker) != stamp]
            if incoming:
                try:
                    self.workspace.restore_focus(incoming)
                except OSError:
                    log.warning('Could not restore closed positions to Focus')
                else:
                    self.returned_exits.update(exits)
        self.refresh_alert_scope()

    async def close(self):
        for task in self.snapshot_tasks:
            task.cancel()
        await asyncio.gather(*self.snapshot_tasks, return_exceptions=True)
        self.snapshot_tasks.clear()
        if self.schwab_task:
            self.schwab_task.cancel()
            await asyncio.gather(self.schwab_task, return_exceptions=True)
            self.schwab_task = None
        if self.schwab:
            await self.schwab.runtime.close()
        if self.additional_task:
            self.additional_task.cancel()
            await asyncio.gather(self.additional_task, return_exceptions=True)
            self.additional_task = None
        if self.pipeline_task:
            self.pipeline_task.cancel()
            await asyncio.gather(self.pipeline_task, return_exceptions=True)
            self.pipeline_task = None
        if self.scan_history and self.scan_history.task:
            self.scan_history.stop.set()
            self.scan_history.task.cancel()
            await asyncio.gather(self.scan_history.task, return_exceptions=True)
        if self.review_task:
            self.review_task.cancel()
            await asyncio.gather(self.review_task, return_exceptions=True)
            self.review_task = None
        if self.pipeline:
            await self.pipeline.close()
        if self.review:
            self.review.close()
        await self.stop_market()
        if self.sound:
            await self.sound.close()
        if self.alerts:
            self.alerts.close()

    async def run(self):
        while True:
            if datetime.fromtimestamp(self.additional.now(), ET).date() != self.earnings_day:
                self.earnings_changed()
            self.refresh_alert_scope()
            for name, task in (('Market', self.market_task),):
                if task and task.done():
                    task.result()
                    raise RuntimeError(f'{name} task stopped unexpectedly')
            if self.pipeline_task and self.pipeline_task.done():
                self.pipeline_task.result()
            if self.pipeline:
                self.schedule_massive()
            await asyncio.sleep(.2)

    def has_snapshot(self, value=None):
        return (self.workspace.root / (value or self.selected_date) / 'scan.json').is_file()

    def snapshot(self, value=None):
        value = value or self.selected_date
        path = self.workspace.root / value / 'scan.json'
        signature = path.stat().st_mtime_ns
        cached = self.snapshot_cache.get(value)
        if cached is None or cached[0] != signature:
            self.snapshot_cache[value] = signature, read_snapshot(self.workspace.root, value)
            if cached:
                self.run_id = uuid.uuid4().hex
        return self.snapshot_cache[value][1]

    def list_snapshot(self, value, *, extra=()):
        snapshot = self.snapshot(value)
        if value != self.workspace.date:
            return snapshot
        today = datetime.fromtimestamp(self.additional.now(), ET).date()
        rows = {row['symbol']: row for row in snapshot['rows']}
        symbols = {symbol for symbol, row in rows.items() if in_pool(row)}
        symbols.update(ticker + '.US' for ticker in self.workspace.data['statuses'])
        symbols.update(ticker + '.US' for ticker in self.workspace.data['pinned'])
        symbols.update(ticker + '.US' for ticker in extra)
        for symbol in sorted(symbols):
            event = self.additional.next_earnings(symbol, today.isoformat())
            rows[symbol] = {**rows.get(symbol, {'symbol': symbol, 'candidate': False}),
                            'days_to_earnings': days_to_earnings(event['date'] if event else None, today)}
        return {**snapshot, 'rows': list(rows.values())}

    def scan_board(self, value=None, *, holdings=()):
        value = value or self.selected_date
        if not self.has_snapshot(value):
            return []
        snapshot = self.list_snapshot(value)
        data = self.workspace.data if value == self.workspace.date else apply_rules(
            json.loads((self.workspace.root / value / 'workspace.json').read_text()), snapshot, self.preferences)
        prior = previous_candidates(self.workspace.root, value) if value != self.selected_date else self.previous()
        view = derive_day_view(value, candidates(snapshot), prior, data)
        rows = {row['symbol']: row for row in snapshot['rows']}
        pins = {ticker: index for index, ticker in enumerate(data.get('pinned', []))}
        blocked = {symbol.removesuffix('.US') for symbol in holdings}
        result = []
        for group, members in view.as_dict()['lists'].items():
            for index, ticker in enumerate(members):
                symbol = ticker + '.US'
                state = view.statuses[ticker]
                if blocked and ticker not in pins and automatic_underlying(ticker, state, value) in blocked:
                    continue
                row = rows.get(symbol, {})
                summary = board_row(row, snapshot.get('market_counts', {}), snapshot.get('peer_counts', {}))
                offset = row.get('days_to_earnings')
                if (can_keep(group, ticker in pins) and earnings_window(offset)
                        and state.get('kept_date') != value):
                    summary['earnings_warning_days'] = offset
                result.append({**summary, **state, 'symbol': symbol, 'ticker': ticker,
                               'status': group, 'order_index': index,
                               'pinned': ticker in pins, 'pin_index': pins.get(ticker),
                               'is_new': row.get('triage', {}).get('new', False) if 'triage' in row else ticker in view.new})
        return result

    def focus_board(self):
        local = {row['symbol']: row for row in self.scan_board(self.workspace.date)}
        result = []
        for row in self.market.board() if self.market else []:
            state = self.workspace.data['statuses'].get(row['ticker'], {})
            result.append({**local.get(row['symbol'], {}), **state, **row,
                           'section': state.get('section', 'unclassified'), 'tags': state.get('tags', [])})
        return result

    def previous(self):
        if self.selected_date not in self.previous_cache:
            self.previous_cache[self.selected_date] = previous_candidates(self.workspace.root, self.selected_date)
        return self.previous_cache[self.selected_date]

    @property
    def symbols(self):
        return self.mode_symbols(self.mode)

    def mode_symbols(self, mode):
        if mode == 'review':
            return sorted(self.review.symbols)
        if mode == 'monitor':
            if not self.market:
                return []
            return list(dict.fromkeys([t.symbol for t in self.market.tickers] + self.market.holdings_symbols + list(self.index_targets())))
        holdings = self.holding_symbols()
        board = self.scan_board(holdings=holdings)
        research = self.scan_research(board, holdings, charts_only=True)
        return list(dict.fromkeys(row['symbol'] for row in board + (research['rows'] if research else []))) + list(self.index_targets())

    def index_targets(self):
        if not self.market or self.only is not None or self.mock:
            return {}
        # Keep reference charts distinct even when the same ETF is also held or in Focus.
        return {'index:' + t: index_symbol(t) for t in self.indices}

    def index_board(self, mode, now):
        rows = []
        for i, (key, symbol) in enumerate(self.index_targets().items()):
            row = dict(symbol=key, ticker=key[6:], status='index', section='index', order_index=i)
            if mode == 'monitor':
                row['quote'] = self.market.quote(symbol, now)
            else:
                bars = self.market.charts.closed(symbol, '1d')[1]
                cutoff = self.index_cutoff()
                if bars and bars[-1]['time'] >= cutoff:
                    row['close'] = next((b['close'] for b in reversed(bars) if b['time'] == cutoff), None)
            rows.append(row)
        return rows

    def index_cutoff(self):
        return int(datetime.fromisoformat(self.selected_date).replace(tzinfo=ET).timestamp())

    def index_target(self, key):
        symbol = self.index_targets().get(key)
        if not symbol:
            raise ValueError('Ticker is outside Index list')
        return symbol

    def index_view(self, key, tf, mode, revisions=None, *, only=False):
        symbol = self.index_target(key)
        if mode == 'monitor':
            return {**self.market.view(symbol, tf, revisions, only=only), 'symbol': key,
                    'run_id': self.run_id, 'history_id': self.history_id(mode)}
        if tf not in ('1d', *INTRADAY):
            raise ValueError('Invalid Index period')
        periods = (tf,) if only or tf == '1d' else ('1d', tf)
        parts = {period: self.index_part(symbol, period, (revisions or {}).get(period)) for period in periods}
        return self.scan_view(key, tf, self.selected_date, parts)

    def index_part(self, symbol, tf, known_revision):
        revision, bars, base, _ = self.market.charts.closed(symbol, tf)
        grid = self.calendar.grid(date.fromisoformat(self.selected_date), tf)
        if not grid:
            raise ValueError('Invalid Index session')
        cutoff = grid[-1][0]
        chart = dict(revision=revision, active=None, indicator_preview={},
                     **({'volume_mode': 'shares'} if volume_mode(symbol) == 'shares' else {}))
        if known_revision != revision:
            chart['bars'] = [b for b in bars if b['time'] <= cutoff]
            chart['indicators'] = {name: [p for p in series if p['time'] <= cutoff]
                                   for name, series in base['series'].items()}
        warning = None if any(b['time'] == cutoff for b in reversed(bars)) else 'Index history unavailable for this date'
        return chart, None, warning

    def holding_symbols(self):
        now = int(self.market.now()) if self.market else int(time.time())
        return [row['symbol'] for row in self.schwab.portfolio_rows(now)
                if not self.sold_candidate(row)] if self.schwab else []

    def scan_research(self, board, holdings, *, charts_only=False, value=None):
        value = value or self.selected_date
        if self.only is not None or self.mock or (self.has_snapshot(value) and self.snapshot(value)['mock']):
            return None
        current = value == self.workspace.date
        publication = published_research(RuntimePaths(self.runtime).research_dir, self.calendar, value, current)
        ready = self.has_snapshot(value)
        if current and not ready:
            board = [dict(state, symbol=ticker + '.US') for ticker, state in self.workspace.data['statuses'].items()]
        rows = self.snapshot(value)['rows'] if ready and not charts_only else []
        version = f'{value}/{self.run_id}/{self.workspace.path.stat().st_mtime_ns}' if current and ready else ''
        return project_research(publication, board, rows, holdings, version, current and ready)

    @staticmethod
    def check_research_add(payload, ticker, state):
        research = state.get('research')
        token = payload['research']
        eligible = {row['source'] for row in research['rows'] if row['ticker'] == ticker and row['can_add']} if research else set()
        if (not research or not state['editable'] or not isinstance(token, dict)
                or token.get('version') != research['version']
                or not any(r['run_id'] == token.get('run_id') and r['source'] == token.get('source')
                           for r in research['reports'])
                or token.get('source') not in eligible):
            raise ValueError('Research or list changed. Check the current recommendation.')
        return 'GPT' if 'GPT' in eligible else token['source']

    @property
    def scan_mock(self):
        return self.mock or (self.has_snapshot() and self.snapshot()['mock'])

    def history_id(self, mode):
        if mode == 'review':
            return self.review.session
        if mode == 'monitor' and self.market:
            return self.market.run_id
        return f'{self.instance_id}/{mode}/{self.selected_date}'

    def monitor_fields(self, now, board):
        day, _ = self.calendar.window_session(now)
        session = self.calendar.session(datetime.fromtimestamp(now, ET).date())
        result = {'monitor_day': day, 'default_timeframe': '1h'}
        if not session or not session[0] <= now < session[1]:
            return result
        result['default_timeframe'] = '5m' if now < session[0] + 3600 else '15m'
        if self.schwab:
            result['spreads'] = self.monitor_spreads(now, (row['symbol'] for row in board))
        return result

    def monitor_spreads(self, now, symbols):
        stream = stream_snapshot(self.schwab)
        if now - stamp(stream.get('last_message_at')) > 40:
            return {}
        quotes = stream_spreads(stream, symbols, self.calendar, now, sample=now)
        return {s: float(q['spread_pct']) for s, q in quotes.items() if 'spread_pct' in q}

    def list_state(self, mode=None):
        mode = mode or self.mode
        history_id = self.history_id(mode)
        if mode == 'review':
            return {'app_mode': 'review', 'mode': 'review', 'review_available': True, 'board': [], 'editable': False,
                    'run_id': self.review.session, 'history_id': history_id, 'daily_revision': self.daily.revision,
                    'review': self.review.list_state()}
        massive = self.pipeline.state() if self.pipeline else None
        sampled = self.market.now() if self.market else time.time()
        now = int(sampled)
        holding_symbols = self.holding_symbols()
        board = self.focus_board() if mode == 'monitor' else self.scan_board(holdings=holding_symbols)
        research = self.scan_research(board, holding_symbols) if mode == 'scan' else None
        history = self.scan_history if mode == 'scan' and not self.scan_mock else None
        if history:
            symbols = [row['symbol'] for row in board + (research['rows'] if research else [])]
            history.refresh(self.selected_date, symbols)
        current_scan = mode == 'scan' and self.selected_date == self.workspace.date and not self.scan_mock
        quote_status = self.market.quote_status() if self.market and (mode == 'monitor' or current_scan) else {}
        if mode == 'monitor' and (warnings := quote_status.get('quote_warnings')):
            warnings.update({key: warnings[symbol] for key, symbol in self.index_targets().items() if symbol in warnings})
        return {'board': board, **({'research': research} if research else {}),
                'index_rows': self.index_board(mode, now) if self.market and self.only is None and not self.mock else None,
                'mode': self.market.mode if mode == 'monitor' and self.market else mode, 'app_mode': mode,
                'run_id': self.run_id, 'history_id': history_id,
                **({'daily_revision': self.daily.revision} if mode == 'scan' else {}),
                **({'intraday_revisions': dict(history.versions),
                    'intraday_loading': history.loading, 'intraday_error': history.error} if history else {}),
                'editable': self.only is None and (mode == 'monitor' or (self.has_snapshot() and self.selected_date == self.workspace.date)),
                'workspace_error': self.workspace.error, 'date': self.workspace.date if mode == 'monitor' else self.selected_date,
                'focus_sections': self.workspace.focus_sections() if mode == 'monitor' or self.selected_date == self.workspace.date else [],
                'dates': sorted((p.parent.name for p in self.workspace.root.glob('*/scan.json')), reverse=True),
                'preferences': {**self.preferences, 'tags': [
                    {k: v for k, v in tag.items() if k != 'filters'} for tag in self.preferences['tags']]},
                'mock': self.scan_mock if mode == 'scan' else False,
                'massive': massive,
                **quote_status,
                **(self.monitor_fields(sampled, board) if mode == 'monitor' else {}),
                'earnings_warning': current_scan and self.has_snapshot() and self.earnings_warning(),
                'schwab': self.schwab_state() if mode == 'monitor' else None,
                'trading_enabled': self.schwab is not None, 'review_available': self.review is not None,
                'review_error': self.review_error,
                'intraday': self.intraday_state(mode),
                'holding_symbols': holding_symbols, 'current_regular_session': self.calendar.is_open(now),
                'scan_running': self.generating or bool(massive and massive['running'])}

    def earnings_warning(self):
        return any(earnings_window(offset) for offset in self.additional.unconfirmed_earnings_offsets())

    def intraday_state(self, mode=None):
        if self.market and self.market.intraday and ((mode or self.mode) == 'monitor' or self.selected_date == self.workspace.date):
            return self.market.intraday.state()
        return {'enabled': False, 'symbols': {}}

    def select(self, symbol, timeframe, source='watchlist'):
        if self.mode == 'review':
            if source != 'review' or symbol not in self.review.symbols or timeframe not in INTRADAY:
                raise ValueError('Invalid Review selection')
            self.review.keep_active(symbol, timeframe)
        elif symbol.startswith('index:'):
            target = self.index_target(symbol)
            if self.mode == 'monitor':
                self.market.select(target, timeframe)
            elif timeframe != '1d':
                raise ValueError('Index in Scan supports Daily only')
        elif self.mode == 'monitor':
            if symbol not in self.symbols:
                raise ValueError('Ticker is outside this Monitor workspace')
            self.market.select(symbol, timeframe)
        elif symbol not in self.symbols or timeframe not in ('1d', *INTRADAY):
            raise ValueError('Invalid Scan selection')
        self.focus = symbol, timeframe

    def trade_reference(self, symbol):
        now = int(self.market.now())
        regular = self.market.quote(symbol, now).get('regular')
        today = datetime.fromtimestamp(now, ET).date()
        current = regular and datetime.fromtimestamp(regular['timestamp'], ET).date() == today
        session = self.calendar.session(today)
        return {**self.market.charts.trade_reference(symbol, now),
                'high': regular.get('high') if current else None,
                'low': regular.get('low') if current else None,
                'server_time': now, 'session_close': session[1] if session else None,
                'release_at': session[1] - 1800 if session else None}

    def view(self, symbol, tf, revisions=None, source='watchlist'):
        if symbol.startswith('index:'):
            return self.index_view(symbol, tf, self.mode, revisions)
        if self.mode == 'monitor':
            return {**self.market.view(symbol, tf, revisions), 'app_mode': self.mode, 'run_id': self.run_id,
                    'history_id': self.history_id('monitor'),
                    **({'trade_reference': self.trade_reference(symbol)} if tf != '1d' else {})}
        value = self.selected_date
        part = self.daily.chart(symbol, value, self.daily.revision, (revisions or {}).get('1d'))
        return self.scan_view(symbol, tf, value, {'1d': part})

    def scan_view(self, symbol, tf, value, parts):
        summary = parts['1d'][1] if '1d' in parts else None
        warnings = {period: part[2] for period, part in parts.items() if part[2]}
        return {'symbol': symbol, 'timeframe': tf, 'app_mode': 'scan', 'mode': 'scan', 'mock': self.scan_mock,
                'date': value, 'run_id': self.run_id, 'history_id': f'{self.instance_id}/scan/{value}', 'server_time': int(time.time()),
                'charts': {period: part[0] for period, part in parts.items()},
                **({'summary': summary} if summary is not None else {}),
                'status': {'stage': 'loading' if '1d' in warnings else 'full', 'errors': [], 'warnings': warnings},
                'quote': self.scan_quote(symbol)}

    def scan_quote(self, symbol):
        if (symbol.startswith('index:') or self.selected_date != self.workspace.date or self.mock or not self.market or
                symbol not in self.market.quotes.all_symbols):
            return {'regular': None, 'extended': {}, 'latest': None,
                    'connection_health': 'OFFLINE', 'error': None}
        return self.market.quotes.output(symbol, int(self.market.now()))

    def additional_info(self, symbol):
        return self.additional.info(symbol)

    async def list_action(self, payload):
        if payload.get('action') == 'batch':
            return await apply_batch(self, payload)
        research = 'research' in payload
        if research and (self.mode != 'scan' or payload['action'] != 'add' or payload.get('list_name') != 'focus'
                         or 'section' in payload):
            raise ValueError('Research only supports adding to Focus from Scan')
        if self.mode == 'review':
            action = payload['action']
            if payload.get('list_name') == 'index' or action not in ('lookup', 'add'):
                raise ValueError('Review lists only accept search additions')
            candidate = self.review.search(payload['ticker'], target_date(self.calendar), add=action == 'add')
            return candidate if action == 'lookup' else self.list_state()
        state = self.list_state()
        if not state['editable']:
            raise ValueError('List editing unavailable for this session')
        action = payload['action']
        if payload.get('list_name') == 'index':
            if self.only is not None or self.mock or self.scan_mock or not self.market:
                raise ValueError('Index editing unavailable')
            ticker = normalize_ticker(payload['ticker'])
            if action in ('lookup', 'add'):
                context = self.mode, self.run_id, self.selected_date
                info = ({'name': 'Nasdaq Composite'} if ticker == 'IXIC'
                        else await self.market.broker.validate_ticker(ticker))
                if context != (self.mode, self.run_id, self.selected_date):
                    raise ValueError('Index session changed')
                if action == 'lookup':
                    return {'ticker': ticker, 'name': info['name']}
            elif action not in ('remove', 'move') or ticker not in self.indices:
                raise ValueError('Invalid Index action')
            updated = [t for t in self.indices if t != ticker]
            if action != 'remove':
                index = payload['index'] if action == 'move' else 0
                if type(index) is not int or not 0 <= index <= len(updated):
                    raise ValueError('Invalid Index position')
                updated.insert(index, ticker)
            atomic_json(self.index_path, updated)
            self.indices = updated
            self.market.update_indices([index_symbol(t) for t in updated])
            self.run_id = uuid.uuid4().hex
            return self.list_state()
        if action in ('pin', 'pin_move'):
            ticker = normalize_ticker(payload['ticker'])
            if action == 'pin':
                self.workspace.pin_ticker(ticker, payload['pinned'])
            else:
                self.workspace.move_pin(ticker, payload['index'])
            return self.list_state()
        if action in ('lookup','add'):
            ticker = normalize_ticker(payload['ticker'])
            if self.mode == 'monitor':
                info = await self.market.broker.validate_ticker(ticker)
            else:
                if not self.daily.contains(ticker + '.US', self.selected_date):
                    raise ValueError('US ticker not found')
                info = {'name': ''}
            if action == 'lookup':
                return {'ticker': ticker, 'name': info['name']}
            target = payload.get('list_name', 'discover' if self.mode == 'scan' else 'focus')
            if target not in (('discover', 'focus') if self.mode == 'scan' else ('focus',)):
                raise ValueError('Add new tickers to Focus')
            section = payload.get('section', 'unclassified')
            section = 'unclassified' if section in ('focus', 'wait') else section
            sections = {'unclassified'} | {tag['id'] for tag in self.preferences['tags'] if tag['role'] == 'setup'}
            if section not in sections:
                raise ValueError('Unknown setup section')
            existing = self.workspace.section(ticker)
            if research:
                source = self.check_research_add(payload, ticker, state)
                if existing is None:
                    # The first save and its synchronous reclassification must see the same features.
                    await self.enrich_lists(self.selected_date, [ticker], research_add=payload)
            classification = self.focus_classifications([ticker])[ticker]
            if research:
                classification['research_source'] = source
            self.workspace.add_ticker(ticker, target, classification=classification)
            if target == 'focus' and section != 'unclassified' and existing not in ('discover', 'excluded'):
                self.workspace.move_ticker(ticker, section, 0)
        elif action == 'hide':
            self.workspace.hide_ticker(normalize_ticker(payload['ticker']))
        elif action == 'keep':
            self.workspace.keep_ticker(normalize_ticker(payload['ticker']))
            return self.list_state()
        elif action == 'move' and 'target' in payload:
            ticker = normalize_ticker(payload['ticker'])
            classification = self.focus_classifications([ticker])[ticker] if payload['target'] == 'focus' else None
            day = self.workspace.date
            current = candidates(self.snapshot(day)) if self.has_snapshot(day) else set()
            self.workspace.move_member(ticker, payload['target'], current, classification=classification)
        elif action == 'move':
            sections = {'unclassified', 'focus', 'wait'} | {tag['id'] for tag in self.preferences['tags'] if tag['role'] == 'setup'}
            if payload.get('list_name') == 'discover':
                sections = set(ACTIVE)
            if payload['section'] not in sections:
                raise ValueError('Unknown setup section')
            self.workspace.move_ticker(normalize_ticker(payload['ticker']), payload['section'], payload['index'],
                                      list_name=payload.get('list_name', 'focus'))
        else:
            raise ValueError('Unknown list action')
        await self.prepare_lists()
        return self.list_state()

    async def action(self, resource, payload):
        if self.mode == 'review' and resource in ('preferences', 'alerts'):
            raise ValueError('Action unavailable in Review')
        if resource == 'review':
            if self.mode != 'review' or payload.get('action') != 'refresh':
                raise ValueError('Choose Review to refresh its data')
            self.review.refresh(target_date(self.calendar))
            self.start_massive()
            return self.list_state()
        if resource == 'additional-info':
            if payload.get('action') != 'refresh':
                raise ValueError('Expected additional info refresh')
            return self.additional.request_refresh()
        if resource == 'alerts':
            if self.alerts is None:
                raise ValueError('Alerts are disabled for symbol-subset sessions')
            action = payload.get('action')
            self.refresh_alert_scope()
            if action == 'merge' or 'expected' in payload:
                if (payload.get('mode') != self.mode or self.switching or self.mock or
                        self.mode == 'scan' and (self.selected_date != self.workspace.date or self.scan_mock)):
                    raise ValueError('Alert mode changed or unavailable')
                symbol = symbol_key(payload['symbol'])
                if action == 'merge':
                    return self.alerts.merge(symbol, payload['price'], payload['expected'],
                                             focus_only=payload.get('focus_only'),
                                             reactivate=payload.get('reactivate', False))
                rows = self.alerts.by_symbol.get(symbol, [])
                if (action not in ('create', 'rearm') or rows != payload['expected'] or action == 'create' and rows or
                        action == 'rearm' and (len(rows) != 1 or rows[0]['id'] != payload['id'])):
                    raise ValueError('Alert set changed')
            if action == 'create':
                if payload.get('mode') != self.mode:
                    raise ValueError('Alert creation belongs to a previous mode')
                symbol = symbol_key(payload['symbol'])
                scan = self.mode == 'scan'
                if scan and not any(row['symbol'] == symbol for row in self.scan_board()):
                    raise ValueError('Choose a Scan chart')
                self.alerts.create(symbol, payload['price'], focus_only=scan)
            elif action == 'rearm':
                self.alerts.rearm(payload['id'], payload['price'], payload['generation'])
            elif action == 'delete':
                self.alerts.delete(payload['id'])
            elif action == 'read':
                self.alerts.read(payload['symbol'])
            elif action == 'pause_auto':
                self.alerts.set_auto_paused(payload['symbol'], payload['paused'])
            else:
                raise ValueError('Unknown alert action')
            return self.alert_state()
        if resource == 'mode':
            return await self.switch_mode(payload['mode'])
        if resource == 'scan':
            if self.mode != 'scan':
                raise ValueError('Switch to Scan first')
            if 'date' in payload and not payload.get('generate'):
                if payload['date'] not in self.list_state()['dates']:
                    raise ValueError('Scan date not found')
                self.selected_date = payload['date']
                self.run_id = uuid.uuid4().hex
            elif payload.get('generate'):
                if 'date' in payload:
                    raise ValueError('Use the scan --date command to rebuild a specified date')
                if self.generating or (self.pipeline_task and not self.pipeline_task.done()):
                    raise ValueError('Scan generation in progress')
                self.generating = True
                try:
                    if self.pipeline:
                        await asyncio.shield(self.start_massive())
                        value = self.pipeline.state()['features']['date']
                    else:
                        value = latest_completed_date(self.daily_path)
                        if not self.has_snapshot(value):
                            tracked = workspace_scope(self.workspace.root, value)
                            snapshot = await asyncio.to_thread(build_day, self.daily_path, value, self.calendar,
                                                                log_path=self.runtime / 'invalid_ohlc.jsonl', mock=self.mock,
                                                                tracked_tickers=tracked,
                                                                directory_path=RuntimePaths(self.runtime).symbol_directory)
                            publish_day(self.workspace.root, snapshot)
                            self.scan_published()
                    # Ready data stays cached; explicit Refresh still resets the daily manual layer.
                    self.workspace.reload()
                    if value == self.workspace.date and (not self.pipeline or self.pipeline.state()['ready']):
                        self.workspace.reclassify(self.list_snapshot(value), self.preferences, reset=True)
                    if value and value != self.selected_date:
                        self.selected_date = value
                        self.run_id = uuid.uuid4().hex
                finally:
                    self.generating = False
            return self.list_state()
        if resource == 'preferences':
            if set(payload) != {'activeList'}:
                raise ValueError('Only list selection can be changed')
            updated = {**self.preferences, **validate_display(payload)}
            atomic_json(self.preferences_path, updated)
            self.preferences = updated
            return self.list_state()
        raise ValueError('Unknown action')

    async def api(self, path, query):
        if path == '/v1/intraday-state':
            return self.intraday_state()
        if path == '/v1/additional-info':
            return self.additional_info(query['symbol'][0]) if 'symbol' in query else self.additional.state()
        if path == '/v1/alerts':
            return self.alert_state()
        if path == '/v1/schwab':
            return self.schwab_state()
        if path == '/health':
            monitor = await self.market.api(path, query) if self.market else {}
            return {**monitor, 'service': 'running', 'mode': self.mode, 'broker_active': self.market is not None,
                    'quote_health': monitor.get('quote_health', 'OFFLINE'),
                    'mock': self.scan_mock if self.mode == 'scan' else False,
                    'alerts': {'enabled': self.alerts is not None, 'count': len(self.alerts.alerts) if self.alerts else 0,
                               'error': self.alerts.error if self.alerts else None},
                    'massive': self.pipeline.state() if self.pipeline else None,
                    'additional_info': self.additional.state()}
        if path == '/v1/scan':
            mode = query.get('mode', [self.mode])[0]
            self.check_mode(mode)
            return self.list_state(mode)
        if path == '/v1/chart':
            return await self.read_chart(query)
        if self.mode == 'monitor':
            return await self.market.api(path, query)
        raise ValueError('This endpoint is only available in Monitor mode')

    async def read_chart(self, query):
        mode = query.get('mode', [self.mode])[0]
        self.check_mode(mode)
        symbol = query['symbol'][0]
        tf = query.get('timeframe', ['5m' if mode == 'monitor' else '1h'])[0]
        only = query.get('only') == ['1']
        if symbol not in self.mode_symbols(mode):
            raise ValueError(f'Ticker is outside this {mode.title()} workspace')
        if mode == 'review':
            if tf != '1d' and tf not in INTRADAY:
                raise ValueError('Invalid Review selection')
            return await self.review.view(symbol, tf, only=only)
        if symbol.startswith('index:'):
            return self.index_view(symbol, tf, mode, only=only)
        if mode == 'monitor':
            if 'limit' not in query and mode == self.mode and not only:
                return self.view(symbol, tf)
            return {**self.market.view(symbol, tf, only=only), 'run_id': self.run_id, 'history_id': self.history_id(mode)}
        value = self.selected_date
        if tf != '1d' and tf not in INTRADAY:
            raise ValueError('Invalid Scan selection')
        reads = {}
        if tf == '1d' or not only:
            reads['1d'] = asyncio.to_thread(self.daily.chart, symbol, value, self.daily.revision)
        if tf != '1d' and self.scan_history and not self.scan_mock:
            history = self.scan_history
            history.refresh(value, [symbol])
            reads[tf] = asyncio.to_thread(history.chart, symbol, value, tf, history.versions.get(symbol, 0))
        parts = await asyncio.gather(*reads.values())
        return self.scan_view(symbol, tf, value, dict(zip(reads, parts)))
