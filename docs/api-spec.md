# AI Detective — REST API Specification

Base URL (FastAPI): `http://localhost:8000`
Interactive Swagger UI: `GET /docs` | OpenAPI JSON: `GET /openapi.json`

All protected endpoints require a JWT bearer token obtained from `/api/auth/register` or `/api/auth/login`:

```http
Authorization: Bearer <access_token>
```

Case-scoped resources enforce ownership (`case.owner_id == current_user.id`) or elevated roles (`ADMIN` read/write, `REVIEWER` read-only). AI-dependent workflows dispatch through `InvestigationEngineInterface` (`PendingInvestigationEngine`) and return explicit `PENDING_AI_ENGINE` statuses without fabricating synthetic findings.

---

## Standard Envelopes & Error Format

### Paginated List Response
```json
{
  "items": [],
  "total": 25,
  "page": 1,
  "page_size": 20,
  "total_pages": 2
}
```

### Sanitized Error Response
```json
{
  "error": "You do not have permission to access this case.",
  "code": "CASE_ACCESS_DENIED"
}
```

---

## 1. Health

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/health` | Root API and database probe |
| `GET` | `/api/health` | API, PostgreSQL connectivity (`SELECT 1`), dialect, and `pgvector` status |

---

## 2. Authentication (`/api/auth`)

| Method | Path | Status | Description |
| --- | --- | --- | --- |
| `POST` | `/api/auth/register` | `201` | Register user (`ANALYST`, `LEAD_DETECTIVE`, `VIEWER`) and issue JWT |
| `POST` | `/api/auth/login` | `200` | Login with username or email + password |
| `POST` | `/api/auth/logout` | `200` | Revoke active JWT token |
| `GET` | `/api/auth/me` | `200` | Return authenticated user profile |

**Example `POST /api/auth/register` Request & Response:**
```json
{
  "email": "elena@aidetective.local",
  "username": "elena",
  "full_name": "Inspector Elena Vance",
  "password": "StrongPassword123!",
  "role": "LEAD_DETECTIVE"
}
```
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIs...",
  "token_type": "bearer",
  "expires_at": "2026-12-05T03:00:00Z",
  "user": {
    "id": "USR-A1B2C3D4E5F6",
    "email": "elena@aidetective.local",
    "username": "elena",
    "full_name": "Inspector Elena Vance",
    "role": "LEAD_DETECTIVE",
    "is_active": true
  }
}
```

---

## 3. Case Management (`/api/cases`)

| Method | Path | Status | Description |
| --- | --- | --- | --- |
| `POST` | `/api/cases` | `201` | Create case owned by authenticated user |
| `GET` | `/api/cases` | `200` | List accessible cases (`page`, `page_size`, `status`, `difficulty`, `search`) |
| `GET` | `/api/cases/{case_id}` | `200` | Get case details |
| `PATCH` | `/api/cases/{case_id}` | `200` | Update case metadata or extraction progress |
| `DELETE` | `/api/cases/{case_id}` | `204` | Soft-delete case dossier |

**Example `POST /api/cases`:**
```json
{
  "id": "CASE-002",
  "title": "The Blackwood Manor Disappearance",
  "subtitle": "North Archive Telemetry Audit",
  "difficulty": "High",
  "status": "Active"
}
```

---

## 4. Suspect Management (`/api/cases/{case_id}/suspects`)

| Method | Path | Status | Description |
| --- | --- | --- | --- |
| `POST` | `/api/cases/{case_id}/suspects` | `201` | Add suspect profile to case |
| `GET` | `/api/cases/{case_id}/suspects` | `200` | List suspects (`page`, `page_size`, `alibi_status`, `risk_label`, `search`) |
| `GET` | `/api/cases/{case_id}/suspects/{suspect_id}` | `200` | Get suspect details |
| `PATCH` | `/api/cases/{case_id}/suspects/{suspect_id}` | `200` | Update suspect alibi or assessment |
| `DELETE` | `/api/cases/{case_id}/suspects/{suspect_id}` | `204` | Soft-delete suspect |

---

## 5. Evidence Management (`/api/cases/{case_id}/evidence`)

| Method | Path | Status | Description |
| --- | --- | --- | --- |
| `POST` | `/api/cases/{case_id}/evidence/upload` | `201` | Upload multiple files (`multipart/form-data`), validate extension/size, hash SHA-256, store safely |
| `POST` | `/api/cases/{case_id}/evidence` | `201` | Register JSON evidence document and pre-parsed claims |
| `GET` | `/api/cases/{case_id}/evidence` | `200` | List evidence (`page`, `page_size`, `verification_status`, `file_type`, `source_category`, `is_post_report_evidence`, `search`) |
| `GET` | `/api/cases/{case_id}/evidence/{evidence_id}` | `200` | Get evidence metadata and provenance |
| `DELETE` | `/api/cases/{case_id}/evidence/{evidence_id}` | `204` | Soft-delete evidence document |
| `GET` | `/api/cases/{case_id}/evidence/{evidence_id}/download` | `200` | Download original stored evidence file |
| `GET` | `/api/cases/{case_id}/evidence/{evidence_id}/content` | `200` | View original `raw_content`/`raw_lines`, claims, and `ai_extraction_status` |

