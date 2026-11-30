"""
A.U.R.A. 1.0 Research Specialist Agent
Intelligent Local Discovery, Full-Text Retrieval, and Document Understanding Engine.
Fully air-gap compliant (100% offline, zero external HTTP dependencies).
"""
import os
import sys
import re
import csv
import fnmatch
import sqlite3
import time
import json
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
from dataclasses import dataclass, field
from typing import Dict, Any, List, Tuple, Optional, Set
from urllib.parse import quote, urlparse

# ---- Optional local-only document libraries (unchanged) ----
try:
    import pymupdf as fitz  # PyMuPDF
    _HAS_PYMUPDF = True
except ImportError:
    try:
        import fitz
        _HAS_PYMUPDF = True
    except ImportError:
        _HAS_PYMUPDF = False

try:
    import pypdf
    _HAS_PYPDF = True
except ImportError:
    _HAS_PYPDF = False

try:
    import docx
    _HAS_DOCX = True
except ImportError:
    _HAS_DOCX = False

# Directories skipped by default during recursive walks to maintain safety, speed, and focus
DEFAULT_IGNORED_DIRS: Set[str] = {
    ".git", ".svn", ".hg", "node_modules", "__pycache__", ".pytest_cache",
    ".aura-private", "$recycle.bin", "system volume information",
    ".vscode", ".idea", ".mypy_cache", ".ruff_cache", "venv", ".venv",
    "env", ".env"
}

# Standard text file extensions supported for content searching
DEFAULT_TEXT_EXTENSIONS: Set[str] = {
    ".txt", ".md", ".py", ".json", ".csv", ".log", ".yaml", ".yml",
    ".xml", ".html", ".css", ".js", ".ts", ".jsx", ".tsx", ".sql",
    ".sh", ".bat", ".ps1", ".ini", ".cfg", ".conf", ".toml", ".rst"
}

# Full document extensions supported (including rich formats)
DEFAULT_DOCUMENT_EXTENSIONS: Set[str] = DEFAULT_TEXT_EXTENSIONS | {
    ".pdf", ".docx", ".tsv"
}

# Maximum single file size to inspect (10 MB) to avoid memory spikes
MAX_INSPECT_FILE_SIZE_BYTES = 10 * 1024 * 1024


# ==============================================================================
# Document Understanding Data Structures & Extraction Engine
# ==============================================================================

@dataclass
class DocumentSection:
    """A distinct semantic section of a document (heading, page, table)."""
    title: str
    content: str
    page_number: Optional[int] = None
    kind: str = "text"  # 'text', 'table', 'code', 'heading', 'page'


@dataclass
class DocumentMetadata:
    """Extracted metadata for a document."""
    title: str = ""
    author: str = ""
    created_at: str = ""
    modified_at: str = ""
    page_count: int = 1
    word_count: int = 0
    file_size_bytes: int = 0
    extension: str = ""


@dataclass
class DocumentContent:
    """Complete parsed and structured representation of a document."""
    filepath: str
    filename: str
    metadata: DocumentMetadata
    sections: List[DocumentSection] = field(default_factory=list)
    full_text: str = ""
    tables: List[List[List[str]]] = field(default_factory=list)
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "filepath": self.filepath,
            "filename": self.filename,
            "metadata": {
                "title": self.metadata.title,
                "author": self.metadata.author,
                "created_at": self.metadata.created_at,
                "modified_at": self.metadata.modified_at,
                "page_count": self.metadata.page_count,
                "word_count": self.metadata.word_count,
                "file_size_bytes": self.metadata.file_size_bytes,
                "extension": self.metadata.extension,
            },
            "sections_count": len(self.sections),
            "sections": [
                {
                    "title": s.title,
                    "kind": s.kind,
                    "page_number": s.page_number,
                    "preview": s.content[:200] + ("..." if len(s.content) > 200 else "")
                }
                for s in self.sections
            ],
            "tables_count": len(self.tables),
            "preview": self.full_text[:500] + ("..." if len(self.full_text) > 500 else ""),
            "error": self.error
        }


