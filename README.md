# AI Detective

A full-stack forensic investigation workbench for managing case dossiers, ingesting evidence documents, analyzing timelines, detecting claim contradictions, mapping entity connections, and compiling evidence-backed reports.

## Tech Stack

- **Frontend (`frontend/`)**: React 19, TypeScript, Vite, Tailwind CSS v4, React Router, Axios, Vitest
- **Backend (`backend/`)**: Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2.0, PostgreSQL + `pgvector` (when available), Pytest
- **Preview Proxy (`server.ts`)**: Express server on port `3000` with explicit-origin CORS, centralized error handling, server-side Gemini analysis routes, and FastAPI reverse-proxy support

## Project Structure

```text
ai-detective/
├── frontend/                  # Standalone React + Vite + TypeScript frontend (shared with root preview)
│   └── src/
│       ├── assets/            # Brand metadata & static assets
│       ├── components/        # Preserved Google Stitch UI components + error boundary
│       ├── data/              # Seed demonstration cases
│       ├── hooks/             # Workspace state context & theme hooks
│       ├── layouts/           # WorkspaceLayout (sticky header + routed outlet)
│       ├── pages/             # 12 React Router screens
│       ├── services/          # Axios HTTP client & typed API service layer
│       ├── styles/            # Tailwind v4 @theme Stitch design tokens
│       ├── tests/             # Vitest test suite
│       └── types/             # TypeScript domain types
├── backend/                   # Python FastAPI + SQLAlchemy + PostgreSQL/pgvector backend
│   ├── app/
│   │   ├── api/               # REST routers (/api/health, /api/cases, /api/cases/{id}/evidence)
│   │   ├── core/              # Pydantic settings, CORS, logging, error handlers
│   │   ├── database/          # SQLAlchemy engine/session + pgvector support
│   │   ├── models/            # ORM models (Case, EvidenceDocument, TimelineEvent, Contradiction, Suspect)
│   │   ├── schemas/           # Pydantic v2 validation schemas
│   │   └── services/          # Database services and health probes
│   └── tests/                 # Pytest + FastAPI TestClient suite
├── docs/                      # Architecture, API spec, and Stitch UI preservation guide
├── case_data/                 # Sanitized demo fixtures & git-ignored private upload folder
├── evaluation/                # Grounding rubric & synthetic evaluation benchmarks
├── docker-compose.yml         # PostgreSQL 16 + pgvector container
├── server.ts                  # Root Express preview server (port 3000)
├── .env.example               # Sanitized root environment template
└── .gitignore                 # Blocks secrets, .env files, credentials & private uploads
```

## Quick Start

### 1. Environment Variables

Copy the example files and populate your local values (never commit `.env` files):

```bash
cp .env.example .env
cp frontend/.env.example frontend/.env
cp backend/.env.example backend/.env
```

### 2. PostgreSQL + pgvector Database (Optional Local Docker)

```bash
docker compose up -d postgres
```

When connected to PostgreSQL, the FastAPI backend automatically runs `CREATE EXTENSION IF NOT EXISTS vector` if `ENABLE_PGVECTOR=true` and falls back cleanly when `pgvector` is unavailable.

### 3. Backend Development Server (FastAPI — Port 8000)

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Verify API and database connectivity:

```bash
curl http://localhost:8000/api/health
```

Run backend tests:

```bash
cd backend
pytest
```

### 4. Frontend & Preview Development Server

#### Option A: Root Preview Server (Port 3000 — Vite + Express Proxy + Gemini Routes)

```bash
npm install
npm run dev
```

Verify preview server health:

```bash
curl http://localhost:3000/api/health
```

#### Option B: Standalone Frontend Dev Server (Port 5173 — Proxies `/api` to FastAPI)

```bash
cd frontend
npm install
npm run dev
```

Run frontend tests and type checks:

```bash
npm test
npm run lint
npm run build
```

## GitHub Workflow & Security Hygiene

- `main` holds verified baseline releases; `develop` is configured for active feature development.
- `.gitignore` excludes all `.env` files, API keys, private certificates, database dumps, and `case_data/uploads/*`.
- CORS enforces explicit origin allowlists via `CORS_ORIGINS` (wildcards are rejected).
- All database access uses parameterized SQLAlchemy ORM queries and sanitized error responses.
