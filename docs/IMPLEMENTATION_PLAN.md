# AI Detective — Phased Implementation Plan

**Version:** 1.0  
**Workspace:** `d:\Detective-AI`  
**Rules:** Reuse existing FastAPI/SQLAlchemy/Stitch foundation; zero duplicate modules; pay down technical debt systematically; validate every milestone with concrete acceptance criteria.

---

## Completed Foundation Baseline (M0 — Done)

- **M0.1 Database Architecture:** 23 SQLAlchemy tables (`public` + isolated `evaluation`), epistemic `CHECK` constraints, Alembic initial migration (`20261204_0001`), idempotent dev seed, 9 DB/migration tests passing on SQLite.
- **M0.2 FastAPI REST Layer:** Auth, Cases, Suspects, Multi-file Evidence Upload/Download/Content, Investigation Sessions/Q&A (`PendingInvestigationEngine` stub), Timeline, Contradictions, Reports + Export, 11 API tests passing.
- **M0.3 Stitch Frontend Integration:** Centralized `apiClient.ts` + `backendApi.ts`, JWT Auth (`useAuth.tsx`), `WorkspaceGuard.tsx`, Live vs Demo mode separation (`useInvestigationWorkspace.tsx`), `StatusFeedback.tsx`, `npm test` (9 tests) & `vite build` passing.

---

## Upcoming Milestones (M1 – M8)

### Milestone M1: Environment Hardening, Persistent Revocation & Benchmark Reconciliation
- **Scope:**
  - Verify live PostgreSQL 16 + `pgvector` container (`docker-compose.yml`), install `psycopg[binary]` & `pgvector` in backend environment, and run full Alembic + Pytest suite against PostgreSQL.
  - Add Alembic migration for `revoked_tokens` table replacing in-memory `_REVOKED_TOKENS` in `backend/app/core/security.py`; enforce production secret check in `config.py`.
  - Reconcile `case_data/sample_cases/blackwood_sample.json` drift with `frontend/src/data/seedCases.ts` `CASE-002`, and complete backend seed + `evaluation/benchmark_cases.json` parity for all 3 cases (`CASE-001`, `CASE-002`, `CASE-003`).
- **Dependencies:** Docker Desktop / PostgreSQL 16 (`pgvector`), backend virtualenv.
- **Acceptance Criteria:**
  1. `alembic upgrade head` & `python -m pytest -v` pass with zero failures against live PostgreSQL + `pgvector`.
  2. Logged-out JWT remains rejected (`401`) after restarting the FastAPI process.
  3. All 3 fictional cases exist cleanly in dev seed data and isolated `evaluation` benchmark fixtures.

### Milestone M2: Multi-Format Document Ingestion, Provenance & Vector Indexing
- **Scope:**
  - Implement `parser_service.py` supporting `.txt`, `.md`, `.log`, `.csv`, `.json`, `.eml`, `.pdf` (`pypdf`/`pdfplumber`), and `.docx` (`python-docx`) with exact `source_locator` JSON spans + `OCR_REQUIRED` flag for scanned PDFs.
  - Align `EvidenceUploadView.tsx` allowed extensions (`.eml`, `.docx` added) with backend `storage_service.py` and add magic-byte MIME validation.
  - Implement `chunking_service.py` + embedding client to populate `evidence_chunks` (`pgvector` HNSW index via Alembic migration) upon upload.
- **Dependencies:** M1, `pypdf`, `python-docx`, embedding model key (`GEMINI_API_KEY`) + mock embedder for offline tests.
- **Acceptance Criteria:**
  1. Uploading `.csv`, `.json`, `.eml`, `.pdf`, and `.docx` populates `evidence_documents.extracted_text` and indexed `evidence_chunks` with valid `source_locator` spans.
  2. Duplicate SHA-256 upload returns `409`; corrupted/disallowed binary masquerading as `.txt` fails magic-byte check with `400`/`415`.
  3. pgvector cosine retrieval returns top-$K$ chunks strictly filtered to `case_id` (`deleted_at IS NULL`).

### Milestone M3: AI Investigation Core — Claim, Entity, Timeline & Graph Extraction
- **Scope:**
  - Implement `GeminiInvestigationEngine` (plus `DeterministicTestEngine`) behind `InvestigationEngineInterface` (`backend/app/services/ai_engine.py`), retiring `server.ts` `/api/evidence/extract` duplication.
  - Extract atomic `EvidenceClaim` rows (`is_ai_generated=True`, `epistemic_status=EXTRACTED_CLAIM`), `ExtractedEntity` nodes, `ClaimEntityMention`, `EntityRelationship` edges, and chronological `Event` + `EventClaimSupport` rows via background task execution.
  - Add FastAPI endpoints `GET /api/cases/{case_id}/connections` & `GET /api/cases/{case_id}/findings` and wire `mappers.ts` so `EvidenceConnectionsView` and `CaseDetailsView` render live DB data.
- **Dependencies:** M2, `google-genai` SDK.
- **Acceptance Criteria:**
  1. Every generated `EvidenceClaim` and `Event` references >=1 valid `evidence_id` & `source_locator` in the same case (`0` orphan claims).
  2. DB constraints verify zero AI records are labeled `ORIGINAL_SOURCE` or `VERIFIED_OBSERVATION`.
  3. `TimelineView` and `EvidenceConnectionsView` render live API entities/edges/events cleanly in Live mode.

