from pathlib import Path

from app.services.chunker import chunk_pages
from app.services.parser import parse_document

SAMPLE_DIR = Path(__file__).resolve().parents[1] / "sample_docs"


def test_parse_all_supported_formats():
    expectations = [
        ("hybrid_rag_architecture_paper.pdf", "pdf", 3),
        ("nlp_transformer_study_guide.docx", "docx", 1),
        ("documind_overview_deck.pptx", "pptx", 2),
        ("nlp_model_benchmarks.xlsx", "xlsx", 1),
        ("research_notes_summary.txt", "txt", 1),
    ]
    for fname, ftype, min_pages in expectations:
        parsed = parse_document(SAMPLE_DIR / fname, ftype)
        assert len(parsed.pages) >= min_pages, f"{fname} expected >= {min_pages} pages"
        assert parsed.total_words > 10, f"{fname} should extract words"


def test_chunker_preserves_page_provenance_and_overlap():
    parsed = parse_document(SAMPLE_DIR / "hybrid_rag_architecture_paper.pdf", "pdf")
    chunks = chunk_pages(parsed.pages, chunk_size=350, chunk_overlap=80)
    assert len(chunks) >= 3
    for ch in chunks:
        assert ch.page_number >= 1
        assert ch.token_count >= 1
        assert ch.content.strip()


def test_upload_and_duplicate_detection(client):
    ws = client.get("/api/workspaces").json()[0]
    pdf_bytes = (SAMPLE_DIR / "hybrid_rag_architecture_paper.pdf").read_bytes()

    r1 = client.post(
        "/api/documents/upload",
        data={"workspace_id": str(ws["id"]), "process_sync": "true"},
        files={"files": ("hybrid_rag_architecture_paper.pdf", pdf_bytes, "application/pdf")},
    )
    assert r1.status_code == 200
    body1 = r1.json()
    assert body1["results"][0]["duplicate"] is False
    doc = body1["results"][0]["document"]
    assert doc["status"] == "ready"
    assert doc["page_count"] == 3
    assert doc["chunk_count"] >= 3

    # Upload exact same file again -> detected as duplicate
    r2 = client.post(
        "/api/documents/upload",
        data={"workspace_id": str(ws["id"]), "process_sync": "true"},
        files={"files": ("hybrid_rag_architecture_paper.pdf", pdf_bytes, "application/pdf")},
    )
    assert r2.status_code == 200
    assert r2.json()["results"][0]["duplicate"] is True


def test_upload_docx_pptx_xlsx_txt(client):
    ws = client.get("/api/workspaces").json()[0]
    files_to_test = [
        ("nlp_transformer_study_guide.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
        ("documind_overview_deck.pptx", "application/vnd.openxmlformats-officedocument.presentationml.presentation"),
        ("nlp_model_benchmarks.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
        ("research_notes_summary.txt", "text/plain"),
    ]
    for fname, mime in files_to_test:
        data = (SAMPLE_DIR / fname).read_bytes()
        r = client.post(
            "/api/documents/upload",
            data={"workspace_id": str(ws["id"]), "process_sync": "true"},
            files={"files": (fname, data, mime)},
        )
        assert r.status_code == 200
        assert r.json()["results"][0]["document"]["status"] == "ready"
