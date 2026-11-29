"""
Unit and integration tests for A.U.R.A. Research Specialist Agent.
Verifies Document Understanding, Local FTS5 Indexing, and Canonical Tool Contracts.
"""
import os
import sys
import tempfile
import pytest
from pathlib import Path

# Ensure repository root is on sys.path for contract imports
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

backend_dir = REPO_ROOT / "backend"
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

try:
    import pymupdf as fitz
except ImportError:
    try:
        import fitz
    except ImportError:
        fitz = None

import docx

from agents.research_agent import (
    TOOL_REGISTRY,
    LocalSearchIndex,
    DocumentExtractor,
    ResearchToolProvider,
    search_files_by_name,
    search_files_by_content,
    _decode_bing_redirect,
    DEFAULT_IGNORED_DIRS,
)
from contracts.interfaces import IResearchToolProvider


CANONICAL_RESEARCH_TOOLS = {
    "search_files_by_name",
    "search_files_by_content",
    "research_web",
    "fetch_source",
}


def test_research_registry_strictly_canonical():
    """Verify tool registry contains exactly the registered canonical tools."""
    assert "search_files_by_name" in TOOL_REGISTRY
    assert "search_files_by_content" in TOOL_REGISTRY
    assert "research_web" in TOOL_REGISTRY
    assert "fetch_source" in TOOL_REGISTRY
    # Enforce NO unregistered tools in TOOL_REGISTRY
    assert set(TOOL_REGISTRY) == CANONICAL_RESEARCH_TOOLS, (
        f"Expected canonical research tools, found {list(TOOL_REGISTRY.keys())}"
    )


def test_decode_bing_redirect_plain_payload():
    """A normal Bing /ck/a u= base64 payload decodes to the real URL."""
    import base64
    target = "https://example.com/article"
    payload = base64.urlsafe_b64encode(target.encode()).decode().rstrip("=")
    url = "https://www.bing.com/ck/a?...&u=" + payload + "&ntb=1"
    assert _decode_bing_redirect(url) == target


def test_decode_bing_redirect_a1_prefix():
    """Fix 5: Bing prefixes its URL-safe base64 with 'a1' — must be stripped first."""
    import base64
    target = "https://github.com/ggml-org/llama.cpp"
    payload = base64.urlsafe_b64encode(target.encode()).decode().rstrip("=")
    url = "https://www.bing.com/ck/a?q=x&u=a1" + payload + "&ntb=1"
    assert _decode_bing_redirect(url) == target


def test_decode_bing_redirect_non_bing_passthrough():
    assert _decode_bing_redirect("https://example.com/page") == "https://example.com/page"
    assert _decode_bing_redirect("https://www.bing.com/search?q=hello") == "https://www.bing.com/search?q=hello"


def test_research_protocol_conformance():
    """Verify runtime checkability against IResearchToolProvider Protocol (PEP 544)."""
    provider = ResearchToolProvider()
    assert isinstance(provider, IResearchToolProvider)

    with tempfile.TemporaryDirectory() as tmp_dir:
        test_file = Path(tmp_dir) / "sample.txt"
        test_file.write_text("AURA research verification protocol", encoding="utf-8")

        res_name = provider.search_files_by_name(tmp_dir, "*.txt")
        assert res_name["success"] is True
        assert "sample.txt" in res_name["output"]

        res_content = provider.search_files_by_content(tmp_dir, "verification")
        assert res_content["success"] is True
        assert "verification" in res_content["output"]


def test_search_files_by_name_validation_and_behavior():
    """Verify search_files_by_name parameter validation and directory traversal."""
    # Missing pattern
    ok, err = search_files_by_name({"directory": "D:\\", "pattern": ""})
    assert not ok
    assert "Missing pattern" in err

    # Non-existent directory
    ok, err = search_files_by_name({"directory": "Z:\\invalid_path_404", "pattern": "*.txt"})
    assert not ok
    assert "does not exist" in err

    with tempfile.TemporaryDirectory() as tmp_dir:
        (Path(tmp_dir) / "alpha.py").write_text("print(1)", encoding="utf-8")
        (Path(tmp_dir) / "beta.txt").write_text("hello", encoding="utf-8")

        # Ignored dir
        git_dir = Path(tmp_dir) / ".git"
        git_dir.mkdir()
        (git_dir / "hidden.py").write_text("secret", encoding="utf-8")

        ok, out = search_files_by_name({"directory": tmp_dir, "pattern": "*.py"})
        assert ok
        assert "alpha.py" in out
        assert "hidden.py" not in out


def test_search_files_by_content_text():
    """Verify content searching across standard text files with snippet extraction."""
    # Missing query
    ok, err = search_files_by_content({"directory": "D:\\", "query": ""})
    assert not ok
    assert "Missing query" in err

    with tempfile.TemporaryDirectory() as tmp_dir:
        doc_file = Path(tmp_dir) / "notes.txt"
        doc_file.write_text("Line 1: preamble\nLine 2: target keyword inside\nLine 3: conclusion", encoding="utf-8")

        ok, out = search_files_by_content({"directory": tmp_dir, "query": "target keyword"})
        assert ok
        assert "notes.txt" in out
        assert "line 2" in out
        assert "target keyword" in out

        # Missing query match
        ok, out_miss = search_files_by_content({"directory": tmp_dir, "query": "nonexistent_token"})
        assert ok
        assert "No files found containing" in out_miss


