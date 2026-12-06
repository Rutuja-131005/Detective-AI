"""Multi-format evidence parser with strict source-location provenance tracking."""

from __future__ import annotations

import csv
import email
import io
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email import policy
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

_EMAIL_HEADER_PREFIX_RE = re.compile(r"^(From|To|Subject|Date|Message-ID):", re.IGNORECASE | re.MULTILINE)


@dataclass(frozen=True)
class ParsedSegment:
    """Single source-anchored text span within an evidence document."""

    text: str
    source_location_label: str
    source_page: Optional[int] = None
    source_paragraph: Optional[int] = None
    source_row: Optional[int] = None
    source_line_start: Optional[int] = None
    source_line_end: Optional[int] = None
    source_char_start: int = 0
    source_char_end: int = 0


@dataclass(frozen=True)
class ParsedDocument:
    """Canonical extracted text and segment provenance for any supported evidence format."""

    raw_content: str
    raw_lines: List[str]
    segments: List[ParsedSegment]
    source_recorded_at: Optional[datetime] = None
    provenance_metadata: Dict[str, Any] = field(default_factory=dict)


def _split_paragraphs_with_offsets(
    text: str,
    *,
    base_char_offset: int = 0,
    base_line_offset: int = 0,
    page_num: Optional[int] = None,
    para_start_index: int = 1,
    prefix_label: str = "Para",
) -> tuple[List[ParsedSegment], int, int]:
    """Split text into paragraph segments preserving line numbers and character offsets."""
    segments: List[ParsedSegment] = []
    if not text.strip():
        line_count = len(text.splitlines())
        return segments, para_start_index, base_line_offset + line_count

    cursor = 0
    para_idx = para_start_index
    for block in re.split(r"(\r?\n\s*\r?\n)", text):
        if not block:
            continue
        if not block.strip():
            cursor += len(block)
            continue

        start_pos = text.find(block, cursor)
        if start_pos < 0:
            start_pos = cursor
        end_pos = start_pos + len(block)
        lines_before = text[:start_pos].count("\n")
        block_line_count = max(1, len(block.splitlines()))
        line_start = base_line_offset + lines_before + 1
        line_end = line_start + block_line_count - 1

        if page_num is not None:
            label = f"Page {page_num}, Para {para_idx} (Lines {line_start}-{line_end})"
        else:
            label = f"{prefix_label} {para_idx} (Lines {line_start}-{line_end})"

        segments.append(
            ParsedSegment(
                text=block.strip(),
                source_location_label=label,
                source_page=page_num,
                source_paragraph=para_idx,
                source_line_start=line_start,
                source_line_end=line_end,
                source_char_start=base_char_offset + start_pos,
                source_char_end=base_char_offset + end_pos,
            )
        )
        para_idx += 1
        cursor = end_pos

    total_lines = len(text.splitlines())
    return segments, para_idx, base_line_offset + total_lines


def _extract_email_body(msg: email.message.Message) -> str:
    if msg.is_multipart():
        parts: List[str] = []
        for part in msg.walk():
            if part.get_content_maintype() == "multipart":
                continue
            disp = str(part.get_content_disposition() or "").lower()
            if disp == "attachment":
                continue
            ctype = part.get_content_type()
            if ctype in {"text/plain", "text/html"}:
                try:
                    content = part.get_content()
                except Exception:
                    payload = part.get_payload(decode=True) or b""
                    content = payload.decode("utf-8", errors="replace")
                if ctype == "text/html":
                    content = re.sub(r"<[^>]+>", " ", str(content))
                if str(content).strip():
                    parts.append(str(content).strip())
        return "\n\n".join(parts)

    try:
        content = msg.get_content()
    except Exception:
        payload = msg.get_payload(decode=True) or b""
        content = payload.decode("utf-8", errors="replace")
    return str(content or "").strip()


def _parse_email_bytes(raw_bytes: bytes) -> ParsedDocument:
    msg = email.message_from_bytes(raw_bytes, policy=policy.default)
    header_keys = ("From", "To", "Cc", "Date", "Subject", "Message-ID")
    header_lines: List[str] = []
    email_headers: Dict[str, str] = {}
    for key in header_keys:
        val = msg.get(key)
        if val:
            cleaned = str(val).strip()
            header_lines.append(f"{key}: {cleaned}")
            email_headers[key.lower().replace("-", "_")] = cleaned

    recorded_at: Optional[datetime] = None
    if msg.get("Date"):
        try:
            dt = parsedate_to_datetime(str(msg.get("Date")))
            if dt is not None:
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                recorded_at = dt.astimezone(timezone.utc)
        except Exception:
            recorded_at = None

    body_text = _extract_email_body(msg)
    header_block = "\n".join(header_lines)
    combined = f"{header_block}\n\n{body_text}".strip() if header_block else body_text

    segments: List[ParsedSegment] = []
    line_offset = 0
    char_offset = 0
    para_idx = 1

    if header_block:
        h_lines = len(header_block.splitlines())
        segments.append(
            ParsedSegment(
                text=header_block,
                source_location_label=f"Email Headers (Lines 1-{h_lines})",
                source_paragraph=para_idx,
                source_line_start=1,
                source_line_end=h_lines,
                source_char_start=0,
                source_char_end=len(header_block),
            )
        )
        para_idx += 1
        line_offset = h_lines + 1
        char_offset = len(header_block) + 2

    if body_text:
        body_segs, _, _ = _split_paragraphs_with_offsets(
            body_text,
            base_char_offset=char_offset,
            base_line_offset=line_offset,
            para_start_index=para_idx,
            prefix_label="Email Body Para",
        )
        segments.extend(body_segs)

    return ParsedDocument(
        raw_content=combined,
        raw_lines=combined.splitlines(),
        segments=segments,
        source_recorded_at=recorded_at,
        provenance_metadata={"format": "EML", "email_headers": email_headers},
    )


