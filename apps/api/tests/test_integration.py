from __future__ import annotations

import asyncio
import json
import os
import threading
import time
from typing import Dict

from fastapi.testclient import TestClient
import httpx
import psycopg
import pytest
import uvicorn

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


@pytest.fixture()
def client():
    _reset_and_seed_db()
    with TestClient(app) as tc:
        yield tc


def _login(client: TestClient, email: str, password: str) -> str:
    res = client.post("/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["token"]


def _headers(token: str) -> Dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _build_pdf(text: str) -> bytes:
    safe = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = f"BT /F1 12 Tf 72 720 Td ({safe}) Tj ET".encode("latin-1")
    objs = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n",
        f"4 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode("latin-1") + stream + b"\nendstream\nendobj\n",
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
    ]
    body = bytearray(b"%PDF-1.4\n")
    offsets = []
    for o in objs:
        offsets.append(len(body))
        body.extend(o)
    xref = len(body)
    body.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("latin-1"))
    for off in offsets:
        body.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    body.extend(f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode("latin-1"))
    return bytes(body)


def test_health_auth_and_three_tier_rbac_matrix(client: TestClient):
    h = client.get("/health")
    assert h.status_code == 200
    assert h.json()["pgvector"] is True
    assert h.json()["jobs_count"] == 2
    assert h.json()["candidates_count"] == 7

    # Unauthenticated blocked (401)
    assert client.get("/v1/jobs").status_code == 401

    # INTERVIEWER can view jobs/rankings, cannot create job or run eval or read audit logs
    iv_tok = _login(client, "interviewer@hirelens.dev", "Interviewer@2026")
    assert client.get("/v1/jobs", headers=_headers(iv_tok)).status_code == 200
    assert (
        client.post(
            "/v1/jobs",
            headers=_headers(iv_tok),
            json={
                "title": "Blocked Job",
                "description": "Unauthorized creation attempt with more than twenty chars",
                "must_have_skills": ["Python"],
            },
        ).status_code
        == 403
    )
    assert client.post("/v1/eval/run", headers=_headers(iv_tok)).status_code == 403
    assert client.get("/v1/audit-logs", headers=_headers(iv_tok)).status_code == 403

    # RECRUITER can create jobs, cannot update scoring weights or run eval or read audit logs
    rec_tok = _login(client, "recruiter@hirelens.dev", "Recruiter@2026")
    create_res = client.post(
        "/v1/jobs",
        headers=_headers(rec_tok),
        json={
            "title": "Distributed Rust Engineer",
            "department": "Core",
            "location": "Remote",
            "min_years": 3.0,
            "description": "Build distributed Rust & PostgreSQL services handling 20k req/s.",
            "must_have_skills": ["Rust", "PostgreSQL", "Docker"],
            "nice_to_have_skills": ["Kubernetes"],
        },
    )
    assert create_res.status_code == 201
    new_job_id = create_res.json()["job"]["id"]
    assert (
        client.patch(
            f"/v1/jobs/{new_job_id}/weights",
            headers=_headers(rec_tok),
            json={"must_have": 60, "hybrid_rrf": 20, "experience": 10, "nice_to_have": 10},
        ).status_code
        == 403
    )

    # HIRING_MANAGER has full governance permissions
    mgr_tok = _login(client, "manager@hirelens.dev", "Manager@2026")
    assert (
        client.patch(
            f"/v1/jobs/{new_job_id}/weights",
            headers=_headers(mgr_tok),
            json={"must_have": 60, "hybrid_rrf": 20, "experience": 10, "nice_to_have": 10},
        ).status_code
        == 200
    )
    assert client.get("/v1/audit-logs", headers=_headers(mgr_tok)).status_code == 200


