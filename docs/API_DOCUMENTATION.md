# AI Detective — API Documentation

**Version:** 1.0  
**Base URL:** `/api` (proxied to FastAPI `:8000`) | Swagger UI: `/docs` | OpenAPI JSON: `/openapi.json`  
**Detailed Payload Reference:** [`api-spec.md`](file:///D:/Detective-AI/docs/api-spec.md)

---

## 1. Cross-Cutting Conventions

- **Authentication:** `Authorization: Bearer <jwt_token>` for all protected endpoints; HS256 JWT issued by `/api/auth/login` or `/api/auth/register`.
- **RBAC:** Case endpoints verify `owner_id == user.id`, `ADMIN` (full access), or `REVIEWER` (read-only). Missing/invalid tokens return `401 Unauthorized`; unauthorized case writes/reads return `403` or `404` as defined by `require_case_access`.
- **Pagination:** List endpoints accept `?limit=<int>&offset=<int>` and return `{ "items": [...], "total": <int>, "limit": <int>, "offset": <int> }`.
- **Error Contract:** Standard FastAPI JSON `{ "detail": "<safe message>" }`. Stack traces and database internals are never exposed.

---

## 2. Implemented FastAPI Endpoints (Operational Today)

### 2.1 Health
- `GET /health` and `GET /api/health`: Service status (`status`, `database`, `pgvector`).

### 2.2 Authentication (`/api/auth`)
- `POST /api/auth/register` -> `201 Created`: Creates user, returns `{ access_token, token_type, user }`.
- `POST /api/auth/login` -> `200 OK`: Verifies `bcrypt` password hash, returns JWT + user profile.
- `POST /api/auth/logout` -> `200 OK`: Revokes current JWT `jti` (currently in-memory `_REVOKED_TOKENS`; migrating to PostgreSQL `revoked_tokens`).
- `GET /api/auth/me` -> `200 OK`: Returns authenticated user profile.

### 2.3 Cases (`/api/cases`)
- `POST /api/cases` -> `201 Created`: Create case (`title`, `case_code`, `difficulty_level`, `description`).
- `GET /api/cases` -> `200 OK`: Paginated case list scoped to accessible cases (`?status=...&search=...`).
- `GET /api/cases/{case_id}` -> `200 OK`: Full case metadata and counts.
- `PATCH /api/cases/{case_id}` -> `200 OK`: Update case title/status/summary/difficulty.
- `DELETE /api/cases/{case_id}` -> `204 No Content`: Soft-deletes case (`deleted_at`).

### 2.4 Suspects (`/api/cases/{case_id}/suspects`)
- `POST /api/cases/{case_id}/suspects` -> `201 Created`: Add suspect profile (`name`, `role`, `relationship_to_case`, `bio`, `motive_summary`, `opportunity_summary`, `alibi_summary`, `alibi_status`).
- `GET /api/cases/{case_id}/suspects` -> `200 OK`: List suspects with risk/alibi filters.
- `GET /api/cases/{case_id}/suspects/{suspect_id}` -> `200 OK`
- `PATCH /api/cases/{case_id}/suspects/{suspect_id}` -> `200 OK`
- `DELETE /api/cases/{case_id}/suspects/{suspect_id}` -> `204 No Content`: Soft delete.

### 2.5 Evidence (`/api/cases/{case_id}/evidence`)
- `POST /api/cases/{case_id}/evidence/upload` -> `201 Created`: Multipart single or multi-file upload (`files[]`). Validates extension, MIME type, non-empty (`400`), max 10 MB (`413`), SHA-256 duplicate per case (`409`), and stores safely under `case_data/uploads/{case_id}/`.
- `POST /api/cases/{case_id}/evidence` -> `201 Created`: Single-file upload alias (`file` form field).
- `GET /api/cases/{case_id}/evidence` -> `200 OK`: List evidence documents (`?search=...&file_type=...`).
- `GET /api/cases/{case_id}/evidence/{evidence_id}` -> `200 OK`: Metadata & extraction status.
- `GET /api/cases/{case_id}/evidence/{evidence_id}/content` -> `200 OK`: Original/extracted text + provenance metadata.
- `GET /api/cases/{case_id}/evidence/{evidence_id}/download` -> `200 OK`: `FileResponse` streaming original file.
- `DELETE /api/cases/{case_id}/evidence/{evidence_id}` -> `204 No Content`: Soft delete.

### 2.6 Investigations (`/api/cases/{case_id}/investigations`)
> **Current Status:** `PendingInvestigationEngine` returns `PENDING_AI_ENGINE` / `PENDING` without fake AI content. Replaced in Milestones M3–M5.
- `POST /api/cases/{case_id}/investigations` -> `202 Accepted` / `201`: Start investigation session (`trigger_type`: `INITIAL`, `REINVESTIGATION`, `QUESTION_ANSWERING`).
- `GET /api/cases/{case_id}/investigations` -> `200 OK`: List investigation sessions.
- `GET /api/cases/{case_id}/investigations/{session_id}/status` -> `200 OK`: Poll execution status & engine state.
- `GET /api/cases/{case_id}/investigations/{session_id}/history` -> `200 OK`: Session audit history.
- `POST /api/cases/{case_id}/investigations/{session_id}/questions` -> `202 Accepted` / `201`: Submit investigator follow-up question.
- `GET /api/cases/{case_id}/investigations/{session_id}/answers` -> `200 OK`: Retrieve Q&A pairs + `QAEvidenceCitation` list.

### 2.7 Timeline (`/api/cases/{case_id}/timeline`)
- `GET /api/cases/{case_id}/timeline` -> `200 OK`: Chronological timeline events (`?date_from=...&date_to=...`).
- `GET /api/cases/{case_id}/timeline/events` -> `200 OK`: Alias/filterable event feed.
- `GET /api/cases/{case_id}/timeline/events/{event_id}` -> `200 OK`: Event details.
- `GET /api/cases/{case_id}/timeline/events/{event_id}/evidence` -> `200 OK`: Supporting `EvidenceClaim` + `EvidenceDocument` citations.

### 2.8 Contradictions (`/api/cases/{case_id}/contradictions`)
- `GET /api/cases/{case_id}/contradictions` -> `200 OK`: List contradictions with conflicting claims (`CLAIM_A` vs `CLAIM_B`).
- `GET /api/cases/{case_id}/contradictions/{contradiction_id}` -> `200 OK`: Contradiction detail.
- `PATCH /api/cases/{case_id}/contradictions/{contradiction_id}/verification` -> `200 OK`: Update `verification_status` (`PENDING`, `CONFIRMED`, `DISMISSED`, `NEEDS_REVIEW`).
- `POST /api/cases/{case_id}/contradictions/{contradiction_id}/notes` -> `200 OK`: Append investigator review notes.

### 2.9 Reports (`/api/cases/{case_id}/reports`)
- `POST /api/cases/{case_id}/reports/generate` -> `202 Accepted` / `201`: Trigger report compilation.
- `GET /api/cases/{case_id}/reports` -> `200 OK`: List reports.
- `GET /api/cases/{case_id}/reports/{report_id}` -> `200 OK`: Report details & current version.
- `GET /api/cases/{case_id}/reports/{report_id}/versions` -> `200 OK`: Ordered `ReportVersion` list (`v1.0`, `v1.1`...).
- `GET /api/cases/{case_id}/reports/{report_id}/export` -> `200 OK`: Export JSON or Markdown (`?format=json|markdown`).

---

## 3. Planned New FastAPI Endpoints (Required by Audit)

| Method & Path | Purpose | Replaces / Closes Gap |
| --- | --- | --- |
| `GET /api/cases/{case_id}/connections` | Return `ExtractedEntity` nodes & `EntityRelationship` edges with supporting evidence IDs. | Closes `connections: []` stub in `mappers.ts` for `EvidenceConnectionsView`. |
| `GET /api/cases/{case_id}/findings` | Return top verified/conflicting claims & sensor gaps for `CaseDetailsView`. | Closes `importantFindings: []` stub in `mappers.ts`. |
| `POST /api/cases/{case_id}/reinvestigations` | Trigger delta extraction & `ReportVersion` diff on new evidence upload. | Replaces client-only / `server.ts` `/api/investigate/reinvestigate` flow. |
| `GET /api/cases/{case_id}/audit` | Case-level `InvestigationAuditHistory` feed for Dashboard / Overview. | Replaces `SEED_AUDIT_STREAM` fallback when in live mode. |

---

## 4. Legacy `server.ts` Routes Scheduled for Deprecation

The Express routes in `server.ts` (`/api/evidence/extract`, `/api/investigate/chat`, `/api/investigate/contradictions`, `/api/investigate/report`, `/api/investigate/reinvestigate`) lack JWT auth and database persistence. Once Milestones M3–M6 complete in FastAPI, `frontend/src/services/investigationApi.ts` will be retired and `server.ts` will act strictly as static asset host + `/api/*` proxy to FastAPI.

---

## 5. Example Payloads (Planned Live AI Formats)

### Submit Question Response (`GET .../answers`)
```json
{
  "id": "qa-302",
  "question": "How does the thermal sensor gap relate to the biometric override?",
  "verified_facts": "Thermal telemetry dropped at 01:10:00 UTC [EV-301 row 42], and biometric token HS-09 executed an airlock override at 01:12:19 UTC [EV-308].",
  "assumptions_and_gaps": "The 35-minute packet buffer checksum has not been recovered; vault occupancy duration is unverified.",
  "speculation": "The thermal drop may have been triggered intentionally prior to the airlock override to mask entry heat signatures.",
  "citations": [
    {
      "evidence_id": "EV-301",
      "file_name": "Vault_Thermal_Telemetry.csv",
      "source_locator": { "type": "csv_row", "row": 42 },
      "quote": "2026-11-30T01:10:00Z,TEMP_BUS,BLACKOUT_START"
    }
  ]
}
```
