from __future__ import annotations

import json
import math
import sqlite3
import time
import uuid
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from ..calendar import ET
from ..storage import atomic_json
from ..workspace import normalize_ticker

LIFETIME = 7 * 24 * 60 * 60


def symbol_key(value):
    if not isinstance(value, str):
        raise ValueError('Choose a US symbol')
    return normalize_ticker(value.strip().upper().removesuffix('.US')) + '.US'


def price_cents(value):
    try:
        if isinstance(value, bool):
            raise ValueError()
        price = Decimal(str(value))
        if not price.is_finite():
            raise ValueError()
        cents = int((price * 100).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
        if not 0 < cents < 2**63:
            raise ValueError()
        return cents
    except (InvalidOperation, ValueError, TypeError, OverflowError):
        raise ValueError('Alert price must be positive and finite') from None


class AlertEngine:
    def __init__(self, path, calendar, *, clock=time.time, sound=None):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.backups = path.parent / "merge-backups"
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.execute('PRAGMA synchronous=FULL')
        self.db.executescript('''
            CREATE TABLE IF NOT EXISTS alerts (
                id TEXT PRIMARY KEY, symbol TEXT NOT NULL, price_cents INTEGER NOT NULL,
                generation INTEGER NOT NULL, state TEXT NOT NULL,
                created_at REAL NOT NULL, updated_at REAL NOT NULL, expires_at REAL NOT NULL,
                focus_only INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS unread (
                symbol TEXT PRIMARY KEY, direction TEXT NOT NULL, level INTEGER NOT NULL, fired_at REAL NOT NULL,
                source TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS paused_auto (
                symbol TEXT PRIMARY KEY, day TEXT NOT NULL);
        ''')
        if 'focus_only' not in {row['name'] for row in self.db.execute('PRAGMA table_info(alerts)')}:
            with self.db:
                self.db.execute('ALTER TABLE alerts ADD COLUMN focus_only INTEGER NOT NULL DEFAULT 0')
        columns = {row['name'] for row in self.db.execute('PRAGMA table_info(unread)')}
        if 'level' not in columns:
            with self.db:
                self.db.execute('ALTER TABLE unread ADD COLUMN level INTEGER NOT NULL DEFAULT 1')
                # Old urgent notices did not retain a direction; do not invent one.
                self.db.execute("DELETE FROM unread WHERE direction='urgent'")
        if 'source' not in columns:
            with self.db:
                self.db.execute("ALTER TABLE unread ADD COLUMN source TEXT NOT NULL DEFAULT 'unknown'")
        self.calendar, self.now, self.sound = calendar, clock, sound
        self.alerts = {row['id']: dict(row) for row in self.db.execute('SELECT * FROM alerts')}
        self.by_symbol = {}
        self.baselines, self.latest = {}, {}
        self.focus = set()
        self.allowed, self.scope_known = set(), False
        self.revision, self.error = 0, None
        self.watchers = set()
        self.pause_day, self.paused_auto = None, set()
        if self.sound:
            self.sound.on_change = self._signal
        self.heartbeat = self.now()
        self._index()
        self._clean_unread(self.heartbeat)
        self._roll_auto_pauses(self.heartbeat)

    def _index(self):
        self.by_symbol = {}
        for alert in self.alerts.values():
            self.by_symbol.setdefault(alert['symbol'], []).append(alert)

    def _signal(self):
        self.revision += 1
        for watcher in self.watchers:
            watcher.set()

    def _changed(self):
        self.error = None
        self._index()
        self._signal()

    def reset(self):
        self.baselines.clear()
        self.latest.clear()

    def _clean_unread(self, now):
        stale = [row['symbol'] for row in self.db.execute('SELECT symbol,fired_at FROM unread')
                 if not self._regular_day(now, row['fired_at']) or
                 (self.scope_known and row['symbol'] not in self.allowed)]
        if stale:
            with self.db:
                self.db.executemany('DELETE FROM unread WHERE symbol=?', [(symbol,) for symbol in stale])
            self._signal()

    def maintain(self, focus, scope_known, *, holdings=()):
        now = self.now()
        if now - self.heartbeat > 30:
            self.reset()
        self.heartbeat = now
        focus = set(focus)
        allowed = focus | set(holdings)
        for symbol in self.focus - focus:
            for alert in self.by_symbol.get(symbol, ()):
                if alert['focus_only']:
                    self.baselines.pop(alert['id'], None)
        self.focus = focus
        if allowed != self.allowed or scope_known != self.scope_known:
            self.revision += 1
        self.allowed, self.scope_known = allowed, scope_known
        self._clean_unread(now)
        self._roll_auto_pauses(now)
        removed = [a['id'] for a in self.alerts.values() if a['expires_at'] <= now or
                   (scope_known and not a['focus_only'] and a['symbol'] not in allowed)]
        if removed:
            with self.db:
                self.db.executemany('DELETE FROM alerts WHERE id=?', [(key,) for key in removed])
            for key in removed:
                self.alerts.pop(key)
                self.baselines.pop(key, None)
            self._changed()
        for symbol in list(self.latest):
            if symbol not in allowed:
                self.latest.pop(symbol)

    def _regular_day(self, now, quote_time):
        day = datetime.fromtimestamp(now, ET).date()
        session = self.calendar.session(day)
        return day.isoformat() if session and session[0] <= now < session[1] and session[0] <= quote_time < session[1] else None

    def _baseline(self, alert):
        quote = self.latest.get(alert['symbol'])
        if quote and self._eligible(alert) and self._regular_day(self.now(), quote['timestamp']):
            self.baselines[alert['id']] = (quote['day'], quote['last_price'])
        else:
            self.baselines.pop(alert['id'], None)

    def _eligible(self, alert):
        return alert['symbol'] in (self.focus if alert['focus_only'] else self.allowed)

    def create(self, symbol, price, *, focus_only=False):
        symbol, cents = symbol_key(symbol), price_cents(price)
        if not focus_only and symbol not in self.allowed:
            raise ValueError('Alert symbol must be in current Focus or Holdings')
        now = self.now()
        alert = dict(id=uuid.uuid4().hex, symbol=symbol, price_cents=cents, generation=1,
                     state='active', created_at=now, updated_at=now, expires_at=now + LIFETIME,
                     focus_only=int(focus_only))
        with self.db:
            self.db.execute('''INSERT INTO alerts (id,symbol,price_cents,generation,state,created_at,updated_at,expires_at,focus_only)
                               VALUES (:id,:symbol,:price_cents,:generation,:state,:created_at,:updated_at,:expires_at,:focus_only)''', alert)
        self.alerts[alert['id']] = alert
        self._baseline(alert)
        self._changed()
        return alert

    def rearm(self, key, price, expected_generation=None):
        cents = price_cents(price)
        alert = self.alerts.get(key)
        if not alert or (not alert['focus_only'] and alert['symbol'] not in self.allowed):
            raise ValueError('Alert is no longer available')
        if expected_generation is not None and (type(expected_generation) is not int or expected_generation != alert['generation']):
            raise ValueError('Alert changed; please select it again')
        with self.db:
            updated = self._rearm_row(alert, cents)
        self.alerts[key] = updated
        self._baseline(updated)
        self._changed()

    def _rearm_row(self, alert, cents):
        now = self.now()
        updated = dict(alert, price_cents=cents, generation=alert['generation'] + 1, state='active',
                       updated_at=now, expires_at=now + LIFETIME)
        self.db.execute('UPDATE alerts SET price_cents=:price_cents,generation=:generation,state=:state,updated_at=:updated_at,expires_at=:expires_at WHERE id=:id', updated)
        return updated

    def merge(self, symbol, price, expected, *, focus_only=None, reactivate=False):
        """An explicit one-line request. Compare every row, including expiry and triggered state."""
        symbol, cents = symbol_key(symbol), price_cents(price)
        rows = self.by_symbol.get(symbol, [])
        if len(rows) < 2 or expected != rows or any(a['expires_at'] <= self.now() for a in rows):
            raise ValueError('Alert set changed; inspect again')
        if focus_only is None and len({a['focus_only'] for a in rows}) > 1:
            raise ValueError('Mixed alert scopes; choose the scope to retain')
        if focus_only is not None and type(focus_only) is not bool:
            raise ValueError('Invalid alert scope')
        choices = [a for a in rows if (focus_only is None or a['focus_only'] == focus_only)
                   and self._eligible(a) and (a['state'] == 'active' or reactivate is True)]
        if not choices:
            raise ValueError('No eligible active line; check scope and reactivation intent')
        keep = min(choices, key=lambda a: (a['state'] != 'active', a['price_cents'] != cents, a['id']))
        removed = [a for a in rows if a != keep]
        changed = keep['state'] != 'active' or keep['price_cents'] != cents
        backup = self.backups / (uuid.uuid4().hex + '.json')
        atomic_json(backup, rows)
        recovered = json.loads(backup.read_text())
        if recovered != rows:
            raise ValueError('Could not verify alert backup')
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            saved = self.db.execute('SELECT * FROM alerts WHERE symbol=?', (symbol,))
            if {r['id']: dict(r) for r in saved} != {r['id']: r for r in recovered}:
                raise ValueError('Stored alerts changed')
            if changed:
                keep = self._rearm_row(keep, cents)
            self.db.executemany('DELETE FROM alerts WHERE id=?', [(a['id'],) for a in removed])
        for item in removed:
            self.alerts.pop(item['id'])
            self.baselines.pop(item['id'], None)
        self.alerts[keep['id']] = keep
        if changed:
            self._baseline(keep)
        self._changed()
        return dict(kept=keep, removed=removed, backup=backup.name)

    def delete(self, key):
        with self.db:
            self.db.execute('DELETE FROM alerts WHERE id=?', (key,))
        self.alerts.pop(key, None)
        self.baselines.pop(key, None)
        self._changed()

    def read(self, symbol):
        symbol = symbol_key(symbol)
        with self.db:
            changed = self.db.execute('DELETE FROM unread WHERE symbol=?', (symbol,)).rowcount
        if changed:
            self._signal()

    def _roll_auto_pauses(self, now):
        day = datetime.fromtimestamp(now, ET).date().isoformat()
        if day == self.pause_day:
            return
        with self.db:
            removed = self.db.execute('DELETE FROM paused_auto WHERE day<>?', (day,)).rowcount
        self.pause_day = day
        self.paused_auto = {row['symbol'] for row in self.db.execute('SELECT symbol FROM paused_auto')}
        if removed:
            self._signal()

    def set_auto_paused(self, symbol, paused):
        symbol = symbol_key(symbol)
        if symbol not in self.allowed or type(paused) is not bool:
            raise ValueError('Choose a current Alert symbol and pause state')
        self._roll_auto_pauses(self.now())
        if paused == (symbol in self.paused_auto):
            return
        with self.db:
            if paused:
                self.db.execute('INSERT INTO paused_auto VALUES (?,?)', (symbol, self.pause_day))
                self.db.execute("DELETE FROM unread WHERE symbol=? AND source IN ('focus-adr','adr','ema')", (symbol,))
            else:
                self.db.execute('DELETE FROM paused_auto WHERE symbol=?', (symbol,))
        if paused:
            self.paused_auto.add(symbol)
        else:
            self.paused_auto.remove(symbol)
        self._signal()

    def withdraw_focus_adr(self, symbol, up_level):
        with self.db:
            changed = self.db.execute("DELETE FROM unread WHERE symbol=? AND source='focus-adr' AND level>?",
                                      (symbol, up_level)).rowcount
        if changed:
            self._signal()

    def notify(self, symbol, direction, level=1, *, source='manual', alert=None):
        """Shared entry for manual crossings and Intraday State transitions."""
        if symbol not in self.allowed:
            return False
        now = self.now()
        if source != 'manual':
            self._roll_auto_pauses(now)
            if symbol in self.paused_auto:
                return False
        try:
            with self.db:
                if alert:
                    self.db.execute("UPDATE alerts SET state='triggered', updated_at=? WHERE id=?", (now, alert['id']))
                self.db.execute('INSERT OR REPLACE INTO unread (symbol,direction,level,fired_at,source) VALUES (?,?,?,?,?)',
                                (symbol, direction, level, now, source))
        except sqlite3.Error:
            self.error = 'Could not save alert trigger'
            self._signal()
            return False
        if alert:
            self.alerts[alert['id']] = dict(alert, state='triggered', updated_at=now)
        self._changed()
        if self.sound:
            self.sound.play(symbol, direction, level, now)
        return True

    def quote(self, symbol, quote):
        now = self.now()
        if now - self.heartbeat > 30:
            self.reset()
            self.heartbeat = now
        if symbol not in self.allowed or quote['trade_session'] != 'Intraday':
            return
        price, ts = quote['last_price'], quote['timestamp']
        if not math.isfinite(price) or price <= 0:
            return
        day = self._regular_day(now, ts)
        if not day:
            return
        previous = self.latest.get(symbol)
        if previous and (ts < previous['timestamp'] or (ts == previous['timestamp'] and
                         (price == previous['last_price'] or quote.get('source') == 'snapshot'))):
            return
        self.latest[symbol] = dict(quote, day=day)
        for alert in list(self.by_symbol.get(symbol, [])):
            if alert['state'] != 'active' or alert['expires_at'] <= now or not self._eligible(alert):
                continue
            baseline = self.baselines.get(alert['id'])
            self.baselines[alert['id']] = day, price
            if not baseline or baseline[0] != day:
                continue
            threshold = alert['price_cents'] / 100
            direction = 'up' if baseline[1] < threshold <= price else 'down' if baseline[1] > threshold >= price else None
            if direction:
                if not self.notify(symbol, direction, alert=alert):
                    self.baselines[alert['id']] = baseline

    def state(self):
        now = self.now()
        self._clean_unread(now)
        self._roll_auto_pauses(now)
        return {'revision': self.revision, 'alerts': list(self.alerts.values()),
                'unread': [dict(row) for row in self.db.execute('SELECT symbol,direction,level,fired_at FROM unread ORDER BY fired_at DESC')],
                'paused_auto_symbols': sorted(self.paused_auto),
                'eligible_symbols': sorted(self.allowed), 'scope_known': self.scope_known,
                'sound': self.sound.state() if self.sound else {'enabled': False, 'error': None, 'playing': []}, 'error': self.error}

    def close(self):
        self.db.close()