def test_pdf_upload_deduplication_batch_ingest_and_blind_screening(client: TestClient):
    rec_tok = _login(client, "recruiter@hirelens.dev", "Recruiter@2026")
    hdrs = _headers(rec_tok)

    pdf_bytes = _build_pdf(
        "Hoang Minh Khai - khaiminh@example.dev - Senior Go PostgreSQL Kubernetes gRPC Docker Microservices Engineer (01/2020 - Present)"
    )
    up1 = client.post(
        "/v1/jobs/1/candidates/upload",
        headers=hdrs,
        files={"file": ("khai-go.pdf", pdf_bytes, "application/pdf")},
        data={"full_name": "Hoang Minh Khai", "email": "khaiminh@example.dev"},
    )
    assert up1.status_code == 201, up1.text
    cand_id = up1.json()["candidate"]["id"]

    # Exact duplicate upload rejected with 409 Conflict
    up2 = client.post(
        "/v1/jobs/1/candidates/upload",
        headers=hdrs,
        files={"file": ("khai-go-copy.pdf", pdf_bytes, "application/pdf")},
    )
    assert up2.status_code == 409

    # Batch ingest with 1 fresh + 1 duplicate returns partial report
    batch = client.post(
        "/v1/jobs/1/candidates/batch",
        headers=hdrs,
        json={
            "candidates": [
                {
                    "full_name": "Doan Tuan Kiet",
                    "email": "kiet.doan@example.dev",
                    "resume_text": "Doan Tuan Kiet\nBackend Engineer (03/2021 - Present) building Go, Redis, Docker, PostgreSQL and Kafka services.",
                },
                {
                    "full_name": "Doan Tuan Kiet Dup",
                    "email": "kiet.doan@example.dev",
                    "resume_text": "Doan Tuan Kiet\nBackend Engineer (03/2021 - Present) building Go, Redis, Docker, PostgreSQL and Kafka services.",
                },
            ]
        },
    )
    assert batch.status_code == 201
    assert batch.json()["created_count"] == 1
    assert batch.json()["duplicate_count"] == 1

    # Blind Screening Mode scrubs PII in both ranking and candidate detail while preserving offsets!
    blind_rank = client.get("/v1/jobs/1/ranking?blind=true", headers=hdrs)
    assert blind_rank.status_code == 200
    assert blind_rank.json()["blind_mode"] is True
    for c in blind_rank.json()["candidates"]:
        assert c["full_name"].startswith("Candidate #")
        assert c["email"] == "redacted@blind.hirelens"

    blind_detail = client.get(f"/v1/candidates/{cand_id}?blind=true", headers=hdrs)
    assert blind_detail.status_code == 200
    cd = blind_detail.json()["candidate"]
    assert "Hoang Minh Khai" not in cd["resume_text"]
    assert "khaiminh@example.dev" not in cd["resume_text"]
    for quotes in cd["evidence_map"].values():
        for q in quotes:
            assert cd["resume_text"][q["start"] : q["end"]] == q["quote"]


