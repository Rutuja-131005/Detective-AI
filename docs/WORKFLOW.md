# AI Detective — Operational & AI Workflows

**Version:** 1.0  
**Workspace:** `d:\Detective-AI`  
**Related Docs:** [`PRD.md`](file:///D:/Detective-AI/docs/PRD.md), [`SYSTEM_DESIGN.md`](file:///D:/Detective-AI/docs/SYSTEM_DESIGN.md)

---

## 1. End-to-End Investigator Lifecycle

```mermaid
flowchart TD
    A["1. Authenticate (JWT Login / Register)"] --> B["2. Create or Open Case"]
    B --> C["3. Upload Multi-Format Evidence (.txt,.csv,.json,.eml,.pdf,.docx)"]
    C --> D["4. Parse, Deduplicate (SHA-256), Chunk & Embed (pgvector)"]
    D --> E["5. Start Investigation Session (INITIAL)"]
    E --> F["6. AI Pipeline Extracts Claims, Entities, Timeline, Contradictions & Suspect Scores"]
    F --> G["7. Investigator Reviews Contradictions, Graph & Timeline (Verify / Dismiss + Notes)"]
    G --> H["8. Ask Follow-Up RAG Questions (Facts vs Assumptions vs Speculation)"]
    H --> I["9. Compile Report Version v1.0 & Export"]
    I --> J{"New Evidence Uploaded?"}
    J -- "Yes" --> K["10. Trigger Reinvestigation Delta -> Report v1.1 + Audit Diff"]
    J -- "No" --> L["11. Case Archived / Complete"]
```

---

## 2. Detailed Step-by-Step Workflows

### Workflow A: Authentication & Mode Isolation
1. Unauthenticated access redirects to `/login` (`WorkspaceGuard.tsx`).
2. Successful `/api/auth/login` stores JWT and loads live PostgreSQL cases via `backendApi.ts` (`dataMode = 'live'`).
3. Explicit switch to **Demo Mode** loads isolated `seedCases.ts` (`CASE-001`, `CASE-002`, `CASE-003`) without calling or polluting production endpoints.
4. Expired JWT triggers `401` interceptor (`AUTH_EXPIRED_EVENT`) -> redirects cleanly back to `/login` with preserved notification.

### Workflow B: Multi-Format Evidence Upload & Indexing
1. Investigator selects or drops files in `EvidenceUploadView` (max 10 MB/file, `.txt,.md,.log,.csv,.json,.eml,.pdf,.docx`).
2. Frontend validates size/extension and uploads via `FormData` with upload progress indicator (`onUploadProgress`).
3. Backend validates MIME + magic bytes, checks SHA-256 uniqueness within the case, writes sandboxed file under `case_data/uploads/{case_id}/`, extracts structured segments (`source_locator` preserved), chunks text into overlapping spans, and generates pgvector embeddings.
4. Uploaded file appears immediately in `EvidenceExplorerView` with ingestion badge (`PARSED`, `OCR_REQUIRED`, or `FAILED`) and click-to-inspect source view.

### Workflow C: Investigation Pipeline & Human Verification Loop
1. Investigator triggers **Run AI Investigation** (`POST /api/cases/{case_id}/investigations`).
2. Frontend polls `GET .../status` while `InvestigationSession.status` transitions `PENDING -> RUNNING -> COMPLETED` (recording stage progress).
3. Pipeline persists `EvidenceClaim` (`is_ai_generated=True`, `epistemic_status=EXTRACTED_CLAIM`), `ExtractedEntity`, `EntityRelationship`, `Event`, `Contradiction`, and updated `Suspect` assessments.
4. Investigator opens **Contradiction Center** (`ContradictionCenterView`), inspects side-by-side Claim A vs Claim B citations, and marks contradictions `CONFIRMED` or `DISMISSED` with notes (`PATCH .../verification`, `POST .../notes`). Human-verified claims transition cleanly via human action (`human_verified_by_id`).

### Workflow D: Follow-Up Q&A with Epistemic Separation
1. Investigator asks a focused question in `InvestigationChatView` (e.g., *"Why does Solberg's workstation email conflict with HS-09?"*).
2. Backend performs scoped hybrid retrieval (`case_id` filter on `evidence_chunks` + `evidence_claims` + `contradictions`).
3. AI synthesizes 3 explicit sections: **Verified Facts**, **Assumptions & Unresolved Gaps**, and **Speculation**, plus clickable `QAEvidenceCitation` badges that open the exact document snippet in `EvidenceExplorerView`.

### Workflow E: Post-Report Reinvestigation (Delta Workflow)
1. Case already has `ReportVersion v1.0` (e.g., `CASE-003` before `EV-315` `Quarters_WS04_CronDump.txt` is uploaded).
2. Investigator uploads new evidence on `ReinvestigationView` or `EvidenceUploadView`. `evidence_documents.uploaded_in_session_id` records the delta link.
3. Investigator triggers **Commit Reinvestigation** (`POST /api/cases/{case_id}/reinvestigations` with `triggered_by_evidence_id`).
4. Backend parses/embeds new evidence, matches against prior claims/alibis, creates/updates contradiction strength (e.g., `CTR-014` strengthened; Dr. Solberg alibi moved `Disputed -> Invalidated`), generates `ReportVersion v1.1` (leaving `v1.0` immutable), and logs the diff in `InvestigationAuditHistory`.

### Workflow F: Isolated Benchmark Evaluation Workflow
1. CLI / CI evaluation runner seeds `CASE-001`, `CASE-002`, and `CASE-003` into fresh operational cases (`public` schema) **without** exposing `evaluation.eval_answer_keys`.
2. Investigation engine runs end-to-end (initial investigation + follow-up Q&A + reinvestigation step where applicable).
3. Scorer compares persisted outputs (`events`, `contradictions`, `suspects`, `investigation_qas`, `report_versions`) against `evaluation.eval_answer_keys` and writes scores into `evaluation.eval_runs`.