class DocumentExtractor:
    """Robust multi-format document parser supporting PDF, DOCX, Markdown, CSV, and plain text."""

    @classmethod
    def extract_text_quick(cls, filepath: str) -> str:
        if not os.path.isfile(filepath):
            return ""
        ext = os.path.splitext(filepath)[1].lower()
        try:
            if ext == ".pdf":
                return cls._extract_pdf_text_quick(filepath)
            elif ext == ".docx":
                return cls._extract_docx_text_quick(filepath)
            elif ext in (".csv", ".tsv"):
                return cls._extract_csv_text_quick(filepath)
            else:
                with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
                    return f.read()
        except Exception:
            return ""

    @classmethod
    def extract_document(cls, filepath: str) -> DocumentContent:
        norm_path = os.path.abspath(filepath)
        filename = os.path.basename(norm_path)
        ext = os.path.splitext(norm_path)[1].lower()

        if not os.path.isfile(norm_path):
            return DocumentContent(
                filepath=norm_path,
                filename=filename,
                metadata=DocumentMetadata(extension=ext),
                error=f"File not found: {norm_path}"
            )

        file_size = os.path.getsize(norm_path)
        if file_size > MAX_INSPECT_FILE_SIZE_BYTES:
            return DocumentContent(
                filepath=norm_path,
                filename=filename,
                metadata=DocumentMetadata(file_size_bytes=file_size, extension=ext),
                error=f"File exceeds maximum inspectable size ({file_size} > {MAX_INSPECT_FILE_SIZE_BYTES} bytes)"
            )

        try:
            if ext == ".pdf":
                return cls._parse_pdf(norm_path)
            elif ext == ".docx":
                return cls._parse_docx(norm_path)
            elif ext in (".md", ".markdown"):
                return cls._parse_markdown(norm_path)
            elif ext in (".csv", ".tsv"):
                return cls._parse_csv(norm_path)
            else:
                return cls._parse_plain_text(norm_path)
        except Exception as e:
            return DocumentContent(
                filepath=norm_path,
                filename=filename,
                metadata=DocumentMetadata(file_size_bytes=file_size, extension=ext),
                error=f"Error parsing document: {e}"
            )

    @classmethod
    def _extract_pdf_text_quick(cls, filepath: str) -> str:
        if _HAS_PYMUPDF:
            doc = fitz.open(filepath)
            text_chunks = [page.get_text() for page in doc]
            doc.close()
            return "\n".join(text_chunks)
        elif _HAS_PYPDF:
            reader = pypdf.PdfReader(filepath)
            return "\n".join(page.extract_text() or "" for page in reader.pages)
        return ""

    @classmethod
    def _parse_pdf(cls, filepath: str) -> DocumentContent:
        filename = os.path.basename(filepath)
        size = os.path.getsize(filepath)
        sections: List[DocumentSection] = []
        meta = DocumentMetadata(file_size_bytes=size, extension=".pdf")
        tables: List[List[List[str]]] = []

        if _HAS_PYMUPDF:
            doc = fitz.open(filepath)
            meta.page_count = len(doc)
            meta.title = doc.metadata.get("title", "") or ""
            meta.author = doc.metadata.get("author", "") or ""
            meta.created_at = doc.metadata.get("creationDate", "") or ""

            full_chunks = []
            for page_idx, page in enumerate(doc, 1):
                page_text = page.get_text().strip()
                if page_text:
                    sections.append(DocumentSection(
                        title=f"Page {page_idx}",
                        content=page_text,
                        page_number=page_idx,
                        kind="page"
                    ))
                    full_chunks.append(page_text)

                if hasattr(page, "find_tables"):
                    try:
                        tab_finder = page.find_tables()
                        for t in tab_finder:
                            extracted = t.extract()
                            if extracted:
                                tables.append(extracted)
                    except Exception:
                        pass

            doc.close()
            full_text = "\n\n".join(full_chunks)
            meta.word_count = len(full_text.split())
            return DocumentContent(
                filepath=filepath,
                filename=filename,
                metadata=meta,
                sections=sections,
                full_text=full_text,
                tables=tables
            )
        elif _HAS_PYPDF:
            reader = pypdf.PdfReader(filepath)
            meta.page_count = len(reader.pages)
            if reader.metadata:
                meta.title = reader.metadata.get("/Title", "") or ""
                meta.author = reader.metadata.get("/Author", "") or ""

            full_chunks = []
            for page_idx, page in enumerate(reader.pages, 1):
                txt = (page.extract_text() or "").strip()
                if txt:
                    sections.append(DocumentSection(
                        title=f"Page {page_idx}",
                        content=txt,
                        page_number=page_idx,
                        kind="page"
                    ))
                    full_chunks.append(txt)

            full_text = "\n\n".join(full_chunks)
            meta.word_count = len(full_text.split())
            return DocumentContent(
                filepath=filepath,
                filename=filename,
                metadata=meta,
                sections=sections,
                full_text=full_text
            )
        else:
            return DocumentContent(
                filepath=filepath,
                filename=filename,
                metadata=meta,
                error="Neither PyMuPDF nor pypdf is installed for PDF parsing."
            )

    @classmethod
    def _extract_docx_text_quick(cls, filepath: str) -> str:
        if _HAS_DOCX:
            doc = docx.Document(filepath)
            return "\n".join(p.text for p in doc.paragraphs if p.text)
        return cls._extract_docx_xml_fallback(filepath)

    @classmethod
    def _extract_docx_xml_fallback(cls, filepath: str) -> str:
        try:
            with zipfile.ZipFile(filepath, "r") as z:
                xml_content = z.read("word/document.xml")
            tree = ET.fromstring(xml_content)
            namespace = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
            texts = [node.text for node in tree.findall(".//w:t", namespace) if node.text]
            return " ".join(texts)
        except Exception:
            return ""

    @classmethod
    def _parse_docx(cls, filepath: str) -> DocumentContent:
        filename = os.path.basename(filepath)
        size = os.path.getsize(filepath)
        sections: List[DocumentSection] = []
        tables: List[List[List[str]]] = []
        meta = DocumentMetadata(file_size_bytes=size, extension=".docx")

        if _HAS_DOCX:
            doc = docx.Document(filepath)
            try:
                core = doc.core_properties
                meta.title = core.title or ""
                meta.author = core.author or ""
                if core.created:
                    meta.created_at = str(core.created)
                if core.modified:
                    meta.modified_at = str(core.modified)
            except Exception:
                pass

            current_section_title = "Document Body"
            current_section_lines: List[str] = []

            for p in doc.paragraphs:
                text = p.text.strip()
                if not text:
                    continue

                style_name = p.style.name.lower() if p.style else ""
                if "heading" in style_name or "title" in style_name:
                    if current_section_lines:
                        sections.append(DocumentSection(
                            title=current_section_title,
                            content="\n".join(current_section_lines),
                            kind="text"
                        ))
                        current_section_lines = []
                    current_section_title = text
                else:
                    current_section_lines.append(text)

            if current_section_lines:
                sections.append(DocumentSection(
                    title=current_section_title,
                    content="\n".join(current_section_lines),
                    kind="text"
                ))

            for tbl in doc.tables:
                table_matrix: List[List[str]] = []
                for row in tbl.rows:
                    row_data = [cell.text.strip() for cell in row.cells]
                    table_matrix.append(row_data)
                if table_matrix:
                    tables.append(table_matrix)
                    tbl_preview = "\n".join(" | ".join(r) for r in table_matrix)
                    sections.append(DocumentSection(
                        title=f"Table ({len(table_matrix)} rows)",
                        content=tbl_preview,
                        kind="table"
                    ))

            full_text = "\n\n".join(s.content for s in sections)
            meta.word_count = len(full_text.split())
            return DocumentContent(
                filepath=filepath,
                filename=filename,
                metadata=meta,
                sections=sections,
                full_text=full_text,
                tables=tables
            )
        else:
            text = cls._extract_docx_xml_fallback(filepath)
            if not text:
                return DocumentContent(
                    filepath=filepath,
                    filename=filename,
                    metadata=meta,
                    error="Failed to parse docx using standard zip/xml decoder."
                )
            sections.append(DocumentSection(title="Body", content=text, kind="text"))
            meta.word_count = len(text.split())
            return DocumentContent(
                filepath=filepath,
                filename=filename,
                metadata=meta,
                sections=sections,
                full_text=text
            )

    @classmethod
    def _parse_markdown(cls, filepath: str) -> DocumentContent:
        filename = os.path.basename(filepath)
        size = os.path.getsize(filepath)
        meta = DocumentMetadata(file_size_bytes=size, extension=".md")

        with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
            content = f.read()

        frontmatter_match = re.match(r"^---\s*\n(.*?)\n---\s*\n", content, re.DOTALL)
        if frontmatter_match:
            raw_front = frontmatter_match.group(1)
            for line in raw_front.splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    k, v = k.strip().lower(), v.strip().strip("\"'")
                    if k == "title":
                        meta.title = v
                    elif k in ("author", "creator"):
                        meta.author = v
            content = content[frontmatter_match.end():]

        sections: List[DocumentSection] = []
        heading_regex = re.compile(r"^(#{1,6})\s+(.+)$", re.MULTILINE)
        splits = list(heading_regex.finditer(content))

        if not splits:
            sections.append(DocumentSection(title="Main", content=content.strip(), kind="text"))
        else:
            if splits[0].start() > 0:
                preamble = content[:splits[0].start()].strip()
                if preamble:
                    sections.append(DocumentSection(title="Introduction", content=preamble, kind="text"))

            for idx, match in enumerate(splits):
                title = match.group(2).strip()
                start = match.end()
                end = splits[idx + 1].start() if idx + 1 < len(splits) else len(content)
                sec_text = content[start:end].strip()
                sections.append(DocumentSection(title=title, content=sec_text, kind="text"))

        meta.word_count = len(content.split())
        return DocumentContent(
            filepath=filepath,
            filename=filename,
            metadata=meta,
            sections=sections,
            full_text=content
        )

    @classmethod
    def _extract_csv_text_quick(cls, filepath: str) -> str:
        with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
            return f.read()

    @classmethod
    def _parse_csv(cls, filepath: str) -> DocumentContent:
        filename = os.path.basename(filepath)
        size = os.path.getsize(filepath)
        ext = os.path.splitext(filepath)[1].lower()
        meta = DocumentMetadata(file_size_bytes=size, extension=ext)

        delimiter = "\t" if ext == ".tsv" else ","
        rows: List[List[str]] = []
        with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
            reader = csv.reader(f, delimiter=delimiter)
            for r in reader:
                if r:
                    rows.append(r)

        header = rows[0] if rows else []
        row_count = len(rows)
        meta.title = f"Tabular Data ({row_count} rows, {len(header)} columns)"
        meta.word_count = sum(len(" ".join(r).split()) for r in rows[:100])

        formatted_preview = "\n".join(" | ".join(r) for r in rows[:30])
        if len(rows) > 30:
            formatted_preview += f"\n...and {len(rows) - 30} more rows."

        section = DocumentSection(
            title=f"Columns: {', '.join(header[:10])}",
            content=formatted_preview,
            kind="table"
        )

        return DocumentContent(
            filepath=filepath,
            filename=filename,
            metadata=meta,
            sections=[section],
            full_text=formatted_preview,
            tables=[rows[:50]]
        )

    @classmethod
    def _parse_plain_text(cls, filepath: str) -> DocumentContent:
        filename = os.path.basename(filepath)
        size = os.path.getsize(filepath)
        ext = os.path.splitext(filepath)[1].lower()
        meta = DocumentMetadata(file_size_bytes=size, extension=ext)

        with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
            text = f.read()

        meta.word_count = len(text.split())
        section = DocumentSection(title="Body", content=text, kind="text")
        return DocumentContent(
            filepath=filepath,
            filename=filename,
            metadata=meta,
            sections=[section],
            full_text=text
        )


