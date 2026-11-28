import time
import sys
from pathlib import Path
import pytest

_root = Path(__file__).resolve().parent.parent
if str(_root) not in sys.path:
    sys.path.insert(0, str(_root))

try:
    from contracts.interfaces import IMemoryProvider
except ModuleNotFoundError:
    from interfaces import IMemoryProvider

from core.storage_selection import encrypted_paths, production_memory
from core.encrypted_memory import EncryptedMemoryManager


def test_encrypted_storage_paths():
    paths = encrypted_paths()
    assert paths is not None
    assert 'memory' in paths
    assert 'key' in paths


def test_imemory_provider_protocol():
    mem = production_memory()
    assert isinstance(mem, IMemoryProvider), "EncryptedMemoryManager must satisfy IMemoryProvider"


def test_production_read_and_latency():
    mem = production_memory()
    # Read-only verification on production cutover store
    results = mem.retrieve_memory("project aura", n_results=1)
    assert len(results) >= 1
    assert any("AURA" in r for r in results)

    # Cached retrieval latency test (must be ultra-fast: < 5ms)
    t0 = time.perf_counter()
    cached_results = mem.retrieve_memory("project aura", n_results=1)
    duration_ms = (time.perf_counter() - t0) * 1000

    assert cached_results == results
    assert duration_ms < 5.0, f"Expected warm retrieval < 5ms, got {duration_ms:.2f}ms"


def test_query_memory_structured():
    mem = production_memory()
    results = mem.query_memory("project aura", limit=2)
    assert isinstance(results, list)
    if results:
        first = results[0]
        assert "id" in first
        assert "content" in first
        assert "score" in first
        assert "metadata" in first
        assert isinstance(first["score"], (int, float))


@pytest.fixture
def isolated_memory(tmp_path):
    db_file = tmp_path / "memory.aes"
    key_file = tmp_path / "key.dpapi"
    return EncryptedMemoryManager(db_file, key_file)


def test_isolated_store_and_search(isolated_memory):
    mem = isolated_memory
    mem.store_memory("m1", "The primary communication protocol is WebSocket", {"protocol": "ws"})
    mem.store_memory("m2", "Database backups run at midnight UTC", {"cron": "0 0 * * *"})

    results = mem.retrieve_memory("WebSocket connection", n_results=1)
    assert len(results) == 1
    assert "WebSocket" in results[0]

    structured = mem.query_memory("midnight backup", limit=1)
    assert len(structured) == 1
    assert structured[0]["id"] == "m2"
    assert structured[0]["metadata"]["cron"] == "0 0 * * *"


def test_store_session_compliance(isolated_memory):
    mem = isolated_memory
    session_id = f"test-sess-{int(time.time())}"
    payload = {
        "agent_type": "unit_test_agent",
        "task": "verify session storage",
        "result": {"status": "SUCCESS", "code": 0}
    }
    success = mem.store_session(session_id, payload)
    assert success is True


def test_hybrid_exact_name_ranking(isolated_memory):
    """Hybrid RAG must surface exact contact/name matches even when the embedding
    similarity is weak — the precise 'hunzala jazz' contact-lookup scenario."""
    mem = isolated_memory
    mem.store_memory("h1", "The user's WhatsApp contact is Hunzala Jazz", {"type": "contact"})
    mem.store_memory("h2", "Weather forecast is sunny in Karachi tomorrow", {"type": "fact"})
    mem.store_memory("h3", "Meeting minutes from the jazz band rehearsal", {"type": "note"})

    results = mem.retrieve_memory("hunzala jazz", n_results=1)
    assert results, "expected at least one result"
    assert "hunzala jazz" in results[0].lower()


def test_record_lesson_and_search(isolated_memory):
    mem = isolated_memory
    task_id = "task-101"
    lesson_text = "Always verify file permissions before atomic replacement on Windows."
    tags = ["filesystem", "windows", "atomic"]

    ok = mem.record_lesson(task_id, lesson_text, tags)
    assert ok is True

    # Immediate semantic search should find this lesson
    found = mem.query_memory("verify file permissions windows", limit=3)
    matching = [item for item in found if "permissions" in item["content"].lower()]
    assert len(matching) > 0
    assert matching[0]["metadata"].get("type") == "lesson"


def test_consolidation_hook(isolated_memory):
    mem = isolated_memory
    task_id = "task-202"
    failure_result = {
        "status": "VERIFICATION_FAILED",
        "error": "Target file hash did not match expected digest"
    }
    consolidated = mem.consolidate_session(task_id, "checksum check", failure_result)
    assert consolidated is True

    # Query for the auto-learned lesson
    found = mem.query_memory("hash digest mismatch", limit=3)
    matching = [item for item in found if "hash did not match" in item["content"]]
    assert len(matching) > 0


def test_export_records_integrity():
    mem = production_memory()
    records = mem.export_records()
    assert "session_logs" in records
    assert "audit_logs" in records
    assert "memories" in records
    assert len(records["memories"]) >= 1
