# AI Detective — Relational Database Architecture & Schema Specification

## 1. Design Principles & Epistemic Integrity

AI Detective is a forensic investigation platform built on **PostgreSQL 16 + pgvector** and **SQLAlchemy 2.0**. Unlike standard RAG apps that collapse retrieved chunks and LLM outputs into undifferentiated text, this database enforces **epistemic provenance**, **chain-of-custody**, and **non-accusatory objectivity** directly in the relational schema.

### Epistemic Classification Model

Every analytical record distinguishes six epistemic states via `epistemic_category`:

1. **`ORIGINAL_SOURCE`**: Immutable raw source bytes, verbatim text (`evidence_documents.raw_content`, `evidence_documents.raw_lines`), chunk slices (`evidence_chunks.chunk_text`), and verbatim quotes (`evidence_claims.source_excerpt`).
2. **`EXTRACTED_CLAIM`**: A discrete proposition parsed or extracted from a source artifact (`evidence_claims`), always anchored to an `evidence_document_id` and structured location (`source_page`, `source_paragraph`, `source_row`, `source_line_start`/`end`, `source_char_start`/`end`, `source_location_label`).
3. **`VERIFIED_OBSERVATION`**: A proposition independently corroborated and explicitly promoted by an authenticated human investigator (`human_verified_by_id IS NOT NULL`).
4. **`ASSUMPTION`**: An unverified premise or evidentiary gap explicitly surfaced during analysis (e.g., *"Badge possession does not prove physical identity without visual corroboration"*).
5. **`HYPOTHESIS`**: A testable investigative explanation synthesized from claims and observations, open to falsification by counter-evidence.
6. **`SPECULATION`**: Low-confidence exploratory possibilities quarantined from factual findings.

### Database-Level Anti-Hallucination Guardrails

- **AI-Generated Content Cannot Become Verified Fact**: `CHECK` constraints on `evidence_claims`, `extracted_entities`, `events`, `entity_relationships`, and `contradictions` enforce:
  ```sql
  NOT (is_ai_generated = true AND epistemic_category IN ('ORIGINAL_SOURCE', 'VERIFIED_OBSERVATION'))
  ```
- **Human Sign-Off Required for Verified Observations**: Promoting an `EvidenceClaim` to `VERIFIED_OBSERVATION` requires `human_verified_by_id IS NOT NULL` at the SQL constraint level.
- **Structured Epistemic Columns in Q&A and Reports**: `investigation_qas` and `report_versions` store separate columns for `verified_observations`, `extracted_claims_summary`, `assumptions`, `hypotheses`, and `speculation` rather than a single unstructured answer blob.
- **Evaluation Answer-Key Isolation**: Benchmark answer keys live in a separate PostgreSQL schema (`evaluation`) with **zero foreign keys** to or from operational tables in `public`, preventing leakage into investigation queries, embeddings, or cascades.

---

## 2. Table-by-Table Architecture

### Operational Schema (`public`)