def test_stage_fsm_custom_weights_compare_interview_lock_eval_and_csv(client: TestClient):
    rec_tok = _login(client, "recruiter@hirelens.dev", "Recruiter@2026")
    mgr_tok = _login(client, "manager@hirelens.dev", "Manager@2026")

    # Find a NEW candidate in Job 1
    rank = client.get("/v1/jobs/1/ranking", headers=_headers(mgr_tok)).json()
    new_cand = next(c for c in rank["candidates"] if c["stage"] == "NEW")
    cid = new_cand["id"]

    # Illegal skip NEW -> OFFER returns 422
    assert (
        client.post(
            f"/v1/candidates/{cid}/stage",
            headers=_headers(mgr_tok),
            json={"to_stage": "OFFER"},
        ).status_code
        == 422
    )

    # Legal progression NEW -> SCREENING -> INTERVIEW by Recruiter
    assert (
        client.post(
            f"/v1/candidates/{cid}/stage",
            headers=_headers(rec_tok),
            json={"to_stage": "SCREENING", "note": "Strong SRE skills"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/v1/candidates/{cid}/stage",
            headers=_headers(rec_tok),
            json={"to_stage": "INTERVIEW"},
        ).status_code
        == 200
    )

    # Recruiter blocked from issuing OFFER (403); Manager succeeds (200)
    assert (
        client.post(
            f"/v1/candidates/{cid}/stage",
            headers=_headers(rec_tok),
            json={"to_stage": "OFFER"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/v1/candidates/{cid}/stage",
            headers=_headers(mgr_tok),
            json={"to_stage": "OFFER", "note": "Approved compensation band"},
        ).status_code
        == 200
    )

    # Side-by-side comparison matrix for top 2 candidates
    top_ids = [rank["candidates"][0]["id"], rank["candidates"][1]["id"]]
    cmp_res = client.get(
        f"/v1/jobs/1/compare?ids={top_ids[0]},{top_ids[1]}",
        headers=_headers(mgr_tok),
    )
    assert cmp_res.status_code == 200
    assert len(cmp_res.json()["candidates"]) == 2
    assert len(cmp_res.json()["skill_matrix"]) >= 6

    # Start interview -> Submit -> Second submit cleanly rejected with 409 Conflict
    iv_start = client.post(
        f"/v1/candidates/{top_ids[0]}/interview/start",
        headers=_headers(mgr_tok),
    )
    assert iv_start.status_code == 201
    iv = iv_start.json()["interview"]
    answers = [
        {
            "question_id": q["id"],
            "answer": (
                "In Go and PostgreSQL we resolved lock contention at 15,000 req/s using EXPLAIN ANALYZE, "
                "PgBouncer, composite B-Tree indexes, Redis circuit breaker, and idempotent Kafka outbox "
                "cutting p99 latency from 410ms to 39ms (90% drop) while accepting 2s eventual consistency."
            ),
        }
        for q in iv["questions"]
    ]
    sub1 = client.post(
        f"/v1/interviews/{iv['id']}/submit",
        headers=_headers(mgr_tok),
        json={"answers": answers},
    )
    assert sub1.status_code == 200
    assert sub1.json()["interview"]["decision"] in ("STRONG_HIRE", "HIRE")

    sub2 = client.post(
        f"/v1/interviews/{iv['id']}/submit",
        headers=_headers(mgr_tok),
        json={"answers": answers},
    )
    assert sub2.status_code == 409

    # Run Golden-Set Eval Benchmark & persist to PostgreSQL
    ev_res = client.post("/v1/eval/run", headers=_headers(mgr_tok))
    assert ev_res.status_code == 201
    ev = ev_res.json()["eval_run"]
    assert ev["passed_quality_gate"] is True
    assert ev["hybrid_mrr"] >= 0.85
    assert ev["hybrid_recall_at_3"] >= 0.90

    # Custom hybrid RRF query search
    q_res = client.get("/v1/jobs/1/ranking?q=gRPC+p99+latency+Kafka", headers=_headers(mgr_tok))
    assert q_res.status_code == 200
    assert q_res.json()["search_mode"] == "custom_hybrid_rrf"
    assert q_res.json()["candidates"][0]["full_name"] == "Nguyen Minh Tuan"

    # CSV Shortlist export (standard & blind)
    csv_res = client.get("/v1/jobs/1/export.csv?blind=true", headers=_headers(mgr_tok))
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.headers["content-type"]
    assert "Candidate #" in csv_res.text
    assert "Nguyen Minh Tuan" not in csv_res.text


def test_live_sse_stream_delivers_connected_and_mutation_events():
    _reset_and_seed_db()

    # Boot real ephemeral uvicorn server on a free local port for true live SSE verification
    config = uvicorn.Config(app, host="127.0.0.1", port=18083, log_level="error")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    try:
        base = "http://127.0.0.1:18083"
        for _ in range(30):
            try:
                if httpx.get(f"{base}/health", timeout=1.0).status_code == 200:
                    break
            except Exception:
                time.sleep(0.1)

        tok = httpx.post(
            f"{base}/v1/auth/login",
            json={"email": "manager@hirelens.dev", "password": "Manager@2026"},
            timeout=5.0,
        ).json()["token"]

        received = []

        def _trigger_mutation():
            time.sleep(0.35)
            httpx.post(
                f"{base}/v1/eval/run",
                headers={"Authorization": f"Bearer {tok}"},
                timeout=5.0,
            )

        mut_t = threading.Thread(target=_trigger_mutation, daemon=True)
        mut_t.start()

        with httpx.stream("GET", f"{base}/v1/events/stream?token={tok}", timeout=6.0) as resp:
            assert resp.status_code == 200
            for line in resp.iter_lines():
                if line:
                    received.append(line)
                if any("EVAL_COMPLETED" in item for item in received):
                    break

        joined = "\n".join(received)
        assert "event: connected" in joined
        assert "event: hirelens_event" in joined
        assert "EVAL_COMPLETED" in joined
    finally:
        server.should_exit = True
        thread.join(timeout=3.0)
