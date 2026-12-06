"""Unit and integration tests for multi-format evidence ingestion, extraction, provenance, and embeddings."""

from __future__ import annotations

import io
import json
from typing import List, Sequence

import pymupdf
from docx import Document
from fastapi.testclient import TestClient

from app.api.routes.evidence import resolve_embedder, resolve_extractor
from app.core.config import Settings
from app.models.entity import EntityRelationship, ExtractedEntity
from app.models.enums import EpistemicCategory
from app.models.evidence import EvidenceChunk, EvidenceClaim, EvidenceDocument
from app.services.chunking_service import build_document_chunks
from app.services.document_parser import parse_evidence_bytes
from app.services.embedding_service import search_similar_chunks
from app.services.extraction_service import (
    ExtractedClaimItemSchema,
    ExtractedEventSchema,
    ExtractedLocationSchema,
    ExtractedObjectSchema,
    ExtractedPersonSchema,
    ExtractedRelationshipSchema,
    ExtractedUncertaintySchema,
    ExtractionServiceError,
    GeminiStructuredExtractor,
    StructuredExtractionPayload,
)


class _DeterministicTestEmbedder:
    model_name = "test-embed-v1"
    dimensions = 8

    def embed_texts(self, texts: Sequence[str]) -> List[List[float]]:
        vectors: List[List[float]] = []
        for text in texts:
            low = text.lower()
            v = [
                1.0 if "vault" in low else 0.1,
                1.0 if "badge" in low or "jw-204" in low else 0.1,
                1.0 if "solberg" in low else 0.1,
                1.0 if "thermal" in low else 0.1,
                1.0 if "witness" in low or "alibi" in low else 0.1,
                0.2,
                0.2,
                0.2,
            ]
            vectors.append(v)
        return vectors


class _ControlledLLMExtractor:
    model_name = "gemini-test-structured"

    def __init__(self, *, fail_times: int = 0) -> None:
        self.fail_times = fail_times
        self.calls = 0

    def extract_from_chunk(
        self,
        *,
        chunk_text: str,
        document_name: str,
        file_type: str,
        default_location_label: str,
    ) -> StructuredExtractionPayload:
        self.calls += 1
        if self.calls <= self.fail_times:
            raise ExtractionServiceError("Simulated malformed LLM JSON payload")

        return StructuredExtractionPayload(
            document_summary=f"Extracted summary from {document_name}",
            people=[ExtractedPersonSchema(name="Clara Hayes", role_hint="person", source_location=default_location_label)],
            suspects=[ExtractedPersonSchema(name="Julian Ward", role_hint="suspect", source_location=default_location_label)],
            witnesses=[ExtractedPersonSchema(name="Marcus Bell", role_hint="witness", source_location=default_location_label)],
            locations=[ExtractedLocationSchema(name="Vault B", source_location=default_location_label)],
            objects=[ExtractedObjectSchema(name="Badge JW-204", object_category="BADGE_OR_CREDENTIAL", source_location=default_location_label)],
            events=[
                ExtractedEventSchema(
                    title="Badge JW-204 accessed Vault B",
                    description="Keycard reader logged Vault B unlock.",
                    people_involved=["Julian Ward"],
                    location="Vault B",
                    original_timestamp="2026-11-28T22:14:00Z",
                    timestamp_certainty_hint="exact",
                    is_witness_allegation=False,
                    source_location=default_location_label,
                    source_excerpt="Badge JW-204 opened Vault B at 22:14Z",
                    confidence=0.92,
                ),
                ExtractedEventSchema(
                    title="Witness claimed Ward stayed at East Exit",
                    description="Marcus Bell alleged Ward was outside.",
                    people_involved=["Julian Ward", "Marcus Bell"],
                    location="East Exit",
                    original_timestamp="around 2026-11-28 22:15 UTC",
                    timestamp_certainty_hint="approximate",
                    is_witness_allegation=True,
                    source_location=default_location_label,
                    source_excerpt="Bell recalled seeing Ward near East Exit around 22:15.",
                    confidence=0.65,
                ),
            ],
            dates=["2026-11-28"],
            timestamps=["2026-11-28T22:14:00Z", "around 2026-11-28 22:15 UTC"],
            witness_claims=[
                ExtractedClaimItemSchema(
                    claim_text="Marcus Bell stated Julian Ward stood at East Exit around 22:15.",
                    source_excerpt="Bell recalled seeing Ward near East Exit around 22:15.",
                    source_location=default_location_label,
                    claim_type="WITNESS_CLAIM",
                    epistemic_category="EXTRACTED_CLAIM",
                    explicit_statement="Witness Bell gave verbal recollection of Ward near East Exit.",
                    ai_interpretation="Witness recollection could conflict with Vault B badge swipe if badge was not loaned.",
                    unknown_gaps="Lighting conditions at East Exit not recorded.",
                    confidence=0.65,
                    referenced_entities=["Marcus Bell", "Julian Ward"],
                )
            ],
            reported_observations=[
                ExtractedClaimItemSchema(
                    claim_text="Electronic access log shows Badge JW-204 entered Vault B at 22:14:00Z.",
                    source_excerpt="Badge JW-204 opened Vault B at 22:14Z",
                    source_location=default_location_label,
                    claim_type="REPORTED_OBSERVATION",
                    epistemic_category="EXTRACTED_CLAIM",
                    explicit_statement="Reader recorded token JW-204 unlock event.",
                    ai_interpretation="Strong physical token presence at Vault B.",
                    unknown_gaps="No CCTV frame confirms cardholder identity.",
                    confidence=0.92,
                    referenced_entities=["Julian Ward", "Vault B", "Badge JW-204"],
                )
            ],
            relationships=[
                ExtractedRelationshipSchema(
                    source_entity="Julian Ward",
                    target_entity="Badge JW-204",
                    relationship_type="ASSIGNED_TOKEN",
                    description="Issued credential JW-204.",
                    source_location=default_location_label,
                    confidence=0.95,
                )
            ],
            uncertainties=[
                ExtractedUncertaintySchema(
                    description="Camera footage inside Vault B corridor is missing for 22:10-22:20.",
                    epistemic_category="ASSUMPTION",
                    source_location=default_location_label,
                    confidence=0.8,
                )
            ],
        )


