# AI Detective — Product Requirements Document (PRD)

**Version:** 1.0  
**Status:** Planning Baseline (Post-Foundation Audit)  
**Workspace:** `d:\Detective-AI`

---

## 1. Product Vision & Problem Statement

AI Detective is a forensic evidence analysis and investigative reasoning platform designed to turn fragmented, multi-format case files into a verifiable, source-cited investigative workspace. Unlike generic document Q&A tools that blur model hallucinations with facts, AI Detective enforces a strict **epistemic boundary**: original source text and human-verified observations are permanently separated from AI-extracted claims, assumptions, working hypotheses, and speculation.

The foundation (Google Stitch UI, FastAPI REST APIs, and 23-table PostgreSQL/pgvector schema) is already built. The next phase replaces the current `PendingInvestigationEngine` stub and legacy prototype routes in `server.ts` with a real, persistent, reproducible AI investigation pipeline and evaluates it against three predefined fictional benchmark cases.

---

## 2. Target Personas

1. **Lead Investigator / Forensic Analyst (`INVESTIGATOR`):**
   - Creates cases, uploads multi-format evidence, triggers investigations, verifies or rejects AI-flagged contradictions, interrogates evidence via chat, reviews suspect motive/opportunity/alibi profiles, publishes report versions, and triggers reinvestigations when new evidence arrives.
2. **Case Reviewer / Auditor (`REVIEWER`):**
   - Read-only inspection of timelines, contradictions, source citations, confidence rationale, report versions, and audit history.
3. **Platform Administrator (`ADMIN`):**
   - Full case oversight, user management, benchmark evaluation runs, and system health monitoring.

---

## 3. Core Product Principles

1. **Zero Uncited Assertions:** Every extracted claim, timeline event, contradiction, suspect assessment, chat answer, and report conclusion must link to concrete source document locators (document ID, page/paragraph/row/character offsets).
2. **Epistemic Separation:** Outputs and stored records must distinguish:
   - `ORIGINAL_SOURCE` (immutable uploaded bytes/text)
   - `VERIFIED_OBSERVATION` (human-verified claims only)
   - `EXTRACTED_CLAIM` (AI/parser candidate facts linked to source spans)
   - `ASSUMPTION` / `HYPOTHESIS` / `SPECULATION` (non-factual reasoning layers)
3. **Non-Destructive Versioning & Reinvestigation:** Adding new evidence must never silently overwrite earlier conclusions. Reinvestigation produces delta analyses and increments immutable `ReportVersion` snapshots (`v1.0 -> v1.1 -> v2.0`).
4. **Isolated Evaluation Ground Truth:** Answer keys for the three fictional benchmark cases stay strictly isolated in the `evaluation` database schema so investigation agents can never leak ground truth.
5. **Preserve Google Stitch UI:** All new capabilities must integrate into the existing 12 Stitch workspace views and Tailwind `@theme` design tokens without rebuilding the UI.

---

## 4. Functional Requirements