def _parse_csv_bytes(raw_bytes: bytes) -> ParsedDocument:
    text = raw_bytes.decode("utf-8", errors="replace")
    reader = csv.reader(io.StringIO(text))
    rows = list(reader)
    if not rows:
        return ParsedDocument(
            raw_content=text,
            raw_lines=text.splitlines(),
            segments=[],
            provenance_metadata={"format": "CSV", "row_count": 0},
        )

    headers = [col.strip() for col in rows[0]]
    formatted_lines: List[str] = [",".join(headers)]
    segments: List[ParsedSegment] = []
    char_cursor = len(formatted_lines[0]) + 1

    for row_num, row_vals in enumerate(rows[1:], start=2):
        pairs = []
        for col_idx, val in enumerate(row_vals):
            col_name = headers[col_idx] if col_idx < len(headers) and headers[col_idx] else f"col_{col_idx + 1}"
            pairs.append(f"{col_name}={val.strip()}")
        row_text = " | ".join(pairs) if pairs else ""
        formatted_lines.append(row_text)
        start_char = char_cursor
        end_char = start_char + len(row_text)
        char_cursor = end_char + 1
        if row_text.strip():
            segments.append(
                ParsedSegment(
                    text=row_text,
                    source_location_label=f"Row {row_num}",
                    source_row=row_num,
                    source_line_start=row_num,
                    source_line_end=row_num,
                    source_char_start=start_char,
                    source_char_end=end_char,
                )
            )

    raw_content = text if text.strip() else "\n".join(formatted_lines)
    return ParsedDocument(
        raw_content=raw_content,
        raw_lines=raw_content.splitlines(),
        segments=segments,
        provenance_metadata={"format": "CSV", "headers": headers, "row_count": len(rows)},
    )


def _parse_json_bytes(raw_bytes: bytes) -> ParsedDocument:
    text = raw_bytes.decode("utf-8", errors="replace")
    parsed = json.loads(text)
    pretty = json.dumps(parsed, indent=2, ensure_ascii=False)
    lines = pretty.splitlines()
    segments: List[ParsedSegment] = []
    char_cursor = 0

    if isinstance(parsed, list):
        for idx, item in enumerate(parsed, start=1):
            snippet = json.dumps(item, ensure_ascii=False)
            start_char = pretty.find(snippet[:40], char_cursor) if snippet else char_cursor
            if start_char < 0:
                start_char = char_cursor
            end_char = min(len(pretty), start_char + len(snippet))
            line_num = pretty[:start_char].count("\n") + 1
            segments.append(
                ParsedSegment(
                    text=snippet,
                    source_location_label=f"Row {idx} (JSON $[{idx - 1}])",
                    source_row=idx,
                    source_line_start=line_num,
                    source_line_end=max(line_num, line_num + json.dumps(item, indent=2).count("\n")),
                    source_char_start=start_char,
                    source_char_end=end_char,
                )
            )
            char_cursor = end_char
    elif isinstance(parsed, dict):
        for idx, (key, val) in enumerate(parsed.items(), start=1):
            snippet = f"{key}: {json.dumps(val, ensure_ascii=False)}"
            line_num = 1
            for ln_i, line in enumerate(lines, start=1):
                if f'"{key}"' in line:
                    line_num = ln_i
                    break
            segments.append(
                ParsedSegment(
                    text=snippet,
                    source_location_label=f"JSON $.{key} (Row {idx})",
                    source_row=idx,
                    source_line_start=line_num,
                    source_line_end=line_num,
                    source_char_start=0,
                    source_char_end=len(snippet),
                )
            )

    return ParsedDocument(
        raw_content=pretty,
        raw_lines=lines,
        segments=segments,
        provenance_metadata={"format": "JSON", "top_level_type": type(parsed).__name__},
    )


