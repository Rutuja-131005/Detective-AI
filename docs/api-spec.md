# AI Detective — API Specification

## FastAPI Backend (`http://localhost:8000`)

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/health` | Root API and PostgreSQL/pgvector health probe |
| `GET` | `/api/health` | API, database connectivity (`SELECT 1`), dialect, and `pgvector` extension check |
| `GET` | `/api/cases` | List investigation cases ordered by `updated_at` |
| `POST` | `/api/cases` | Create a new case dossier |
| `GET` | `/api/cases/{case_id}` | Fetch a single case dossier by ID |
| `PATCH` | `/api/cases/{case_id}` | Update case metadata or extraction progress |
| `DELETE` | `/api/cases/{case_id}` | Delete a case dossier and cascade child records |
| `GET` | `/api/cases/{case_id}/evidence` | List indexed evidence documents for a case |
| `POST` | `/api/cases/{case_id}/evidence` | Register an indexed evidence document and extracted claims |

## Express Preview Proxy & AI Analysis Endpoints (`http://localhost:3000`)

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/api/health` | Preview server health status and optional FastAPI upstream probe |
| `ALL` | `/api/cases/*` | Proxies case persistence requests to `BACKEND_API_URL` when configured |
| `POST` | `/api/evidence/extract` | Extracts structured claims, entities, and timeline events from uploaded text |
| `POST` | `/api/investigate/contradictions` | Runs cross-document discrepancy detection |
| `POST` | `/api/investigate/chat` | Evidence-grounded synthesis separating Verified Facts, Gaps, and Speculation |
| `POST` | `/api/investigate/report` | Synthesizes versioned Final Investigation Report |
| `POST` | `/api/investigate/reinvestigate` | Computes post-report evidence delta assessments |

## Error Response Contract

All error responses return sanitized JSON payloads without stack traces:

```json
{
  "error": "Case 'CASE-999' was not found.",
  "code": "CASE_NOT_FOUND"
}
```
