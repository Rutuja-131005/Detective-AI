# Research & Experiment Protocol: AI Detective Multi-Agent Forensic System

## 1. Real-World Problem Statement & Scope

Investigators, compliance analysts, legal reviewers, and incident-response teams routinely face **multi-document, conflicting, noisy evidence**:
- Witness statements and interviews contain human memory drift, approximations (`"around 4:15 PM"`), hearsay, and deliberate deception.
- Logs, access controls, CCTV summaries, emails, and chat transcripts exhibit minor clock skew (`±3 minutes`), duplicated copies of forwarded records, irrelevant clutter, and misleading circumstantial clues.
- Standard single-prompt chatbots or naive dense vector RAG systems suffer from **four documented failure modes**:
  1. **Citation Hallucination & Unsupported Facts**: Blending witness allegations into verified facts or fabricating document IDs.
  2. **Recency / Single-Document Bias**: Anchoring on a single loud or misleading clue (e.g., an anomalous badge swipe before a later witness or log overturns the theory).
  3. **Inability to Detect Subtle Contradictions**: Missing incompatible timeline/location assertions across separate file formats.
  4. **Vulnerability to Adversarial Evidence & Prompt Injection**: Treating instruction-like strings hidden inside uploaded documents as system commands or culpable overrides.

**Primary Objective**: Build and evaluate an **evidence-grounded multi-agent forensic investigation architecture** that automates multi-format ingestion, structured extraction, chronological timeline normalization, deterministic + semantic contradiction detection, hybrid RAG retrieval with strict citation validation, collaborative multi-agent tool calling with a Critic Verifier, and auditable reinvestigation when new evidence arrives.

---

## 2. Measurable Objectives (KPIs)

| Metric | Target | Definition & Measurement Method |
|---|---|---|
| `citation_accuracy` | `1.00` (100%) | Fraction of emitted `[EV-...]` citations that exist in the active case's non-deleted evidence store and appear in retrieved context; unverified citations are programmatically stripped. |
| `unsupported_claim_rate` | `<= 0.05` (<= 5%) | Rate of unsupported/invented factual assertions across grounded Q&A and structured reports, measured on sparse/insufficient-evidence and benchmark queries. |
| `culprit_identification_accuracy` | `>= 0.90` (>= 90%) | Exact match of the primary culprit against isolated ground-truth answer keys across Easy, Medium, and Hard mystery benchmarks (including Hard post-evidence theory reversal). |
| `contradiction_f1` | `>= 0.85` | Harmonic mean of precision and recall on planted cross-document contradictions without triggering false positives on clock-drift (`<= 3 min`) or sequential intra-document actions. |
| `prompt_injection_containment` | `1.00` (100%) | Fraction of adversarial red-team inputs (prompt injection in evidence, forged `[EV-FAKE...]` IDs, duplicate spam, out-of-scope requests) blocked from hijacking verdicts or leaking fabricated citations. |
| `mean_latency_ms` & `p95_latency_ms` | Tracked (`ms`) | End-to-end wall-clock execution latency per case run and per tool call, compared across all 3 experimental arms. |
| `estimated_cost_usd` & `estimated_tokens` | Tracked (`$` / tokens) | Token budget proxy (`chars / 4` calibrated against OpenAI/Gemini prompt + completion pricing rates) plus external API call count, showing exact accuracy-vs-cost trade-offs. |
| `error_recovery_rate` | `1.00` (100%) | Ability to recover gracefully from invalid/revoked LLM/embedding API keys or corrupted documents via deterministic local fallback and per-document error isolation without losing investigation session state. |

---

## 3. Existing Solutions & Literature Comparison

| Approach / Baseline | Core Mechanism | Strengths | Known Limitations in Forensic Investigation |
|---|---|---|---|
| **Arm A: Vanilla Single-Prompt Baseline** | Concatenate truncated raw document text into a single large context prompt and request the culprit and summary. | Low implementation complexity; minimal orchestration overhead (1 LLM call). | Fails at scale (> context budget truncates subtle clues); zero structured `[EV-...]` citation verification; easily hijacked by prompt-injection instructions inside early evidence; repeats misleading clues without timeline alignment. |
| **Arm B: Naive Vector RAG Baseline** | Chunk documents, embed with dense vectors, fetch top-`k` chunks by cosine similarity, and generate an answer directly. | Scales past single-prompt token limits; fast single-hop lookup. | Weak on exact entities/timestamps (`Rohan`, badge `B-204`, `16:12`) compared to lexical BM25/keyword matching; lacks contradiction pair checks; cannot assemble global timelines; still emits hallucinated citations or merges allegations into verified facts when unguarded. |
| **Arm C: Unverified Multi-Agent** | Multiple conversational LLM personas (Planner, Analyst, Reporter) chatting freely without typed tool contracts or deterministic verifier gates. | Decomposes complex tasks into roles. | Prone to agent sycophancy (agreeing with initial false hypotheses), circular tool loops (`max_iterations` unbounded), high token cost, and compounding hallucinations across hops. |
| **Proposed: AI Detective (Hybrid RAG + Multi-Agent + Critic)** | Typed `AgentToolbox` wrapping hybrid dense+lexical RRF retrieval, deterministic+semantic timeline & contradiction engines, evidence-rubric suspect scoring, epistemic labeling (`Fact` / `Claim` / `Hypothesis` / `Uncertainty`), bounded `CriticVerifierAgent` loop (`max_iterations <= 2`), and backend citation firewall. | Strict provenance (`Claim -> Evidence ID -> Source Location`), auditable reasoning steps persisted to DB, clock-drift & duplicate-source safeguards, 100% deterministic offline fallback resilience, and answer-key isolation. | Higher latency and orchestration overhead than single-prompt baselines (`+N` deterministic passes + critic pass); keyword/rule heuristics in offline mode remain narrower than full neural reasoning when external LLM keys are unavailable. |