# ==============================================================================
# High-Performance SQLite FTS5 Index Engine
# ==============================================================================

class LocalSearchIndex:
    """High-Performance SQLite FTS5 (Full-Text Search) Inverted Index Engine."""
    def __init__(self, db_path: Optional[str] = None):
        if db_path is None:
            override = os.environ.get("AURA_RESEARCH_INDEX_PATH")
            if override:
                self.db_path = override
            else:
                cache_dir = Path(__file__).resolve().parent.parent / ".cache"
                cache_dir.mkdir(parents=True, exist_ok=True)
                self.db_path = str(cache_dir / "research_index.db")
        else:
            self.db_path = db_path

        self._conn: Optional[sqlite3.Connection] = None
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
            self._conn.row_factory = sqlite3.Row
        return self._conn

    def _init_db(self) -> None:
        conn = self._get_connection()
        with conn:
            conn.execute("""
                CREATE VIRTUAL TABLE IF NOT EXISTS file_fts USING fts5(
                    filepath UNINDEXED,
                    filename,
                    content,
                    extension,
                    mtime UNINDEXED,
                    tokenize='porter unicode61'
                );
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS index_meta (
                    directory TEXT PRIMARY KEY,
                    last_indexed REAL,
                    file_count INTEGER
                );
            """)

    @staticmethod
    def _sanitize_fts_query(query: str) -> str:
        tokens = re.findall(r'[A-Za-z0-9_]+', query)
        if not tokens:
            return '""'
        return " AND ".join(f'"{t}"' for t in tokens)

    def is_indexed(self, directory: str) -> bool:
        norm_dir = os.path.abspath(directory)
        conn = self._get_connection()
        cur = conn.cursor()
        cur.execute("SELECT 1 FROM index_meta WHERE directory = ? LIMIT 1", (norm_dir,))
        return cur.fetchone() is not None

    def index_directory(
        self,
        directory: str,
        extensions: Optional[Set[str]] = None,
        max_files: int = 5000,
        force: bool = False
    ) -> Dict[str, Any]:
        norm_dir = os.path.abspath(directory)
        if not os.path.isdir(norm_dir):
            return {"success": False, "error": f"Directory does not exist: {norm_dir}"}

        target_exts = extensions if extensions is not None else DEFAULT_DOCUMENT_EXTENSIONS
        conn = self._get_connection()

        existing_mtimes: Dict[str, float] = {}
        if not force:
            cur = conn.cursor()
            cur.execute(
                "SELECT filepath, mtime FROM file_fts WHERE filepath LIKE ?",
                (norm_dir + "%",)
            )
            for row in cur.fetchall():
                try:
                    existing_mtimes[row["filepath"]] = float(row["mtime"])
                except (ValueError, TypeError):
                    pass

        indexed_count = 0
        skipped_count = 0
        error_count = 0
        start_time = time.time()

        files_to_index: List[Tuple[str, str, str, str, float]] = []

        for dirpath, dirnames, filenames in os.walk(norm_dir):
            dirnames[:] = [d for d in dirnames if d.lower() not in DEFAULT_IGNORED_DIRS]

            for filename in filenames:
                ext = os.path.splitext(filename)[1].lower()
                if ext not in target_exts:
                    continue

                filepath = os.path.join(dirpath, filename)
                try:
                    stat = os.stat(filepath)
                    mtime = stat.st_mtime
                    size = stat.st_size

                    if size > MAX_INSPECT_FILE_SIZE_BYTES:
                        skipped_count += 1
                        continue

                    if filepath in existing_mtimes and abs(existing_mtimes[filepath] - mtime) < 1.0:
                        skipped_count += 1
                        continue

                    content = DocumentExtractor.extract_text_quick(filepath)
                    if not content or not content.strip():
                        content = ""

                    files_to_index.append((filepath, filename, content, ext, mtime))
                    indexed_count += 1

                    if indexed_count >= max_files:
                        break
                except Exception:
                    error_count += 1

            if indexed_count >= max_files:
                break

        if files_to_index:
            with conn:
                for fp, fn, ct, ex, mt in files_to_index:
                    conn.execute("DELETE FROM file_fts WHERE filepath = ?", (fp,))
                    conn.execute(
                        "INSERT INTO file_fts(filepath, filename, content, extension, mtime) VALUES (?, ?, ?, ?, ?)",
                        (fp, fn, ct, ex, mt)
                    )

        elapsed = time.time() - start_time
        with conn:
            conn.execute(
                "INSERT OR REPLACE INTO index_meta(directory, last_indexed, file_count) VALUES (?, ?, ?)",
                (norm_dir, time.time(), indexed_count + skipped_count)
            )

        return {
            "success": True,
            "directory": norm_dir,
            "indexed_files": indexed_count,
            "skipped_unmodified": skipped_count,
            "errors": error_count,
            "duration_seconds": round(elapsed, 3)
        }

    def search_content(
        self,
        query: str,
        directory: Optional[str] = None,
        limit: int = 20
    ) -> List[Dict[str, Any]]:
        conn = self._get_connection()
        sanitized = self._sanitize_fts_query(query)
        if not sanitized or sanitized == '""':
            return []

        cur = conn.cursor()
        if directory:
            norm_dir = os.path.abspath(directory)
            cur.execute("""
                SELECT filepath, filename, extension,
                       snippet(file_fts, 2, '>>>', '<<<', '...', 12) AS snippet,
                       bm25(file_fts) AS rank
                FROM file_fts
                WHERE file_fts MATCH ? AND filepath LIKE ?
                ORDER BY rank
                LIMIT ?;
            """, (sanitized, norm_dir + "%", limit))
        else:
            cur.execute("""
                SELECT filepath, filename, extension,
                       snippet(file_fts, 2, '>>>', '<<<', '...', 12) AS snippet,
                       bm25(file_fts) AS rank
                FROM file_fts
                WHERE file_fts MATCH ?
                ORDER BY rank
                LIMIT ?;
            """, (sanitized, limit))

        results = []
        for row in cur.fetchall():
            results.append({
                "filepath": row["filepath"],
                "filename": row["filename"],
                "extension": row["extension"],
                "snippet": row["snippet"],
                "bm25_rank": round(row["rank"], 4)
            })
        return results

    def search_names(
        self,
        pattern: str,
        directory: Optional[str] = None,
        limit: int = 50
    ) -> List[str]:
        conn = self._get_connection()
        cur = conn.cursor()

        sql_pattern = pattern.replace("*", "%").replace("?", "_")
        if directory:
            norm_dir = os.path.abspath(directory)
            cur.execute("""
                SELECT filepath, filename FROM file_fts
                WHERE filename LIKE ? AND filepath LIKE ?
                LIMIT ?;
            """, (sql_pattern, norm_dir + "%", limit))
        else:
            cur.execute("""
                SELECT filepath, filename FROM file_fts
                WHERE filename LIKE ?
                LIMIT ?;
            """, (sql_pattern, limit))

        return [row["filepath"] for row in cur.fetchall()]

    def clear_index(self, directory: Optional[str] = None) -> None:
        conn = self._get_connection()
        with conn:
            if directory:
                norm_dir = os.path.abspath(directory)
                conn.execute("DELETE FROM file_fts WHERE filepath LIKE ?", (norm_dir + "%",))
                conn.execute("DELETE FROM index_meta WHERE directory = ?", (norm_dir,))
            else:
                conn.execute("DELETE FROM file_fts")
                conn.execute("DELETE FROM index_meta")

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None


