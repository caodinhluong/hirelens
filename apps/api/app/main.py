from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import json
import re
from typing import Any, AsyncIterator, Dict, List, Optional

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse
from psycopg.errors import UniqueViolation

from app.auth import (
    AuthUser,
    get_current_user,
    require_role,
    sign_jwt,
    verify_password,
)
from app.config import settings
from app.db import (
    build_job_embedding_text,
    get_conn,
    init_db,
    seed_demo_data,
    unique_job_slug,
    write_audit,
)
from app.engine.csv_export import export_shortlist_csv
from app.engine.eval_harness import run_retrieval_and_rubric_eval
from app.engine.hybrid import (
    DEFAULT_WEIGHTS,
    embed_text,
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
)
from app.engine.taxonomy import (
    estimate_years_experience,
    extract_contact_header,
    extract_skills_with_evidence,
    list_taxonomy_catalog,
    normalize_skill_list,
)
from app.events import event_hub
from app.models import (
    BatchCandidateCreateRequest,
    CandidateTextCreateRequest,
    HealthResponse,
    InterviewSubmitRequest,
    JobCreateRequest,
    JobWeightsRequest,
    LoginRequest,
    StageTransitionRequest,
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    seed_demo_data()
    yield


app = FastAPI(
    title="HireLens v2.0 AI ATS & Hybrid Resume Screening API",
    version="2.0.0",
    description=(
        "Explainable AI Resume Screening with PostgreSQL Full-Text Search + pgvector HNSW "
        "Reciprocal Rank Fusion (RRF), Blind Screening PII Redaction, ATS Stage FSM, "
        "Golden-Set Retrieval Eval Harness, and Anti-Fluff Rubric Interviews."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _build_default_fts_or_query(job: Dict[str, Any]) -> str:
    raw_terms: List[str] = []
    for skill in list(job["must_have_skills"]) + list(job["nice_to_have_skills"]):
        raw_terms.extend(re.findall(r"[A-Za-z0-9]{2,}", skill))
    raw_terms.extend(re.findall(r"[A-Za-z0-9]{3,}", str(job["title"])))
    deduped = list(dict.fromkeys(t.lower() for t in raw_terms))[:24]
    return " | ".join(deduped) if deduped else "engineer"


def _serialize_job(row: Dict[str, Any], candidate_count: Optional[int] = None) -> Dict[str, Any]:
    weights = row.get("weights_json") or DEFAULT_WEIGHTS
    payload = {
        "id": row["id"],
        "slug": row["slug"],
        "title": row["title"],
        "department": row["department"],
        "location": row["location"],
        "min_years": float(row["min_years"]),
        "description": row["description"],
        "must_have_skills": row["must_have_skills"],
        "nice_to_have_skills": row["nice_to_have_skills"],
        "weights": weights,
        "created_at": row["created_at"].isoformat(),
    }
    if candidate_count is not None:
        payload["candidate_count"] = int(candidate_count)
    elif "candidate_count" in row:
        payload["candidate_count"] = int(row["candidate_count"])
    return payload


def _fetch_job_ranking(
    job_id: int,
    custom_query: Optional[str] = None,
    blind: bool = False,
    stage_filter: Optional[str] = None,
) -> Dict[str, Any]:
    with get_conn() as conn:
        job = conn.execute(
            """
            SELECT id, slug, title, department, location, min_years, description,
                   must_have_skills, nice_to_have_skills, weights_json, created_at
            FROM jobs
            WHERE id = %s
            """,
            (job_id,),
        ).fetchone()
        if not job:
            raise HTTPException(status_code=404, detail=f"Job {job_id} not found")

        q_clean = (custom_query or "").strip()
        if q_clean:
            query_vector = to_pgvector_literal(embed_text(q_clean))
            sql = """
            WITH q AS (
                SELECT websearch_to_tsquery('english', %s) AS tsq,
                       %s::vector AS qvec
            ),
            scored AS (
                SELECT
                    c.id,
                    c.job_id,
                    c.full_name,
                    c.email,
                    c.source_filename,
                    c.blind_alias,
                    c.stage,
                    c.years_experience,
                    c.extracted_skills,
                    c.evidence_json,
                    c.created_at,
                    COALESCE(ts_rank_cd(c.search_tsv, q.tsq), 0.0) AS fts_raw,
                    GREATEST(0.0, 1.0 - (c.embedding <=> q.qvec)) AS cosine_sim,
                    ROW_NUMBER() OVER (
                        ORDER BY COALESCE(ts_rank_cd(c.search_tsv, q.tsq), 0.0) DESC, c.id ASC
                    ) AS fts_rank,
                    ROW_NUMBER() OVER (
                        ORDER BY (c.embedding <=> q.qvec) ASC, c.id ASC
                    ) AS vector_rank
                FROM candidates c, q
                WHERE c.job_id = %s
            )
            SELECT
                s.*,
                (1.0 / (%s + s.fts_rank) + 1.0 / (%s + s.vector_rank)) AS sql_rrf,
                li.id AS latest_interview_id,
                li.status AS latest_interview_status,
                li.overall_score AS latest_interview_score,
                li.decision AS latest_interview_decision
            FROM scored s
            LEFT JOIN LATERAL (
                SELECT id, status, overall_score, decision
                FROM interviews i
                WHERE i.candidate_id = s.id
                ORDER BY i.created_at DESC
                LIMIT 1
            ) li ON TRUE
            ORDER BY sql_rrf DESC, s.id ASC
            """
            rows = conn.execute(
                sql,
                (q_clean, query_vector, job_id, settings.RRF_K, settings.RRF_K),
            ).fetchall()
            search_mode = "custom_hybrid_rrf"
        else:
            or_query = _build_default_fts_or_query(job)
            sql = """
            WITH q AS (
                SELECT to_tsquery('english', %s) AS tsq,
                       j.embedding AS qvec
                FROM jobs j
                WHERE j.id = %s
            ),
            scored AS (
                SELECT
                    c.id,
                    c.job_id,
                    c.full_name,
                    c.email,
                    c.source_filename,
                    c.blind_alias,
                    c.stage,
                    c.years_experience,
                    c.extracted_skills,
                    c.evidence_json,
                    c.created_at,
                    COALESCE(ts_rank_cd(c.search_tsv, q.tsq), 0.0) AS fts_raw,
                    GREATEST(0.0, 1.0 - (c.embedding <=> q.qvec)) AS cosine_sim,
                    ROW_NUMBER() OVER (
                        ORDER BY COALESCE(ts_rank_cd(c.search_tsv, q.tsq), 0.0) DESC, c.id ASC
                    ) AS fts_rank,
                    ROW_NUMBER() OVER (
                        ORDER BY (c.embedding <=> q.qvec) ASC, c.id ASC
                    ) AS vector_rank
                FROM candidates c, q
                WHERE c.job_id = %s
            )
            SELECT
                s.*,
                (1.0 / (%s + s.fts_rank) + 1.0 / (%s + s.vector_rank)) AS sql_rrf,
                li.id AS latest_interview_id,
                li.status AS latest_interview_status,
                li.overall_score AS latest_interview_score,
                li.decision AS latest_interview_decision
            FROM scored s
            LEFT JOIN LATERAL (
                SELECT id, status, overall_score, decision
                FROM interviews i
                WHERE i.candidate_id = s.id
                ORDER BY i.created_at DESC
                LIMIT 1
            ) li ON TRUE
            ORDER BY sql_rrf DESC, s.id ASC
            """
            rows = conn.execute(
                sql,
                (or_query, job_id, job_id, settings.RRF_K, settings.RRF_K),
            ).fetchall()
            search_mode = "jd_hybrid_rrf"

    job_weights = job.get("weights_json") or DEFAULT_WEIGHTS
    stage_norm = (stage_filter or "").strip().upper()
    stage_counts: Dict[str, int] = {}

    ranked: List[Dict[str, Any]] = []
    for row in rows:
        row_stage = str(row.get("stage") or "NEW")
        stage_counts[row_stage] = stage_counts.get(row_stage, 0) + 1
        if stage_norm and stage_norm != "ALL" and row_stage != stage_norm:
            continue

        fit = score_candidate_fit(
            must_have_skills=job["must_have_skills"],
            nice_to_have_skills=job["nice_to_have_skills"],
            min_years=float(job["min_years"]),
            candidate_skills=row["extracted_skills"] or [],
            candidate_years=float(row["years_experience"] or 0.0),
            fts_rank=int(row["fts_rank"]),
            vector_rank=int(row["vector_rank"]),
            cosine_sim=float(row["cosine_sim"] or 0.0),
            fts_raw_score=float(row["fts_raw"] or 0.0),
            rrf_k=settings.RRF_K,
            weights=job_weights,
        )
        alias = str(row.get("blind_alias") or f"Candidate #{int(row['id']):06d}")
        entry: Dict[str, Any] = {
            "id": row["id"],
            "job_id": row["job_id"],
            "full_name": row["full_name"],
            "email": row["email"],
            "blind_alias": alias,
            "blind_mode": False,
            "stage": row_stage,
            "source_filename": row["source_filename"],
            "years_experience": float(row["years_experience"]),
            "extracted_skills": row["extracted_skills"] or [],
            "evidence_count": sum(len(v) for v in (row["evidence_json"] or {}).values()),
            "composite_score": fit["composite_score"],
            "breakdown": fit["breakdown"],
            "retrieval": fit["retrieval"],
            "matched_must_have": fit["matched_must_have"],
            "missing_must_have": fit["missing_must_have"],
            "matched_nice_to_have": fit["matched_nice_to_have"],
            "missing_nice_to_have": fit["missing_nice_to_have"],
            "latest_interview": (
                {
                    "id": row["latest_interview_id"],
                    "status": row["latest_interview_status"],
                    "overall_score": row["latest_interview_score"],
                    "decision": row["latest_interview_decision"],
                }
                if row["latest_interview_id"]
                else None
            ),
            "created_at": row["created_at"].isoformat(),
        }
        if blind:
            entry = apply_blind_mode_to_ranked_item(entry, alias)
        ranked.append(entry)

    if q_clean:
        ranked.sort(
            key=lambda item: (
                item["retrieval"]["rrf_raw"],
                item["retrieval"]["cosine_similarity"],
                item["composite_score"],
            ),
            reverse=True,
        )
    else:
        ranked.sort(
            key=lambda item: (item["composite_score"], item["retrieval"]["rrf_raw"]),
            reverse=True,
        )

    for idx, item in enumerate(ranked, start=1):
        item["rank"] = idx

    return {
        "job": _serialize_job(job),
        "search_mode": search_mode,
        "query": q_clean or None,
        "blind_mode": blind,
        "stage_counts": stage_counts,
        "rrf_k": settings.RRF_K,
        "candidates": ranked,
    }


# ---------------------------------------------------------------------------
# Health & Auth
# ---------------------------------------------------------------------------


@app.get("/health", response_model=HealthResponse)
def health_check() -> HealthResponse:
    with get_conn() as conn:
        pgv = conn.execute(
            "SELECT EXISTS(SELECT 1 FROM pg_extension WHERE extname = 'vector') AS ok"
        ).fetchone()
        jobs_cnt = conn.execute("SELECT COUNT(*) AS cnt FROM jobs").fetchone()
        cand_cnt = conn.execute("SELECT COUNT(*) AS cnt FROM candidates").fetchone()

    return HealthResponse(
        status="ok",
        version="2.0.0",
        database="connected",
        pgvector=bool(pgv["ok"]) if pgv else False,
        embedding_dim=settings.EMBEDDING_DIM,
        rrf_k=settings.RRF_K,
        jobs_count=int(jobs_cnt["cnt"]),
        candidates_count=int(cand_cnt["cnt"]),
    )


@app.post("/v1/auth/login")
def login(payload: LoginRequest) -> Dict[str, Any]:
    email_norm = payload.email.strip().lower()
    with get_conn() as conn:
        user = conn.execute(
            "SELECT id, email, full_name, role, password_hash FROM users WHERE LOWER(email) = %s",
            (email_norm,),
        ).fetchone()
    if not user or not verify_password(payload.password, str(user["password_hash"])):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    token = sign_jwt(
        user_id=int(user["id"]),
        email=str(user["email"]),
        full_name=str(user["full_name"]),
        role=str(user["role"]),
    )
    return {
        "token": token,
        "user": {
            "id": int(user["id"]),
            "email": str(user["email"]),
            "full_name": str(user["full_name"]),
            "role": str(user["role"]),
        },
    }


@app.get("/v1/auth/me")
def get_me(user: AuthUser = Depends(get_current_user)) -> Dict[str, Any]:
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role,
    }


@app.get("/v1/taxonomy")
def get_taxonomy(_user: AuthUser = Depends(get_current_user)) -> Dict[str, Any]:
    items = list_taxonomy_catalog()
    return {"count": len(items), "skills": items}


# ---------------------------------------------------------------------------
# Jobs, Scoring Weights & Hybrid Ranking
# ---------------------------------------------------------------------------


@app.get("/v1/jobs")
def list_jobs(_user: AuthUser = Depends(get_current_user)) -> Dict[str, Any]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT
                j.id, j.slug, j.title, j.department, j.location, j.min_years,
                j.description, j.must_have_skills, j.nice_to_have_skills,
                j.weights_json, j.created_at,
                COUNT(c.id)::int AS candidate_count
            FROM jobs j
            LEFT JOIN candidates c ON c.job_id = j.id
            GROUP BY j.id
            ORDER BY j.id ASC
            """
        ).fetchall()

    return {"jobs": [_serialize_job(r) for r in rows]}


@app.post("/v1/jobs", status_code=201)
def create_job(
    payload: JobCreateRequest,
    user: AuthUser = Depends(require_role("RECRUITER")),
) -> Dict[str, Any]:
    try:
        weights = validate_weights(payload.weights)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    must_norm = normalize_skill_list(payload.must_have_skills)
    nice_norm = normalize_skill_list(payload.nice_to_have_skills)
    job_vec = embed_text(
        build_job_embedding_text(payload.title, payload.description, must_norm, nice_norm),
        explicit_skills=must_norm + nice_norm,
    )

    with get_conn() as conn:
        slug = unique_job_slug(conn, payload.title)
        row = conn.execute(
            """
            INSERT INTO jobs (slug, title, department, location, min_years, description, must_have_skills, nice_to_have_skills, weights_json, embedding)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::vector)
            RETURNING id, slug, title, department, location, min_years, description, must_have_skills, nice_to_have_skills, weights_json, created_at
            """,
            (
                slug,
                payload.title,
                payload.department,
                payload.location,
                payload.min_years,
                payload.description,
                must_norm,
                nice_norm,
                json.dumps(weights),
                to_pgvector_literal(job_vec),
            ),
        ).fetchone()
        write_audit(
            conn,
            user,
            "JOB_CREATED",
            f"Created requisition '{payload.title}' ({len(must_norm)} must-have skills)",
            entity_id=str(row["id"]),
        )

    event_hub.publish(
        "JOB_CREATED",
        f"Created job '{payload.title}'",
        user.email,
        entity_id=str(row["id"]),
    )
    return {"job": _serialize_job(row, candidate_count=0)}


@app.patch("/v1/jobs/{job_id}/weights")
def update_job_weights(
    job_id: int,
    payload: JobWeightsRequest,
    user: AuthUser = Depends(require_role("HIRING_MANAGER")),
) -> Dict[str, Any]:
    try:
        weights = validate_weights(payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    with get_conn() as conn:
        row = conn.execute(
            """
            UPDATE jobs
            SET weights_json = %s::jsonb
            WHERE id = %s
            RETURNING id, slug, title, department, location, min_years, description,
                      must_have_skills, nice_to_have_skills, weights_json, created_at
            """,
            (json.dumps(weights), job_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail=f"Job {job_id} not found")
        write_audit(
            conn,
            user,
            "WEIGHTS_UPDATED",
            f"Updated scoring weights on job #{job_id}: {weights}",
            entity_id=str(job_id),
        )

    event_hub.publish(
        "WEIGHTS_UPDATED",
        f"Updated scoring weights on job #{job_id}",
        user.email,
        entity_id=str(job_id),
    )
    return {"job": _serialize_job(row)}


@app.get("/v1/jobs/{job_id}/ranking")
def get_job_ranking(
    job_id: int,
    q: Optional[str] = Query(default=None, description="Optional live hybrid FTS + pgvector search query"),
    blind: bool = Query(default=False, description="Enable Blind Screening PII redaction"),
    stage: Optional[str] = Query(default=None, description="Optional ATS stage filter"),
    _user: AuthUser = Depends(get_current_user),
) -> Dict[str, Any]:
    return _fetch_job_ranking(job_id, custom_query=q, blind=blind, stage_filter=stage)


@app.get("/v1/jobs/{job_id}/compare")
def compare_candidates(
    job_id: int,
    ids: str = Query(..., description="Comma-separated candidate IDs (2-4)"),
    blind: bool = Query(default=False),
    _user: AuthUser = Depends(get_current_user),
) -> Dict[str, Any]:
    try:
        target_ids = [int(x.strip()) for x in ids.split(",") if x.strip()]
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="ids must be comma-separated integers") from exc

    if len(target_ids) < 2 or len(target_ids) > 4:
        raise HTTPException(status_code=400, detail="Select between 2 and 4 candidates to compare")

    ranking = _fetch_job_ranking(job_id, blind=blind)
    by_id = {c["id"]: c for c in ranking["candidates"]}
    selected = [by_id[cid] for cid in target_ids if cid in by_id]
    if len(selected) < 2:
        raise HTTPException(status_code=404, detail="At least 2 matching candidates required in this job")

    all_skills = list(
        dict.fromkeys(
            list(ranking["job"]["must_have_skills"]) + list(ranking["job"]["nice_to_have_skills"])
        )
    )
    skill_matrix = []
    for skill in all_skills:
        is_must = skill in ranking["job"]["must_have_skills"]
        skill_matrix.append(
            {
                "skill": skill,
                "required": is_must,
                "coverage": {
                    str(c["id"]): (skill in c["extracted_skills"]) for c in selected
                },
            }
        )

    top_composite = max(selected, key=lambda c: c["composite_score"])
    top_exp = max(selected, key=lambda c: c["years_experience"])
    top_cosine = max(selected, key=lambda c: c["retrieval"]["cosine_similarity"])

    return {
        "job": ranking["job"],
        "blind_mode": blind,
        "candidates": selected,
        "skill_matrix": skill_matrix,
        "highlights": {
            "top_composite_id": top_composite["id"],
            "top_experience_id": top_exp["id"],
            "top_semantic_id": top_cosine["id"],
        },
    }


@app.get("/v1/jobs/{job_id}/export.csv")
def export_job_shortlist_csv(
    job_id: int,
    blind: bool = Query(default=False),
    stage: Optional[str] = Query(default=None),
    _user: AuthUser = Depends(get_current_user),
) -> Response:
    ranking = _fetch_job_ranking(job_id, blind=blind, stage_filter=stage)
    csv_body = export_shortlist_csv(ranking["job"]["title"], ranking["candidates"])
    suffix = "-blind" if blind else ""
    filename = f"hirelens-{ranking['job']['slug']}{suffix}.csv"
    return Response(
        content=csv_body,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ---------------------------------------------------------------------------
# Candidate Ingestion (Deduplicated via SHA-256), Batch Ingest & Stage FSM
# ---------------------------------------------------------------------------


def _insert_candidate_record(
    *,
    job_id: int,
    resume_text: str,
    full_name: Optional[str],
    email: Optional[str],
    source_filename: str,
    user: AuthUser,
) -> Dict[str, Any]:
    inferred_name, inferred_email = extract_contact_header(resume_text)
    final_name = (full_name or "").strip() or inferred_name
    final_email = (email or "").strip() or inferred_email

    skills, evidence = extract_skills_with_evidence(resume_text)
    years = estimate_years_experience(resume_text)
    cand_vec = embed_text(resume_text, explicit_skills=skills)
    sha = compute_resume_sha256(resume_text)
    alias = make_blind_alias(sha)

    try:
        with get_conn() as conn:
            job = conn.execute("SELECT id FROM jobs WHERE id = %s", (job_id,)).fetchone()
            if not job:
                raise HTTPException(status_code=404, detail=f"Job {job_id} not found")

            row = conn.execute(
                """
                INSERT INTO candidates (
                    job_id, full_name, email, source_filename, resume_text,
                    resume_sha256, blind_alias, stage,
                    years_experience, extracted_skills, evidence_json, embedding
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, 'NEW', %s, %s, %s::jsonb, %s::vector)
                RETURNING id, job_id, full_name, email, source_filename, blind_alias, stage,
                          years_experience, extracted_skills, evidence_json, created_at
                """,
                (
                    job_id,
                    final_name,
                    final_email,
                    source_filename,
                    resume_text,
                    sha,
                    alias,
                    years,
                    skills,
                    json.dumps(evidence),
                    to_pgvector_literal(cand_vec),
                ),
            ).fetchone()
            write_audit(
                conn,
                user,
                "CANDIDATE_INGESTED",
                f"Ingested CV for {final_name} ({len(skills)} skills) into job #{job_id}",
                entity_id=str(row["id"]),
            )
    except UniqueViolation as exc:
        raise HTTPException(
            status_code=409,
            detail="Duplicate resume detected for this job requisition (matching SHA-256 fingerprint)",
        ) from exc

    ranking = _fetch_job_ranking(job_id)
    ranked_entry = next((c for c in ranking["candidates"] if c["id"] == row["id"]), None)
    event_hub.publish(
        "CANDIDATE_INGESTED",
        f"Indexed {final_name} into job #{job_id}",
        user.email,
        entity_id=str(row["id"]),
    )
    return {
        "candidate": {
            "id": row["id"],
            "job_id": row["job_id"],
            "full_name": row["full_name"],
            "email": row["email"],
            "blind_alias": row["blind_alias"],
            "stage": row["stage"],
            "source_filename": row["source_filename"],
            "years_experience": float(row["years_experience"]),
            "extracted_skills": row["extracted_skills"],
            "evidence_map": row["evidence_json"],
            "created_at": row["created_at"].isoformat(),
            "ranking": ranked_entry,
        }
    }


@app.post("/v1/jobs/{job_id}/candidates", status_code=201)
def create_candidate_from_text(
    job_id: int,
    payload: CandidateTextCreateRequest,
    user: AuthUser = Depends(require_role("RECRUITER")),
) -> Dict[str, Any]:
    return _insert_candidate_record(
        job_id=job_id,
        resume_text=payload.resume_text,
        full_name=payload.full_name,
        email=payload.email,
        source_filename=payload.source_filename,
        user=user,
    )


@app.post("/v1/jobs/{job_id}/candidates/batch", status_code=201)
def batch_create_candidates(
    job_id: int,
    payload: BatchCandidateCreateRequest,
    user: AuthUser = Depends(require_role("RECRUITER")),
) -> Dict[str, Any]:
    created: List[Dict[str, Any]] = []
    duplicates: List[Dict[str, Any]] = []
    for idx, item in enumerate(payload.candidates):
        try:
            res = _insert_candidate_record(
                job_id=job_id,
                resume_text=item.resume_text,
                full_name=item.full_name,
                email=item.email,
                source_filename=item.source_filename,
                user=user,
            )
            created.append(res["candidate"])
        except HTTPException as exc:
            if exc.status_code == 409:
                duplicates.append(
                    {
                        "index": idx,
                        "source_filename": item.source_filename,
                        "reason": exc.detail,
                    }
                )
            else:
                raise
    return {
        "created_count": len(created),
        "duplicate_count": len(duplicates),
        "created": created,
        "duplicates": duplicates,
    }


@app.post("/v1/jobs/{job_id}/candidates/upload", status_code=201)
async def upload_candidate_file(
    job_id: int,
    file: UploadFile = File(...),
    full_name: Optional[str] = Form(default=None),
    email: Optional[str] = Form(default=None),
    user: AuthUser = Depends(require_role("RECRUITER")),
) -> Dict[str, Any]:
    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")
    if len(raw_bytes) > 5 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Resume file exceeds 5MB limit")

    try:
        text = extract_text_from_upload(file.filename or "resume.pdf", file.content_type, raw_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Failed to parse resume file: {exc}") from exc

    return _insert_candidate_record(
        job_id=job_id,
        resume_text=text,
        full_name=full_name,
        email=email,
        source_filename=file.filename or "uploaded-resume.pdf",
        user=user,
    )


def _load_candidate_detail(candidate_id: int, blind: bool = False) -> Dict[str, Any]:
    with get_conn() as conn:
        cand = conn.execute(
            """
            SELECT id, job_id, full_name, email, source_filename, resume_text,
                   blind_alias, stage, years_experience, extracted_skills, evidence_json, created_at
            FROM candidates
            WHERE id = %s
            """,
            (candidate_id,),
        ).fetchone()
        if not cand:
            raise HTTPException(status_code=404, detail=f"Candidate {candidate_id} not found")

        interviews = conn.execute(
            """
            SELECT id, status, questions_json, answers_json, rubric_json,
                   overall_score, decision, created_at, submitted_at
            FROM interviews
            WHERE candidate_id = %s
            ORDER BY created_at DESC
            """,
            (candidate_id,),
        ).fetchall()

        history = conn.execute(
            """
            SELECT id, from_stage, to_stage, note, actor_email, created_at
            FROM stage_history
            WHERE candidate_id = %s
            ORDER BY created_at DESC
            LIMIT 25
            """,
            (candidate_id,),
        ).fetchall()

    ranking = _fetch_job_ranking(int(cand["job_id"]), blind=False)
    ranked_entry = next((c for c in ranking["candidates"] if c["id"] == candidate_id), None)
    alias = str(cand.get("blind_alias") or f"Candidate #{candidate_id:06d}")

    detail: Dict[str, Any] = {
        "candidate": {
            "id": cand["id"],
            "job_id": cand["job_id"],
            "full_name": cand["full_name"],
            "email": cand["email"],
            "blind_alias": alias,
            "blind_mode": False,
            "stage": cand["stage"],
            "source_filename": cand["source_filename"],
            "resume_text": cand["resume_text"],
            "years_experience": float(cand["years_experience"]),
            "extracted_skills": cand["extracted_skills"] or [],
            "evidence_map": cand["evidence_json"] or {},
            "created_at": cand["created_at"].isoformat(),
            "ranking": ranked_entry,
        },
        "job": ranking["job"],
        "stage_history": [
            {
                "id": h["id"],
                "from_stage": h["from_stage"],
                "to_stage": h["to_stage"],
                "note": h["note"],
                "actor_email": h["actor_email"],
                "created_at": h["created_at"].isoformat(),
            }
            for h in history
        ],
        "interviews": [
            {
                "id": iv["id"],
                "status": iv["status"],
                "questions": iv["questions_json"],
                "answers": iv["answers_json"],
                "rubric": iv["rubric_json"],
                "overall_score": iv["overall_score"],
                "decision": iv["decision"],
                "created_at": iv["created_at"].isoformat(),
                "submitted_at": iv["submitted_at"].isoformat() if iv["submitted_at"] else None,
            }
            for iv in interviews
        ],
    }
    if blind:
        return apply_blind_mode_to_detail(detail, alias)
    return detail


@app.get("/v1/candidates/{candidate_id}")
def get_candidate_detail(
    candidate_id: int,
    blind: bool = Query(default=False),
    _user: AuthUser = Depends(get_current_user),
) -> Dict[str, Any]:
    return _load_candidate_detail(candidate_id, blind=blind)


@app.post("/v1/candidates/{candidate_id}/stage")
def transition_candidate_stage(
    candidate_id: int,
    payload: StageTransitionRequest,
    user: AuthUser = Depends(require_role("RECRUITER")),
) -> Dict[str, Any]:
    target_stage = payload.to_stage.strip().upper()
    with get_conn() as conn:
        cand = conn.execute(
            "SELECT id, full_name, stage FROM candidates WHERE id = %s FOR UPDATE",
            (candidate_id,),
        ).fetchone()
        if not cand:
            raise HTTPException(status_code=404, detail=f"Candidate {candidate_id} not found")

        cur_stage = str(cand["stage"])
        ok, status_code, msg = validate_stage_transition(cur_stage, target_stage, user.role)
        if not ok:
            raise HTTPException(status_code=status_code, detail=msg)

        conn.execute(
            "UPDATE candidates SET stage = %s WHERE id = %s",
            (target_stage, candidate_id),
        )
        conn.execute(
            """
            INSERT INTO stage_history (candidate_id, from_stage, to_stage, note, actor_email)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (candidate_id, cur_stage, target_stage, payload.note.strip(), user.email),
        )
        write_audit(
            conn,
            user,
            "STAGE_TRANSITION",
            f"Moved {cand['full_name']} from {cur_stage} -> {target_stage}",
            entity_id=str(candidate_id),
        )

    event_hub.publish(
        "STAGE_CHANGED",
        f"Moved candidate #{candidate_id} {cur_stage} -> {target_stage}",
        user.email,
        entity_id=str(candidate_id),
    )
    return {
        "candidate_id": candidate_id,
        "from_stage": cur_stage,
        "to_stage": target_stage,
        "note": payload.note.strip(),
    }


