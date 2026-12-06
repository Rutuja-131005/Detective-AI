"""Hybrid deterministic and semantic contradiction detection engine with forensic safeguards."""

from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Literal, Optional, Protocol, Sequence, Set, Tuple
from uuid import uuid4

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings
from app.models.audit import InvestigationAuditHistory
from app.models.contradiction import Contradiction, ContradictionClaim
from app.models.entity import ClaimEntityMention
from app.models.enums import (
    AuditSeverity,
    ClaimType,
    ContradictionCategory,
    ContradictionClaimSide,
    ContradictionSeverity,
    ContradictionStatus,
    EntityType,
    EpistemicCategory,
    TimestampCertainty,
)
from app.models.evidence import EvidenceClaim, EvidenceDocument
from app.models.suspect import Suspect
from app.services.embedding_service import _is_usable_api_key
from app.services.timeline_engine import extract_timestamp_phrase, normalize_timestamp

logger = logging.getLogger("ai_detective.contradiction_engine")

_ALIBI_CUE_RE = re.compile(
    r"\b(stayed|remained|never\s+left|alibi|was\s+at|did\s+not\s+leave|remained\s+inside)\b",
    re.IGNORECASE,
)
_HEARSAY_RE = re.compile(
    r"\b(heard\s+from|someone\s+told|rumor(?:ed)?|secondhand|allegedly\s+heard|gossip|overheard\s+that|told\s+me\s+that)\b",
    re.IGNORECASE,
)
_WITNESS_CUE_RE = re.compile(
    r"\b(stated|claimed|testified|recalled|witnessed|saw|reported\s+seeing|insisted|alleged)\b",
    re.IGNORECASE,
)
_RECORDED_SOURCE_RE = re.compile(
    r"(access|badge|log|telemetry|cctv|sensor|audit|biometric|system|assay)",
    re.IGNORECASE,
)
_TOKEN_RE = re.compile(r"\b(?:[A-Z]{2,4}-\d{2,4}|Badge\s*#?\d+|Token\s+[A-Z0-9-]+)\b", re.IGNORECASE)
_RANGE_WINDOW_RE = re.compile(
    r"(?:from\s+|between\s+)?(\d{4}-\d{2}-\d{2}[T\s])?(\d{1,2}:\d{2}(?::\d{2})?(?:\s*(?:AM|PM))?)\s*(?:to|and|–|—|-)\s*(\d{1,2}:\d{2}(?::\d{2})?(?:\s*(?:AM|PM))?)(?:\s*(UTC|GMT|EST|EDT|PST|PDT|IST))?",
    re.IGNORECASE,
)
_LOC_PHRASE_RE = re.compile(
    r"\b(?:at|in|inside|into|on|near|entered|unlocked|opened|exited|left|from|through|by)\s+(?:the\s+)?([A-Z][A-Za-z0-9#_-]+(?:\s+[A-Z0-9#][A-Za-z0-9#_-]*){0,2})",
)
_ROOM_ARTIFACT_RE = re.compile(
    r"\b([A-Z][A-Za-z0-9_-]+(?:\s+[A-Z0-9][A-Za-z0-9#_-]*){0,2}\s*(?:#\d+|Room|Vault|Cellar|Archive|Terrace|Conservatory|Airlock|Wing|Gate|Pier|Corridor|Hall|Lab|Observatory)(?:\s*#?\d+)?)\b"
)
_POLARITY_GROUPS = [
    ("door_state", {"locked", "sealed", "untouched", "secured", "closed"}, {"unlocked", "ajar", "opened", "forced", "tampered", "breached"}),
    ("presence_negation", {"absent", "never entered", "never visited", "not present", "nowhere near"}, {"entered", "swiped", "present inside", "logged entry", "accessed"}),
    ("power_state", {"blackout", "offline", "power off", "disabled", "no power"}, {"active session", "online", "transmitted", "powered on", "logged draft"}),
]


