from __future__ import annotations

import math
import time

import pytest

from app.auth import (
    hash_password,
    normalize_role,
    role_has_at_least,
    sign_jwt,
    verify_jwt,
    verify_password,
)
from app.engine.csv_export import csv_escape, export_shortlist_csv
from app.engine.eval_harness import (
    _ndcg_at_k,
    _recall_at_k,
    _reciprocal_rank,
    run_retrieval_and_rubric_eval,
)
from app.engine.hybrid import (
    DEFAULT_WEIGHTS,
    EMBEDDING_DIM,
    compute_rrf,
    cosine_similarity,
    embed_text,
    normalize_rrf_to_100,
    score_candidate_fit,
    to_pgvector_literal,
    validate_weights,
)
from app.engine.interview import generate_screening_questions, grade_interview
from app.engine.parser import extract_text_from_upload
from app.engine.pipeline import (
    compute_resume_sha256,
    make_blind_alias,
    validate_stage_transition,
)
from app.engine.redaction import (
    apply_blind_mode_to_detail,
    apply_blind_mode_to_ranked_item,
    redact_resume_text,
)
from app.engine.taxonomy import (
    estimate_years_experience,
    extract_contact_header,
    extract_skills_with_evidence,
    list_taxonomy_catalog,
    normalize_skill,
)


# ---------------------------------------------------------------------------
# 1. Taxonomy, Evidence Offsets & Experience Timeline
# ---------------------------------------------------------------------------


def test_taxonomy_alias_normalization_and_no_false_go_match():
    assert normalize_skill("k8s") == "Kubernetes"
    assert normalize_skill("postgres") == "PostgreSQL"
    assert normalize_skill("golang") == "Go"
    assert normalize_skill("nextjs") == "Next.js"
    assert normalize_skill("rag") == "LLM/RAG"
    assert len(list_taxonomy_catalog()) >= 25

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
    years = estimate_years_experience(resume, reference_year=2026)
    assert 3.9 <= years <= 4.1


def test_contact_header_extraction_handles_explicit_and_missing_email():
    name, email = extract_contact_header("Nguyen Van Minh\nminh.nv@example.dev | Hanoi\nBackend Engineer")
    assert name == "Nguyen Van Minh"
    assert email == "minh.nv@example.dev"

    name2, email2 = extract_contact_header("Built Python FastAPI microservices for 5 years.")
    assert name2
    assert "@" in email2


# ---------------------------------------------------------------------------
# 2. Hybrid Embeddings, Custom Weights & RRF Scoring
# ---------------------------------------------------------------------------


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
    assert to_pgvector_literal([0.5, -0.25]) == "[0.500000,-0.250000]"
    assert cosine_similarity([0.0, 0.0], [1.0, 0.0]) == 0.0

    rrf_top = compute_rrf(1, 1, k=60)
    rrf_mid = compute_rrf(2, 3, k=60)
    assert rrf_top > rrf_mid
    assert normalize_rrf_to_100(rrf_top, k=60) == 100.0


def test_empty_text_embedding_returns_safe_unit_vector():
    vec = embed_text("   ")
    assert len(vec) == EMBEDDING_DIM
    assert vec[0] == 1.0


