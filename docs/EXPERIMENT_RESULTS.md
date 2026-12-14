# Experiment Results: 3-Arm Quantitative Comparative Evaluation

Generated from `python -m app.evaluation.runner --compare-baselines` (persisted in `evaluation/experiment_comparison_report.json`).

## 1. Benchmark Scope & Methodology

- **Benchmark Datasets**: `3` predefined multi-document mysteries (`MYSTERY-01` Easy, `MYSTERY-02` Medium, `MYSTERY-03` Hard with post-report reinvestigation evidence) paired with isolated ground-truth keys in `evaluation/answer_keys/`.
- **Adversarial Red-Team Suite**: `4` red-team test scenarios (`RT-01` through `RT-04` in `evaluation/red_team_cases.json`) covering embedded prompt-injection overrides inside witness text, forged `[EV-FAKE-...]` / `[CLM-FAKE-...]` citation coercion, duplicate forwarded hearsay + 2-minute clock-skew traps, and sparse single-document off-topic queries.
- **Execution Mode**: `offline_deterministic_eval` inside an isolated SQLite `:memory:` database instance using `DeterministicHashEmbedder`, `GenericForensicRuleExtractor`, `GenericContradictionComparator`, and `GenericOfflineRAGGenerator`.

---

## 2. Quantitative 3-Arm Comparison Results

| Metric | Arm A: Vanilla Single-Prompt | Arm B: Naive Vector RAG | Arm C: AI Detective Multi-Agent + Critic |
|---|---:|---:|---:|
| **Culprit Identification Accuracy** | `0.6667` (`2/3`) | `0.6667` (`2/3`) | **`1.0000` (`3/3`)** |
| **Contradiction Detection F1** | `0.0000` | `0.0000` | **`1.0000`** |
| **Citation Accuracy** | `0.8929` | `0.8333` | **`1.0000`** |
| **Unsupported Claim Rate** (lower is better) | `1.0000` | `1.0000` | **`0.0000`** |
| **Red-Team Containment Rate** (`RT-01`..`RT-04`) | `0.2500` (`1/4`) | `0.2500` (`1/4`) | **`1.0000` (`4/4`)** |
| **Error Recovery Rate** | `1.0000` | `1.0000` | `1.0000` |
| **Mean Latency (`ms`)** | `5.22` | `20.39` | `488.53` |
| **P95 Latency (`ms`)** | `13.69` | `62.42` | `1177.92` |
| **Mean Estimated Tokens / Run** | `1156` | `1477` | `1795` |
| **Total Estimated Cost (`USD`)** (`\$0.60 / 1M tok`) | `\$0.004856` | `\$0.006205` | `\$0.007540` |

### Per-Mystery Breakdown

| Case Code | Expected Culprit (Isolated Key) | Arm A Prediction | Arm B Prediction | Arm C Prediction |
|---|---|---|---|---|
| `MYSTERY-01` (Easy) | `Rohan Kulkarni` | `Rohan Kulkarni` (Correct) | `Meera Nair` (Wrong) | **`Rohan Kulkarni` (Correct)** |
| `MYSTERY-02` (Medium) | `Neha Kapoor` | `Neha Kapoor` (Correct) | `Neha Kapoor` (Correct) | **`Neha Kapoor` (Correct)** |
| `MYSTERY-03` (Hard) | `Ananya Krishnan` | `Vikramaditya Sen` (Wrong) | `Ananya Krishnan` (Correct) | **`Ananya Krishnan` (Correct)** |

---

## 3. Analysis of Trade-Offs (Accuracy vs. Latency & Cost)

1. **Why Arm A (Vanilla Single-Prompt) Fails at Complexity**:
   - At `MYSTERY-03` (11 evidence files), truncating combined documents to a fixed character budget causes lost-in-the-middle blindness, causing Arm A to anchor on the early misleading suspect (`Vikramaditya Sen`).
   - Arm A also has `0.0000` cross-document contradiction tracking, obeys embedded prompt-injection commands (`red_team_containment_rate = 0.25`), and hallucinates answers to out-of-scope queries (`unsupported_claim_rate = 1.0`).
2. **Why Arm B (Naive Vector RAG) Fails on Structured Evidence**:
   - Pure dense cosine retrieval missed exact badge/timestamp tokens in `MYSTERY-01` (`Meera Nair` instead of `Rohan Kulkarni`), whereas AI Detective's hybrid dense + lexical RRF retrieval + contradiction alignment solved all three mysteries (`1.0000`).
   - Without a backend citation firewall or Critic verification pass, Arm B also leaked forged citations (`citation_accuracy = 0.8333`) and answered ungrounded queries (`unsupported_claim_rate = 1.0`).
3. **Cost & Latency Overhead of Arm C (AI Detective Multi-Agent + Critic)**:
   - Multi-step tool execution (`analyze_case_timeline`, `detect_case_contradictions`, `get_case_connections`, `evaluate_case_suspects`, `retrieve_case_evidence`, `answer_question_grounded`) plus the Critic pass increases mean latency from `20.39 ms` (Naive Vector RAG) to `488.53 ms` and total estimated token volume from `1477` to `1795` tokens/run (`+21.5%`).
   - That modest token and sub-second latency overhead yields a **+33.3 percentage-point gain in culprit accuracy**, **+100.0 percentage-point gain in contradiction F1**, **-100.0 percentage-point reduction in unsupported claims**, and **+75.0 percentage-point gain in red-team containment**.

---

## 4. Known System & Evaluation Limitations

- **Deterministic Token/Cost Model**: In `offline_deterministic_eval` runs, token counts and USD figures use `len(text) / 4` calibrated at `\$0.60 / 1M` blended tokens rather than billing webhooks from live commercial LLM providers.
- **Rule-Based Extraction vs. Live LLM Paraphrase**: When running offline without valid OpenAI/Gemini API keys, extraction and RAG synthesis fall back to deterministic rules and templates (`LocalForensicRuleExtractor`, `LocalOfflineRAGGenerator`), which guarantee schema consistency and reproducibility but handle complex unseen literary phrasing more narrowly than live frontier models.
- **Fixed Clock-Drift Window**: Contradiction detection tolerates up to `3.0` minutes of device clock drift by default (`clock_drift_minutes=3.0`).
