from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Sequence, Set

from app.engine.hybrid import compute_rrf, cosine_similarity, embed_text
from app.engine.interview import generate_screening_questions, grade_interview

# Deterministic labeled golden corpus for reproducible IR & Anti-Fluff regression benchmarks.
GOLDEN_CORPUS: List[Dict[str, Any]] = [
    {
        "id": "go-pay",
        "text": (
            "Staff Go Backend Engineer: architected 14 payment microservices in Golang and gRPC handling 18k req/s. "
            "Tuned PostgreSQL partitions with EXPLAIN ANALYZE, PgBouncer, Redis Lua rate limiters, Kafka outbox, "
            "and Kubernetes EKS clusters managed via Terraform and Prometheus."
        ),
    },
    {
        "id": "ai-rag",
        "text": (
            "Staff AI & Full-Stack Engineer: built hybrid retrieval LLM/RAG search engine with Python FastAPI, "
            "PostgreSQL pgvector HNSW, and Reciprocal Rank Fusion achieving 92% recall@5. "
            "Built citation UI in TypeScript, React, Next.js App Router, Tailwind CSS, Docker and Redis caching."
        ),
    },
    {
        "id": "ml-nlp",
        "text": (
            "Senior ML & NLP Engineer: designed document parsing, embeddings, PyTorch rerankers, and LLM/RAG "
            "evaluation harnesses in Python, FastAPI, pgvector, Scikit-Learn, Airflow and DuckDB."
        ),
    },
    {
        "id": "sre-k8s",
        "text": (
            "Platform SRE & DevOps Engineer: operated multi-region Kubernetes k8s clusters with Helm, Terraform, "
            "ArgoCD, Prometheus, OpenTelemetry tracing, Linux hardening, Docker, and Kafka log ingestion."
        ),
    },
    {
        "id": "ts-saas",
        "text": (
            "Senior Full-Stack TypeScript Engineer: shipped SaaS CRM platforms in TypeScript, React, Next.js, "
            "Node.js, Express, PostgreSQL, Stripe webhooks, Redis rate limiting, Vitest and Playwright E2E."
        ),
    },
    {
        "id": "fe-ui",
        "text": (
            "Frontend UI Engineer: responsive design systems in React, Next.js, TypeScript, Tailwind CSS, "
            "Figma handoff, Core Web Vitals LCP optimization, and Playwright UI testing."
        ),
    },
]

GOLDEN_QUERIES: List[Dict[str, Any]] = [
    {
        "query": "golang grpc payment microservices kubernetes terraform",
        "relevant": {"go-pay"},
    },
    {
        "query": "python fastapi pgvector hybrid rag nextjs citation",
        "relevant": {"ai-rag", "ml-nlp"},
    },
    {
        "query": "kubernetes argocd helm prometheus opentelemetry sre",
        "relevant": {"sre-k8s", "go-pay"},
    },
    {
        "query": "pytorch embeddings reranker nlp airflow duckdb",
        "relevant": {"ml-nlp"},
    },
    {
        "query": "typescript react nextjs stripe webhooks playwright",
        "relevant": {"ts-saas", "fe-ui"},
    },
    {
        "query": "postgresql explain analyze redis lua outbox kafka",
        "relevant": {"go-pay"},
    },
]

_WORD_RE = re.compile(r"[a-z0-9+#.]{2,}")


def _bm25_like_score(query: str, doc_text: str) -> float:
    q_terms = _WORD_RE.findall(query.lower())
    if not q_terms:
        return 0.0
    doc_tokens = _WORD_RE.findall(doc_text.lower())
    tf: Dict[str, int] = {}
    for tok in doc_tokens:
        tf[tok] = tf.get(tok, 0) + 1
    score = 0.0
    for term in set(q_terms):
        count = tf.get(term, 0)
        if count > 0:
            score += 1.0 + math.log1p(count)
    return score / math.sqrt(max(1, len(doc_tokens)))


def _reciprocal_rank(ordered_ids: Sequence[str], relevant: Set[str]) -> float:
    for idx, doc_id in enumerate(ordered_ids, start=1):
        if doc_id in relevant:
            return 1.0 / idx
    return 0.0


def _recall_at_k(ordered_ids: Sequence[str], relevant: Set[str], k: int = 3) -> float:
    if not relevant:
        return 1.0
    hits = sum(1 for doc_id in ordered_ids[:k] if doc_id in relevant)
    return hits / len(relevant)


def _ndcg_at_k(ordered_ids: Sequence[str], relevant: Set[str], k: int = 3) -> float:
    dcg = 0.0
    for idx, doc_id in enumerate(ordered_ids[:k], start=1):
        rel = 1.0 if doc_id in relevant else 0.0
        dcg += rel / math.log2(idx + 1)
    ideal_hits = min(k, len(relevant))
    idcg = sum(1.0 / math.log2(idx + 1) for idx in range(1, ideal_hits + 1))
    return (dcg / idcg) if idcg > 0 else 0.0


