from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import fitz  # PyMuPDF
from docx import Document as DocxDocument
from openpyxl import load_workbook
from pptx import Presentation

from app.core.config import get_settings

# Try pytesseract gracefully
try:
    import pytesseract
    from PIL import Image
    import io

    _PYTESSERACT_AVAILABLE = True
except Exception:
    _PYTESSERACT_AVAILABLE = False


@dataclass
class ParsedPage:
    page_number: int
    text: str
    tables: List[List[List[str]]] = field(default_factory=list)
    word_count: int = 0
    used_ocr: bool = False
    ocr_error: str = ""
    extraction_status: str = "ok"  # ok | empty | ocr_fallback | error
    heading: str = ""


@dataclass
class ParsedDocument:
    title: str
    author: str
    category: str
    language: str
    metadata: Dict[str, Any]
    pages: List[ParsedPage]
    is_scanned: bool = False
    ocr_used: bool = False
    ocr_confidence: Optional[float] = None
    failed_pages: List[Dict[str, Any]] = field(default_factory=list)
    table_count: int = 0
    total_words: int = 0


def _strip_nul(value: Any) -> str:
    """Remove NUL (0x00) characters which PostgreSQL strictly forbids in TEXT/JSON strings."""
    if value is None:
        return ""
    return str(value).replace("\x00", "")


def _detect_heading(text: str) -> str:
    for line in text.splitlines():
        s = line.strip()
        if 3 <= len(s) <= 120 and not s.endswith((".", ",", ";")):
            if s.isupper() or re.match(r"^(chapter|section|\d+(\.\d+)*)\b", s, re.IGNORECASE) or len(s.split()) <= 10:
                return s
    return ""


def _classify_document(filename: str, full_text: str, file_type: str) -> str:
    sample = f"{filename} {full_text[:4000]}".lower()
    if file_type == "xlsx":
        return "Spreadsheet"
    if file_type == "pptx":
        return "Presentation"
    research_signals = ["abstract", "methodology", "dataset", "evaluation", "references", "arxiv", "et al.", "baseline", "transformer"]
    if sum(1 for k in research_signals if k in sample) >= 3:
        return "Research Paper"
    if any(k in sample for k in ["chapter", "exercise", "syllabus", "lecture", "definition", "theorem"]):
        return "Textbook / Study"
    if any(k in sample for k in ["executive summary", "quarterly", "revenue", "financial", "fiscal", "forecast"]):
        return "Report"
    if any(k in sample for k in ["contract", "agreement", "clause", "hereby", "liability", "terms"]):
        return "Legal"
    if any(k in sample for k in ["notes", "todo", "meeting", "minutes"]):
        return "Notes"
    return "General"


def _tesseract_configured() -> Tuple[bool, str]:
    if not _PYTESSERACT_AVAILABLE:
        return False, "pytesseract/Pillow not installed"
    settings = get_settings()
    if settings.TESSERACT_CMD:
        pytesseract.pytesseract.tesseract_cmd = settings.TESSERACT_CMD
    try:
        pytesseract.get_tesseract_version()
        return True, ""
    except Exception as exc:
        return False, f"Tesseract OCR binary not available: {exc}"


def _run_ocr_on_pdf_page(page: fitz.Page) -> Tuple[str, Optional[float], str]:
    available, err = _tesseract_configured()
    if not available:
        return "", None, err
    try:
        mat = fitz.Matrix(2.0, 2.0)  # 144 DPI balance for 8 GB RAM
        pix = page.get_pixmap(matrix=mat, alpha=False)
        img = Image.open(io.BytesIO(pix.tobytes("png")))
        data = pytesseract.image_to_data(img, output_type=pytesseract.Output.DICT)
        words = []
        confs = []
        for txt, conf in zip(data.get("text", []), data.get("conf", [])):
            t = str(txt).strip()
            if t:
                words.append(t)
                try:
                    c = float(conf)
                    if c >= 0:
                        confs.append(c)
                except Exception:
                    pass
        avg_conf = round(sum(confs) / len(confs), 2) if confs else None
        return " ".join(words), avg_conf, ""
    except Exception as exc:
        return "", None, f"OCR failed: {exc}"


