# HireLens v2.0

**Explainable AI Resume Screening & Rubric Interview ATS — Python 3.12 (FastAPI + Psycopg 3) + PostgreSQL 16 (`pgvector` HNSW + FTS Reciprocal Rank Fusion) + Blind PII Redaction + Golden-Set AI Eval Harness + Next.js 15.**

HireLens replaces black-box resume scoring with fully auditable hybrid search and structured evaluation: every ranking score exposes its PostgreSQL Full-Text Search (`GIN tsvector`) and `pgvector` HNSW cosine ranks fused via Reciprocal Rank Fusion (`k = 60`), every extracted skill links to character-exact verbatim CV quotes (preserved even in **Blind Screening Mode**), every hiring stage follows a row-locked ATS FSM, and every screening interview grades answers on a 4-dimension anti-fluff rubric backed by a reproducible IR & rubric evaluation harness.

---

## Key Engineering Highlights (v2.0)

- **Hybrid Retrieval & Custom Weight Engine (`apps/api/app/engine/hybrid.py`):**
  - Deterministic 384-dim unit-normalized embeddings combining a 56-skill canonical IT taxonomy subspace, domain cluster anchors, and signed unigram/bigram hashing stored in PostgreSQL `pgvector` with an `HNSW (vector_cosine_ops)` index.
  - Single-query PostgreSQL CTE fusing `ts_rank_cd` (FTS) and `<=>` cosine distance via Reciprocal Rank Fusion (`k = 60`), with customizable per-job scoring weights (`must_have + hybrid_rrf + experience + nice_to_have = 100%`).
- **Blind Screening PII Redaction (`apps/api/app/engine/redaction.py`):**
  - Scrubs candidate names, emails, phone numbers, social URLs, cities, and university names behind deterministic `Candidate #<sha256[:6]>` aliases when `?blind=true` is enabled, recomputing verbatim `<mark>` citation offsets against the scrubbed text so highlights remain 100% character-exact.
- **ATS Stage FSM, SHA-256 Deduplication & Row-Locked Interview Grading (`pipeline.py`, `main.py`):**
  - Enforces legal hiring lifecycle transitions (`NEW → SCREENING → INTERVIEW → OFFER → HIRED / REJECTED`) via `SELECT ... FOR UPDATE` (`HIRING_MANAGER` required for `OFFER`/`HIRED`) with immutable `stage_history`.
  - Prevents duplicate resume ingestion via `UNIQUE (job_id, resume_sha256)` (`409 Conflict`) and prevents concurrent interview double-submissions via `FOR UPDATE` row locks (`409 Conflict`).
- **Golden-Set Retrieval & Anti-Fluff Eval Harness (`apps/api/app/engine/eval_harness.py`):**
  - Benchmarks FTS-only vs Dense Vector vs Hybrid RRF (`MRR = 1.000`, `Recall@3 = 100%`, `NDCG@3 = 1.000`) and verifies anti-fluff rubric separation (`+87.1 pts` delta between concrete engineering answers and buzzword fluff), storing persisted audit runs in `eval_runs`.
- **Pure-Python Auth, 3-Tier Hiring RBAC & Live SSE (`auth.py`, `events.py`):**
  - Salted PBKDF2-HMAC-SHA256 + HS256 JWT enforcing `INTERVIEWER` < `RECRUITER` < `HIRING_MANAGER`, Planner/Manager Governance Audit Trail, RFC 4180 Shortlist CSV exports (standard & blind, with formula-injection guard), and thread-safe FastAPI SSE (`GET /v1/events/stream`).

---

## Architecture

```mermaid
flowchart LR
    Web["Next.js 15 + React 19 Workbench<br/>(AuthGate · Blind Mode · Compare · Eval · LIVE SSE)"] -->|"REST + Bearer JWT"| API["Python 3.12 + FastAPI<br/>(Hybrid RRF · Redaction · FSM · Eval · SSE)"]
    Web <-->|"EventSource SSE"| API
    API -->|"pgvector HNSW + GIN tsvector<br/>FOR UPDATE & SHA-256 Unique Index"| PG[("PostgreSQL 16 + pgvector")]
```

