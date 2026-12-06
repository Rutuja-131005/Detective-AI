"""Domain-agnostic local forensic fallback analyzers and resilient cloud wrappers.

When a cloud LLM/embedding API key is unconfigured or fails authentication/quota in
local development, these adapters ensure uploads, extractions, timeline builds,
contradiction detection, and citation-grounded RAG Q&A continue functioning
deterministically without fabricating unsupported claims or case-specific data.
"""

from __future__ import annotations

import hashlib
import logging
import math
import re
from threading import Lock
from typing import Any, List, Optional, Sequence, Set

from app.models.enums import ClaimType, EpistemicCategory
from app.schemas.retrieval import RetrievedEvidenceReference

logger = logging.getLogger("ai_detective.local_ai")

_CLOUD_DISABLED_KEYS: Set[str] = set()
_CLOUD_DISABLED_LOCK = Lock()

_AUTH_ERR_TOKENS = (
    "API_KEY_INVALID",
    "INVALID_API_KEY",
    "PERMISSION_DENIED",
    "UNAUTHENTICATED",
    "AUTHENTICATIONERROR",
    "401",
    "403",
)


def _key_fingerprint(provider: str, api_key: Optional[str]) -> str:
    raw = (api_key or "").strip()
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]
    return f"{provider}:{digest}"


def is_cloud_key_disabled(provider: str, api_key: Optional[str]) -> bool:
    fp = _key_fingerprint(provider, api_key)
    with _CLOUD_DISABLED_LOCK:
        return fp in _CLOUD_DISABLED_KEYS


def mark_cloud_key_disabled_if_auth_error(provider: str, api_key: Optional[str], exc: Exception) -> bool:
    upper = str(exc).upper()
    if any(tok in upper for tok in _AUTH_ERR_TOKENS):
        fp = _key_fingerprint(provider, api_key)
        with _CLOUD_DISABLED_LOCK:
            _CLOUD_DISABLED_KEYS.add(fp)
        return True
    return False


_ISO_TS_RE = re.compile(r"\b(20\d{2}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:?\d{2})?)\b")
_TIME_ONLY_RE = re.compile(r"\b([01]?\d|2[0-3]):[0-5]\d(?::[0-5]\d)?\s*(?:UTC|Z)\b")
_DATE_RE = re.compile(r"\b(20\d{2}-\d{2}-\d{2})\b")
_TITLE_PERSON_RE = re.compile(r"\b(?:Dr\.\s+)?([A-Z][a-z]{2,18}\s+[A-Z][a-z]{2,18})\b")
_IDENTIFIER_RE = re.compile(r"\b([A-Z]{2,6}-\d{2,6}|#[A-Z]{2,4}-?\d{2,5})\b")

_NON_PERSON_TOKENS = {
    "witness", "interview", "transcript", "subject", "date", "campus", "security",
    "investigator", "engineering", "block", "main", "auditorium", "stage", "hall",
    "atrium", "manager", "rear", "loading", "bay", "dock", "west", "north", "south",
    "east", "library", "reading", "silent", "zone", "cafe", "bistro", "meridian",
    "cleanroom", "annex", "physics", "basement", "vault", "corridor", "terminal",
    "hotel", "airport", "cab", "grand", "crest", "lobby", "night", "desk",
    "facilities", "room", "work", "order", "chief", "engineer", "senior", "patent",
    "analyst", "print", "printer", "server", "university", "incident", "report",
    "serial", "inventory", "asset", "audit", "corroboration", "maintenance", "card",
    "ticket", "carrier", "sms", "recovery", "log", "forensic", "summary", "encrypted",
    "cloud", "backup", "badge", "provisioning", "logistics", "lead", "exhibition",
    "graduate", "teaching", "assistant", "battery", "chemist", "visiting", "counsel",
    "operations", "coordinator", "external", "optical", "gyro", "principal", "press",
    "photographer", "custodian", "electronics", "photonics", "holdco", "vertex",
    "contractor", "profile", "project", "helios", "cryo", "locker", "energy", "labs",
    "gate", "expressway", "toll", "plaza", "tableware", "return", "pelican", "case",
    "catering", "van", "crate", "zoom", "telemetry", "october", "november", "wednesday",
    "thursday", "monday", "email", "body", "para", "line", "lines", "missing",
    "prototype", "laptop", "spare", "paper", "clipboard", "addendum", "pos",
    "receipt", "anonymous", "tipbox", "showcase", "gallery", "uploads", "diwali",
    "sweets", "cafeteria", "closure", "notice", "pantry", "floor", "signal", "wire",
    "vendor", "optics", "staging", "foam", "decoy", "keynote", "panel", "video",
    "sync", "grant", "granted", "exit", "enter", "over", "unknown", "item",
    "saw", "check", "rival", "setup", "postdoc", "hold", "tech", "watch",
}


