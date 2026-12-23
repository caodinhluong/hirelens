from __future__ import annotations

import json
import re
import time
from contextlib import contextmanager
from typing import Any, Dict, Iterator, List, Optional

import psycopg
from psycopg.rows import dict_row

from app.auth import AuthUser, hash_password
from app.config import settings
from app.engine.hybrid import DEFAULT_WEIGHTS, embed_text, to_pgvector_literal
from app.engine.pipeline import compute_resume_sha256, make_blind_alias
from app.engine.taxonomy import (
    estimate_years_experience,
    extract_skills_with_evidence,
    normalize_skill_list,
)


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug or "job"


@contextmanager
def get_conn() -> Iterator[psycopg.Connection]:
    conn = psycopg.connect(settings.DATABASE_URL, row_factory=dict_row)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def write_audit(
    conn: psycopg.Connection,
    user: AuthUser,
    action: str,
    summary: str,
    entity_id: Optional[str] = None,
) -> None:
    conn.execute(
        """
        INSERT INTO audit_logs (actor_email, actor_role, action, entity_id, summary)
        VALUES (%s, %s, %s, %s, %s)
        """,
        (user.email, user.role, action, entity_id, summary),
    )


def init_db(retries: int = 20, delay_sec: float = 1.0) -> None:
    last_err: Exception | None = None
    for _ in range(retries):
        try:
            with psycopg.connect(settings.DATABASE_URL, autocommit=True) as conn:
                conn.execute("CREATE EXTENSION IF NOT EXISTS vector;")
            break
        except Exception as exc:
            last_err = exc
            time.sleep(delay_sec)
    else:
        raise RuntimeError(f"Could not connect to PostgreSQL: {last_err}")

    default_weights_json = json.dumps(DEFAULT_WEIGHTS)
    ddl = f"""
    CREATE EXTENSION IF NOT EXISTS vector;

    CREATE TABLE IF NOT EXISTS users (
        id SERIAL PRIMARY KEY,
        email TEXT UNIQUE NOT NULL,
        full_name TEXT NOT NULL,
        role TEXT NOT NULL,
        password_hash TEXT NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );

    CREATE TABLE IF NOT EXISTS jobs (
        id SERIAL PRIMARY KEY,
        slug TEXT UNIQUE NOT NULL,
        title TEXT NOT NULL,
        department TEXT NOT NULL DEFAULT 'Engineering',
        location TEXT NOT NULL DEFAULT 'Hybrid',
        min_years REAL NOT NULL DEFAULT 3.0,
        description TEXT NOT NULL,
        must_have_skills TEXT[] NOT NULL,
        nice_to_have_skills TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],
        weights_json JSONB NOT NULL DEFAULT '{default_weights_json}'::jsonb,
        embedding vector({settings.EMBEDDING_DIM}) NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );

    ALTER TABLE jobs ADD COLUMN IF NOT EXISTS weights_json JSONB NOT NULL DEFAULT '{default_weights_json}'::jsonb;

    CREATE TABLE IF NOT EXISTS candidates (
        id SERIAL PRIMARY KEY,
        job_id INTEGER NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
        full_name TEXT NOT NULL,
        email TEXT NOT NULL,
        source_filename TEXT NOT NULL DEFAULT 'resume.txt',
        resume_text TEXT NOT NULL,
        resume_sha256 TEXT,
        blind_alias TEXT,
        stage TEXT NOT NULL DEFAULT 'NEW',
        years_experience REAL NOT NULL DEFAULT 0.0,
        extracted_skills TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],
        evidence_json JSONB NOT NULL DEFAULT '{{}}'::jsonb,
        search_tsv tsvector GENERATED ALWAYS AS (
            to_tsvector('english', coalesce(full_name, '') || ' ' || coalesce(resume_text, ''))
        ) STORED,
        embedding vector({settings.EMBEDDING_DIM}) NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );

    ALTER TABLE candidates ADD COLUMN IF NOT EXISTS resume_sha256 TEXT;
    ALTER TABLE candidates ADD COLUMN IF NOT EXISTS blind_alias TEXT;
    ALTER TABLE candidates ADD COLUMN IF NOT EXISTS stage TEXT NOT NULL DEFAULT 'NEW';

    CREATE INDEX IF NOT EXISTS idx_candidates_job_id ON candidates(job_id);
    CREATE INDEX IF NOT EXISTS idx_candidates_stage ON candidates(job_id, stage);
    CREATE INDEX IF NOT EXISTS idx_candidates_search_tsv ON candidates USING GIN (search_tsv);
    CREATE INDEX IF NOT EXISTS idx_candidates_embedding_hnsw
        ON candidates USING hnsw (embedding vector_cosine_ops);
    CREATE UNIQUE INDEX IF NOT EXISTS uq_candidates_job_resume_sha256
        ON candidates (job_id, resume_sha256)
        WHERE resume_sha256 IS NOT NULL;

    CREATE TABLE IF NOT EXISTS stage_history (
        id SERIAL PRIMARY KEY,
        candidate_id INTEGER NOT NULL REFERENCES candidates(id) ON DELETE CASCADE,
        from_stage TEXT NOT NULL,
        to_stage TEXT NOT NULL,
        note TEXT NOT NULL DEFAULT '',
        actor_email TEXT NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );

    CREATE INDEX IF NOT EXISTS idx_stage_history_candidate ON stage_history(candidate_id, created_at DESC);

    CREATE TABLE IF NOT EXISTS interviews (
        id SERIAL PRIMARY KEY,
        candidate_id INTEGER NOT NULL REFERENCES candidates(id) ON DELETE CASCADE,
        job_id INTEGER NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
        status TEXT NOT NULL DEFAULT 'IN_PROGRESS',
        questions_json JSONB NOT NULL,
        answers_json JSONB NOT NULL DEFAULT '{{}}'::jsonb,
        rubric_json JSONB,
        overall_score REAL,
        decision TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        submitted_at TIMESTAMPTZ
    );

    CREATE INDEX IF NOT EXISTS idx_interviews_candidate_id ON interviews(candidate_id);

    CREATE TABLE IF NOT EXISTS eval_runs (
        id SERIAL PRIMARY KEY,
        triggered_by TEXT NOT NULL,
        dataset_size INTEGER NOT NULL,
        rrf_k INTEGER NOT NULL,
        fts_mrr REAL NOT NULL,
        vector_mrr REAL NOT NULL,
        hybrid_mrr REAL NOT NULL,
        hybrid_recall_at_3 REAL NOT NULL,
        hybrid_ndcg_at_3 REAL NOT NULL,
        fluff_separation_delta REAL NOT NULL,
        passed_quality_gate BOOLEAN NOT NULL DEFAULT TRUE,
        details_json JSONB NOT NULL DEFAULT '{{}}'::jsonb,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );

    CREATE TABLE IF NOT EXISTS audit_logs (
        id SERIAL PRIMARY KEY,
        actor_email TEXT NOT NULL,
        actor_role TEXT NOT NULL,
        action TEXT NOT NULL,
        entity_id TEXT,
        summary TEXT NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );

    CREATE INDEX IF NOT EXISTS idx_audit_logs_created ON audit_logs(created_at DESC);
    """

    with get_conn() as conn:
        conn.execute(ddl)