| # | Table | Purpose & Integrity Rules |
| --- | --- | --- |
| 1 | `users` | Investigator, analyst, reviewer, and admin accounts. Enforces unique `email` and `username`, role check constraint, timestamps, and soft delete (`deleted_at`). |
| 2 | `cases` | Top-level investigation dossier owned by a `User` (`owner_id` FK `RESTRICT`). Tracks `difficulty`, `status`, `extraction_progress` (0–100 check), `current_report_version_id`, timestamps, and soft delete. |
| 3 | `suspects` | Persons of interest within a `Case` (`case_id` FK `CASCADE`), optionally linked to a canonical `ExtractedEntity` (`entity_id`). Tracks alibi status, risk label, and investigative notes. Unique `(case_id, name)`. |
| 4 | `evidence_documents` | Primary source artifacts (`ORIGINAL_SOURCE`) with `raw_content`, `raw_lines`, `source_uri`, `source_sha256` integrity hash (unique per case when non-null), `ingested_by_id`, and traceability to `introduced_in_session_id` and `introduced_in_report_version_id` for reinvestigation deltas. |
| 5 | `evidence_claims` | Discrete claims extracted from a single `EvidenceDocument` (`evidence_document_id` FK `CASCADE`). Enforces at least one source locator (`source_page`, `source_paragraph`, `source_row`, `source_line_start`, `source_char_start`, or non-empty `source_location_label`) plus epistemic check constraints preventing unverified AI facts. |
| 6 | `extracted_entities` | Canonical entities (`PERSON`, `ORGANIZATION`, `LOCATION`, `DEVICE`, `BADGE_OR_CREDENTIAL`, `DOCUMENT_ARTIFACT`, etc.) deduplicated per case via `uq_entities_case_type_norm (case_id, entity_type, normalized_name)`. |
| 6a | `claim_entity_mentions` | Association table enabling **M:N** mapping between `evidence_claims` and `extracted_entities` with `mention_role` (`SUBJECT`, `ACTOR`, `LOCATION`, `INSTRUMENT`, etc.). |
| 7 | `events` | Chronological timeline events (`case_id` FK `CASCADE`), optionally linked to `actor_entity_id`, `location_entity_id`, and `primary_evidence_id`. Tracks UTC `occurred_at`, display labels, verification status, and epistemic guardrails. |
| 7a | `event_claim_supports` | Association table enabling **M:N** mapping so **one event can be supported by multiple evidence claims** with `support_role` (`PRIMARY`, `CORROBORATING`, `CONTEXTUAL`, `DISPUTING`). |
| 8 | `entity_relationships` | Typed directed graph edges (`source_entity_id` -> `target_entity_id`) grounded to optional `supporting_claim_id` and `supporting_evidence_id`. Enforces `source_entity_id <> target_entity_id` (no self-loops) and epistemic guardrails. |
| 9 | `contradictions` | Objective discrepancy records requiring **two distinct conflicting claims** via non-null `primary_claim_id` and `conflicting_claim_id` (`CHECK (primary_claim_id <> conflicting_claim_id)`), plus status, severity, and review sign-off. |
| 9a | `contradiction_claims` | Association table supporting 3+ conflicting claims per contradiction (`claim_side`: `CLAIM_A`, `CLAIM_B`, `ADDITIONAL`). |
| 10 | `investigation_sessions` | Bounded investigation or interactive Q&A sessions (`case_id` FK `CASCADE`, `started_by_id` FK `RESTRICT`), optionally anchored to a `baseline_report_version_id`. |
| 11 | `investigation_qas` | Sequential Q&A turns within an `InvestigationSession` (`uq_qa_session_turn (session_id, turn_index)`), storing separated `verified_observations`, `extracted_claims_summary`, `assumptions`, `hypotheses`, and `speculation`. |
| 11a | `qa_evidence_citations` | Normalized **M:N** link from `investigation_qas` to `evidence_documents` and `evidence_claims`, recording which epistemic section cited each source. |
| 12 | `investigation_reports` | Logical report header per case (`case_id` FK `CASCADE`), tracking workflow `status`, `latest_version_number`, and `active_version_id`. |
| 13 | `report_versions` | **Immutable** versioned report snapshots (`v1.0`, `v2.0`, ...) with `parent_version_id` lineage for reinvestigation diffs, separated epistemic sections, and human reviewer approval metadata. Unique `(report_id, version_number)`. |
| 13a | `report_evidence_references` | Association table enabling **one report version to reference multiple evidence documents and claims** with `citation_role` (`SUPPORTING`, `COUNTER_EVIDENCE`, `CONTEXTUAL`, `DELTA_NEW_EVIDENCE`). |
| 14 | `evidence_chunks` | Source-offset-tracked text slices (`source_page`, `source_line_start`/`end`, `source_char_start`/`end`) and `pgvector` `VECTOR(768)` embeddings (`JSON` fallback on SQLite). Unique `(evidence_document_id, chunk_index)`. |
| 15 | `investigation_audit_history` | **Append-only** immutable audit log capturing actor, session, report version, action, target entity, `before_state`/`after_state`, and timestamp (`created_at`). |

### Isolated Evaluation Schema (`evaluation`)

| # | Table | Purpose & Isolation Rules |
| --- | --- | --- |
| 16 | `evaluation.eval_benchmarks` | Synthetic evaluation prompts referencing `benchmark_case_ref` as an unlinked string (no FK to `public.cases`). |
| 17 | `evaluation.eval_answer_keys` | Ground-truth culprit, `expected_citations`, `must_note_gaps`, `expected_contradictions`, and `forbidden_conclusions`. Isolated in `evaluation` schema with zero FKs to operational tables. |
| 18 | `evaluation.eval_runs` | Automated rubric evaluation scores (`citation_grounding_score`, `epistemic_separation_score`, `objectivity_score`, `contradiction_recall_score`) referencing `evaluated_case_ref` and `evaluated_target_ref` as unlinked audit strings. |

---

## 3. Key Cardinality & Traceability Summary

- **User -> Cases**: `1:N` (`cases.owner_id -> users.id`)
- **Case -> Suspects**: `1:N` (`suspects.case_id -> cases.id`)
- **Case -> Evidence Documents**: `1:N` (`evidence_documents.case_id -> cases.id`)
- **Evidence Document -> Evidence Claims**: `1:N` (`evidence_claims.evidence_document_id -> evidence_documents.id`)
- **Evidence Document -> Evidence Chunks**: `1:N` (`evidence_chunks.evidence_document_id -> evidence_documents.id`)
- **Evidence Claims <-> Extracted Entities**: `M:N` (`claim_entity_mentions`)
- **Events <-> Evidence Claims**: `M:N` (`event_claim_supports`)
- **Extracted Entities <-> Extracted Entities**: `M:N` (`entity_relationships`, optionally backed by `supporting_claim_id`)
- **Contradictions -> Evidence Claims**: `>= 2` required (`primary_claim_id`, `conflicting_claim_id` with `!=` check) + `M:N` (`contradiction_claims`)
- **Investigation Session -> Investigation Q&As**: `1:N` (`investigation_qas.session_id -> investigation_sessions.id`)
- **Investigation Report -> Report Versions**: `1:N` (`report_versions.report_id -> investigation_reports.id`)
- **Report Versions <-> Evidence Documents / Claims**: `M:N` (`report_evidence_references`)
- **New Evidence -> Case & Investigation/Report Version**: `evidence_documents.case_id`, `evidence_documents.introduced_in_session_id`, `evidence_documents.introduced_in_report_version_id`