def _make_pdf_bytes(pages: List[str]) -> bytes:
    pdf = pymupdf.open()
    for ptext in pages:
        page = pdf.new_page()
        page.insert_text((72, 72), ptext)
    return pdf.tobytes()


def _make_docx_bytes(paragraphs: List[str], table_rows: List[List[str]]) -> bytes:
    doc = Document()
    for p in paragraphs:
        doc.add_paragraph(p)
    if table_rows:
        tbl = doc.add_table(rows=len(table_rows), cols=len(table_rows[0]))
        for r_idx, row in enumerate(table_rows):
            for c_idx, val in enumerate(row):
                tbl.cell(r_idx, c_idx).text = val
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def test_multiformat_parsing_and_chunking_preserves_source_locators() -> None:
    # 1. PDF (multi-page)
    pdf_bytes = _make_pdf_bytes(["Vault B incident page one.\n\nSecond paragraph.", "Page two addendum note."])
    parsed_pdf = parse_evidence_bytes(pdf_bytes, "report.pdf")
    assert any(s.source_page == 1 for s in parsed_pdf.segments)
    assert any(s.source_page == 2 for s in parsed_pdf.segments)
    assert "Page two addendum note" in parsed_pdf.raw_content

    # 2. DOCX (paragraphs + table)
    docx_bytes = _make_docx_bytes(
        ["Statement from night guard.", "Observed door ajar at 22:14 UTC."],
        [["Time", "Location"], ["22:14 UTC", "Vault B"]],
    )
    parsed_docx = parse_evidence_bytes(docx_bytes, "statement.docx")
    assert any("Para 1" in s.source_location_label for s in parsed_docx.segments)
    assert any("Table 1, Row 2" in s.source_location_label for s in parsed_docx.segments)

    # 3. CSV
    parsed_csv = parse_evidence_bytes(b"ts,badge\n2026-11-28T22:14:00Z,JW-204\n", "access.csv")
    assert parsed_csv.segments[0].source_row == 2
    assert "Row 2" in parsed_csv.segments[0].source_location_label

    # 4. JSON
    parsed_json = parse_evidence_bytes(
        json.dumps([{"event": "airlock_override", "token": "HS-09"}]).encode("utf-8"),
        "audit.json",
    )
    assert parsed_json.segments[0].source_row == 1
    assert "JSON $[0]" in parsed_json.segments[0].source_location_label

    # 5. Plain-text Email (.eml)
    eml_bytes = (
        b"From: guard@harbor.local\n"
        b"To: chief@harbor.local\n"
        b"Date: Sat, 28 Nov 2026 22:30:00 +0000\n"
        b"Subject: Vault B Alert\n\n"
        b"Alarm triggered during routine sweep.\n"
    )
    parsed_eml = parse_evidence_bytes(eml_bytes, "alert.eml")
    assert parsed_eml.source_recorded_at is not None
    assert parsed_eml.provenance_metadata["email_headers"]["subject"] == "Vault B Alert"
    assert any("Email Headers" in s.source_location_label for s in parsed_eml.segments)
    assert any("Email Body Para" in s.source_location_label for s in parsed_eml.segments)

    # 6. Chunking divides long document preserving offsets
    long_text = "\n\n".join(f"Paragraph {i}: forensic telemetry payload " + ("X" * 180) for i in range(1, 20))
    parsed_long = parse_evidence_bytes(long_text.encode("utf-8"), "long_notes.txt")
    chunks = build_document_chunks(parsed_long, max_chars=700, overlap_chars=150)
    assert len(chunks) >= 4
    assert all(c.source_char_end >= c.source_char_start for c in chunks)
    assert all(c.content_sha256 for c in chunks)


