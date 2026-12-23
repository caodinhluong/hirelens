# ADR-001: Hybrid pgvector HNSW + FTS RRF Retrieval with Reproducible Eval Harness

## Status
Accepted (v2.0.0)

## Context
Keyword-only ATS search misses semantic equivalents (`k8s` vs `Kubernetes`, `Golang` vs `Go`, `rag` vs `LLM/RAG`), while dense vector search alone can under-rank exact error codes or rare protocol names (`PgBouncer`, `EXPLAIN ANALYZE`). Furthermore, AI screening systems frequently drift silently when embedding parameters, taxonomy rules, or rubric penalties change without an automated evaluation gate.

## Decision
1. **Single-Query Hybrid RRF in PostgreSQL 16 + `pgvector`**:
   - Maintain a `STORED GENERATED tsvector` column with a `GIN` index alongside a 384-dim unit-normalized `vector(384)` column with an `HNSW (vector_cosine_ops)` index.
   - Fuse both rank lists inside one SQL CTE using Reciprocal Rank Fusion (`k = 60`):
     `RRF(d) = 1 / (60 + rank_fts(d)) + 1 / (60 + rank_vec(d))`.
2. **Customizable Per-Job Scoring Weights**:
   - Store validated JSONB weights (`must_have + hybrid_rrf + experience + nice_to_have == 100.0`) on each `jobs` row so `HIRING_MANAGER` users can tune ranking priorities live without touching embeddings.
3. **Golden-Set Retrieval & Anti-Fluff Eval Harness (`engine/eval_harness.py`)**:
   - Benchmark FTS-only vs Dense Vector vs Hybrid RRF on a deterministic labeled query set computing `MRR`, `Recall@3`, and `NDCG@3`, alongside an anti-fluff rubric separation check (`strong_score - fluff_score >= 45 pts`), persisting every run in `eval_runs`.

## Consequences
- Every ranking decision exposes transparent retrieval signals (`fts_rank`, `vector_rank`, `cosine_similarity`, `rrf_raw`) and 4-factor score breakdowns.
- Hiring Managers and CI can verify quality gates (`Hybrid MRR >= 0.85`, `Recall@3 >= 0.90`, `Fluff Separation >= 45 pts`) reproducibly on every release.