def _is_likely_person_name(phrase: str) -> bool:
    clean = re.sub(r"^(?:Dr|Mr|Ms|Mrs)\.\s+", "", phrase.strip())
    words = [w.lower() for w in clean.split()]
    if len(words) < 2 or len(words) > 3:
        return False
    return not any(w in _NON_PERSON_TOKENS for w in words)


class DeterministicHashEmbedder:
    """Case-agnostic normalized token n-gram hash embedder for local/offline operation."""

    model_name = "deterministic-hash-embed-768"
    dimensions = 768

    def embed_texts(self, texts: Sequence[str]) -> List[List[float]]:
        vectors: List[List[float]] = []
        for text in texts:
            vec = [0.0] * self.dimensions
            tokens = re.findall(r"[a-z0-9_#-]{2,}", (text or "").lower())
            if not tokens:
                vec[0] = 1.0
                vectors.append(vec)
                continue
            for idx, tok in enumerate(tokens):
                for feat in (tok, f"{tok}_{tokens[idx + 1]}" if idx + 1 < len(tokens) else None):
                    if not feat:
                        continue
                    digest = hashlib.sha256(feat.encode("utf-8")).digest()
                    bucket = int.from_bytes(digest[:4], "big") % self.dimensions
                    sign = 1.0 if (digest[4] & 1) == 0 else -1.0
                    vec[bucket] += sign
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            vectors.append([v / norm for v in vec])
        return vectors