| ID | Capability | Current State in Repo | Target State |
| --- | --- | --- | --- |
| **FR-01** | **Multi-Format Evidence Ingestion** | Single/multi upload stores `.txt/.csv/.json/.md/.log/.pdf`; UTF-8 read works for text types; PDF/DOCX/EML parsing & chunking missing; UI `accept` omits `.eml`/`.docx`. | Parse `.txt`, `.md`, `.log`, `.csv`, `.json`, `.eml`, `.pdf`, `.docx` with page/row/paragraph locators, deduplicate via SHA-256, chunk into `EvidenceChunk`, and embed into pgvector. |
| **FR-02** | **Entity, Location, Event & Timestamp Extraction** | Stubbed (`PendingInvestigationEngine` returns `PENDING_AI_ENGINE`); legacy Gemini endpoint exists unpersisted in `server.ts`. | Extract people, organizations, locations, devices/tokens, events, and normalized timestamps into `ExtractedEntity`, `EvidenceClaim`, `ClaimEntityMention`, and `Event`. |
| **FR-03** | **Chronological Timeline Construction** | Timeline API & `TimelineView` work against DB tables; no automated generator yet. | Populate chronological `Event` records with `EventClaimSupport` links, date filtering, conflict badges, and source drawer links. |
| **FR-04** | **Cross-Document Contradiction Detection** | DB schema, verification PATCH, notes POST, and `ContradictionCenterView` work; detector stubbed. | Automatically detect temporal, spatial, alibi, and telemetry/document mismatches referencing >=2 `EvidenceClaim` records with severity and investigator verification workflow. |
| **FR-05** | **Cross-Document Evidence Graph** | `EvidenceConnectionsView` renders graph in Demo mode; `mappers.ts` returns `connections: []` in Live mode (no backend endpoint). | Populate `EntityRelationship` + claim-entity graph and expose FastAPI `/connections` (or `/graph`) endpoints consumed cleanly by `EvidenceConnectionsView`. |
| **FR-06** | **Suspect Analysis (Motive, Opportunity, Alibi, Confidence)** | CRUD endpoints & `SuspectProfilesView` operational; automated scoring stubbed. | Analyze and update suspect motive, opportunity, alibi status (`Verified`/`Disputed`/`Invalidated`/`Pending`), conflict count, supporting/opposing citations, and explainable confidence rationales. |
| **FR-07** | **Investigator Follow-Up Q&A (RAG)** | Chat endpoints persist sessions/QAs with pending status; `InvestigationChatView` works in Demo & Live pending states. | Hybrid semantic + lexical retrieval over `EvidenceChunk` & `EvidenceClaim`, outputting separated Verified Facts, Assumptions & Gaps, and Speculation with clickable `QAEvidenceCitation` badges. |
| **FR-08** | **Explainable Confidence Assessments** | Confidence badge fields exist on `Suspect`, `Contradiction`, `InvestigationReport`; no rubric calculation. | Generate structured confidence scores + written justification tied to supporting claim count, contradiction count, and unresolved telemetry/witness gaps. |
| **FR-09** | **Final Investigative Reports & Export** | Report list/detail/versions/JSON+Markdown export endpoints exist; generator stubbed. | Synthesize structured reports persisted in `InvestigationReport` + `ReportVersion` + `ReportEvidenceReference`, preserving version history and exportable Markdown/JSON/PDF-ready output. |
| **FR-10** | **Delta Reinvestigation on New Evidence** | `ReinvestigationView` exists in frontend Demo mode; FastAPI has no reinvestigation endpoint. | Trigger delta reinvestigation when new evidence is uploaded to an investigated case, recomputing entity links, contradictions, suspect alibi statuses, and creating a new `ReportVersion` with `previous -> current` diff. |
| **FR-11** | **Three Predefined Fictional Evaluation Cases** | `frontend/src/data/seedCases.ts` defines all 3 cases; backend `seed.py` seeds partial `CASE-001` & `CASE-002`; `evaluation/benchmark_cases.json` only defines `CASE-001` & `CASE-002`. | Standardize and seed all 3 fictional cases across DB seed/fixtures and isolated `evaluation` answer keys: `CASE-001` Meridian Harbor Archive, `CASE-002` Blackwood Estate Gala, `CASE-003` Vespera Observatory Vault. |

---

## 5. Predefined Benchmark Cases Scope

1. **CASE-001 — The Easy Mystery (Meridian Harbor Archive Ledger Audit):**
   - Core scenario: Missing bearer manifest in Vault B; straightforward keycard swipe vs. handwritten clerk log discrepancy.
   - Primary suspect & focal conflict: Clerk Julian Ward badge `JW-204` (`22:14` Vault B entry vs. `22:15` East Exit claim; `CTR-001`).
2. **CASE-002 — The Twisted Case (Blackwood Estate Gala):**
   - Core scenario: Multi-witness, multi-device discrepancy involving missing ledger/manuscript, keycard swipe `MC-04` (`21:14:08` Wine Cellar #2 vs. `21:15` West Terrace alibi; `CTR-007`), and conflicting catering/security logs.
   - Note: Reconcile minor detail drift between `case_data/sample_cases/blackwood_sample.json` and `frontend/src/data/seedCases.ts` before freezing benchmark ground truth.
3. **CASE-003 — The Impossible Case (Vespera Observatory Vault):**
   - Core scenario: 35-minute thermal sensor blackout (`01:10–01:45 UTC`), `1.4C` ambient rise, biometric token `HS-09` airlock override (`01:12:19 UTC`) vs. workstation `QUARTERS-WS-04` email draft (`01:28:40 UTC`; `CTR-014`), resolved via post-report cron forensic dump (`EV-315` `Quarters_WS04_CronDump.txt`).

---

## 6. Non-Goals (Out of Scope for Current Phase)

- Real-time collaborative multi-user WebSocket editing on a single report draft.
- Handwritten OCR / video frame computer vision pipelines (initial scope focuses on text, tabular, email, DOCX, and text-selectable PDF documents).
- Arbitrary external internet scraping during investigations (investigations remain strictly closed-world over uploaded case evidence).
- Rebuilding or reskinning the Google Stitch frontend layout.

---

## 7. Product Success Metrics

- **Citation Grounding Rate:** 100% of factual claims and timeline events trace to valid `evidence_documents` + `source_locator` spans (no orphan claims).
- **Epistemic Violation Rate:** 0% AI-generated outputs persisted with `ORIGINAL_SOURCE` or `VERIFIED_OBSERVATION` labels.
- **3-Case Evaluation Score:** >= 85% weighted score across `evaluation/rubric.json` criteria (source attribution, timeline accuracy, contradiction precision, false-certainty avoidance, reinvestigation delta accuracy).
- **End-to-End Traceability:** Every reinvestigation creates an immutable `ReportVersion` diff and `InvestigationAuditHistory` record.
