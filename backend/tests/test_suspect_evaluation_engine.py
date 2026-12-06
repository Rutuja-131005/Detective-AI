"""Tests for evidence-driven suspect evaluation, duplicate-source collapsing, inconclusive states, and explainable rubric confidence."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.models.contradiction import Contradiction, ContradictionClaim
from app.models.entity import EntityRelationship, ExtractedEntity
from app.models.enums import (
    ClaimType,
    ContradictionClaimSide,
    EntityType,
    EpistemicCategory,
    EventVerificationStatus,
)
from app.models.event import Event
from app.models.evidence import EvidenceClaim, EvidenceDocument
from app.models.report import InvestigationReport, ReportVersion
from app.models.suspect import Suspect


def test_suspect_evaluation_ten_dimensions_duplicate_collapsing_and_inconclusive_verdicts(
    client: TestClient,
    db_session,
    register_and_login,
) -> None:
    user = register_and_login("sus_eval_lead")
    client.post(
        "/api/cases",
        headers=user["headers"],
        json={"id": "CASE-SUSEVAL", "title": "Vespera Suspect Evaluation"},
    )

    # Start investigation session & v1.0 report baseline to link assessments to version IDs
    ses_res = client.post(
        "/api/cases/CASE-SUSEVAL/investigations",
        headers=user["headers"],
        json={"title": "Suspect Evaluation v1"},
    )
    session_id = ses_res.json()["id"]

    # Entities for suspect-to-suspect relationship graph
    ent_a = ExtractedEntity(
        id="ENT-SE1",
        case_id="CASE-SUSEVAL",
        entity_type=EntityType.PERSON.value,
        canonical_name="Henrik Solberg",
        normalized_name="henrik solberg",
    )
    ent_b = ExtractedEntity(
        id="ENT-SE2",
        case_id="CASE-SUSEVAL",
        entity_type=EntityType.PERSON.value,
        canonical_name="Nadia Lindholm",
        normalized_name="nadia lindholm",
    )
    db_session.add_all([ent_a, ent_b])
    db_session.flush()

    sus_main = Suspect(
        id="SUS-SE1",
        case_id="CASE-SUSEVAL",
        entity_id="ENT-SE1",
        name="Henrik Solberg",
        role="Chief Systems Architect",
    )
    sus_weak = Suspect(
        id="SUS-SE2",
        case_id="CASE-SUSEVAL",
        entity_id="ENT-SE2",
        name="Nadia Lindholm",
        role="Research Assistant",
    )
    db_session.add_all([sus_main, sus_weak])

    doc_csv = EvidenceDocument(
        id="EV-SE1",
        case_id="CASE-SUSEVAL",
        ingested_by_id=user["user"]["id"],
        file_name="Biometric_Audit.csv",
        file_type="CSV",
        source_category="Access Log",
        source_sha256="sha_biometric_1",
        location="Vault Airlock",
        suspect="Henrik Solberg",
    )
    doc_eml = EvidenceDocument(
        id="EV-SE2",
        case_id="CASE-SUSEVAL",
        ingested_by_id=user["user"]["id"],
        file_name="HR_Patent_Dispute.eml",
        file_type="EML",
        source_category="Email",
        source_sha256="sha_hr_2",
        suspect="Henrik Solberg",
    )
    doc_copy1 = EvidenceDocument(
        id="EV-SE3",
        case_id="CASE-SUSEVAL",
        ingested_by_id=user["user"]["id"],
        file_name="Copy_Guard_Memo_1.txt",
        file_type="TXT",
        source_sha256="sha_copy_memo",
        suspect="Nadia Lindholm",
    )
    doc_copy2 = EvidenceDocument(
        id="EV-SE4",
        case_id="CASE-SUSEVAL",
        ingested_by_id=user["user"]["id"],
        file_name="Copy_Guard_Memo_2.txt",
        file_type="TXT",
        source_sha256="sha_copy_memo_repost",
        suspect="Nadia Lindholm",
    )
    doc_exculp = EvidenceDocument(
        id="EV-SE5",
        case_id="CASE-SUSEVAL",
        ingested_by_id=user["user"]["id"],
        file_name="Quarters_Workstation_Note.txt",
        file_type="TXT",
        source_sha256="sha_exculp_5",
        suspect="Henrik Solberg",
    )
    db_session.add_all([doc_csv, doc_eml, doc_copy1, doc_copy2, doc_exculp])
    db_session.flush()

    c1 = EvidenceClaim(
        id="CLM-SE1",
        case_id="CASE-SUSEVAL",
        evidence_document_id="EV-SE1",
        claim_text="Henrik Solberg held root biometric override privileges and token HS-09 entered Vault Airlock at 01:12:19 UTC.",
        source_row=2,
        source_location_label="Row 2",
        claim_type=ClaimType.REPORTED_OBSERVATION.value,
    )
    c2 = EvidenceClaim(
        id="CLM-SE2",
        case_id="CASE-SUSEVAL",
        evidence_document_id="EV-SE2",
        claim_text="HR email noted Henrik Solberg had an unresolved patent dispute over ownership.",
        source_paragraph=1,
        source_location_label="Email Body Para 1",
        claim_type=ClaimType.WITNESS_CLAIM.value,
    )
    c3 = EvidenceClaim(
        id="CLM-SE3",
        case_id="CASE-SUSEVAL",
        evidence_document_id="EV-SE5",
        claim_text="Henrik Solberg alibi corroborated by automated scheduled script or confirmed elsewhere on workstation at 01:28 UTC.",
        source_line_start=1,
        source_line_end=1,
        source_location_label="Line 1",
        claim_type=ClaimType.WITNESS_CLAIM.value,
    )
    c_gap = EvidenceClaim(
        id="CLM-SEGAP",
        case_id="CASE-SUSEVAL",
        evidence_document_id="EV-SE1",
        claim_text="Thermal sensor buffer packet checksum missing for 01:10-01:45 UTC.",
        source_row=9,
        source_location_label="Row 9",
        claim_type=ClaimType.UNCERTAINTY.value,
        epistemic_category=EpistemicCategory.ASSUMPTION.value,
    )
    # 2 copies of identical unverified assertion for Nadia Lindholm -> MUST collapse to 1 independent source!
    c_dup1 = EvidenceClaim(
        id="CLM-SEDUP1",
        case_id="CASE-SUSEVAL",
        evidence_document_id="EV-SE3",
        claim_text="Guard overheard hearsay rumor that Nadia Lindholm walked near East Wing.",
        source_line_start=1,
        source_line_end=1,
        source_location_label="Line 1",
        claim_type=ClaimType.WITNESS_CLAIM.value,
    )
    c_dup2 = EvidenceClaim(
        id="CLM-SEDUP2",
        case_id="CASE-SUSEVAL",
        evidence_document_id="EV-SE4",
        claim_text="FWD: Guard overheard hearsay rumor that Nadia Lindholm walked near East Wing.",
        source_line_start=1,
        source_line_end=1,
        source_location_label="Line 1",
        claim_type=ClaimType.WITNESS_CLAIM.value,
    )
    db_session.add_all([c1, c2, c3, c_gap, c_dup1, c_dup2])
    db_session.flush()

    db_session.add(
        EntityRelationship(
            id="REL-SE1",
            case_id="CASE-SUSEVAL",
            source_entity_id="ENT-SE1",
            target_entity_id="ENT-SE2",
            relationship_type="CO_RESEARCHER",
            description="Co-authored vault telemetry specification.",
            supporting_claim_id="CLM-SE1",
            supporting_evidence_id="EV-SE1",
        )
    )
    db_session.add(
        Event(
            id="EVT-SE1",
            case_id="CASE-SUSEVAL",
            primary_evidence_id="EV-SE1",
            occurred_at=datetime(2026, 11, 30, 1, 12, 19, tzinfo=timezone.utc),
            date_label="Nov 30, 2026",
            time_label="01:12 UTC",
            title="Token HS-09 override",
            actor_name="Henrik Solberg",
            location_name="Vault Airlock",
            verification_status=EventVerificationStatus.CONFLICTING.value,
            ordering_uncertain=True,
        )
    )
    ctr = Contradiction(
        id="CTR-SE1",
        case_id="CASE-SUSEVAL",
        suspect_id="SUS-SE1",
        primary_claim_id="CLM-SE1",
        conflicting_claim_id="CLM-SE3",
        suspect_name="Henrik Solberg",
        status="Potential",
        severity="High",
        contradiction_type="ALIBI_CONTRADICTION",
        explanation="Airlock override 01:12 vs Workstation activity 01:28.",
    )
    db_session.add(ctr)
    db_session.flush()
    db_session.add_all([
        ContradictionClaim(contradiction_id="CTR-SE1", claim_id="CLM-SE1", claim_side=ContradictionClaimSide.CLAIM_A.value),
        ContradictionClaim(contradiction_id="CTR-SE1", claim_id="CLM-SE3", claim_side=ContradictionClaimSide.CLAIM_B.value),
    ])

    rpt = InvestigationReport(id="RPT-SE1", case_id="CASE-SUSEVAL", created_by_id=user["user"]["id"], title="Vespera v1")
    db_session.add(rpt)
    db_session.flush()
    rv = ReportVersion(
        id="RPV-SE1",
        report_id="RPT-SE1",
        case_id="CASE-SUSEVAL",
        authored_by_id=user["user"]["id"],
        version_number=1,
        version_label="v1.0",
        headline="Baseline",
    )
    db_session.add(rv)
    db_session.commit()

    # Run Suspect Evaluation
    eval_res = client.post(
        "/api/cases/CASE-SUSEVAL/suspects/evaluate",
        headers=user["headers"],
        json={
            "investigation_session_id": session_id,
            "report_version_id": "RPV-SE1",
        },
    )
    assert eval_res.status_code == 200
    data = eval_res.json()
    assert data["evaluated_count"] == 2
    assert data["investigation_session_id"] == session_id
    assert data["report_version_id"] == "RPV-SE1"
    assert data["investigation_version_label"] == "v1.0"

    by_suspect = {a["suspect_id"]: a for a in data["assessments"]}

    # 1. Henrik Solberg: 10 dimensions, supporting + opposing evidence, explainable factors, safeguards
    henrik = by_suspect["SUS-SE1"]
    payload = henrik["analysis_payload"]
    for key in (
        "possible_motive",
        "opportunity",
        "location_access",
        "alibi",
        "supporting_evidence",
        "opposing_evidence",
        "contradictions",
        "relationships_with_other_suspects",
        "unverified_claims",
        "missing_information",
        "reasoning_trace",
        "alternative_explanations",
    ):
        assert key in payload

    assert "does not prove guilt" in payload["possible_motive"]["safeguard"].lower()
    assert "does not prove guilt" in payload["opportunity"]["safeguard"].lower()
    assert len(payload["supporting_evidence"]) >= 1
    assert len(payload["opposing_evidence"]) >= 1
    assert len(payload["contradictions"]) == 1
    assert len(payload["relationships_with_other_suspects"]) == 1
    assert len(payload["missing_information"]) >= 1

    # Verify explainable deterministic rubric score equals sum of factors clamped [0, 1]
    factor_names = {f["factor"] for f in henrik["confidence_factors"]}
    assert factor_names == {
        "source_reliability",
        "independent_corroboration",
        "evidence_relevance",
        "contradictions",
        "missing_information",
        "alternative_explanations",
    }
    raw_sum = 0.25 + sum(f["weight_contribution"] for f in henrik["confidence_factors"])
    assert abs(henrik["rubric_score"] - max(0.0, min(1.0, round(raw_sum, 3)))) < 0.01

    # 2. Nadia Lindholm: 2 duplicate copies of hearsay rumor collapsed -> independent_source_count == 1 -> INCONCLUSIVE!
    nadia = by_suspect["SUS-SE2"]
    assert nadia["independent_source_count"] == 1
    assert nadia["duplicate_sources_collapsed"] == 1
    assert nadia["assessment_status"] == "Inconclusive"
    assert nadia["confidence_tier"] == "Inconclusive"
    assert any("duplicate" in clue["reason"].lower() or "hearsay" in clue["reason"].lower() for clue in nadia["analysis_payload"]["misleading_clues"])

    # 3. Versioned assessment history retrievable via GET /{suspect_id}/assessments
    hist_res = client.get(
        "/api/cases/CASE-SUSEVAL/suspects/SUS-SE1/assessments",
        headers=user["headers"],
    )
    assert hist_res.status_code == 200
    assert len(hist_res.json()) == 1
    assert hist_res.json()[0]["assessment_version"] == 1
    assert hist_res.json()[0]["investigation_session_id"] == session_id