DEMO_USERS = [
    ("manager@hirelens.dev", "Le Minh Quan (Hiring Manager)", "HIRING_MANAGER", "Manager@2026"),
    ("recruiter@hirelens.dev", "Tran Mai Anh (Tech Recruiter)", "RECRUITER", "Recruiter@2026"),
    ("interviewer@hirelens.dev", "Pham Duc Duy (Staff Interviewer)", "INTERVIEWER", "Interviewer@2026"),
]

DEMO_JOBS: List[Dict[str, Any]] = [
    {
        "slug": "senior-platform-backend",
        "title": "Senior Backend & Platform Engineer (Go / Kubernetes)",
        "department": "Core Infrastructure",
        "location": "Ho Chi Minh City / Hybrid",
        "min_years": 4.0,
        "description": (
            "Own high-throughput payment and event-driven microservices written in Go and backed by PostgreSQL and Redis. "
            "Operate multi-cluster Kubernetes workloads on AWS with Terraform, Prometheus observability, and Kafka streaming pipelines. "
            "Lead p99 latency optimization, SQL query tuning, and zero-downtime database migrations."
        ),
        "must_have_skills": ["Go", "PostgreSQL", "Kubernetes", "Redis", "Docker", "Microservices"],
        "nice_to_have_skills": ["Kafka", "Terraform", "gRPC", "Prometheus"],
    },
    {
        "slug": "staff-ai-fullstack",
        "title": "Staff AI & Full-Stack Engineer (Python / FastAPI / Next.js)",
        "department": "Applied AI Products",
        "location": "Da Nang / Remote VN",
        "min_years": 4.0,
        "description": (
            "Architect end-to-end AI search and evaluation platforms combining Python FastAPI services, PostgreSQL pgvector hybrid retrieval, "
            "LLM/RAG orchestration, and polished TypeScript React / Next.js interfaces. "
            "Design reproducible eval harnesses, low-latency streaming UX, and production Docker/Redis caching layers."
        ),
        "must_have_skills": ["Python", "FastAPI", "PostgreSQL", "TypeScript", "React", "LLM/RAG"],
        "nice_to_have_skills": ["Next.js", "pgvector", "Docker", "Redis"],
    },
]

