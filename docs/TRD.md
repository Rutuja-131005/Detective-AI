# AI Detective — Technical Requirements Document (TRD)

**Version:** 1.0  
**Workspace:** `d:\Detective-AI`  
**Related Docs:** [`PRD.md`](file:///D:/Detective-AI/docs/PRD.md), [`SYSTEM_DESIGN.md`](file:///D:/Detective-AI/docs/SYSTEM_DESIGN.md), [`DATABASE_DESIGN.md`](file:///D:/Detective-AI/docs/DATABASE_DESIGN.md)

---

## 1. Current Technology Stack (Verified Baseline)

| Layer | Implemented Technologies | Notes / Observed State |
| --- | --- | --- |
| **Frontend** | React `19.x`, TypeScript, Vite `8.4`, Tailwind CSS v4 (`@theme` tokens in `frontend/src/styles/index.css`), React Router v7, Axios, Lucide icons, Vitest | Preserved Google Stitch UI; root `src/main.tsx` mounts `frontend/src/App.tsx`. `npm` requires `--legacy-peer-deps` locally due to `esbuild` 0.25 vs Vite 8.4 peer conflict. |
| **Primary Backend API** | Python `3.12+`, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic (`backend/migrations`), `bcrypt`, `python-jose` (HS256) | Serves `/api/auth`, `/api/cases`, `/suspects`, `/evidence`, `/investigations`, `/timeline`, `/contradictions`, `/reports`. AI layer is currently `PendingInvestigationEngine` stub. |
| **Database** | PostgreSQL 16 + `pgvector` (configured in `docker-compose.yml` & SQLAlchemy models) | Uses `public` (20 operational tables) and `evaluation` (3 isolated tables). Local Pytest suite currently runs on SQLite fallback because `psycopg` & `pgvector` packages and local Postgres are not installed. |
| **Legacy Preview Server** | Express (`server.ts`, port `3000`) + `@google/genai` (`gemini-4-hydrogen`) | Proxies `/api/auth` & `/api/cases` to FastAPI, **but** still hosts unauthenticated Gemini routes (`/api/evidence/extract`, `/api/investigate/*`) called by `frontend/src/services/investigationApi.ts`. |

---

## 2. Core Technical Requirements

### 2.1 Consolidate AI Execution Behind FastAPI (Eliminate Split-Brain Backend)
- Move all LLM orchestration out of `server.ts` and into a dedicated FastAPI service implementation behind `InvestigationEngineInterface` (`backend/app/services/ai_engine.py`).
- Configure Google Gemini SDK (`google-genai`) via backend Pydantic settings (`GEMINI_API_KEY`, `GEMINI_MODEL`), plus a deterministic `Mock/RuleBased` fallback mode for CI/offline tests.
- Deprecate `frontend/src/services/investigationApi.ts` and remove direct Gemini execution routes from `server.ts`, reducing `server.ts` strictly to static serving + `/api/*` reverse proxy (or serving directly via Vite/Nginx + FastAPI).

### 2.2 Multi-Format Document Parsing, Provenance & Chunking
- Supported extensions & parsers required in `backend/app/services/`:
  - `.txt`, `.md`, `.log`: UTF-8 normalized line-range / paragraph-index locators (`{"type": "line_range", "start_line": 12, "end_line": 18, "excerpt": "..."}`).
  - `.csv`: `csv.DictReader` row-index locators (`{"type": "csv_row", "row": 14, "columns": [...]}`).
  - `.json`: JSON path / record index locators (`{"type": "json_path", "path": "$.events[4]"}`).
  - `.eml`: Python stdlib `email.parser` extracting headers (`From`, `To`, `Date`, `Message-ID`, `Subject`) + body paragraph locators.
  - `.pdf`: `pypdf` / `pdfplumber` extracting per-page text with `{"type": "pdf_page", "page": 3, "paragraph": 2}` locators; flag image-only PDFs with `OCR_REQUIRED` warning rather than silent empty extraction.
  - `.docx`: `python-docx` extracting paragraph & table cell locators.
- Upload limits: Enforce configurable `MAX_UPLOAD_FILE_BYTES` (currently 10 MB), total per-case storage quota, SHA-256 checksum deduplication (`409 Conflict` per case), MIME magic-byte verification (in addition to extension/MIME header checks), and sandboxed path resolution (`target_path.resolve().is_relative_to(upload_root.resolve())`).
- Align frontend `EvidenceUploadView.tsx` `ALLOWED_EXTENSIONS` with backend `storage_service.py` (`.pdf,.txt,.csv,.json,.md,.log,.eml,.docx`).

### 2.3 Vector Indexing & Hybrid Retrieval (`pgvector`)
- Chunk extracted document text into overlapping semantic windows (~400–600 tokens, ~80-token overlap) retaining parent `source_locator` metadata inside `evidence_chunks`.
- Embed chunks using Gemini text embeddings (`embedding VECTOR(768)` or configured model dimension) and index via PostgreSQL HNSW (`vector_cosine_ops`) — note: update `EvidenceChunk.embedding` dimension in `backend/app/models/evidence.py` if embedding model differs from 1536, via an explicit Alembic migration.
- Retrieval pipeline combines pgvector cosine similarity + PostgreSQL full-text/keyword filtering scoped strictly by `case_id` (`deleted_at IS NULL`).

### 2.4 Security, Authentication & Access Control
- **Persistent JWT Revocation:** Replace in-memory `_REVOKED_TOKENS: set[str]` in `backend/app/core/security.py` with a `revoked_tokens` DB table (with `jti`, `expires_at` index, and cleanup) so logouts survive server restarts and multi-worker scaling.
- **Secret Hygiene:** Reject startup in non-dev environments (`ENV != development|test`) if `JWT_SECRET_KEY` matches the dev placeholder (`dev-only-insecure-secret-change-in-production-32bytes`).
- **RBAC Enforcement:** Continue enforcing `require_case_access(write=...)` on all case-scoped endpoints (`OWNER` full read/write, `ADMIN` full read/write, `REVIEWER` read-only) including new graph and reinvestigation endpoints.
- **Data Exposure:** Never return stack traces, raw LLM system prompts, or `evaluation.*` answer keys from `/api/*` endpoints.

### 2.5 Epistemic Integrity Constraints
- Maintain DB-level `CHECK` constraints on `evidence_claims` (`ck_claims_human_verified_not_ai`, `ck_claims_original_not_ai`, `ck_claims_verified_requires_human`).
- Structured LLM outputs must pass Pydantic schema validation verifying every cited `evidence_id` / `claim_id` belongs to the active `case_id`; ungrounded citations are rejected/retried or downgraded to `SPECULATION` with explicit warning flags.

### 2.6 Execution Model & Non-Functional SLAs
- **API Latency:** Standard CRUD queries < 200 ms p95; upload + synchronous text extraction < 3 s for files <= 10 MB.
- **Asynchronous Investigation Execution:** Long-running investigation and reinvestigation pipelines must execute as background jobs (FastAPI `BackgroundTasks` initially, clean adapter for Celery/ARQ worker later), updating `InvestigationSession.status` (`PENDING` -> `RUNNING` -> `COMPLETED` / `FAILED`) and progress stage (`INGESTING`, `EXTRACTING`, `TIMELINE`, `CONTRADICTIONS`, `SYNTHESIZING`) polled by the frontend via `GET /api/cases/{case_id}/investigations/{session_id}/status`.

---

## 3. Identified Technical Debt & Dependencies

### Technical Debt (Observed in Repository Audit)
1. **Split-Brain AI Backend:** `server.ts` hosts live unauthenticated `@google/genai` calls using model `gemini-4-hydrogen` (`investigationApi.ts` calls them in Demo mode), while FastAPI uses `PendingInvestigationEngine`.
2. **In-Memory Token Revocation:** `_REVOKED_TOKENS` in `backend/app/core/security.py` resets on restart and does not work across multiple uvicorn workers.
3. **Upload Format Mismatch:** `seedCases.ts` and product docs include `.eml`/`.docx`, while `EvidenceUploadView.tsx` restricts file pickers to `.pdf,.txt,.csv,.json,.md,.log`.
4. **Placeholder Text Extraction for Binary Files:** `storage_service.py` sets `extracted_text = None` for `.pdf` and lacks `.docx`/`.eml` structured parsers.
5. **Client-Side Stubs for Live Endpoints:** `mappers.ts` hardcodes `connections: []` and `importantFindings: []` in live mode; `ReinvestigationView` only runs locally in demo mode or calls legacy `server.ts`.
6. **Soft-Deleted File Retention:** Deleting `EvidenceDocument` sets `deleted_at` without scheduling physical blob purge or retention cleanup.
7. **Benchmark Spec Drift:** `case_data/sample_cases/blackwood_sample.json` ("The Blackwood Manor Disappearance", 21:08 North Archive) differs from `frontend/src/data/seedCases.ts` `CASE-002` ("The Twisted Case", Blackwood Estate Gala, 21:14:08 Wine Cellar #2).
8. **PostgreSQL Driver Gap in Local Environment & Test Suite:** `psycopg[binary]` and `pgvector` are in `requirements.txt` but not installed/verified against live PostgreSQL in the current local test run; SQLite silently ignores PostgreSQL-specific vector similarity operators.

### Key Dependencies
- **Backend Python packages to add/install:** `psycopg[binary]`, `pgvector`, `pypdf` (or `pdfplumber`), `python-docx`, `google-genai`, `python-magic` (or pure-Python magic-byte validator).
- **Infrastructure:** Docker + PostgreSQL 16 (`pgvector/pgvector:pg16` already in `docker-compose.yml`), environment variable `GEMINI_API_KEY`.
- **Frontend:** Keep existing React 19 + Vite 8 + Axios stack; add Vite chunk-splitting or keep bundle clean; remove dependence on `server.ts` Gemini routes.
