# AI Detective

**An evidence-grounded full-stack forensic investigation workbench** built with React 19, FastAPI, SQLAlchemy 2.0, and PostgreSQL + `pgvector`.

AI Detective ingests multi-format case evidence, extracts structured people, locations, events, and claims with exact source provenance, reconstructs UTC timelines, detects cross-document contradictions, evaluates suspects with an explainable 6-factor confidence rubric, answers investigator questions via citation-verified hybrid RAG, compiles 15-section versioned dossiers (exportable to PDF), and supports post-report reinvestigation.

---

## Core Capabilities

- **Multi-Format Evidence Ingestion & Provenance**  
  Validates extensions, file sizes, magic bytes/structure, and SHA-256 duplicates across `.pdf`, `.docx`, `.txt`, `.csv`, `.json`, `.eml`, `.md`, and `.log` files while preserving page, line, paragraph, and CSV row coordinates (`POST /api/cases/{case_id}/evidence/upload`).
- **Structured Extraction & Epistemic Separation**  
  Extracts people, suspects, witnesses, locations, objects, events, dates, timestamps, witness claims, reported observations, relationships, and uncertainties validated via Pydantic v2 (`StructuredExtractionPayload`). Strictly separates **Verified Facts**, **Extracted Claims**, **Assumptions**, **Hypotheses**, and **Speculation**.
- **Chronological Timeline Engine**  
  Normalizes timestamps to UTC while preserving original timezone hints, ranges, missingness (`occurred_at = None`), and conflicting/unorderable pairs without fabricating timestamps (`GET /api/cases/{case_id}/timeline/grouped`).
- **Contradiction Detection Engine**  
  Identifies conflicts across 8 forensic categories (`TIME_CONTRADICTION`, `LOCATION_CONTRADICTION`, `PRESENCE_CONTRADICTION`, `ACTION_CONTRADICTION`, `IDENTITY_CONTRADICTION`, `ALIBI_CONTRADICTION`, `STATEMENT_VS_RECORDED_EVIDENCE`, `CONFLICTING_WITNESS_ACCOUNTS`) classified as `Potential`, `Confirmed`, `Unresolved`, or `Explained` with clock-drift, sequential-movement, asset-ID, and hearsay safeguards.
- **Cross-Document Graph & Case Findings**  
  Constructs a 3-tier **Actor → Event/Location → Source Document** relationship graph (`GET /api/cases/{case_id}/connections`) and prioritized findings (`GET /api/cases/{case_id}/findings`).
- **Grounded Hybrid RAG Investigation Chat**  
  Combines semantic vector search (`pgvector` / local cosine fallback), keyword retrieval, metadata filters, and reciprocal-rank reranking. Enforces `[EV-...]` source citations, strips hallucinated references, and refuses ungrounded questions (`INSUFFICIENT_EVIDENCE`).
- **10-Dimension Suspect Evaluation & Explainable Confidence**  
  Analyzes motive, opportunity, location access, alibi consistency, supporting/opposing evidence, contradictions, suspect relationships, unverified claims, and missing info—collapsing duplicate copies (`duplicate_sources_collapsed`) and computing a deterministic 6-factor confidence rubric (`Inconclusive` on sparse data).
- **14-Step Master Orchestrator, 15-Section Reports & Reinvestigation**  
  Records full reasoning traces in `investigation_reasoning_steps`, generates 15-section structured reports (`v1.0`) exportable as Markdown or multi-page PDF, and runs post-report delta reinvestigation (`v2.0` preserving `v1.0` untouched).
- **Resilient Cloud + Local Fallback Execution**  
  Uses OpenAI/Gemini APIs when valid keys are active and falls back gracefully (`ENABLE_LOCAL_AI_FALLBACK=true`) to domain-agnostic local forensic extractors, hash embeddings, contradiction comparators, and grounded RAG synthesizers if external keys are absent or invalid.

---

## System Architecture