DEMO_CANDIDATES: Dict[str, List[Dict[str, Any]]] = {
    "senior-platform-backend": [
        {
            "full_name": "Nguyen Minh Tuan",
            "email": "minhtuan.nguyen@example.dev",
            "source_filename": "nguyen-minh-tuan-senior-go.pdf",
            "stage": "INTERVIEW",
            "resume_text": (
                "Nguyen Minh Tuan\nminhtuan.nguyen@example.dev | Ho Chi Minh City\n"
                "Senior Backend & Platform Engineer with 6+ years building distributed Go services and high-throughput fintech systems.\n\n"
                "EXPERIENCE\n"
                "Staff Platform Engineer — VietPay Cloud (02/2022 - Present)\n"
                "- Architected 14 payment microservices in Go (Golang) and gRPC handling 18,000 req/s at p99 latency under 45ms.\n"
                "- Tuned PostgreSQL 16 ledger partitions with EXPLAIN ANALYZE and PgBouncer, cutting lock wait time by 72%.\n"
                "- Operated 4 production Kubernetes (EKS) clusters with Helm, Terraform IaC, and Prometheus/Grafana SLO alerts.\n"
                "- Built Redis Lua sliding-window rate limiters and Kafka outbox pipelines for idempotent webhook settlement.\n\n"
                "Backend Engineer — CloudScale Labs (06/2019 - 01/2022)\n"
                "- Containerized Go and Node.js backend services with multi-stage Docker builds and GitHub Actions CI/CD.\n"
                "- Implemented Redis cluster caching and PostgreSQL read replicas reducing checkout DB load by 58%.\n\n"
                "EDUCATION\n"
                "B.S. Computer Science — HCMUT University (2015 - 2019)\n"
            ),
        },
        {
            "full_name": "Tran Hoang Nam",
            "email": "hoangnam.tran@example.dev",
            "source_filename": "tran-hoang-nam-backend.pdf",
            "stage": "SCREENING",
            "resume_text": (
                "Tran Hoang Nam\nhoangnam.tran@example.dev | Hanoi\n"
                "Backend Engineer with 4 years experience scaling API microservices and SQL databases.\n\n"
                "EXPERIENCE\n"
                "Senior Backend Engineer — FinBridge VN (03/2023 - Present)\n"
                "- Built order-matching REST API and microservices in Go (Gin/Chi) serving 4,500 req/s with Redis caching.\n"
                "- Designed PostgreSQL schemas, composite B-Tree indexes, and transactional locking for wallet transfers.\n"
                "- Packaged services in Docker Compose and deployed to AWS ECS with GitHub Actions CI/CD pipelines.\n\n"
                "Backend Developer — NovaCommerce (05/2021 - 02/2023)\n"
                "- Developed Node.js and Go worker services integrated with RabbitMQ and PostgreSQL.\n"
                "- Wrote automated integration tests and OpenAPI contracts cutting production regression rate by 40%.\n"
            ),
        },
        {
            "full_name": "Le Quoc Bao",
            "email": "quocbao.le@example.dev",
            "source_filename": "le-quoc-bao-sre-python.pdf",
            "stage": "NEW",
            "resume_text": (
                "Le Quoc Bao\nquocbao.le@example.dev | Da Nang\n"
                "DevOps & Python Backend Engineer (5 years experience) specializing in cloud automation and observability.\n\n"
                "EXPERIENCE\n"
                "Platform SRE — SkyMesh Tech (01/2022 - Present)\n"
                "- Managed multi-region Kubernetes (k8s) clusters using Terraform, ArgoCD, and Prometheus/OpenTelemetry tracing.\n"
                "- Built internal deployment orchestrators in Python FastAPI backed by PostgreSQL and Redis.\n"
                "- Hardened Docker container images and cut AWS EKS compute bills by 31% using Karpenter spot scheduling.\n\n"
                "Systems Engineer — DataFlow Studio (03/2020 - 12/2021)\n"
                "- Automated Linux provisioning, Nginx ingress routing, and Kafka log ingestion pipelines.\n"
            ),
        },
        {
            "full_name": "Pham Thao Vy",
            "email": "thaovy.pham@example.dev",
            "source_filename": "pham-thao-vy-frontend.pdf",
            "stage": "NEW",
            "resume_text": (
                "Pham Thao Vy\nthaovy.pham@example.dev | Ho Chi Minh City\n"
                "Creative Frontend Developer with 2 years experience crafting responsive web interfaces.\n\n"
                "EXPERIENCE\n"
                "Frontend Engineer — PixelCraft Agency (04/2024 - Present)\n"
                "- Built marketing dashboards and design systems in React, Next.js, TypeScript, and Tailwind CSS.\n"
                "- Improved Lighthouse LCP from 3.4s to 1.2s using image optimization and lazy loading.\n"
                "- Collaborated closely with designers on Figma handoff and Playwright UI smoke tests.\n"
            ),
        },
    ],
    "staff-ai-fullstack": [
        {
            "full_name": "Vo Gia Huy",
            "email": "giahuy.vo@example.dev",
            "source_filename": "vo-gia-huy-staff-ai.pdf",
            "stage": "INTERVIEW",
            "resume_text": (
                "Vo Gia Huy\ngiahuy.vo@example.dev | Ho Chi Minh City\n"
                "Staff AI & Full-Stack Engineer with 6 years experience shipping LLM/RAG products and high-polish web apps.\n\n"
                "EXPERIENCE\n"
                "Lead AI Engineer — VerbaMind AI (01/2023 - Present)\n"
                "- Built hybrid retrieval RAG engine using Python FastAPI, PostgreSQL pgvector (HNSW), and Reciprocal Rank Fusion achieving 92% recall@5.\n"
                "- Developed real-time citation viewer and prompt evaluation studio in TypeScript, React 19, Next.js App Router, and Tailwind CSS.\n"
                "- Deployed streaming LLM inference gateways in Docker with Redis semantic caching reducing token spend by 44%.\n\n"
                "Senior Full-Stack Engineer — InsightOps (06/2020 - 12/2022)\n"
                "- Engineered FastAPI + PostgreSQL analytics APIs and React dashboards for 120k monthly active users.\n"
                "- Automated Pytest and Playwright E2E pipelines in GitHub Actions.\n"
            ),
        },
        {
            "full_name": "Dang Thu Ha",
            "email": "thuha.dang@example.dev",
            "source_filename": "dang-thu-ha-ml-python.pdf",
            "stage": "SCREENING",
            "resume_text": (
                "Dang Thu Ha\nthuha.dang@example.dev | Hanoi\n"
                "Machine Learning & Backend Engineer with 5 years experience in NLP, embeddings, and Python APIs.\n\n"
                "EXPERIENCE\n"
                "Senior ML Engineer — SmartDoc AI (04/2022 - Present)\n"
                "- Designed document parsing and LLM/RAG extraction pipelines in Python, FastAPI, PyTorch, and pgvector on PostgreSQL.\n"
                "- Reduced hallucination rate from 14% to 2.1% via grounded citation verification and rubric eval datasets.\n"
                "- Built Dockerized batch workers with Redis queues and Scikit-Learn rerankers.\n\n"
                "Data Engineer — MetricPulse (02/2020 - 03/2022)\n"
                "- Maintained Python ETL data pipelines with Airflow, DuckDB, and PostgreSQL.\n"
            ),
        },
        {
            "full_name": "Bui Duc Anh",
            "email": "ducanh.bui@example.dev",
            "source_filename": "bui-duc-anh-fullstack-ts.pdf",
            "stage": "NEW",
            "resume_text": (
                "Bui Duc Anh\nducanh.bui@example.dev | Da Nang\n"
                "Full-Stack TypeScript Engineer with 4 years building SaaS applications.\n\n"
                "EXPERIENCE\n"
                "Senior Full-Stack Developer — FlowDesk SaaS (05/2022 - Present)\n"
                "- Shipped collaborative CRM workspaces using TypeScript, React, Next.js, Node.js, and PostgreSQL.\n"
                "- Integrated Stripe webhooks, Redis rate limiting, and Docker deployment pipelines.\n"
                "- Wrote Vitest and Playwright tests maintaining 88% coverage across core billing flows.\n\n"
                "Software Engineer — BrightApps (07/2020 - 04/2022)\n"
                "- Built React and Express.js customer portals backed by PostgreSQL and AWS S3.\n"
            ),
        },
    ],
}