def test_pipeline_extraction_provenance_embeddings_retry_and_deduplication(
    client: TestClient,
    db_session,
    register_and_login,
) -> None:
    user = register_and_login("pipeline_lead")
    client.post(
        "/api/cases",
        headers=user["headers"],
        json={"id": "CASE-PIPE", "title": "Document Intelligence Pipeline Case"},
    )

    embedder = _DeterministicTestEmbedder()
    flaky_extractor = _ControlledLLMExtractor(fail_times=1)

    app = client.app
    app.dependency_overrides[resolve_extractor] = lambda: flaky_extractor
    app.dependency_overrides[resolve_embedder] = lambda: embedder

    # 1. Spoofed binary in .docx rejected
    bad_docx = client.post(
        "/api/cases/CASE-PIPE/evidence/upload",
        headers=user["headers"],
        files=[("files", ("fake.docx", b"not-a-zip-docx", "application/octet-stream"))],
    )
    assert bad_docx.status_code == 415

    # 2. First upload encounters malformed LLM response -> marks FAILED cleanly & embeds chunks
    eml_payload = (
        b"From: security@meridian.local\n"
        b"To: lead@meridian.local\n"
        b"Date: Sat, 28 Nov 2026 22:20:00 +0000\n"
        b"Subject: Vault B Report\n\n"
        b"Badge JW-204 opened Vault B at 22:14Z. Marcus Bell saw Ward near East Exit around 22:15.\n"
    )
    res1 = client.post(
        "/api/cases/CASE-PIPE/evidence/upload",
        headers=user["headers"],
        files=[("files", ("vault_alert.eml", eml_payload, "message/rfc822"))],
    )
    assert res1.status_code == 201
    ev_id = res1.json()["uploaded"][0]["id"]
    assert res1.json()["ai_extraction_status"] == "FAILED"

    doc_row = db_session.get(EvidenceDocument, ev_id)
    assert doc_row is not None
    assert doc_row.processing_status == "FAILED"
    assert "malformed llm" in (doc_row.processing_error or "").lower()
    assert doc_row.processing_attempts == 1

    # 3. Retry processing via POST /process -> succeeds cleanly with full provenance & zero fake facts
    retry_res = client.post(
        f"/api/cases/CASE-PIPE/evidence/{ev_id}/process",
        headers=user["headers"],
    )
    assert retry_res.status_code == 200
    retry_data = retry_res.json()
    assert retry_data["processing_status"] == "COMPLETED"
    assert retry_data["chunks_stored"] >= 1
    assert retry_data["embeddings_stored"] >= 1
    assert retry_data["claims_extracted"] >= 2
    assert retry_data["events_extracted"] == 2
    assert retry_data["relationships_extracted"] >= 1
    assert retry_data["uncertainties_recorded"] >= 1

    # 4. Retry again with force=False prevents duplicate ingestion
    dup_proc = client.post(
        f"/api/cases/CASE-PIPE/evidence/{ev_id}/process",
        headers=user["headers"],
    )
    assert dup_proc.status_code == 200
    assert dup_proc.json()["already_processed"] is True

    # 5. Verify DB epistemic rules & claim provenance fields
    claims = db_session.query(EvidenceClaim).filter(EvidenceClaim.evidence_document_id == ev_id).all()
    assert len(claims) >= 3
    for clm in claims:
        assert clm.id.startswith("CLM-")
        assert clm.case_id == "CASE-PIPE"
        assert clm.evidence_document_id == ev_id
        assert clm.source_document == "vault_alert.eml"
        assert clm.source_location
        assert clm.extracted_text
        assert clm.extraction_timestamp is not None
        # AI must NEVER produce VERIFIED_OBSERVATION or ORIGINAL_SOURCE
        assert clm.epistemic_category not in {
            EpistemicCategory.VERIFIED_OBSERVATION.value,
            EpistemicCategory.ORIGINAL_SOURCE.value,
        }

    witness_claims = [c for c in claims if c.claim_type == "WITNESS_CLAIM"]
    assert len(witness_claims) == 1
    assert witness_claims[0].epistemic_category == EpistemicCategory.EXTRACTED_CLAIM.value

    # Entities & relationships persisted
    entities = db_session.query(ExtractedEntity).filter(ExtractedEntity.case_id == "CASE-PIPE").all()
    assert any(e.canonical_name == "Julian Ward" for e in entities)
    rels = db_session.query(EntityRelationship).filter(EntityRelationship.case_id == "CASE-PIPE").all()
    assert len(rels) >= 1

    # Semantic search over stored embeddings returns the stored chunk (service + HTTP API)
    q_vec = embedder.embed_texts(["Vault B badge JW-204"])[0]
    matches = search_similar_chunks(db_session, case_id="CASE-PIPE", query_embedding=q_vec, top_k=3)
    assert len(matches) >= 1
    assert matches[0][0].evidence_document_id == ev_id

    search_http = client.get(
        "/api/cases/CASE-PIPE/evidence/search?q=Vault+B+badge+JW-204&top_k=3",
        headers=user["headers"],
    )
    assert search_http.status_code == 200
    assert len(search_http.json()["hits"]) >= 1
    assert search_http.json()["hits"][0]["evidence_document_id"] == ev_id

    # PDF upload works end-to-end as well
    pdf_bytes = _make_pdf_bytes(["Chief officer confirmed ledger missing at 22:30 UTC."])
    pdf_up = client.post(
        "/api/cases/CASE-PIPE/evidence/upload",
        headers=user["headers"],
        files=[("files", ("ledger_memo.pdf", pdf_bytes, "application/pdf"))],
    )
    assert pdf_up.status_code == 201
    assert pdf_up.json()["ai_extraction_status"] == "COMPLETED"