- [docs/architecture.md](docs/architecture.md)
- [docs/adr/001-pgvector-hybrid-rrf-and-eval-harness.md](docs/adr/001-pgvector-hybrid-rrf-and-eval-harness.md)
- [docs/adr/002-blind-screening-pii-redaction-and-stage-fsm.md](docs/adr/002-blind-screening-pii-redaction-and-stage-fsm.md)

---

## Quickstart & Demo Accounts

```bash
cp .env.example .env
docker compose up -d --build
```

- **Hiring Workbench (Web):** http://localhost:3002
- **FastAPI Docs & Health:** http://localhost:8083/docs · http://localhost:8083/health

Auto-seeds 2 realistic requisitions (**Senior Go/K8s Platform Engineer** & **Staff AI/Full-Stack Engineer**) with 7 pgvector-indexed candidates:

| Role | Email | Password | Capabilities |
|---|---|---|---|
| `HIRING_MANAGER` | `manager@hirelens.dev` | `Manager@2026` | Full ATS, Offer/Hire transitions, Scoring Weight Tuner, AI Eval Harness, Audit Log |
| `RECRUITER` | `recruiter@hirelens.dev` | `Recruiter@2026` | Create Jobs, Upload/Batch CVs, Advance Screening/Interview, Shortlist CSV |
| `INTERVIEWER` | `interviewer@hirelens.dev` | `Interviewer@2026` | Blind Screening, Verbatim CV Evidence, Side-by-Side Compare, Rubric Interview Grading |

---

## 5-Layer Verified Test Suite

| Layer | Suite & Tooling | Verified Result |
|---|---|---|
| **Layer 1: Unit & Coverage** | `pytest tests/test_engine.py --cov=app.engine --cov=app.auth --cov-fail-under=90` | **15/15 passed** (`0.64s`) · **90.57% combined coverage** (`app/engine`: **94%**) |
| **Layer 2: Frontend Component** | Vitest + React Testing Library + `happy-dom` + `next build` | **4 files / 6 tests passed** (`1.83s`) · Clean Next.js 15 build (`124 kB` First Load JS) |
| **Layer 3: Real `pgvector:pg16` Integration** | `pytest tests/test_integration.py` | **4/4 passed** (`4.40s`) — 3-tier RBAC, PDF upload + SHA-256 `409`, Batch ingest, Blind PII redaction, Stage FSM, Compare, Interview `409` lock, Eval Harness, Blind CSV, live Uvicorn SSE |
| **Layer 4: Concurrency Race & Stress** | `pytest tests/test_stress.py` | **2/2 passed** (`2.20s`) — 12-way duplicate CV upload storm (exact `1` `201`, `11` `409`, `0` 500s) + 10-way interview grading race (exact `1` `200`, `9` `409`, `0` 500s) |
| **Layer 5: Real Browser Full-Stack E2E** | Playwright Chromium (`apps/web/tests/hirelens.e2e.ts`) vs live `pgvector:pg16` + Uvicorn + Next.js 15 | **3/3 journeys passed** (`6.8s`) — Interviewer RBAC -> Manager LIVE SSE, Upload CV -> Blind Redaction -> Stage FSM -> `STRONG HIRE` Rubric, Weight Tuning -> Side-by-Side Compare -> Eval Harness & Audit Trail |

Run locally via `Makefile`:

```bash
make up
make test-all
make down
```

---

## Tech Stack

| Layer | Technology |
|---|---|
| Backend & AI Engines | Python 3.12, FastAPI, Psycopg 3, pypdf, PBKDF2/HS256 JWT, AsyncIO SSE |
| Database & Search | PostgreSQL 16, `pgvector` (384d HNSW cosine), GIN `tsvector`, Reciprocal Rank Fusion |
| Frontend & Testing | Next.js 15, React 19, TypeScript, Tailwind CSS v4, Pytest + Coverage, Vitest, Playwright Chromium |
