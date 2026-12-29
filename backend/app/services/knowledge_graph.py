from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.models.db_models import Document, DocumentPage, KnowledgeEdge, KnowledgeNode

_STOP_PHRASES = {
    "The", "This", "That", "These", "Those", "Table", "Figure", "Page", "Section",
    "Chapter", "Introduction", "Conclusion", "References", "Abstract", "Overview",
    "Summary", "Key", "New", "First", "Second", "Third", "However", "Therefore",
    "Moreover", "Furthermore", "Although", "Because", "Since", "While", "Where",
    "When", "What", "Which", "After", "Before", "During", "Between", "Among",
    "Speaker Notes", "Sheet",
}

_ENTITY_RE = re.compile(r"\b([A-Z][A-Za-z0-9\-]+(?:\s+[A-Z][A-Za-z0-9\-]+){0,2})\b")


def _classify_term(label: str) -> str:
    low = label.lower()
    if any(k in low for k in ["f1", "accuracy", "precision", "recall", "auc", "bleu", "rouge", "mrr", "rmse", "score"]):
        return "metric"
    if any(k in low for k in ["bert", "gpt", "gemini", "llama", "transformer", "rag", "bm25", "faiss", "svm", "xgboost", "cnn", "lstm", "model"]):
        return "method"
    if any(k in low for k in ["dataset", "corpus", "squad", "mnist", "imagenet", "benchmark"]):
        return "dataset"
    if any(k in low for k in ["inc", "corp", "university", "google", "openai", "meta", "microsoft", "ieee", "acm"]):
        return "organization"
    return "concept"


def rebuild_knowledge_graph(db: Session, workspace_id: int, document_ids: Optional[List[int]] = None) -> Dict[str, Any]:
    """Build an evidence-grounded knowledge graph from extracted document text.

    Every node and edge carries document_id, page_number, and a verbatim snippet.
    Never fabricates relationships: edges are created only when two entities co-occur
    in the same page/passage.
    """
    dq = db.query(Document).filter(Document.workspace_id == workspace_id, Document.status == "ready")
    if document_ids:
        dq = dq.filter(Document.id.in_(document_ids))
    docs = dq.all()

    # Clear existing graph for this workspace
    db.query(KnowledgeEdge).filter(KnowledgeEdge.workspace_id == workspace_id).delete()
    db.query(KnowledgeNode).filter(KnowledgeNode.workspace_id == workspace_id).delete()
    db.commit()

    if not docs:
        return {"nodes": [], "edges": []}

    mention_counts: Counter = Counter()
    node_docs: Dict[str, set] = defaultdict(set)
    node_evidence: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    edge_data: Dict[Tuple[str, str], Dict[str, Any]] = {}

    for d in docs:
        pages = db.query(DocumentPage).filter(DocumentPage.document_id == d.id).order_by(DocumentPage.page_number).all()
        for p in pages:
            text = p.text or ""
            if not text.strip():
                continue
            found_on_page: List[str] = []
            for m in _ENTITY_RE.findall(text):
                label = m.strip()
                if len(label) < 3 or len(label) > 48:
                    continue
                if label in _STOP_PHRASES or label.split()[0] in _STOP_PHRASES:
                    continue
                mention_counts[label] += 1
                node_docs[label].add(d.id)
                if label not in found_on_page:
                    found_on_page.append(label)
                if len(node_evidence[label]) < 4:
                    idx = text.find(label)
                    s_start = max(0, idx - 60)
                    s_end = min(len(text), idx + len(label) + 90)
                    snippet = " ".join(text[s_start:s_end].split())
                    node_evidence[label].append(
                        {
                            "document_id": d.id,
                            "document_name": d.original_filename,
                            "page_number": p.page_number,
                            "snippet": snippet,
                        }
                    )

            # Record evidence-backed co-occurrences on the same page
            top_page_terms = found_on_page[:14]
            for i in range(len(top_page_terms)):
                for j in range(i + 1, len(top_page_terms)):
                    a, b = sorted((top_page_terms[i], top_page_terms[j]))
                    key = (a, b)
                    if key not in edge_data:
                        edge_data[key] = {
                            "weight": 1.0,
                            "document_id": d.id,
                            "page_number": p.page_number,
                            "snippet": f"Co-occur on page {p.page_number} of {d.original_filename}",
                        }
                    else:
                        edge_data[key]["weight"] += 1.0

    # Keep top 45 most meaningful nodes for a crisp interactive graph
    top_labels = [lbl for lbl, cnt in mention_counts.most_common(45) if cnt >= 1]
    label_to_node: Dict[str, KnowledgeNode] = {}
    for lbl in top_labels:
        node = KnowledgeNode(
            workspace_id=workspace_id,
            label=lbl,
            node_type=_classify_term(lbl),
            document_ids=sorted(node_docs[lbl]),
            evidence=node_evidence[lbl],
            mention_count=mention_counts[lbl],
        )
        db.add(node)
        label_to_node[lbl] = node
    db.commit()
    for n in label_to_node.values():
        db.refresh(n)

    # Persist edges between retained nodes
    edges_created = 0
    for (a, b), info in sorted(edge_data.items(), key=lambda x: x[1]["weight"], reverse=True):
        if a in label_to_node and b in label_to_node and edges_created < 90:
            db.add(
                KnowledgeEdge(
                    workspace_id=workspace_id,
                    source_node_id=label_to_node[a].id,
                    target_node_id=label_to_node[b].id,
                    relation="co_occurs_with",
                    weight=info["weight"],
                    document_id=info["document_id"],
                    page_number=info["page_number"],
                    evidence_snippet=info["snippet"],
                )
            )
            edges_created += 1
    db.commit()

    return get_knowledge_graph(db, workspace_id)


def get_knowledge_graph(db: Session, workspace_id: int, document_id: Optional[int] = None) -> Dict[str, Any]:
    nodes = db.query(KnowledgeNode).filter(KnowledgeNode.workspace_id == workspace_id).all()
    if document_id is not None:
        nodes = [n for n in nodes if document_id in (n.document_ids or [])]
    node_ids = {n.id for n in nodes}
    edges = db.query(KnowledgeEdge).filter(KnowledgeEdge.workspace_id == workspace_id).all()
    edges = [e for e in edges if e.source_node_id in node_ids and e.target_node_id in node_ids]

    return {
        "nodes": [
            {
                "id": n.id,
                "label": n.label,
                "node_type": n.node_type,
                "mention_count": n.mention_count,
                "document_ids": n.document_ids or [],
                "evidence": n.evidence or [],
            }
            for n in nodes
        ],
        "edges": [
            {
                "id": e.id,
                "source": e.source_node_id,
                "target": e.target_node_id,
                "relation": e.relation,
                "weight": e.weight,
                "document_id": e.document_id,
                "page_number": e.page_number,
                "evidence_snippet": e.evidence_snippet,
            }
            for e in edges
        ],
    }