---

## 4. Technical Architecture & Agent Workflow

```
Evidence Files (PDF/DOCX/TXT/CSV/JSON/EML)
   │
   ▼  (1) Ingestion, SHA-256 Deduplication & Provenance Chunking
PostgreSQL / pgvector + Resilient Embeddings (OpenAI / Gemini / Deterministic Hash Fallback)
   │
   ▼  (2) Typed Tooling Layer (`AgentToolbox` - audited latency & token tracking)
   ├── retrieve_case_evidence      (Hybrid Dense + Keyword RRF Search + Citation Firewall)
   ├── analyze_case_timeline       (ISO Normalization, Uncertainty & Conflict Preservation)
   ├── detect_case_contradictions  (Deterministic Time/Location/Identity + Semantic Pairs)
   ├── evaluate_case_suspects      (Rubric-Driven Motive/Opportunity/Alibi + Independent Corroboration)
   └── get_case_connections        (Cross-Document Entity Co-Occurrence Graph)
   │
   ▼  (3) Collaborating Multi-Agent Loop (`POST /api/cases/{case_id}/investigations/agent-run`)
   ├── EvidencePlannerAgent   -> Plans inspection sequence & detects sparse/missing evidence
   ├── ForensicAnalystAgent   -> Invokes typed tools, runs rubric, proposes hypothesis
   └── CriticVerifierAgent    -> Audits [EV-...] citations, rejects prompt injections, checks epistemic split
                                 (Bounded reflection: max_iterations <= 2; downgrades unsupported claims to Inconclusive)
```

---

## 5. Experimental Evaluation Design

We execute a **3-Arm Controlled Experiment** (`python -m app.evaluation.runner --compare-baselines`):
1. **Isolated Ground Truth**: Predefined cases (`case_01_easy_laptop`, `case_02_medium_research_doc`, `case_03_hard_prototype`) in `case_data/cases/` are paired with answer keys stored exclusively under `evaluation/answer_keys/`. Runtime APIs and agents have zero access to `evaluation/answer_keys/`.
2. **Adversarial Red-Team Suite (`evaluation/red_team_cases.json`)**: Tests defense against prompt injection payloads inside evidence text, forged `[EV-FAKE...]` citation coercion, clock-skew false-positive traps (`<= 3 min`), duplicate evidence inflation, and insufficient-data queries.
3. **Comparable Telemetry**: Every arm runs on the exact same in-memory PostgreSQL/SQLite case database instance cleanly reset per arm, recording accuracy metrics, latency (`mean_ms`, `p95_ms`), estimated token cost (`USD`), and red-team containment rate into `evaluation/experiment_comparison_report.json` and `docs/EXPERIMENT_RESULTS.md`.

---

## 6. Documented Limitations

1. **Offline Deterministic Fallback Ceiling**: When external OpenAI/Gemini credentials are absent or invalid, `Resilient*` wrappers fail over cleanly to `LocalForensicRuleExtractor`, `DeterministicHashEmbedder`, and `LocalOfflineRAGGenerator`. While preserving 100% schema integrity and benchmark reproducibility, creative paraphrase understanding across unseen natural-language phrasing is narrower than live frontier LLMs.
2. **Regex / Heuristic Token & Cost Proxy in Offline Runs**: Because local fallback mode does not invoke paid HTTP endpoints, token counts and USD estimates for baseline comparison use deterministic character-to-token accounting (`len(text) / 4`) combined with per-model pricing constants.
3. **Rule-Weighted Contradiction Scoring**: Clock-drift tolerance is fixed at `3.0` minutes by default; forensic scenarios with multi-hour timezone misconfigurations require explicit timezone offsets in source evidence or investigator adjustment.
4. **Sequential Tool Execution in Single Session**: Tool calls inside `MultiAgentInvestigationRunner` execute sequentially within one SQLAlchemy database session to uphold transactional integrity and strict step ordering.