def test_gemini_extractor_retries_transient_api_error_then_parses(monkeypatch) -> None:
    calls = {"count": 0}

    class _FakeResponse:
        text = json.dumps({
            "document_summary": "Recovered after retry.",
            "reported_observations": [
                {
                    "claim_text": "Reader log recorded entry at 22:14 UTC.",
                    "source_location": "Row 2",
                    "claim_type": "REPORTED_OBSERVATION",
                    "epistemic_category": "EXTRACTED_CLAIM",
                }
            ],
        })

    class _FakeModels:
        def generate_content(self, **_kwargs):
            calls["count"] += 1
            if calls["count"] == 1:
                raise RuntimeError("503 Service Unavailable")
            return _FakeResponse()

    class _FakeClient:
        def __init__(self, api_key: str) -> None:
            self.models = _FakeModels()

    import google.genai as genai

    monkeypatch.setattr(genai, "Client", _FakeClient)
    extractor = GeminiStructuredExtractor(api_key="test-key", max_retries=2, backoff_seconds=0.0)
    res = extractor.extract_from_chunk(
        chunk_text="[Row 2] 22:14 UTC entry",
        document_name="log.csv",
        file_type="CSV",
        default_location_label="Row 2",
    )
    assert calls["count"] == 2
    assert res.reported_observations[0].claim_text == "Reader log recorded entry at 22:14 UTC."