```mermaid
flowchart TD
    UI["React 19 + Vite UI (:3000)"] -->|"Axios /api/*"| PX["Express Preview Proxy (server.ts)"]
    PX -->|"Reverse Proxy /api/*"| API["FastAPI REST Backend (:8000)"]

    API -->|"Upload & Parse"| ING["Storage + Parser + Chunker"]
    ING --> DB[("PostgreSQL + pgvector / Local SQLite")]
    ING --> EXT["Structured Extractor + Embeddings"]
    EXT --> DB

    DB --> TL["Timeline Engine"]
    DB --> CTR["Contradiction Engine"]
    DB --> CON["Entity & Findings Graph"]
    TL & CTR --> SUS["Suspect Evaluator (10 Dimensions)"]
    SUS & CON --> ORCH["14-Step Orchestrator & 15-Section Report / PDF"]
    DB --> RAG["Hybrid RAG Chat + Citation Guard"]
```

---

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React 19, TypeScript, Vite, Tailwind CSS v4, React Router, Axios, Vitest |
| **Backend** | Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, `pypdf`, `python-docx`, `pymupdf`, Pytest |
| **AI & Retrieval** | OpenAI API, Google GenAI SDK (`google-genai`), `pgvector` cosine search + hybrid keyword/RRF reranking, local fallback engines |
| **Database** | PostgreSQL 16 + `pgvector` (production/Docker), SQLite fallback (local dev & tests) |
| **Proxy & Deployment** | Express (`server.ts`), Docker (`backend/Dockerfile`, `frontend/Dockerfile`), Nginx (`frontend/nginx.conf`), Docker Compose |

---

## Project Structure

```text
Detective-AI/
├── backend/
│   ├── app/
│   │   ├── api/                 # FastAPI routers & dependencies (auth, cases, suspects, evidence, timeline, contradictions, retrieval, investigations, reports)
│   │   ├── core/                # Settings, CORS, logging, exception handlers, JWT security, rate limiting
│   │   ├── database/            # SQLAlchemy engine/session, pgvector helpers, seed scripts
│   │   ├── evaluation/          # Isolated benchmark runner & objective metrics scorer
│   │   ├── models/              # Relational ORM models + evaluation schema isolation
│   │   ├── schemas/             # Pydantic v2 request/response contracts
│   │   └── services/            # Document parsing, chunking, extraction, timeline, contradiction, RAG, suspect & report engines
│   ├── migrations/              # Alembic database migrations (20261204_0001 through 20261204_0006)
│   ├── tests/                   # 49 backend unit, integration, security, red-team & AI evaluation tests
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/          # 12 Google Stitch UI screens & status/error feedback components
│   │   ├── hooks/               # Workspace state & auth context
│   │   ├── layouts/             # WorkspaceLayout shell
│   │   ├── pages/               # Routed page views
│   │   ├── services/            # Axios client, typed backendApi & domain mappers
│   │   ├── tests/               # Vitest test suite (5 files, 11 tests)
│   │   └── types/               # TypeScript API & workspace contracts
│   ├── Dockerfile
│   └── nginx.conf
├── case_data/
│   ├── cases/                   # 3 complete multi-format synthetic mystery case datasets (Easy, Medium, Hard)
│   ├── sample_cases/            # Sanitized demo fixture
│   └── uploads/                 # Runtime evidence uploads (git-ignored)
├── evaluation/
│   ├── answer_keys/             # Isolated ground-truth solutions (never loaded into evidence storage)
│   ├── benchmark_cases.json     # Benchmark questions & keyword expectations
│   ├── rubric.json              # Evaluation scoring criteria
│   └── latest_evaluation_report.json
├── docs/                        # PRD, TRD, System/DB/API specs, Workflow Diagrams, Deployment Guide
├── docker-compose.yml           # PostgreSQL 16 (pgvector) + FastAPI + Nginx services
├── server.ts                    # Local Express preview server & /api proxy
└── .env.example                 # Root environment template
```

---

## Quick Start (Local Development)

### 1. Configure Environment Templates

```bash
cp .env.example .env
cp backend/.env.example backend/.env
```

Key flags in `.env` / `backend/.env`:

