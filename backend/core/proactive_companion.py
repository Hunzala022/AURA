"""Consent-gated Proactive Companion daemon for AURA (reminders + optional screen context).

Privacy invariant: disabled by default (enabled=False, screen_context_consent=False).
Background checks never execute desktop/browser actions autonomously and never capture
the screen without explicit operator consent.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import threading
import time
from typing import Any, Callable, Optional
from uuid import uuid4

NS_REMINDERS = "reminders"
_MAX_DELAY_SECONDS = 86400.0 * 7


@dataclass
class ReminderItem:
    id: str
    message: str
    due_at: float
    created_at: float
    delivered: bool = False
    cancelled: bool = False


class _EncryptedSQLiteReminderStore:
    """AES-256-GCM EncryptedSQLite backing store for proactive reminders."""

    def __init__(self, db_path: Path, key: bytes, purpose: str = "proactive-v1"):
        from core.encrypted_storage import EncryptedSQLite
        self._store = EncryptedSQLite(Path(db_path), key, purpose)
        with self._store.transaction(write=True) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS reminders ("
                "id TEXT PRIMARY KEY, "
                "body TEXT NOT NULL, "
                "due_at REAL NOT NULL, "
                "delivered INTEGER NOT NULL, "
                "cancelled INTEGER NOT NULL)"
            )

    def load_all(self) -> list[ReminderItem]:
        items: list[ReminderItem] = []
        with self._store.transaction() as db:
            rows = db.execute("SELECT body FROM reminders ORDER BY due_at ASC").fetchall()
        for (body,) in rows:
            try:
                data = json.loads(body)
                items.append(ReminderItem(
                    id=str(data["id"]),
                    message=str(data["message"]),
                    due_at=float(data["due_at"]),
                    created_at=float(data.get("created_at", data["due_at"])),
                    delivered=bool(data.get("delivered", False)),
                    cancelled=bool(data.get("cancelled", False)),
                ))
            except Exception:
                continue
        return items

    def upsert(self, item: ReminderItem) -> None:
        body = json.dumps(asdict(item), ensure_ascii=False)
        with self._store.transaction(write=True) as db:
            db.execute(
                "INSERT INTO reminders (id, body, due_at, delivered, cancelled) VALUES (?,?,?,?,?) "
                "ON CONFLICT(id) DO UPDATE SET body=excluded.body, due_at=excluded.due_at, "
                "delivered=excluded.delivered, cancelled=excluded.cancelled",
                (item.id, body, float(item.due_at), int(bool(item.delivered)), int(bool(item.cancelled))),
            )


class _PreferenceReminderStore:
    """Fernet-encrypted PreferenceStore fallback for proactive reminders."""

    def __init__(self, db_path=None, key_file=None):
        from core.preferences import PreferenceStore
        self._prefs = PreferenceStore(db_path=db_path, key_file=key_file)

    def load_all(self) -> list[ReminderItem]:
        raw_map = self._prefs.list_namespace(NS_REMINDERS, limit=500)
        items: list[ReminderItem] = []
        for _rid, raw in raw_map.items():
            try:
                data = json.loads(raw)
                items.append(ReminderItem(
                    id=str(data["id"]),
                    message=str(data["message"]),
                    due_at=float(data["due_at"]),
                    created_at=float(data.get("created_at", data["due_at"])),
                    delivered=bool(data.get("delivered", False)),
                    cancelled=bool(data.get("cancelled", False)),
                ))
            except Exception:
                continue
        items.sort(key=lambda r: r.due_at)
        return items

    def upsert(self, item: ReminderItem) -> None:
        self._prefs.set(NS_REMINDERS, item.id, json.dumps(asdict(item), ensure_ascii=False))


def _sanitize_text(raw: Any, max_len: int = 300) -> str:
    text = str(raw or "").strip()
    try:
        from core.sanitization import sanitize_content
        text = sanitize_content(text)
    except Exception:
        pass
    return text[:max_len]


def _read_foreground_window_title() -> str:
    """Read-only active OS window title on Windows; never activates or focuses."""
    if os.name != "nt":
        return ""
    try:
        import ctypes
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return ""
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return ""
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        return _sanitize_text(buf.value, max_len=200)
    except Exception:
        return ""


def _parse_due_at(due_at: Any, delay_seconds: float, now: float) -> float:
    if due_at is not None:
        parsed: Optional[float] = None
        if isinstance(due_at, (int, float)) and not isinstance(due_at, bool):
            parsed = float(due_at)
        elif isinstance(due_at, str) and due_at.strip():
            raw = due_at.strip()
            try:
                parsed = float(raw)
            except ValueError:
                dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                parsed = dt.timestamp()
        if parsed is None:
            raise ValueError("Invalid due_at value")
        max_due = now + _MAX_DELAY_SECONDS
        return max(now + 0.2, min(parsed, max_due))
    delay = max(1.0, min(float(delay_seconds), _MAX_DELAY_SECONDS))
    return now + delay


_active_companion_lock = threading.Lock()
_active_companion: Optional["ProactiveCompanion"] = None


def set_active_companion(companion: Optional["ProactiveCompanion"]) -> None:
    global _active_companion
    with _active_companion_lock:
        _active_companion = companion


def get_active_companion() -> Optional["ProactiveCompanion"]:
    with _active_companion_lock:
        return _active_companion


class ProactiveCompanion:
    """Event-driven reminder & consent-gated context companion with encrypted local persistence."""

    def __init__(
        self,
        *,
        enabled: bool = False,
        screen_context_consent: bool = False,
        on_notify: Optional[Callable[[dict], None]] = None,
        poll_interval: float = 1.0,
        store_path: Optional[str | Path] = None,
        key_file: Optional[str | Path] = None,
        persistence: Optional[Any] = None,
    ):
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._stop = threading.Event()
        self._enabled = bool(enabled)
        self._screen_context_consent = bool(screen_context_consent)
        self._on_notify = on_notify
        self._poll_interval = max(0.2, float(poll_interval))
        self._reminders: dict[str, ReminderItem] = {}
        self._delivered_history: list[dict] = []
        self._last_screen_context: dict | None = None
        self._last_screen_ts: float = 0.0
        self._thread: threading.Thread | None = None
        self._store = self._init_store(store_path=store_path, key_file=key_file, persistence=persistence)
        self._load_persisted()

    def _init_store(
        self,
        *,
        store_path: Optional[str | Path],
        key_file: Optional[str | Path],
        persistence: Optional[Any],
    ):
        if persistence is not None:
            return persistence
        try:
            if store_path is not None:
                p = Path(store_path)
                if p.suffix.lower() == ".aes":
                    from core.encrypted_storage import EncryptedSQLite, storage_key
                    kf = Path(key_file) if key_file is not None else p.with_suffix(".dpapi")
                    key = storage_key(kf, data_paths=[p])
                    return _EncryptedSQLiteReminderStore(p, key, "proactive-v1")
                return _PreferenceReminderStore(db_path=p, key_file=key_file)
            from core.storage_selection import encrypted_paths
            paths = encrypted_paths()
            if paths is not None:
                from core.encrypted_storage import EncryptedSQLite, storage_key
                key = storage_key(paths["key"], data_paths=paths.values())
                proactive_path = paths["memory"].parent / "proactive.aes"
                return _EncryptedSQLiteReminderStore(proactive_path, key, "proactive-v1")
        except Exception:
            pass
        try:
            return _PreferenceReminderStore(db_path=store_path, key_file=key_file)
        except Exception:
            return None

    def _load_persisted(self) -> None:
        if self._store is None:
            return
        try:
            items = self._store.load_all()
        except Exception:
            return
        with self._lock:
            for item in items:
                if item.cancelled:
                    continue
                self._reminders[item.id] = item
                if item.delivered:
                    self._delivered_history.append({
                        "type": "COMPANION_REMINDER",
                        "category": "companion.reminder",
                        "id": item.id,
                        "text": item.message,
                        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(item.due_at)),
                    })
            if len(self._delivered_history) > 50:
                self._delivered_history = self._delivered_history[-50:]

    def _persist_item(self, item: ReminderItem) -> None:
        if self._store is None:
            return
        try:
            self._store.upsert(item)
        except Exception:
            pass

    def start(self):
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop.clear()
            self._thread = threading.Thread(
                target=self._run_loop, name="aura-proactive-companion", daemon=True
            )
            self._thread.start()

    def stop(self, timeout: float = 2.0):
        with self._lock:
            self._stop.set()
            t = self._thread
            self._cond.notify_all()
        if t is not None and t.is_alive():
            t.join(timeout=timeout)
        with self._lock:
            if self._thread is t and (t is None or not t.is_alive()):
                self._thread = None

    def configure(
        self,
        *,
        enabled: Optional[bool] = None,
        screen_context_consent: Optional[bool] = None,
    ) -> dict:
        with self._lock:
            if enabled is not None:
                self._enabled = bool(enabled)
            if screen_context_consent is not None:
                self._screen_context_consent = bool(screen_context_consent)
            if not (self._enabled and self._screen_context_consent):
                self._last_screen_context = None
                self._last_screen_ts = 0.0
            self._cond.notify_all()
        return self.status()

    def add_reminder(
        self,
        message: str,
        delay_seconds: float = 60.0,
        due_at: Optional[float | str] = None,
    ) -> dict:
        text = _sanitize_text(message, max_len=280)
        if not text:
            raise ValueError("Reminder message required")
        now = time.time()
        resolved_due_at = _parse_due_at(due_at, delay_seconds, now)
        item = ReminderItem(
            id=f"rem-{uuid4().hex[:8]}",
            message=text,
            due_at=resolved_due_at,
            created_at=now,
        )
        with self._lock:
            self._reminders[item.id] = item
            self._cond.notify_all()
        self._persist_item(item)
        return self._serialize(item)

    def cancel_reminder(self, reminder_id: str) -> bool:
        target: Optional[ReminderItem] = None
        with self._lock:
            item = self._reminders.get(str(reminder_id))
            if not item or item.cancelled:
                return False
            item.cancelled = True
            target = item
            self._cond.notify_all()
        if target is not None:
            self._persist_item(target)
        return True

    def list_reminders(self) -> list[dict]:
        with self._lock:
            items = [r for r in self._reminders.values() if not r.cancelled]
        items.sort(key=lambda r: r.due_at)
        return [self._serialize(r) for r in items]

    def sample_screen_context(self) -> dict | None:
        """Read-only active window/browser metadata ONLY when enabled AND user explicitly consented."""
        with self._lock:
            if not (self._enabled and self._screen_context_consent):
                self._last_screen_context = None
                return None
            prev_ctx = dict(self._last_screen_context) if isinstance(self._last_screen_context, dict) else None

        window_title = _read_foreground_window_title()
        browser_info = None
        try:
            from agents.browser_agent import get_browser_observation
            obs = get_browser_observation(max_chars=300)
            if obs and obs.get("url"):
                browser_info = {
                    "title": _sanitize_text(obs.get("title", ""), max_len=200),
                    "url": _sanitize_text(obs.get("url", ""), max_len=300),
                    "login_required": bool(obs.get("login_required")),
                }
        except Exception:
            browser_info = None

        ctx = {
            "timestamp": time.time(),
            "window_title": window_title,
            "browser": browser_info,
        }

        emit_checkin = False
        with self._lock:
            if not (self._enabled and self._screen_context_consent):
                self._last_screen_context = None
                return None
            prev_win = (prev_ctx or {}).get("window_title") or ""
            prev_url = ((prev_ctx or {}).get("browser") or {}).get("url") or ""
            curr_url = (browser_info or {}).get("url") or ""
            if (window_title or curr_url) and (window_title != prev_win or curr_url != prev_url):
                emit_checkin = True
            self._last_screen_context = ctx
            self._last_screen_ts = ctx["timestamp"]

        if emit_checkin and self._on_notify is not None:
            checkin = {
                "type": "COMPANION_CHECKIN",
                "category": "companion.checkin",
                "context": ctx,
                "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ctx["timestamp"])),
            }
            try:
                self._on_notify(checkin)
            except Exception:
                pass
        return ctx

    def status(self) -> dict:
        with self._lock:
            pending = sum(1 for r in self._reminders.values() if not r.delivered and not r.cancelled)
            consent_active = bool(self._enabled and self._screen_context_consent)
            return {
                "enabled": self._enabled,
                "screen_context_consent": self._screen_context_consent,
                "pending_reminders": pending,
                "delivered_count": len(self._delivered_history),
                "recent_notifications": list(self._delivered_history[-10:]),
                "last_screen_context": self._last_screen_context if consent_active else None,
                "running": bool(self._thread and self._thread.is_alive()),
                "persistent": self._store is not None,
            }

    @staticmethod
    def _serialize(item: ReminderItem) -> dict:
        d = asdict(item)
        d["remaining_seconds"] = max(0, int(round(item.due_at - time.time())))
        return d

    def _next_wait_timeout(self) -> float:
        now = time.time()
        with self._lock:
            if not self._enabled:
                return max(self._poll_interval, 5.0)
            waits = [self._poll_interval]
            pending_dues = [
                r.due_at - now
                for r in self._reminders.values()
                if not r.delivered and not r.cancelled
            ]
            if pending_dues:
                waits.append(max(0.02, min(pending_dues)))
            if self._screen_context_consent:
                since_sample = now - self._last_screen_ts
                waits.append(max(0.1, 30.0 - since_sample))
            return max(0.02, min(waits))

    def _run_loop(self):
        while not self._stop.is_set():
            try:
                self._tick()
            except Exception:
                pass
            if self._stop.is_set():
                break
            timeout = self._next_wait_timeout()
            with self._lock:
                if not self._stop.is_set():
                    self._cond.wait(timeout=timeout)

    def _tick(self):
        now = time.time()
        due: list[ReminderItem] = []
        should_sample = False
        with self._lock:
            if not self._enabled:
                return
            for r in self._reminders.values():
                if not r.delivered and not r.cancelled and now >= r.due_at:
                    r.delivered = True
                    due.append(r)
            if self._screen_context_consent and (now - self._last_screen_ts) >= 30.0:
                should_sample = True
        for r in due:
            self._persist_item(r)
            payload = {
                "type": "COMPANION_REMINDER",
                "category": "companion.reminder",
                "id": r.id,
                "text": r.message,
                "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            }
            with self._lock:
                self._delivered_history.append(payload)
                if len(self._delivered_history) > 50:
                    self._delivered_history = self._delivered_history[-50:]
            if self._on_notify is not None:
                try:
                    self._on_notify(payload)
                except Exception:
                    pass
        if should_sample:
            self.sample_screen_context()