_GLOBAL_INDEX: Optional[LocalSearchIndex] = None

def get_search_index() -> LocalSearchIndex:
    global _GLOBAL_INDEX
    if _GLOBAL_INDEX is None:
        _GLOBAL_INDEX = LocalSearchIndex()
    return _GLOBAL_INDEX


# ==============================================================================
# Canonical A.U.R.A. Research Tools (Strict Control Plane Contract Alignment)
# ==============================================================================

def search_files_by_name(parameters: Dict[str, Any]) -> Tuple[bool, str]:
    """
    Search for files matching a specific name pattern across local directories.
    Parameters:
      - directory (str): Root directory to search within (defaults to cwd or D:\\).
      - pattern (str): Filename or glob pattern (e.g. '*.py', 'report.pdf').
    """
    root_dir = parameters.get("directory", "")
    pattern = parameters.get("pattern", "")

    if not pattern:
        return False, "Missing pattern parameter."

    if not root_dir:
        root_dir = os.getcwd()
    root_dir = os.path.abspath(root_dir)

    if not os.path.exists(root_dir):
        return False, f"Directory '{root_dir}' does not exist."

    # Fast-path: Check indexed database if present
    idx = get_search_index()
    if idx.is_indexed(root_dir):
        matches = idx.search_names(pattern, directory=root_dir, limit=50)
        if matches:
            header = f"Found {len(matches)} file(s) matching '{pattern}' in index ({root_dir}):"
            formatted = "\n".join(f"- {p}" for p in matches[:25])
            if len(matches) > 25:
                formatted += f"\n...and {len(matches) - 25} more."
            return True, f"{header}\n{formatted}"

    matches = []
    max_matches = 100
    pattern_lower = pattern.lower()

    try:
        for dirpath, dirnames, filenames in os.walk(root_dir):
            dirnames[:] = [d for d in dirnames if d.lower() not in DEFAULT_IGNORED_DIRS]

            for filename in filenames:
                if fnmatch.fnmatchcase(filename.lower(), pattern_lower):
                    matches.append(os.path.join(dirpath, filename))
                    if len(matches) >= max_matches:
                        break
            if len(matches) >= max_matches:
                break

        if not matches:
            return True, f"No files found matching '{pattern}' in {root_dir}"

        # Sort matches by relevance (exact match first, then prefix, then substring)
        def _match_relevance(path: str) -> int:
            base = os.path.basename(path).lower()
            if base == pattern_lower:
                return 0
            if base.startswith(pattern_lower.replace("*", "")):
                return 1
            return 2

        matches.sort(key=_match_relevance)

        header = f"Found {len(matches)} file(s) matching '{pattern}' in {root_dir}:"
        formatted = "\n".join(f"- {p}" for p in matches[:25])
        if len(matches) > 25:
            formatted += f"\n...and {len(matches) - 25} more."
        return True, f"{header}\n{formatted}"
    except Exception as e:
        return False, f"Error searching files: {e}"