def _parse_pdf(path: Path) -> ParsedDocument:
    settings = get_settings()
    doc = fitz.open(str(path))
    pages: List[ParsedPage] = []
    failed_pages: List[Dict[str, Any]] = []
    table_count = 0
    ocr_used = False
    ocr_confs: List[float] = []
    low_text_pages = 0

    meta = doc.metadata or {}
    max_pages = min(len(doc), settings.MAX_PAGES_PER_DOCUMENT)

    try:
        for i in range(max_pages):
            page_num = i + 1
            try:
                page = doc[i]
                text = (page.get_text("text") or "").strip()
                tables: List[List[List[str]]] = []

                # Extract tables safely (PyMuPDF built-in table finder)
                try:
                    tf = page.find_tables()
                    if tf and tf.tables:
                        for t in tf.tables:
                            rows = t.extract()
                            if rows:
                                clean_rows = [[str(c or "").strip() for c in r] for r in rows]
                                tables.append(clean_rows)
                                table_count += 1
                except Exception:
                    pass

                used_ocr = False
                ocr_error = ""
                status = "ok"

                # Detect scanned / image-only page
                if len(text) < 40:
                    low_text_pages += 1
                    ocr_text, conf, err = _run_ocr_on_pdf_page(page)
                    if ocr_text.strip():
                        text = ocr_text.strip()
                        used_ocr = True
                        ocr_used = True
                        status = "ocr_fallback"
                        if conf is not None:
                            ocr_confs.append(conf)
                    else:
                        ocr_error = err
                        status = "empty" if not err else "error"
                        if err:
                            failed_pages.append({"page": page_num, "reason": err})

                wc = len(text.split())
                pages.append(
                    ParsedPage(
                        page_number=page_num,
                        text=text,
                        tables=tables,
                        word_count=wc,
                        used_ocr=used_ocr,
                        ocr_error=ocr_error,
                        extraction_status=status,
                        heading=_detect_heading(text),
                    )
                )
            except Exception as exc:
                failed_pages.append({"page": page_num, "reason": str(exc)})
                pages.append(
                    ParsedPage(
                        page_number=page_num,
                        text="",
                        extraction_status="error",
                        ocr_error=str(exc),
                    )
                )
    finally:
        doc.close()

    total_words = sum(p.word_count for p in pages)
    is_scanned = max_pages > 0 and (low_text_pages / max_pages) >= 0.5
    full_text = "\n".join(p.text for p in pages[:3])
    title = (meta.get("title") or "").strip() or Path(path).stem.replace("_", " ").replace("-", " ").title()
    author = (meta.get("author") or "").strip()
    ocr_confidence = round(sum(ocr_confs) / len(ocr_confs), 2) if ocr_confs else None

    return ParsedDocument(
        title=title[:300],
        author=author[:200],
        category=_classify_document(path.name, full_text, "pdf"),
        language="en",
        metadata={
            "subject": meta.get("subject", ""),
            "keywords": meta.get("keywords", ""),
            "creator": meta.get("creator", ""),
            "pdf_page_total": max_pages,
        },
        pages=pages,
        is_scanned=is_scanned,
        ocr_used=ocr_used,
        ocr_confidence=ocr_confidence,
        failed_pages=failed_pages,
        table_count=table_count,
        total_words=total_words,
    )


def _parse_docx(path: Path) -> ParsedDocument:
    doc = DocxDocument(str(path))
    props = doc.core_properties
    blocks: List[str] = []
    current_page_lines: List[str] = []
    pages: List[ParsedPage] = []
    table_count = 0
    page_num = 1
    current_tables: List[List[List[str]]] = []

    def _flush_page():
        nonlocal page_num, current_page_lines, current_tables
        text = "\n".join(current_page_lines).strip()
        if text or current_tables:
            pages.append(
                ParsedPage(
                    page_number=page_num,
                    text=text,
                    tables=current_tables,
                    word_count=len(text.split()),
                    extraction_status="ok" if text else "empty",
                    heading=_detect_heading(text),
                )
            )
            page_num += 1
        current_page_lines = []
        current_tables = []

    word_budget = 0
    for p in doc.paragraphs:
        t = p.text.strip()
        if not t:
            continue
        blocks.append(t)
        current_page_lines.append(t)
        word_budget += len(t.split())
        if word_budget >= 400:
            _flush_page()
            word_budget = 0

    for table in doc.tables:
        rows = [[cell.text.strip() for cell in row.cells] for row in table.rows]
        if rows:
            current_tables.append(rows)
            table_count += 1
            table_text = "\n".join(" | ".join(r) for r in rows)
            current_page_lines.append(table_text)

    if current_page_lines or current_tables or not pages:
        _flush_page()

    full_text = "\n".join(blocks[:20])
    title = (props.title or "").strip() or path.stem.replace("_", " ").replace("-", " ").title()
    return ParsedDocument(
        title=title[:300],
        author=(props.author or "").strip()[:200],
        category=_classify_document(path.name, full_text, "docx"),
        language="en",
        metadata={"subject": props.subject or "", "created": str(props.created or "")},
        pages=pages,
        table_count=table_count,
        total_words=sum(p.word_count for p in pages),
    )