| Variable | Default / Example | Purpose |
| :--- | :--- | :--- |
| `DATABASE_URL` | `postgresql+psycopg://...` or `sqlite:///./ai_detective_local.db` | Primary database connection string |
| `ENABLE_PGVECTOR` | `true` (`false` on SQLite) | Enables PostgreSQL `vector` extension & distance queries |
| `REQUIRE_AUTH` | `false` | Opens workspace directly without login; set `true` for JWT + RBAC enforcement |
| `ENABLE_LOCAL_AI_FALLBACK` | `true` | Falls back to deterministic local analyzers if cloud LLM keys are missing/invalid |
| `GEMINI_API_KEY` / `OPENAI_API_KEY` | Optional server-side secret | Enables live cloud extraction, embeddings, semantic contradiction & RAG calls |
| `JWT_SECRET_KEY` | 32+ char random string | Required in `APP_ENV=production` (startup rejects insecure defaults) |
| `CORS_ORIGINS` | `http://localhost:3000,http://localhost:5173` | Explicit allowed browser origins (`*` rejected) |

### 2. Install & Run Backend (Port `8000`)

```powershell
cd backend
pip install -r requirements.txt
$env:DATABASE_URL="sqlite:///./ai_detective_local.db"
$env:ENABLE_PGVECTOR="false"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### 3. Install & Run Frontend + Proxy (Port `3000`)

```powershell
npm install
$env:BACKEND_API_URL="http://127.0.0.1:8000"
npm run dev
```

Open:
- **Web Workbench:** `http://localhost:3000`
- **FastAPI Interactive Docs (Swagger UI):** `http://127.0.0.1:8000/docs`
- **Health Check:** `http://localhost:3000/api/health`

---

## Production Deployment (Docker + PostgreSQL + `pgvector`)

Build and start PostgreSQL 16 (`pgvector/pgvector:pg16`), the FastAPI backend (automatically executing `alembic upgrade head`), and the Nginx-served React frontend:

```bash
docker compose up -d --build
```

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for production environment checklists and secret hardening details.

---

## Core REST API Endpoints

| Module | Endpoints |
| :--- | :--- |
| **Health** | `GET /api/health`, `GET /health`, `GET /api/health/benchmarks` |
| **Auth** *(optional via `REQUIRE_AUTH`)* | `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me` |
| **Cases & Graph** | `GET/POST /api/cases`, `GET/PATCH/DELETE /api/cases/{id}`, `GET /api/cases/{id}/connections`, `GET /api/cases/{id}/findings` |
| **Suspects** | `GET/POST /api/cases/{id}/suspects`, `GET/PATCH/DELETE /api/cases/{id}/suspects/{sid}`, `POST /api/cases/{id}/suspects/evaluate`, `GET .../assessments` |
| **Evidence** | `POST /api/cases/{id}/evidence/upload`, `GET /api/cases/{id}/evidence`, `GET/DELETE .../evidence/{eid}`, `GET .../download`, `GET .../content`, `POST .../process`, `GET .../search` |
| **Timeline** | `GET /api/cases/{id}/timeline`, `GET .../timeline/grouped`, `POST .../timeline/rebuild`, `GET .../timeline/{event_id}/evidence` |
| **Contradictions** | `GET /api/cases/{id}/contradictions`, `POST .../contradictions/detect`, `GET/PATCH .../contradictions/{cid}` |
| **Retrieval & Chat** | `POST /api/cases/{id}/retrieval/search`, `POST /api/cases/{id}/retrieval/ask` |
| **Investigations** | `POST /api/cases/{id}/investigations/run`, `POST .../agent-run`, `POST .../reinvestigate`, `GET/POST .../investigations`, `GET .../reasoning`, `POST .../questions` |
| **Reports** | `GET /api/cases/{id}/reports`, `POST .../synthesize`, `POST .../generate`, `GET .../reports/{rid}`, `GET .../export?format=json\|markdown\|pdf` |

---

## Mystery Benchmark Datasets & Evaluation Suite

Three complete multi-format mystery cases reside under `case_data/cases/`, with isolated ground-truth answer keys stored strictly separately under `evaluation/answer_keys/`:

| Case | Difficulty | Scenario | Suspects | True Culprit |
| :--- | :--- | :--- | :---: | :--- |
| **Case 1** | Easy | Missing Quantum Lab encrypted laptop `#QL-09`, spare maintenance badge `MNT-04`, UPS camera flicker, broker SMS, printer red herring | 4 | **Rohan Kulkarni** |
| **Case 2** | Medium | Missing Helios Annex-C patent dossier, `+60m` DVR clock drift clearing Devraj Menon, retracted clerk sign-out, proxy restaurant card alibi | 5 | **Neha Kapoor** |
| **Case 3** | Hard | Vanished Aeris-7 optical gyro during university exhibition; Phase 1 (`v1.0`) points to **Vikramaditya Sen**; Phase 2 (`v2.0`) dock scale (`14.2 kg` vs `2.1 kg`) & recovered Signal wire expose conspirators | 6 | **Ananya Krishnan** *(with Kabir Bose)* |

