"""End-to-end integration tests for coordinated 14-step investigation orchestrator, reasoning records, chat, 15-section final reports, PDF export, and non-destructive reinvestigation."""

from __future__ import annotations

from typing import List, Sequence

import pymupdf
from fastapi.testclient import TestClient

from app.api.routes.evidence import resolve_extractor
from app.api.routes.retrieval import resolve_rag_embedder, resolve_rag_generator
from app.models.enums import ClaimType
from app.models.report import ReportVersion
from app.services.extraction_service import (
    ExtractedClaimItemSchema,
    ExtractedEventSchema,
    ExtractedLocationSchema,
    ExtractedObjectSchema,
    ExtractedPersonSchema,
    ExtractedRelationshipSchema,
    ExtractedUncertaintySchema,
    StructuredExtractionPayload,
)
from app.services.rag_service import GroundedLLMCitationItem, GroundedRAGLLMOutput


class _OrchestratorTestEmbedder:
    model_name = "test-orch-embed"
    dimensions = 6

    def embed_texts(self, texts: Sequence[str]) -> List[List[float]]:
        return [
            [
                1.0 if "solberg" in t.lower() or "airlock" in t.lower() else 0.1,
                1.0 if "cron" in t.lower() or "workstation" in t.lower() else 0.1,
                1.0 if "thermal" in t.lower() else 0.1,
                0.2,
                0.2,
                0.2,
            ]
            for t in texts
        ]


class _OrchestratorTestExtractor:
    model_name = "gemini-test-orchestrator"

    def extract_from_chunk(
        self,
        *,
        chunk_text: str,
        document_name: str,
        file_type: str,
        default_location_label: str,
    ) -> StructuredExtractionPayload:
        low = chunk_text.lower()
        if "cron" in low or "scheduled" in low:
            return StructuredExtractionPayload(
                document_summary="Cron forensic dump shows automated email delivery at 01:28:40 UTC.",
                suspects=[ExtractedPersonSchema(name="Henrik Solberg", role_hint="suspect", source_location=default_location_label)],
                locations=[ExtractedLocationSchema(name="East Wing Quarters", source_location=default_location_label)],
                events=[
                    ExtractedEventSchema(
                        title="Automated delayed-send cron ran on QUARTERS-WS-04",
                        description="Workstation scheduled script sent draft at 01:28:40 UTC without live user keyboard input.",
                        people_involved=["Henrik Solberg"],
                        location="East Wing Quarters",
                        original_timestamp="2026-11-30T01:28:40Z",
                        source_location=default_location_label,
                    )
                ],
                reported_observations=[
                    ExtractedClaimItemSchema(
                        claim_text="Workstation QUARTERS-WS-04 executed a scheduled delayed-send email cron script at 01:28:40Z (no live physical presence required), challenging Henrik Solberg's alibi.",
                        source_location=default_location_label,
                        claim_type="REPORTED_OBSERVATION",
                        referenced_entities=["Henrik Solberg", "East Wing Quarters"],
                    )
                ],
                relationships=[
                    ExtractedRelationshipSchema(
                        source_entity="Henrik Solberg",
                        target_entity="East Wing Quarters",
                        relationship_type="OWNED_WORKSTATION_CRON",
                        description="Cron script on Quarters workstation.",
                        source_location=default_location_label,
                    )
                ],
            )

        return StructuredExtractionPayload(
            document_summary="Biometric override and workstation alibi logs.",
            suspects=[ExtractedPersonSchema(name="Henrik Solberg", role_hint="suspect", source_location=default_location_label)],
            locations=[
                ExtractedLocationSchema(name="Vault Airlock", source_location=default_location_label),
                ExtractedLocationSchema(name="East Wing Quarters", source_location=default_location_label),
            ],
            objects=[ExtractedObjectSchema(name="Token HS-09", object_category="BADGE_OR_CREDENTIAL", source_location=default_location_label)],
            events=[
                ExtractedEventSchema(
                    title="Token HS-09 unlocked Vault Airlock",
                    description="Biometric token HS-09 assigned to Henrik Solberg triggered airlock override.",
                    people_involved=["Henrik Solberg"],
                    location="Vault Airlock",
                    original_timestamp="2026-11-30T01:12:19Z",
                    source_location=default_location_label,
                )
            ],
            reported_observations=[
                ExtractedClaimItemSchema(
                    claim_text="Biometric Token HS-09 belonging to Henrik Solberg unlocked Vault Airlock at 2026-11-30T01:12:19Z.",
                    source_location=default_location_label,
                    claim_type="REPORTED_OBSERVATION",
                    referenced_entities=["Henrik Solberg", "Vault Airlock", "Token HS-09"],
                )
            ],
            witness_claims=[
                ExtractedClaimItemSchema(
                    claim_text="Henrik Solberg stated he never left East Wing Quarters between 2026-11-30 01:00 and 01:45 UTC.",
                    source_location=default_location_label,
                    claim_type="WITNESS_CLAIM",
                    referenced_entities=["Henrik Solberg", "East Wing Quarters"],
                )
            ],
            relationships=[
                ExtractedRelationshipSchema(
                    source_entity="Henrik Solberg",
                    target_entity="Token HS-09",
                    relationship_type="ASSIGNED_TOKEN",
                    description="Root airlock override token.",
                    source_location=default_location_label,
                )
            ],
            uncertainties=[
                ExtractedUncertaintySchema(
                    description="35-minute thermal buffer checksum between 01:10 and 01:45 UTC not yet recovered.",
                    epistemic_category="ASSUMPTION",
                    source_location=default_location_label,
                )
            ],
        )


