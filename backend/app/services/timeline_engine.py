"""Chronological timeline normalization, uncertainty tracking, and conflict detection engine."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone, tzinfo
from email.utils import parsedate_to_datetime
from typing import Dict, List, Optional, Sequence, Tuple
from uuid import uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.enums import (
    EpistemicCategory,
    EventSupportRole,
    EventVerificationStatus,
    ProvenanceOrigin,
    TimestampCertainty,
)
from app.models.event import Event, EventClaimSupport
from app.models.evidence import EvidenceClaim, EvidenceDocument
from app.schemas.event import (
    EventRead,
    TimelineDateGroup,
    TimelineGroupedResponse,
    TimelineSummary,
    TimelineUnorderablePair,
)

# Common forensic timezone abbreviations mapped deterministically to fixed offsets
_TZ_OFFSETS: dict[str, timezone] = {
    "UTC": timezone.utc,
    "GMT": timezone.utc,
    "Z": timezone.utc,
    "EST": timezone(timedelta(hours=-5)),
    "EDT": timezone(timedelta(hours=-4)),
    "CST": timezone(timedelta(hours=-6)),
    "CDT": timezone(timedelta(hours=-5)),
    "MST": timezone(timedelta(hours=-7)),
    "MDT": timezone(timedelta(hours=-6)),
    "PST": timezone(timedelta(hours=-8)),
    "PDT": timezone(timedelta(hours=-7)),
    "IST": timezone(timedelta(hours=5, minutes=30)),
    "CET": timezone(timedelta(hours=1)),
    "CEST": timezone(timedelta(hours=2)),
}

_APPROX_RE = re.compile(
    r"\b(approx(?:\.|imately)?|around|about|circa|ca\.?|roughly|nearly|shortly\s+(?:before|after)|early|late|morning|afternoon|evening|night)\b|~",
    re.IGNORECASE,
)
_MISSING_VALUES = {"", "unknown", "undated", "missing", "n/a", "na", "none", "tbd", "unrecorded", "unspecified"}
_RANGE_RE = re.compile(
    r"^\s*(?:between\s+|from\s+)?(?P<start>.+?)\s*(?:\bto\b|\band\b|–|—|(?<!\d{4})(?<!\d{4}-\d{2})-)\s*(?P<end>.+?)(?:\s+(?P<tz>UTC|GMT|Z|EST|EDT|CST|CDT|MST|MDT|PST|PDT|IST|CET|CEST|[A-Za-z_]+/[A-Za-z_]+|[+-]\d{2}:?\d{2}))?\s*$",
    re.IGNORECASE,
)
_TRAILING_TZ_RE = re.compile(
    r"\s+(?P<tz>UTC|GMT|EST|EDT|CST|CDT|MST|MDT|PST|PDT|IST|CET|CEST|[A-Za-z_]+/[A-Za-z_]+)\s*$",
    re.IGNORECASE,
)
_DATE_ONLY_RE = re.compile(
    r"^(?:\d{4}-\d{2}-\d{2}|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\s+\d{1,2},?\s+\d{4})$",
    re.IGNORECASE,
)
_TIME_ONLY_RE = re.compile(
    r"^(?P<hh>\d{1,2}):(?P<mm>\d{2})(?::(?P<ss>\d{2}))?(?:\s*(?P<ampm>AM|PM))?(?:\s*(?P<tz>[A-Za-z_/+-]+))?$",
    re.IGNORECASE,
)

# Phrases to parse structured timestamps from free text (without inventing missing ones)
_DATETIME_PHRASE_RE = re.compile(
    r"(?:"
    r"\d{4}-\d{2}-\d{2}[T\s]\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:?\d{2}|\s+[A-Z]{2,5})?"
    r"|(?:between\s+)?\d{1,2}:\d{2}(?::\d{2})?(?:\s*(?:AM|PM))?\s*(?:to|and|–|—|-)\s*\d{1,2}:\d{2}(?::\d{2})?(?:\s*(?:AM|PM))?(?:\s+(?:UTC|GMT|EST|EDT|PST|PDT|IST))?"
    r"|(?:approx(?:\.|imately)?|around|about|~)\s*(?:\d{4}-\d{2}-\d{2}\s+)?\d{1,2}:\d{2}(?::\d{2})?(?:\s*(?:AM|PM))?(?:\s+(?:UTC|GMT|EST|EDT|PST|PDT|IST))?"
    r"|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\s+\d{1,2}(?:,\s*\d{4})?(?:[,\s]+(?:at\s+)?\d{1,2}:\d{2}(?::\d{2})?(?:\s*(?:AM|PM))?(?:\s+(?:UTC|GMT|EST|EDT|PST|PDT|IST))?)?"
    r"|\d{1,2}:\d{2}(?::\d{2})?(?:\s*(?:AM|PM))?(?:\s+(?:UTC|GMT|EST|EDT|PST|PDT|IST))?"
    r")",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class NormalizedTimestamp:
    """Normalized temporal representation that never fabricates absent date/time data."""

    occurred_at: Optional[datetime]
    occurred_end_at: Optional[datetime]
    original_timestamp_text: str
    timezone_name: Optional[str]
    date_label: str
    time_label: str
    timestamp_certainty: TimestampCertainty
    ordering_uncertain: bool
    ordering_note: str


def _resolve_tz(tz_raw: Optional[str]) -> Tuple[Optional[tzinfo], Optional[str]]:
    if not tz_raw or not tz_raw.strip():
        return None, None
    cleaned = tz_raw.strip()
    upper = cleaned.upper()
    if upper in _TZ_OFFSETS:
        return _TZ_OFFSETS[upper], upper
    if re.fullmatch(r"[+-]\d{2}:?\d{2}", cleaned):
        digits = cleaned.replace(":", "")
        sign = 1 if digits[0] == "+" else -1
        hours = int(digits[1:3])
        mins = int(digits[3:5])
        return timezone(sign * timedelta(hours=hours, minutes=mins)), cleaned
    try:
        return ZoneInfo(cleaned), cleaned
    except Exception:
        return None, None


def _parse_single_point(
    raw_text: str,
    *,
    default_date: Optional[datetime] = None,
    fallback_tz: Optional[tzinfo] = None,
    fallback_tz_name: Optional[str] = None,
) -> Tuple[Optional[datetime], Optional[str], bool]:
    """Parse a single timestamp expression, returning (utc_dt, tz_name, has_explicit_date)."""
    text = raw_text.strip()
    tz_label: Optional[str] = fallback_tz_name
    tz_obj: tzinfo = fallback_tz or timezone.utc

    # Extract trailing timezone token like EST / America/New_York / UTC
    tz_match = _TRAILING_TZ_RE.search(text)
    if tz_match:
        resolved_tz, resolved_name = _resolve_tz(tz_match.group("tz"))
        if resolved_tz is not None:
            tz_obj = resolved_tz
            tz_label = resolved_name
            text = text[: tz_match.start()].strip()

    # Check ISO-8601 first
    iso_candidate = text
    if iso_candidate.endswith("Z"):
        tz_label = tz_label or "UTC"
    try:
        dt = datetime.fromisoformat(iso_candidate)
        has_date = True
        if dt.tzinfo is not None:
            tz_label = tz_label or str(dt.tzinfo)
            return dt.astimezone(timezone.utc), tz_label, has_date
        return dt.replace(tzinfo=tz_obj).astimezone(timezone.utc), tz_label, has_date
    except ValueError:
        pass

    # RFC-2822 email date
    if any(w in text for w in ("+", "-", "GMT", "UTC")) and len(text) > 15:
        try:
            dt = parsedate_to_datetime(raw_text.strip())
            if dt is not None:
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=tz_obj)
                return dt.astimezone(timezone.utc), tz_label or str(dt.tzinfo), True
        except Exception:
            pass

    # Common date + time formats
    formats = [
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d %I:%M %p",
        "%Y-%m-%d %I:%M:%S %p",
        "%b %d, %Y %H:%M:%S",
        "%b %d, %Y %H:%M",
        "%b %d %Y %H:%M:%S",
        "%b %d %Y %H:%M",
        "%B %d, %Y %H:%M:%S",
        "%B %d, %Y %H:%M",
        "%b %d, %Y at %I:%M %p",
        "%b %d, %Y %I:%M %p",
        "%B %d, %Y at %I:%M %p",
        "%B %d, %Y %I:%M %p",
        "%m/%d/%Y %H:%M:%S",
        "%m/%d/%Y %H:%M",
        "%m/%d/%Y %I:%M %p",
    ]
    cleaned_commas = re.sub(r"\s+", " ", text).strip()
    for fmt in formats:
        try:
            dt = datetime.strptime(cleaned_commas, fmt)
            return dt.replace(tzinfo=tz_obj).astimezone(timezone.utc), tz_label, True
        except ValueError:
            continue

    # Date without year (only if default_date gives year) or time-only with default_date
    time_match = _TIME_ONLY_RE.match(cleaned_commas)
    if time_match and default_date is not None:
        hh = int(time_match.group("hh"))
        mm = int(time_match.group("mm"))
        ss = int(time_match.group("ss") or 0)
        ampm = (time_match.group("ampm") or "").upper()
        if ampm == "PM" and hh < 12:
            hh += 12
        elif ampm == "AM" and hh == 12:
            hh = 0
        if time_match.group("tz"):
            rtz, rname = _resolve_tz(time_match.group("tz"))
            if rtz is not None:
                tz_obj = rtz
                tz_label = rname
        combined = datetime(
            default_date.year,
            default_date.month,
            default_date.day,
            hh,
            mm,
            ss,
            tzinfo=tz_obj,
        )
        return combined.astimezone(timezone.utc), tz_label, False

    return None, tz_label, False


def _parse_date_only(raw_text: str) -> Optional[datetime]:
    cleaned = re.sub(r"\s+", " ", raw_text.strip())
    for fmt in ("%Y-%m-%d", "%b %d, %Y", "%B %d, %Y", "%b %d %Y", "%B %d %Y"):
        try:
            return datetime.strptime(cleaned, fmt)
        except ValueError:
            continue
    return None


def normalize_timestamp(
    raw_timestamp: Optional[str],
    *,
    default_date: Optional[datetime] = None,
    default_timezone: Optional[str] = None,
) -> NormalizedTimestamp:
    """Normalize any raw timestamp or range to UTC while strictly avoiding fabrication."""
    raw = (raw_timestamp or "").strip()
    if raw.lower() in _MISSING_VALUES:
        return NormalizedTimestamp(
            occurred_at=None,
            occurred_end_at=None,
            original_timestamp_text=raw,
            timezone_name=None,
            date_label="Date Unknown",
            time_label="Timestamp Missing",
            timestamp_certainty=TimestampCertainty.MISSING,
            ordering_uncertain=True,
            ordering_note="Original evidence contains no timestamp; chronological position cannot be asserted.",
        )

    fallback_tz, fallback_tz_name = _resolve_tz(default_timezone)
    is_approx = bool(_APPROX_RE.search(raw))
    stripped = _APPROX_RE.sub("", raw).strip(" ,.;:")

    # 1. Range expression: "between X and Y" or "01:10-01:45 UTC"
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}(?:[T\s].*)?", stripped):
        range_match = _RANGE_RE.match(stripped)
        if range_match:
            tz_hint = range_match.group("tz") or fallback_tz_name
            tz_obj, tz_name = _resolve_tz(tz_hint)
            start_dt, tz_s, _ = _parse_single_point(
                range_match.group("start"),
                default_date=default_date,
                fallback_tz=tz_obj or fallback_tz,
                fallback_tz_name=tz_name,
            )
            end_default = start_dt or default_date
            end_dt, tz_e, _ = _parse_single_point(
                range_match.group("end"),
                default_date=end_default,
                fallback_tz=tz_obj or fallback_tz,
                fallback_tz_name=tz_name or tz_s,
            )
            resolved_tz_name = tz_e or tz_s or tz_name
            if start_dt is not None:
                date_label = start_dt.strftime("%b %d, %Y")
                time_label = (
                    f"{start_dt.strftime('%H:%M')}–{end_dt.strftime('%H:%M')} UTC"
                    if end_dt is not None
                    else f"{start_dt.strftime('%H:%M')} UTC (range)"
                )
            else:
                date_label = default_date.strftime("%b %d, %Y") if default_date else "Date Unspecified"
                time_label = raw[:60]

            return NormalizedTimestamp(
                occurred_at=start_dt,
                occurred_end_at=end_dt,
                original_timestamp_text=raw,
                timezone_name=resolved_tz_name,
                date_label=date_label,
                time_label=time_label,
                timestamp_certainty=TimestampCertainty.APPROXIMATE,
                ordering_uncertain=True,
                ordering_note=f"Time window/range ('{raw}') cannot be ordered strictly against overlapping events.",
            )

    # 2. Explicit date only without clock time -> never fabricate midnight 00:00
    if _DATE_ONLY_RE.match(stripped):
        dt_only = _parse_date_only(stripped)
        if dt_only is not None:
            return NormalizedTimestamp(
                occurred_at=None,
                occurred_end_at=None,
                original_timestamp_text=raw,
                timezone_name=fallback_tz_name,
                date_label=dt_only.strftime("%b %d, %Y"),
                time_label="Time unknown",
                timestamp_certainty=TimestampCertainty.APPROXIMATE,
                ordering_uncertain=True,
                ordering_note="Date provided without clock time; time of day was not invented.",
            )

    # 3. Single timestamp (exact or approximate)
    parsed_dt, parsed_tz, has_explicit_date = _parse_single_point(
        stripped,
        default_date=default_date,
        fallback_tz=fallback_tz,
        fallback_tz_name=fallback_tz_name,
    )
    if parsed_dt is not None:
        date_lbl = parsed_dt.strftime("%b %d, %Y")
        time_lbl = parsed_dt.strftime("%H:%M:%S" if parsed_dt.second else "%H:%M") + " UTC"
        if is_approx:
            return NormalizedTimestamp(
                occurred_at=parsed_dt,
                occurred_end_at=None,
                original_timestamp_text=raw,
                timezone_name=parsed_tz or "UTC",
                date_label=date_lbl,
                time_label=f"~{time_lbl}",
                timestamp_certainty=TimestampCertainty.APPROXIMATE,
                ordering_uncertain=True,
                ordering_note=f"Approximate timestamp ('{raw}') carries uncertainty.",
            )
        return NormalizedTimestamp(
            occurred_at=parsed_dt,
            occurred_end_at=None,
            original_timestamp_text=raw,
            timezone_name=parsed_tz or "UTC",
            date_label=date_lbl,
            time_label=time_lbl,
            timestamp_certainty=TimestampCertainty.EXACT,
            ordering_uncertain=not has_explicit_date and default_date is None,
            ordering_note="",
        )

    # 4. Time-only WITHOUT any reliable date -> never invent a calendar date
    time_only = _TIME_ONLY_RE.match(stripped)
    if time_only:
        return NormalizedTimestamp(
            occurred_at=None,
            occurred_end_at=None,
            original_timestamp_text=raw,
            timezone_name=time_only.group("tz") or fallback_tz_name,
            date_label="Date Unknown",
            time_label=raw[:60],
            timestamp_certainty=TimestampCertainty.APPROXIMATE if is_approx else TimestampCertainty.MISSING,
            ordering_uncertain=True,
            ordering_note="Clock time given without calendar date; date not fabricated.",
        )

    # 5. Unparseable qualitative time expression ("early evening", "after the blackout")
    return NormalizedTimestamp(
        occurred_at=None,
        occurred_end_at=None,
        original_timestamp_text=raw,
        timezone_name=fallback_tz_name,
        date_label="Date Unknown",
        time_label=raw[:60],
        timestamp_certainty=TimestampCertainty.APPROXIMATE if is_approx else TimestampCertainty.MISSING,
        ordering_uncertain=True,
        ordering_note=f"Qualitative or unparsed timestamp ('{raw}'); chronological order is uncertain.",
    )


def extract_timestamp_phrase(text: str) -> Optional[str]:
    """Extract the most informative timestamp phrase present in claim text, if any."""
    match = _DATETIME_PHRASE_RE.search(text or "")
    return match.group(0).strip() if match else None


def _date_group_key(ev: Event) -> str:
    if ev.occurred_at is not None:
        return ev.occurred_at.astimezone(timezone.utc).strftime("%Y-%m-%d")
    label = (ev.date_label or "").strip()
    if not label or label.lower() in {"date unknown", "unknown", "date unspecified", "undated"}:
        return "UNDATED"
    parsed_d = _parse_date_only(label)
    if parsed_d is not None:
        return parsed_d.strftime("%Y-%m-%d")
    return label


def _events_conflict(a: Event, b: Event) -> Optional[str]:
    """Detect conflicting timestamps for same actor in different places or conflicting action times."""
    if a.id == b.id:
        return None
    if a.timestamp_certainty == TimestampCertainty.MISSING.value or b.timestamp_certainty == TimestampCertainty.MISSING.value:
        return None
    actor_a = (a.actor_name or "").strip().lower()
    actor_b = (b.actor_name or "").strip().lower()
    loc_a = (a.location_name or "").strip().lower()
    loc_b = (b.location_name or "").strip().lower()

    if (
        actor_a
        and actor_a not in {"unidentified", "unknown", ""}
        and actor_a == actor_b
        and a.occurred_at is not None
        and b.occurred_at is not None
        and loc_a
        and loc_b
        and loc_a not in {"unspecified", "unknown"}
        and loc_b not in {"unspecified", "unknown"}
        and loc_a != loc_b
    ):
        delta_minutes = abs((a.occurred_at - b.occurred_at).total_seconds()) / 60.0
        if delta_minutes <= 5.0:
            return (
                f"Same actor '{a.actor_name}' placed in '{a.location_name}' and "
                f"'{b.location_name}' within {delta_minutes:.1f} min."
            )

    # Same title/action description with divergent exact timestamps
    title_a = (a.title or "").strip().lower()
    title_b = (b.title or "").strip().lower()
    if (
        title_a
        and title_a == title_b
        and a.occurred_at is not None
        and b.occurred_at is not None
        and a.occurred_at != b.occurred_at
    ):
        return (
            f"Conflicting timestamps for '{a.title}': "
            f"'{a.original_timestamp_text or a.time_label}' vs '{b.original_timestamp_text or b.time_label}'."
        )
    return None


def _pair_ordering_uncertainty(a: Event, b: Event) -> Optional[str]:
    """Determine if two events in the same date group cannot be reliably ordered."""
    if a.timestamp_certainty == TimestampCertainty.CONFLICTING.value or b.timestamp_certainty == TimestampCertainty.CONFLICTING.value:
        return "Conflicting timestamp uncertainty prevents reliable relative ordering."

    if a.occurred_at is None or b.occurred_at is None:
        return "At least one event lacks a precise clock timestamp."

    # Approximate intervals or approximate points within +/-30 min
    a_start = a.occurred_at
    a_end = a.occurred_end_at or (
        a_start + timedelta(minutes=30)
        if a.timestamp_certainty == TimestampCertainty.APPROXIMATE.value
        else a_start
    )
    if a.occurred_end_at is None and a.timestamp_certainty == TimestampCertainty.APPROXIMATE.value:
        a_start = a_start - timedelta(minutes=30)

    b_start = b.occurred_at
    b_end = b.occurred_end_at or (
        b_start + timedelta(minutes=30)
        if b.timestamp_certainty == TimestampCertainty.APPROXIMATE.value
        else b_start
    )
    if b.occurred_end_at is None and b.timestamp_certainty == TimestampCertainty.APPROXIMATE.value:
        b_start = b_start - timedelta(minutes=30)

    is_either_approx = (
        a.timestamp_certainty == TimestampCertainty.APPROXIMATE.value
        or b.timestamp_certainty == TimestampCertainty.APPROXIMATE.value
        or a.occurred_end_at is not None
        or b.occurred_end_at is not None
    )
    if is_either_approx and (a_start <= b_end and b_start <= a_end):
        return (
            f"Overlapping time windows between '{a.title}' ({a.time_label}) and "
            f"'{b.title}' ({b.time_label}) cannot be reliably ordered."
        )
    if a.occurred_at == b.occurred_at and a.id != b.id:
        return f"Identical recorded timestamp ({a.time_label}); exact sequence is ambiguous."
    return None


def build_grouped_timeline_response(case_id: str, events: Sequence[Event]) -> TimelineGroupedResponse:
    """Group events by date, order reliably where possible, and expose ambiguous pairs."""
    buckets: Dict[str, List[Event]] = {}
    for ev in events:
        key = _date_group_key(ev)
        buckets.setdefault(key, []).append(ev)

    def _group_sort_key(item: Tuple[str, List[Event]]) -> Tuple[int, str]:
        k = item[0]
        if k == "UNDATED":
            return (2, "9999-99-99")
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", k):
            return (0, k)
        return (1, k)

    groups: List[TimelineDateGroup] = []
    exact_count = approx_count = missing_count = conflict_count = uncertain_count = 0

    for date_key, group_events in sorted(buckets.items(), key=_group_sort_key):
        # Order within date group: timestamped ascending, un-timestamped last preserving ID stability
        ordered = sorted(
            group_events,
            key=lambda e: (
                0 if e.occurred_at is not None else 1,
                e.occurred_at.astimezone(timezone.utc) if e.occurred_at is not None else datetime.max.replace(tzinfo=timezone.utc),
                e.time_label or "",
                e.id,
            ),
        )

        unorderable_pairs: List[TimelineUnorderablePair] = []
        ambiguous_map: Dict[str, List[str]] = {e.id: [] for e in ordered}

        for i in range(len(ordered)):
            for j in range(i + 1, len(ordered)):
                ea, eb = ordered[i], ordered[j]
                reason = _pair_ordering_uncertainty(ea, eb)
                if reason:
                    unorderable_pairs.append(
                        TimelineUnorderablePair(
                            event_a_id=ea.id,
                            event_b_id=eb.id,
                            reason=reason,
                        )
                    )
                    ambiguous_map[ea.id].append(eb.id)
                    ambiguous_map[eb.id].append(ea.id)

        serialized: List[EventRead] = []
        has_conflicts = False
        has_uncertainty = False

        for ev in ordered:
            cert = TimestampCertainty(ev.timestamp_certainty or TimestampCertainty.EXACT.value)
            if cert == TimestampCertainty.EXACT:
                exact_count += 1
            elif cert == TimestampCertainty.APPROXIMATE:
                approx_count += 1
            elif cert == TimestampCertainty.MISSING:
                missing_count += 1
            elif cert == TimestampCertainty.CONFLICTING:
                conflict_count += 1
                has_conflicts = True

            if ev.verification_status == EventVerificationStatus.CONFLICTING.value:
                has_conflicts = True

            ambiguous_ids = ambiguous_map.get(ev.id, [])
            is_uncertain = bool(ev.ordering_uncertain or ambiguous_ids or cert != TimestampCertainty.EXACT)
            if is_uncertain:
                uncertain_count += 1
                has_uncertainty = True

            read_obj = EventRead.model_validate(ev)
            read_obj.ambiguous_with_event_ids = ambiguous_ids
            read_obj.ordering_uncertain = is_uncertain
            serialized.append(read_obj)

        display_label = (
            "Undated / Missing Timestamp"
            if date_key == "UNDATED"
            else (ordered[0].date_label or date_key)
        )
        groups.append(
            TimelineDateGroup(
                date_key=date_key,
                date_label=display_label,
                is_undated=(date_key == "UNDATED"),
                has_conflicts=has_conflicts,
                has_uncertainty=has_uncertainty,
                events=serialized,
                unorderable_pairs=unorderable_pairs,
            )
        )

    return TimelineGroupedResponse(
        case_id=case_id,
        summary=TimelineSummary(
            total_events=len(events),
            exact_count=exact_count,
            approximate_count=approx_count,
            missing_count=missing_count,
            conflicting_count=conflict_count,
            uncertain_ordering_count=uncertain_count,
        ),
        groups=groups,
    )


def analyze_and_rebuild_case_timeline(db: Session, case_id: str) -> TimelineGroupedResponse:
    """Reconcile stored events and temporal claims into a normalized, conflict-checked timeline."""
    events = list(
        db.scalars(
            select(Event)
            .options(
                selectinload(Event.claim_supports)
                .selectinload(EventClaimSupport.claim)
                .selectinload(EvidenceClaim.evidence_document),
                selectinload(Event.primary_evidence),
            )
            .where(Event.case_id == case_id, Event.deleted_at.is_(None))
        ).all()
    )

    claims = list(
        db.scalars(
            select(EvidenceClaim)
            .options(selectinload(EvidenceClaim.evidence_document))
            .where(EvidenceClaim.case_id == case_id, EvidenceClaim.deleted_at.is_(None))
        ).all()
    )

    # Convert unlinked temporal claims into candidate Event entries without duplicating linked claims
    linked_claim_ids = {
        link.claim_id
        for ev in events
        for link in ev.claim_supports
    }

    for claim in claims:
        if claim.id in linked_claim_ids:
            continue
        ts_hint = None
        if isinstance(claim.claim_metadata, dict):
            ts_list = claim.claim_metadata.get("timestamps_mentioned") or []
            if ts_list:
                ts_hint = str(ts_list[0])
        if not ts_hint:
            ts_hint = extract_timestamp_phrase(claim.claim_text)
        # Only turn claims with explicit timeline/event nature or timestamp mention into events
        if ts_hint is None and claim.claim_type != "EVENT_CLAIM":
            continue

        default_date = claim.evidence_document.source_recorded_at if claim.evidence_document else None
        norm = normalize_timestamp(ts_hint, default_date=default_date)
        is_witness = claim.claim_type == "WITNESS_CLAIM"
        v_status = (
            EventVerificationStatus.UNKNOWN.value
            if norm.timestamp_certainty == TimestampCertainty.MISSING
            else EventVerificationStatus.APPROXIMATE.value
            if norm.timestamp_certainty == TimestampCertainty.APPROXIMATE
            else EventVerificationStatus.WITNESS.value
            if is_witness
            else EventVerificationStatus.WITNESS.value
            if claim.is_ai_generated
            else EventVerificationStatus.VERIFIED.value
        )

        new_ev = Event(
            id=f"EVT-{uuid4().hex[:6].upper()}",
            case_id=case_id,
            primary_evidence_id=claim.evidence_document_id,
            occurred_at=norm.occurred_at,
            occurred_end_at=norm.occurred_end_at,
            original_timestamp_text=norm.original_timestamp_text,
            timezone_name=norm.timezone_name,
            timestamp_certainty=norm.timestamp_certainty.value,
            date_label=norm.date_label,
            time_label=norm.time_label,
            title=claim.claim_text[:120],
            description=claim.claim_text,
            actor_name="Unidentified",
            people_involved=[],
            location_name="Unspecified",
            ordering_uncertain=norm.ordering_uncertain,
            ordering_note=norm.ordering_note,
            verification_status=v_status,
            epistemic_category=(
                EpistemicCategory.EXTRACTED_CLAIM.value
                if claim.is_ai_generated
                else claim.epistemic_category
            ),
            is_ai_generated=claim.is_ai_generated,
        )
        db.add(new_ev)
        db.flush()
        db.add(
            EventClaimSupport(
                event_id=new_ev.id,
                claim_id=claim.id,
                support_role=EventSupportRole.PRIMARY.value,
                confidence=claim.extraction_confidence,
            )
        )
        events.append(new_ev)

    # Detect timestamp conflicts across all active events
    for i in range(len(events)):
        ea = events[i]
        # Re-normalize existing event if certainty isn't already explicitly missing/conflicting
        if not ea.original_timestamp_text and ea.occurred_at is None and ea.date_label.lower() in {"date unknown", "unknown", ""}:
            ea.timestamp_certainty = TimestampCertainty.MISSING.value
            ea.ordering_uncertain = True
            if ea.verification_status == EventVerificationStatus.VERIFIED.value:
                ea.verification_status = EventVerificationStatus.UNKNOWN.value

        for j in range(i + 1, len(events)):
            eb = events[j]
            conflict_reason = _events_conflict(ea, eb)
            if conflict_reason:
                for target in (ea, eb):
                    target.timestamp_certainty = TimestampCertainty.CONFLICTING.value
                    target.verification_status = EventVerificationStatus.CONFLICTING.value
                    target.ordering_uncertain = True
                    target.ordering_note = conflict_reason

    db.commit()
    refreshed = list(
        db.scalars(
            select(Event)
            .options(
                selectinload(Event.claim_supports)
                .selectinload(EventClaimSupport.claim)
                .selectinload(EvidenceClaim.evidence_document),
                selectinload(Event.primary_evidence),
            )
            .where(Event.case_id == case_id, Event.deleted_at.is_(None))
        ).all()
    )
    return build_grouped_timeline_response(case_id, refreshed)