def build_job_embedding_text(
    title: str,
    description: str,
    must_have: List[str],
    nice_to_have: List[str],
) -> str:
    return (
        f"{title}\n"
        f"Must have skills: {', '.join(must_have)}\n"
        f"Nice to have skills: {', '.join(nice_to_have)}\n"
        f"{description}"
    )


def seed_demo_users(conn: psycopg.Connection) -> None:
    for email, full_name, role, password in DEMO_USERS:
        existing = conn.execute("SELECT 1 FROM users WHERE email = %s", (email,)).fetchone()
        if not existing:
            conn.execute(
                """
                INSERT INTO users (email, full_name, role, password_hash)
                VALUES (%s, %s, %s, %s)
                """,
                (email, full_name, role, hash_password(password)),
            )


def seed_demo_data() -> None:
    if not settings.AUTO_SEED:
        return

    with get_conn() as conn:
        seed_demo_users(conn)
        existing = conn.execute("SELECT COUNT(*) AS cnt FROM jobs").fetchone()
        if existing and int(existing["cnt"]) > 0:
            # Backfill v1 rows missing sha256/blind_alias if upgrading in place
            stale = conn.execute(
                "SELECT id, resume_text FROM candidates WHERE resume_sha256 IS NULL OR blind_alias IS NULL"
            ).fetchall()
            for r in stale:
                sha = compute_resume_sha256(str(r["resume_text"]))
                conn.execute(
                    "UPDATE candidates SET resume_sha256 = %s, blind_alias = %s WHERE id = %s",
                    (sha, make_blind_alias(sha), r["id"]),
                )
            return

        for job_def in DEMO_JOBS:
            must_norm = normalize_skill_list(job_def["must_have_skills"])
            nice_norm = normalize_skill_list(job_def["nice_to_have_skills"])
            job_vec = embed_text(
                build_job_embedding_text(job_def["title"], job_def["description"], must_norm, nice_norm),
                explicit_skills=must_norm + nice_norm,
            )
            row = conn.execute(
                """
                INSERT INTO jobs (slug, title, department, location, min_years, description, must_have_skills, nice_to_have_skills, weights_json, embedding)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::vector)
                RETURNING id
                """,
                (
                    job_def["slug"],
                    job_def["title"],
                    job_def["department"],
                    job_def["location"],
                    job_def["min_years"],
                    job_def["description"],
                    must_norm,
                    nice_norm,
                    json.dumps(DEFAULT_WEIGHTS),
                    to_pgvector_literal(job_vec),
                ),
            ).fetchone()
            job_id = int(row["id"])

            for cand in DEMO_CANDIDATES.get(job_def["slug"], []):
                skills, evidence = extract_skills_with_evidence(cand["resume_text"])
                years = estimate_years_experience(cand["resume_text"])
                cand_vec = embed_text(cand["resume_text"], explicit_skills=skills)
                sha = compute_resume_sha256(cand["resume_text"])
                alias = make_blind_alias(sha)
                stage = cand.get("stage", "NEW")

                c_row = conn.execute(
                    """
                    INSERT INTO candidates (
                        job_id, full_name, email, source_filename, resume_text,
                        resume_sha256, blind_alias, stage,
                        years_experience, extracted_skills, evidence_json, embedding
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::vector)
                    RETURNING id
                    """,
                    (
                        job_id,
                        cand["full_name"],
                        cand["email"],
                        cand["source_filename"],
                        cand["resume_text"],
                        sha,
                        alias,
                        stage,
                        years,
                        skills,
                        json.dumps(evidence),
                        to_pgvector_literal(cand_vec),
                    ),
                ).fetchone()

                if stage != "NEW":
                    conn.execute(
                        """
                        INSERT INTO stage_history (candidate_id, from_stage, to_stage, note, actor_email)
                        VALUES (%s, 'NEW', %s, 'Initial seeded pipeline stage', 'recruiter@hirelens.dev')
                        """,
                        (c_row["id"], stage),
                    )

        conn.execute(
            """
            INSERT INTO audit_logs (actor_email, actor_role, action, entity_id, summary)
            VALUES ('manager@hirelens.dev', 'HIRING_MANAGER', 'TERMINAL_SEED', 'HIRELENS-V2',
                    'Seeded 2 engineering requisitions and 7 pgvector-indexed candidates')
            """
        )


def unique_job_slug(conn: psycopg.Connection, title: str) -> str:
    base = _slugify(title)
    candidate = base
    suffix = 2
    while True:
        row = conn.execute("SELECT 1 FROM jobs WHERE slug = %s", (candidate,)).fetchone()
        if not row:
            return candidate
        candidate = f"{base}-{suffix}"
        suffix += 1
