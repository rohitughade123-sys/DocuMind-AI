from unittest.mock import patch

from app.services.llm_provider import LLMResponse


def test_hybrid_semantic_keyword_search(client):
    ws = client.get("/api/workspaces").json()[0]
    for mode in ("hybrid", "semantic", "keyword"):
        res = client.post(
            "/api/search",
            json={
                "workspace_id": ws["id"],
                "query": "Reciprocal Rank Fusion BM25",
                "mode": mode,
                "top_k": 5,
                "save_search": mode == "hybrid",
            },
        )
        assert res.status_code == 200
        body = res.json()
        assert len(body["results"]) >= 1
        assert body["results"][0]["page_number"] >= 1
        assert "document_name" in body["results"][0]

    saved = client.get(f"/api/search/saved?workspace_id={ws['id']}").json()
    assert len(saved) >= 1


def test_rag_chat_with_mocked_llm_and_citations(client):
    ws = client.get("/api/workspaces").json()[0]
    conv = client.post(
        "/api/chat/conversations",
        json={"workspace_id": ws["id"], "title": "RAG Test"},
    ).json()

    fake_resp = LLMResponse(
        text="Reciprocal Rank Fusion combines semantic and BM25 rankings using 1 / (60 + rank) [Source 1].\n\nSuggested Follow-ups:\n- What chunk overlap was used?",
        provider="gemini",
        model="gemini-2.5-flash",
        prompt_tokens=200,
        completion_tokens=40,
        latency_ms=120.0,
    )
    with patch("app.services.rag.generate_text", return_value=fake_resp):
        res = client.post(
            f"/api/chat/conversations/{conv['id']}/ask",
            json={"question": "How does RRF combine retrieval rankings?", "retrieval_mode": "hybrid"},
        )
    assert res.status_code == 200
    msg = res.json()["assistant_message"]
    assert msg["grounded"] is True
    assert len(msg["citations"]) >= 1
    assert msg["citations"][0]["verified"] is True
    assert msg["citations"][0]["page_number"] >= 1


def test_rag_chat_honest_missing_key_handling(client):
    ws = client.get("/api/workspaces").json()[0]
    conv = client.post("/api/chat/conversations", json={"workspace_id": ws["id"]}).json()
    res = client.post(
        f"/api/chat/conversations/{conv['id']}/ask",
        json={"question": "Explain chunk overlap"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["error"] is not None
    assert "GEMINI_API_KEY" in body["error"]
    # Real retrieved passages are still surfaced as citations
    assert len(body["assistant_message"]["citations"]) >= 1


def test_evaluation_endpoint(client):
    ws = client.get("/api/workspaces").json()[0]
    res = client.post(
        "/api/evaluation/run",
        json={"workspace_id": ws["id"], "mode": "hybrid", "top_k": 5},
    )
    assert res.status_code == 200
    metrics = res.json()["metrics"]
    assert 0.0 <= metrics["precision_at_k"] <= 1.0
    assert 0.0 <= metrics["recall_at_k"] <= 1.0
    assert 0.0 <= metrics["mrr"] <= 1.0
    assert metrics["avg_latency_ms"] >= 0.0