def test_pdf_document_understanding():
    """Verify PDF multi-page extraction, metadata, and content searching."""
    if fitz is None:
        pytest.skip("PyMuPDF not installed")

    with tempfile.TemporaryDirectory() as tmp_dir:
        pdf_path = os.path.join(tmp_dir, "research_memo.pdf")
        doc = fitz.open()
        p1 = doc.new_page()
        p1.insert_text((50, 72), "AURA Intelligence Architecture Page 1")
        p2 = doc.new_page()
        p2.insert_text((50, 72), "Autonomous Retrieval Systems Page 2")
        doc.set_metadata({"title": "AURA Architecture Whitepaper", "author": "Research Team"})
        doc.save(pdf_path)
        doc.close()

        parsed = DocumentExtractor.extract_document(pdf_path)
        assert parsed.error is None
        assert parsed.metadata.page_count == 2
        assert parsed.metadata.title == "AURA Architecture Whitepaper"
        assert parsed.metadata.author == "Research Team"
        assert len(parsed.sections) == 2
        assert parsed.sections[0].title == "Page 1"
        assert "AURA Intelligence Architecture" in parsed.sections[0].content

        # Content search inside PDF
        ok, out = search_files_by_content({
            "directory": tmp_dir,
            "query": "Autonomous Retrieval",
            "extension": ".pdf"
        })
        assert ok
        assert "research_memo.pdf" in out
        assert "Autonomous Retrieval" in out


def test_docx_document_understanding():
    """Verify DOCX headings, paragraphs, tables extraction, and content searching."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        docx_path = os.path.join(tmp_dir, "specs.docx")
        doc_w = docx.Document()
        doc_w.core_properties.title = "System Specifications"
        doc_w.core_properties.author = "Lead Architect"
        doc_w.add_heading("Hardware Boundaries", level=1)
        doc_w.add_paragraph("The memory budget is capped at 5.2 GB VRAM on RTX 3060.")

        tbl = doc_w.add_table(rows=2, cols=2)
        tbl.rows[0].cells[0].text = "Component"
        tbl.rows[0].cells[1].text = "Target"
        tbl.rows[1].cells[0].text = "Research Agent"
        tbl.rows[1].cells[1].text = "FTS5 + Documents"
        doc_w.save(docx_path)

        parsed = DocumentExtractor.extract_document(docx_path)
        assert parsed.error is None
        assert parsed.metadata.title == "System Specifications"
        assert any(s.title == "Hardware Boundaries" for s in parsed.sections)
        assert len(parsed.tables) == 1

        # Content search inside DOCX
        ok, out = search_files_by_content({
            "directory": tmp_dir,
            "query": "5.2 GB VRAM",
            "extension": ".docx"
        })
        assert ok
        assert "specs.docx" in out
        assert "5.2 GB VRAM" in out


def test_markdown_and_csv_understanding():
    """Verify Markdown frontmatter/headings and CSV tabular extraction."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        md_path = Path(tmp_dir) / "notes.md"
        md_path.write_text(
            "---\ntitle: Agent Guidelines\nauthor: Antigravity\n---\n"
            "# Introduction\nWelcome to AURA.\n"
            "## Section A\nAlways verify evidence.\n",
            encoding="utf-8"
        )

        csv_path = Path(tmp_dir) / "metrics.csv"
        csv_path.write_text(
            "id,metric,value\n1,latency_ms,4.2\n2,precision_at_k,0.96\n",
            encoding="utf-8"
        )

        parsed_md = DocumentExtractor.extract_document(str(md_path))
        assert parsed_md.metadata.title == "Agent Guidelines"
        assert parsed_md.metadata.author == "Antigravity"
        assert any(s.title == "Introduction" for s in parsed_md.sections)

        parsed_csv = DocumentExtractor.extract_document(str(csv_path))
        assert parsed_csv.error is None
        assert "latency_ms" in parsed_csv.full_text

        # Search content in CSV
        ok, out = search_files_by_content({
            "directory": tmp_dir,
            "query": "precision_at_k",
            "extension": ".csv"
        })
        assert ok
        assert "metrics.csv" in out


def test_rich_documents_indexing_and_bm25_retrieval():
    """Verify PDF and DOCX files are indexed by SQLite FTS5 and searchable via BM25."""
    if fitz is None:
        pytest.skip("PyMuPDF not installed")

    with tempfile.TemporaryDirectory() as tmp_dir:
        db_path = os.path.join(tmp_dir, "rich_index.db")

        pdf_path = os.path.join(tmp_dir, "neural_report.pdf")
        doc_pdf = fitz.open()
        p = doc_pdf.new_page()
        p.insert_text((50, 72), "Dense vector embeddings accelerate neural semantic discovery.")
        doc_pdf.save(pdf_path)
        doc_pdf.close()

        docx_path = os.path.join(tmp_dir, "quantum_brief.docx")
        doc_w = docx.Document()
        doc_w.add_paragraph("Quantum annealing optimizes combinatorial constraint solvers.")
        doc_w.save(docx_path)

        index = LocalSearchIndex(db_path=db_path)
        stats = index.index_directory(tmp_dir)
        assert stats["success"] is True
        assert stats["indexed_files"] >= 2

        # Incremental indexing check (unmodified files skipped)
        stats_inc = index.index_directory(tmp_dir)
        assert stats_inc["skipped_unmodified"] >= 2
        assert stats_inc["indexed_files"] == 0

        pdf_hits = index.search_content("dense vector embeddings", directory=tmp_dir)
        assert len(pdf_hits) >= 1
        assert "neural_report.pdf" in pdf_hits[0]["filepath"]

        docx_hits = index.search_content("quantum annealing", directory=tmp_dir)
        assert len(docx_hits) >= 1
        assert "quantum_brief.docx" in docx_hits[0]["filepath"]

        # Search names
        name_hits = index.search_names("*.pdf", directory=tmp_dir)
        assert len(name_hits) >= 1
        assert "neural_report.pdf" in name_hits[0]

        index.close()
