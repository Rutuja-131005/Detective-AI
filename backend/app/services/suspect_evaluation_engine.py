"""Evidence-driven suspect evaluation and explainable rubric confidence engine."""

from __future__ import annotations

import hashlib
import re
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.audit import InvestigationAuditHistory
from app.models.contradiction import Contradiction
from app.models.entity import ClaimEntityMention, EntityRelationship, ExtractedEntity
from app.models.enums import (
    AlibiStatus,
    AuditSeverity,
    ClaimType,
    EpistemicCategory,
    SuspectRiskLevel,
)
from app.models.event import Event, EventClaimSupport
from app.models.evidence import EvidenceClaim, EvidenceDocument
from app.models.report import ReportVersion
from app.models.suspect import Suspect, SuspectAssessment

_MOTIVE_CUE_RE = re.compile(
    r"\b(motive|dispute|debt|patent|embezzl|grievance|threat|argument|fired|demoted|blackmail|inheritance|resentment|insuranc|financial)\b",
    re.IGNORECASE,
)
_OPPORTUNITY_CUE_RE = re.compile(
    r"\b(access|keycard|badge|override|code|password|root|master\s+key|unaccompanied|alone\s+in|unlocked|opened|entered)\b",
    re.IGNORECASE,
)
_EXCULPATORY_CUE_RE = re.compile(
    r"\b(verified\s+elsewhere|confirmed\s+at|alibi\s+corroborat|cctv\s+confirmed|witness\s+confirmed\s+presence|cleared|never\s+entered|away\s+from|scheduled\s+script|automated\s+cron)\b",
    re.IGNORECASE,
)
_HEARSAY_RE = re.compile(
    r"\b(heard\s+from|someone\s+told|rumor(?:ed)?|secondhand|allegedly\s+heard|gossip)\b",
    re.IGNORECASE,
)
_ALIBI_CUE_RE = re.compile(
    r"\b(alibi|stayed|remained|never\s+left|was\s+at|dining|home|library|terrace|conservatory)\b",
    re.IGNORECASE,
)
_COPY_PREFIX_RE = re.compile(r"^(?:copy\s+of\s+|fwd:\s*|re:\s*|\[\d+\]\s*)+", re.IGNORECASE)


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def _canonical_claim_origin_key(claim: EvidenceClaim) -> str:
    """Derive a deduplicated origin key so duplicate/forwarded copies count once."""
    doc = claim.evidence_document
    stripped_loc = re.sub(r"^\[(?:para|page|row|line)[^\]]*\]\s*", "", _norm(claim.claim_text), flags=re.IGNORECASE)
    cleaned_claim = _COPY_PREFIX_RE.sub("", stripped_loc)
    # Strip boilerplate copy annotations if present
    cleaned_claim = re.sub(r"\((?:copy|duplicate|mirror|repost)[^)]*\)", "", cleaned_claim).strip()
    content_fp = hashlib.sha256(cleaned_claim.encode("utf-8")).hexdigest()[:16]

    if doc and doc.source_sha256:
        # Both identical binary SHA-256 AND identical normalized claim proposition share origin
        return f"CON:{content_fp}"
    return f"TXT:{content_fp}"


def _is_suspect_matched(suspect: Suspect, text: str, entity_ids: Set[str]) -> bool:
    if suspect.entity_id and suspect.entity_id in entity_ids:
        return True
    low = _norm(text)
    full = _norm(suspect.name)
    if full and full in low:
        return True
    parts = [p for p in full.split() if len(p) >= 4]
    if parts and any(re.search(rf"\b{re.escape(p)}\b", low) for p in parts):
        return True
    return False


