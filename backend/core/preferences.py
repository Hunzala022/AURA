"""Preference / habit memory — "ask once, then never ask again".

Stores structured, encrypted facts the way a friend remembers your habits:
  * per-app mode  (web vs desktop) so AURA never re-asks "is X a browser app?"
  * per-contact canonical display name (alias -> exact name in that app)
  * chosen profile / browser preference (e.g. the WhatsApp account to use)
A fact that has already been asked once is tracked so the planner does not
burden the user again; it is resolved from the store instead.

Storage discipline mirrors core/memory.py: values are Fernet-encrypted at rest
in an SQLite file that never enters Git. Absent or corrupt state fails closed.
"""
import json
import os
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from cryptography.fernet import Fernet

from core.key_management import KEY_FILE, get_or_create_key

# Namespaces
NS_APP_MODE = 'app_mode'          # app name -> 'web' | 'desktop'
NS_CONTACT = 'contact'            # f"{app}::{alias}".casefold() -> canonical display name
NS_PROFILE = 'profile'            # app -> chosen profile / account label
NS_ASKED = 'asked'                # question key -> '1' once asked (never ask again)
NS_GENERIC = 'pref'               # arbitrary user-preferred key/value pairs

_TIMESTAMP = datetime.now(timezone.utc).isoformat()

_shared_store = None
_shared_lock = threading.Lock()


def shared_store():
    """Process-wide preference store instance (holds one Fernet + connection setup)."""
    global _shared_store
    if _shared_store is None:
        with _shared_lock:
            if _shared_store is None:
                _shared_store = PreferenceStore()
    return _shared_store


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