def search_files_by_content(parameters: Dict[str, Any]) -> Tuple[bool, str]:
    """
    Search for a specific query string or keyword within documents.
    Supports text formats as well as rich documents (.pdf, .docx, .md, .csv).
    Parameters:
      - directory (str): Root directory to search within.
      - query (str): Text query or keyword to find.
      - extension (str): File extension filter (e.g. '.txt', '.pdf', '.docx', or '*' for all).
    """
    root_dir = parameters.get("directory", "")
    query = parameters.get("query", "")
    extension = parameters.get("extension") or "*"

    if not query:
        return False, "Missing query parameter."

    if not root_dir:
        root_dir = os.getcwd()
    root_dir = os.path.abspath(root_dir)

    if not os.path.isdir(root_dir):
        return False, f"Search directory does not exist: {root_dir}"

    # Fast path: Check FTS5 index if the directory is indexed
    idx = get_search_index()
    if idx.is_indexed(root_dir):
        fts_hits = idx.search_content(query, directory=root_dir, limit=15)
        if fts_hits:
            lines = [f"Found query '{query}' in {len(fts_hits)} indexed file(s) (ranked by BM25):"]
            for hit in fts_hits:
                snippet_clean = hit["snippet"].replace("\n", " ").strip()
                lines.append(f"\n- File: {hit['filepath']}\n  Match: {snippet_clean}")
            return True, "\n".join(lines)

    # Resolve target extensions
    if extension in ("*", "all"):
        target_exts = DEFAULT_DOCUMENT_EXTENSIONS
    elif "," in extension:
        target_exts = {e.strip().lower() if e.strip().startswith(".") else f".{e.strip().lower()}" for e in extension.split(",")}
    else:
        norm_ext = extension.strip().lower()
        if not norm_ext.startswith("."):
            norm_ext = f".{norm_ext}"
        target_exts = {norm_ext}

    matches: List[Tuple[str, int, str]] = []
    max_files_to_read = 500
    max_matches = 20
    files_read = 0
    query_lower = query.lower()

    try:
        for dirpath, dirnames, filenames in os.walk(root_dir):
            dirnames[:] = [d for d in dirnames if d.lower() not in DEFAULT_IGNORED_DIRS]

            for filename in filenames:
                ext = os.path.splitext(filename)[1].lower()
                if ext not in target_exts:
                    continue

                filepath = os.path.join(dirpath, filename)
                try:
                    if os.path.getsize(filepath) > MAX_INSPECT_FILE_SIZE_BYTES:
                        continue

                    if ext in (".pdf", ".docx"):
                        extracted_text = DocumentExtractor.extract_text_quick(filepath)
                        for line_idx, line in enumerate(extracted_text.splitlines(), 1):
                            if query_lower in line.lower():
                                snippet = line.strip()
                                if len(snippet) > 120:
                                    snippet = snippet[:117] + "..."
                                matches.append((filepath, line_idx, snippet))
                                if len(matches) >= max_matches:
                                    break
                    else:
                        with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
                            for line_idx, line in enumerate(f, 1):
                                if query_lower in line.lower():
                                    snippet = line.strip()
                                    if len(snippet) > 120:
                                        snippet = snippet[:117] + "..."
                                    matches.append((filepath, line_idx, snippet))
                                    if len(matches) >= max_matches:
                                        break
                except Exception:
                    pass

                files_read += 1
                if files_read >= max_files_to_read or len(matches) >= max_matches:
                    break

            if files_read >= max_files_to_read or len(matches) >= max_matches:
                break

        if not matches:
            return True, f"No files found containing '{query}' in {root_dir}"

        lines = [f"Found query '{query}' in {len(matches)} location(s) in {root_dir}:"]
        for fp, lno, snip in matches:
            lines.append(f"- {fp} (line {lno}): {snip}")
        return True, "\n".join(lines)
    except Exception as e:
        return False, f"Error searching file contents: {e}"