# ---------------------------------------------------------------------------
# Gap-Targeted Rubric Interviews (Row-Locked Grading)
# ---------------------------------------------------------------------------


@app.post("/v1/candidates/{candidate_id}/interview/start", status_code=201)
def start_interview(
    candidate_id: int,
    user: AuthUser = Depends(get_current_user),
) -> Dict[str, Any]:
    detail = _load_candidate_detail(candidate_id, blind=False)
    cand = detail["candidate"]
    job = detail["job"]
    ranking_info = cand["ranking"]

    questions = generate_screening_questions(
        job_title=job["title"],
        must_have_skills=job["must_have_skills"],
        matched_must_have=ranking_info["matched_must_have"],
        missing_must_have=ranking_info["missing_must_have"],
        evidence_map=cand["evidence_map"],
        years_experience=cand["years_experience"],
    )

    with get_conn() as conn:
        row = conn.execute(
            """
            INSERT INTO interviews (candidate_id, job_id, status, questions_json)
            VALUES (%s, %s, 'IN_PROGRESS', %s::jsonb)
            RETURNING id, candidate_id, job_id, status, questions_json, created_at
            """,
            (candidate_id, int(cand["job_id"]), json.dumps(questions)),
        ).fetchone()
        write_audit(
            conn,
            user,
            "INTERVIEW_STARTED",
            f"Started rubric screening #{row['id']} for {cand['full_name']}",
            entity_id=str(row["id"]),
        )

    return {
        "interview": {
            "id": row["id"],
            "candidate_id": row["candidate_id"],
            "job_id": row["job_id"],
            "status": row["status"],
            "questions": row["questions_json"],
            "created_at": row["created_at"].isoformat(),
        }
    }