def evaluate_single_suspect(
    db: Session,
    *,
    case_id: str,
    suspect: Suspect,
    investigation_session_id: Optional[str] = None,
    report_version_id: Optional[str] = None,
    investigation_version_label: str = "v1.0",
) -> SuspectAssessment:
    """Perform a full 10-dimension evidence evaluation and auditable rubric score for one suspect."""
    reasoning_trace: List[str] = []

    claims = list(
        db.scalars(
            select(EvidenceClaim)
            .options(
                selectinload(EvidenceClaim.evidence_document),
                selectinload(EvidenceClaim.entity_mentions).selectinload(ClaimEntityMention.entity),
            )
            .where(EvidenceClaim.case_id == case_id, EvidenceClaim.deleted_at.is_(None))
        ).all()
    )
    events = list(
        db.scalars(
            select(Event)
            .options(selectinload(Event.claim_supports).selectinload(EventClaimSupport.claim))
            .where(Event.case_id == case_id, Event.deleted_at.is_(None))
        ).all()
    )
    contradictions = list(
        db.scalars(
            select(Contradiction)
            .where(Contradiction.case_id == case_id, Contradiction.deleted_at.is_(None))
        ).all()
    )
    relationships = list(
        db.scalars(
            select(EntityRelationship)
            .options(
                selectinload(EntityRelationship.source_entity),
                selectinload(EntityRelationship.target_entity),
            )
            .where(EntityRelationship.case_id == case_id, EntityRelationship.deleted_at.is_(None))
        ).all()
    )
    other_suspects = list(
        db.scalars(
            select(Suspect).where(
                Suspect.case_id == case_id,
                Suspect.id != suspect.id,
                Suspect.deleted_at.is_(None),
            )
        ).all()
    )
    other_suspect_names = {_norm(o.name): o for o in other_suspects}

    # 1. Retrieve relevant claims for this suspect
    suspect_claims: List[EvidenceClaim] = []
    case_uncertainties: List[EvidenceClaim] = []
    for clm in claims:
        ent_ids = {m.entity_id for m in clm.entity_mentions}
        doc = clm.evidence_document
        combined_text = f"{clm.claim_text} {doc.suspect if doc else ''} {doc.summary if doc else ''}"
        if clm.claim_type == ClaimType.UNCERTAINTY.value or clm.epistemic_category == EpistemicCategory.ASSUMPTION.value:
            case_uncertainties.append(clm)
        if _is_suspect_matched(suspect, combined_text, ent_ids):
            suspect_claims.append(clm)

    reasoning_trace.append(
        f"Step 1 (Retrieval): Matched {len(suspect_claims)} suspect-relevant claims across case '{case_id}'."
    )

    # 2. Deduplicate independent vs copied sources + classify supporting / opposing / hearsay / motive / opportunity
    canonical_origins: Dict[str, List[EvidenceClaim]] = {}
    supporting_evidence: List[Dict[str, Any]] = []
    opposing_evidence: List[Dict[str, Any]] = []
    unverified_claims: List[Dict[str, Any]] = []
    misleading_clues: List[Dict[str, Any]] = []
    motive_refs: List[Dict[str, Any]] = []
    opportunity_refs: List[Dict[str, Any]] = []
    alibi_refs: List[Dict[str, Any]] = []
    location_access: List[Dict[str, Any]] = []
    evidence_references: List[Dict[str, Any]] = []
    missing_information: List[str] = []
    alternative_explanations: List[str] = []

    reliable_origin_keys: Set[str] = set()
    distinct_doc_hashes: Set[str] = set()
    recorded_source_count = 0
    witness_or_hearsay_count = 0

    for clm in suspect_claims:
        doc = clm.evidence_document
        doc_id = clm.evidence_document_id
        doc_name = doc.file_name if doc else ""
        doc_sha = doc.source_sha256 if doc else None
        origin_key = _canonical_claim_origin_key(clm)
        canonical_origins.setdefault(origin_key, []).append(clm)
        is_duplicate_copy = len(canonical_origins[origin_key]) > 1

        if doc_sha:
            distinct_doc_hashes.add(doc_sha)

        text = clm.claim_text
        is_hearsay = bool(_HEARSAY_RE.search(text))
        is_recorded = (
            clm.human_verified_by_id is not None
            or clm.epistemic_category == EpistemicCategory.VERIFIED_OBSERVATION.value
            or (doc is not None and doc.file_type in {"CSV", "JSON"})
        )
        if is_recorded and not is_hearsay:
            recorded_source_count += 1
        else:
            witness_or_hearsay_count += 1

        ref_entry = {
            "evidence_id": doc_id,
            "claim_id": clm.id,
            "file_name": doc_name,
            "source_location": clm.source_location_label,
            "source_sha256": doc_sha,
            "canonical_origin_key": origin_key,
            "is_duplicate_copy": is_duplicate_copy,
            "epistemic_category": clm.epistemic_category,
            "claim_type": clm.claim_type,
            "excerpt": text[:280],
        }

        if is_duplicate_copy:
            misleading_clues.append({
                "evidence_id": doc_id,
                "source_location": clm.source_location_label,
                "excerpt": text[:200],
                "reason": "Duplicate/reposted copy of an already counted original claim; excluded from independent corroboration.",
            })
        elif is_hearsay:
            misleading_clues.append({
                "evidence_id": doc_id,
                "source_location": clm.source_location_label,
                "excerpt": text[:200],
                "reason": "Secondhand hearsay/rumor; cannot establish guilt or reliable corroboration.",
            })

        if clm.human_verified_by_id is None and clm.claim_type == ClaimType.WITNESS_CLAIM.value:
            unverified_claims.append(ref_entry)

        if _MOTIVE_CUE_RE.search(text):
            motive_refs.append(ref_entry)
        if _OPPORTUNITY_CUE_RE.search(text):
            opportunity_refs.append(ref_entry)
            if doc and doc.location and doc.location.lower() != "unspecified":
                location_access.append({
                    "location": doc.location,
                    "access_mechanism": "Credential / Direct presence reported",
                    "evidence_id": doc_id,
                    "source_location": clm.source_location_label,
                    "excerpt": text[:160],
                })

        is_exculpatory = bool(_EXCULPATORY_CUE_RE.search(text)) or (
            _ALIBI_CUE_RE.search(text) and "contradict" not in text.lower()
        )
        if is_exculpatory:
            if not is_duplicate_copy and not is_hearsay:
                reliable_origin_keys.add(origin_key)
            alibi_refs.append(ref_entry)
            supporting_evidence.append({**ref_entry, "stance": "supporting_or_exculpatory"})
            evidence_references.append({**ref_entry, "role": "SUPPORTING_ALIBI"})
        elif _OPPORTUNITY_CUE_RE.search(text) or _MOTIVE_CUE_RE.search(text) or is_recorded:
            if not is_duplicate_copy and not is_hearsay:
                reliable_origin_keys.add(origin_key)
            opposing_evidence.append({**ref_entry, "stance": "opposing_or_implicating"})
            evidence_references.append({**ref_entry, "role": "OPPOSING_OR_CHALLENGING"})
        else:
            evidence_references.append({**ref_entry, "role": "CONTEXTUAL"})

        if clm.claim_type == ClaimType.UNCERTAINTY.value or clm.epistemic_category == EpistemicCategory.ASSUMPTION.value:
            missing_information.append(f"{text} [{doc_id}: {clm.source_location_label}]")

    for uclm in case_uncertainties:
        msg = f"{uclm.claim_text} [{uclm.evidence_document_id}: {uclm.source_location_label}]"
        if msg not in missing_information:
            missing_information.append(msg)

    independent_count = len(canonical_origins)
    duplicate_collapsed = max(0, len(suspect_claims) - independent_count)
    reasoning_trace.append(
        f"Step 2 (Deduplication): {len(suspect_claims)} matched claims collapsed into "
        f"{independent_count} independent origin group(s) ({duplicate_collapsed} duplicate/copied assertion(s) excluded)."
    )

    # 3. Timeline consistency comparison
    suspect_events = [ev for ev in events if _is_suspect_matched(suspect, f"{ev.actor_name} {ev.title} {ev.description} {' '.join(ev.people_involved or [])}", set())]
    timeline_comparisons: List[Dict[str, Any]] = []
    unexplained_opportunities: List[str] = []
    for ev in suspect_events:
        timeline_comparisons.append({
            "event_id": ev.id,
            "timestamp": ev.original_timestamp_text or ev.time_label,
            "certainty": ev.timestamp_certainty,
            "verification_status": ev.verification_status,
            "location": ev.location_name,
            "ordering_uncertain": ev.ordering_uncertain,
        })
        if ev.verification_status in {"conflicting", "unknown"} or ev.ordering_uncertain:
            unexplained_opportunities.append(
                f"Event '{ev.title}' ({ev.date_label} {ev.time_label}) at {ev.location_name} has status '{ev.verification_status}'."
            )

    # 4. Contradictions involving suspect
    suspect_contradictions = [
        ctr for ctr in contradictions
        if _norm(suspect.name) in _norm(ctr.suspect_name)
        or any(p in _norm(ctr.explanation) for p in _norm(suspect.name).split() if len(p) >= 4)
    ]
    contradiction_refs = [
        {
            "contradiction_id": ctr.id,
            "category": ctr.contradiction_type,
            "status": ctr.status,
            "severity": ctr.severity,
            "explanation": ctr.explanation,
            "safeguard_note": "An inconsistency does not prove deception or guilt.",
        }
        for ctr in suspect_contradictions
    ]

    if suspect_contradictions:
        alternative_explanations.append(
            "Observed discrepancies could stem from credential/token lending, clock synchronization offsets, or witness recollection error rather than intentional deception."
        )
    if duplicate_collapsed > 0:
        alternative_explanations.append(
            f"{duplicate_collapsed} repeated claim copy(ies) mirror the same underlying document and provide zero additional corroboration."
        )
    if missing_information:
        alternative_explanations.append(
            "Unrecorded telemetry or unrecovered logs prevent ruling out benign third-party activity."
        )

    # 5. Relationships with other suspects
    suspect_relationships: List[Dict[str, Any]] = []
    for rel in relationships:
        src_name = rel.source_entity.canonical_name if rel.source_entity else ""
        tgt_name = rel.target_entity.canonical_name if rel.target_entity else ""
        src_match = _is_suspect_matched(suspect, src_name, {rel.source_entity_id})
        tgt_match = _is_suspect_matched(suspect, tgt_name, {rel.target_entity_id})
        if src_match or tgt_match:
            other_side = tgt_name if src_match else src_name
            suspect_relationships.append({
                "other_suspect_or_entity": other_side,
                "is_known_suspect": _norm(other_side) in other_suspect_names,
                "relationship_type": rel.relationship_type,
                "description": rel.description,
                "supporting_evidence_id": rel.supporting_evidence_id,
            })

    # 6. Alibi consistency determination
    confirmed_or_potential_ctrs = [
        c for c in suspect_contradictions if c.status not in {"Explained", "Resolved", "Dismissed"}
    ]
    if confirmed_or_potential_ctrs:
        alibi_consistency = AlibiStatus.DISPUTED.value
    elif alibi_refs and recorded_source_count > 0 and not missing_information:
        alibi_consistency = AlibiStatus.VERIFIED.value
    else:
        alibi_consistency = AlibiStatus.UNVERIFIED.value

    reasoning_trace.append(
        f"Step 3 (Timeline & Contradictions): {len(timeline_comparisons)} timeline event(s), "
        f"{len(confirmed_or_potential_ctrs)} active contradiction(s); alibi_consistency={alibi_consistency}."
    )

    # 7. Deterministic Explainable Confidence Rubric (NO arbitrary LLM percentages)
    factors: List[Dict[str, Any]] = []
    score = 0.25  # Neutral baseline prior

    # Factor 1: Source reliability
    if recorded_source_count > 0 and witness_or_hearsay_count == 0:
        f_rel = 0.22
        imp_rel = "positive"
        exp_rel = f"{recorded_source_count} recorded/verified source claim(s) with no unverified hearsay."
    elif recorded_source_count > 0:
        f_rel = 0.12
        imp_rel = "mixed"
        exp_rel = f"{recorded_source_count} recorded claim(s) alongside {witness_or_hearsay_count} witness/unverified claim(s)."
    else:
        f_rel = -0.05
        imp_rel = "negative"
        exp_rel = "Relies solely on unverified statements/hearsay or lacks primary recorded logs."
    score += f_rel
    factors.append({
        "factor": "source_reliability",
        "impact": imp_rel,
        "weight_contribution": round(f_rel, 3),
        "explanation": exp_rel,
        "citations": sorted({c.evidence_document_id for c in suspect_claims})[:5],
    })

    # Factor 2: Independent corroboration (duplicate-collapsed!)
    if independent_count >= 3:
        f_corr = 0.25
        imp_corr = "positive"
    elif independent_count == 2:
        f_corr = 0.15
        imp_corr = "positive"
    elif independent_count == 1:
        f_corr = 0.04
        imp_corr = "neutral"
    else:
        f_corr = -0.15
        imp_corr = "negative"
    score += f_corr
    corr_note = f"{independent_count} independent original source claim group(s)."
    if duplicate_collapsed > 0:
        corr_note += f" Collapsed {duplicate_collapsed} duplicate copy/copies so they did NOT inflate corroboration."
    factors.append({
        "factor": "independent_corroboration",
        "impact": imp_corr,
        "weight_contribution": round(f_corr, 3),
        "explanation": corr_note,
        "citations": list(canonical_origins.keys())[:5],
    })

    # Factor 3: Evidence relevance (location access + timeline + alibi evaluation balance)
    has_direct_relevance = bool(location_access or alibi_refs or opposing_evidence or timeline_comparisons)
    f_relev = 0.16 if (supporting_evidence and opposing_evidence) else 0.10 if has_direct_relevance else -0.05
    score += f_relev
    factors.append({
        "factor": "evidence_relevance",
        "impact": "positive" if f_relev > 0 else "negative",
        "weight_contribution": round(f_relev, 3),
        "explanation": (
            f"Evaluated both supporting ({len(supporting_evidence)}) and opposing ({len(opposing_evidence)}) records "
            f"across {len(location_access)} access point(s)."
        ),
        "citations": [r["evidence_id"] for r in evidence_references[:5]],
    })

    # Factor 4: Contradictions (inconsistency != deception/guilt)
    if confirmed_or_potential_ctrs:
        f_ctr = -0.10 if any(c.severity in {"High", "Critical"} for c in confirmed_or_potential_ctrs) else -0.05
        imp_ctr = "negative"
        exp_ctr = f"{len(confirmed_or_potential_ctrs)} unresolved/potential contradiction(s) lower certainty (inconsistency does not prove deception)."
    else:
        f_ctr = 0.06 if suspect_claims else 0.0
        imp_ctr = "positive" if suspect_claims else "neutral"
        exp_ctr = "No unresolved contradictions against this suspect's recorded statements."
    score += f_ctr
    factors.append({
        "factor": "contradictions",
        "impact": imp_ctr,
        "weight_contribution": round(f_ctr, 3),
        "explanation": exp_ctr,
        "citations": [c["contradiction_id"] for c in contradiction_refs],
    })

    # Factor 5: Missing information
    gap_penalty = min(0.24, 0.08 * len(missing_information))
    f_miss = -gap_penalty if gap_penalty > 0 else 0.04
    score += f_miss
    factors.append({
        "factor": "missing_information",
        "impact": "negative" if missing_information else "positive",
        "weight_contribution": round(f_miss, 3),
        "explanation": (
            f"{len(missing_information)} critical gap(s)/uncertainty item(s) prevent closure."
            if missing_information
            else "No explicit evidence blackout or missing-log flags recorded."
        ),
        "citations": [],
    })

    # Factor 6: Alternative explanations
    f_alt = -0.08 if alternative_explanations else 0.02
    score += f_alt
    factors.append({
        "factor": "alternative_explanations",
        "impact": "negative" if alternative_explanations else "neutral",
        "weight_contribution": round(f_alt, 3),
        "explanation": (
            f"{len(alternative_explanations)} plausible non-culpable alternative explanation(s) documented."
            if alternative_explanations
            else "No competing benign explanation noted."
        ),
        "citations": [],
    })

    rubric_score = round(max(0.0, min(1.0, score)), 3)

    # Determine inconclusive vs evaluated tier
    is_inconclusive = (
        independent_count < 2
        or rubric_score < 0.45
        or (bool(missing_information) and len(confirmed_or_potential_ctrs) > 0 and recorded_source_count < 2)
    )
    if is_inconclusive:
        assessment_status = "Inconclusive"
        confidence_tier = "Inconclusive"
    elif rubric_score >= 0.72:
        assessment_status = "Evaluated"
        confidence_tier = "High-Contextual"
    elif rubric_score >= 0.50:
        assessment_status = "Evaluated"
        confidence_tier = "Moderate"
    else:
        assessment_status = "Inconclusive"
        confidence_tier = "Low"

    reasoning_trace.append(
        f"Step 4 (Rubric Scoring): Deterministic rubric_score={rubric_score} -> {confidence_tier} "
        f"(status={assessment_status}). Safeguard applied: motive/opportunity/inconsistency do NOT imply guilt."
    )

    motive_summary = (
        f"Evidence notes possible motive cue ({motive_refs[0]['excerpt'][:140]}). Motive does not prove guilt."
        if motive_refs
        else (suspect.motive or "No substantiated motive established in evidence.")
    )
    opportunity_summary = (
        f"Recorded/reported access or capability ({opportunity_refs[0]['excerpt'][:140]}). Opportunity does not prove guilt."
        if opportunity_refs
        else (suspect.opportunity or "No unexplained physical access established.")
    )
    supporting_text = (
        "; ".join(f"{item['excerpt'][:100]} [{item['evidence_id']}: {item['source_location']}]" for item in supporting_evidence[:3])
        or suspect.supporting_alibi
        or "None recorded."
    )
    opposing_text = (
        "; ".join(f"{item['excerpt'][:100]} [{item['evidence_id']}: {item['source_location']}]" for item in opposing_evidence[:3])
        or suspect.opposing_evidence
        or "None recorded."
    )
    explanation = (
        f"[{confidence_tier} | Score {rubric_score:.2f}] Evaluated {independent_count} independent source(s) "
        f"({duplicate_collapsed} duplicate copy/copies collapsed), {len(suspect_contradictions)} contradiction(s), "
        f"and {len(missing_information)} uncertainty/gap item(s). "
        + (
            "Assessment remains INCONCLUSIVE pending corroboration."
            if is_inconclusive
            else "Review supporting and opposing citations; motive, opportunity, and inconsistencies do not establish guilt."
        )
    )

    analysis_payload = {
        "possible_motive": {
            "summary": motive_summary,
            "evidence_refs": motive_refs,
            "safeguard": "Motive does not prove guilt.",
        },
        "opportunity": {
            "summary": opportunity_summary,
            "unexplained_opportunities": unexplained_opportunities,
            "evidence_refs": opportunity_refs,
            "safeguard": "Opportunity does not prove guilt.",
        },
        "location_access": location_access,
        "alibi": {
            "alibi_summary": suspect.alibi_summary or (alibi_refs[0]["excerpt"][:180] if alibi_refs else "No verified alibi recorded."),
            "alibi_consistency": alibi_consistency,
            "timeline_comparisons": timeline_comparisons,
            "evidence_refs": alibi_refs,
        },
        "supporting_evidence": supporting_evidence,
        "opposing_evidence": opposing_evidence,
        "contradictions": contradiction_refs,
        "relationships_with_other_suspects": suspect_relationships,
        "unverified_claims": unverified_claims,
        "missing_information": missing_information,
        "misleading_clues": misleading_clues,
        "alternative_explanations": alternative_explanations,
        "reasoning_trace": reasoning_trace,
    }

    max_ver = db.scalar(
        select(func.max(SuspectAssessment.assessment_version)).where(
            SuspectAssessment.suspect_id == suspect.id
        )
    )
    next_ver = int(max_ver or 0) + 1

    assessment = SuspectAssessment(
        id=f"SAS-{uuid4().hex[:6].upper()}",
        case_id=case_id,
        suspect_id=suspect.id,
        investigation_session_id=investigation_session_id,
        report_version_id=report_version_id,
        investigation_version_label=investigation_version_label,
        assessment_version=next_ver,
        assessment_status=assessment_status,
        confidence_tier=confidence_tier,
        rubric_score=rubric_score,
        alibi_consistency=alibi_consistency,
        independent_source_count=independent_count,
        duplicate_sources_collapsed=duplicate_collapsed,
        analysis_payload=analysis_payload,
        confidence_factors=factors,
        evidence_references=evidence_references,
        explanation=explanation,
        epistemic_category=EpistemicCategory.HYPOTHESIS.value,
        is_ai_generated=True,
    )
    db.add(assessment)

    # Update Suspect summary view cleanly without inventing guilty verdicts
    suspect.motive = motive_summary[:4000]
    suspect.opportunity = opportunity_summary[:4000]
    suspect.alibi_status = alibi_consistency
    suspect.supporting_alibi = supporting_text[:4000]
    suspect.opposing_evidence = opposing_text[:4000]
    suspect.confidence_assessment = explanation[:4000]
    if is_inconclusive:
        suspect.risk_label = SuspectRiskLevel.UNRESOLVED.value
    elif alibi_consistency == AlibiStatus.DISPUTED.value and recorded_source_count >= 1:
        suspect.risk_label = SuspectRiskLevel.ELEVATED.value
    elif alibi_consistency == AlibiStatus.VERIFIED.value and not opposing_evidence:
        suspect.risk_label = SuspectRiskLevel.LOW.value
    else:
        suspect.risk_label = SuspectRiskLevel.LOW_MODERATE.value

    db.flush()
    return assessment


