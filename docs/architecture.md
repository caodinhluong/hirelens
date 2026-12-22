# HireLens Architecture & Design Decisions

## 1. Hybrid Retrieval Pipeline (PostgreSQL FTS + `pgvector` HNSW + RRF)

Pure keyword search misses semantic synonyms (`k8s` vs `Kubernetes`, `pg` vs `PostgreSQL`), while pure vector search can overlook exact technical identifiers (`EXPLAIN ANALYZE`, `PgBouncer`, `p99`). HireLens runs both inside a single PostgreSQL 16 database and fuses their ranks using **Reciprocal Rank Fusion (RRF)**:

1. **Lexical Branch (GIN `tsvector`)**:
   - `candidates.search_tsv` is a `GENERATED ALWAYS AS (to_tsvector('english', ...)) STORED` column indexed with `GIN`.
   - Default JD ranking builds an `OR`-joined canonical skill + role token `tsquery`; custom recruiter queries use `websearch_to_tsquery('english', q)`.
   - Ranked by `ts_rank_cd(search_tsv, tsq) DESC`.

2. **Semantic Branch (`pgvector` HNSW)**:
   - `candidates.embedding` and `jobs.embedding` store unit-norm `vector(384)` representations indexed with `USING hnsw (embedding vector_cosine_ops)`.
   - The deterministic 384-dimensional embedder partitions the unit hypersphere into three structured subspaces:
     - Dimensions `0..63`: Canonical IT taxonomy axes (ensuring all aliases collapse onto the exact same semantic axis).
     - Dimensions `64..79`: Engineering domain clusters (`Backend`, `Frontend`, `Database`, `Infra`, `Architecture`, `AI/Data`, `Mobile`, `Quality`).
     - Dimensions `80..383`: Blake2b signed feature hashing over normalized unigrams and bigrams.
   - Ranked by cosine distance `(embedding <=> qvec) ASC`.

3. **Reciprocal Rank Fusion (`k = 60`)**:
   $$\text{RRF}(c) = \frac{1}{60 + \text{rank}_{\text{FTS}}(c)} + \frac{1}{60 + \text{rank}_{\text{vec}}(c)}$$

---

## 2. Explainable Composite Fit Scoring

To keep recruiter decisions auditable and bias-resistant, HireLens computes a transparent 0–100 composite score:

| Weight | Component | Formula |
| :---: | :--- | :--- |
| **45%** | Must-Have Skill Coverage | `matched_must_have / total_must_have * 100` |
| **25%** | Hybrid Retrieval Signal | `0.55 * RRF_normalized + 0.45 * cosine_similarity * 100` |
| **15%** | Verified Experience Alignment | `min(candidate_years / job.min_years, 1.0) * 100` |
| **15%** | Nice-to-Have Skill Bonus | `matched_nice_to_have / total_nice_to_have * 100` |

### Verbatim Offset Citation Guarantee
Every extracted skill stores up to 2 verbatim supporting quotes (`quote`, `matched_term`, `start`, `end`) satisfying `resume_text[start:end] == quote`. The Next.js `ResumeHighlighter` merges overlapping intervals cleanly to render exact inline proof highlights without altering source prose.

### Overlapping Timeline Experience Calculation
Rather than blindly summing role durations (which rewards overlapping part-time or freelance dates) or trusting self-reported headline numbers, `estimate_years_experience`:
1. Extracts `MM/YYYY - MM/YYYY` and `YYYY - Present` intervals while filtering lines tagged with education keywords (`University`, `Bachelor`, `B.S.`, `GPA`).
2. Sorts and merges overlapping month intervals before summing distinct working months.

---

## 3. Gap-Targeted Rubric Interview & Anti-Fluff Penalty

Every generated interview adapts to the specific candidate's strengths and blind spots:

- **Q1 (`CORE_DEEP_DIVE`, 30%)**: Quotes the candidate's own CV line for their primary matched skill and asks for metrics & trade-offs.
- **Q2 (`SYSTEM_TRADEOFF`, 25%)**: Tests 10x traffic spike isolation and zero-data-loss mechanics on their secondary core skill.
- **Q3 (`SKILL_GAP_PROBE`, 25%)**: Explicitly names up to 2 `missing_must_have` skills from the JD to evaluate honest transferable mental models (falls back to `ZERO_GAP_STRESS_TEST` if coverage is 100%).
- **Q4 (`INCIDENT_DEBUGGING`, 20%)**: Tests production troubleshooting on the classic low-CPU / high-p99-latency lock/I/O signature.

### 4-Dimension Grading & Anti-Fluff Guardrail
Each response is scored across `Technical Specificity` (35%), `Quantified Metrics` (25%), `Trade-off Reasoning` (25%), and `Structure & Clarity` (15%) on a `0–5` scale, then converted to `0–100`.

Generic interview filler (`"passionate team player"`, `"synergy"`, `"cutting-edge"`, `"think outside the box"`, `"give 110%"`) combined with low technical mechanism density triggers a visible **Anti-Fluff Penalty** (up to `-18 pts` per question), preventing buzzword-stuffed answers from passing the `HIRE` threshold (`>= 68`).
