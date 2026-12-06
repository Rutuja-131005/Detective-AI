# AI Detective — End-to-End Investigation Workflow Diagram

## System & Investigation Pipeline

```mermaid
flowchart TD
    U["Investigator Browser (http://localhost:3000)"] -->|"Open Workspace / Cases"| FE["React 19 + Vite UI"]
    FE -->|"Axios /api/* Proxy"| PX["Express Preview Server (:3000)"]
    PX -->|"Proxy /api/cases* & /api/auth*"| API["FastAPI REST Backend (:8000)"]

    subgraph INGEST["1. Case & Evidence Ingestion"]
        API --> C["Create Case & Suspects"]
        C --> UP["POST /evidence/upload (PDF, DOCX, CSV, JSON, EML, TXT)"]
        UP --> VAL["Validate Size, Extension, Magic Bytes & SHA-256"]
        VAL --> PARSE["Parse Document & Source Locators (Page, Line, Row)"]
        PARSE --> CHUNK["Build Overlapping Source Chunks"]
        CHUNK --> DB[("PostgreSQL + pgvector / Local SQLite")]
    end

    subgraph AI["2. AI Extraction & Analytical Engines"]
        CHUNK --> EXT["Structured Extraction (Entities, Claims, Events, Relationships)"]
        CHUNK --> EMB["Vector Embeddings Storage"]
        EXT --> TL["Timeline Engine (UTC Normalization, Grouping & Conflict Flags)"]
        EXT --> CTR["Contradiction Engine (8 Categories + Clock-Drift & Hearsay Guards)"]
        EXT --> GRAPH["Graph & Findings Builder (Actor -> Event -> Document)"]
        TL --> SUS["Suspect Evaluator (10 Dimensions + 6-Factor Confidence Rubric)"]
        CTR --> SUS
    end

    subgraph INV["3. Investigation, Q&A, Reporting & Reinvestigation"]
        SUS --> ORCH["Master Orchestrator (14-Step Reasoning Trace)"]
        ORCH --> RPT["15-Section Final Report (v1.0) & PDF Export"]
        EMB --> RAG["Hybrid RAG Q&A (Semantic + Keyword + Citation Validator)"]
        UP2["Upload Post-Report Evidence"] --> REINV["Reinvestigation Engine (Preserves v1.0, Diffs -> v2.0)"]
    end
```

## File Upload Sequence

```mermaid
sequenceDiagram
    participant User as Investigator Browser
    participant UI as EvidenceUploadView
    participant Proxy as Express Proxy (:3000)
    participant API as FastAPI Upload Route (:8000)
    participant Store as Storage + Parser + Extraction
    participant DB as Database

    User->>UI: Select / Drop Files or Paste Text
    User->>UI: Click "Process Evidence"
    UI->>Proxy: POST /api/cases/{id}/evidence/upload (multipart/form-data)
    Proxy->>API: Forward binary stream + metadata
    API->>Store: Validate file + compute SHA-256 + save to uploads dir
    Store->>Store: Parse text + preserve page/line/row locators + chunk
    Store->>DB: Save EvidenceDocument, EvidenceChunk, Extracted Entities/Claims
    API-->>UI: 201 Created (doc IDs & extraction status)
    UI-->>User: Refresh case + show "View in Explorer"
```