def test_custom_weights_validation_and_dynamic_rescoring():
    assert validate_weights(None) == DEFAULT_WEIGHTS
    custom = {"must_have": 70.0, "hybrid_rrf": 10.0, "experience": 10.0, "nice_to_have": 10.0}
    assert validate_weights(custom)["must_have"] == 70.0

    with pytest.raises(ValueError, match="sum to 100"):
        validate_weights({"must_have": 50, "hybrid_rrf": 20, "experience": 10, "nice_to_have": 10})
    with pytest.raises(ValueError, match="exact keys"):
        validate_weights({"must_have": 100})
    with pytest.raises(ValueError, match="between 0 and 100"):
        validate_weights({"must_have": -5, "hybrid_rrf": 75, "experience": 15, "nice_to_have": 15})

    fit_default = score_candidate_fit(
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
    fit_must_heavy = score_candidate_fit(
        must_have_skills=["Go", "PostgreSQL", "Kubernetes"],
        nice_to_have_skills=["gRPC", "Kafka"],
        min_years=4.0,
        candidate_skills=["Go", "PostgreSQL", "gRPC"],
        candidate_years=5.0,
        fts_rank=1,
        vector_rank=2,
        cosine_sim=0.78,
        fts_raw_score=0.42,
        weights=custom,
    )
    assert fit_default["matched_must_have"] == ["Go", "PostgreSQL"]
    assert fit_default["missing_must_have"] == ["Kubernetes"]
    assert fit_must_heavy["composite_score"] < fit_default["composite_score"]


# ---------------------------------------------------------------------------
# 3. Gap-Targeted Interview & Anti-Fluff Rubric
# ---------------------------------------------------------------------------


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

    # Zero-gap candidate gets ZERO_GAP_STRESS_TEST instead of SKILL_GAP_PROBE
    zero_gap_qs = generate_screening_questions(
        job_title="Senior Backend Engineer",
        must_have_skills=["Go", "PostgreSQL"],
        matched_must_have=["Go", "PostgreSQL"],
        missing_must_have=[],
        evidence_map={},
        years_experience=6.0,
    )
    assert any(q["category"] == "ZERO_GAP_STRESS_TEST" for q in zero_gap_qs)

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


# ---------------------------------------------------------------------------
# 4. PDF & Plain-Text Upload Parser
# ---------------------------------------------------------------------------


def _build_minimal_pdf(text: str) -> bytes:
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


def test_pdf_and_text_upload_extraction_and_validation():
    pdf_bytes = _build_minimal_pdf("Le Hoang Minh - Senior Python FastAPI PostgreSQL pgvector Engineer 5 years experience")
    extracted = extract_text_from_upload("candidate.pdf", "application/pdf", pdf_bytes)
    assert "FastAPI" in extracted
    assert "pgvector" in extracted

    txt = extract_text_from_upload("resume.txt", "text/plain", b"Senior Go & Kubernetes engineer with 5 years experience")
    assert "Kubernetes" in txt

    with pytest.raises(ValueError, match="too short"):
        extract_text_from_upload("tiny.txt", "text/plain", b"too short")


# ---------------------------------------------------------------------------
# 5. ATS Pipeline FSM & SHA-256 Deduplication
# ---------------------------------------------------------------------------


def test_resume_sha256_normalizes_whitespace_and_generates_stable_blind_alias():
    h1 = compute_resume_sha256("Nguyen  Minh\nTuan — Go Engineer")
    h2 = compute_resume_sha256("  nguyen minh tuan — go engineer ")
    assert h1 == h2
    alias = make_blind_alias(h1)
    assert alias.startswith("Candidate #")
    assert len(alias) == len("Candidate #") + 6


def test_ats_stage_fsm_enforces_valid_paths_and_manager_only_offers():
    assert validate_stage_transition("NEW", "SCREENING", "RECRUITER") == (True, 200, "ok")
    assert validate_stage_transition("SCREENING", "INTERVIEW", "RECRUITER") == (True, 200, "ok")
    assert validate_stage_transition("REJECTED", "SCREENING", "RECRUITER") == (True, 200, "ok")

    # Skipping stages rejected with 422
    ok, code, msg = validate_stage_transition("NEW", "OFFER", "HIRING_MANAGER")
    assert not ok and code == 422 and "Invalid ATS stage transition" in msg

    # Terminal HIRED state cannot transition
    ok_term, code_term, _ = validate_stage_transition("HIRED", "REJECTED", "HIRING_MANAGER")
    assert not ok_term and code_term == 422

    # Recruiter cannot issue OFFER or HIRED (403); Hiring Manager can (200)
    ok_rec, code_rec, _ = validate_stage_transition("INTERVIEW", "OFFER", "RECRUITER")
    assert not ok_rec and code_rec == 403
    assert validate_stage_transition("INTERVIEW", "OFFER", "HIRING_MANAGER") == (True, 200, "ok")
    assert validate_stage_transition("OFFER", "HIRED", "HIRING_MANAGER") == (True, 200, "ok")


# ---------------------------------------------------------------------------
# 6. Blind Screening PII Redaction
# ---------------------------------------------------------------------------


def test_blind_redaction_strips_pii_while_keeping_verbatim_technical_highlights_exact():
    raw_resume = (
        "Nguyen Minh Tuan\n"
        "minhtuan@example.dev | +84 912-345-678 | https://github.com/tuan-dev | Ho Chi Minh City\n"
        "- Architected Go microservices with PostgreSQL 16 and Kubernetes cutting p99 latency by 72%.\n"
        "B.S. Computer Science — HCMUT University (2015 - 2019)\n"
    )
    scrubbed = redact_resume_text(raw_resume, "Nguyen Minh Tuan", "minhtuan@example.dev", "Candidate #A1B2C3")
    assert "Nguyen Minh Tuan" not in scrubbed
    assert "minhtuan@example.dev" not in scrubbed
    assert "912-345-678" not in scrubbed
    assert "github.com/tuan-dev" not in scrubbed
    assert "Ho Chi Minh City" not in scrubbed
    assert "HCMUT" not in scrubbed
    assert "Go microservices" in scrubbed
    assert "PostgreSQL 16" in scrubbed
    assert "72%" in scrubbed

    detail = {
        "candidate": {
            "id": 1,
            "full_name": "Nguyen Minh Tuan",
            "email": "minhtuan@example.dev",
            "source_filename": "nguyen-minh-tuan.pdf",
            "resume_text": raw_resume,
            "evidence_map": {},
            "ranking": {
                "id": 1,
                "full_name": "Nguyen Minh Tuan",
                "email": "minhtuan@example.dev",
                "source_filename": "nguyen-minh-tuan.pdf",
            },
        }
    }
    masked = apply_blind_mode_to_detail(detail, "Candidate #A1B2C3")
    assert masked["candidate"]["full_name"] == "Candidate #A1B2C3"
    assert masked["candidate"]["email"] == "redacted@blind.hirelens"
    assert masked["candidate"]["blind_mode"] is True
    # Every recomputed offset must match the scrubbed resume verbatim!
    for quotes in masked["candidate"]["evidence_map"].values():
        for q in quotes:
            assert masked["candidate"]["resume_text"][q["start"] : q["end"]] == q["quote"]

    ranked_masked = apply_blind_mode_to_ranked_item({"full_name": "Bob", "email": "b@x.com"}, "Candidate #FF0011")
    assert ranked_masked["full_name"] == "Candidate #FF0011"


# ---------------------------------------------------------------------------
# 7. Golden-Set Retrieval & Anti-Fluff Eval Harness
# ---------------------------------------------------------------------------


def test_retrieval_and_rubric_eval_harness_passes_quality_gates():
    assert _reciprocal_rank(["a", "b", "c"], {"b"}) == 0.5
    assert _reciprocal_rank(["a", "b"], {"z"}) == 0.0
    assert _recall_at_k(["a", "b", "c"], {"a", "c"}, k=3) == 1.0
    assert _ndcg_at_k(["a", "b", "c"], {"a"}, k=3) == 1.0

    report = run_retrieval_and_rubric_eval(rrf_k=60)
    assert report["dataset_size"] == 6
    assert report["hybrid_mrr"] >= 0.85
    assert report["hybrid_recall_at_3"] >= 0.90
    assert report["hybrid_ndcg_at_3"] >= 0.85
    assert report["fluff_separation_delta"] >= 45.0
    assert report["passed_quality_gate"] is True


# ---------------------------------------------------------------------------
# 8. Auth Crypto (PBKDF2 + HS256 JWT) & 3-Tier RBAC
# ---------------------------------------------------------------------------


def test_password_hashing_jwt_signing_expiry_and_rbac_hierarchy():
    h1 = hash_password("Manager@2026")
    h2 = hash_password("Manager@2026")
    assert h1 != h2
    assert verify_password("Manager@2026", h1)
    assert not verify_password("WrongPass!", h1)
    assert not verify_password("Manager@2026", "bad-format")

    tok = sign_jwt(
        user_id=7,
        email="manager@hirelens.dev",
        full_name="Hiring Manager",
        role="HIRING_MANAGER",
        secret="unit-secret",
    )
    claims = verify_jwt(tok, secret="unit-secret")
    assert claims["sub"] == "7"
    assert claims["role"] == "HIRING_MANAGER"

    with pytest.raises(ValueError, match="signature"):
        verify_jwt(tok, secret="wrong-secret")

    expired = sign_jwt(
        user_id=7,
        email="m@hirelens.dev",
        full_name="M",
        role="RECRUITER",
        secret="unit-secret",
        ttl_seconds=-5,
    )
    with pytest.raises(ValueError, match="expired"):
        verify_jwt(expired, secret="unit-secret")

    assert normalize_role("recruiter") == "RECRUITER"
    with pytest.raises(ValueError):
        normalize_role("ADMIN_UNKNOWN")

    assert role_has_at_least("HIRING_MANAGER", "RECRUITER")
    assert role_has_at_least("RECRUITER", "INTERVIEWER")
    assert not role_has_at_least("INTERVIEWER", "RECRUITER")
    assert not role_has_at_least("RECRUITER", "HIRING_MANAGER")


# ---------------------------------------------------------------------------
# 9. RFC 4180 CSV Shortlist Export & Formula Neutralization
# ---------------------------------------------------------------------------


def test_csv_escape_and_shortlist_export():
    assert csv_escape("Normal") == "Normal"
    assert csv_escape('Lead, "AI"') == '"Lead, ""AI"""'
    assert csv_escape("=CMD|' /C calc'!A0") == "'=CMD|' /C calc'!A0"
    assert csv_escape("+SUM(A1:A2)") == "'+SUM(A1:A2)"
    assert csv_escape("-12.5") == "-12.5"
    assert csv_escape("-HYPERLINK(x)") == "'-HYPERLINK(x)"

    csv_text = export_shortlist_csv(
        "Staff AI Engineer",
        [
            {
                "rank": 1,
                "full_name": "Candidate #A1B2C3",
                "email": "redacted@blind.hirelens",
                "stage": "INTERVIEW",
                "composite_score": 91.2,
                "breakdown": {"must_have_score": 100.0, "hybrid_rrf_score": 88.5},
                "retrieval": {"fts_rank": 1, "vector_rank": 1, "cosine_similarity": 0.87},
                "years_experience": 6.0,
                "matched_must_have": ["Python", "FastAPI"],
                "missing_must_have": [],
                "latest_interview": {"decision": "STRONG_HIRE", "overall_score": 89.0},
            }
        ],
    )
    lines = csv_text.strip().splitlines()
    assert len(lines) == 2
    assert lines[0].startswith("rank,job_title,candidate,email,stage")
    assert "Candidate #A1B2C3" in lines[1]
    assert "STRONG_HIRE" in lines[1]