SOURCE_ICONS = {
    'reddit.com': 'reddit',
    'github.com': 'github',
    'huggingface.co': 'huggingface',
    'x.com': 'x',
    'twitter.com': 'x',
    'stackoverflow.com': 'stackoverflow',
    'arxiv.org': 'arxiv',
    'news.ycombinator.com': 'hackernews',
    'youtube.com': 'youtube',
    'wikipedia.org': 'wikipedia',
}

USER_AGENT = 'AURA-1.0/1.0 local research client'


def _domain(url: str) -> str:
    try:
        return urlparse(url).netloc.casefold()
    except Exception:
        return ''


def _decode_bing_redirect(url: str) -> str:
    """Decode the real destination from Bing /ck/a redirect links."""
    try:
        if '/ck/a' not in url:
            return url
        parsed = urlparse(url)
        u = None
        for pair in parsed.query.split('&'):
            if pair.startswith('u='):
                u = pair[2:]
                break
        if not u:
            return url
        import base64
        enc = u
        if enc.startswith('a1'):  # Bing prefixes 'a1' before the URL-safe base64
            enc = enc[2:]
        pad = '=' * (-len(enc) % 4)
        decoded = base64.urlsafe_b64decode(enc + pad).decode('utf-8', 'replace')
        if decoded.startswith(('http://', 'https://')):
            return decoded.rstrip('!')
        return url
    except Exception:
        return url


