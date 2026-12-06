# AI Detective

A full-stack forensic investigation workbench that ingests multi-format evidence, extracts structured people/locations/events/claims with source provenance, builds UTC timelines, detects cross-document contradictions, evaluates suspects with transparent 6-factor confidence rubrics, answers investigator questions via citation-grounded hybrid RAG, compiles 15-section versioned dossiers (with PDF export), and supports post-report reinvestigation.

## Features

- **Multi-Format Evidence Ingestion**: Validates and parses `.pdf`, `.docx`, `.txt`, `.csv`, `.json`, `.eml`, `.md`, and `.log` files preserving page, line, paragraph, and CSV row coordinates (`POST /api/cases/{case_id}/evidence/upload`).
- **Chronological Timeline Engine**: Normalizes timestamps to UTC while preserving uncertainty and conflict flags rather than inventing missing times (`GET /api/cases/{case_id}/timeline/grouped`).
- **Contradiction Detection**: Evaluates 8 forensic categories (`TIME_CONTRADICTION`, `ALIBI_CONTRADICTION`, `IDENTITY_CONTRADICTION`, `STATEMENT_VS_RECORDED_EVIDENCE`, etc.) with clock-drift, sequential transition, asset-token, and hearsay safeguards.
- **Entity & Findings Connections**: Builds 3-tier `Actor -> Event -> Source Document` graphs and prioritized case findings (`GET /api/cases/{case_id}/connections`, `GET /api/cases/{case_id}/findings`).
- **Hybrid RAG Investigation Chat**: Combines vector similarity, keyword matching, metadata filtering, and backend citation stripping (`INSUFFICIENT_EVIDENCE` guard when evidence is absent).
- **10-Dimension Suspect Evaluation**: Tracks motive, opportunity, access, alibis, duplicate source collapsing, and an explainable 6-factor confidence rubric (`Inconclusive` calibration on sparse data).
- **14-Step Orchestrator & Versioned Reports**: Persists `investigation_reasoning_steps`, compiles 15-section reports (`v1.0`, PDF export), and supports delta reinvestigation (`v2.0` preserving `v1.0`).
- **Three Benchmark Mystery Cases & Evaluation Suite**: Includes Easy, Medium, and Hard cases (`case_data/cases/`) with isolated answer keys (`evaluation/answer_keys/`) and 12 automated edge-case checks.

## Tech Stack

- **Frontend (`frontend/`)**: React 19, TypeScript, Vite, Tailwind CSS v4, React Router, Axios, Vitest
- **Backend (`backend/`)**: Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, PostgreSQL + `pgvector` (with automatic SQLite fallback locally), Pytest
- **Preview Proxy (`server.ts`)**: Express server on port `3000` with explicit-origin CORS and FastAPI reverse-proxy support
- **Containerization**: `backend/Dockerfile`, `frontend/Dockerfile`, `frontend/nginx.conf`, `docker-compose.yml`

## Setup & Running Locally

### 1. Environment Configuration
Copy `.env.example` -> `.env` and `backend/.env.example` -> `backend/.env`.
- Keep `REQUIRE_AUTH="false"` for frictionless local single-user use, or set `REQUIRE_AUTH="true"` for JWT + RBAC protection.
- Keep `ENABLE_LOCAL_AI_FALLBACK="true"` so local extraction, embeddings, contradiction checks, and RAG continue working even if no live cloud LLM key is configured.

### 2. Run Backend (Port 8000)
```powershell
cd backend
pip install -r requirements.txt
$env:DATABASE_URL="sqlite:///./ai_detective_local.db"
$env:ENABLE_PGVECTOR="false"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### 3. Run Frontend & Proxy (Port 3000)
```powershell
npm install
$env:BACKEND_API_URL="http://127.0.0.1:8000"
npm run dev
```

Open **http://localhost:3000** (UI) or **http://127.0.0.1:8000/docs** (FastAPI OpenAPI Swagger UI).

## Testing & AI Evaluation

- **Backend Tests (Unit, Integration, Security, Evaluation):**
  ```powershell
  cd backend
  $env:DATABASE_URL="sqlite:///:memory:"
  python -m pytest -v
  ```
- **Standalone 3-Case Mystery Benchmark:**
  ```powershell
  cd backend
  $env:DATABASE_URL="sqlite:///:memory:"
  python -m app.evaluation.runner
  ```
- **Frontend Checks:**
  ```powershell
  npm run lint
  npm test
  npm run build
  ```

## Documentation & Deployment

- [System Design](file:///d:/Detective-AI/docs/SYSTEM_DESIGN.md)
- [Workflow Diagrams](file:///d:/Detective-AI/docs/WORKFLOW_DIAGRAM.md)
- [Database Design](file:///d:/Detective-AI/docs/DATABASE_DESIGN.md)
- [API Documentation](file:///d:/Detective-AI/docs/API_DOCUMENTATION.md)
- [Deployment Guide (Docker & PostgreSQL + pgvector)](file:///d:/Detective-AI/docs/DEPLOYMENT.md)