@app.post("/v1/interviews/{interview_id}/submit")
def submit_interview(
    interview_id: int,
    payload: InterviewSubmitRequest,
    user: AuthUser = Depends(get_current_user),
) -> Dict[str, Any]:
    with get_conn() as conn:
        # Row-level lock prevents concurrent double-submit grading overwrites!
        iv = conn.execute(
            """
            SELECT id, candidate_id, job_id, status, questions_json
            FROM interviews
            WHERE id = %s
            FOR UPDATE
            """,
            (interview_id,),
        ).fetchone()
        if not iv:
            raise HTTPException(status_code=404, detail=f"Interview {interview_id} not found")
        if str(iv["status"]) == "GRADED":
            raise HTTPException(
                status_code=409,
                detail=f"Interview #{interview_id} has already been graded; start a new session to re-evaluate",
            )

        answers_map = {item.question_id: item.answer for item in payload.answers}
        rubric = grade_interview(iv["questions_json"], answers_map)

        updated = conn.execute(
            """
            UPDATE interviews
            SET status = 'GRADED',
                answers_json = %s::jsonb,
                rubric_json = %s::jsonb,
                overall_score = %s,
                decision = %s,
                submitted_at = NOW()
            WHERE id = %s
            RETURNING id, candidate_id, job_id, status, questions_json, answers_json,
                      rubric_json, overall_score, decision, created_at, submitted_at
            """,
            (
                json.dumps(answers_map),
                json.dumps(rubric),
                rubric["overall_score"],
                rubric["decision"],
                interview_id,
            ),
        ).fetchone()
        write_audit(
            conn,
            user,
            "INTERVIEW_GRADED",
            f"Graded interview #{interview_id}: {rubric['decision']} ({rubric['overall_score']}/100)",
            entity_id=str(interview_id),
        )

    event_hub.publish(
        "INTERVIEW_GRADED",
        f"Interview #{interview_id} graded {rubric['decision']} ({rubric['overall_score']}/100)",
        user.email,
        entity_id=str(interview_id),
    )
    return {
        "interview": {
            "id": updated["id"],
            "candidate_id": updated["candidate_id"],
            "job_id": updated["job_id"],
            "status": updated["status"],
            "questions": updated["questions_json"],
            "answers": updated["answers_json"],
            "rubric": updated["rubric_json"],
            "overall_score": updated["overall_score"],
            "decision": updated["decision"],
            "created_at": updated["created_at"].isoformat(),
            "submitted_at": updated["submitted_at"].isoformat() if updated["submitted_at"] else None,
        }
    }


