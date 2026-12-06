"""Source-offset-preserving document chunker for LLM extraction and pgvector indexing."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import List, Optional

from app.services.document_parser import ParsedDocument


@dataclass(frozen=True)
class ChunkCandidate:
    chunk_index: int
    chunk_text: str
    token_count: int
    source_page: Optional[int]
    source_line_start: Optional[int]
    source_line_end: Optional[int]
    source_char_start: int
    source_char_end: int
    source_location_label: str
    content_sha256: str


def _estimate_tokens(text: str) -> int:
    # Fast deterministic approximation (~4 chars/token or word count * 1.3)
    words = len(text.split())
    return max(1, int(max(words * 1.3, len(text) / 4)))


def build_document_chunks(
    parsed: ParsedDocument,
    *,
    max_chars: int = 1800,
    overlap_chars: int = 250,
) -> List[ChunkCandidate]:
    """Divide parsed document segments or canonical text into overlapping source-tracked chunks."""
    if not parsed.raw_content.strip():
        return []

    chunks: List[ChunkCandidate] = []
    segments = parsed.segments

    if segments:
        buffer_parts: List[str] = []
        buffer_len = 0
        first_seg = segments[0]
        last_seg = segments[0]

        def _flush(buf: List[str], s_first, s_last) -> None:
            joined = "\n".join(buf).strip()
            if not joined:
                return
            label = (
                s_first.source_location_label
                if s_first is s_last
                else f"{s_first.source_location_label} -> {s_last.source_location_label}"
            )[:200]
            chunks.append(
                ChunkCandidate(
                    chunk_index=len(chunks),
                    chunk_text=joined,
                    token_count=_estimate_tokens(joined),
                    source_page=s_first.source_page,
                    source_line_start=s_first.source_line_start,
                    source_line_end=s_last.source_line_end,
                    source_char_start=s_first.source_char_start,
                    source_char_end=max(s_first.source_char_start, s_last.source_char_end),
                    source_location_label=label,
                    content_sha256=hashlib.sha256(joined.encode("utf-8")).hexdigest(),
                )
            )

        for seg in segments:
            annotated = f"[{seg.source_location_label}] {seg.text}"
            # Single giant segment fallback
            if len(annotated) > max_chars:
                if buffer_parts:
                    _flush(buffer_parts, first_seg, last_seg)
                    buffer_parts = []
                    buffer_len = 0
                step = max(200, max_chars - overlap_chars)
                for pos in range(0, len(seg.text), step):
                    sub = seg.text[pos : pos + max_chars].strip()
                    if not sub:
                        continue
                    sub_annotated = f"[{seg.source_location_label}] {sub}"
                    chunks.append(
                        ChunkCandidate(
                            chunk_index=len(chunks),
                            chunk_text=sub_annotated,
                            token_count=_estimate_tokens(sub_annotated),
                            source_page=seg.source_page,
                            source_line_start=seg.source_line_start,
                            source_line_end=seg.source_line_end,
                            source_char_start=seg.source_char_start + pos,
                            source_char_end=seg.source_char_start + pos + len(sub),
                            source_location_label=seg.source_location_label[:200],
                            content_sha256=hashlib.sha256(sub_annotated.encode("utf-8")).hexdigest(),
                        )
                    )
                continue

            if buffer_parts and (buffer_len + len(annotated) + 1) > max_chars:
                _flush(buffer_parts, first_seg, last_seg)
                # Carry tail segment overlap if it fits comfortably
                if overlap_chars > 0 and len(buffer_parts[-1]) <= overlap_chars * 2:
                    carry = buffer_parts[-1]
                    buffer_parts = [carry]
                    buffer_len = len(carry)
                    first_seg = last_seg
                else:
                    buffer_parts = []
                    buffer_len = 0

            if not buffer_parts:
                first_seg = seg
            buffer_parts.append(annotated)
            buffer_len += len(annotated) + 1
            last_seg = seg

        if buffer_parts:
            _flush(buffer_parts, first_seg, last_seg)
        return chunks

    # Fallback character chunking if no structured segments exist
    text = parsed.raw_content.strip()
    step = max(200, max_chars - overlap_chars)
    for pos in range(0, len(text), step):
        sub = text[pos : pos + max_chars].strip()
        if not sub:
            continue
        start_line = text[:pos].count("\n") + 1
        end_line = start_line + max(0, sub.count("\n"))
        chunks.append(
            ChunkCandidate(
                chunk_index=len(chunks),
                chunk_text=sub,
                token_count=_estimate_tokens(sub),
                source_page=None,
                source_line_start=start_line,
                source_line_end=end_line,
                source_char_start=pos,
                source_char_end=pos + len(sub),
                source_location_label=f"Lines {start_line}-{end_line}",
                content_sha256=hashlib.sha256(sub.encode("utf-8")).hexdigest(),
            )
        )
    return chunks