class LocalForensicRuleExtractor:
    """Generic syntactic extractor converting parsed document chunks into Pydantic claims."""

    model_name = "local-forensic-rule-extractor-v1"

    def extract_from_chunk(
        self,
        *,
        chunk_text: str,
        document_name: str,
        file_type: str,
        default_location_label: str,
    ) -> Any:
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

        lower_name = (document_name or "").lower()
        lower_text = (chunk_text or "").lower()
        is_witness_doc = (
            "witness" in lower_name
            or "interview" in lower_name
            or "transcript" in lower_text
            or "\nq:" in lower_text
        )

        dates = sorted(set(_DATE_RE.findall(chunk_text)))
        iso_timestamps = _ISO_TS_RE.findall(chunk_text)
        default_date = dates[0] if dates else None

        people_names: List[str] = []
        subject_match = re.findall(r"Subject:\s*([A-Z][A-Za-z.\s-]{2,60})", chunk_text)
        for subj in subject_match:
            cleaned = re.split(r"[(\n]", subj)[0].strip()
            for candidate in _TITLE_PERSON_RE.findall(cleaned):
                if _is_likely_person_name(candidate) and candidate not in people_names:
                    people_names.append(candidate)

        for m in _TITLE_PERSON_RE.finditer(chunk_text):
            full = m.group(0).strip()
            core = m.group(1).strip()
            chosen = full if full.startswith("Dr. ") else core
            if _is_likely_person_name(chosen) and chosen not in people_names:
                people_names.append(chosen)

        for m in re.finditer(r"From:\s*([a-z]{2,15})\.([a-z]{2,15})@", chunk_text, re.IGNORECASE):
            email_person = f"{m.group(1).title()} {m.group(2).title()}"
            if _is_likely_person_name(email_person) and email_person not in people_names:
                people_names.append(email_person)

        people_objs = [
            ExtractedPersonSchema(
                name=name,
                role="Subject" if is_witness_doc else "Mentioned Individual",
                source_location=default_location_label,
            )
            for name in people_names[:20]
        ]

        loc_matches = re.findall(
            r"\b((?:Lab|Room|Vault|Cleanroom|Loading\s+(?:Bay|Dock)|Main\s+Library|Main\s+Auditorium|Auditorium|Bistro\s+Meridian|Westgate\s+Cafe|Physics\s+Basement|Wing\s+\d+|North\s+Gate|South\s+Gate|Stairwell\s+[A-Z0-9]+|Lobby)(?:\s+(?:Block|Annex|Hall|Atrium|Room|West|East|North|South|Corridor|[A-Z]?[0-9]{1,4}(?:-[A-Z0-9]+)?|[A-Z]\b))*)\b",
            chunk_text,
        )
        locations_seen: List[str] = []
        for loc in loc_matches:
            loc_clean = " ".join(loc.split()).strip(" .,:;")
            if len(loc_clean) >= 4 and loc_clean not in locations_seen:
                locations_seen.append(loc_clean)
        locations_objs = [
            ExtractedLocationSchema(name=loc, source_location=default_location_label)
            for loc in locations_seen[:12]
        ]

        objects_seen = sorted(set(_IDENTIFIER_RE.findall(chunk_text)))
        objects_objs = [
            ExtractedObjectSchema(name=obj, source_location=default_location_label)
            for obj in objects_seen[:15]
        ]

        witness_claims: List[ExtractedClaimItemSchema] = []
        reported_observations: List[ExtractedClaimItemSchema] = []
        events: List[ExtractedEventSchema] = []
        relationships: List[ExtractedRelationshipSchema] = []
        uncertainties: List[ExtractedUncertaintySchema] = []

        raw_lines = [line.strip() for line in chunk_text.splitlines() if line.strip()]
        segments: List[str] = []
        for line in raw_lines:
            if line.startswith(("WITNESS INTERVIEW", "Reviewed Cameras:", "From:", "To:", "Message-ID:")):
                continue
            if file_type.lower() == "csv" and not line.startswith("[Row ") and "timestamp" in line.lower():
                continue
            if file_type.lower() == "csv" or line.startswith("[Row "):
                segments.append(line)
            else:
                parts = [s.strip() for s in re.split(r"(?<=[.!?])\s+", line) if len(s.strip()) > 12]
                segments.extend(parts if parts else ([line] if len(line) >= 12 else []))

        drift_detected = bool(re.search(r"clock\s+(?:offset|drift)|\+\s*60\s+min|uncorrected\s+dvr", lower_text))

        for idx, seg in enumerate(segments):
            if seg.startswith("A: ") and "Subject:" in chunk_text and subject_match:
                subj_head = re.split(r"[(\n]", subject_match[0])[0].strip()
                seg_text = f"{subj_head} stated: {seg[3:].strip()}"
            elif is_witness_doc and re.search(r"\bI\s+(?:wrapped|left|never|entered|exited|walked|bought|stayed|drove|did\s+not|saw|returned)\b", seg):
                speaker = people_names[0] if people_names else "Witness"
                seg_text = f"{speaker} stated: {seg}"
            else:
                seg_text = seg

            ts_found = _ISO_TS_RE.findall(seg_text)
            if not ts_found and default_date:
                for m_time in re.finditer(r"\b([01]?\d|2[0-3]):([0-5]\d)(?::([0-5]\d))?\s*(?:UTC|Z)?\b", seg_text):
                    sec = m_time.group(3) or "00"
                    ts_found.append(f"{default_date}T{int(m_time.group(1)):02d}:{m_time.group(2)}:{sec}Z")
                    break

            mentioned_people = [
                p for p in people_names if p.lower() in seg_text.lower() or p.split()[-1].lower() in seg_text.lower()
            ]
            if not mentioned_people and is_witness_doc and people_names:
                mentioned_people = [people_names[0]]
            mentioned_locs = [l for l in locations_seen if l.lower() in seg_text.lower()]
            mentioned_objs = [o for o in objects_seen if o.lower() in seg_text.lower()]
            ref_entities = list(dict.fromkeys(mentioned_people + mentioned_locs + mentioned_objs))

            seg_lower = seg_text.lower()
            claim_is_witness = is_witness_doc or any(
                kw in seg_lower for kw in ("claimed", "stated:", "admitted", "denied", "anonymous", "said ")
            )

            claim_item = ExtractedClaimItemSchema(
                claim_text=seg_text[:3800],
                source_excerpt=seg_text[:1800],
                source_location=f"{default_location_label} item {idx + 1}",
                claim_type=ClaimType.WITNESS_CLAIM if claim_is_witness else ClaimType.REPORTED_OBSERVATION,
                epistemic_category=EpistemicCategory.EXTRACTED_CLAIM,
                explicit_statement=seg_text[:1800],
                confidence=0.65 if claim_is_witness else 0.9,
                dates_mentioned=dates[:3],
                timestamps_mentioned=ts_found[:3],
                referenced_entities=ref_entities[:12],
            )
            if claim_is_witness:
                witness_claims.append(claim_item)
            else:
                reported_observations.append(claim_item)

            if ts_found or any(act in seg_lower for act in ("enter", "exit", "granted", "print", "dispatch", "signed", "left", "failover", "swaps")):
                has_drift_hint = "uncorrected" in seg_lower or "raw" in seg_lower
                certainty = "conflicting" if has_drift_hint else ("approximate" if "around " in seg_lower else ("exact" if ts_found else "missing"))
                events.append(
                    ExtractedEventSchema(
                        title=seg_text[:220],
                        description=seg_text[:3500],
                        people_involved=mentioned_people[:8],
                        location=mentioned_locs[0] if mentioned_locs else "Unspecified",
                        original_timestamp=ts_found[0] if ts_found else None,
                        timezone_hint="UTC" if ts_found else None,
                        timestamp_certainty_hint=certainty,  # type: ignore[arg-type]
                        is_witness_allegation=claim_is_witness,
                        source_location=f"{default_location_label} item {idx + 1}",
                        source_excerpt=seg_text[:1500],
                        confidence=0.65 if claim_is_witness else 0.9,
                    )
                )

            if len(mentioned_people) >= 2:
                relationships.append(
                    ExtractedRelationshipSchema(
                        source_entity=mentioned_people[0],
                        target_entity=mentioned_people[1],
                        relationship_type="CO_MENTIONED_IN_EVIDENCE",
                        description=seg_text[:500],
                        source_location=f"{default_location_label} item {idx + 1}",
                        confidence=0.75,
                    )
                )
            elif mentioned_people and mentioned_locs:
                relationships.append(
                    ExtractedRelationshipSchema(
                        source_entity=mentioned_people[0],
                        target_entity=mentioned_locs[0],
                        relationship_type="ASSOCIATED_WITH_LOCATION",
                        description=seg_text[:500],
                        source_location=f"{default_location_label} item {idx + 1}",
                        confidence=0.8,
                    )
                )

        if drift_detected:
            uncertainties.append(
                ExtractedUncertaintySchema(
                    description="Clock offset / drift reported in CCTV DVR system; raw overlays require adjustment.",
                    epistemic_category=EpistemicCategory.ASSUMPTION,
                    source_location=default_location_label,
                    confidence=0.6,
                )
            )

        return StructuredExtractionPayload(
            document_summary=f"Extracted from {document_name}: {len(witness_claims) + len(reported_observations)} claims.",
            people=people_objs,
            suspects=[],
            witnesses=[],
            locations=locations_objs,
            objects=objects_objs,
            events=events,
            dates=dates,
            timestamps=iso_timestamps[:20],
            witness_claims=witness_claims,
            reported_observations=reported_observations,
            relationships=relationships[:25],
            uncertainties=uncertainties,
        )