def _source_icon(url: str) -> str:
    domain = _domain(url)
    for key, icon in SOURCE_ICONS.items():
        if domain == key or domain.endswith('.' + key):
            return icon
    return 'web'


def _clean_html(text: str, max_chars: int) -> str:
    """Strip scripts/styles and collapse whitespace without interpreting markup."""
    try:
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(text, 'html.parser')
        for tag in soup(['script', 'style', 'noscript']):
            tag.decompose()
        text = soup.get_text(' ', strip=True)
    except Exception:
        text = re.sub(r'<[^>]+>', ' ', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return text[:max_chars]


def research_web(parameters: Optional[Dict[str, Any]] = None, **kwargs) -> Tuple[bool, str]:
    """
    Deep web research across general search and named communities.
    Fetches real pages (Reddit, GitHub, Hugging Face, X and other sites) and returns
    structured sources. This is web-page retrieval, not an external API service.
    """
    params = parameters if isinstance(parameters, dict) else kwargs
    query = (params.get('query') or '').strip()
    site = (params.get('site') or '').strip().casefold()
    try:
        max_sources = int(params.get('max_sources') or 8)
    except Exception:
        max_sources = 8
    if not query:
        return False, 'Research query is required'
    if max_sources < 1 or max_sources > 20:
        return False, 'max_sources must be between 1 and 20'

    sites = {'reddit': 'site:reddit.com', 'github': 'site:github.com',
             'huggingface': 'site:huggingface.co', 'x': 'site:x.com',
             'twitter': 'site:twitter.com'}
    q = query
    if site in sites:
        q = sites[site] + ' ' + query
    elif site:
        q = f'site:{site} ' + query

    hrefs = []
    # Primary engine: DuckDuckGo HTML. A 202 bot-challenge (or any transport error)
    # must NOT abort research — fall through to the resilient fallback engines below.
    response = None
    try:
        import requests
        response = requests.get(
            'https://html.duckduckgo.com/html/?q=' + quote(q),
            headers={'User-Agent': USER_AGENT, 'Accept-Language': 'en-US,en'},
            timeout=20,
        )
        if response.status_code != 200:
            response = None
    except Exception:
        response = None

    if response is not None:
        try:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(response.text, 'html.parser')
            for link in soup.select('a.result__a'):
                href = link.get('href') or ''
                title = link.get_text(' ', strip=True)
                if not href:
                    continue
                snippet = ''
                parent = link.find_parent('div', class_='result')
                if parent:
                    sn = parent.select_one('.result__snippet')
                    if sn:
                        snippet = sn.get_text(' ', strip=True)
                hrefs.append({'title': title, 'url': href, 'snippet': snippet})
                if len(hrefs) >= max_sources:
                    break
        except Exception as e:
            hrefs = []

    # Resilient fallback chain for networks that bot-block scraped HTML engines.
    if not hrefs:
        # Engine 2: Bing HTML (works on some networks).
        try:
            from bs4 import BeautifulSoup
            bing_url = 'https://www.bing.com/search?q=' + quote(q) + '&setlang=en'
            bing_response = requests.get(
                bing_url,
                headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                                       'AppleWebKit/537.36 (KHTML, like Gecko) '
                                       'Chrome/124.0.0.0 Safari/537.36',
                         'Accept-Language': 'en-US,en'},
                timeout=20,
            )
            bing_response.raise_for_status()
            bs = BeautifulSoup(bing_response.text, 'html.parser')
            for li in bs.select('li.b_algo'):
                a = li.select_one('h2 a')
                if not a:
                    continue
                href = a.get('href') or ''
                title = a.get_text(' ', strip=True)
                p = li.select_one('.b_caption p, .b_algoSlug')
                snippet = p.get_text(' ', strip=True) if p else ''
                hrefs.append({'title': title, 'url': href, 'snippet': snippet})
                if len(hrefs) >= max_sources:
                    break
            # Guard against off-topic Bing promo/community sidebars on bot-challenged requests
            q_terms = [t for t in re.findall(r'[a-z0-9]{3,}', query.casefold()) if t not in ('the', 'for', 'and', 'with', 'docs', 'documentation')]
            if hrefs and q_terms:
                if not any(any(t in (h['title'] + ' ' + h['url'] + ' ' + h['snippet']).casefold() for t in q_terms) for h in hrefs):
                    hrefs = []
        except Exception:
            hrefs = []

    # Engine 2.5: DuckDuckGo Lite (text-first HTML, rarely bot-challenged compared to /html/)
    if not hrefs:
        try:
            from bs4 import BeautifulSoup
            lite_resp = requests.post(
                'https://lite.duckduckgo.com/lite/',
                data={'q': q},
                headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0.0.0 Safari/537.36',
                         'Accept-Language': 'en-US,en'},
                timeout=15,
            )
            if lite_resp.status_code == 200:
                lsoup = BeautifulSoup(lite_resp.text, 'html.parser')
                for link in lsoup.select('a.result-link'):
                    href = link.get('href') or ''
                    title = link.get_text(' ', strip=True)
                    if not href or not title:
                        continue
                    hrefs.append({'title': title, 'url': href, 'snippet': ''})
                    if len(hrefs) >= max_sources:
                        break
        except Exception:
            hrefs = []

    # Engine 3 (final): real Playwright-driven web search (Browser Agent tool).
    # Works even when HTML engines return bot challenges (DDG 202 / Bing empty).
    if not hrefs:
        try:
            from agents.browser_agent import web_search as _browser_web_search
            _ok, _msg = _browser_web_search({'query': query, 'site': site or None,
                                             'max_results': max_sources})
            if _ok:
                parsed = json.loads(_msg) if isinstance(_msg, str) else _msg
                if isinstance(parsed, list):
                    hrefs = [{'title': (r.get('title') or '')[:200],
                              'url': r.get('url') or '',
                              'snippet': (r.get('snippet') or '')[:300]}
                             for r in parsed if r.get('url')]
        except Exception:
            hrefs = []

    q_lower = query.casefold()
    rows = []
    for row in hrefs:
        url = row['url']
        if url.startswith('/'):
            continue
        if url.startswith('//'):
            url = 'https:' + url
        url = _decode_bing_redirect(url)
        if not url.startswith(('http://', 'https://')):
            continue
        dom = _domain(url)
        # Filter off-topic promo widgets (e.g. Bing sidebar TikTok promo links on non-TikTok queries)
        if 'tiktok.com' in dom and 'tiktok' not in q_lower:
            continue
        rows.append({
            'title': row['title'][:200],
            'url': url,
            'domain': dom,
            'icon': _source_icon(url),
            'snippet': row['snippet'][:300],
        })

    payload = {'query': query, 'site': site or None, 'sources': rows, 'source_count': len(rows)}
    return True, json.dumps(payload, ensure_ascii=False)


