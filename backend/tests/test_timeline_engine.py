"""Automated tests for timeline normalization, timezones, approximate/missing/conflicting timestamps, and UI endpoints."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.models.enums import TimestampCertainty
from app.models.event import Event, EventClaimSupport
from app.models.evidence import EvidenceClaim, EvidenceDocument
from app.services.timeline_engine import normalize_timestamp


def test_timestamp_normalization_timezones_approximate_and_missing_never_invented() -> None:
    # 1. Exact UTC
    exact_utc = normalize_timestamp("2026-11-30T01:12:19Z")
    assert exact_utc.timestamp_certainty == TimestampCertainty.EXACT
    assert exact_utc.occurred_at == datetime(2026, 11, 30, 1, 12, 19, tzinfo=timezone.utc)
    assert exact_utc.original_timestamp_text == "2026-11-30T01:12:19Z"
    assert exact_utc.ordering_uncertain is False

    # 2. Timezone conversion (EST -05:00 -> UTC)
    est_ts = normalize_timestamp("2026-11-28 17:14 EST")
    assert est_ts.timestamp_certainty == TimestampCertainty.EXACT
    assert est_ts.timezone_name == "EST"
    assert est_ts.occurred_at == datetime(2026, 11, 28, 22, 14, 0, tzinfo=timezone.utc)
    assert est_ts.original_timestamp_text == "2026-11-28 17:14 EST"

    # 3. Approximate point timestamp
    approx_pt = normalize_timestamp("around Nov 28, 2026 21:15 UTC")
    assert approx_pt.timestamp_certainty == TimestampCertainty.APPROXIMATE
    assert approx_pt.occurred_at == datetime(2026, 11, 28, 21, 15, 0, tzinfo=timezone.utc)
    assert approx_pt.ordering_uncertain is True

    # 4. Approximate time range ("between ... and ...")
    range_ts = normalize_timestamp(
        "between 01:10 and 01:45 UTC",
        default_date=datetime(2026, 11, 30, tzinfo=timezone.utc),
    )
    assert range_ts.timestamp_certainty == TimestampCertainty.APPROXIMATE
    assert range_ts.occurred_at == datetime(2026, 11, 30, 1, 10, 0, tzinfo=timezone.utc)
    assert range_ts.occurred_end_at == datetime(2026, 11, 30, 1, 45, 0, tzinfo=timezone.utc)
    assert range_ts.ordering_uncertain is True

    # 5. Date-only NEVER invents a clock time (00:00)
    date_only = normalize_timestamp("2026-11-28")
    assert date_only.timestamp_certainty == TimestampCertainty.APPROXIMATE
    assert date_only.occurred_at is None
    assert date_only.time_label == "Time unknown"
    assert date_only.ordering_uncertain is True

    # 6. Time-only without calendar date NEVER invents a calendar date
    time_only_no_date = normalize_timestamp("21:15")
    assert time_only_no_date.occurred_at is None
    assert time_only_no_date.date_label == "Date Unknown"
    assert time_only_no_date.ordering_uncertain is True

    # 7. Missing timestamp NEVER invents a timestamp
    missing = normalize_timestamp(None)
    assert missing.timestamp_certainty == TimestampCertainty.MISSING
    assert missing.occurred_at is None
    assert missing.date_label == "Date Unknown"
    assert missing.time_label == "Timestamp Missing"
    assert missing.ordering_uncertain is True


def test_timeline_engine_rebuild_grouping_conflicts_and_unorderable_preservation(
    client: TestClient,
    db_session,
    register_and_login,
) -> None:
    user = register_and_login("tl_engine_user")
    client.post(
        "/api/cases",
        headers=user["headers"],
        json={"id": "CASE-TLE", "title": "Timeline Engine Edge Cases"},
    )

    doc_badge = EvidenceDocument(
        id="EV-TLE1",
        case_id="CASE-TLE",
        ingested_by_id=user["user"]["id"],
        file_name="Badge_Reader.csv",
        file_type="CSV",
        raw_content="2026-11-28T22:14:00Z,Julian Ward,Vault B",
        raw_lines=["2026-11-28T22:14:00Z,Julian Ward,Vault B"],
    )
    doc_witness = EvidenceDocument(
        id="EV-TLE2",
        case_id="CASE-TLE",
        ingested_by_id=user["user"]["id"],
        file_name="Witness_Memo.txt",
        file_type="TXT",
        raw_content="Julian Ward seen at East Exit at 22:15Z.\nGuard heard footsteps around 22:05Z.",
        raw_lines=["Julian Ward seen at East Exit at 22:15Z.", "Guard heard footsteps around 22:05Z."],
    )
    doc_undated = EvidenceDocument(
        id="EV-TLE3",
        case_id="CASE-TLE",
        ingested_by_id=user["user"]["id"],
        file_name="Undated_StickyNote.txt",
        file_type="TXT",
        raw_content="Door latch was taped open prior to audit.",
        raw_lines=["Door latch was taped open prior to audit."],
    )
    db_session.add_all([doc_badge, doc_witness, doc_undated])
    db_session.flush()

    clm1 = EvidenceClaim(
        id="CLM-TLE1",
        case_id="CASE-TLE",
        evidence_document_id="EV-TLE1",
        claim_text="Julian Ward swiped badge at Vault B at 22:14:00Z.",
        source_row=2,
        source_location_label="Row 2",
    )
    clm2 = EvidenceClaim(
        id="CLM-TLE2",
        case_id="CASE-TLE",
        evidence_document_id="EV-TLE2",
        claim_text="Julian Ward observed at East Exit at 22:15:00Z.",
        source_line_start=1,
        source_line_end=1,
        source_location_label="Line 1",
    )
    clm3 = EvidenceClaim(
        id="CLM-TLE3",
        case_id="CASE-TLE",
        evidence_document_id="EV-TLE2",
        claim_text="Approximate footsteps near corridor around 22:05 UTC.",
        source_line_start=2,
        source_line_end=2,
        source_location_label="Line 2",
    )
    clm4 = EvidenceClaim(
        id="CLM-TLE4",
        case_id="CASE-TLE",
        evidence_document_id="EV-TLE3",
        claim_text="Door latch taped open (no timestamp).",
        source_line_start=1,
        source_line_end=1,
        source_location_label="Line 1",
    )
    db_session.add_all([clm1, clm2, clm3, clm4])
    db_session.flush()

    # Normal / conflicting / approximate / missing events
    ev_normal = Event(
        id="EVT-CONF-A",
        case_id="CASE-TLE",
        primary_evidence_id="EV-TLE1",
        occurred_at=datetime(2026, 11, 28, 22, 14, 0, tzinfo=timezone.utc),
        original_timestamp_text="2026-11-28T22:14:00Z",
        timezone_name="UTC",
        timestamp_certainty=TimestampCertainty.EXACT.value,
        date_label="Nov 28, 2026",
        time_label="22:14 UTC",
        title="Vault B badge unlock",
        description="Ward keycard opened Vault B.",
        actor_name="Julian Ward",
        people_involved=["Julian Ward"],
        location_name="Vault B",
        verification_status="verified",
    )
    ev_conflict_b = Event(
        id="EVT-CONF-B",
        case_id="CASE-TLE",
        primary_evidence_id="EV-TLE2",
        occurred_at=datetime(2026, 11, 28, 22, 15, 0, tzinfo=timezone.utc),
        original_timestamp_text="2026-11-28 17:15 EST",
        timezone_name="EST",
        timestamp_certainty=TimestampCertainty.EXACT.value,
        date_label="Nov 28, 2026",
        time_label="22:15 UTC",
        title="Ward spotted at East Exit",
        description="Witness claimed Ward left East Exit 1 minute after Vault B entry.",
        actor_name="Julian Ward",
        people_involved=["Julian Ward", "Witness"],
        location_name="East Exit",
        verification_status="witness",
    )
    ev_approx = Event(
        id="EVT-APPROX",
        case_id="CASE-TLE",
        primary_evidence_id="EV-TLE2",
        occurred_at=datetime(2026, 11, 28, 22, 5, 0, tzinfo=timezone.utc),
        original_timestamp_text="around 22:05 UTC",
        timezone_name="UTC",
        timestamp_certainty=TimestampCertainty.APPROXIMATE.value,
        date_label="Nov 28, 2026",
        time_label="~22:05 UTC",
        title="Corridor footsteps heard",
        description="Guard heard footsteps around 22:05 UTC.",
        actor_name="Security Guard",
        people_involved=["Security Guard"],
        location_name="Main Corridor",
        ordering_uncertain=True,
        verification_status="approximate",
    )
    ev_early_exact = Event(
        id="EVT-EXACT-EARLY",
        case_id="CASE-TLE",
        primary_evidence_id="EV-TLE1",
        occurred_at=datetime(2026, 11, 28, 19, 0, 0, tzinfo=timezone.utc),
        original_timestamp_text="2026-11-28T19:00:00Z",
        timezone_name="UTC",
        timestamp_certainty=TimestampCertainty.EXACT.value,
        date_label="Nov 28, 2026",
        time_label="19:00 UTC",
        title="Evening shift handoff",
        description="Routine shift handoff logged.",
        actor_name="Clara Hayes",
        people_involved=["Clara Hayes"],
        location_name="Security Desk",
        verification_status="verified",
    )
    ev_missing = Event(
        id="EVT-MISSING",
        case_id="CASE-TLE",
        primary_evidence_id="EV-TLE3",
        occurred_at=None,
        original_timestamp_text="",
        timestamp_certainty=TimestampCertainty.MISSING.value,
        date_label="Date Unknown",
        time_label="Timestamp Missing",
        title="Latch taped open",
        description="Un-timestamped physical observation.",
        actor_name="Unidentified",
        people_involved=[],
        location_name="Vault B Door",
        ordering_uncertain=True,
        verification_status="unknown",
    )
    db_session.add_all([ev_normal, ev_conflict_b, ev_approx, ev_early_exact, ev_missing])
    db_session.flush()
    db_session.add_all([
        EventClaimSupport(event_id="EVT-CONF-A", claim_id="CLM-TLE1"),
        EventClaimSupport(event_id="EVT-CONF-B", claim_id="CLM-TLE2"),
        EventClaimSupport(event_id="EVT-APPROX", claim_id="CLM-TLE3"),
        EventClaimSupport(event_id="EVT-MISSING", claim_id="CLM-TLE4"),
    ])
    db_session.commit()

    # Trigger rebuild -> detects conflicting timestamps between EVT-CONF-A & EVT-CONF-B
    rebuild_res = client.post("/api/cases/CASE-TLE/timeline/rebuild", headers=user["headers"])
    assert rebuild_res.status_code == 200
    grouped = rebuild_res.json()

    summary = grouped["summary"]
    assert summary["total_events"] == 5
    assert summary["exact_count"] == 1
    assert summary["approximate_count"] == 1
    assert summary["missing_count"] == 1
    assert summary["conflicting_count"] == 2
    assert summary["uncertain_ordering_count"] >= 3

    # Verify grouping by date & undated group last
    assert len(grouped["groups"]) == 2
    nov28_group = grouped["groups"][0]
    undated_group = grouped["groups"][1]
    assert nov28_group["date_key"] == "2026-11-28"
    assert nov28_group["has_conflicts"] is True
    assert nov28_group["has_uncertainty"] is True
    assert len(nov28_group["unorderable_pairs"]) >= 1
    assert undated_group["is_undated"] is True
    assert undated_group["events"][0]["id"] == "EVT-MISSING"
    assert undated_group["events"][0]["occurred_at"] is None

    # Verify required fields + provenance on timeline events
    conf_a = next(e for e in nov28_group["events"] if e["id"] == "EVT-CONF-A")
    assert conf_a["verification_status"] == "conflicting"
    assert conf_a["timestamp_certainty"] == "conflicting"
    assert conf_a["people_involved"] == ["Julian Ward"]
    assert conf_a["evidence_ids"] == ["EV-TLE1"]
    assert conf_a["source_locations"] == ["Row 2"]
    assert conf_a["ordering_uncertain"] is True

    # GET /timeline/grouped also returns consistent structure
    get_grouped = client.get("/api/cases/CASE-TLE/timeline/grouped", headers=user["headers"])
    assert get_grouped.status_code == 200
    assert get_grouped.json()["summary"]["conflicting_count"] == 2