class SemanticConflictVerdict(BaseModel):
    """Pydantic-validated verdict returned by optional LLM semantic comparator."""

    is_contradiction: bool
    is_explainable: bool = False
    explainability_reason: str = Field(default="", max_length=1000)
    category: Literal[
        "TIME_CONTRADICTION",
        "LOCATION_CONTRADICTION",
        "PRESENCE_CONTRADICTION",
        "ACTION_CONTRADICTION",
        "IDENTITY_CONTRADICTION",
        "ALIBI_CONTRADICTION",
        "STATEMENT_VS_RECORDED_EVIDENCE",
        "CONFLICTING_WITNESS_ACCOUNTS",
    ] = "ACTION_CONTRADICTION"
    classification: Literal["Potential", "Confirmed", "Unresolved", "Explained"] = "Potential"
    severity: Literal["Low", "Medium", "High", "Critical"] = "Medium"
    explanation: str = Field(min_length=1, max_length=2000)
    safeguard_note: str = Field(
        default="Contradiction flags require investigator corroboration and do not establish guilt.",
        max_length=1000,
    )
    confidence: float = Field(default=0.7, ge=0.0, le=1.0)


class ContradictionSemanticComparatorInterface(Protocol):
    model_name: str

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
        """Compare two claims semantically for genuine vs explainable contradictions."""


_CONTRADICTION_SYSTEM_PROMPT = """You are a forensic contradiction analyst.
Strict investigative safeguards:
1. NEVER label a suspect guilty or assume an inconsistent statement is a lie.
2. Account for clock drift, timezone offsets, approximate times ("around", "between"), and faulty human memory.
3. Distinguish direct recorded/sensory observations from hearsay or witness recollections.
4. If the apparent discrepancy has a benign technical or temporal explanation (timezone conversion, clock skew, overlapping approximate range), set is_explainable=true and classification='Explained'.
"""


class GeminiContradictionComparator:
    """Google GenAI structured comparator for subtle cross-document conflicts."""

    def __init__(
        self,
        *,
        api_key: str,
        model_name: str = "gemini-2.5-flash",
        max_retries: int = 2,
        backoff_seconds: float = 0.25,
    ) -> None:
        self.api_key = api_key
        self.model_name = model_name
        self.max_retries = max_retries
        self.backoff_seconds = backoff_seconds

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
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=self.api_key)
        prompt = (
            f"Shared Subject/Context: {shared_context}\n\n"
            f"CLAIM A [{claim_a_type} | {claim_a_source}]: {claim_a_text}\n"
            f"CLAIM B [{claim_b_type} | {claim_b_source}]: {claim_b_text}\n\n"
            f"Determine whether these claims genuinely contradict, are explainable, or do not conflict."
        )

        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                res = client.models.generate_content(
                    model=self.model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=_CONTRADICTION_SYSTEM_PROMPT,
                        temperature=0.1,
                        response_mime_type="application/json",
                        response_schema=SemanticConflictVerdict,
                    ),
                )
                raw = (getattr(res, "text", None) or "").strip()
                if not raw:
                    raise ValueError("Empty semantic contradiction comparator output.")
                return SemanticConflictVerdict.model_validate(json.loads(raw))
            except (json.JSONDecodeError, ValidationError, ValueError) as exc:
                raise RuntimeError(f"Malformed semantic contradiction output: {exc}") from exc
            except Exception as exc:
                last_exc = exc
                logger.warning(
                    "Gemini contradiction comparator attempt %s/%s failed: %s",
                    attempt + 1,
                    self.max_retries + 1,
                    exc,
                )
                if attempt < self.max_retries:
                    time.sleep(self.backoff_seconds * (2**attempt))
        raise RuntimeError(f"Semantic comparator failed after retries: {last_exc}") from last_exc


def get_contradiction_comparator(
    settings: Settings,
) -> Optional[ContradictionSemanticComparatorInterface]:
    from app.services.local_ai_fallback import (
        LocalSemanticContradictionComparator,
        ResilientContradictionComparator,
    )

    if _is_usable_api_key(settings.gemini_api_key):
        primary = GeminiContradictionComparator(
            api_key=settings.gemini_api_key.strip(),  # type: ignore[union-attr]
            model_name=settings.gemini_model,
            max_retries=settings.llm_max_retries,
            backoff_seconds=settings.llm_retry_backoff_seconds,
        )
        return (
            ResilientContradictionComparator(
                primary=primary,
                api_key=settings.gemini_api_key.strip(),  # type: ignore[union-attr]
                provider_tag="gemini_ctr",
            )
            if settings.enable_local_ai_fallback
            else primary
        )
    if settings.enable_local_ai_fallback:
        return LocalSemanticContradictionComparator()
    return None


@dataclass
class _AnalyzedClaim:
    claim: EvidenceClaim
    doc_name: str
    is_recorded: bool
    is_witness: bool
    is_hearsay: bool
    is_alibi: bool
    actors: Set[str]
    suspect_name: str
    locations: Set[str]
    tokens: Set[str]
    time_start: Optional[datetime]
    time_end: Optional[datetime]
    is_approximate: bool
    raw_time_text: str
    timezone_name: Optional[str]


