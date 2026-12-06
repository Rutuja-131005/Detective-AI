from fastapi.testclient import TestClient

from app.models.contradiction import Contradiction, ContradictionClaim
from app.models.enums import ContradictionClaimSide, ContradictionSeverity, ContradictionStatus
from app.models.evidence import EvidenceClaim, EvidenceDocument


def test_contradictions_list_details_verification_and_notes(
    client: TestClient,
    db_session,
    register_and_login,
) -> None:
    user_a = register_and_login("ctr_owner")
    user_b = register_and_login("ctr_other")

    client.post(
        "/api/cases",
        headers=user_a["headers"],
        json={"id": "CASE-CTR", "title": "Contradiction Review Case"},
    )

    doc = EvidenceDocument(
        id="EV-CTR1",
        case_id="CASE-CTR",
        ingested_by_id=user_a["user"]["id"],
        file_name="Records.csv",
        file_type="CSV",
    )
    db_session.add(doc)
    db_session.flush()

    c1 = EvidenceClaim(
        id="CLM-C1",
        case_id="CASE-CTR",
        evidence_document_id=doc.id,
        claim_text="Badge 409 scanned at North Archive at 21:08 UTC.",
        source_row=1,
        source_location_label="Row 1",
    )
    c2 = EvidenceClaim(
        id="CLM-C2",
        case_id="CASE-CTR",
        evidence_document_id=doc.id,
        claim_text="Julian Mercer stated he stayed in Conservatory 20:55-21:30 UTC.",
        source_page=2,
        source_location_label="Page 2",
    )
    db_session.add_all([c1, c2])
    db_session.flush()

    ctr = Contradiction(
        id="CTR-API-1",
        case_id="CASE-CTR",
        primary_claim_id=c1.id,
        conflicting_claim_id=c2.id,
        suspect_name="Julian Mercer",
        status=ContradictionStatus.POSSIBLE.value,
        severity=ContradictionSeverity.HIGH.value,
        contradiction_type="SPATIAL_TEMPORAL",
        explanation="Badge access timestamp overlaps Conservatory alibi window.",
    )
    db_session.add(ctr)
    db_session.flush()
    db_session.add_all(
        [
            ContradictionClaim(
                contradiction_id=ctr.id,
                claim_id=c1.id,
                claim_side=ContradictionClaimSide.CLAIM_A.value,
            ),
            ContradictionClaim(
                contradiction_id=ctr.id,
                claim_id=c2.id,
                claim_side=ContradictionClaimSide.CLAIM_B.value,
            ),
        ]
    )
    db_session.commit()

    # List & filter
    listed = client.get(
        "/api/cases/CASE-CTR/contradictions?status=Possible&severity=High",
        headers=user_a["headers"],
    )
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["id"] == "CTR-API-1"

    # Detail view includes both claims
    detail = client.get(
        "/api/cases/CASE-CTR/contradictions/CTR-API-1",
        headers=user_a["headers"],
    )
    assert detail.status_code == 200
    assert detail.json()["primary_claim"]["id"] == "CLM-C1"
    assert detail.json()["conflicting_claim"]["id"] == "CLM-C2"

    # Update verification status
    ver = client.patch(
        "/api/cases/CASE-CTR/contradictions/CTR-API-1/verification",
        headers=user_a["headers"],
        json={"status": "Confirmed", "mark_human_verified": True},
    )
    assert ver.status_code == 200
    assert ver.json()["status"] == "Confirmed"
    assert ver.json()["epistemic_category"] == "VERIFIED_OBSERVATION"
    assert ver.json()["reviewed_by_id"] == user_a["user"]["id"]

    # Add investigator notes
    note1 = client.post(
        "/api/cases/CASE-CTR/contradictions/CTR-API-1/notes",
        headers=user_a["headers"],
        json={"note": "Requested hallway camera sync.", "append": True},
    )
    assert note1.status_code == 200
    assert "Requested hallway camera sync." in note1.json()["resolution_note"]

    # Permission check
    assert (
        client.get("/api/cases/CASE-CTR/contradictions", headers=user_b["headers"]).status_code
        == 403
    )
