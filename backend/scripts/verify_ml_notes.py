import sys
sys.path.insert(0, "backend")

from app.core.database import SessionLocal
from app.models.db_models import Document, Workspace
from app.services.retriever import retrieve_chunks

db = SessionLocal()
ws = db.query(Workspace).first()
docs = db.query(Document).filter(Document.workspace_id == ws.id).all()
print("DOCS:", [(d.id, d.original_filename, d.status, d.embedding_model) for d in docs])

queries = [
    "architecture",
    "Explain neural network architecture",
    "How are hidden layers structured?",
    "What is the difference between perceptrons and sigmoid neurons?",
    "Where is gradient descent explained?",
    "What is the purpose of the bias parameter?",
    "Explain the loss function used in linear regression.",
]
for q in queries:
    res = retrieve_chunks(db, ws.id, q, top_k=3, mode="hybrid")
    hits = res["results"]
    print(f"\nQ: {q}")
    print(f"   hits={len(hits)} reindexed={res['reindexed_docs']} latency={res['latency_ms']}ms model={res['embedding_model']}")
    for h in hits[:2]:
        snip = h["snippet"].replace("\n", " ")[:120]
        print(f"   -> p.{h['page_number']} | rel={h['relevance_label']} | sem={h['semantic_score']} | bm25={h['keyword_score']} | {snip}")
db.close()