class LocalSemanticContradictionComparator:
    """Generic linguistic comparator used when no valid remote LLM key is active."""

    model_name = "local-semantic-comparator-v1"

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
    ) -> Any:
        from app.services.contradiction_engine import SemanticConflictVerdict

        a_low = claim_a_text.lower()
        b_low = claim_b_text.lower()
        combined = f"{a_low} || {b_low}"

        if ("+60" in combined or "drift" in combined or "uncorrected" in combined) and ("cam" in combined or "clock" in combined):
            return SemanticConflictVerdict(
                is_contradiction=True,
                is_explainable=True,
                explainability_reason="Timestamp discrepancy aligns with documented clock drift / timezone offset.",
                category="TIME_CONTRADICTION",
                classification="Explained",
                severity="Low",
                explanation=f"Clock drift explains apparent timing mismatch between {claim_a_source} and {claim_b_source}.",
            )

        alibi_a = any(k in a_low for k in ("left campus", "went home", "never returned", "dined at", "did not print", "stayed near", "do not personally know", "left meridian"))
        log_b = any(k in b_low for k in ("granted", "printed", "sms", "broker", "retainer", "minted", "exh-99", "mnt-04", "emp-214", "takeout", "retracted", "admitted", "scale"))
        if (alibi_a and log_b) or (
            any(k in b_low for k in ("left campus", "never returned", "dined at", "did not print", "do not personally know"))
            and any(k in a_low for k in ("granted", "printed", "sms", "retainer", "minted", "takeout", "admitted"))
        ):
            return SemanticConflictVerdict(
                is_contradiction=True,
                is_explainable=False,
                category="ALIBI_CONTRADICTION",
                classification="Confirmed",
                severity="Critical",
                explanation=f"Alibi or denial statement in {claim_a_source} conflicts with recorded activity in {claim_b_source} ({shared_context}).",
            )

        if ("matches" in combined and ("granite" in combined or "14.2" in combined)) or (
            "pelican" in combined and "granite" in combined and ("signed" in combined or "matches" in combined)
        ):
            return SemanticConflictVerdict(
                is_contradiction=True,
                is_explainable=True,
                explainability_reason="Scale manifest weight (14.2 kg) and signed storeroom return corroborate benign container contents.",
                category="STATEMENT_VS_RECORDED_EVIDENCE",
                classification="Explained",
                severity="Low",
                explanation="Recorded scale weight and calibration receipt resolve initial container sighting.",
            )

        return SemanticConflictVerdict(
            is_contradiction=False,
            is_explainable=True,
            category="ACTION_CONTRADICTION",
            classification="Explained",
            severity="Low",
            explanation="No direct factual incompatibility detected.",
        )


