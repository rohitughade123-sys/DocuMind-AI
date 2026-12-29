from __future__ import annotations

from typing import Any, Dict, List

from sqlalchemy.orm import Session

from app.core.security import neutralize_untrusted_text
from app.models.db_models import Document, DocumentPage, ResearchReport
from app.services.llm_provider import extract_json_from_text, generate_text


def _get_doc_text(db: Session, doc: Document, max_chars: int = 16000) -> str:
    pages = db.query(DocumentPage).filter(DocumentPage.document_id == doc.id).order_by(DocumentPage.page_number).all()
    parts: List[str] = []
    total = 0
    for p in pages:
        t = neutralize_untrusted_text(p.text.strip())
        if not t:
            continue
        if total + len(t) > max_chars:
            t = t[: max(0, max_chars - total)]
        parts.append(f"[Page {p.page_number}] {t}")
        total += len(t)
        if total >= max_chars:
            break
    return "\n\n".join(parts)


def analyze_research_paper(db: Session, workspace_id: int, document_id: int) -> ResearchReport:
    doc = db.query(Document).filter(Document.workspace_id == workspace_id, Document.id == document_id).first()
    if not doc:
        raise ValueError("Document not found in workspace.")
    text = _get_doc_text(db, doc, max_chars=22000)
    if not text:
        raise ValueError("Document has no extracted text.")

    prompt = f"""Analyze the following research paper strictly using its contents. If a field is not stated in the paper, write "Not specified in document". Do NOT invent results or references.

Return ONLY valid JSON with these exact keys:
- "title": string
- "research_problem": string
- "objectives": array of strings
- "abstract_summary": string
- "methodology": string
- "models_and_algorithms": array of strings
- "datasets": array of strings
- "evaluation_metrics": array of strings
- "experimental_results": array of strings (include numbers and page refs where present)
- "limitations": array of strings
- "future_work": array of strings
- "main_contributions": array of strings

Paper: {doc.original_filename}
<paper>
{text}
</paper>"""

    resp = generate_text(
        prompt,
        system_prompt="You are a rigorous academic research analyst. Extract only evidence-backed information. Return valid JSON only.",
        temperature=0.15,
        max_tokens=2800,
        db=db,
        workspace_id=workspace_id,
        feature="research_paper_analysis",
    )
    data = extract_json_from_text(resp.text)
    report = ResearchReport(
        workspace_id=workspace_id,
        report_type="paper_analysis",
        title=f"Paper Analysis: {doc.title}"[:255],
        document_ids=[doc.id],
        content={"document_name": doc.original_filename, "analysis": data},
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return report


def compare_papers(db: Session, workspace_id: int, document_ids: List[int], title: str = "") -> ResearchReport:
    docs = (
        db.query(Document)
        .filter(Document.workspace_id == workspace_id, Document.id.in_(document_ids), Document.status == "ready")
        .all()
    )
    if len(docs) < 2:
        raise ValueError("Select at least 2 ready documents to compare.")

    per_doc_limit = max(4000, 22000 // len(docs))
    bundle = []
    for d in docs:
        bundle.append(f"=== PAPER: {d.original_filename} ===\n{_get_doc_text(db, d, max_chars=per_doc_limit)}")

    prompt = f"""Compare the following research papers strictly using their extracted text. Never invent facts or claims not supported by the text.

Return ONLY valid JSON with keys:
- "columns": ["Dimension", ...exact paper filenames...]
- "rows": array of objects, each with:
  - "dimension": one of ["Research Objectives", "Methodologies", "Algorithms / Models", "Datasets", "Evaluation Metrics", "Key Results", "Limitations", "Potential Gaps"]
  - "values": object mapping each exact filename to a concise evidence-backed summary
- "common_themes": array of strings
- "key_differences": array of strings

<papers>
{chr(10).join(bundle)}
</papers>"""

    resp = generate_text(
        prompt,
        system_prompt="You are an academic research synthesizer. Return valid JSON only and mark unspecified fields explicitly.",
        temperature=0.2,
        max_tokens=3000,
        db=db,
        workspace_id=workspace_id,
        feature="research_comparison",
    )
    data = extract_json_from_text(resp.text)
    report = ResearchReport(
        workspace_id=workspace_id,
        report_type="comparison_matrix",
        title=(title.strip() or f"Research Matrix ({len(docs)} papers)")[:255],
        document_ids=[d.id for d in docs],
        content=data,
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return report


def generate_literature_review(db: Session, workspace_id: int, document_ids: List[int], title: str = "") -> ResearchReport:
    docs = (
        db.query(Document)
        .filter(Document.workspace_id == workspace_id, Document.id.in_(document_ids), Document.status == "ready")
        .all()
    )
    if len(docs) < 2:
        raise ValueError("Select at least 2 ready documents for a literature review.")

    per_doc_limit = max(3500, 20000 // len(docs))
    bundle = [f"=== SOURCE: {d.original_filename} ===\n{_get_doc_text(db, d, max_chars=per_doc_limit)}" for d in docs]

    prompt = f"""Write a structured, evidence-grounded literature review draft synthesizing the papers below.
Include sections:
1. Overview & Scope
2. Common Research Themes
3. Methodological Differences
4. Contradictory or Divergent Findings (only if supported by text)
5. Evidence-backed References & Citations (use exact filenames and page numbers)

Do NOT invent references or claim definitive global research gaps beyond these papers.

<papers>
{chr(10).join(bundle)}
</papers>"""

    resp = generate_text(
        prompt,
        system_prompt="You are a careful academic literature review assistant. Ground every statement in the provided sources.",
        temperature=0.25,
        max_tokens=3000,
        db=db,
        workspace_id=workspace_id,
        feature="literature_review",
    )
    report = ResearchReport(
        workspace_id=workspace_id,
        report_type="literature_review",
        title=(title.strip() or f"Literature Review ({len(docs)} papers)")[:255],
        document_ids=[d.id for d in docs],
        content={"markdown": resp.text, "sources": [d.original_filename for d in docs]},
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return report