@app.get("/v1/interviews/{interview_id}")
def get_interview(
    interview_id: int,
    _user: AuthUser = Depends(get_current_user),
) -> Dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT id, candidate_id, job_id, status, questions_json, answers_json,
                   rubric_json, overall_score, decision, created_at, submitted_at
            FROM interviews
            WHERE id = %s
            """,
            (interview_id,),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail=f"Interview {interview_id} not found")

    return {
        "interview": {
            "id": row["id"],
            "candidate_id": row["candidate_id"],
            "job_id": row["job_id"],
            "status": row["status"],
            "questions": row["questions_json"],
            "answers": row["answers_json"],
            "rubric": row["rubric_json"],
            "overall_score": row["overall_score"],
            "decision": row["decision"],
            "created_at": row["created_at"].isoformat(),
            "submitted_at": row["submitted_at"].isoformat() if row["submitted_at"] else None,
        }
    }


# ---------------------------------------------------------------------------
# Reproducible Retrieval & Anti-Fluff Eval Harness + Audit Trail + Live SSE
# ---------------------------------------------------------------------------


@app.post("/v1/eval/run", status_code=201)
def run_eval_benchmark(
    user: AuthUser = Depends(require_role("HIRING_MANAGER")),
) -> Dict[str, Any]:
    report = run_retrieval_and_rubric_eval(rrf_k=settings.RRF_K)
    with get_conn() as conn:
        row = conn.execute(
            """
            INSERT INTO eval_runs (
                triggered_by, dataset_size, rrf_k, fts_mrr, vector_mrr, hybrid_mrr,
                hybrid_recall_at_3, hybrid_ndcg_at_3, fluff_separation_delta,
                passed_quality_gate, details_json
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
            RETURNING id, triggered_by, dataset_size, rrf_k, fts_mrr, vector_mrr, hybrid_mrr,
                      hybrid_recall_at_3, hybrid_ndcg_at_3, fluff_separation_delta,
                      passed_quality_gate, details_json, created_at
            """,
            (
                user.email,
                report["dataset_size"],
                report["rrf_k"],
                report["fts_mrr"],
                report["vector_mrr"],
                report["hybrid_mrr"],
                report["hybrid_recall_at_3"],
                report["hybrid_ndcg_at_3"],
                report["fluff_separation_delta"],
                report["passed_quality_gate"],
                json.dumps(report),
            ),
        ).fetchone()
        write_audit(
            conn,
            user,
            "EVAL_BENCHMARK_RUN",
            f"Ran AI Eval Harness: Hybrid MRR={report['hybrid_mrr']}, Recall@3={report['hybrid_recall_at_3']}, Fluff Delta={report['fluff_separation_delta']}",
            entity_id=str(row["id"]),
        )

    event_hub.publish(
        "EVAL_COMPLETED",
        f"Eval #{row['id']} passed={report['passed_quality_gate']} (Hybrid MRR {report['hybrid_mrr']})",
        user.email,
        entity_id=str(row["id"]),
    )
    return {
        "eval_run": {
            "id": row["id"],
            "triggered_by": row["triggered_by"],
            "dataset_size": row["dataset_size"],
            "rrf_k": row["rrf_k"],
            "fts_mrr": float(row["fts_mrr"]),
            "vector_mrr": float(row["vector_mrr"]),
            "hybrid_mrr": float(row["hybrid_mrr"]),
            "hybrid_recall_at_3": float(row["hybrid_recall_at_3"]),
            "hybrid_ndcg_at_3": float(row["hybrid_ndcg_at_3"]),
            "fluff_separation_delta": float(row["fluff_separation_delta"]),
            "passed_quality_gate": bool(row["passed_quality_gate"]),
            "details": row["details_json"],
            "created_at": row["created_at"].isoformat(),
        }
    }


@app.get("/v1/eval/runs")
def list_eval_runs(_user: AuthUser = Depends(get_current_user)) -> Dict[str, Any]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT id, triggered_by, dataset_size, rrf_k, fts_mrr, vector_mrr, hybrid_mrr,
                   hybrid_recall_at_3, hybrid_ndcg_at_3, fluff_separation_delta,
                   passed_quality_gate, details_json, created_at
            FROM eval_runs
            ORDER BY created_at DESC
            LIMIT 20
            """
        ).fetchall()
    return {
        "runs": [
            {
                "id": r["id"],
                "triggered_by": r["triggered_by"],
                "dataset_size": r["dataset_size"],
                "rrf_k": r["rrf_k"],
                "fts_mrr": float(r["fts_mrr"]),
                "vector_mrr": float(r["vector_mrr"]),
                "hybrid_mrr": float(r["hybrid_mrr"]),
                "hybrid_recall_at_3": float(r["hybrid_recall_at_3"]),
                "hybrid_ndcg_at_3": float(r["hybrid_ndcg_at_3"]),
                "fluff_separation_delta": float(r["fluff_separation_delta"]),
                "passed_quality_gate": bool(r["passed_quality_gate"]),
                "details": r["details_json"],
                "created_at": r["created_at"].isoformat(),
            }
            for r in rows
        ]
    }


