import json
import re
import sqlite3
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

import chromadb
from chromadb.config import Settings
from cryptography.fernet import Fernet

from core.key_management import KEY_FILE, get_or_create_key


def _keyword_overlap(query_tokens, content_lower):
    """Fraction of query tokens that appear lexically in the content (0..1)."""
    if not query_tokens:
        return 0.0
    hits = sum(1 for tok in query_tokens if tok in content_lower)
    return hits / len(query_tokens)


class MemoryManager:
    def __init__(self, db_path=None, chroma_path=None, key_file=None, embedding_function=None):
        root = Path(__file__).resolve().parent.parent
        db_path = str(db_path or root / 'aura_memory.db')
        chroma_path = str(chroma_path or root / 'aura_chroma')
        self.key = get_or_create_key(key_file=key_file, data_paths=(db_path, chroma_path))
        self.embedding_function = embedding_function
        self.fernet = Fernet(self.key)
        self._default_ef = None
        self._query_embedding_cache: Dict[str, List[float]] = {}

        # SQLite for structured state/session logging
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_sqlite()

        # ChromaDB for vector-based memory
        self.chroma_client = chromadb.PersistentClient(path=chroma_path, settings=Settings(anonymized_telemetry=False))
        self.collection = self.chroma_client.get_or_create_collection(name="aura_long_term_memory")

    def _encrypt(self, text: str) -> str:
        return self.fernet.encrypt(text.encode()).decode()

    def _decrypt(self, token: str) -> str:
        return self.fernet.decrypt(token.encode()).decode()

    def _init_sqlite(self):
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute('''
            CREATE TABLE IF NOT EXISTS session_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                agent_type TEXT,
                encrypted_task TEXT,
                encrypted_result TEXT
            )
        ''')
        c.execute('''
            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                tool_name TEXT,
                risk_level TEXT,
                encrypted_params TEXT,
                action_status TEXT
            )
        ''')
        c.execute('''
            CREATE TABLE IF NOT EXISTS lessons (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                source_task_id TEXT,
                encrypted_lesson TEXT,
                encrypted_tags TEXT
            )
        ''')
        conn.commit()
        conn.close()

    # ---- Structured Logs (SQLite) ----
    def log_session(self, agent_type: str, task: str, result: str):
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute(
            "INSERT INTO session_logs (agent_type, encrypted_task, encrypted_result) VALUES (?, ?, ?)",
            (agent_type, self._encrypt(task), self._encrypt(result))
        )
        conn.commit()
        conn.close()

    def log_audit_trail(self, tool_name: str, risk_level: str, params: Dict[str, Any], action_status: str):
        """Milestone 4.5 - Audit trail for high-risk actions."""
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        enc_params = self._encrypt(json.dumps(params))
        c.execute(
            "INSERT INTO audit_logs (tool_name, risk_level, encrypted_params, action_status) VALUES (?, ?, ?, ?)",
            (tool_name, risk_level, enc_params, action_status)
        )
        conn.commit()
        conn.close()

    # ---- Vector Memory (ChromaDB) ----
    def _get_embedding(self, text: str) -> List[float]:
        if text in self._query_embedding_cache:
            return self._query_embedding_cache[text]
        if self.embedding_function is not None:
            emb = list(self.embedding_function(text))
        else:
            if self._default_ef is None:
                from chromadb.utils import embedding_functions
                self._default_ef = embedding_functions.DefaultEmbeddingFunction()
            emb = list(self._default_ef([text])[0])
        if len(self._query_embedding_cache) < 256:
            self._query_embedding_cache[text] = emb
        return emb

    def store_memory(self, memory_id: str, content: str, metadata: Optional[Dict[str, Any]] = None):
        """Stores a memory. Embeds plaintext locally, stores ENCRYPTED document in Chroma."""
        embedding = self._get_embedding(content)
        enc_content = self._encrypt(content)
        meta = {"cipher": enc_content}
        if metadata:
            meta["meta_json"] = json.dumps(metadata)

        self.collection.add(
            embeddings=[embedding],
            documents=["[ENCRYPTED_PAYLOAD]"],
            metadatas=[meta],
            ids=[memory_id]
        )

    def retrieve_memory(self, query: str, n_results: int = 2) -> List[str]:
        if not isinstance(n_results, int) or n_results < 1:
            raise ValueError('A positive result count is required')
        if self.collection.count() == 0:
            return []
        query_emb = self._get_embedding(query)

        # Pull a superset of candidates, then blend dense + lexical similarity so
        # exact names/tool words (contacts, app names, Roman-Urdu) rank well even
        # when the embedding is weak (hybrid RAG retrieval).
        candidates = min(n_results * 5, self.collection.count())
        results = self.collection.query(
            query_embeddings=[query_emb],
            n_results=candidates
        )

        query_tokens = [tok for tok in re.findall(r'[a-z0-9]+', query.lower()) if len(tok) > 3]
        entries = []
        if results.get('metadatas') and results['metadatas'][0]:
            for i, meta in enumerate(results['metadatas'][0]):
                if not meta or "cipher" not in meta:
                    continue
                content = self._decrypt(meta["cipher"])
                vector = 1.0 - float(results['distances'][0][i]) if results.get('distances') else 1.0
                keyword = _keyword_overlap(query_tokens, content.lower())
                if len(query_tokens) <= 2:
                    hybrid = 0.5 * vector + 0.5 * keyword
                else:
                    hybrid = 0.7 * vector + 0.3 * keyword
                entries.append((hybrid, content))

        entries.sort(key=lambda x: x[0], reverse=True)
        return [content for _, content in entries[:n_results]]

    # ---- IMemoryProvider Protocol Compliance ----

    def store_session(self, session_id: str, payload: Dict[str, Any]) -> bool:
        agent_type = str(payload.get('agent_type', 'session'))
        task = str(payload.get('task', session_id))
        result = str(payload.get('result', json.dumps(payload)))
        self.log_session(agent_type, task, result)
        return True

    def query_memory(self, query: str, limit: int = 5) -> List[Dict[str, Any]]:
        if not isinstance(limit, int) or limit < 1:
            raise ValueError('A positive limit is required')
        if self.collection.count() == 0:
            return []
        query_emb = self._get_embedding(query)
        results = self.collection.query(
            query_embeddings=[query_emb],
            n_results=min(limit, self.collection.count())
        )
        structured = []
        if results.get('metadatas') and results['metadatas'][0]:
            for i, meta in enumerate(results['metadatas'][0]):
                doc_id = results['ids'][0][i] if results.get('ids') else str(i)
                content = self._decrypt(meta["cipher"]) if (meta and "cipher" in meta) else ""
                distance = results['distances'][0][i] if results.get('distances') else 0.0
                raw_meta = {}
                if meta and "meta_json" in meta:
                    try:
                        raw_meta = json.loads(meta["meta_json"])
                    except Exception:
                        pass
                structured.append({
                    "id": doc_id,
                    "content": content,
                    "score": round(1.0 - float(distance), 4) if distance is not None else 1.0,
                    "metadata": raw_meta
                })
        return structured

    def record_lesson(self, source_task_id: str, lesson_text: str, tags: List[str]) -> bool:
        lesson_id = f"lesson_{source_task_id}_{uuid.uuid4().hex[:8]}"
        tags_list = list(tags) if tags else []
        self.store_memory(
            memory_id=lesson_id,
            content=f"[LESSON] {lesson_text}",
            metadata={"type": "lesson", "source_task_id": source_task_id, "tags": tags_list}
        )
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute(
            "INSERT INTO lessons (source_task_id, encrypted_lesson, encrypted_tags) VALUES (?, ?, ?)",
            (source_task_id, self._encrypt(lesson_text), self._encrypt(json.dumps(tags_list)))
        )
        conn.commit()
        conn.close()
        return True

    def consolidate_session(self, session_id: str, task: str, result: Any, auto_record_lesson: bool = True) -> bool:
        if auto_record_lesson and isinstance(result, dict):
            status = result.get('status')
            error = result.get('error')
            if status in ('VERIFICATION_FAILED', 'PLAN_ERROR') and error:
                lesson_text = f"Avoid failure seen in task '{task}': {error}"
                self.record_lesson(session_id, lesson_text, ['auto_learned', status.lower()])
        return True
