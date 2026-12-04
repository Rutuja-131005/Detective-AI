# AI Detective — System Architecture

## Overview

AI Detective is structured as a decoupled full-stack application that preserves the complete Google Stitch design system while separating presentation, orchestration, and relational/vector persistence.

```
ai-detective/
├── frontend/               # React + TypeScript + Vite + Tailwind CSS + React Router + Axios + Vitest
│   └── src/
│       ├── assets/         # Static brand metadata and assets
│       ├── components/     # Preserved Stitch UI components + error boundary
│       ├── data/           # Seed demonstration dossiers
│       ├── hooks/          # Workspace state context & theme management
│       ├── layouts/        # Shared WorkspaceLayout (sticky AppHeader + Outlet)
│       ├── pages/          # 12 routed Stitch screens
│       ├── services/       # Axios HTTP client & typed investigation API methods
│       ├── styles/         # Tailwind CSS v4 @theme Stitch tokens
│       ├── tests/          # Vitest unit and routing tests
│       └── types/          # Shared TypeScript investigation domain models
├── backend/                # Python + FastAPI + Pydantic + SQLAlchemy + PostgreSQL/pgvector + Pytest
│   ├── app/
│   │   ├── api/            # Versioned route handlers (/api/health, /api/cases, /api/cases/{id}/evidence)
│   │   ├── core/           # Pydantic Settings, explicit-origin CORS, logging, error handlers
│   │   ├── database/       # SQLAlchemy 2.0 engine/session + graceful pgvector extension support
│   │   ├── models/         # ORM models (Case, EvidenceDocument, TimelineEvent, Contradiction, Suspect)
│   │   ├── schemas/        # Pydantic v2 request/response validation schemas
│   │   └── services/       # Parameterized database services and health checks
│   └── tests/              # Pytest + FastAPI TestClient suite
├── docs/                   # Architecture, API specification, and Stitch preservation notes
├── case_data/              # Sanitized demo datasets & git-ignored private upload folder
├── evaluation/             # Evidence grounding rubrics and benchmark cases
├── server.ts               # Express preview server (port 3000) with CORS, Gemini routes & FastAPI proxy
└── docker-compose.yml      # Local PostgreSQL 16 + pgvector container
```

## Single Source of Truth for Stitch UI

Root `src/main.tsx` and `src/App.tsx` directly import from `frontend/src/`, ensuring the root preview server on port `3000` and the standalone `frontend/` Vite server on port `5173` render the exact same Stitch UI components with zero file duplication.
