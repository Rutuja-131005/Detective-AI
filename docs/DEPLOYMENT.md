# AI Detective Deployment Guide

## 1. Local Development Run (SQLite or Local PostgreSQL)

1. Copy environment templates and populate secrets:
   - `.env.example` -> `.env`
   - `backend/.env.example` -> `backend/.env`
2. Install dependencies:
   - Backend: `cd backend && pip install -r requirements.txt`
   - Frontend: `npm install`
3. Start FastAPI (`8000`):
   ```powershell
   cd backend
   $env:DATABASE_URL="sqlite:///./ai_detective_local.db"
   $env:ENABLE_PGVECTOR="false"
   python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```
4. Start Frontend + Proxy (`3000`):
   ```powershell
   $env:BACKEND_API_URL="http://127.0.0.1:8000"
   npm run dev
   ```

## 2. Production Docker Compose (PostgreSQL 16 + pgvector + FastAPI + Nginx)

1. Set strong secrets in `.env`:
   - `APP_ENV=production`
   - `REQUIRE_AUTH=true` (recommended for shared multi-user deployments)
   - `JWT_SECRET_KEY=<32+ char cryptographically random string>` (startup rejects default `dev-*` secrets in `production`)
   - `POSTGRES_PASSWORD=<strong password>`
   - `OPENAI_API_KEY` and/or `GEMINI_API_KEY`
2. Build and launch services:
   ```bash
   docker compose up -d --build
   ```
3. `backend/Dockerfile` automatically executes `alembic upgrade head` against PostgreSQL + `pgvector` before starting `uvicorn app.main:app --host 0.0.0.0 --port 8000`.
4. Verify health:
   - `GET http://localhost:3000/api/health` -> `database_connected: true`, `pgvector_enabled: true`