def _normalize_token(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip().lower())


def _extract_time_span(claim: EvidenceClaim) -> Tuple[Optional[datetime], Optional[datetime], bool, str, Optional[str]]:
    doc = claim.evidence_document
    default_date = doc.source_recorded_at if doc else None

    ts_hint: Optional[str] = None
    if isinstance(claim.claim_metadata, dict):
        ts_list = claim.claim_metadata.get("timestamps_mentioned") or []
        if ts_list:
            ts_hint = str(ts_list[0])
    if not ts_hint:
        # Check explicit range window first ("20:55-21:30 UTC")
        rng_m = _RANGE_WINDOW_RE.search(claim.claim_text or "")
        if rng_m:
            ts_hint = rng_m.group(0)
        else:
            ts_hint = extract_timestamp_phrase(claim.claim_text or "")

    if not ts_hint:
        return None, None, False, "", None

    norm = normalize_timestamp(ts_hint, default_date=default_date)
    start_dt = norm.occurred_at
    end_dt = norm.occurred_end_at or norm.occurred_at
    is_approx = norm.timestamp_certainty == TimestampCertainty.APPROXIMATE or norm.occurred_end_at is not None
    return start_dt, end_dt, is_approx, norm.original_timestamp_text, norm.timezone_name


def _analyze_claim(
    claim: EvidenceClaim,
    case_suspects: Sequence[Suspect],
    known_location_names: Set[str],
) -> _AnalyzedClaim:
    doc = claim.evidence_document
    doc_name = doc.file_name if doc else ""
    text = claim.claim_text or ""
    low = text.lower()

    is_hearsay = bool(_HEARSAY_RE.search(text))
    is_alibi = bool(_ALIBI_CUE_RE.search(text))
    is_witness = (
        claim.claim_type == ClaimType.WITNESS_CLAIM.value
        or bool(_WITNESS_CUE_RE.search(text))
        or is_hearsay
        or is_alibi
    )
    source_cat = (doc.source_category if doc else "") + " " + (doc.file_type if doc else "")
    is_recorded = (
        (not is_witness and not is_hearsay)
        and (
            bool(_RECORDED_SOURCE_RE.search(source_cat))
            or (doc is not None and doc.file_type in {"CSV", "JSON"})
            or claim.claim_type == ClaimType.REPORTED_OBSERVATION.value
        )
    )

    actors: Set[str] = set()
    locations: Set[str] = set()
    suspect_label = "Unidentified"

    for mention in claim.entity_mentions:
        if mention.entity is None:
            continue
        ename = _normalize_token(mention.entity.canonical_name)
        if mention.entity.entity_type == EntityType.PERSON.value:
            actors.add(ename)
        elif mention.entity.entity_type == EntityType.LOCATION.value:
            locations.add(ename)

    for s in case_suspects:
        snorm = _normalize_token(s.name)
        last_name = snorm.split()[-1] if snorm else ""
        if snorm and (snorm in low or (len(last_name) >= 4 and re.search(rf"\b{re.escape(last_name)}\b", low))):
            actors.add(snorm)
            suspect_label = s.name

    # Also inherit suspect name from document if document is explicitly tagged to one suspect and no other person found
    if not actors and doc and doc.suspect and doc.suspect.lower() != "unidentified":
        actors.add(_normalize_token(doc.suspect))
        suspect_label = doc.suspect

    if suspect_label == "Unidentified" and actors:
        first_actor = next(iter(actors))
        suspect_label = first_actor.title()

    for kloc in known_location_names:
        if kloc and re.search(rf"\b{re.escape(kloc)}\b", low):
            locations.add(kloc)

    for loc_m in _LOC_PHRASE_RE.finditer(text):
        cand = _normalize_token(loc_m.group(1))
        if cand and cand not in actors and len(cand) >= 3:
            locations.add(cand)

    for room_m in _ROOM_ARTIFACT_RE.finditer(text):
        cand = _normalize_token(room_m.group(1))
        if cand and cand not in actors and len(cand) >= 3:
            locations.add(cand)

    tokens = {_normalize_token(t) for t in _TOKEN_RE.findall(text)}
    t_start, t_end, is_approx, raw_ts, tz_name = _extract_time_span(claim)

    return _AnalyzedClaim(
        claim=claim,
        doc_name=doc_name,
        is_recorded=is_recorded,
        is_witness=is_witness,
        is_hearsay=is_hearsay,
        is_alibi=is_alibi,
        actors=actors,
        suspect_name=suspect_label,
        locations=locations,
        tokens=tokens,
        time_start=t_start,
        time_end=t_end,
        is_approximate=is_approx,
        raw_time_text=raw_ts,
        timezone_name=tz_name,
    )


