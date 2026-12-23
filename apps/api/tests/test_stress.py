from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient
import psycopg

from app.config import settings
from app.db import init_db, seed_demo_data
from app.main import app


def _reset_and_seed_db() -> None:
    init_db()
    with psycopg.connect(settings.DATABASE_URL, autocommit=True) as conn:
        conn.execute(
            "TRUNCATE TABLE audit_logs, eval_runs, interviews, stage_history, candidates, jobs, users RESTART IDENTITY CASCADE"
        )
    seed_demo_data()


def _login(email: str, password: str) -> str:
    with TestClient(app) as tc:
        res = tc.post("/v1/auth/login", json={"email": email, "password": password})
        assert res.status_code == 200
        return res.json()["token"]


def test_12_way_concurrent_duplicate_resume_upload_storm_yields_exact_one_201_and_eleven_409():
    """
    Fires 12 parallel POST /v1/jobs/1/candidates requests with the EXACT same resume content.
    PostgreSQL UNIQUE (job_id, resume_sha256) + exception handling must guarantee:
      - Exact 1 request receives 201 Created
      - Exact 11 requests receive 409 Conflict
      - ZERO 500 Internal Server Errors
      - Exact 1 row persisted in PostgreSQL
    """
    _reset_and_seed_db()
    token = _login("recruiter@hirelens.dev", "Recruiter@2026")
    headers = {"Authorization": f"Bearer {token}"}

    payload = {
        "full_name": "Concurrency Stress Candidate",
        "email": "race.candidate@example.dev",
        "source_filename": "race-cv.txt",
        "resume_text": (
            "Concurrency Stress Candidate\nrace.candidate@example.dev\n"
            "Senior Platform Engineer (01/2020 - Present) scaling Go, PostgreSQL, Kubernetes, Redis and Docker microservices."
        ),
    }

    def _submit_one(_i: int) -> int:
        with TestClient(app) as tc:
            resp = tc.post("/v1/jobs/1/candidates", headers=headers, json=payload)
            return resp.status_code

    with ThreadPoolExecutor(max_workers=12) as pool:
        statuses = list(pool.map(_submit_one, range(12)))

    assert statuses.count(201) == 1, f"Expected exact 1 winner, got {statuses}"
    assert statuses.count(409) == 11, f"Expected exact 11 conflicts, got {statuses}"
    assert all(s < 500 for s in statuses), f"Zero 500s allowed, got {statuses}"

    with psycopg.connect(settings.DATABASE_URL) as conn:
        cnt = conn.execute(
            "SELECT COUNT(*) FROM candidates WHERE email = 'race.candidate@example.dev'"
        ).fetchone()[0]
    assert cnt == 1


def test_10_way_concurrent_interview_grading_race_allows_exact_one_submission():
    """
    Fires 10 simultaneous POST /v1/interviews/{id}/submit requests against the SAME IN_PROGRESS interview.
    PostgreSQL SELECT ... FOR UPDATE row lock must guarantee:
      - Exact 1 request receives 200 OK
      - Exact 9 requests receive 409 Conflict
      - ZERO 500 Internal Server Errors
      - Exact 1 INTERVIEW_GRADED audit entry persisted
    """
    _reset_and_seed_db()
    token = _login("manager@hirelens.dev", "Manager@2026")
    headers = {"Authorization": f"Bearer {token}"}

    with TestClient(app) as tc:
        iv_resp = tc.post("/v1/candidates/1/interview/start", headers=headers)
        assert iv_resp.status_code == 201
        iv = iv_resp.json()["interview"]

    answers_payload = {
        "answers": [
            {
                "question_id": q["id"],
                "answer": (
                    "In production Go and PostgreSQL we resolved lock contention at 16,000 req/s via EXPLAIN ANALYZE, "
                    "PgBouncer, composite B-Tree indexes, and Redis circuit breaker cutting p99 from 390ms to 36ms (91% faster)."
                ),
            }
            for q in iv["questions"]
        ]
    }

    def _grade_one(_i: int) -> int:
        with TestClient(app) as tc:
            resp = tc.post(
                f"/v1/interviews/{iv['id']}/submit",
                headers=headers,
                json=answers_payload,
            )
            return resp.status_code

    with ThreadPoolExecutor(max_workers=10) as pool:
        statuses = list(pool.map(_grade_one, range(10)))

    assert statuses.count(200) == 1, f"Expected exact 1 grading winner, got {statuses}"
    assert statuses.count(409) == 9, f"Expected exact 9 conflicts, got {statuses}"
    assert all(s < 500 for s in statuses), f"Zero 500s allowed, got {statuses}"

    with psycopg.connect(settings.DATABASE_URL) as conn:
        audit_cnt = conn.execute(
            "SELECT COUNT(*) FROM audit_logs WHERE action = 'INTERVIEW_GRADED' AND entity_id = %s",
            (str(iv["id"]),),
        ).fetchone()[0]
    assert audit_cnt == 1