def _parse_pptx(path: Path) -> ParsedDocument:
    prs = Presentation(str(path))
    pages: List[ParsedPage] = []
    table_count = 0

    for idx, slide in enumerate(prs.slides, start=1):
        lines: List[str] = []
        tables: List[List[List[str]]] = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                for paragraph in shape.text_frame.paragraphs:
                    t = paragraph.text.strip()
                    if t:
                        lines.append(t)
            if shape.has_table:
                rows = [[c.text.strip() for c in r.cells] for r in shape.table.rows]
                if rows:
                    tables.append(rows)
                    table_count += 1
                    lines.append("\n".join(" | ".join(r) for r in rows))
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
            notes_t = slide.notes_slide.notes_text_frame.text.strip()
            if notes_t:
                lines.append(f"[Speaker Notes] {notes_t}")
        text = "\n".join(lines).strip()
        pages.append(
            ParsedPage(
                page_number=idx,
                text=text,
                tables=tables,
                word_count=len(text.split()),
                extraction_status="ok" if text else "empty",
                heading=lines[0][:120] if lines else f"Slide {idx}",
            )
        )

    full_text = "\n".join(p.text for p in pages[:3])
    title = path.stem.replace("_", " ").replace("-", " ").title()
    return ParsedDocument(
        title=title[:300],
        author="",
        category="Presentation",
        language="en",
        metadata={"slide_count": len(pages)},
        pages=pages,
        table_count=table_count,
        total_words=sum(p.word_count for p in pages),
    )


def _parse_xlsx(path: Path) -> ParsedDocument:
    wb = load_workbook(str(path), data_only=True, read_only=True)
    pages: List[ParsedPage] = []
    table_count = 0
    try:
        for idx, sheet_name in enumerate(wb.sheetnames, start=1):
            ws = wb[sheet_name]
            rows: List[List[str]] = []
            for r_idx, row in enumerate(ws.iter_rows(values_only=True)):
                if r_idx >= 500:  # memory safety for 8 GB RAM
                    break
                if any(v is not None for v in row):
                    rows.append(["" if v is None else str(v).strip() for v in row])
            text_lines = [f"Sheet: {sheet_name}"]
            for r in rows:
                text_lines.append(" | ".join(r))
            text = "\n".join(text_lines).strip()
            tables = [rows] if rows else []
            if rows:
                table_count += 1
            pages.append(
                ParsedPage(
                    page_number=idx,
                    text=text,
                    tables=tables,
                    word_count=len(text.split()),
                    extraction_status="ok" if text else "empty",
                    heading=f"Sheet: {sheet_name}",
                )
            )
    finally:
        wb.close()

    return ParsedDocument(
        title=path.stem.replace("_", " ").replace("-", " ").title()[:300],
        author="",
        category="Spreadsheet",
        language="en",
        metadata={"sheets": [p.heading for p in pages]},
        pages=pages,
        table_count=table_count,
        total_words=sum(p.word_count for p in pages),
    )


def _parse_txt(path: Path) -> ParsedDocument:
    raw = path.read_text(encoding="utf-8", errors="replace")
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", raw) if p.strip()]
    pages: List[ParsedPage] = []
    buf: List[str] = []
    wc = 0
    page_num = 1
    for para in paragraphs:
        buf.append(para)
        wc += len(para.split())
        if wc >= 450:
            text = "\n\n".join(buf)
            pages.append(
                ParsedPage(
                    page_number=page_num,
                    text=text,
                    word_count=wc,
                    extraction_status="ok",
                    heading=_detect_heading(text),
                )
            )
            page_num += 1
            buf = []
            wc = 0
    if buf or not pages:
        text = "\n\n".join(buf) if buf else raw.strip()
        pages.append(
            ParsedPage(
                page_number=page_num,
                text=text,
                word_count=len(text.split()),
                extraction_status="ok" if text else "empty",
                heading=_detect_heading(text),
            )
        )

    return ParsedDocument(
        title=path.stem.replace("_", " ").replace("-", " ").title()[:300],
        author="",
        category=_classify_document(path.name, raw, "txt"),
        language="en",
        metadata={"char_count": len(raw)},
        pages=pages,
        total_words=sum(p.word_count for p in pages),
    )


def parse_document(file_path: Path, file_type: str) -> ParsedDocument:
    ft = file_type.lower().lstrip(".")
    if ft == "pdf":
        return _parse_pdf(file_path)
    if ft == "docx":
        return _parse_docx(file_path)
    if ft == "pptx":
        return _parse_pptx(file_path)
    if ft == "xlsx":
        return _parse_xlsx(file_path)
    if ft == "txt":
        return _parse_txt(file_path)
    raise ValueError(f"Unsupported file format: {file_type}")
