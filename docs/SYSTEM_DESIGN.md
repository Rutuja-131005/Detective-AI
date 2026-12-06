# AI Detective — System Design

**Version:** 1.0  
**Workspace:** `d:\Detective-AI`  
**Related Docs:** [`architecture.md`](file:///D:/Detective-AI/docs/architecture.md), [`TRD.md`](file:///D:/Detective-AI/docs/TRD.md), [`DATABASE_DESIGN.md`](file:///D:/Detective-AI/docs/DATABASE_DESIGN.md)

---

## 1. High-Level Target Architecture

The target system eliminates the current split-brain setup (where `server.ts` independently invokes Gemini without auth or DB persistence) and routes **all** live investigative operations through FastAPI and PostgreSQL/pgvector.

```mermaid
flowchart LR
    UI["Google Stitch React UI (frontend/src/*)"] -->|"Axios + JWT (/api/*)"| Proxy["Vite Dev Proxy / Reverse Proxy"]
    Proxy -->|"REST JSON + Multipart"| API["FastAPI Backend (backend/app/main.py)"]

    subgraph FastAPI ["FastAPI Modular Monolith"]
        Auth["Auth & RBAC (security.py)"]
        Cases["Cases / Suspects / Evidence Routes"]
        Ingest["Document Parser & Chunker"]
        Engine["AI Investigation Engine (InvestigationEngineInterface)"]
        Verify["Citation & Epistemic Validator"]
        Eval["Evaluation Runner (Isolated)"]
    end

    API --> Auth
    API --> Cases
    Cases --> Ingest
    Cases --> Engine
    Engine --> Verify

    Ingest -->|"Sanitized Blobs"| FS["File Storage (case_data/uploads)"]
    Ingest -->|"Chunks + Embeddings"| PG[("PostgreSQL 16 + pgvector")]
    Verify -->|"Claims / Events / Contradictions / Reports"| PG
    Engine -->|"Structured JSON Calls"| LLM["Gemini API (LLM + Embeddings)"]
    Eval -->|"Reads Answer Keys Only"| EvalDB[("evaluation.* Schema")]
```

---

## 2. Subsystems & Component Responsibilities

### 2.1 Frontend Layer (`frontend/src/`)
- **Routing & Guards:** `App.tsx`, `WorkspaceGuard.tsx`, `AuthView.tsx` manage JWT authentication (`useAuth.tsx`) and expired-session recovery (`AUTH_EXPIRED_EVENT` in `apiClient.ts`).
- **Workspace State:** `useInvestigationWorkspace.tsx` separates `dataMode === 'live'` (PostgreSQL via `backendApi.ts`) from `dataMode === 'demo'` (`seedCases.ts` offline sandbox).
- **Required Integration Cleanup:**
  - Replace `investigationApi.ts` calls inside `useInvestigationWorkspace.tsx` and `ReinvestigationView.tsx` with `backendApi.ts` calls targeting FastAPI `/investigations`, `/connections`, and `/reinvestigations`.
  - Add status polling in `useInvestigationWorkspace.tsx` when `InvestigationSession.status` is `PENDING` or `RUNNING`.
  - Populate `connections` and `importantFindings` in `mappers.ts` from real backend endpoints instead of hardcoded `[]`.

### 2.2 API & Security Layer (`backend/app/api/`, `backend/app/core/`)
- All endpoints under `/api` enforce JWT Bearer auth (`get_current_user`) and case ownership/role checks (`require_case_access`).
- `logout` persists the revoked JWT `jti` + expiry into a `revoked_tokens` table instead of process memory.

### 2.3 Evidence Ingestion & Provenance Pipeline (`backend/app/services/`)
1. **Upload Validation (`storage_service.py`):** Extension allowlist (`.txt`, `.md`, `.log`, `.csv`, `.json`, `.eml`, `.pdf`, `.docx`), MIME/magic-byte check, max size guard (`413`), non-empty guard (`400`), SHA-256 deduplication (`409` per case), UUID-prefixed safe path storage.
2. **Format-Specific Extraction (`parser_service.py` — to implement):**
   - Produces canonical plain text plus a list of structured `ExtractedSegment(text, source_locator)` blocks (page/paragraph/row/header+body offsets).
   - Stores extracted text on `EvidenceDocument.extracted_text` with `ingestion_status` (`PARSED`, `OCR_REQUIRED`, `FAILED`).
3. **Chunking & Embedding (`chunking_service.py` — to implement):**
   - Splits `ExtractedSegment` items into overlapping chunks preserving `start_offset`, `end_offset`, and `source_locator` JSON.
   - Generates embeddings via configured embedding provider and stores `EvidenceChunk` rows in PostgreSQL/pgvector.

### 2.4 AI Investigation Pipeline (`InvestigationEngineInterface`)
Replaces `PendingInvestigationEngine` with `GeminiInvestigationEngine` (plus `DeterministicTestEngine` for offline/unit testing):

```mermaid
flowchart TD
    S["Start Investigation / Reinvestigation"] --> P1["1. Load Parsed Evidence & Chunks"]
    P1 --> P2["2. Claim & Entity Extraction (Temp=0.1)"]
    P2 --> V1["Grounding Check: Verify document_id + locator"]
    V1 --> P3["3. Timeline Assembly & Event Linking"]
    P3 --> P4["4. Cross-Document Contradiction Scan"]
    P4 --> P5["5. Suspect Motive / Opportunity / Alibi Scoring"]
    P5 --> P6["6. Report Version Synthesis + Confidence"]
    P6 --> P7["7. Persist Graph + Version + Audit History"]
```

#### Pipeline Guardrails
- **Strict Epistemic Labeling:** Every model-extracted item is saved with `is_ai_generated=True` and `epistemic_status` limited to `EXTRACTED_CLAIM`, `ASSUMPTION`, `HYPOTHESIS`, or `SPECULATION`. Database `CHECK` constraints reject any AI attempt to write `VERIFIED_OBSERVATION` or `ORIGINAL_SOURCE`.
- **Citation Verification Pass:** Before persisting an `EvidenceClaim`, `QAEvidenceCitation`, or `ReportEvidenceReference`, the validator checks that every referenced `evidence_id` belongs to the active `case_id` and matches existing chunks/text. Unsupported statements are flagged or downgraded to `SPECULATION`.
- **Token/Context Budget Management:** Extraction runs per-document or per-batch of chunks with structured JSON outputs; cross-document contradiction detection operates over compact normalized `EvidenceClaim` records + targeted vector retrieval rather than stuffing unlimited raw files into one prompt.

### 2.5 RAG Follow-Up Q&A Engine
1. Investigator submits question to `POST /api/cases/{case_id}/investigations/{session_id}/questions`.
2. Retriever fetches top-$K$ `EvidenceChunk` records via pgvector cosine distance + top matching `EvidenceClaim` / `Contradiction` records scoped to `case_id`.
3. Prompt instructs model to return strict 3-bucket JSON:
   - `verified_facts` (strictly grounded verbatim/direct citations; prefers human-verified observations & source records; distinguishes observed source data from unverified claims)
   - `assumptions_and_gaps` (explicit unknowns, sensor blackouts, missing logs)
   - `speculation` (explicitly marked hypotheses only)
   - `citations` (`[{evidence_id, claim_id, quote, source_locator}]`)
4. Persists `InvestigationQA` and `QAEvidenceCitation` rows; UI renders the 3 epistemic cards cleanly in `InvestigationChatView`.

### 2.6 Reinvestigation Delta Engine
1. Triggered when new evidence (`EV-new`) is added to a case with an existing `ReportVersion` (`vN`).
2. Indexes and extracts claims/entities for only the newly added (or changed) evidence documents first, then queries existing claims, suspects, events, and contradictions for conflicts or corroboration.
3. Computes an explicit delta artifact:
   - New relationships / entity edges
   - Newly detected or strengthened/resolved contradictions
   - Updated suspect alibi statuses & confidence shifts
   - Revised report summary & hypothesis
4. Persists a new `ReportVersion` (`vN+1`) linked via `InvestigationAuditHistory` and diff metadata so `v1.0` remains immutable for audit inspection.

### 2.7 Isolated Evaluation Subsystem (`evaluation` schema)
- `eval_benchmarks`, `eval_answer_keys`, and `eval_runs` reside in PostgreSQL schema `evaluation` with **zero foreign keys** to `public.*`.
- Investigation services only connect with read/write scope limited to `public.*` operational case records; the evaluation runner CLI/service runs separately post-investigation to score precision, recall, timeline order, citation validity, epistemic separation, and reinvestigation deltas against `evaluation/rubric.json`.
