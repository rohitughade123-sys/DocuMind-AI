from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List

from app.core.security import detect_prompt_injection
from app.services.parser import ParsedPage


@dataclass
class TextChunk:
    page_number: int
    chunk_index: int
    content: str
    token_count: int
    char_start: int
    char_end: int
    section_heading: str
    content_type: str  # text | table | reference | toc
    prompt_injection_flagged: bool = False


# Split on sentence-ending punctuation followed by whitespace + capital/quote/paren,
# avoiding common abbreviations (e.g., i.e., Fig., Eq., Dr., et al.)
_ABBREV_RE = re.compile(r"\b(e\.g|i\.e|fig|eq|dr|mr|mrs|ms|prof|vs|etc|al|ref|sec|ch|no|vol|pp|p)\.$", re.IGNORECASE)
_HEADING_RE = re.compile(r"^(chapter|section|\d+(\.\d+)*\.?\s+[A-Z]|[A-Z][A-Za-z0-9\s\-:]{2,70}$)")
_REF_HEADER_RE = re.compile(r"^(references|bibliography|works cited|acknowledg(e)?ments|appendix)\b", re.IGNORECASE)
_TOC_RE = re.compile(r"^(table of contents|contents)\b", re.IGNORECASE)


def _approx_tokens(text: str) -> int:
    return max(1, int(len(text.split()) * 1.3))