### Milestone M4: Automated Contradiction Detection & Suspect Assessment Engine
- **Scope:**
  - Implement cross-document contradiction scanner populating `Contradiction` + `ContradictionClaim` (`>= 2` conflicting claims per contradiction) with severity (`CRITICAL`, `HIGH`, `MEDIUM`, `LOW`) and explanation.
  - Implement suspect analysis updater scoring motive, opportunity, alibi status (`Verified`/`Disputed`/`Invalidated`/`Pending`), supporting/opposing evidence citations, and explainable confidence rationales.
  - Connect background investigation progress polling (`PENDING -> RUNNING -> COMPLETED` with stage percentages) in `useInvestigationWorkspace.tsx`.
- **Dependencies:** M3.
- **Acceptance Criteria:**
  1. Running investigation on `CASE-001` flags `CTR-001` (`JW-204`); `CASE-002` flags `CTR-007` (`MC-04`); `CASE-003` flags `CTR-014` (`HS-09` vs `QUARTERS-WS-04`).
  2. Investigator can verify/dismiss contradictions and add notes in `ContradictionCenterView`, persisting across reload.
  3. Frontend displays live running progress instead of static `PENDING_AI_ENGINE` placeholder once engine finishes.

### Milestone M5: Grounded RAG Follow-Up Q&A & Epistemic Verification
- **Scope:**
  - Replace pending Q&A handler with scoped hybrid retriever (`evidence_chunks` pgvector + `evidence_claims` + `contradictions`) + 3-bucket structured output (`verified_facts`, `assumptions_and_gaps`, `speculation`, `citations`).
  - Implement citation validation guard verifying every cited `evidence_id`/`claim_id` exists inside the target case before storing `InvestigationQA` and `QAEvidenceCitation`.
- **Dependencies:** M3, M4.
- **Acceptance Criteria:**
  1. Submitting a follow-up question in `InvestigationChatView` persists and renders separated Facts, Assumptions & Gaps, and Speculation cards with clickable citations resolving in `EvidenceExplorerView`.
  2. Questions about unrecorded windows (e.g., `CASE-003` 35-minute blackout) explicitly classify unknowns under `assumptions_and_gaps` rather than fabricating facts.

### Milestone M6: Report Synthesis, Reinvestigation Delta Engine & `server.ts` Cleanup
- **Scope:**
  - Implement `ReportSynthesizer` creating versioned `InvestigationReport`, `ReportVersion`, and `ReportEvidenceReference` rows with confidence score justification and Markdown/JSON export.
  - Implement `POST /api/cases/{case_id}/reinvestigations` performing incremental delta analysis on newly uploaded evidence, updating contradictions/suspect alibi statuses, creating immutable `ReportVersion` `v1.0 -> v1.1` diffs, and logging `InvestigationAuditHistory` + `GET /api/cases/{case_id}/audit`.
  - Wire `ReinvestigationView`, `FinalReportView` version switching, and Dashboard live audit stream to FastAPI; remove legacy Gemini execution routes from `server.ts` and retire `investigationApi.ts`.
- **Dependencies:** M4, M5.
- **Acceptance Criteria:**
  1. Uploading `EV-315` (`Quarters_WS04_CronDump.txt`) into `CASE-003` after `v1.0` and triggering reinvestigation produces `v1.1`, shifts Solberg's alibi `Disputed -> Invalidated`, and preserves `v1.0` intact.
  2. Zero AI calls execute through `server.ts`; all `/api/*` requests authenticate via FastAPI JWT.

### Milestone M7: Automated 3-Case Evaluation Harness & Epistemic Regression Suite
- **Scope:**
  - Build isolated `backend/app/evaluation/runner.py` executing investigations against `CASE-001`, `CASE-002`, and `CASE-003` without `evaluation.*` visibility, scoring results against `evaluation.eval_answer_keys` and `evaluation/rubric.json`, and saving `eval_runs`.
  - Add soft-deleted physical file purge maintenance command + Vite build chunk optimization (`>500 kB` warning cleanup).
- **Dependencies:** M6.
- **Acceptance Criteria:**
  1. Evaluation runner executes all 3 benchmark cases and scores `>= 85%` weighted rubric accuracy with `0` epistemic boundary violations.
  2. `evaluation.*` isolation test confirms investigation engine DB queries never access `evaluation` tables.

### Milestone M8: Full-Stack Playwright E2E Verification & Production Readiness
- **Scope:**
  - Expand Vitest coverage across remaining Stitch workspace views (`TimelineView`, `ContradictionCenterView`, `EvidenceConnectionsView`, `InvestigationChatView`, `FinalReportView`, `ReinvestigationView`).
  - Add Playwright E2E suite exercising auth -> upload -> investigate -> verify contradiction -> Q&A -> report -> reinvestigate against Dockerized PostgreSQL + FastAPI + React build.
- **Dependencies:** M7.
- **Acceptance Criteria:**
  1. Pytest suite (PostgreSQL + `pgvector`), Vitest suite, `tsc --noEmit`, Vite build, and Playwright E2E suite all pass cleanly on clean checkout.
  2. `docker-compose up` brings up the integrated full-stack platform cleanly with documented `.env.example` setup.
