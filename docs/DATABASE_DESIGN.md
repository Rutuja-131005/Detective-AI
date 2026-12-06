# AI Detective — Database Design

**Version:** 1.0  
**Engine:** PostgreSQL 16 + `pgvector` (SQLAlchemy 2.0 + Alembic)  
**Detailed Schema & ER Diagram:** [`database-architecture.md`](file:///D:/Detective-AI/docs/database-architecture.md), [`er-diagram.mmd`](file:///D:/Detective-AI/docs/er-diagram.mmd)

---

## 1. Schema Inventory (23 Existing Tables)

### 1.1 `public` Schema — Operational Investigation Data (20 Tables)

| Domain | Tables | Key Responsibility & Provenance |
| --- | --- | --- |
| **Access & Audit** | `users`, `cases`, `investigation_audit_history` | User RBAC (`INVESTIGATOR`, `REVIEWER`, `ADMIN`), case ownership (`owner_id`), case counters/status, immutable audit log linked to `session_id` and `report_version_id`. |
| **Suspects** | `suspects` | Tracks bio, motive, opportunity, alibi summary/status, supporting/opposing summaries, explainable confidence assessment, soft deletion (`deleted_at`). |
| **Evidence & Vector Store** | `evidence_documents`, `evidence_chunks` | Original file path/SHA-256 checksum/extracted text (`evidence_documents`) and chunked spans with `source_locator` JSONB + `embedding` vector (`evidence_chunks`). |
| **Epistemic Claims & Graph** | `evidence_claims`, `extracted_entities`, `claim_entity_mentions`, `entity_relationships` | Atomic claims with strict `epistemic_status`, `source_locator`, `is_ai_generated`, `human_verified_by_id`; extracted entity nodes and source-cited directed graph edges. |
| **Timeline** | `events`, `event_claim_supports` | Chronological events (`timestamp_start`, `timestamp_end`, `verification_status`) backed by M:N supporting `evidence_claims`. |
| **Contradictions** | `contradictions`, `contradiction_claims` | Conflicting assertions linked to >=2 `evidence_claims` (`CLAIM_A` / `CLAIM_B` / `CORROBORATING`), verification status (`PENDING`, `CONFIRMED`, `DISMISSED`, `NEEDS_REVIEW`), investigator notes. |
| **Investigations & RAG Q&A** | `investigation_sessions`, `investigation_qas`, `qa_evidence_citations` | Versioned investigation runs (`session_version`, `trigger_type`, `status`, `triggered_by_evidence_id`), Q&A turns separating verified facts / assumptions / speculation, and exact chunk/claim citations. |
| **Reports** | `investigation_reports`, `report_versions`, `report_evidence_references` | Case dossiers, immutable version snapshots (`v1.0`, `v1.1`), confidence rationale, hypothesis/counter-evidence, and cited evidence/claim references. |

### 1.2 `evaluation` Schema — Isolated Benchmark Data (3 Tables)
- `eval_benchmarks`: Benchmark definitions (`CASE-001`, `CASE-002`, `CASE-003`, difficulty, rubric weights).
- `eval_answer_keys`: True culprit, mechanism, mandatory contradictions, expected timeline invariants (isolated from `public` via separate PostgreSQL schema with zero FKs to `public`).
- `eval_runs`: Scored evaluation metrics, false-certainty penalty counts, and regression diffs per engine version/model.

---

## 2. Epistemic Integrity & Provenance Enforcement

1. **PostgreSQL `CHECK` Constraints on `evidence_claims`:**
   - `ck_claims_human_verified_not_ai`: forbids `human_verified_by_id IS NOT NULL AND is_ai_generated = TRUE`.
   - `ck_claims_original_not_ai`: forbids `epistemic_status = 'ORIGINAL_SOURCE' AND is_ai_generated = TRUE`.
   - `ck_claims_verified_requires_human`: requires `human_verified_by_id IS NOT NULL` whenever `epistemic_status = 'VERIFIED_OBSERVATION'`.
2. **Traceability to Source Span:**
   - Every `evidence_claims`, `evidence_chunks`, and `qa_evidence_citations` record retains `source_locator` JSONB (page/paragraph/row/line offsets + excerpt), enabling click-to-highlight verification in `EvidenceExplorerView`.
3. **Traceability of New Evidence & Reinvestigation:**
   - `evidence_documents.uploaded_in_session_id` records which investigation version introduced new files.
   - `investigation_sessions.triggered_by_evidence_id` links delta runs directly to newly uploaded evidence.
   - `report_versions` preserve prior versions untouched while appending new version rows.

---

## 3. Planned Schema Migrations (Next Milestones)

The initial Alembic migration (`20261204_0001`) establishes all 23 tables. The following incremental migrations are planned to close identified technical debt:

| Planned Migration | Change | Rationale |
| --- | --- | --- |
| **20261205_0002** | Add `revoked_tokens` (`jti` PK, `expires_at` indexed) | Fixes technical debt where logout state in `_REVOKED_TOKENS` is lost on FastAPI restart/multi-worker deployment. |
| **20261205_0003** | Add `evidence_documents.ingestion_status` & `ingestion_error`; verify `evidence_chunks.embedding` vector dimension matches active Gemini embedding model + add pgvector HNSW index (`vector_cosine_ops`) | Tracks PDF/DOCX/EML/OCR parse health cleanly and enables sub-50ms vector similarity search on PostgreSQL. |
| **20261205_0004** | Add `investigation_sessions.progress_stage`, `progress_percent`, `result_delta_json` (JSONB) & `report_versions.parent_version_id`, `delta_summary_json` | Supports asynchronous investigation progress polling and structured v1 -> v2 delta diffs for `ReinvestigationView`. |
| **20261205_0005** | Seed/sync benchmark metadata for `CASE-003` (Vespera Observatory Vault) alongside `CASE-001` and `CASE-002` in `evaluation.*` | Ensures all three required fictional cases are represented identically across operational seeds and evaluation ground truth. |

---

## 4. Operational Data Lifecycle & Soft Deletion

- `cases`, `suspects`, `evidence_documents`, and `events` use `deleted_at` soft deletion so audit trails and historical `ReportVersion` citations never break due to missing FK parents.
- **Physical Storage Purge Policy (Technical Debt Item):** Add an asynchronous cleanup utility/command that removes unreferenced files under `case_data/uploads` only after a configurable retention period following permanent case purge.