Allowed upload extensions: `.txt`, `.csv`, `.json`, `.md`, `.log`, `.pdf` (max size configurable via `MAX_UPLOAD_BYTES`, default 10 MiB).

**Example `GET /api/cases/{case_id}/evidence/{evidence_id}/content` Response:**
```json
{
  "id": "EV-1A2B3C",
  "case_id": "CASE-002",
  "file_name": "badge_log.csv",
  "file_type": "CSV",
  "source_sha256": "e3b0c44298fc1c14...",
  "verification_status": "Pending",
  "epistemic_category": "ORIGINAL_SOURCE",
  "ai_extraction_status": "PENDING_AI_ENGINE",
  "raw_content": "ts,badge\n21:08Z,409\n",
  "raw_lines": ["ts,badge", "21:08Z,409"],
  "claims": []
}
```

---

## 6. Investigation (`/api/cases/{case_id}/investigations`)

| Method | Path | Status | Description |
| --- | --- | --- | --- |
| `POST` | `/api/cases/{case_id}/investigations` | `201` | Start investigation session |
| `GET` | `/api/cases/{case_id}/investigations` | `200` | List investigation sessions |
| `GET` | `/api/cases/{case_id}/investigations/{session_id}/status` | `200` | Get session status, AI engine status, and Q&A/evidence counts |
| `GET` | `/api/cases/{case_id}/investigations/{session_id}/history` | `200` | Get session Q&As and audit events |
| `POST` | `/api/cases/{case_id}/investigations/{session_id}/questions` | `201` | Submit question (`answer_status: "PENDING_AI_ENGINE"`) |
| `GET` | `/api/cases/{case_id}/investigations/{session_id}/answers` | `200` | Retrieve Q&A turns (`pending_only` filter) |

**Example `POST /api/cases/{case_id}/investigations/{session_id}/questions` Response:**
```json
{
  "qa": {
    "id": "QA-9F8E7D6C",
    "case_id": "CASE-002",
    "session_id": "SES-1A2B3C4D",
    "turn_index": 1,
    "question_text": "Does Badge 409 conflict with Julian Mercer's alibi?",
    "verified_observations": "",
    "extracted_claims_summary": "",
    "assumptions": "",
    "hypotheses": "",
    "speculation": "",
    "answer_status": "PENDING_AI_ENGINE"
  },
  "answer_status": "PENDING_AI_ENGINE",
  "ai_engine_status": "PENDING_AI_ENGINE",
  "message": "Question 'QA-9F8E7D6C' recorded in session 'SES-1A2B3C4D' for case 'CASE-002'. Answer synthesis is pending real AI investigation engine implementation."
}
```

---

## 7. Timeline (`/api/cases/{case_id}/timeline`)

| Method | Path | Status | Description |
| --- | --- | --- | --- |
| `GET` | `/api/cases/{case_id}/timeline` | `200` | Get chronological case timeline (`start_date`, `end_date`, `date_label`, `verification_status`, `actor`, `location`) |
| `GET` | `/api/cases/{case_id}/timeline/events` | `200` | Filter timeline events by UTC date range (`start_date`, `end_date`) or `date_label` |
| `GET` | `/api/cases/{case_id}/timeline/events/{event_id}` | `200` | Get event details and supporting claim links |
| `GET` | `/api/cases/{case_id}/timeline/events/{event_id}/evidence` | `200` | View primary and supporting source evidence documents |

---

## 8. Contradictions (`/api/cases/{case_id}/contradictions`)

| Method | Path | Status | Description |
| --- | --- | --- | --- |
| `GET` | `/api/cases/{case_id}/contradictions` | `200` | List contradictions (`status`, `severity`, `contradiction_type`, `suspect_name`) |
| `GET` | `/api/cases/{case_id}/contradictions/{contradiction_id}` | `200` | Get contradiction details with primary, conflicting, and additional claims |
| `PATCH` | `/api/cases/{case_id}/contradictions/{contradiction_id}/verification` | `200` | Update verification status and optional human verification sign-off |
| `POST` | `/api/cases/{case_id}/contradictions/{contradiction_id}/notes` | `200` | Append or replace investigator notes |

**Example `PATCH .../verification` Request:**
```json
{
  "status": "Confirmed",
  "mark_human_verified": true
}
```

---

## 9. Reports (`/api/cases/{case_id}/reports`)

| Method | Path | Status | Description |
| --- | --- | --- | --- |
| `POST` | `/api/cases/{case_id}/reports/generate` | `201` | Create or increment draft report version (`generation_status: "PENDING_AI_ENGINE"`) |
| `GET` | `/api/cases/{case_id}/reports` | `200` | List reports (`status` filter, paginated) |
| `GET` | `/api/cases/{case_id}/reports/{report_id}` | `200` | Get report details and active version |
| `GET` | `/api/cases/{case_id}/reports/{report_id}/versions` | `200` | List historical immutable report versions |
| `GET` | `/api/cases/{case_id}/reports/{report_id}/export` | `200` | Export report (`format=json\|markdown\|txt`, optional `version_number`) |
