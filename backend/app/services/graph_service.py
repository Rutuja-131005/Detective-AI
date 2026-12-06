"""Synthesize entity/evidence connection graphs and case findings from persisted case artifacts."""

from __future__ import annotations

from typing import Dict, List, Set

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import require_case_access
from app.models.contradiction import Contradiction
from app.models.entity import ClaimEntityMention, EntityRelationship, ExtractedEntity
from app.models.enums import EpistemicCategory, EvidenceVerificationStatus
from app.models.event import Event
from app.models.evidence import EvidenceClaim, EvidenceDocument
from app.models.suspect import Suspect
from app.models.user import User
from app.schemas.case import CaseFindingRead, ConnectionNodeRead


def get_case_connections(db: Session, *, case_id: str, current_user: User) -> List[ConnectionNodeRead]:
    """Build 3-tier evidence connection nodes (actors, events/locations, documents) for a case."""
    require_case_access(db, case_id, current_user)

    suspects = list(
        db.scalars(
            select(Suspect)
            .where(Suspect.case_id == case_id, Suspect.deleted_at.is_(None))
            .order_by(Suspect.created_at.asc())
        ).all()
    )
    docs = list(
        db.scalars(
            select(EvidenceDocument)
            .where(EvidenceDocument.case_id == case_id, EvidenceDocument.deleted_at.is_(None))
            .order_by(EvidenceDocument.created_at.asc())
        ).all()
    )
    events = list(
        db.scalars(
            select(Event)
            .where(Event.case_id == case_id, Event.deleted_at.is_(None))
            .order_by(Event.occurred_at.asc().nulls_last())
        ).all()
    )
    contradictions = list(
        db.scalars(
            select(Contradiction)
            .where(Contradiction.case_id == case_id, Contradiction.deleted_at.is_(None))
        ).all()
    )
    rels = list(
        db.scalars(
            select(EntityRelationship)
            .options(
                selectinload(EntityRelationship.source_entity),
                selectinload(EntityRelationship.target_entity),
            )
            .where(EntityRelationship.case_id == case_id, EntityRelationship.deleted_at.is_(None))
        ).all()
    )
    claims = list(
        db.scalars(
            select(EvidenceClaim)
            .options(selectinload(EvidenceClaim.entity_mentions).selectinload(ClaimEntityMention.entity))
            .where(EvidenceClaim.case_id == case_id, EvidenceClaim.deleted_at.is_(None))
        ).all()
    )

    doc_by_id: Dict[str, EvidenceDocument] = {d.id: d for d in docs}
    contradicted_suspects: Set[str] = {
        (c.suspect_name or "").strip().lower()
        for c in contradictions
        if c.status not in {"Explained", "Resolved", "Dismissed"} and c.suspect_name
    }

    # Build entity -> doc IDs mapping from mentions & relationships
    entity_doc_ids: Dict[str, Set[str]] = {}
    for clm in claims:
        for m in clm.entity_mentions:
            if m.entity is not None:
                entity_doc_ids.setdefault(m.entity.canonical_name.lower(), set()).add(clm.evidence_document_id)
    for r in rels:
        if r.supporting_evidence_id:
            if r.source_entity:
                entity_doc_ids.setdefault(r.source_entity.canonical_name.lower(), set()).add(r.supporting_evidence_id)
            if r.target_entity:
                entity_doc_ids.setdefault(r.target_entity.canonical_name.lower(), set()).add(r.supporting_evidence_id)

    nodes: List[ConnectionNodeRead] = []

    # Tier 1: Suspect / Actor nodes
    for sus in suspects[:9]:
        sus_lower = sus.name.strip().lower()
        sup_docs = set(entity_doc_ids.get(sus_lower, set()))
        for d in docs:
            text_blob = f"{d.suspect or ''} {d.summary or ''} {d.raw_content[:600] if d.raw_content else ''}".lower()
            if sus_lower in text_blob or (len(sus_lower.split()) >= 2 and sus_lower.split()[-1] in text_blob):
                sup_docs.add(d.id)
        for ev in events:
            if sus_lower in f"{ev.actor_name} {' '.join(ev.people_involved or [])}".lower() and ev.primary_evidence_id:
                sup_docs.add(ev.primary_evidence_id)

        linked_events = [
            ev.id
            for ev in events[:12]
            if sus_lower in f"{ev.actor_name} {ev.description} {' '.join(ev.people_involved or [])}".lower()
        ]
        related_rels = [
            f"{r.source_entity.canonical_name} -> {r.target_entity.canonical_name} ({r.relationship_type})"
            for r in rels
            if r.source_entity
            and r.target_entity
            and (sus_lower in r.source_entity.canonical_name.lower() or sus_lower in r.target_entity.canonical_name.lower())
        ]
        has_conflict = sus_lower in contradicted_suspects or str(sus.alibi_status).lower() == "disputed"
        nodes.append(
            ConnectionNodeRead(
                id=sus.id,
                tier="actor",
                category_label=f"Suspect · {sus.risk_label}",
                title=sus.name,
                accent="contradiction" if has_conflict else "cyan",
                rel_title=f"{sus.name} ({sus.role})",
                rel_description=(
                    f"Connected across {len(sup_docs)} evidence document(s) and {len(linked_events)} timeline event(s). "
                    + (f"Relationships: {'; '.join(related_rels[:3])}." if related_rels else sus.relationship_to_case or "Registered person of interest.")
                ).strip(),
                supporting_sources=sorted(sup_docs)[:12],
                linked_to_ids=sorted(set(linked_events) | sup_docs)[:16],
            )
        )

    # Tier 2: Key Events / Locations nodes (cap at 6 highest-signal events)
    prioritized_events = sorted(
        events,
        key=lambda e: (
            0 if e.verification_status == "conflicting" else 1,
            0 if e.occurred_at is not None else 1,
        ),
    )[:6]
    for ev in prioritized_events:
        sup_ids = [ev.primary_evidence_id] if ev.primary_evidence_id else []
        linked_actors = [
            s.id
            for s in suspects
            if s.name.lower() in f"{ev.actor_name} {ev.description} {' '.join(ev.people_involved or [])}".lower()
        ]
        accent = (
            "contradiction"
            if ev.verification_status == "conflicting"
            else ("verified" if ev.verification_status == "verified" else "cyan")
        )
        nodes.append(
            ConnectionNodeRead(
                id=ev.id,
                tier="event",
                category_label=f"{ev.time_label or 'Undated'} · {ev.location_name}",
                title=ev.title[:90],
                accent=accent,  # type: ignore[arg-type]
                rel_title=f"Event: {ev.title[:100]}",
                rel_description=ev.description[:400] or f"Recorded at {ev.location_name}.",
                supporting_sources=sup_ids,
                linked_to_ids=sorted(set(linked_actors + sup_ids)),
            )
        )

    # Tier 3: Source Document nodes (cap at 9 most connected documents)
    for d in docs[:9]:
        linked_ids = [
            n.id for n in nodes if d.id in n.supporting_sources
        ]
        is_verified = d.verification_status in {
            EvidenceVerificationStatus.VERIFIED.value,
            EvidenceVerificationStatus.FORENSIC_ASSAY.value,
        }
        nodes.append(
            ConnectionNodeRead(
                id=d.id,
                tier="document",
                category_label=f"{d.id} · {d.source_category}",
                title=d.file_name,
                accent="verified" if is_verified else "primary",
                rel_title=f"Source: {d.file_name}",
                rel_description=d.summary[:360] if d.summary else f"Extracted {d.file_type.upper()} artifact ({d.source_category}).",
                supporting_sources=[d.id],
                linked_to_ids=sorted(set(linked_ids)),
            )
        )

    return nodes