def _split_sentences(paragraph: str) -> List[str]:
    """Split a paragraph into complete sentences without breaking decimals or abbreviations."""
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9(\[\"\'])", paragraph.strip())
    sentences: List[str] = []
    for part in parts:
        p = part.strip()
        if not p:
            continue
        if sentences and _ABBREV_RE.search(sentences[-1]):
            sentences[-1] = f"{sentences[-1]} {p}"
        else:
            sentences.append(p)
    return sentences if sentences else [paragraph.strip()]


def _looks_like_heading(line: str) -> bool:
    s = line.strip()
    if not (3 <= len(s) <= 95):
        return False
    if s.endswith((".", ",", ";", "?", "!")):
        return False
    if len(s.split()) > 12:
        return False
    if s.isupper() and len(s) >= 4:
        return True
    if re.match(r"^(chapter|section|appendix|references|bibliography|contents|\d+(\.\d+)*)\b", s, re.IGNORECASE):
        return True
    # Title-case short line
    words = s.split()
    if 1 <= len(words) <= 8 and sum(1 for w in words if w[0].isupper()) >= max(1, int(len(words) * 0.6)):
        return True
    return False


def _classify_chunk_type(heading: str, text: str) -> str:
    h_low = (heading or "").strip().lower()
    head_sample = text.strip()[:120].lower()
    if _REF_HEADER_RE.match(h_low) or _REF_HEADER_RE.match(head_sample):
        return "reference"
    if _TOC_RE.match(h_low) or _TOC_RE.match(head_sample):
        return "toc"
    # High density of dotted leaders or "page" numbers indicates TOC
    if text.count("....") >= 3 or len(re.findall(r"\.\s*\d+\s*$", text, re.MULTILINE)) >= 4:
        return "toc"
    # High density of [1], [2], doi/arxiv/pp. indicates bibliography
    if len(re.findall(r"(\[\d+\]|doi:|arxiv:|vol\.\s*\d+|pp\.\s*\d+)", text, re.IGNORECASE)) >= 4:
        return "reference"
    return "text"


def chunk_pages(
    pages: List[ParsedPage],
    chunk_size: int = 800,
    chunk_overlap: int = 120,
) -> List[TextChunk]:
    """Split parsed document pages into sentence-aware overlapping chunks with rich section metadata."""
    chunk_size = max(220, chunk_size)
    chunk_overlap = max(0, min(chunk_overlap, chunk_size // 3))
    chunks: List[TextChunk] = []
    global_idx = 0
    current_heading = ""

    for page in pages:
        if page.heading and page.heading.strip():
            current_heading = page.heading.strip()[:280]

        text = (page.text or "").strip()
        if text:
            # Break into structured units (heading-tagged paragraphs / sentences)
            units: List[tuple[str, str]] = []  # (heading, sentence_or_para)
            active_heading = current_heading

            for raw_para in re.split(r"\n{2,}", text):
                para = raw_para.strip()
                if not para:
                    continue
                lines = [l.strip() for l in para.splitlines() if l.strip()]
                if len(lines) == 1 and _looks_like_heading(lines[0]):
                    active_heading = lines[0][:280]
                    current_heading = active_heading
                    units.append((active_heading, lines[0]))
                    continue
                if lines and _looks_like_heading(lines[0]) and len(lines) > 1:
                    active_heading = lines[0][:280]
                    current_heading = active_heading
                    body = " ".join(lines[1:])
                    for sent in _split_sentences(body):
                        units.append((active_heading, f"{lines[0]}\n{sent}" if sent == _split_sentences(body)[0] else sent))
                    continue

                joined = " ".join(lines)
                if len(joined) <= chunk_size:
                    units.append((active_heading, joined))
                else:
                    for sent in _split_sentences(joined):
                        units.append((active_heading, sent))

            buf_items: List[tuple[str, str]] = []
            buf_len = 0
            cursor = 0
            buf_start = 0

            def _flush():
                nonlocal global_idx, buf_items, buf_len, buf_start
                if not buf_items:
                    return
                content = "\n".join(u for _, u in buf_items).strip()
                if not content:
                    return
                # Pick dominant heading for this chunk
                heading = buf_items[0][0] or page.heading or ""
                ctype = _classify_chunk_type(heading, content)
                chunks.append(
                    TextChunk(
                        page_number=page.page_number,
                        chunk_index=global_idx,
                        content=content,
                        token_count=_approx_tokens(content),
                        char_start=buf_start,
                        char_end=buf_start + len(content),
                        section_heading=heading[:280],
                        content_type=ctype,
                        prompt_injection_flagged=detect_prompt_injection(content),
                    )
                )
                global_idx += 1

            for heading, unit in units:
                unit_len = len(unit)
                heading_changed = (
                    bool(buf_items)
                    and heading != buf_items[-1][0]
                    and _REF_HEADER_RE.match((heading or "").lower())
                )
                if buf_items and (buf_len + unit_len + 1 > chunk_size or heading_changed):
                    _flush()
                    # Carry whole trailing sentences up to chunk_overlap (never cut mid-sentence!)
                    overlap_items: List[tuple[str, str]] = []
                    ov_len = 0
                    if chunk_overlap > 0 and not heading_changed:
                        for prev_h, prev_u in reversed(buf_items):
                            if ov_len + len(prev_u) > chunk_overlap and overlap_items:
                                break
                            if len(prev_u) <= chunk_overlap * 2:
                                overlap_items.insert(0, (prev_h, prev_u))
                                ov_len += len(prev_u) + 1
                    buf_items = overlap_items
                    buf_len = ov_len
                    buf_start = max(0, cursor - ov_len)

                if not buf_items:
                    buf_start = cursor
                buf_items.append((heading, unit))
                buf_len += unit_len + 1
                cursor += unit_len + 1

            _flush()

        # Add compact table chunks when structured tables exist
        for t_idx, table in enumerate(page.tables or []):
            if not table:
                continue
            rows_txt = [" | ".join(str(c) for c in row) for row in table[:40]]
            table_str = f"[Table {t_idx + 1} on page {page.page_number}]\n" + "\n".join(rows_txt)
            if len(table_str.strip()) > 20:
                chunks.append(
                    TextChunk(
                        page_number=page.page_number,
                        chunk_index=global_idx,
                        content=table_str[: chunk_size * 2],
                        token_count=_approx_tokens(table_str),
                        char_start=0,
                        char_end=len(table_str),
                        section_heading=page.heading or f"Table {t_idx + 1}",
                        content_type="table",
                        prompt_injection_flagged=detect_prompt_injection(table_str),
                    )
                )
                global_idx += 1

    return chunks
