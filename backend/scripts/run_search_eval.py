"""Benchmark BM25 vs Semantic vs Hybrid RRF on the 20-query evaluation dataset.

Reports REAL measured Precision@5, Recall@5, MRR, NDCG@5, and average latency.
Also checks DocuMind's no-answer query behavior.
"""
from __future__ import annotations

import json
import math
import os
import shutil
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

TMP = BACKEND_DIR / "tests" / "_eval20_tmp"
if TMP.exists():
    shutil.rmtree(TMP, ignore_errors=True)
TMP.mkdir(parents=True, exist_ok=True)
os.environ["DATABASE_URL"] = f"sqlite:///{(TMP / 'eval.db').as_posix()}"
os.environ["UPLOAD_DIR"] = str(TMP / "uploads")
os.environ["INDEX_DIR"] = str(TMP / "indexes")

from app.core.database import SessionLocal, engine, init_db  # noqa: E402
from app.models.db_models import Workspace  # noqa: E402
from app.services.embeddings import get_embedding_status  # noqa: E402
from app.services.ingestion import create_document_record, process_document  # noqa: E402
from app.services.retriever import retrieve_chunks  # noqa: E402


def _dcg(rels: list[int]) -> float:
    return sum((r / math.log2(i + 2)) for i, r in enumerate(rels))


def _is_relevant(hit: dict, item: dict) -> bool:
    doc_hint = item.get("expected_doc_hint", "").lower()
    kws = [k.lower() for k in item.get("expected_keywords", [])]
    if not kws:
        return False
    doc_ok = (not doc_hint) or (doc_hint in hit["document_name"].lower())
    low = hit["content"].lower()
    hits = sum(1 for k in kws if k in low)
    return bool(doc_ok and hits >= max(1, len(kws) // 2))


def main():
    init_db()
    db = SessionLocal()
    try:
        ws = db.query(Workspace).first()
        sample_dir = BACKEND_DIR / "sample_docs"
        for f in sorted(sample_dir.iterdir()):
            if f.is_file():
                doc, _ = create_document_record(db, ws.id, f.name, f.read_bytes())
                process_document(db, doc.id)

        emb = get_embedding_status()
        print("EMBEDDING_STATUS:", emb)

        dataset = json.loads((BACKEND_DIR / "evaluation_data" / "search_eval_20.json").read_text(encoding="utf-8"))
        answerable = [d for d in dataset if d["type"] != "no_answer"]
        no_ans = [d for d in dataset if d["type"] == "no_answer"]

        summary = {}
        for mode in ("keyword", "semantic", "hybrid"):
            ps, rs, rrs, ndcgs, lats = [], [], [], [], []
            for item in answerable:
                res = retrieve_chunks(db, ws.id, item["query"], top_k=5, mode=mode)
                hits = res["results"]
                lats.append(res["latency_ms"])
                rels = [1 if _is_relevant(h, item) else 0 for h in hits]
                rel_count = sum(rels)
                ps.append(rel_count / 5.0)
                rs.append(1.0 if rel_count > 0 else 0.0)
                first = next((i + 1 for i, r in enumerate(rels) if r == 1), 0)
                rrs.append(1.0 / first if first else 0.0)
                ideal = sorted(rels, reverse=True)
                idcg = _dcg(ideal)
                ndcgs.append(_dcg(rels) / idcg if idcg > 0 else 0.0)

            no_ans_returned = [
                len(retrieve_chunks(db, ws.id, it["query"], top_k=5, mode=mode)["results"])
                for it in no_ans
            ]
            summary[mode] = {
                "precision_at_5": round(sum(ps) / len(ps), 3),
                "recall_at_5": round(sum(rs) / len(rs), 3),
                "mrr": round(sum(rrs) / len(rrs), 3),
                "ndcg_at_5": round(sum(ndcgs) / len(ndcgs), 3),
                "avg_latency_ms": round(sum(lats) / len(lats), 2),
                "no_answer_results_returned": no_ans_returned,
            }
            print(f"MODE={mode.upper():8s} ->", summary[mode])

        out_path = BACKEND_DIR / "evaluation_data" / "latest_search_benchmark.json"
        out_path.write_text(json.dumps({"embedding": emb, "results": summary}, indent=2), encoding="utf-8")
        print("Saved benchmark to", out_path)
    finally:
        db.close()
        engine.dispose()
        shutil.rmtree(TMP, ignore_errors=True)


if __name__ == "__main__":
    main()
