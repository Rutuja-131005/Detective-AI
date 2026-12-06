from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.models.enums import EventSupportRole, EventVerificationStatus
from app.models.event import Event, EventClaimSupport
from app.models.evidence import EvidenceClaim, EvidenceDocument


def test_timeline_date_filtering_event_details_and_source_evidence(
    client: TestClient,
    db_session,
    register_and_login,
) -> None:
    user_a = register_and_login("tl_owner")
    user_b = register_and_login("tl_other")

    client.post(
        "/api/cases",
        headers=user_a["headers"],
        json={"id": "CASE-TL", "title": "Timeline Test Case"},
    )

    doc = EvidenceDocument(
        id="EV-TL1",
        case_id="CASE-TL",
        ingested_by_id=user_a["user"]["id"],
        file_name="Harbor_Log.csv",
        file_type="CSV",
        raw_content="22:28Z EXIT\n23:42Z ENTRY",
        raw_lines=["22:28Z EXIT", "23:42Z ENTRY"],
    )
    db_session.add(doc)
    db_session.flush()

    clm = EvidenceClaim(
        id="CLM-TL1",
        case_id="CASE-TL",
        evidence_document_id=doc.id,
        claim_text="Badge #118 entered at 23:42Z.",
        source_row=2,
        source_location_label="Row 2",
    )
    db_session.add(clm)
    db_session.flush()

    e1 = Event(
        id="EVT-1",
        case_id="CASE-TL",
        primary_evidence_id=doc.id,
        occurred_at=datetime(2026, 11, 25, 22, 28, 0, tzinfo=timezone.utc),
        date_label="Nov 25",
        time_label="22:28",
        title="Shift exit",
        actor_name="Tomas Lind",
        location_name="North Gate",
        verification_status=EventVerificationStatus.VERIFIED.value,
    )
    e2 = Event(
        id="EVT-2",
        case_id="CASE-TL",
        primary_evidence_id=doc.id,
        occurred_at=datetime(2026, 11, 26, 0, 5, 0, tzinfo=timezone.utc),
        date_label="Nov 26",
        time_label="00:05",
        title="Ferry boarding",
        actor_name="Tomas Lind",
        location_name="Pier 4",
        verification_status=EventVerificationStatus.CONFLICTING.value,
    )
    db_session.add_all([e1, e2])
    db_session.flush()
    db_session.add(
        EventClaimSupport(
            id="ECS-TL1",
            event_id=e1.id,
            claim_id=clm.id,
            support_role=EventSupportRole.PRIMARY.value,
        )
    )
    db_session.commit()

    # Full timeline
    all_res = client.get("/api/cases/CASE-TL/timeline", headers=user_a["headers"])
    assert all_res.status_code == 200
    assert all_res.json()["total"] == 2

    # Filter by UTC date range
    filtered_res = client.get(
        "/api/cases/CASE-TL/timeline/events?start_date=2026-11-26T00:00:00Z",
        headers=user_a["headers"],
    )
    assert filtered_res.status_code == 200
    assert filtered_res.json()["total"] == 1
    assert filtered_res.json()["items"][0]["id"] == "EVT-2"

    # Event details
    detail_res = client.get(
        "/api/cases/CASE-TL/timeline/events/EVT-1",
        headers=user_a["headers"],
    )
    assert detail_res.status_code == 200
    assert len(detail_res.json()["supporting_claims"]) == 1
    assert detail_res.json()["supporting_claims"][0]["claim"]["id"] == "CLM-TL1"

    # Event source evidence
    ev_res = client.get(
        "/api/cases/CASE-TL/timeline/events/EVT-1/evidence",
        headers=user_a["headers"],
    )
    assert ev_res.status_code == 200
    assert ev_res.json()["primary_evidence"]["id"] == "EV-TL1"
    assert len(ev_res.json()["supporting_evidence"]) == 1
    assert ev_res.json()["supporting_evidence"][0]["evidence_document"]["id"] == "EV-TL1"

    # Unauthorized user blocked
    assert (
        client.get("/api/cases/CASE-TL/timeline", headers=user_b["headers"]).status_code == 403
    )
