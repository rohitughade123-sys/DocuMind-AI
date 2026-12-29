import json
from unittest.mock import patch

from app.services.llm_provider import LLMResponse


def test_quiz_generation_and_grading(client):
    ws = client.get("/api/workspaces").json()[0]
    docs = client.get(f"/api/documents?workspace_id={ws['id']}").json()
    doc_id = docs[0]["id"]

    mock_quiz = json.dumps([
        {
            "question_type": "mcq",
            "topic": "Hybrid Retrieval",
            "difficulty": "medium",
            "question_text": "Which method merges semantic and BM25 rankings?",
            "options": ["Reciprocal Rank Fusion", "K-Means", "PCA", "Dropout"],
            "correct_answer": "Reciprocal Rank Fusion",
            "explanation": "The paper uses RRF to combine ranked lists.",
            "document_name": docs[0]["original_filename"],
            "page_number": 2,
            "source_excerpt": "Reciprocal Rank Fusion (RRF) merges the two ranked lists.",
        },
        {
            "question_type": "true_false",
            "topic": "Chunking",
            "difficulty": "easy",
            "question_text": "Chunk overlap helps preserve context across boundaries.",
            "options": ["True", "False"],
            "correct_answer": "True",
            "explanation": "Overlap keeps definitions intact across chunks.",
            "document_name": docs[0]["original_filename"],
            "page_number": 2,
            "source_excerpt": "Chunk overlap preserves semantic context.",
        },
    ])
    fake = LLMResponse(text=mock_quiz, provider="gemini", model="gemini-2.5-flash")
    with patch("app.services.study.generate_text", return_value=fake):
        qz = client.post(
            "/api/study/quizzes/generate",
            json={"workspace_id": ws["id"], "document_ids": [doc_id], "num_questions": 2},
        )
    assert qz.status_code == 200
    quiz = qz.json()
    assert quiz["question_count"] == 2

    q0, q1 = quiz["questions"][0], quiz["questions"][1]
    submit = client.post(
        f"/api/study/quizzes/{quiz['id']}/submit",
        json={"answers": {str(q0["id"]): "Reciprocal Rank Fusion", str(q1["id"]): "False"}},
    )
    assert submit.status_code == 200
    result = submit.json()
    assert result["score"] == 1.0
    assert result["percentage"] == 50.0


def test_local_entity_extraction_and_knowledge_graph(client):
    ws = client.get("/api/workspaces").json()[0]
    docs = client.get(f"/api/documents?workspace_id={ws['id']}").json()
    doc_id = docs[0]["id"]

    ex = client.post(
        "/api/analysis/extract?use_llm=false",
        json={"workspace_id": ws["id"], "document_id": doc_id, "extraction_type": "entities"},
    )
    assert ex.status_code == 200
    assert ex.json()["valid_json"] is True

    kg = client.post(f"/api/knowledge-graph/rebuild?workspace_id={ws['id']}")
    assert kg.status_code == 200
    data = kg.json()
    assert len(data["nodes"]) >= 1
    assert len(data["nodes"][0]["evidence"]) >= 1
