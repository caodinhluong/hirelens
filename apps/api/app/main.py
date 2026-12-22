from __future__ import annotations

from contextlib import asynccontextmanager
import json
import re
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.db import build_job_embedding_text, get_conn, init_db, seed_demo_data, unique_job_slug
from app.engine.hybrid import embed_text, score_candidate_fit, to_pgvector_literal
from app.engine.interview import generate_screening_questions, grade_interview
from app.engine.parser import extract_text_from_upload
from app.engine.taxonomy import (
    estimate_years_experience,
    extract_contact_header,
    extract_skills_with_evidence,
    list_taxonomy_catalog,
    normalize_skill_list,
)
from app.models import (
    CandidateTextCreateRequest,
    HealthResponse,
    InterviewSubmitRequest,
    JobCreateRequest,
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    seed_demo_data()
    yield


app = FastAPI(
    title="HireLens AI ATS & Hybrid Resume Screening API",
    version="1.0.0",
    description=(
        "Explainable AI Resume Screening with PostgreSQL Full-Text Search + pgvector HNSW "
        "Reciprocal Rank Fusion (RRF), Verbatim CV Evidence Extraction, and Gap-Targeted Rubric Interviews."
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
    """Build a safe OR-joined PostgreSQL tsquery from the job's canonical skills & title tokens."""
    raw_terms: List[str] = []
    for skill in list(job["must_have_skills"]) + list(job["nice_to_have_skills"]):
        raw_terms.extend(re.findall(r"[A-Za-z0-9]{2,}", skill))
    raw_terms.extend(re.findall(r"[A-Za-z0-9]{3,}", str(job["title"])))
    deduped = list(dict.fromkeys(t.lower() for t in raw_terms))[:24]
    return " | ".join(deduped) if deduped else "engineer"


def _fetch_job_ranking(job_id: int, custom_query: Optional[str] = None) -> Dict[str, Any]:
    with get_conn() as conn:
        job = conn.execute(
            """
            SELECT id, slug, title, department, location, min_years, description,
                   must_have_skills, nice_to_have_skills, created_at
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

    ranked: List[Dict[str, Any]] = []
    for row in rows:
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
        )
        ranked.append(
            {
                "id": row["id"],
                "job_id": row["job_id"],
                "full_name": row["full_name"],
                "email": row["email"],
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
        )

    # Sort primarily by composite_score when matching JD, or hybrid_rrf_score when running custom search query
    if q_clean:
        ranked.sort(
            key=lambda item: (item["retrieval"]["rrf_raw"], item["retrieval"]["cosine_similarity"], item["composite_score"]),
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
        "job": {
            "id": job["id"],
            "slug": job["slug"],
            "title": job["title"],
            "department": job["department"],
            "location": job["location"],
            "min_years": float(job["min_years"]),
            "description": job["description"],
            "must_have_skills": job["must_have_skills"],
            "nice_to_have_skills": job["nice_to_have_skills"],
            "created_at": job["created_at"].isoformat(),
        },
        "search_mode": search_mode,
        "query": q_clean or None,
        "rrf_k": settings.RRF_K,
        "candidates": ranked,
    }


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
        database="connected",
        pgvector=bool(pgv["ok"]) if pgv else False,
        embedding_dim=settings.EMBEDDING_DIM,
        rrf_k=settings.RRF_K,
        jobs_count=int(jobs_cnt["cnt"]),
        candidates_count=int(cand_cnt["cnt"]),
    )


@app.get("/v1/taxonomy")
def get_taxonomy() -> Dict[str, Any]:
    items = list_taxonomy_catalog()
    return {"count": len(items), "skills": items}


@app.get("/v1/jobs")
def list_jobs() -> Dict[str, Any]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT
                j.id, j.slug, j.title, j.department, j.location, j.min_years,
                j.description, j.must_have_skills, j.nice_to_have_skills, j.created_at,
                COUNT(c.id)::int AS candidate_count
            FROM jobs j
            LEFT JOIN candidates c ON c.job_id = j.id
            GROUP BY j.id
            ORDER BY j.id ASC
            """
        ).fetchall()

    return {
        "jobs": [
            {
                "id": r["id"],
                "slug": r["slug"],
                "title": r["title"],
                "department": r["department"],
                "location": r["location"],
                "min_years": float(r["min_years"]),
                "description": r["description"],
                "must_have_skills": r["must_have_skills"],
                "nice_to_have_skills": r["nice_to_have_skills"],
                "candidate_count": int(r["candidate_count"]),
                "created_at": r["created_at"].isoformat(),
            }
            for r in rows
        ]
    }


@app.post("/v1/jobs", status_code=201)
def create_job(payload: JobCreateRequest) -> Dict[str, Any]:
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
            INSERT INTO jobs (slug, title, department, location, min_years, description, must_have_skills, nice_to_have_skills, embedding)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::vector)
            RETURNING id, slug, title, department, location, min_years, description, must_have_skills, nice_to_have_skills, created_at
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
                to_pgvector_literal(job_vec),
            ),
        ).fetchone()

    return {
        "job": {
            "id": row["id"],
            "slug": row["slug"],
            "title": row["title"],
            "department": row["department"],
            "location": row["location"],
            "min_years": float(row["min_years"]),
            "description": row["description"],
            "must_have_skills": row["must_have_skills"],
            "nice_to_have_skills": row["nice_to_have_skills"],
            "candidate_count": 0,
            "created_at": row["created_at"].isoformat(),
        }
    }