class PreferenceStore:
    """Encrypted, thread-safe preference store. Values never leave as plaintext."""

    def __init__(self, db_path=None, key_file=None):
        root = Path(__file__).resolve().parent.parent
        self.db_path = str(db_path or root / 'aura_preferences.db')
        self.key = get_or_create_key(key_file=key_file, data_paths=(self.db_path,))
        self.fernet = Fernet(self.key)
        self._lock = threading.RLock()
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_sqlite()

    # ------------------------------------------------------------------ core
    @contextmanager
    def _connect(self):
        """Open a scoped sqlite connection that is ALWAYS closed on exit.

        `with sqlite3.connect(...) as conn` only commits — it never closes the
        connection, and Python's sqlite3 Connection is caught in reference cycles
        on Windows, leaving the DB file locked until the cycle GC runs. Explicitly
        closing here keeps the file freely deletable (temp-store teardown, etc.).
        """
        conn = sqlite3.connect(self.db_path)
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _encrypt(self, value: str) -> str:
        return self.fernet.encrypt(value.encode('utf-8')).decode('ascii')

    def _decrypt(self, token: str) -> str:
        return self.fernet.decrypt(token.encode('ascii')).decode('utf-8')

    def _init_sqlite(self):
        try:
            self._sqlite_connect_and_create()
            return
        except sqlite3.Error:
            pass
        # Corrupt/foreign DB: rotate it out of the way, then recreate. Windows
        # keeps SQLite file handles open briefly; close + GC + retry before giving up.
        import gc
        for attempt in (1, 2, 3):
            try:
                sqlite3.connect(self.db_path).close()
                gc.collect()
                os.replace(self.db_path, self.db_path + '.corrupt')
                self._sqlite_connect_and_create()
                return
            except (sqlite3.Error, OSError):
                import time
                time.sleep(0.05 * attempt)
                continue
        # Last resort: recreate in place if the file is gone or lock released.
        try:
            self._sqlite_connect_and_create()
        except sqlite3.Error:
            pass

    def _sqlite_connect_and_create(self):
        with self._connect() as conn:
            conn.execute('''
                CREATE TABLE IF NOT EXISTS preferences (
                    namespace TEXT NOT NULL,
                    pref_key TEXT NOT NULL,
                    encrypted_value TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (namespace, pref_key)
                )
            ''')

    def get(self, namespace: str, key: str) -> Optional[str]:
        if not isinstance(namespace, str) or not isinstance(key, str):
            raise ValueError('Preference namespace and key must be strings')
        with self._lock:
            try:
                with self._connect() as conn:
                    row = conn.execute(
                        'SELECT encrypted_value FROM preferences WHERE namespace=? AND pref_key=?',
                        (namespace, key)).fetchone()
            except sqlite3.Error:
                return None
            if row is None:
                return None
            try:
                return self._decrypt(row[0])
            except Exception:
                return None

    def set(self, namespace: str, key: str, value: Any) -> bool:
        if not isinstance(namespace, str) or not isinstance(key, str):
            raise ValueError('Preference namespace and key must be strings')
        if namespace == NS_ASKED:
            raise ValueError('Asked flags are managed internally by ask_once()')
        payload = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
        enc = self._encrypt(payload)
        with self._lock:
            try:
                with self._connect() as conn:
                    conn.execute(
                        'INSERT INTO preferences (namespace, pref_key, encrypted_value, updated_at) '
                        'VALUES (?,?,?,?) '
                        'ON CONFLICT(namespace, pref_key) DO UPDATE SET encrypted_value=excluded.encrypted_value, '
                        'updated_at=excluded.updated_at',
                        (namespace, key, enc, _utcnow()))
                return True
            except sqlite3.Error:
                return False

    def delete(self, namespace: str, key: str) -> bool:
        with self._lock:
            try:
                with self._connect() as conn:
                    conn.execute('DELETE FROM preferences WHERE namespace=? AND pref_key=?',
                                 (namespace, key))
                return True
            except sqlite3.Error:
                return False

    def list_namespace(self, namespace: str, limit: int = 200) -> dict:
        if not isinstance(namespace, str):
            raise ValueError('Namespace must be a string')
        with self._lock:
            try:
                with self._connect() as conn:
                    rows = conn.execute(
                        'SELECT pref_key, encrypted_value FROM preferences WHERE namespace=? LIMIT ?',
                        (namespace, max(1, min(int(limit), 1000)))).fetchall()
            except sqlite3.Error:
                return {}
            out = {}
            for key, enc in rows:
                try:
                    out[key] = self._decrypt(enc)
                except Exception:
                    continue
            return out

    def all_facts(self, limit: int = 500) -> dict:
        with self._lock:
            try:
                with self._connect() as conn:
                    rows = conn.execute(
                        'SELECT namespace, pref_key, encrypted_value FROM preferences LIMIT ?',
                        (max(1, min(int(limit), 2000)),)).fetchall()
            except sqlite3.Error:
                return {}
            out = {}
            for ns, key, enc in rows:
                try:
                    out[f'{ns}::{key}'] = self._decrypt(enc)
                except Exception:
                    continue
            return out

    # ------------------------------------------------ domain helpers (habits)
    def app_mode(self, app: str) -> Optional[str]:
        """'web' | 'desktop' | None — how the user runs this application."""
        mode = self.get(NS_APP_MODE, app.strip().casefold())
        if mode in ('web', 'desktop'):
            return mode
        return None

    def remember_app_mode(self, app: str, mode: str) -> bool:
        if mode not in ('web', 'desktop'):
            raise ValueError('App mode must be "web" or "desktop"')
        return self.set(NS_APP_MODE, app.strip().casefold(), mode)

    def resolve_contact(self, app: str, alias: str) -> Optional[str]:
        """Canonical display name for (app, alias) previously confirmed by the user."""
        key = f'{app.strip().casefold()}::{alias.strip().casefold()}'
        return self.get(NS_CONTACT, key)

    def remember_contact(self, app: str, alias: str, canonical: str) -> bool:
        key = f'{app.strip().casefold()}::{alias.strip().casefold()}'
        return self.set(NS_CONTACT, key, canonical)

    def chosen_profile(self, app: str) -> Optional[str]:
        return self.get(NS_PROFILE, app.strip().casefold())

    def remember_profile(self, app: str, profile: str) -> bool:
        return self.set(NS_PROFILE, app.strip().casefold(), profile)

    def set_pref(self, key: str, value: Any) -> bool:
        """Generic user preference (e.g. 'voice', 'language', 'reply_style')."""
        if not isinstance(key, str) or not key.strip():
            raise ValueError('Preference key must be a non-empty string')
        return self.set(NS_GENERIC, key.strip().casefold(), value)

    def get_pref(self, key: str) -> Optional[str]:
        return self.get(NS_GENERIC, key.strip().casefold())

    # ------------------------------------------------- ask-once semantics
    def already_asked(self, question_key: str) -> bool:
        if not isinstance(question_key, str) or not question_key:
            return False
        return self.get(NS_ASKED, question_key) == '1'

    def mark_asked(self, question_key: str) -> bool:
        if not isinstance(question_key, str) or not question_key:
            return False
        with self._lock:
            try:
                enc = self._encrypt('1')
                with self._connect() as conn:
                    conn.execute(
                        'INSERT INTO preferences (namespace, pref_key, encrypted_value, updated_at) '
                        'VALUES (?,?,?,?) '
                        'ON CONFLICT(namespace, pref_key) DO UPDATE SET encrypted_value=excluded.encrypted_value',
                        (NS_ASKED, question_key, enc, _utcnow()))
                return True
            except sqlite3.Error:
                return False

    def ask_once(self, question_key: str, question: str) -> dict:
        """Return a CLARIFY-style question iff never asked before; otherwise resolved."""
        if self.already_asked(question_key):
            return {'needs_answer': False, 'skipped': True}
        self.mark_asked(question_key)
        return {'needs_answer': True, 'question_key': question_key, 'question': question}

    # ------------------------------------------------ planner-facing read
    def facts_for_prompt(self, prompt: str, limit: int = 6) -> str:
        """Compact facts relevant to a prompt, for planner/system context.

        Matches on app names and contact aliases seen in the prompt. Always
        returns durable, user-taught facts; never learned-then-forgotten noise.
        """
        text = prompt.casefold() if isinstance(prompt, str) else ''
        if not text:
            return ''
        facts = []
        # App-mode habits: match known app names present in the prompt.
        for key, mode in self.list_namespace(NS_APP_MODE).items():
            if mode in ('web', 'desktop') and key and key in text:
                facts.append(f"{key} is a {mode} application (user habit)")
        # Contact canonical names: match alias parts appearing in the prompt.
        for key, canonical in self.list_namespace(NS_CONTACT).items():
            if '::' in key:
                app, alias = key.split('::', 1)
                if alias and alias in text and canonical:
                    facts.append(f"contact '{alias}' in {app} resolves to '{canonical}'")
        # Chosen profiles.
        for app, profile in self.list_namespace(NS_PROFILE).items():
            if app and app in text and profile:
                facts.append(f"preferred profile for {app}: {profile}")
        # Generic user prefs that touch the topic.
        for key, value in self.list_namespace(NS_GENERIC).items():
            if key in text or any(w in text for w in str(value).casefold().split()[:6]):
                facts.append(f"user preference {key}={value}")
        return ' ; '.join(facts[-limit:])