def _parse_pdf_bytes(raw_bytes: bytes) -> ParsedDocument:
    page_texts: List[str] = []
    parser_used = "pypdf"
    try:
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(raw_bytes))
        for page in reader.pages:
            page_texts.append((page.extract_text() or "").strip())
    except Exception:
        import pymupdf  # PyMuPDF fallback

        parser_used = "pymupdf"
        with pymupdf.open(stream=raw_bytes, filetype="pdf") as pdf_doc:
            for page in pdf_doc:
                page_texts.append((page.get_text("text") or "").strip())

    segments: List[ParsedSegment] = []
    full_chunks: List[str] = []
    char_cursor = 0
    line_cursor = 0
    para_counter = 1

    for page_idx, ptext in enumerate(page_texts, start=1):
        marker = f"--- Page {page_idx} ---\n"
        block_text = f"{marker}{ptext}" if ptext else f"--- Page {page_idx} ---\n[NO SELECTABLE TEXT ON PAGE]"
        full_chunks.append(block_text)

        if ptext:
            page_segs, para_counter, _ = _split_paragraphs_with_offsets(
                ptext,
                base_char_offset=char_cursor + len(marker),
                base_line_offset=line_cursor + 1,
                page_num=page_idx,
                para_start_index=para_counter,
            )
            segments.extend(page_segs)

        char_cursor += len(block_text) + 2
        line_cursor += len(block_text.splitlines()) + 1

    raw_content = "\n\n".join(full_chunks)
    ocr_required = not any(bool(t.strip()) for t in page_texts)
    return ParsedDocument(
        raw_content=raw_content,
        raw_lines=raw_content.splitlines(),
        segments=segments,
        provenance_metadata={
            "format": "PDF",
            "parser": parser_used,
            "page_count": len(page_texts),
            "ocr_required": ocr_required,
        },
    )


def _parse_docx_bytes(raw_bytes: bytes) -> ParsedDocument:
    from docx import Document

    doc = Document(io.BytesIO(raw_bytes))
    segments: List[ParsedSegment] = []
    blocks: List[str] = []
    para_idx = 1
    line_cursor = 1
    char_cursor = 0

    for para in doc.paragraphs:
        text = para.text.strip()
        if not text:
            continue
        blocks.append(text)
        line_count = max(1, len(text.splitlines()))
        segments.append(
            ParsedSegment(
                text=text,
                source_location_label=f"Para {para_idx} (Lines {line_cursor}-{line_cursor + line_count - 1})",
                source_paragraph=para_idx,
                source_line_start=line_cursor,
                source_line_end=line_cursor + line_count - 1,
                source_char_start=char_cursor,
                source_char_end=char_cursor + len(text),
            )
        )
        para_idx += 1
        line_cursor += line_count + 1
        char_cursor += len(text) + 2

    row_counter = 1
    for t_idx, table in enumerate(doc.tables, start=1):
        for r_idx, row in enumerate(table.rows, start=1):
            cells = [cell.text.strip().replace("\n", " ") for cell in row.cells]
            row_text = " | ".join(cells).strip()
            if not row_text:
                continue
            blocks.append(row_text)
            segments.append(
                ParsedSegment(
                    text=row_text,
                    source_location_label=f"Table {t_idx}, Row {r_idx}",
                    source_row=row_counter,
                    source_line_start=line_cursor,
                    source_line_end=line_cursor,
                    source_char_start=char_cursor,
                    source_char_end=char_cursor + len(row_text),
                )
            )
            row_counter += 1
            line_cursor += 1
            char_cursor += len(row_text) + 2

    raw_content = "\n\n".join(blocks)
    return ParsedDocument(
        raw_content=raw_content,
        raw_lines=raw_content.splitlines(),
        segments=segments,
        provenance_metadata={
            "format": "DOCX",
            "paragraph_count": para_idx - 1,
            "table_count": len(doc.tables),
        },
    )


def _parse_text_bytes(raw_bytes: bytes, file_type: str) -> ParsedDocument:
    text = raw_bytes.decode("utf-8", errors="replace")
    # Detect plain-text email record even if saved as .txt
    header_matches = _EMAIL_HEADER_PREFIX_RE.findall(text[:600])
    if file_type == "EML" or (len(set(m.lower() for m in header_matches)) >= 3):
        parsed = _parse_email_bytes(raw_bytes)
        parsed.provenance_metadata["detected_as_email"] = True
        return parsed

    segments, _, _ = _split_paragraphs_with_offsets(text)
    if not segments and text.strip():
        segments = [
            ParsedSegment(
                text=text.strip(),
                source_location_label="Lines 1-1",
                source_paragraph=1,
                source_line_start=1,
                source_line_end=max(1, len(text.splitlines())),
                source_char_start=0,
                source_char_end=len(text),
            )
        ]

    return ParsedDocument(
        raw_content=text,
        raw_lines=text.splitlines(),
        segments=segments,
        provenance_metadata={"format": file_type},
    )


def parse_evidence_bytes(raw_bytes: bytes, filename: str) -> ParsedDocument:
    """Parse an uploaded evidence file into canonical text and exact source locators."""
    ext = Path(filename or "evidence.txt").suffix.lower()
    if ext == ".pdf":
        return _parse_pdf_bytes(raw_bytes)
    if ext == ".docx":
        return _parse_docx_bytes(raw_bytes)
    if ext == ".csv":
        return _parse_csv_bytes(raw_bytes)
    if ext == ".json":
        return _parse_json_bytes(raw_bytes)
    if ext == ".eml":
        return _parse_email_bytes(raw_bytes)
    return _parse_text_bytes(raw_bytes, ext.lstrip(".").upper() or "TXT")