class _OrchestratorChatGenerator:
    model_name = "gpt-4o-mini-orch-test"

    def generate_grounded_answer(self, *, question: str, retrieved):
        top = retrieved[0]
        return GroundedRAGLLMOutput(
            direct_facts=f"Retrieved evidence [{top.evidence_id}] ({top.source_location}) indicates: {top.excerpt[:120]}",
            extracted_claims=f"Attributed statement [{top.evidence_id}].",
            interpretations_and_hypotheses=f"Connects [{top.evidence_id}] to Henrik Solberg's airlock window.",
            uncertainty_and_gaps="Thermal buffer gap remains unresolved.",
            speculation="Alternate credential use remains possible.",
            insufficient_evidence=False,
            citations=[
                GroundedLLMCitationItem(
                    evidence_id=top.evidence_id,
                    claim_id=top.claim_id,
                    source_location=top.source_location,
                    quoted_excerpt=top.excerpt[:100],
                    citation_section="EXTRACTED_CLAIM",
                )
            ],
        )


def test_complete_orchestrator_chat_structured_pdf_report_and_reinvestigation(
    client: TestClient,
    db_session,
    register_and_login,
) -> None:
    user = register_and_login("orch_lead")
    client.post(
        "/api/cases",
        headers=user["headers"],
        json={"id": "CASE-ORCH", "title": "Vespera Observatory Vault"},
    )
    client.post(
        "/api/cases/CASE-ORCH/suspects",
        headers=user["headers"],
        json={"id": "SUS-ORCH1", "case_id": "CASE-ORCH", "name": "Henrik Solberg", "role": "Architect"},
    )

    # Wire test extractor & embedder for clean offline end-to-end execution
    client.app.dependency_overrides[resolve_extractor] = lambda: _OrchestratorTestExtractor()
    client.app.dependency_overrides[resolve_rag_embedder] = lambda: _OrchestratorTestEmbedder()
    client.app.dependency_overrides[resolve_rag_generator] = lambda: _OrchestratorChatGenerator()

    # Upload initial baseline evidence
    up1 = client.post(
        "/api/cases/CASE-ORCH/evidence/upload",
        headers=user["headers"],
        data={"suspect": "Henrik Solberg", "location": "Vault Airlock"},
        files=[
            ("files", ("Airlock_And_Alibi.txt", b"Token HS-09 override at 01:12:19Z vs East Wing Quarters alibi 01:00-01:45Z.", "text/plain")),
        ],
    )
    assert up1.status_code == 201
    ev1_id = up1.json()["uploaded"][0]["id"]

    # 1. Run Complete 14-step Investigation Orchestrator
    run_res = client.post(
        "/api/cases/CASE-ORCH/investigations/run",
        headers=user["headers"],
        json={"title": "Observatory Baseline Run", "generate_report": True},
    )
    assert run_res.status_code == 201
    run_data = run_res.json()
    session_id = run_data["session"]["id"]
    report_id = run_data["report_id"]
    v1_id = run_data["report_version_id"]

    assert run_data["investigation_version_label"] == "v1.0"
    assert run_data["processed_documents_count"] == 1
    assert run_data["timeline_events_count"] >= 1
    assert run_data["contradictions_flagged"] >= 1
    assert run_data["suspects_evaluated"] == 1
    assert len(run_data["competing_explanations"]) >= 2
    assert len(run_data["unresolved_questions"]) >= 1

    # Verify concise verifiable reasoning steps stored & retrievable
    step_names = [s["step_name"] for s in run_data["reasoning_steps"]]
    assert "RETRIEVE_CASE_METADATA" in step_names
    assert "BUILD_CHRONOLOGICAL_TIMELINE" in step_names
    assert "DETECT_CONTRADICTIONS" in step_names
    assert "ANALYZE_SUSPECTS" in step_names
    assert "SAVE_INVESTIGATION_VERSION" in step_names

    reasoning_http = client.get(
        f"/api/cases/CASE-ORCH/investigations/{session_id}/reasoning",
        headers=user["headers"],
    )
    assert reasoning_http.status_code == 200
    assert len(reasoning_http.json()) == len(step_names)

    # 2. Ask Investigator Follow-up Question -> logs grounded QA + chat reasoning record
    chat_res = client.post(
        f"/api/cases/CASE-ORCH/investigations/{session_id}/questions",
        headers=user["headers"],
        json={"question_text": "What evidence challenges Henrik Solberg at Vault Airlock?"},
    )
    assert chat_res.status_code == 201
    assert chat_res.json()["answer_status"] == "COMPLETED"
    assert ev1_id in chat_res.json()["qa"]["cited_evidence_ids"]

    reasoning_after_chat = client.get(
        f"/api/cases/CASE-ORCH/investigations/{session_id}/reasoning",
        headers=user["headers"],
    )
    assert any(r["step_name"] == "INVESTIGATOR_CHAT_QUERY" for r in reasoning_after_chat.json())

    # 3. Verify 15 Final Report Sections & PDF Export
    exp_json = client.get(
        f"/api/cases/CASE-ORCH/reports/{report_id}/export?format=json&version_number=1",
        headers=user["headers"],
    )
    assert exp_json.status_code == 200
    v1_sections = exp_json.json()["version"]["structured_sections"]
    for req_sec in (
        "case_overview",
        "investigation_summary",
        "people_and_suspects",
        "extracted_facts",
        "timeline",
        "important_evidence",
        "contradictions",
        "suspect_by_suspect_analysis",
        "supporting_evidence",
        "opposing_evidence",
        "most_likely_explanation",
        "confidence_assessment",
        "alternative_explanations",
        "unresolved_questions",
        "evidence_citations",
    ):
        assert req_sec in v1_sections

    exp_pdf = client.get(
        f"/api/cases/CASE-ORCH/reports/{report_id}/export?format=pdf&version_number=1",
        headers=user["headers"],
    )
    assert exp_pdf.status_code == 200
    assert exp_pdf.headers["content-type"] == "application/pdf"
    assert exp_pdf.content.startswith(b"%PDF-")
    with pymupdf.open(stream=exp_pdf.content, filetype="pdf") as pdf_doc:
        pdf_text = "\n".join(p.get_text("text") for p in pdf_doc)
    assert "FINAL INVESTIGATION REPORT (v1.0)" in pdf_text
    assert "Vespera Observatory Vault" in pdf_text

    # 4. Upload NEW post-report evidence & trigger Reinvestigation -> creates v2.0 leaving v1.0 intact
    up2 = client.post(
        "/api/cases/CASE-ORCH/evidence/upload",
        headers=user["headers"],
        data={
            "suspect": "Henrik Solberg",
            "location": "East Wing Quarters",
            "introduced_in_report_version_id": v1_id,
        },
        files=[
            ("files", ("Quarters_WS04_CronDump.txt", b"Scheduled cron job delayed-send email ran at 2026-11-30T01:28:40Z.", "text/plain")),
        ],
    )
    assert up2.status_code == 201
    ev2_id = up2.json()["uploaded"][0]["id"]

    reinv = client.post(
        "/api/cases/CASE-ORCH/investigations/reinvestigate",
        headers=user["headers"],
        json={"new_evidence_ids": [ev2_id], "report_id": report_id},
    )
    assert reinv.status_code == 201
    reinv_data = reinv.json()
    assert reinv_data["previous_version_label"] == "v1.0"
    assert reinv_data["new_version_label"] == "v2.0"
    assert ev2_id in reinv_data["new_evidence_ids"]
    assert ev1_id in reinv_data["related_existing_evidence_ids"]
    assert ev2_id in reinv_data["delta_summary"]

    # Previous v1.0 MUST remain intact & un-overwritten!
    v1_db = db_session.get(ReportVersion, v1_id)
    v2_db = db_session.get(ReportVersion, reinv_data["new_version_id"])
    assert v1_db is not None and v2_db is not None
    assert v1_db.version_label == "v1.0"
    assert v1_db.reinvestigation_delta_summary == ""
    assert v2_db.parent_version_id == v1_id
    assert ev2_id in v2_db.reinvestigation_delta_summary