def _time_windows_overlap_or_close(
    a: _AnalyzedClaim,
    b: _AnalyzedClaim,
    *,
    travel_threshold_minutes: float = 5.0,
) -> Tuple[bool, float]:
    """Return (incompatible_overlap, min_gap_minutes) between two time intervals."""
    if a.time_start is None or b.time_start is None:
        return False, float("inf")
    a_s, a_e = a.time_start, a.time_end or a.time_start
    b_s, b_e = b.time_start, b.time_end or b.time_start
    if a_s <= b_e and b_s <= a_e:
        return True, 0.0
    gap = min(abs((a_s - b_e).total_seconds()), abs((b_s - a_e).total_seconds())) / 60.0
    return gap <= travel_threshold_minutes, gap


def _detect_deterministic_conflict(
    a: _AnalyzedClaim,
    b: _AnalyzedClaim,
    *,
    clock_drift_minutes: float = 3.0,
) -> Tuple[Optional[Dict[str, Any]], bool]:
    """Apply deterministic forensic rules and safeguards.

    Returns (conflict_payload_or_None, suppressed_false_positive_bool).
    """
    shared_actors = a.actors & b.actors
    shared_locs = a.locations & b.locations
    shared_tokens = a.tokens & b.tokens

    hearsay_involved = a.is_hearsay or b.is_hearsay
    overlap, gap_min = _time_windows_overlap_or_close(a, b, travel_threshold_minutes=5.0)

    # Safeguard 1: Check same/incompatible locations for same actor
    distinct_locs = bool(a.locations and b.locations and not shared_locs)
    same_document = a.claim.evidence_document_id == b.claim.evidence_document_id
    if shared_actors:
        # Safeguard 1a: If same location AND time difference is within clock drift or approximate window -> NOT a contradiction
        if shared_locs and (overlap or gap_min <= clock_drift_minutes):
            if a.is_approximate or b.is_approximate or gap_min <= clock_drift_minutes:
                return None, True  # Explainable overlap / clock drift false positive suppressed

        # Safeguard 1b-doc: Sequential non-overlapping movement inside a single document (e.g. 19:22 -> 19:27)
        if (
            same_document
            and distinct_locs
            and not (a.is_alibi or b.is_alibi)
            and gap_min > 0.0
            and a.time_start is not None
            and b.time_start is not None
        ):
            return None, True

        # Rule 1b: Same actor & same location & same action verb, but exact timestamps differ beyond clock drift -> TIME_CONTRADICTION
        if (
            shared_locs
            and a.time_start is not None
            and b.time_start is not None
            and not a.is_approximate
            and not b.is_approximate
            and gap_min > clock_drift_minutes
        ):
            action_words_a = set(re.findall(r"\b(?:entered|unlocked|opened|locked|exited|left|signed|override|accessed|arrived|departed)\b", a.claim.claim_text.lower()))
            action_words_b = set(re.findall(r"\b(?:entered|unlocked|opened|locked|exited|left|signed|override|accessed|arrived|departed)\b", b.claim.claim_text.lower()))
            if action_words_a & action_words_b:
                suspect_name = (
                    a.suspect_name if a.suspect_name != "Unidentified" else b.suspect_name
                )
                shared_act = ", ".join(sorted(action_words_a & action_words_b))
                return {
                    "category": ContradictionCategory.TIME_CONTRADICTION.value,
                    "classification": (
                        ContradictionStatus.POTENTIAL.value
                        if hearsay_involved or a.is_witness or b.is_witness
                        else ContradictionStatus.CONFIRMED.value
                    ),
                    "severity": ContradictionSeverity.MEDIUM.value,
                    "suspect_name": suspect_name,
                    "explanation": (
                        f"Conflicting timestamps for '{shared_act}' involving {suspect_name} at "
                        f"{', '.join(sorted(shared_locs))}: '{a.raw_time_text}' vs '{b.raw_time_text}' "
                        f"({gap_min:.1f} min apart, exceeding {clock_drift_minutes:.0f} min clock-drift tolerance)."
                    ),
                    "safeguard_note": "Investigate clock synchronization or distinct repeated visits before concluding inaccuracy.",
                    "hearsay_involved": hearsay_involved,
                    "is_explainable": False,
                    "explainability_reason": "",
                    "detection_method": "deterministic",
                    "confidence": 0.78 if not hearsay_involved else 0.58,
                }, False

        # Rule 1c: Incompatible locations in overlapping / impossible transition window
        if distinct_locs and a.time_start is not None and b.time_start is not None:
            if not overlap:
                if (a.is_approximate or b.is_approximate) and gap_min <= 30.0:
                    return None, True
            else:
                loc_a = ", ".join(sorted(a.locations))
                loc_b = ", ".join(sorted(b.locations))

                # Determine most accurate category from taxonomy
                if a.is_alibi or b.is_alibi:
                    category = ContradictionCategory.ALIBI_CONTRADICTION.value
                elif (a.is_witness and b.is_recorded) or (b.is_witness and a.is_recorded):
                    category = ContradictionCategory.STATEMENT_VS_RECORDED_EVIDENCE.value
                elif a.is_witness and b.is_witness:
                    category = ContradictionCategory.CONFLICTING_WITNESS_ACCOUNTS.value
                else:
                    category = ContradictionCategory.PRESENCE_CONTRADICTION.value

                if hearsay_involved:
                    classification = ContradictionStatus.POTENTIAL.value
                    severity = ContradictionSeverity.LOW.value
                    safeguard_note = (
                        "Hearsay/secondhand statement involved; flagged strictly as Potential "
                        "and cannot be treated as verified fact or proof of guilt."
                    )
                elif a.is_recorded and b.is_recorded:
                    classification = ContradictionStatus.CONFIRMED.value
                    severity = ContradictionSeverity.HIGH.value
                    safeguard_note = (
                        "Two physical/electronic records disagree; check for badge lending, "
                        "sensor spoofing, or unsynchronized clocks before drawing conclusions."
                    )
                else:
                    classification = ContradictionStatus.POTENTIAL.value
                    severity = ContradictionSeverity.HIGH.value
                    safeguard_note = (
                        "Statement conflicts with another record/account; investigator review required. "
                        "Discrepancies may arise from memory error, clock offset, or token misuse rather than deception."
                    )

                suspect_name = (
                    a.suspect_name if a.suspect_name != "Unidentified" else b.suspect_name
                )
                explanation = (
                    f"{suspect_name} is placed in incompatible locations ('{loc_a}' vs '{loc_b}') "
                    f"during overlapping time window ({a.raw_time_text or 'N/A'} vs {b.raw_time_text or 'N/A'}). "
                    f"Sources: [{a.doc_name}: {a.claim.source_location_label}] vs [{b.doc_name}: {b.claim.source_location_label}]."
                )
                return {
                    "category": category,
                    "classification": classification,
                    "severity": severity,
                    "suspect_name": suspect_name,
                    "explanation": explanation,
                    "safeguard_note": safeguard_note,
                    "hearsay_involved": hearsay_involved,
                    "is_explainable": False,
                    "explainability_reason": "",
                    "detection_method": "deterministic",
                    "confidence": 0.62 if hearsay_involved else 0.88,
                }, False

    # Rule 2: Action polarity contradiction on shared location / actor / object
    if shared_locs or shared_actors or shared_tokens:
        low_a = a.claim.claim_text.lower()
        low_b = b.claim.claim_text.lower()
        for group_name, pos_words, neg_words in _POLARITY_GROUPS:
            a_pos = any(w in low_a for w in pos_words)
            a_neg = any(w in low_a for w in neg_words)
            b_pos = any(w in low_b for w in pos_words)
            b_neg = any(w in low_b for w in neg_words)
            if (a_pos and b_neg) or (b_pos and a_neg):
                # Time proximity if both have exact timestamps far apart (> 12h) may reflect change over time -> explainable
                if a.time_start and b.time_start and abs((a.time_start - b.time_start).total_seconds()) > 12 * 3600:
                    return None, True

                suspect_name = (
                    a.suspect_name if a.suspect_name != "Unidentified" else b.suspect_name
                )
                category = (
                    ContradictionCategory.STATEMENT_VS_RECORDED_EVIDENCE.value
                    if ((a.is_witness and b.is_recorded) or (b.is_witness and a.is_recorded))
                    else ContradictionCategory.ACTION_CONTRADICTION.value
                )
                classification = (
                    ContradictionStatus.POTENTIAL.value
                    if hearsay_involved or a.is_witness or b.is_witness
                    else ContradictionStatus.UNRESOLVED.value
                )
                explanation = (
                    f"Mutually incompatible {group_name.replace('_', ' ')} assertions involving shared subject/location: "
                    f"'{a.claim.claim_text[:100]}' vs '{b.claim.claim_text[:100]}'."
                )
                return {
                    "category": category,
                    "classification": classification,
                    "severity": ContradictionSeverity.MEDIUM.value if hearsay_involved else ContradictionSeverity.HIGH.value,
                    "suspect_name": suspect_name,
                    "explanation": explanation,
                    "safeguard_note": "Verify physical timing and state transitions; does not establish intent or guilt.",
                    "hearsay_involved": hearsay_involved,
                    "is_explainable": False,
                    "explainability_reason": "",
                    "detection_method": "deterministic",
                    "confidence": 0.80 if not hearsay_involved else 0.55,
                }, False

    # Rule 3: Identity contradiction on shared physical token/badge assigned to different people
    # Restrict strictly to credential/badge/access context so two witnesses discussing the same asset ID are not flagged
    credential_context = any(
        w in (a.claim.claim_text.lower() + " " + b.claim.claim_text.lower())
        for w in ("badge", "card", "credential", "login", "minted", "issued", "granted", "holder", "used", "took", "signed")
    )
    if shared_tokens and credential_context and a.actors and b.actors and not (a.actors & b.actors):
        tok_label = ", ".join(sorted(shared_tokens)).upper()
        actor_a = ", ".join(sorted(a.actors)).title()
        actor_b = ", ".join(sorted(b.actors)).title()
        return {
            "category": ContradictionCategory.IDENTITY_CONTRADICTION.value,
            "classification": ContradictionStatus.POTENTIAL.value,
            "severity": ContradictionSeverity.HIGH.value,
            "suspect_name": a.suspect_name if a.suspect_name != "Unidentified" else b.suspect_name,
            "explanation": (
                f"Credential/object '{tok_label}' is attributed to conflicting individuals "
                f"('{actor_a}' vs '{actor_b}'). Evaluate shared/cloned credential possibility."
            ),
            "safeguard_note": "Token attribution mismatch may indicate borrowed, misplaced, or cloned credential.",
            "hearsay_involved": hearsay_involved,
            "is_explainable": False,
            "explainability_reason": "",
            "detection_method": "deterministic",
            "confidence": 0.78,
        }, False

    return None, False