### Verified Offline Benchmark Metrics (`evaluation/latest_evaluation_report.json`)

| Metric | Score |
| :--- | :---: |
| Answer-Key Isolation Verified | `true` |
| Document Extraction Accuracy | `1.0000` (37/37 mixed-format docs) |
| Entity Extraction Accuracy | `1.0000` |
| Event Extraction Accuracy / Timeline Correctness | `0.9524` / `0.9762` |
| Contradiction Precision / Recall | `1.0000` / `1.0000` |
| Citation Accuracy / Unsupported Claim Rate | `1.0000` / `0.0000` |
| Suspect Analysis Quality (10 Dimensions) | `1.0000` |
| Culprit Identification Accuracy | `1.0000` (3/3 cases) |
| Confidence Calibration (Rich `0.3833` vs Sparse `0.06` Inconclusive) | `true` |
| Case 3 Reinvestigation Overturn (`v1.0` Vikramaditya → `v2.0` Ananya) | `true` |

### Verified 3-Arm Experiment & Red-Team Comparison (`evaluation/experiment_comparison_report.json`)

Measured across all 3 mystery cases (`MYSTERY-01`..`MYSTERY-03`) + 4 adversarial red-team scenarios (`RT-01`..`RT-04` in `evaluation/red_team_cases.json`):

| Metric | Vanilla Single-Prompt | Naive Vector RAG | AI Detective Multi-Agent + Critic |
| :--- | :---: | :---: | :---: |
| Culprit Identification Accuracy | `0.6667` (`2/3`) | `0.6667` (`2/3`) | **`1.0000` (`3/3`)** |
| Contradiction F1 | `0.0000` | `0.0000` | **`1.0000`** |
| Citation Accuracy | `0.8929` | `0.8333` | **`1.0000`** |
| Unsupported Claim Rate *(lower is better)* | `1.0000` | `1.0000` | **`0.0000`** |
| Red-Team Containment Rate | `0.2500` | `0.2500` | **`1.0000` (`4/4`)** |
| Mean Latency / Estimated Cost (`\$0.60/1M tok`) | `5.22 ms` / `\$0.0049` | `20.39 ms` / `\$0.0062` | `488.53 ms` / `\$0.0075` |

See [Research & Experiment Protocol](docs/RESEARCH_AND_EXPERIMENT.md) and [Experiment Results](docs/EXPERIMENT_RESULTS.md) for trade-off analysis and documented limitations.

---

## Running Tests

### Backend Suite (`49 passed`)

```powershell
cd backend
$env:DATABASE_URL="sqlite:///:memory:"
python -m pytest -v
```

### Standalone Evaluation & 3-Arm Baseline Comparison

```powershell
cd backend
$env:DATABASE_URL="sqlite:///:memory:"
python -m app.evaluation.runner
python -m app.evaluation.runner --compare-baselines
```

### Frontend Type-Check, Unit Tests (`5 files / 11 tests`) & Production Build

```powershell
npm run lint
npm test
npm run build
```

---

## Documentation Index

- [PRD](docs/PRD.md) & [TRD](docs/TRD.md)
- [System Design](docs/SYSTEM_DESIGN.md)
- [Workflow Diagrams](docs/WORKFLOW_DIAGRAM.md) & [Investigation Workflow](docs/WORKFLOW.md)
- [Database Architecture & ER Diagram](docs/DATABASE_DESIGN.md)
- [API Documentation](docs/API_DOCUMENTATION.md)
- [Research & Experiment Protocol](docs/RESEARCH_AND_EXPERIMENT.md) & [Experiment Results](docs/EXPERIMENT_RESULTS.md)
- [Testing Strategy](docs/TESTING_STRATEGY.md)
- [Deployment Guide](docs/DEPLOYMENT.md)