def run_retrieval_and_rubric_eval(rrf_k: int = 60) -> Dict[str, Any]:
    """
    Execute HireLens's reproducible AI quality benchmark:
      1. Compare FTS-only vs Dense Vector-only vs Hybrid RRF (k=60) on the golden query set
         measuring MRR, Recall@3, and NDCG@3.
      2. Verify Anti-Fluff Rubric separation between concrete engineering answers and buzzword fluff.
    """
    doc_vecs = {doc["id"]: embed_text(doc["text"]) for doc in GOLDEN_CORPUS}

    fts_mrrs: List[float] = []
    vec_mrrs: List[float] = []
    hyb_mrrs: List[float] = []
    hyb_recalls: List[float] = []
    hyb_ndcgs: List[float] = []
    per_query: List[Dict[str, Any]] = []

    for item in GOLDEN_QUERIES:
        q = item["query"]
        relevant: Set[str] = item["relevant"]
        q_vec = embed_text(q)

        fts_scored = sorted(
            [(doc["id"], _bm25_like_score(q, doc["text"])) for doc in GOLDEN_CORPUS],
            key=lambda x: (-x[1], x[0]),
        )
        vec_scored = sorted(
            [(doc["id"], cosine_similarity(q_vec, doc_vecs[doc["id"]])) for doc in GOLDEN_CORPUS],
            key=lambda x: (-x[1], x[0]),
        )

        fts_rank_map = {doc_id: idx for idx, (doc_id, _) in enumerate(fts_scored, start=1)}
        vec_rank_map = {doc_id: idx for idx, (doc_id, _) in enumerate(vec_scored, start=1)}

        hyb_scored = sorted(
            [
                (
                    doc["id"],
                    compute_rrf(fts_rank_map[doc["id"]], vec_rank_map[doc["id"]], k=rrf_k),
                )
                for doc in GOLDEN_CORPUS
            ],
            key=lambda x: (-x[1], x[0]),
        )

        fts_order = [d for d, _ in fts_scored]
        vec_order = [d for d, _ in vec_scored]
        hyb_order = [d for d, _ in hyb_scored]

        fts_rr = _reciprocal_rank(fts_order, relevant)
        vec_rr = _reciprocal_rank(vec_order, relevant)
        hyb_rr = _reciprocal_rank(hyb_order, relevant)
        hyb_r3 = _recall_at_k(hyb_order, relevant, k=3)
        hyb_n3 = _ndcg_at_k(hyb_order, relevant, k=3)

        fts_mrrs.append(fts_rr)
        vec_mrrs.append(vec_rr)
        hyb_mrrs.append(hyb_rr)
        hyb_recalls.append(hyb_r3)
        hyb_ndcgs.append(hyb_n3)

        per_query.append(
            {
                "query": q,
                "relevant": sorted(relevant),
                "top_3_hybrid": hyb_order[:3],
                "fts_rr": round(fts_rr, 3),
                "vector_rr": round(vec_rr, 3),
                "hybrid_rr": round(hyb_rr, 3),
                "recall_at_3": round(hyb_r3, 3),
                "ndcg_at_3": round(hyb_n3, 3),
            }
        )

    # 2. Anti-Fluff Rubric calibration check
    questions = generate_screening_questions(
        job_title="Senior Backend Engineer",
        must_have_skills=["Go", "PostgreSQL", "Kubernetes"],
        matched_must_have=["Go", "PostgreSQL"],
        missing_must_have=["Kubernetes"],
        evidence_map={},
        years_experience=5.0,
    )
    strong_ans = {
        q["id"]: (
            "In production on Go and PostgreSQL we hit connection pool exhaustion and lock contention at 14,000 req/s "
            "because unindexed queries stalled workers. We used EXPLAIN ANALYZE, PgBouncer, composite B-Tree indexes, "
            "Redis singleflight caching, and circuit breaker backpressure. This cut p99 latency from 450ms to 42ms (90% reduction), "
            "accepting a 3s eventual consistency trade-off on analytics replicas."
        )
        for q in questions
    }
    fluff_ans = {
        q["id"]: (
            "I am a passionate team player and fast learner using cutting-edge synergy and best practices "
            "to think outside the box in a dynamic environment and give 110%."
        )
        for q in questions
    }
    strong_grade = grade_interview(questions, strong_ans)
    fluff_grade = grade_interview(questions, fluff_ans)
    separation_delta = round(float(strong_grade["overall_score"]) - float(fluff_grade["overall_score"]), 1)

    n = len(GOLDEN_QUERIES)
    return {
        "dataset_size": n,
        "rrf_k": rrf_k,
        "fts_mrr": round(sum(fts_mrrs) / n, 4),
        "vector_mrr": round(sum(vec_mrrs) / n, 4),
        "hybrid_mrr": round(sum(hyb_mrrs) / n, 4),
        "hybrid_recall_at_3": round(sum(hyb_recalls) / n, 4),
        "hybrid_ndcg_at_3": round(sum(hyb_ndcgs) / n, 4),
        "strong_rubric_score": float(strong_grade["overall_score"]),
        "fluff_rubric_score": float(fluff_grade["overall_score"]),
        "fluff_separation_delta": separation_delta,
        "passed_quality_gate": (
            (sum(hyb_mrrs) / n) >= 0.85
            and (sum(hyb_recalls) / n) >= 0.90
            and separation_delta >= 45.0
        ),
        "per_query": per_query,
    }