def _gather_related_claims(
    analyzed_list: Sequence[_AnalyzedClaim],
    a: _AnalyzedClaim,
    b: _AnalyzedClaim,
) -> Tuple[List[Dict[str, Any]], List[str]]:
    shared_actors = a.actors & b.actors
    shared_locs = a.locations & b.locations
    extra_evidence: List[Dict[str, Any]] = []
    extra_claim_ids: List[str] = []

    for item in analyzed_list:
        if item.claim.id in {a.claim.id, b.claim.id}:
            continue
        if (item.actors & shared_actors) or (item.locations & shared_locs):
            extra_claim_ids.append(item.claim.id)
            extra_evidence.append(
                {
                    "claim_id": item.claim.id,
                    "evidence_id": item.claim.evidence_document_id,
                    "file_name": item.doc_name,
                    "source_location": item.claim.source_location_label,
                    "excerpt": item.claim.claim_text[:240],
                }
            )
            if len(extra_claim_ids) >= 4:
                break
    return extra_evidence, extra_claim_ids


def detect_case_contradictions(
    db: Session,
    *,
    case_id: str,
    settings: Settings,
    actor_user_id: Optional[str] = None,
    use_semantic: bool = True,
    comparator: Optional[ContradictionSemanticComparatorInterface] = None,
    clock_drift_minutes: float = 3.0,
) -> Dict[str, Any]:
    """Run hybrid contradiction detection across all active claims of a case."""
    claims = list(
        db.scalars(
            select(EvidenceClaim)
            .options(
                selectinload(EvidenceClaim.evidence_document),
                selectinload(EvidenceClaim.entity_mentions).selectinload(ClaimEntityMention.entity),
            )
            .where(EvidenceClaim.case_id == case_id, EvidenceClaim.deleted_at.is_(None))
            .order_by(EvidenceClaim.created_at.asc())
        ).all()
    )
    suspects = list(
        db.scalars(
            select(Suspect).where(Suspect.case_id == case_id, Suspect.deleted_at.is_(None))
        ).all()
    )
    existing = list(
        db.scalars(
            select(Contradiction).where(
                Contradiction.case_id == case_id,
                Contradiction.deleted_at.is_(None),
            )
        ).all()
    )

    existing_pairs = {
        frozenset((ctr.primary_claim_id, ctr.conflicting_claim_id)): ctr
        for ctr in existing
    }

    known_locs: Set[str] = set()
    for c in claims:
        if c.evidence_document and c.evidence_document.location and c.evidence_document.location.lower() != "unspecified":
            known_locs.add(_normalize_token(c.evidence_document.location))
        for m in c.entity_mentions:
            if m.entity and m.entity.entity_type == EntityType.LOCATION.value:
                known_locs.add(_normalize_token(m.entity.canonical_name))

    analyzed = [_analyze_claim(c, suspects, known_locs) for c in claims]
    active_comparator = comparator if comparator is not None else (get_contradiction_comparator(settings) if use_semantic else None)

    newly_created: List[Contradiction] = []
    already_recorded = 0
    explained_count = 0
    suppressed_false_positives = 0
    semantic_checks = 0
    semantic_candidates: List[Tuple[Tuple[int, int, int], _AnalyzedClaim, _AnalyzedClaim]] = []
    ready_payloads: List[Tuple[_AnalyzedClaim, _AnalyzedClaim, Dict[str, Any]]] = []

    for i in range(len(analyzed)):
        for j in range(i + 1, len(analyzed)):
            a, b = analyzed[i], analyzed[j]
            pair_key = frozenset((a.claim.id, b.claim.id))
            if pair_key in existing_pairs:
                already_recorded += 1
                continue

            # Skip pairs that have no shared entity, suspect, location, or token
            shared_subject = bool((a.actors & b.actors) or (a.locations & b.locations) or (a.tokens & b.tokens))
            if not shared_subject:
                continue

            det_payload, suppressed = _detect_deterministic_conflict(
                a, b, clock_drift_minutes=clock_drift_minutes
            )
            if suppressed:
                suppressed_false_positives += 1
                continue

            if det_payload is not None:
                ready_payloads.append((a, b, det_payload))
                continue

            same_doc = a.claim.evidence_document_id == b.claim.evidence_document_id
            suspect_involved = a.suspect_name != "Unidentified" or b.suspect_name != "Unidentified"
            cross_type = a.is_witness != b.is_witness
            has_post_report = bool(
                (a.claim.evidence_document and a.claim.evidence_document.is_post_report_evidence)
                or (b.claim.evidence_document and b.claim.evidence_document.is_post_report_evidence)
            )
            worth_semantic_check = (
                not same_doc
                and suspect_involved
                and (cross_type or a.is_alibi or b.is_alibi or has_post_report)
            )
            if active_comparator is not None and worth_semantic_check:
                priority = (
                    0 if has_post_report else 1,
                    0 if (a.is_alibi or b.is_alibi) else 1,
                    0 if cross_type else 1,
                )
                semantic_candidates.append((priority, a, b))

    semantic_candidates.sort(key=lambda item: item[0])
    for _prio, a, b in semantic_candidates[:60]:
        semantic_checks += 1
        try:
            shared_ctx = ", ".join(sorted((a.actors & b.actors) | (a.locations & b.locations) | (a.tokens & b.tokens)))
            verdict = active_comparator.evaluate_pair(  # type: ignore[union-attr]
                claim_a_text=a.claim.claim_text,
                claim_a_source=f"{a.doc_name} ({a.claim.source_location_label})",
                claim_a_type=a.claim.claim_type,
                claim_b_text=b.claim.claim_text,
                claim_b_source=f"{b.doc_name} ({b.claim.source_location_label})",
                claim_b_type=b.claim.claim_type,
                shared_context=shared_ctx,
            )
            if not verdict.is_contradiction:
                continue
            if verdict.is_explainable or verdict.classification == ContradictionStatus.EXPLAINED.value:
                explained_count += 1
            preferred_suspect = (
                a.suspect_name
                if (a.is_alibi or a.is_witness) and a.suspect_name != "Unidentified"
                else (
                    b.suspect_name
                    if (b.is_alibi or b.is_witness) and b.suspect_name != "Unidentified"
                    else (a.suspect_name if a.suspect_name != "Unidentified" else b.suspect_name)
                )
            )
            ready_payloads.append(
                (
                    a,
                    b,
                    {
                        "category": verdict.category,
                        "classification": verdict.classification,
                        "severity": verdict.severity,
                        "suspect_name": preferred_suspect,
                        "explanation": verdict.explanation,
                        "safeguard_note": verdict.safeguard_note,
                        "hearsay_involved": a.is_hearsay or b.is_hearsay,
                        "is_explainable": verdict.is_explainable,
                        "explainability_reason": verdict.explainability_reason,
                        "detection_method": "semantic_llm",
                        "confidence": verdict.confidence,
                    },
                )
            )
        except Exception as exc:
            logger.warning("Semantic comparator skipped pair (%s, %s): %s", a.claim.id, b.claim.id, exc)
            continue

    for a, b, payload in ready_payloads:

            if payload["classification"] == ContradictionStatus.EXPLAINED.value:
                explained_count += 1

            extra_evidence, extra_claim_ids = _gather_related_claims(analyzed, a, b)
            matched_suspect = next(
                (s for s in suspects if _normalize_token(s.name) == _normalize_token(payload["suspect_name"])),
                None,
            )

            ctr = Contradiction(
                id=f"CTR-{uuid4().hex[:6].upper()}",
                case_id=case_id,
                suspect_id=matched_suspect.id if matched_suspect else None,
                primary_claim_id=a.claim.id,
                conflicting_claim_id=b.claim.id,
                suspect_name=payload["suspect_name"],
                status=payload["classification"],
                severity=payload["severity"],
                contradiction_type=payload["category"],
                explanation=payload["explanation"],
                resolution_note=payload["safeguard_note"],
                contradiction_metadata={
                    "detection_method": payload["detection_method"],
                    "confidence": payload["confidence"],
                    "is_explainable": payload["is_explainable"],
                    "explainability_reason": payload["explainability_reason"],
                    "hearsay_involved": payload["hearsay_involved"],
                    "safeguard_note": payload["safeguard_note"],
                    "source_documents": [
                        {
                            "side": "CLAIM_A",
                            "evidence_id": a.claim.evidence_document_id,
                            "file_name": a.doc_name,
                            "source_location": a.claim.source_location_label,
                        },
                        {
                            "side": "CLAIM_B",
                            "evidence_id": b.claim.evidence_document_id,
                            "file_name": b.doc_name,
                            "source_location": b.claim.source_location_label,
                        },
                    ],
                    "supporting_and_opposing_evidence": extra_evidence,
                },
                epistemic_category=EpistemicCategory.HYPOTHESIS.value,
                is_ai_generated=True,
            )
            db.add(ctr)
            db.flush()
            db.add_all(
                [
                    ContradictionClaim(
                        contradiction_id=ctr.id,
                        claim_id=a.claim.id,
                        claim_side=ContradictionClaimSide.CLAIM_A.value,
                    ),
                    ContradictionClaim(
                        contradiction_id=ctr.id,
                        claim_id=b.claim.id,
                        claim_side=ContradictionClaimSide.CLAIM_B.value,
                    ),
                ]
            )
            for extra_id in extra_claim_ids:
                db.add(
                    ContradictionClaim(
                        contradiction_id=ctr.id,
                        claim_id=extra_id,
                        claim_side=ContradictionClaimSide.ADDITIONAL.value,
                    )
                )
            existing_pairs[pair_key] = ctr
            newly_created.append(ctr)

    if newly_created:
        db.add(
            InvestigationAuditHistory(
                case_id=case_id,
                actor_user_id=actor_user_id,
                action="CONTRADICTION_SCAN_COMPLETED",
                entity_type="case",
                entity_id=case_id,
                severity=AuditSeverity.CONTRADICTION.value,
                message=(
                    f"Scanned {len(claims)} claims: flagged {len(newly_created)} contradiction(s), "
                    f"suppressed {suppressed_false_positives} explainable false positive(s)."
                ),
            )
        )
    db.commit()

    all_active = list(
        db.scalars(
            select(Contradiction)
            .where(Contradiction.case_id == case_id, Contradiction.deleted_at.is_(None))
            .order_by(Contradiction.created_at.desc())
        ).all()
    )
    return {
        "case_id": case_id,
        "scanned_claims": len(claims),
        "newly_flagged": len(newly_created),
        "already_recorded": already_recorded,
        "explained_count": explained_count,
        "suppressed_false_positives": suppressed_false_positives,
        "contradictions": all_active,
        "message": (
            f"Scanned {len(claims)} claim(s): {len(newly_created)} new conflict(s), "
            f"{suppressed_false_positives} explainable variance(s) suppressed."
        ),
    }