@app.get("/v1/audit-logs")
def list_audit_logs(
    _user: AuthUser = Depends(require_role("HIRING_MANAGER")),
) -> Dict[str, Any]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT id, actor_email, actor_role, action, entity_id, summary, created_at
            FROM audit_logs
            ORDER BY created_at DESC
            LIMIT 100
            """
        ).fetchall()
    return {
        "logs": [
            {
                "id": r["id"],
                "actor_email": r["actor_email"],
                "actor_role": r["actor_role"],
                "action": r["action"],
                "entity_id": r["entity_id"],
                "summary": r["summary"],
                "created_at": r["created_at"].isoformat(),
            }
            for r in rows
        ]
    }


@app.get("/v1/events/stream")
async def stream_events(user: AuthUser = Depends(get_current_user)) -> StreamingResponse:
    sub = event_hub.subscribe()
    _, queue = sub

    async def _gen() -> AsyncIterator[str]:
        try:
            init_payload = json.dumps(
                {"status": "connected", "user": user.email, "role": user.role}
            )
            yield f"event: connected\ndata: {init_payload}\n\n"
            while True:
                try:
                    msg = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield f"event: hirelens_event\ndata: {msg}\n\n"
                except asyncio.TimeoutError:
                    yield ": ping\n\n"
        finally:
            event_hub.unsubscribe(sub)

    return StreamingResponse(
        _gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
