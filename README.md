# HireLens — Explainable AI Resume Screening & Rubric Interview ATS

**HireLens** is an explainable, zero-hallucination Applicant Tracking & Technical Screening Engine built with **Python 3.12 (FastAPI)**, **PostgreSQL 16 + `pgvector` (HNSW + Full-Text Search GIN)**, and **Next.js 15 App Router**.

Instead of opaque black-box LLM scores ("87% match — trust me"), HireLens combines **PostgreSQL Full-Text Search (`ts_rank_cd`)** with **`pgvector` HNSW cosine retrieval** via **Reciprocal Rank Fusion (`RRF`, $k=60$)**, extracts **verbatim CV evidence quotes with exact character offsets**, detects **missing must-have skill gaps**, and runs a **4-dimension anti-fluff technical rubric interview**.

---

## Core Engineering Highlights (Beyond CRUD)

1. **PostgreSQL Hybrid Retrieval (`FTS` + `pgvector` HNSW + Reciprocal Rank Fusion)**
   - Every resume is stored with a generated `tsvector` (`GIN` index) and a normalized 384-dimensional semantic vector (`vector(384)`, `HNSW` cosine index).
   - Rankings execute inside a single PostgreSQL CTE combining exact lexical ranking (`ts_rank_cd`) and vector proximity (`<=>`) via Reciprocal Rank Fusion:
     $$\text{RRF}(d) = \frac{1}{60 + \text{rank}_{\text{FTS}}(d)} + \frac{1}{60 + \text{rank}_{\text{vec}}(d)}$$
   - Works both for automatic **Job Description → Candidate ranking** and **live ad-hoc hybrid search** (e.g., `"gRPC p99 latency"` or `"pgvector RAG"`).

2. **50+ IT Skill Taxonomy & Verbatim CV Offset Citations**
   - Normalizes aliases (`k8s` → `Kubernetes`, `postgres` → `PostgreSQL`, `golang` → `Go`, `rag` → `LLM/RAG`) while preventing false positives (e.g., English verb `"go"` does not trigger `Go`).
   - Captures verbatim supporting quotes with exact `[start, end]` character offsets so recruiters can spotlight exact proof lines directly inside the candidate's source resume.
   - **Overlapping Timeline Merger**: Computes verified experience years by merging overlapping employment date ranges (preventing double-counting concurrent roles and automatically filtering out university degree timelines).

3. **Gap-Targeted Rubric Interview & Anti-Fluff Detector**
   - Automatically generates 4 tailored screening questions per `(Job, Candidate)`:
     - `CORE_DEEP_DIVE` (30%): Anchored directly to the candidate's own verbatim CV claim.
     - `SYSTEM_TRADEOFF` (25%): High-load scaling & consistency trade-offs on their core stack.
     - `SKILL_GAP_PROBE` (25%): Directly probes the candidate's **missing must-have skills** from the JD.
     - `INCIDENT_DEBUGGING` (20%): 2 AM low-CPU / high-p99 production diagnostic scenario.
   - **4-Dimension Rubric Grader** (`Technical Specificity`, `Quantified Metrics`, `Trade-off Reasoning`, `Structure & Clarity`) with an **Anti-Fluff Buzzword Penalty** that flags empty filler (`"passionate team player"`, `"cutting-edge synergy"`, `"give 110%"`) and issues calibrated `STRONG_HIRE` / `HIRE` / `MAYBE` / `NO_HIRE` decisions.

4. **100% Offline-First Deterministic Engine + Real PDF Ingestion**
   - Parses real `.pdf` and `.txt` resumes server-side via `pypdf` (`POST /v1/jobs/{id}/candidates/upload`).
   - Runs completely offline out of the box with zero external API keys required (deterministic taxonomy + signed n-gram 384d embeddings), with optional `GEMINI_API_KEY` / `OPENAI_API_KEY` hooks ready in `.env`.

---

## Architecture Overview

```mermaid
flowchart LR
    U[Recruiter / Next.js 15 UI] -->|PDF / Text CV| API[FastAPI Screening Engine]
    API --> PARSER[pypdf Parser + Contact Extractor]
    PARSER --> TAX[50+ Skill Taxonomy + Verbatim Offsets + Interval Years]
    TAX --> EMB[384d L2-Normalized Semantic Embedder]
    EMB --> PG[(PostgreSQL 16 + pgvector)]
    PG -->|GIN tsvector + HNSW vector_cosine_ops| RRF[SQL CTE Hybrid RRF k=60]
    RRF --> U
    U -->|Start / Submit Interview| IV[Gap-Targeted Generator + Anti-Fluff Rubric Grader]
    IV --> PG
```

See [docs/architecture.md](docs/architecture.md) for detailed design decisions, scoring formulas, and schema specifications.

---

## Tech Stack

| Layer | Technology |
| :--- | :--- |
| **Backend API** | Python 3.12, FastAPI, Pydantic v2, `psycopg` 3, `pypdf` |
| **Database & Search** | PostgreSQL 16 + `pgvector` (`HNSW` cosine index + `GIN` generated `tsvector`) |
| **Frontend UI** | Next.js 15 App Router, React 19, TypeScript, Tailwind CSS v4, Lucide |
| **Testing & CI** | Pytest (unit + PDF byte parsing), TypeScript `tsc`, GitHub Actions |
| **Infrastructure** | Docker Compose (`postgres:5438`, `api:8083`, `web:3002`) |

---

## Quickstart (One Command)

```bash
cp .env.example .env
docker compose up --build
```

Services start automatically with **2 realistic Engineering JDs and 7 diverse candidates** auto-seeded:
- **Hiring Intelligence Console**: http://localhost:3002
- **FastAPI Interactive OpenAPI Docs**: http://localhost:8083/docs
- **Health & Telemetry**: http://localhost:8083/health

---

## Key API Endpoints

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/health` | DB connectivity, `pgvector` extension check, vector dim & counts |
| `GET` | `/v1/taxonomy` | Inspect canonical IT skill catalog & alias rules |
| `GET / POST` | `/v1/jobs` | List or create Job Requisitions (auto-embeds JD vector) |
| `GET` | `/v1/jobs/{id}/ranking?q=` | Hybrid PostgreSQL FTS + `pgvector` HNSW RRF candidate ranking |
| `POST` | `/v1/jobs/{id}/candidates` | Ingest candidate from raw text JSON |
| `POST` | `/v1/jobs/{id}/candidates/upload` | Ingest candidate from multipart `.pdf` / `.txt` file |
| `GET` | `/v1/candidates/{id}` | Full candidate profile, verbatim offset evidence map & interviews |
| `POST` | `/v1/candidates/{id}/interview/start` | Generate 4 CV-grounded & gap-targeted screening questions |
| `POST` | `/v1/interviews/{id}/submit` | Grade answers via 4-dim rubric + anti-fluff penalty engine |

---

## Running Tests Locally

```bash
# Backend unit tests (taxonomy, offsets, overlapping timeline, RRF, rubric anti-fluff, PDF parsing)
cd apps/api
pytest -v

# Frontend typecheck & production build
cd apps/web
npm install
npm run typecheck
npm run build
```

---

## License

MIT