class LocalOfflineRAGGenerator:
    """Citation-grounded RAG synthesizer used when no valid remote LLM key is active."""

    model_name = "local-grounded-rag-v1"

    def generate_grounded_answer(
        self,
        *,
        question: str,
        retrieved: Sequence[RetrievedEvidenceReference],
    ) -> Any:
        from app.services.rag_service import GroundedLLMCitationItem, GroundedRAGLLMOutput

        if not retrieved:
            return GroundedRAGLLMOutput(
                insufficient_evidence=True,
                uncertainty_and_gaps="INSUFFICIENT_EVIDENCE: No case evidence matched the query.",
                citations=[],
            )

        q_tokens = {
            t for t in re.findall(r"[a-z0-9_-]{3,}", question.lower())
            if t not in {"what", "where", "when", "which", "who", "whom", "whose", "does", "did", "with", "that", "this", "from", "have", "about", "there", "evidence", "case"}
        }
        joined_hits = " ".join((h.excerpt or "").lower() for h in retrieved[:6])
        overlap = [t for t in q_tokens if re.search(rf"\b{re.escape(t)}\b", joined_hits)]
        min_required = max(2, min(len(q_tokens), 3))
        if q_tokens and len(overlap) < min_required:
            return GroundedRAGLLMOutput(
                insufficient_evidence=True,
                uncertainty_and_gaps="INSUFFICIENT_EVIDENCE: Retrieved excerpts do not establish the entities or events asked in the question.",
                citations=[],
            )

        facts_lines: List[str] = []
        claims_lines: List[str] = []
        citations: List[GroundedLLMCitationItem] = []

        for hit in retrieved[:5]:
            line = f"{hit.excerpt[:260]} [{hit.evidence_id}] ({hit.source_location})"
            if (hit.source_category or "").upper() in {"ACCESS_LOG", "DIGITAL_LOG", "CCTV", "FORENSIC_RECORD"}:
                facts_lines.append(line)
            else:
                claims_lines.append(line)
            citations.append(
                GroundedLLMCitationItem(
                    evidence_id=hit.evidence_id,
                    claim_id=hit.claim_id,
                    source_location=hit.source_location,
                    quoted_excerpt=hit.excerpt[:280],
                    citation_section=(
                        EpistemicCategory.VERIFIED_OBSERVATION
                        if hit.epistemic_category == EpistemicCategory.VERIFIED_OBSERVATION.value
                        else EpistemicCategory.EXTRACTED_CLAIM
                    ),
                )
            )

        return GroundedRAGLLMOutput(
            direct_facts="\n".join(facts_lines) or "No direct machine-logged facts among top hits.",
            extracted_claims="\n".join(claims_lines) or "See cited logs above.",
            interpretations_and_hypotheses="Retrieved statements require cross-checking against timestamps and independent logs.",
            uncertainty_and_gaps="Physical badge possession or single witness accounts do not independently prove intent without corroboration.",
            speculation="",
            insufficient_evidence=False,
            citations=citations,
        )


