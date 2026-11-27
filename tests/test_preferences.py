"""P1 — Preference / habit memory: ask once, then never ask again."""
import sys
from pathlib import Path

import pytest

_root = Path(__file__).resolve().parent.parent
if str(_root) not in sys.path:
    sys.path.insert(0, str(_root))

from core.preferences import PreferenceStore


@pytest.fixture
def prefs(tmp_path):
    db = tmp_path / "prefs.db"
    key = tmp_path / "prefs.key"
    store = PreferenceStore(db_path=str(db), key_file=str(key))
    yield store
    try:
        db.unlink()
    except OSError:
        pass


def test_set_and_get_roundtrip(prefs):
    assert prefs.set("pref", "reply_style", "concise") is True
    assert prefs.get("pref", "reply_style") == "concise"
    # overwrite works
    assert prefs.set("pref", "reply_style", "friendly") is True
    assert prefs.get("pref", "reply_style") == "friendly"


def test_values_encrypted_at_rest(prefs):
    prefs.remember_contact("whatsapp", "hunzala", "Hunzala Jazz")
    prefs.set_pref("voice", "favorite assistant name is AURA the companion")
    raw = Path(prefs.db_path).read_bytes()
    # The canonical display name / pref value (the sensitive content) is encrypted.
    assert b"Hunzala Jazz" not in raw
    assert b"favorite assistant name" not in raw
    # Keys are structural identifiers (repo convention, same as memory.py ids).
    assert b"whatsapp::hunzala" in raw


def test_app_mode_habits(prefs):
    assert prefs.app_mode("whatsapp") is None
    assert prefs.remember_app_mode("whatsapp", "web") is True
    assert prefs.app_mode("whatsapp") == "web"
    with pytest.raises(ValueError):
        prefs.remember_app_mode("whatsapp", "native")


def test_contact_resolution(prefs):
    assert prefs.resolve_contact("whatsapp", "hunzala") is None
    prefs.remember_contact("whatsapp", "hunzala", "Hunzala Jazz")
    assert prefs.resolve_contact("whatsapp", "hunzala") == "Hunzala Jazz"
    # alias matching is casefolded
    assert prefs.resolve_contact("WhatsApp", "HUNZALA") == "Hunzala Jazz"
    # distinct app does not leak
    assert prefs.resolve_contact("telegram", "hunzala") is None


def test_ask_once_semantics(prefs):
    q = "whatsapp_profile"
    first = prefs.ask_once(q, "Which WhatsApp account should I use?")
    assert first["needs_answer"] is True
    assert first["question_key"] == q
    second = prefs.ask_once(q, "Which WhatsApp account should I use?")
    assert second["needs_answer"] is False
    assert second["skipped"] is True
    assert prefs.already_asked(q) is True


def test_facts_for_prompt_relevant_only(prefs):
    prefs.remember_app_mode("whatsapp", "web")
    prefs.remember_contact("whatsapp", "hunzala", "Hunzala Jazz")
    prefs.set_pref("voice", "kokoro")
    facts = prefs.facts_for_prompt("open whatsapp and message hunzala")
    assert "whatsapp" in facts
    assert "Hunzala Jazz" in facts
    # irrelevant topics are not surfaced
    facts2 = prefs.facts_for_prompt("play some music please")
    assert "whatsapp" not in facts2


def test_delete_and_missing(prefs):
    prefs.set_pref("lang", "ur")
    assert prefs.get_pref("lang") == "ur"
    assert prefs.delete("pref", "lang") is True
    assert prefs.get_pref("lang") is None


def test_corrupt_store_fails_closed(tmp_path):
    db = tmp_path / "p.db"
    key = tmp_path / "p.key"
    store = PreferenceStore(db_path=str(db), key_file=str(key))
    store.set("pref", "x", "y")
    db.write_bytes(b"garbage-not-sqlite")
    # Reading through a store that hits the corrupt DB returns None, never raises.
    rel = PreferenceStore(db_path=str(db), key_file=str(key))
    assert rel.get("pref", "x") is None
    # The store self-heals by rotating the corrupt file on next init.
    heal = PreferenceStore(db_path=str(db), key_file=str(key))
    assert heal.set("pref", "a", "b") is True
    assert heal.get("pref", "a") == "b"
