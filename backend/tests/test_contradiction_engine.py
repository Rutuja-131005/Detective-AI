"""Tests for the contradiction detection engine: false positives, genuine conflicts, hearsay, and semantic comparison."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.api.routes.contradictions import resolve_contradiction_comparator
from app.models.enums import ClaimType
from app.models.evidence import EvidenceClaim, EvidenceDocument
from app.models.suspect import Suspect
from app.services.contradiction_engine import SemanticConflictVerdict


class _MockSemanticComparator:
    model_name = "gemini-test-contradiction"

    def evaluate_pair(
        self,
        *,
        claim_a_text: str,
        claim_a_source: str,
        claim_a_type: str,
        claim_b_text: str,
        claim_b_source: str,
        claim_b_type: str,
        shared_context: str,
    ) -> SemanticConflictVerdict:
        combined = (claim_a_text + " " + claim_b_text).lower()
        if "receipt" in combined and "never bought" in combined:
            return SemanticConflictVerdict(
                is_contradiction=True,
                is_explainable=False,
                category="STATEMENT_VS_RECORDED_EVIDENCE",
                classification="Potential",
                severity="Medium",
                explanation="Merchant receipt shows purchase at 20:10 despite witness denying buying any item.",
                safeguard_note="Could be third-party card usage or mistaken date.",
                confidence=0.81,
            )
        return SemanticConflictVerdict(
            is_contradiction=False,
            is_explainable=True,
            explainability_reason="Compatible observations.",
            explanation="No contradiction.",
        )


def test_false_positives_suppressed_by_clock_drift_timezone_and_approx_windows(
    client: TestClient,
    db_session,
    register_and_login,
) -> None:
    user = register_and_login("ctr_fp_owner")
    client.post(
        "/api/cases",
        headers=user["headers"],
        json={"id": "CASE-FP", "title": "False Positive Safeguards Case"},
    )
    db_session.add(
        Suspect(id="SUS-FP1", case_id="CASE-FP", name="Julian Mercer", role="Archivist")
    )
    doc_log = EvidenceDocument(
        id="EV-FP1",
        case_id="CASE-FP",
        ingested_by_id=user["user"]["id"],
        file_name="Badge_Log.csv",
        file_type="CSV",
        source_category="Access Log",
    )
    doc_interview = EvidenceDocument(
        id="EV-FP2",
        case_id="CASE-FP",
        ingested_by_id=user["user"]["id"],
        file_name="Interview.txt",
        file_type="TXT",
        source_category="Witness Statement",
    )
    db_session.add_all([doc_log, doc_interview])
    db_session.flush()

    # 1. Timezone equivalence + minor 1.5m clock skew at SAME location ("Conservatory")
    # 2. Approximate range ("between 20:55 and 21:30 UTC") matching 21:08 UTC inside same location
    db_session.add_all([
        EvidenceClaim(
            id="CLM-FP1",
            case_id="CASE-FP",
            evidence_document_id="EV-FP1",
            claim_text="Badge reader logged Julian Mercer at Conservatory at 2026-11-28T22:14:00Z.",
            source_row=1,
            source_location_label="Row 1",
            claim_type=ClaimType.REPORTED_OBSERVATION.value,
        ),
        EvidenceClaim(
            id="CLM-FP2",
            case_id="CASE-FP",
            evidence_document_id="EV-FP2",
            claim_text="Julian Mercer stated he walked into Conservatory at 2026-11-28 17:15 EST.",
            source_paragraph=1,
            source_location_label="Para 1",
            claim_type=ClaimType.WITNESS_CLAIM.value,
        ),
        EvidenceClaim(
            id="CLM-FP3",
            case_id="CASE-FP",
            evidence_document_id="EV-FP2",
            claim_text="Julian Mercer stayed inside Conservatory from between 2026-11-28 21:00 and 22:30 UTC.",
            source_paragraph=2,
            source_location_label="Para 2",
            claim_type=ClaimType.WITNESS_CLAIM.value,
        ),
    ])
    db_session.commit()

    res = client.post(
        "/api/cases/CASE-FP/contradictions/detect?use_semantic=false",
        headers=user["headers"],
    )
    assert res.status_code == 200
    data = res.json()
    assert data["newly_flagged"] == 0
    assert data["suppressed_false_positives"] >= 1


def test_genuine_alibi_time_action_identity_hearsay_and_semantic_contradictions(
    client: TestClient,
    db_session,
    register_and_login,
) -> None:
    user = register_and_login("ctr_gen_owner")
    client.post(
        "/api/cases",
        headers=user["headers"],
        json={"id": "CASE-GEN", "title": "Blackwood & Harbor Cross-Check"},
    )
    db_session.add_all([
        Suspect(id="SUS-G1", case_id="CASE-GEN", name="Marcus Vance", role="CFO"),
        Suspect(id="SUS-G2", case_id="CASE-GEN", name="Henrik Solberg", role="Architect"),
    ])

    doc_csv = EvidenceDocument(
        id="EV-GEN1",
        case_id="CASE-GEN",
        ingested_by_id=user["user"]["id"],
        file_name="WineCellar_Badges.csv",
        file_type="CSV",
        source_category="Access Log",
    )
    doc_int = EvidenceDocument(
        id="EV-GEN2",
        case_id="CASE-GEN",
        ingested_by_id=user["user"]["id"],
        file_name="Vance_Alibi_Email.eml",
        file_type="EML",
        source_category="Email",
    )
    doc_rumor = EvidenceDocument(
        id="EV-GEN3",
        case_id="CASE-GEN",
        ingested_by_id=user["user"]["id"],
        file_name="Gossip_Notes.txt",
        file_type="TXT",
        source_category="Witness Statement",
    )
    db_session.add_all([doc_csv, doc_int, doc_rumor])
    db_session.flush()

    db_session.add_all([
        # Genuine ALIBI_CONTRADICTION: Vance at West Terrace 21:00-21:30 vs Wine Cellar #2 at 21:14
        EvidenceClaim(
            id="CLM-G1",
            case_id="CASE-GEN",
            evidence_document_id="EV-GEN2",
            claim_text="Marcus Vance insisted he never left West Terrace between 2026-11-28 21:00 and 21:30 UTC.",
            source_paragraph=1,
            source_location_label="Email Body Para 1",
            claim_type=ClaimType.WITNESS_CLAIM.value,
        ),
        EvidenceClaim(
            id="CLM-G2",
            case_id="CASE-GEN",
            evidence_document_id="EV-GEN1",
            claim_text="Keycard MC-04 assigned to Marcus Vance unlocked Wine Cellar #2 at 2026-11-28T21:14:08Z.",
            source_row=4,
            source_location_label="Row 4",
            claim_type=ClaimType.REPORTED_OBSERVATION.value,
        ),
        # Action contradiction: door untouched/sealed vs forced open
        EvidenceClaim(
            id="CLM-G3",
            case_id="CASE-GEN",
            evidence_document_id="EV-GEN1",
            claim_text="Security seal on Wine Cellar #2 remained untouched and locked throughout evening.",
            source_row=5,
            source_location_label="Row 5",
            claim_type=ClaimType.REPORTED_OBSERVATION.value,
        ),
        EvidenceClaim(
            id="CLM-G4",
            case_id="CASE-GEN",
            evidence_document_id="EV-GEN3",
            claim_text="Maintenance log reported Wine Cellar #2 door was ajar and forced.",
            source_line_start=2,
            source_line_end=2,
            source_location_label="Line 2",
            claim_type=ClaimType.REPORTED_OBSERVATION.value,
        ),
        # Hearsay / misleading claim vs recorded log: must remain Potential & flag hearsay!
        EvidenceClaim(
            id="CLM-G5",
            case_id="CASE-GEN",
            evidence_document_id="EV-GEN3",
            claim_text="A bartender allegedly heard from someone that Henrik Solberg was in Conservatory at 2026-11-29T01:12:00Z.",
            source_line_start=4,
            source_line_end=4,
            source_location_label="Line 4",
            claim_type=ClaimType.WITNESS_CLAIM.value,
        ),
        EvidenceClaim(
            id="CLM-G6",
            case_id="CASE-GEN",
            evidence_document_id="EV-GEN1",
            claim_text="Token HS-09 belonging to Henrik Solberg scanned at Vault Airlock at 2026-11-29T01:12:19Z.",
            source_row=8,
            source_location_label="Row 8",
            claim_type=ClaimType.REPORTED_OBSERVATION.value,
        ),
        # Subtle semantic contradiction (only detectable via comparator)
        EvidenceClaim(
            id="CLM-G7",
            case_id="CASE-GEN",
            evidence_document_id="EV-GEN2",
            claim_text="Marcus Vance stated he never bought champagne glasses.",
            source_paragraph=3,
            source_location_label="Email Body Para 3",
            claim_type=ClaimType.WITNESS_CLAIM.value,
        ),
        EvidenceClaim(
            id="CLM-G8",
            case_id="CASE-GEN",
            evidence_document_id="EV-GEN1",
            claim_text="Corporate receipt R-91 under Marcus Vance shows purchase of two crystal glasses.",
            source_row=10,
            source_location_label="Row 10",
            claim_type=ClaimType.REPORTED_OBSERVATION.value,
        ),
    ])
    db_session.commit()

    client.app.dependency_overrides[resolve_contradiction_comparator] = lambda: _MockSemanticComparator()

    res = client.post(
        "/api/cases/CASE-GEN/contradictions/detect?use_semantic=true",
        headers=user["headers"],
    )
    assert res.status_code == 200
    data = res.json()
    assert data["newly_flagged"] >= 4
    items = data["contradictions"]

    categories = {c["contradiction_type"] for c in items}
    assert "ALIBI_CONTRADICTION" in categories
    assert "ACTION_CONTRADICTION" in categories
    assert "STATEMENT_VS_RECORDED_EVIDENCE" in categories

    # Verify hearsay conflict is NOT elevated to Confirmed and warns about hearsay/guilt safeguard
    hearsay_items = [c for c in items if c.get("contradiction_metadata", {}).get("hearsay_involved")]
    assert len(hearsay_items) >= 1
    assert all(h["status"] == "Potential" for h in hearsay_items)
    assert any("hearsay" in h["resolution_note"].lower() for h in hearsay_items)

    # Verify source document citations & never asserts guilt
    for ctr in items:
        assert "guilty" not in ctr["explanation"].lower()
        assert len(ctr["contradiction_metadata"].get("source_documents", [])) == 2

    # Idempotency: second run creates zero duplicate contradictions
    res_again = client.post(
        "/api/cases/CASE-GEN/contradictions/detect?use_semantic=true",
        headers=user["headers"],
    )
    assert res_again.status_code == 200
    assert res_again.json()["newly_flagged"] == 0
    assert res_again.json()["already_recorded"] >= 4