@app.get("/v1/jobs/{job_id}/ranking")
def get_job_ranking(
    job_id: int,
    q: Optional[str] = Query(default=None, description="Optional live hybrid FTS + pgvector search query"),
) -> Dict[str, Any]:
    return _fetch_job_ranking(job_id, custom_query=q)


def _insert_candidate_record(
    *,
    job_id: int,
    resume_text: str,
    full_name: Optional[str],
    email: Optional[str],
    source_filename: str,
) -> Dict[str, Any]:
    inferred_name, inferred_email = extract_contact_header(resume_text)
    final_name = (full_name or "").strip() or inferred_name
    final_email = (email or "").strip() or inferred_email

    skills, evidence = extract_skills_with_evidence(resume_text)
    years = estimate_years_experience(resume_text)
    cand_vec = embed_text(resume_text, explicit_skills=skills)

    with get_conn() as conn:
        job = conn.execute("SELECT id FROM jobs WHERE id = %s", (job_id,)).fetchone()
        if not job:
            raise HTTPException(status_code=404, detail=f"Job {job_id} not found")

        row = conn.execute(
            """
            INSERT INTO candidates (
                job_id, full_name, email, source_filename, resume_text,
                years_experience, extracted_skills, evidence_json, embedding
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::vector)
            RETURNING id, job_id, full_name, email, source_filename, years_experience, extracted_skills, evidence_json, created_at
            """,
            (
                job_id,
                final_name,
                final_email,
                source_filename,
                resume_text,
                years,
                skills,
                json.dumps(evidence),
                to_pgvector_literal(cand_vec),
            ),
        ).fetchone()

    ranking = _fetch_job_ranking(job_id)
    ranked_entry = next((c for c in ranking["candidates"] if c["id"] == row["id"]), None)
    return {
        "candidate": {
            "id": row["id"],
            "job_id": row["job_id"],
            "full_name": row["full_name"],
            "email": row["email"],
            "source_filename": row["source_filename"],
            "years_experience": float(row["years_experience"]),
            "extracted_skills": row["extracted_skills"],
            "evidence_map": row["evidence_json"],
            "created_at": row["created_at"].isoformat(),
            "ranking": ranked_entry,
        }
    }


@app.post("/v1/jobs/{job_id}/candidates", status_code=201)
def create_candidate_from_text(job_id: int, payload: CandidateTextCreateRequest) -> Dict[str, Any]:
    return _insert_candidate_record(
        job_id=job_id,
        resume_text=payload.resume_text,
        full_name=payload.full_name,
        email=payload.email,
        source_filename=payload.source_filename,
    )


@app.post("/v1/jobs/{job_id}/candidates/upload", status_code=201)
async def upload_candidate_file(
    job_id: int,
    file: UploadFile = File(...),
    full_name: Optional[str] = Form(default=None),
    email: Optional[str] = Form(default=None),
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
    )


@app.get("/v1/candidates/{candidate_id}")
def get_candidate_detail(candidate_id: int) -> Dict[str, Any]:
    with get_conn() as conn:
        cand = conn.execute(
            """
            SELECT id, job_id, full_name, email, source_filename, resume_text,
                   years_experience, extracted_skills, evidence_json, created_at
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

    ranking = _fetch_job_ranking(int(cand["job_id"]))
    ranked_entry = next((c for c in ranking["candidates"] if c["id"] == candidate_id), None)

    return {
        "candidate": {
            "id": cand["id"],
            "job_id": cand["job_id"],
            "full_name": cand["full_name"],
            "email": cand["email"],
            "source_filename": cand["source_filename"],
            "resume_text": cand["resume_text"],
            "years_experience": float(cand["years_experience"]),
            "extracted_skills": cand["extracted_skills"] or [],
            "evidence_map": cand["evidence_json"] or {},
            "created_at": cand["created_at"].isoformat(),
            "ranking": ranked_entry,
        },
        "job": ranking["job"],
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


@app.post("/v1/candidates/{candidate_id}/interview/start", status_code=201)
def start_interview(candidate_id: int) -> Dict[str, Any]:
    detail = get_candidate_detail(candidate_id)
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
def submit_interview(interview_id: int, payload: InterviewSubmitRequest) -> Dict[str, Any]:
    with get_conn() as conn:
        iv = conn.execute(
            """
            SELECT id, candidate_id, job_id, status, questions_json
            FROM interviews
            WHERE id = %s
            """,
            (interview_id,),
        ).fetchone()
        if not iv:
            raise HTTPException(status_code=404, detail=f"Interview {interview_id} not found")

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
def get_interview(interview_id: int) -> Dict[str, Any]:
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
