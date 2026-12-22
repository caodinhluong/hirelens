from __future__ import annotations

import math

from app.engine.hybrid import (
    EMBEDDING_DIM,
    compute_rrf,
    cosine_similarity,
    embed_text,
    score_candidate_fit,
)
from app.engine.interview import generate_screening_questions, grade_interview
from app.engine.parser import extract_text_from_upload
from app.engine.taxonomy import (
    estimate_years_experience,
    extract_skills_with_evidence,
    normalize_skill,
)


def test_taxonomy_alias_normalization_and_no_false_go_match():
    assert normalize_skill("k8s") == "Kubernetes"
    assert normalize_skill("postgres") == "PostgreSQL"
    assert normalize_skill("golang") == "Go"
    assert normalize_skill("nextjs") == "Next.js"
    assert normalize_skill("rag") == "LLM/RAG"

    prose = "We are ready to go live with our marketing campaign and React frontend."
    skills, evidence = extract_skills_with_evidence(prose)
    assert "React" in skills
    assert "Go" not in skills
    assert "React" in evidence


def test_verbatim_evidence_offsets_match_source_text():
    resume = (
        "Tran Van An\n"
        "- Built distributed microservices in Go (Golang) with PostgreSQL and k8s Helm charts.\n"
        "- Reduced p99 latency from 320ms to 38ms using Redis Lua rate limiting.\n"
    )
    skills, evidence = extract_skills_with_evidence(resume)
    for expected in ("Go", "PostgreSQL", "Kubernetes", "Redis", "Microservices"):
        assert expected in skills
        quotes = evidence[expected]
        assert len(quotes) >= 1
        q = quotes[0]
        assert resume[int(q["start"]) : int(q["end"])] == q["quote"]


def test_experience_estimator_merges_overlapping_intervals_and_ignores_university():
    resume = (
        "Senior Engineer — Alpha (01/2020 - 12/2023)\n"
        "Advisor (Part-time) — Beta (06/2021 - 06/2023)\n"
        "B.S. Computer Science — National University (2015 - 2019)\n"
    )
    # 01/2020 - 12/2023 is 4.0 years; overlapping 2021-2023 must NOT inflate to 6 years; university excluded.
    years = estimate_years_experience(resume, reference_year=2026)
    assert 3.9 <= years <= 4.1


def test_hybrid_embeddings_unit_norm_and_rrf_ranking():
    jd_vec = embed_text(
        "Senior Go Backend Engineer with PostgreSQL, Kubernetes, Redis, Docker, and gRPC.",
        explicit_skills=["Go", "PostgreSQL", "Kubernetes", "Redis", "Docker", "gRPC"],
    )
    strong_vec = embed_text(
        "Built 12 Golang gRPC microservices backed by Postgres, Redis cluster, Docker and k8s EKS.",
    )
    weak_vec = embed_text(
        "UI/UX Graphic Designer working with Figma, Photoshop, typography and brand posters.",
    )

    assert len(jd_vec) == EMBEDDING_DIM
    norm = math.sqrt(sum(v * v for v in jd_vec))
    assert abs(norm - 1.0) < 1e-3
    assert cosine_similarity(jd_vec, strong_vec) > cosine_similarity(jd_vec, weak_vec) + 0.25

    rrf_top = compute_rrf(1, 1, k=60)
    rrf_mid = compute_rrf(2, 3, k=60)
    assert rrf_top > rrf_mid

    fit = score_candidate_fit(
        must_have_skills=["Go", "PostgreSQL", "Kubernetes"],
        nice_to_have_skills=["gRPC", "Kafka"],
        min_years=4.0,
        candidate_skills=["Go", "PostgreSQL", "gRPC"],
        candidate_years=5.0,
        fts_rank=1,
        vector_rank=2,
        cosine_sim=0.78,
        fts_raw_score=0.42,
    )
    assert fit["matched_must_have"] == ["Go", "PostgreSQL"]
    assert fit["missing_must_have"] == ["Kubernetes"]
    assert 70.0 <= fit["composite_score"] <= 90.0