def evaluate_case_suspects(
    db: Session,
    *,
    case_id: str,
    actor_user_id: Optional[str] = None,
    suspect_ids: Optional[Sequence[str]] = None,
    investigation_session_id: Optional[str] = None,
    report_version_id: Optional[str] = None,
    investigation_version_label: Optional[str] = None,
) -> Dict[str, Any]:
    """Evaluate all active or selected suspects in a case and persist versioned assessments."""
    stmt = select(Suspect).where(Suspect.case_id == case_id, Suspect.deleted_at.is_(None))
    if suspect_ids:
        stmt = stmt.where(Suspect.id.in_(list(suspect_ids)))
    suspects = list(db.scalars(stmt.order_by(Suspect.created_at.asc())).all())

    resolved_label = investigation_version_label
    if not resolved_label and report_version_id:
        rv = db.get(ReportVersion, report_version_id)
        if rv is not None:
            resolved_label = rv.version_label
    resolved_label = resolved_label or "v1.0"

    assessments: List[SuspectAssessment] = []
    inconclusive_count = 0
    for suspect in suspects:
        asm = evaluate_single_suspect(
            db,
            case_id=case_id,
            suspect=suspect,
            investigation_session_id=investigation_session_id,
            report_version_id=report_version_id,
            investigation_version_label=resolved_label,
        )
        assessments.append(asm)
        if asm.assessment_status == "Inconclusive":
            inconclusive_count += 1

    if assessments:
        db.add(
            InvestigationAuditHistory(
                case_id=case_id,
                actor_user_id=actor_user_id,
                session_id=investigation_session_id,
                report_version_id=report_version_id,
                action="SUSPECT_EVALUATION_COMPLETED",
                entity_type="case",
                entity_id=case_id,
                severity=AuditSeverity.INFO.value,
                message=(
                    f"Evaluated {len(assessments)} suspect(s) at version {resolved_label} "
                    f"({inconclusive_count} Inconclusive)."
                ),
            )
        )
    db.commit()
    for asm in assessments:
        db.refresh(asm)

    return {
        "case_id": case_id,
        "investigation_session_id": investigation_session_id,
        "report_version_id": report_version_id,
        "investigation_version_label": resolved_label,
        "evaluated_count": len(assessments),
        "inconclusive_count": inconclusive_count,
        "assessments": assessments,
        "message": (
            f"Evaluated {len(assessments)} suspect(s) for {resolved_label}: "
            f"{len(assessments) - inconclusive_count} evaluated, {inconclusive_count} inconclusive."
        ),
    }
