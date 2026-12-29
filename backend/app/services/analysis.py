from __future__ import annotations

import re
from collections import Counter
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from app.core.security import neutralize_untrusted_text
from app.models.db_models import Document, DocumentComparison, DocumentPage, ExtractionRecord
from app.services.llm_provider import extract_json_from_text, generate_text


def _doc_text(db: Session, doc: Document, max_chars: int = 14000) -> str:
    pages = db.query(DocumentPage).filter(DocumentPage.document_id == doc.id).order_by(DocumentPage.page_number).all()
    out, total = [], 0
    for p in pages:
        t = neutralize_untrusted_text(p.text.strip())
        if not t:
            continue
        if total + len(t) > max_chars:
            t = t[: max(0, max_chars - total)]
        out.append(f"[Page {p.page_number}] {t}")
        total += len(t)
        if total >= max_chars:
            break
    return "\n\n".join(out)


def compare_documents(
    db: Session,
    workspace_id: int,
    document_ids: List[int],
    dimensions: List[str],
    title: str = "",
) -> DocumentComparison:
    docs = (
        db.query(Document)
        .filter(Document.workspace_id == workspace_id, Document.id.in_(document_ids), Document.status == "ready")
        .all()
    )
    if len(docs) < 2:
        raise ValueError("Select at least 2 ready documents to compare.")

    per_doc_limit = max(4000, 20000 // len(docs))
    bundle = [f"=== DOCUMENT: {d.original_filename} ===\n{_doc_text(db, d, per_doc_limit)}" for d in docs]

    prompt = f"""Compare the documents below across these dimensions: {', '.join(dimensions)}.
Return ONLY valid JSON with keys:
- "summary": concise overall comparison summary
- "common_information": array of strings with page refs
- "differences": array of strings with page refs
- "contradictions": array of strings (only real contradictions in the text, empty array if none)
- "numeric_and_table_changes": array of strings comparing figures/tables where present
- "dimension_breakdown": array of objects {{"dimension": string, "analysis": string}}

<documents>
{chr(10).join(bundle)}
</documents>"""

    resp = generate_text(
        prompt,
        system_prompt="You are a precise document comparison analyst. Never fabricate differences. Output valid JSON only.",
        temperature=0.15,
        max_tokens=2800,
        db=db,
        workspace_id=workspace_id,
        feature="document_comparison",
    )
    data = extract_json_from_text(resp.text)
    rec = DocumentComparison(
        workspace_id=workspace_id,
        title=(title.strip() or f"Compare: {' vs '.join(d.title[:28] for d in docs[:3])}")[:255],
        document_ids=[d.id for d in docs],
        dimensions=dimensions,
        content={"documents": [d.original_filename for d in docs], **data},
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec


def extract_entities_local(db: Session, workspace_id: int, document_id: int) -> ExtractionRecord:
    """Fast, offline regex/heuristic structured extraction (works without an API key)."""
    doc = db.query(Document).filter(Document.workspace_id == workspace_id, Document.id == document_id).first()
    if not doc:
        raise ValueError("Document not found.")
    pages = db.query(DocumentPage).filter(DocumentPage.document_id == doc.id).order_by(DocumentPage.page_number).all()

    dates, numbers, emails, urls, terms = [], [], [], [], Counter()
    all_tables = []

    date_re = re.compile(r"\b(?:\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{2,4}|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2},?\s+\d{4}|(?:19|20)\d{2})\b")
    num_re = re.compile(r"(?:\$|USD\s*|€|£)?\b\d{1,3}(?:,\d{3})*(?:\.\d+)?%?\b")
    email_re = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b")
    url_re = re.compile(r"https?://[^\s)\]>]+")
    cap_phrase_re = re.compile(r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2})\b")

    for p in pages:
        txt = p.text or ""
        for m in date_re.findall(txt)[:15]:
            dates.append({"value": m, "page": p.page_number})
        for m in num_re.findall(txt)[:20]:
            if len(m) >= 2 and not re.match(r"^(19|20)\d{2}$", m):
                numbers.append({"value": m, "page": p.page_number})
        for m in email_re.findall(txt)[:10]:
            emails.append({"value": m, "page": p.page_number})
        for m in url_re.findall(txt)[:10]:
            urls.append({"value": m, "page": p.page_number})
        for m in cap_phrase_re.findall(txt):
            terms[(m, p.page_number)] += 1
        for t_idx, t in enumerate(p.tables or []):
            all_tables.append({"page": p.page_number, "table_index": t_idx + 1, "rows": t[:30]})

    result = {
        "document_name": doc.original_filename,
        "dates": dates[:40],
        "key_figures": numbers[:40],
        "emails": emails[:20],
        "urls": urls[:20],
        "named_phrases": [
            {"value": phrase, "page": pg, "count": cnt}
            for (phrase, pg), cnt in terms.most_common(35)
        ],
        "tables": all_tables[:15],
        "method": "local_heuristic_ner",
    }

    rec = ExtractionRecord(
        workspace_id=workspace_id,
        document_id=doc.id,
        extraction_type="entities",
        instructions="Local structured entity & table extraction",
        result=result,
        valid_json=True,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec


def extract_structured_llm(
    db: Session,
    workspace_id: int,
    document_id: int,
    extraction_type: str,
    instructions: str = "",
) -> ExtractionRecord:
    doc = db.query(Document).filter(Document.workspace_id == workspace_id, Document.id == document_id).first()
    if not doc:
        raise ValueError("Document not found.")
    text = _doc_text(db, doc, max_chars=20000)

    if extraction_type == "entities":
        spec = (
            "Extract named entities into JSON keys: names, organizations, dates, locations, "
            "important_figures, technical_terms, definitions, references. Each item must be "
            '{"value": string, "page": integer}.'
        )
    elif extraction_type == "key_values":
        spec = 'Extract key-value pairs as a JSON array of {"key": string, "value": string, "page": integer}.'
    elif extraction_type == "tables":
        spec = 'Extract tables and structured numerical data as a JSON array of {"title": string, "page": integer, "columns": [string], "rows": [[string]]}.'
    else:
        spec = f"Follow these custom extraction instructions strictly and return valid JSON: {instructions or 'Extract key facts with page numbers.'}"

    prompt = f"""{spec}
Include ONLY information present in the document. Validate that every value matches its page tag.
Return valid JSON only.

Document: {doc.original_filename}
<document>
{text}
</document>"""

    resp = generate_text(
        prompt,
        system_prompt="You are a structured information extraction engine. Return strictly valid JSON only.",
        temperature=0.1,
        max_tokens=2800,
        db=db,
        workspace_id=workspace_id,
        feature=f"extraction_{extraction_type}",
    )
    data = extract_json_from_text(resp.text)
    rec = ExtractionRecord(
        workspace_id=workspace_id,
        document_id=doc.id,
        extraction_type=extraction_type,
        instructions=instructions,
        result={"document_name": doc.original_filename, "data": data, "method": f"{resp.provider}/{resp.model}"},
        valid_json=True,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec
