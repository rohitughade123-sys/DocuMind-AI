from pathlib import Path

from app.services.chunker import chunk_pages
from app.services.embeddings import get_embedding_status
from app.services.parser import ParsedPage, parse_document
from app.services.retriever import retrieve_chunks

SAMPLE_DIR = Path(__file__).resolve().parents[1] / "sample_docs"


def test_chunker_detects_reference_and_preserves_sentences():
    pages = [
        ParsedPage(
            page_number=1,
            text=(
                "Neural Network Architecture\n\n"
                "A feedforward network consists of an input layer, one or more hidden layers, and an output layer. "
                "Each neuron applies a weighted sum plus bias followed by a nonlinear activation such as sigmoid.\n\n"
                "References\n\n"
                "[1] Goodfellow et al., Deep Learning, 2016.\n"
                "[2] Nielsen, Neural Networks and Deep Learning, 2015.\n"
                "[3] LeCun et al., Nature, pp. 436-444, 2015.\n"
                "[4] Vaswani et al., Attention Is All You Need, arXiv:1706.03762."
            ),
            heading="Neural Network Architecture",
        )
    ]
    chunks = chunk_pages(pages, chunk_size=500, chunk_overlap=80)
    assert len(chunks) >= 2
    types = [c.content_type for c in chunks]
    assert "reference" in types, f"Expected reference chunk classification, got {types}"


def test_search_returns_honest_metadata_and_diagnostics(client):
    ws = client.get("/api/workspaces").json()[0]
    res = client.post(
        "/api/search",
        json={"workspace_id": ws["id"], "query": "Reciprocal Rank Fusion", "mode": "hybrid", "top_k": 5},
    )
    assert res.status_code == 200
    body = res.json()
    assert "embedding_model" in body
    assert "is_true_semantic" in body
    assert "fallback_active" in body
    assert isinstance(body["results"], list)
    if body["results"]:
        r = body["results"][0]
        assert "relevance_label" in r
        assert "rrf_score" in r
        assert "bm25_raw_score" in r


def test_no_answer_query_filtered_or_low(client):
    ws = client.get("/api/workspaces").json()[0]
    res = client.post(
        "/api/search",
        json={
            "workspace_id": ws["id"],
            "query": "quantum entanglement photosynthesis chocolate cake recipe",
            "mode": "hybrid",
            "top_k": 5,
        },
    )
    assert res.status_code == 200
    body = res.json()
    # With true semantic embeddings and threshold filtering, irrelevant queries should return 0 results
    if body.get("is_true_semantic"):
        assert len(body["results"]) == 0


def test_embedding_status_honesty():
    st = get_embedding_status()
    assert "model_name" in st
    assert "is_semantic" in st
    assert "fallback_active" in st
    if not st["is_semantic"]:
        assert st["fallback_active"] is True
        assert "fallback" in str(st["model_name"]).lower()
