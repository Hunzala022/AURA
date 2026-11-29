"""Whole-store AES-256 memory backend, activated by private storage selection.

All retained records, vectors and retrieval metadata live in one authenticated
encrypted SQLite snapshot. Ephemeral in-memory vector cache with high-speed
vectorized similarity eliminates Chroma startup latency while preserving
tamper-evident encryption at rest.
"""
import json
import re
import threading
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

from core.encrypted_storage import EncryptedSQLite, storage_key


def _keyword_overlap(query_tokens, content_lower):
    """Fraction of query tokens that appear lexically in the content (0..1)."""
    if not query_tokens:
        return 0.0
    hits = sum(1 for tok in query_tokens if tok in content_lower)
    return hits / len(query_tokens)


class EncryptedMemoryManager:
    def __init__(self, db_path, key_file, embedding_function=None):
        self.db_path = Path(db_path)
        self.embedding_function = embedding_function
        self.store = EncryptedSQLite(
            self.db_path,
            storage_key(key_file, (self.db_path, self.db_path.parent / 'quota.aes')),
            'memory'
        )
        self._cache_lock = threading.Lock()
        self._cached_records: Optional[List[Dict[str, Any]]] = None
        self._cached_embeddings: Optional[np.ndarray] = None
        self._cached_norms: Optional[np.ndarray] = None
        self._default_ef = None
        self._query_emb_cache: Dict[str, List[float]] = {}

        if not self.db_path.exists():
            with self.store.transaction(write=True) as db:
                db.executescript('''
                    CREATE TABLE IF NOT EXISTS session_logs (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        timestamp TEXT DEFAULT CURRENT_TIMESTAMP,
                        agent_type TEXT, task TEXT, result TEXT);
                    CREATE TABLE IF NOT EXISTS audit_logs (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        timestamp TEXT DEFAULT CURRENT_TIMESTAMP,
                        tool_name TEXT, risk_level TEXT, params TEXT, action_status TEXT);
                    CREATE TABLE IF NOT EXISTS memories (
                        id TEXT PRIMARY KEY, content TEXT NOT NULL,
                        embedding TEXT NOT NULL, metadata TEXT NOT NULL);
                    CREATE TABLE IF NOT EXISTS lessons (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        timestamp TEXT DEFAULT CURRENT_TIMESTAMP,
                        source_task_id TEXT, lesson_text TEXT NOT NULL,
                        tags TEXT, metadata TEXT);
                ''')

    # ---- Structured & Audit Logging ----

    def log_session(self, agent_type: str, task: str, result: str):
        with self.store.transaction(write=True) as db:
            db.execute(
                'INSERT INTO session_logs(agent_type,task,result) VALUES (?,?,?)',
                (agent_type, task, result)
            )

    def log_audit_trail(self, tool_name: str, risk_level: str, params: Dict[str, Any], action_status: str):
        with self.store.transaction(write=True) as db:
            db.execute(
                'INSERT INTO audit_logs(tool_name,risk_level,params,action_status) VALUES (?,?,?,?)',
                (tool_name, risk_level, json.dumps(params), action_status)
            )

    # ---- Embeddings & Vector Cache ----

    def _get_embedding(self, text: str) -> List[float]:
        if text in self._query_emb_cache:
            return self._query_emb_cache[text]
        if self.embedding_function is not None:
            emb = list(self.embedding_function(text))
        else:
            if self._default_ef is None:
                from chromadb.utils.embedding_functions import DefaultEmbeddingFunction
                self._default_ef = DefaultEmbeddingFunction()
            emb = list(self._default_ef([text])[0])
        if len(self._query_emb_cache) < 512:
            self._query_emb_cache[text] = emb
        return emb

    def _ensure_cache(self):
        """Populates high-speed in-memory vector cache on demand."""
        with self._cache_lock:
            if self._cached_records is not None:
                return

            with self.store.transaction() as db:
                records = db.execute(
                    'SELECT id, content, embedding, metadata FROM memories ORDER BY id'
                ).fetchall()

            if not records:
                self._cached_records = []
                self._cached_embeddings = np.empty((0, 384), dtype=np.float32)
                self._cached_norms = np.empty((0,), dtype=np.float32)
                return

            parsed_records = []
            emb_list = []
            for r in records:
                rec_id, content, emb_json, meta_json = r
                emb = json.loads(emb_json)
                meta = json.loads(meta_json) if meta_json else {}
                parsed_records.append({'id': rec_id, 'content': content, 'metadata': meta})
                emb_list.append(emb)

            emb_matrix = np.array(emb_list, dtype=np.float32)
            norms = np.linalg.norm(emb_matrix, axis=1)
            norms[norms == 0.0] = 1.0

            self._cached_records = parsed_records
            self._cached_embeddings = emb_matrix
            self._cached_norms = norms

    def _invalidate_cache(self):
        with self._cache_lock:
            self._cached_records = None
            self._cached_embeddings = None
            self._cached_norms = None

    def store_memory(self, memory_id: str, content: str, metadata: Optional[Dict[str, Any]] = None):
        """Stores a memory record and keeps vector cache synchronized."""
        embedding = [float(value) for value in self._get_embedding(content)]
        meta_str = json.dumps(metadata or {})
        with self.store.transaction(write=True) as db:
            db.execute(
                'INSERT OR IGNORE INTO memories VALUES (?,?,?,?)',
                (memory_id, content, json.dumps(embedding), meta_str)
            )
        self._invalidate_cache()

    # ---- Persistent Memory CRUD (Fix 7e: memory survives reloads) ----

    def add_memory(self, content: str, metadata: Optional[Dict[str, Any]] = None) -> str:
        memory_id = f"mem_{uuid.uuid4().hex[:12]}"
        self.store_memory(memory_id, str(content), metadata)
        return memory_id

    def list_memories(self, limit: int = 200) -> List[Dict[str, Any]]:
        if not isinstance(limit, int) or limit < 1:
            raise ValueError('A positive limit is required')
        with self.store.transaction() as db:
            rows = db.execute(
                'SELECT id, content, metadata FROM memories ORDER BY id DESC LIMIT ?', (limit,)
            ).fetchall()
        return [
            {'id': r[0], 'content': r[1], 'metadata': json.loads(r[2]) if r[2] else {}}
            for r in rows
        ]

    def update_memory(self, memory_id: str, content: str, metadata: Optional[Dict[str, Any]] = None) -> bool:
        """Upsert (INSERT OR REPLACE) so edits re-embed and re-index the record."""
        embedding = [float(value) for value in self._get_embedding(str(content))]
        meta_str = json.dumps(metadata or {})
        with self.store.transaction(write=True) as db:
            db.execute(
                'INSERT OR REPLACE INTO memories VALUES (?,?,?,?)',
                (memory_id, str(content), json.dumps(embedding), meta_str)
            )
        self._invalidate_cache()
        return True

    def delete_memory(self, memory_id: str) -> bool:
        with self.store.transaction(write=True) as db:
            cursor = db.execute('DELETE FROM memories WHERE id = ?', (memory_id,))
        self._invalidate_cache()
        try:
            return cursor.rowcount > 0
        except Exception:
            return True

    def clear_memories(self, category: Optional[str] = None) -> int:
        """Clear all memories, or only those whose metadata type/category matches."""
        with self.store.transaction(write=True) as db:
            if category:
                rows = db.execute('SELECT id, metadata FROM memories').fetchall()
                victims = [r[0] for r in rows if json.loads(r[1] or '{}').get('category') == category]
                for vid in victims:
                    db.execute('DELETE FROM memories WHERE id = ?', (vid,))
                cleared = len(victims)
            else:
                cursor = db.execute('DELETE FROM memories')
                cleared = getattr(cursor, 'rowcount', 0)
        self._invalidate_cache()
        return cleared

    # ---- High-Performance Vector & Hybrid Retrieval ----

    def _vector_search(self, query: str, top_k: int = 5) -> List[Dict[str, Any]]:
        self._ensure_cache()
        if not self._cached_records:
            return []

        query_emb = np.array(self._get_embedding(query), dtype=np.float32)
        q_norm = float(np.linalg.norm(query_emb))
        if q_norm == 0.0:
            q_norm = 1.0

        # Sub-millisecond vectorized cosine similarity
        dots = np.dot(self._cached_embeddings, query_emb)
        similarities = dots / (self._cached_norms * q_norm)

        query_tokens = [tok for tok in re.findall(r'[a-z0-9]+', query.lower()) if len(tok) > 3]

        scored_results = []
        for idx, sim in enumerate(similarities):
            content_lower = self._cached_records[idx]['content'].lower()
            # Hybrid retrieval: blend dense similarity with deterministic lexical
            # overlap so exact names/tool words (e.g. contacts, app names, Roman-Urdu
            # phrases) rank well even when embedding similarity is weak.
            keyword = _keyword_overlap(query_tokens, content_lower)
            if len(query_tokens) <= 2:
                score = 0.5 * float(sim) + 0.5 * keyword
            else:
                score = 0.7 * float(sim) + 0.3 * keyword
            scored_results.append((score, idx))

        scored_results.sort(key=lambda x: x[0], reverse=True)

        k = min(top_k, len(scored_results))
        results = []
        for score, idx in scored_results[:k]:
            rec = self._cached_records[idx]
            results.append({
                'id': rec['id'],
                'content': rec['content'],
                'score': round(float(score), 4),
                'metadata': rec['metadata']
            })
        return results

    def retrieve_memory(self, query: str, n_results: int = 2) -> List[str]:
        """Low-latency semantic retrieval matching control_plane expectations."""
        if not isinstance(n_results, int) or n_results < 1:
            raise ValueError('A positive result count is required')
        matches = self._vector_search(query, top_k=n_results)
        return [m['content'] for m in matches]

    # ---- IMemoryProvider Protocol Compliance ----

    def store_session(self, session_id: str, payload: Dict[str, Any]) -> bool:
        """Stores session payload adhering to contracts/interfaces.py."""
        agent_type = str(payload.get('agent_type', 'session'))
        task = str(payload.get('task', session_id))
        result = str(payload.get('result', json.dumps(payload)))
        self.log_session(agent_type, task, result)
        return True

    def query_memory(self, query: str, limit: int = 5) -> List[Dict[str, Any]]:
        """Structured semantic memory query returning rich records."""
        if not isinstance(limit, int) or limit < 1:
            raise ValueError('A positive limit is required')
        return self._vector_search(query, top_k=limit)

    def record_lesson(self, source_task_id: str, lesson_text: str, tags: List[str]) -> bool:
        """Stores a distilled procedural lesson and indexes it into long-term memories."""
        tags_list = list(tags) if tags else []
        with self.store.transaction(write=True) as db:
            db.execute('''
                CREATE TABLE IF NOT EXISTS lessons (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT DEFAULT CURRENT_TIMESTAMP,
                    source_task_id TEXT, lesson_text TEXT NOT NULL,
                    tags TEXT, metadata TEXT)
            ''')
            db.execute(
                'INSERT INTO lessons(source_task_id, lesson_text, tags, metadata) VALUES (?,?,?,?)',
                (source_task_id, lesson_text, json.dumps(tags_list), '{}')
            )
        lesson_id = f"lesson:{source_task_id}:{uuid.uuid4().hex[:8]}"
        self.store_memory(
            memory_id=lesson_id,
            content=f"[LESSON] {lesson_text}",
            metadata={'type': 'lesson', 'source_task_id': source_task_id, 'tags': tags_list}
        )
        return True

    # ---- Memory Consolidation Hook ----

    def consolidate_session(self, session_id: str, task: str, result: Any, auto_record_lesson: bool = True) -> bool:
        """Distills completed task results into procedural lessons or semantic facts."""
        result_str = json.dumps(result) if isinstance(result, dict) else str(result)
        # Check for error patterns to auto-learn from verification or tool failures
        if auto_record_lesson and isinstance(result, dict):
            status = result.get('status')
            error = result.get('error')
            if status in ('VERIFICATION_FAILED', 'PLAN_ERROR') and error:
                lesson_text = f"Avoid failure seen in task '{task}': {error}"
                self.record_lesson(session_id, lesson_text, ['auto_learned', status.lower()])
        return True

    # ---- Import / Export for Migration ----

    def export_records(self) -> Dict[str, Any]:
        """In-memory migration verification only. Never log the returned values."""
        with self.store.transaction() as db:
            tables = ('session_logs', 'audit_logs', 'memories')
            data = {table: db.execute(f'SELECT * FROM {table} ORDER BY id').fetchall() for table in tables}
            try:
                data['lessons'] = db.execute('SELECT * FROM lessons ORDER BY id').fetchall()
            except Exception:
                pass
            return data

    def import_records(self, records: Dict[str, Any]):
        """One transaction into an empty target; preserves IDs and timestamps."""
        with self.store.transaction(write=True) as db:
            for table, columns in (('session_logs', 5), ('audit_logs', 6), ('memories', 4)):
                if db.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]:
                    raise ValueError('Migration target must be empty')
                db.executemany(
                    f'INSERT INTO {table} VALUES ({",".join("?" for _ in range(columns))})',
                    records[table]
                )
            if 'lessons' in records and records['lessons']:
                db.executemany(
                    'INSERT INTO lessons VALUES (?,?,?,?,?,?)',
                    records['lessons']
                )
        self._invalidate_cache()
