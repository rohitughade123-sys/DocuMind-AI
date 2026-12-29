from pathlib import Path
import httpx

BASE = "https://documind-ai-backend-4rws.onrender.com"
FE = "https://documind-ai-opal.vercel.app"
c = httpx.Client(timeout=60.0)

# 1. Full health + CORS check
h = c.get(f"{BASE}/api/health", headers={"Origin": FE})
print("1. HEALTH:", h.status_code, h.json())
print("   CORS_ALLOW_ORIGIN:", h.headers.get("access-control-allow-origin"))

# 2. Verify frontend loads without login wall
fe_resp = c.get(FE, follow_redirects=True)
print("2. FRONTEND:", fe_resp.status_code, "has_documind_title=", "DocuMind AI" in fe_resp.text)

# 3. Create two independent anonymous sessions
s1 = c.post(f"{BASE}/api/sessions").json()
s2 = c.post(f"{BASE}/api/sessions").json()
t1, w1 = s1["session_token"], s1["workspace"]["id"]
t2, w2 = s2["session_token"], s2["workspace"]["id"]
print("3. SESSIONS_CREATED: ws1=", w1, "ws2=", w2, "tokens_distinct=", t1 != t2)

try:
    # 4. Upload real PDF into ws1
    pdf_path = Path("backend/sample_docs/hybrid_rag_architecture_paper.pdf")
    up = c.post(
        f"{BASE}/api/documents/upload",
        headers={"X-Session-Token": t1},
        data={"workspace_id": str(w1), "process_sync": "true"},
        files={"files": (pdf_path.name, pdf_path.read_bytes(), "application/pdf")},
    )
    doc = up.json()["results"][0]["document"]
    print("4. UPLOAD:", up.status_code, doc["status"], "pages=", doc["page_count"], "chunks=", doc["chunk_count"], "model=", doc["embedding_model"])

    # 5. Cross-session isolation check
    cross = c.post(
        f"{BASE}/api/documents/upload",
        headers={"X-Session-Token": t2},
        data={"workspace_id": str(w1), "process_sync": "true"},
        files={"files": (pdf_path.name, pdf_path.read_bytes(), "application/pdf")},
    )
    s2_search = c.post(f"{BASE}/api/search", json={"workspace_id": w2, "query": "Reciprocal Rank Fusion", "mode": "hybrid"})
    print("5. ISOLATION: cross_upload_status=", cross.status_code, "ws2_search_hits=", len(s2_search.json()["results"]))

    # 6. Keyword / Semantic / Hybrid search on ws1
    for mode in ("keyword", "semantic", "hybrid"):
        sr = c.post(f"{BASE}/api/search", json={"workspace_id": w1, "query": "Reciprocal Rank Fusion BM25", "mode": mode, "top_k": 3})
        data = sr.json()
        hits = data.get("results", [])
        top = hits[0] if hits else None
        top_info = (top["document_name"], f"p.{top['page_number']}", top["relevance_label"]) if top else None
        print(f"6. SEARCH[{mode}]: hits={len(hits)} latency={data.get('latency_ms')}ms top={top_info}")

    # 7. Live Gemini RAG chat + citations
    conv = c.post(f"{BASE}/api/chat/conversations", headers={"X-Session-Token": t1}, json={"workspace_id": w1, "title": "Live Test"}).json()
    ask = c.post(
        f"{BASE}/api/chat/conversations/{conv['id']}/ask",
        headers={"X-Session-Token": t1},
        json={"question": "What chunk size and overlap are used, and how does Reciprocal Rank Fusion combine rankings?", "retrieval_mode": "hybrid"},
    )
    ask_json = ask.json()
    msg = ask_json["assistant_message"]
    print("7. RAG_CHAT:", ask.status_code, "grounded=", msg["grounded"], "model=", msg["model_used"], "err=", ask_json.get("error"))
    print("   CITATIONS:", [(ci["source_number"], ci["document_name"], ci["page_number"], ci["verified"]) for ci in msg["citations"]])
    preview = msg["content"][:220].replace("\n", " ")
    print("   ANSWER_PREVIEW:", preview)

    # 8. Refresh / session persistence check
    me = c.get(f"{BASE}/api/sessions/me", headers={"X-Session-Token": t1})
    print("8. SESSION_PERSIST:", me.status_code, "used_docs=", me.json()["limits"]["used_docs"])

finally:
    d1 = c.post(f"{BASE}/api/sessions/close?immediate=true", headers={"X-Session-Token": t1})
    d2 = c.post(f"{BASE}/api/sessions/close?immediate=true", headers={"X-Session-Token": t2})
    print("9. CLEANUP:", d1.json(), d2.json())