---

## 4. Entity-Relationship Diagram

```mermaid
erDiagram
    USERS ||--o{ CASES : owns
    USERS ||--o{ EVIDENCE_DOCUMENTS : ingests
    USERS ||--o{ EVIDENCE_CLAIMS : verifies
    USERS ||--o{ INVESTIGATION_SESSIONS : starts
    USERS ||--o{ INVESTIGATION_QAS : asks
    USERS ||--o{ INVESTIGATION_REPORTS : creates
    USERS ||--o{ REPORT_VERSIONS : authors
    USERS ||--o{ INVESTIGATION_AUDIT_HISTORY : records

    CASES ||--o{ SUSPECTS : has
    CASES ||--o{ EVIDENCE_DOCUMENTS : contains
    CASES ||--o{ EVIDENCE_CLAIMS : aggregates
    CASES ||--o{ EXTRACTED_ENTITIES : indexes
    CASES ||--o{ EVENTS : sequences
    CASES ||--o{ ENTITY_RELATIONSHIPS : maps
    CASES ||--o{ CONTRADICTIONS : flags
    CASES ||--o{ INVESTIGATION_SESSIONS : runs
    CASES ||--o{ INVESTIGATION_REPORTS : publishes
    CASES ||--o{ INVESTIGATION_AUDIT_HISTORY : audits

    EVIDENCE_DOCUMENTS ||--o{ EVIDENCE_CHUNKS : splits_into
    EVIDENCE_DOCUMENTS ||--o{ EVIDENCE_CLAIMS : produces
    EVIDENCE_CHUNKS ||--o{ EVIDENCE_CLAIMS : anchors

    EVIDENCE_CLAIMS ||--o{ CLAIM_ENTITY_MENTIONS : references
    EXTRACTED_ENTITIES ||--o{ CLAIM_ENTITY_MENTIONS : mentioned_in
    EXTRACTED_ENTITIES ||--o{ SUSPECTS : canonicalizes

    EXTRACTED_ENTITIES ||--o{ ENTITY_RELATIONSHIPS : source_of
    EXTRACTED_ENTITIES ||--o{ ENTITY_RELATIONSHIPS : target_of
    EVIDENCE_CLAIMS ||--o{ ENTITY_RELATIONSHIPS : supports

    EVENTS ||--o{ EVENT_CLAIM_SUPPORTS : supported_by
    EVIDENCE_CLAIMS ||--o{ EVENT_CLAIM_SUPPORTS : supports

    EVIDENCE_CLAIMS ||--o{ CONTRADICTIONS : primary_claim
    EVIDENCE_CLAIMS ||--o{ CONTRADICTIONS : conflicting_claim
    CONTRADICTIONS ||--o{ CONTRADICTION_CLAIMS : includes
    EVIDENCE_CLAIMS ||--o{ CONTRADICTION_CLAIMS : conflicts_in

    INVESTIGATION_SESSIONS ||--o{ INVESTIGATION_QAS : contains
    INVESTIGATION_SESSIONS ||--o{ EVIDENCE_DOCUMENTS : introduces
    INVESTIGATION_QAS ||--o{ QA_EVIDENCE_CITATIONS : cites
    EVIDENCE_DOCUMENTS ||--o{ QA_EVIDENCE_CITATIONS : cited_by_qa

    INVESTIGATION_REPORTS ||--o{ REPORT_VERSIONS : snapshots
    REPORT_VERSIONS ||--o{ REPORT_VERSIONS : evolves_from
    REPORT_VERSIONS ||--o{ EVIDENCE_DOCUMENTS : introduces_version
    REPORT_VERSIONS ||--o{ REPORT_EVIDENCE_REFERENCES : references
    EVIDENCE_DOCUMENTS ||--o{ REPORT_EVIDENCE_REFERENCES : cited_in_report
    EVIDENCE_CLAIMS ||--o{ REPORT_EVIDENCE_REFERENCES : cited_claim

    EVAL_BENCHMARKS ||--|| EVAL_ANSWER_KEYS : isolated_key
    EVAL_BENCHMARKS ||--o{ EVAL_RUNS : scores
```