def test_gap_targeted_questions_and_anti_fluff_rubric_grading():
    evidence = {
        "Go": [{"quote": "Built payment microservices in Go handling 12,000 req/s.", "matched_term": "in Go", "start": 0, "end": 57}],
        "PostgreSQL": [{"quote": "Tuned PostgreSQL indexes cutting p99 latency by 65%.", "matched_term": "PostgreSQL", "start": 58, "end": 109}],
    }
    questions = generate_screening_questions(
        job_title="Senior Backend Engineer",
        must_have_skills=["Go", "PostgreSQL", "Kubernetes", "Redis"],
        matched_must_have=["Go", "PostgreSQL"],
        missing_must_have=["Kubernetes", "Redis"],
        evidence_map=evidence,
        years_experience=5.0,
    )
    assert len(questions) == 4
    assert questions[0]["category"] == "CORE_DEEP_DIVE"
    assert "12,000 req/s" in str(questions[0]["prompt"])
    gap_q = next(q for q in questions if q["category"] == "SKILL_GAP_PROBE")
    assert "Kubernetes" in str(gap_q["prompt"])

    strong_answers = {
        "q1": (
            "In Go we hit goroutine leaks and connection pool exhaustion at 12,000 req/s because downstream "
            "timeouts were missing. We added context timeout propagation, tuned PgBouncer pool size, and introduced "
            "a Redis circuit breaker. p99 latency dropped from 480ms to 42ms (91% reduction), accepting a slight "
            "5s eventual consistency trade-off on non-critical analytics reads."
        ),
        "q2": (
            "For a 10x spike on PostgreSQL we inspect EXPLAIN ANALYZE and pg_stat_activity for lock contention, "
            "add composite B-Tree indexes concurrently for zero-downtime, enforce idempotency keys with outbox "
            "pattern, and apply rate limit backpressure at 15k req/s instead of letting queues OOM."
        ),
        "q3": (
            "I have not operated Kubernetes directly, however I managed 40 ECS services with Docker multi-stage builds, "
            "health probes, and canary rollback. Because pod eviction and HPA scaling share similar failure modes, "
            "in week 1 I would audit liveness/readiness probes, resource requests, and Prometheus SLO alerts on staging "
            "cutting deploy risk by 80%."
        ),
        "q4": (
            "Low CPU (<30%) paired with 4.2s p99 latency points to lock contention, connection pool saturation, or "
            "unindexed I/O waits rather than compute. I check OpenTelemetry traces, pg_stat_activity waiting locks, "
            "and pool wait queue metrics first, then shed non-critical load via circuit breaker as immediate mitigation "
            "before deploying an index fix verified to restore p99 below 120ms."
        ),
    }
    strong_result = grade_interview(questions, strong_answers)
    assert strong_result["overall_score"] >= 82.0
    assert strong_result["decision"] == "STRONG_HIRE"
    assert strong_result["total_fluff_penalty"] == 0.0

    fluff_answers = {
        q["id"]: (
            "I am a passionate team player and fast learner who uses best practices and cutting-edge synergy "
            "to think outside the box in a dynamic environment and give 110%."
        )
        for q in questions
    }
    fluff_result = grade_interview(questions, fluff_answers)
    assert fluff_result["total_fluff_penalty"] > 20.0
    assert fluff_result["overall_score"] < 40.0
    assert fluff_result["decision"] == "NO_HIRE"


def _build_minimal_pdf(text: str) -> bytes:
    """Create a valid minimal 1-page PDF 1.4 document with extractable Helvetica text."""
    safe = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = f"BT /F1 12 Tf 72 720 Td ({safe}) Tj ET".encode("latin-1")
    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n",
        f"4 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode("latin-1") + stream + b"\nendstream\nendobj\n",
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
    ]
    header = b"%PDF-1.4\n"
    offsets = []
    body = bytearray(header)
    for obj in objects:
        offsets.append(len(body))
        body.extend(obj)
    xref_pos = len(body)
    body.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("latin-1"))
    for off in offsets:
        body.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    body.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1")
    )
    return bytes(body)


def test_pdf_upload_extraction():
    pdf_bytes = _build_minimal_pdf("Le Hoang Minh - Senior Python FastAPI PostgreSQL pgvector Engineer 5 years experience")
    extracted = extract_text_from_upload("candidate.pdf", "application/pdf", pdf_bytes)
    assert "FastAPI" in extracted
    assert "pgvector" in extracted
    skills, _ = extract_skills_with_evidence(extracted)
    assert "Python" in skills
    assert "FastAPI" in skills
    assert "pgvector" in skills