def get_case_findings(db: Session, *, case_id: str, current_user: User) -> List[CaseFindingRead]:
    """Synthesize verified facts, active contradictions, and pending hypotheses for Case Details."""
    require_case_access(db, case_id, current_user)

    contradictions = list(
        db.scalars(
            select(Contradiction)
            .where(Contradiction.case_id == case_id, Contradiction.deleted_at.is_(None))
            .order_by(Contradiction.created_at.desc())
        ).all()
    )
    claims = list(
        db.scalars(
            select(EvidenceClaim)
            .where(EvidenceClaim.case_id == case_id, EvidenceClaim.deleted_at.is_(None))
            .order_by(EvidenceClaim.extraction_confidence.desc())
        ).all()
    )

    findings: List[CaseFindingRead] = []
    for ctr in contradictions[:6]:
        is_resolved = ctr.status in {"Explained", "Resolved", "Dismissed"}
        findings.append(
            CaseFindingRead(
                type="Open Question" if is_resolved else "Conflict Detected",
                refs=f"{ctr.id} · {ctr.contradiction_type}",
                description=f"[{ctr.status}] {ctr.explanation[:280]}",
            )
        )

    for clm in claims[:12]:
        if clm.epistemic_category == EpistemicCategory.VERIFIED_OBSERVATION.value or clm.human_verified_by_id:
            ftype = "Verified Fact"
        elif clm.epistemic_category in {EpistemicCategory.ASSUMPTION.value, EpistemicCategory.HYPOTHESIS.value}:
            ftype = "Open Question"
        else:
            ftype = "Verified Fact" if clm.extraction_confidence >= 0.85 else "Open Question"
        findings.append(
            CaseFindingRead(
                type=ftype,  # type: ignore[arg-type]
                refs=f"{clm.evidence_document_id} ({clm.source_location_label})",
                description=clm.claim_text[:280],
            )
        )
        if len(findings) >= 10:
            break

    return findings