def _is_public_http_url(url: str) -> bool:
    """Reject loopback, link-local, private and non-public hosts for outbound fetches."""
    try:
        parsed = urlparse(url)
        if parsed.scheme not in ('http', 'https') or not parsed.hostname:
            return False
        host = parsed.hostname.casefold().strip('.')
        if host in ('localhost', '127.0.0.1', '::1', '0.0.0.0'):
            return False
        if host.endswith('.local') or host.endswith('.localhost'):
            return False
        import ipaddress
        try:
            ip = ipaddress.ip_address(host)
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                return False
        except ValueError:
            pass
        return True
    except Exception:
        return False


def fetch_source(parameters: Optional[Dict[str, Any]] = None, **kwargs) -> Tuple[bool, str]:
    """Fetch one source page and return cleaned, length-bounded text."""
    params = parameters if isinstance(parameters, dict) else kwargs
    url = (params.get('url') or '').strip()
    if not _is_public_http_url(url):
        return False, 'A public http(s) URL is required'
    try:
        max_chars = int(params.get('max_chars') or 4000)
        max_chars = max(200, min(max_chars, 12000))
    except Exception:
        max_chars = 4000
    try:
        import requests
        response = requests.get(
            url,
            headers={'User-Agent': USER_AGENT, 'Accept-Language': 'en-US,en'},
            timeout=25,
        )
        response.raise_for_status()
        content_type = response.headers.get('content-type', '')
        if 'text' not in content_type and 'html' not in content_type:
            return False, f'Unsupported content type: {content_type}'
        text = _clean_html(response.text, max_chars)
    except Exception as e:
        return False, f'Source fetch unavailable: {type(e).__name__}'
    if not text:
        return False, 'Source returned no readable text'
    return True, text


# TOOL REGISTRY strictly aligned with backend/core/tools.py canonical contract
TOOL_REGISTRY = {
    "search_files_by_name": search_files_by_name,
    "search_files_by_content": search_files_by_content,
    "research_web": research_web,
    "fetch_source": fetch_source,
}


class ResearchToolProvider:
    """
    Implements contracts.interfaces.IResearchToolProvider Protocol (PEP 544).
    Provides structured dictionary responses for cross-specialist contracts.
    """
    def __init__(self, index: Optional[LocalSearchIndex] = None):
        self.index = index or get_search_index()

    def search_files_by_name(self, directory: str, pattern: str) -> Dict[str, Any]:
        success, message = search_files_by_name({"directory": directory, "pattern": pattern})
        return {
            "success": success,
            "directory": directory,
            "pattern": pattern,
            "output": message
        }

    def search_files_by_content(self, directory: str, query: str, extension: str = ".txt") -> Dict[str, Any]:
        success, message = search_files_by_content({"directory": directory, "query": query, "extension": extension})
        return {
            "success": success,
            "directory": directory,
            "query": query,
            "extension": extension,
            "output": message
        }

    def research_web(self, query: str, site: Optional[str] = None, max_sources: int = 8) -> Dict[str, Any]:
        success, message = research_web({'query': query, 'site': site, 'max_sources': max_sources})
        parsed = {}
        if success:
            try:
                parsed = json.loads(message)
            except Exception:
                parsed = {'sources': message}
        return {'success': success, 'query': query, 'result': parsed}

    def fetch_source(self, url: str, max_chars: int = 4000) -> Dict[str, Any]:
        success, message = fetch_source({'url': url, 'max_chars': max_chars})
        return {'success': success, 'url': url, 'text': message}

    def read_document(self, path: str, page: Optional[int] = None, max_chars: int = 4000) -> Dict[str, Any]:
        doc = DocumentExtractor.extract_document(path)
        return doc.to_dict()
