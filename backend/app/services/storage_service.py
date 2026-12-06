"""Secure file validation, magic-byte checking, parsing, and sandboxed disk storage."""

import hashlib
import io
import json
import re
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from uuid import uuid4

from fastapi import UploadFile, status

from app.core.config import Settings
from app.core.exceptions import AppError
from app.services.document_parser import ParsedSegment, parse_evidence_bytes

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")

_ALLOWED_MIME_BY_EXTENSION: dict[str, set[str]] = {
    ".txt": {"text/plain", "application/octet-stream"},
    ".log": {"text/plain", "text/x-log", "application/octet-stream"},
    ".md": {"text/markdown", "text/plain", "application/octet-stream"},
    ".csv": {
        "text/csv",
        "application/csv",
        "text/plain",
        "application/vnd.ms-excel",
        "application/octet-stream",
    },
    ".json": {"application/json", "text/json", "text/plain", "application/octet-stream"},
    ".pdf": {"application/pdf", "application/octet-stream"},
    ".docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/zip",
        "application/octet-stream",
    },
    ".eml": {"message/rfc822", "text/plain", "application/octet-stream"},
}


@dataclass(frozen=True)
class StoredEvidenceFile:
    original_filename: str
    file_type: str
    mime_type: str
    byte_size: int
    sha256_hex: str
    storage_uri: str
    raw_content: str
    raw_lines: List[str]
    parsed_segments: List[ParsedSegment] = field(default_factory=list)
    source_recorded_at: Optional[datetime] = None
    parser_metadata: Dict[str, Any] = field(default_factory=dict)


def sanitize_filename(filename: str) -> str:
    """Strip directory components and unsafe characters from an uploaded filename."""
    base_name = Path(filename or "evidence.txt").name.strip()
    cleaned = _SAFE_FILENAME_RE.sub("_", base_name).lstrip(".")
    return cleaned[:200] or "evidence.txt"


def resolve_upload_root(settings: Settings) -> Path:
    """Resolve and ensure the root upload directory exists."""
    root = Path(settings.upload_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def resolve_stored_file_path(storage_uri: str, settings: Settings) -> Path:
    """Resolve a stored relative path and verify containment inside the upload root."""
    root = resolve_upload_root(settings)
    candidate = (root / storage_uri).resolve()
    if not candidate.is_relative_to(root):
        raise AppError(
            message="Invalid evidence storage path.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="INVALID_STORAGE_PATH",
        )
    return candidate


def _validate_file_signature(raw_bytes: bytes, ext: str, filename: str) -> None:
    """Verify magic bytes or structural integrity so spoofed/corrupt payloads fail fast."""
    if ext == ".pdf":
        if not raw_bytes.lstrip()[:5].startswith(b"%PDF-"):
            raise AppError(
                message=f"File '{filename}' is not a valid PDF header (%PDF-).",
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                code="INVALID_FILE_CONTENT",
            )
        return

    if ext == ".docx":
        if not raw_bytes.startswith(b"PK\x03\x04"):
            raise AppError(
                message=f"File '{filename}' is not a valid DOCX archive.",
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                code="INVALID_FILE_CONTENT",
            )
        try:
            with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
                if "word/document.xml" not in zf.namelist():
                    raise ValueError("Missing word/document.xml")
        except Exception as exc:
            raise AppError(
                message=f"File '{filename}' is corrupted or not a valid DOCX document.",
                status_code=status.HTTP_400_BAD_REQUEST,
                code="MALFORMED_DOCX",
            ) from exc
        return

    if ext in {".txt", ".md", ".log", ".csv", ".json", ".eml"}:
        if b"\x00" in raw_bytes[:4096]:
            raise AppError(
                message=f"Text-based evidence '{filename}' appears to contain binary NUL bytes.",
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                code="INVALID_FILE_CONTENT",
            )
        if ext == ".json":
            try:
                json.loads(raw_bytes.decode("utf-8"))
            except Exception as exc:
                raise AppError(
                    message=f"JSON evidence '{filename}' is malformed JSON.",
                    status_code=status.HTTP_400_BAD_REQUEST,
                    code="MALFORMED_JSON",
                ) from exc


async def validate_and_store_upload(
    upload: UploadFile,
    case_id: str,
    settings: Settings,
) -> StoredEvidenceFile:
    """Validate file type/size/signature, extract text + provenance, and store safely."""
    clean_name = sanitize_filename(upload.filename or "")
    ext = Path(clean_name).suffix.lower()

    if ext not in settings.allowed_upload_extensions:
        raise AppError(
            message=f"Unsupported file extension '{ext or 'none'}'. Allowed: {sorted(settings.allowed_upload_extensions)}.",
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            code="UNSUPPORTED_FILE_TYPE",
        )

    content_type = (upload.content_type or "application/octet-stream").split(";")[0].strip().lower()
    allowed_mimes = _ALLOWED_MIME_BY_EXTENSION.get(ext, {"application/octet-stream"})
    if content_type not in allowed_mimes:
        raise AppError(
            message=f"MIME type '{content_type}' is not valid for '{ext}' files.",
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            code="UNSUPPORTED_MEDIA_TYPE",
        )

    raw_bytes = await upload.read(settings.max_upload_bytes + 1)
    if len(raw_bytes) == 0:
        raise AppError(
            message=f"Uploaded file '{clean_name}' is empty.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="EMPTY_FILE",
        )
    if len(raw_bytes) > settings.max_upload_bytes:
        raise AppError(
            message=f"Uploaded file '{clean_name}' exceeds max allowed size ({settings.max_upload_bytes} bytes).",
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            code="FILE_TOO_LARGE",
        )

    _validate_file_signature(raw_bytes, ext, clean_name)

    try:
        parsed = parse_evidence_bytes(raw_bytes, clean_name)
    except AppError:
        raise
    except Exception as exc:
        raise AppError(
            message=f"Unable to extract text from '{clean_name}': {exc}",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="CORRUPTED_DOCUMENT",
        ) from exc
    sha256_hex = hashlib.sha256(raw_bytes).hexdigest()
    upload_root = resolve_upload_root(settings)
    case_dir = (upload_root / sanitize_filename(case_id)).resolve()
    if not case_dir.is_relative_to(upload_root):
        raise AppError(
            message="Invalid case storage path.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="INVALID_STORAGE_PATH",
        )
    case_dir.mkdir(parents=True, exist_ok=True)

    stored_name = f"{uuid4().hex}_{clean_name}"
    target_path = (case_dir / stored_name).resolve()
    if not target_path.is_relative_to(case_dir):
        raise AppError(
            message="Invalid target file path.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="INVALID_STORAGE_PATH",
        )
    target_path.write_bytes(raw_bytes)

    relative_uri = target_path.relative_to(upload_root).as_posix()
    return StoredEvidenceFile(
        original_filename=clean_name,
        file_type=ext.lstrip(".").upper() or "TXT",
        mime_type=content_type,
        byte_size=len(raw_bytes),
        sha256_hex=sha256_hex,
        storage_uri=relative_uri,
        raw_content=parsed.raw_content,
        raw_lines=parsed.raw_lines,
        parsed_segments=parsed.segments,
        source_recorded_at=parsed.source_recorded_at,
        parser_metadata=parsed.provenance_metadata,
    )