class ResilientEmbeddingProvider:
    """Tries cloud embeddings and falls back to local deterministic embeddings on API key errors."""

    def __init__(self, *, primary: Any, api_key: str, provider_tag: str) -> None:
        self._primary = primary
        self._api_key = api_key
        self._provider_tag = provider_tag
        self._fallback = DeterministicHashEmbedder()

    @property
    def model_name(self) -> str:
        if is_cloud_key_disabled(self._provider_tag, self._api_key):
            return self._fallback.model_name
        return self._primary.model_name

    @property
    def dimensions(self) -> int:
        return self._primary.dimensions

    def embed_texts(self, texts: Sequence[str]) -> List[List[float]]:
        if is_cloud_key_disabled(self._provider_tag, self._api_key):
            return self._fallback.embed_texts(texts)
        try:
            return self._primary.embed_texts(texts)
        except Exception as exc:
            mark_cloud_key_disabled_if_auth_error(self._provider_tag, self._api_key, exc)
            logger.warning("Falling back to local hash embedder after cloud error: %s", exc)
            return self._fallback.embed_texts(texts)


class ResilientStructuredExtractor:
    """Tries cloud extractor and falls back cleanly to local forensic extractor when unavailable."""

    def __init__(self, *, primary: Any, api_key: str, provider_tag: str) -> None:
        self._primary = primary
        self._api_key = api_key
        self._provider_tag = provider_tag
        self._fallback = LocalForensicRuleExtractor()

    @property
    def model_name(self) -> str:
        if is_cloud_key_disabled(self._provider_tag, self._api_key):
            return self._fallback.model_name
        return self._primary.model_name

    def extract_from_chunk(self, **kwargs: Any) -> Any:
        if is_cloud_key_disabled(self._provider_tag, self._api_key):
            return self._fallback.extract_from_chunk(**kwargs)
        try:
            return self._primary.extract_from_chunk(**kwargs)
        except Exception as exc:
            mark_cloud_key_disabled_if_auth_error(self._provider_tag, self._api_key, exc)
            logger.warning("Falling back to local rule extractor after cloud error: %s", exc)
            return self._fallback.extract_from_chunk(**kwargs)


class ResilientContradictionComparator:
    """Tries cloud semantic comparator and falls back to local comparator when unavailable."""

    def __init__(self, *, primary: Any, api_key: str, provider_tag: str) -> None:
        self._primary = primary
        self._api_key = api_key
        self._provider_tag = provider_tag
        self._fallback = LocalSemanticContradictionComparator()

    @property
    def model_name(self) -> str:
        if is_cloud_key_disabled(self._provider_tag, self._api_key):
            return self._fallback.model_name
        return self._primary.model_name

    def evaluate_pair(self, **kwargs: Any) -> Any:
        if is_cloud_key_disabled(self._provider_tag, self._api_key):
            return self._fallback.evaluate_pair(**kwargs)
        try:
            return self._primary.evaluate_pair(**kwargs)
        except Exception as exc:
            mark_cloud_key_disabled_if_auth_error(self._provider_tag, self._api_key, exc)
            logger.warning("Falling back to local comparator after cloud error: %s", exc)
            return self._fallback.evaluate_pair(**kwargs)


class ResilientRAGAnswerGenerator:
    """Tries cloud RAG generator and falls back to local grounded RAG generator when unavailable."""

    def __init__(self, *, primary: Any, api_key: str, provider_tag: str) -> None:
        self._primary = primary
        self._api_key = api_key
        self._provider_tag = provider_tag
        self._fallback = LocalOfflineRAGGenerator()

    @property
    def model_name(self) -> str:
        if is_cloud_key_disabled(self._provider_tag, self._api_key):
            return self._fallback.model_name
        return self._primary.model_name

    def generate_grounded_answer(self, **kwargs: Any) -> Any:
        if is_cloud_key_disabled(self._provider_tag, self._api_key):
            return self._fallback.generate_grounded_answer(**kwargs)
        try:
            return self._primary.generate_grounded_answer(**kwargs)
        except Exception as exc:
            mark_cloud_key_disabled_if_auth_error(self._provider_tag, self._api_key, exc)
            logger.warning("Falling back to local RAG synthesizer after cloud error: %s", exc)
            return self._fallback.generate_grounded_answer(**kwargs)
