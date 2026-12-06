# AI Detective — Full-Stack Integration Notes

## 1. Environment Configuration & Proxying

- **Frontend (`frontend/src/services/apiClient.ts`)**:
  - Reads `import.meta.env.VITE_API_BASE_URL` (defaults to `/api`).
  - Automatically attaches `Authorization: Bearer <token>` from `localStorage` (`ai_detective_auth_token`).
  - Intercepts `401 Unauthorized` responses (excluding invalid-login errors), clears stale credentials, and dispatches `ai-detective:auth-expired` so `AuthProvider` prompts the user to sign in again.
- **Vite Dev Server (`vite.config.ts`)**:
  - Proxies `/api/*` to `process.env.BACKEND_API_URL || 'http://localhost:8000'`.
- **Express Preview Server (`server.ts`)**:
  - Proxies `/api/auth*` and `/api/cases*` directly to `BACKEND_API_URL` **before** `express.json()` so `Authorization` headers, `multipart/form-data` multi-file uploads, and binary file downloads stream cleanly without mutation.

---

## 2. Live Backend vs. Offline Demo Data Separation

- By default (`dataMode = 'live'`), the frontend **never** pre-loads `SEED_CASES` or `SEED_AUDIT_STREAM` into state.
- When unauthenticated or when the backend returns `0` cases, screens display explicit empty states (`EmptyStatePanel`) or authentication prompts (`AuthView` at `/login` and `/register`).
- Users may explicitly opt into **Offline Demo Mode** via *"Load Sample Demo"* on the sign-in screen to preview `SEED_CASES` offline; an `OFFLINE DEMO` indicator badge appears in the header (`AppHeader`), and demo mutations never write to FastAPI. Signing in automatically returns the workspace to `'live'` mode.

---

## 3. Connected Modules & AI Engine Pending States

| UI Module | Backend Endpoints | Behavior & Pending State |
| --- | --- | --- |
| Auth (`/login`, `/register`, Header) | `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me` | Validates email/username/password, stores JWT, handles 401 expiration |
| Dashboard (`/`) | `GET /api/cases`, `GET /api/cases/{id}/*` | Live counts (cases, suspects, evidence, contradictions, reports) |
| Case Management (`/cases`) | `GET/POST /api/cases`, `PATCH/DELETE /api/cases/{id}` | Server-synced CRUD, pagination, filters, inline validation |
| Case Details (`/cases/:caseId`) | `GET /api/cases/{id}` + child collections | Tabbed workspace with loading/empty/pending states |
| Suspects (`/suspects`) | `GET/POST /api/cases/{id}/suspects`, `DELETE .../suspects/{sid}` | Add/delete suspects, alibi & risk filtering, comparison matrix |
| Evidence Upload (`/evidence/upload`) | `POST /api/cases/{id}/evidence/upload` | Multi-file drag/drop + paste-as-file upload, extension/size checks, real `onUploadProgress` bar, `PENDING_AI_ENGINE` extraction badge |
| Evidence Explorer (`/evidence`) | `GET /api/cases/{id}/evidence`, `.../content`, `.../download`, `DELETE` | Original source preview, SHA-256 metadata, download attachment, delete |
| Timeline (`/timeline`) | `GET /api/cases/{id}/timeline`, `.../events/{eid}/evidence` | UTC date range + verification legend filters, source evidence inspection |
| Contradictions (`/contradictions`) | `GET /api/cases/{id}/contradictions`, `PATCH .../verification`, `POST .../notes` | Claim A/B inspection, human verification status updates, investigator notes |
| Investigation Chat & Reports (`/chat`, `/reports`) | `POST/GET .../investigations/*`, `POST/GET .../reports/*` | Records questions and creates draft report versions with explicit `PENDING_AI_ENGINE` status (no fabricated AI results) |

---

## 4. Running Locally

```bash
# Terminal 1: FastAPI backend (SQLite or PostgreSQL)
cd backend
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# Terminal 2: Frontend Vite dev server (proxies /api -> http://localhost:8000)
npm run dev
# or standalone Vite:
npx vite --port 5173
```
