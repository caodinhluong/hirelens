from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import re
from typing import Dict, List, Tuple


@dataclass(frozen=True)
class SkillDefinition:
    canonical: str
    category: str
    aliases: Tuple[str, ...]


# 56 canonical engineering skills with unambiguous aliases
SKILL_TAXONOMY: Tuple[SkillDefinition, ...] = (
    # Backend & Languages
    SkillDefinition("Go", "Backend", ("golang", "go lang", "go 1.", "gin", "chi", "fiber", "goroutine", "goroutines")),
    SkillDefinition("Python", "Backend", ("python", "python3", "py3", "pydantic", "asyncio")),
    SkillDefinition("FastAPI", "Backend", ("fastapi", "fast api")),
    SkillDefinition("Django", "Backend", ("django", "drf", "django rest")),
    SkillDefinition("TypeScript", "Backend", ("typescript", "ts-node", "tsx")),
    SkillDefinition("JavaScript", "Backend", ("javascript", "es2022", "es6", "ecmascript")),
    SkillDefinition("Node.js", "Backend", ("node.js", "nodejs", "express.js", "expressjs", "fastify", "hono")),
    SkillDefinition("NestJS", "Backend", ("nestjs", "nest.js")),
    SkillDefinition("Java", "Backend", ("java 21", "java 17", "java 11", "jdk", "jvm")),
    SkillDefinition("Spring Boot", "Backend", ("spring boot", "springboot", "spring security", "spring data")),
    SkillDefinition("Rust", "Backend", ("rust", "rustlang", "tokio", "axum", "actix", "cargo")),
    SkillDefinition("C#/.NET", "Backend", ("c#", "dotnet", ".net 8", ".net 9", "asp.net", "entity framework")),
    SkillDefinition("GraphQL", "Backend", ("graphql", "apollo server", "hasura", "gqlgen")),
    SkillDefinition("gRPC", "Backend", ("grpc", "protobuf", "protocol buffers")),
    SkillDefinition("REST API", "Backend", ("rest api", "restful", "openapi", "swagger")),
    # Frontend & Mobile
    SkillDefinition("React", "Frontend", ("react", "react.js", "reactjs", "react 18", "react 19", "react hooks")),
    SkillDefinition("Next.js", "Frontend", ("next.js", "nextjs", "app router", "rsc")),
    SkillDefinition("Vue.js", "Frontend", ("vue", "vue.js", "vuejs", "vue 3", "pinia", "nuxt")),
    SkillDefinition("SvelteKit", "Frontend", ("svelte", "sveltekit")),
    SkillDefinition("Tailwind CSS", "Frontend", ("tailwind", "tailwindcss")),
    SkillDefinition("HTML/CSS", "Frontend", ("html5", "css3", "flexbox", "css grid")),
    SkillDefinition("Flutter", "Mobile", ("flutter", "dart")),
    SkillDefinition("React Native", "Mobile", ("react native", "expo")),
    # Databases & Storage
    SkillDefinition("PostgreSQL", "Database", ("postgresql", "postgres", "psql", "pgbouncer", "pl/pgsql", "postgis")),
    SkillDefinition("pgvector", "Database", ("pgvector", "hnsw", "ivfflat", "vector search")),
    SkillDefinition("MySQL", "Database", ("mysql", "mariadb", "innodb")),
    SkillDefinition("MongoDB", "Database", ("mongodb", "mongo", "mongoose")),
    SkillDefinition("Redis", "Database", ("redis", "redisson", "redis cluster", "redis streams", "bullmq")),
    SkillDefinition("Elasticsearch", "Database", ("elasticsearch", "opensearch", "elastic stack")),
    SkillDefinition("ClickHouse", "Database", ("clickhouse",)),
    SkillDefinition("TimescaleDB", "Database", ("timescaledb", "timescale")),
    SkillDefinition("SQL Optimization", "Database", ("explain analyze", "query tuning", "b-tree", "indexing", "partitioning")),
    # Messaging & Architecture
    SkillDefinition("Kafka", "Architecture", ("kafka", "redpanda", "kafka streams", "debezium")),
    SkillDefinition("NATS", "Architecture", ("nats", "jetstream")),
    SkillDefinition("RabbitMQ", "Architecture", ("rabbitmq", "amqp")),
    SkillDefinition("Microservices", "Architecture", ("microservices", "microservice", "distributed systems", "service mesh")),
    SkillDefinition("Event-Driven", "Architecture", ("event-driven", "event sourcing", "cqrs", "saga pattern", "outbox pattern")),
    SkillDefinition("System Design", "Architecture", ("system design", "high availability", "sharding", "load balancing", "rate limiting")),
    # Cloud & DevOps
    SkillDefinition("Docker", "Infra", ("docker", "dockerfile", "docker compose", "containerization")),
    SkillDefinition("Kubernetes", "Infra", ("kubernetes", "k8s", "helm", "eks", "gke", "aks", "istio", "argocd")),
    SkillDefinition("Terraform", "Infra", ("terraform", "iac", "opentofu", "pulumi")),
    SkillDefinition("AWS", "Infra", ("aws", "amazon web services", "ec2", "ecs", "s3", "rds", "lambda", "sqs", "sns")),
    SkillDefinition("GCP", "Infra", ("gcp", "google cloud", "cloud run", "bigquery", "pub/sub")),
    SkillDefinition("CI/CD", "Infra", ("ci/cd", "github actions", "gitlab ci", "jenkins", "circleci")),
    SkillDefinition("Linux", "Infra", ("linux", "ubuntu", "systemd", "bash", "nginx")),
    SkillDefinition("Prometheus", "Infra", ("prometheus", "grafana", "opentelemetry", "otel", "datadog", "observability")),
    # Data & AI
    SkillDefinition("LLM/RAG", "AI/Data", ("llm", "rag", "retrieval-augmented", "embeddings", "langchain", "llamaindex", "prompt engineering", "openai api", "gemini api", "fine-tuning")),
    SkillDefinition("PyTorch", "AI/Data", ("pytorch", "torch", "transformers", "hugging face")),
    SkillDefinition("Scikit-Learn", "AI/Data", ("scikit-learn", "sklearn", "xgboost", "lightgbm")),
    SkillDefinition("Data Pipelines", "AI/Data", ("airflow", "dbt", "spark", "polars", "duckdb", "etl")),
    # Quality & Security
    SkillDefinition("Automated Testing", "Quality", ("pytest", "playwright", "vitest", "jest", "junit", "integration tests", "e2e testing")),
    SkillDefinition("Security/Auth", "Quality", ("oauth2", "oidc", "jwt", "rbac", "hmac", "owasp", "zero trust")),
)

CANONICAL_LOOKUP: Dict[str, SkillDefinition] = {
    s.canonical.lower(): s for s in SKILL_TAXONOMY
}

ALIAS_TO_CANONICAL: Dict[str, str] = {}
for _skill in SKILL_TAXONOMY:
    ALIAS_TO_CANONICAL[_skill.canonical.lower()] = _skill.canonical
    for _alias in _skill.aliases:
        ALIAS_TO_CANONICAL[_alias.lower()] = _skill.canonical


def _compile_pattern(term: str) -> re.Pattern[str]:
    escaped = re.escape(term)
    # Use custom boundary rules so tokens with symbols (C#, .NET, Node.js) match cleanly
    prefix = r"(?<![A-Za-z0-9_])"
    suffix = r"(?![A-Za-z0-9_])"
    return re.compile(f"{prefix}{escaped}{suffix}", re.IGNORECASE)


# Special strict pattern for bare "Go" so we don't match the English verb "go"
_GO_STRICT_RE = re.compile(
    r"(?<![A-Za-z0-9_])(?:Go(?:\s*\(\s*Golang\s*\))?|Go\s+1\.\d+|in\s+Go|using\s+Go|with\s+Go|Go\s+services?|Go\s+backend|Go/Rust|Go,|Go\s*/\s*)(?![A-Za-z0-9_])"
)

SKILL_PATTERNS: Dict[str, List[re.Pattern[str]]] = {}
for _skill in SKILL_TAXONOMY:
    pats: List[re.Pattern[str]] = []
    if _skill.canonical == "Go":
        pats.append(_GO_STRICT_RE)
    else:
        pats.append(_compile_pattern(_skill.canonical))
    for _alias in _skill.aliases:
        pats.append(_compile_pattern(_alias))
    SKILL_PATTERNS[_skill.canonical] = pats


def normalize_skill(raw: str) -> str:
    cleaned = raw.strip()
    if not cleaned:
        return ""
    lowered = cleaned.lower()
    if lowered in ALIAS_TO_CANONICAL:
        return ALIAS_TO_CANONICAL[lowered]
    for canonical, pats in SKILL_PATTERNS.items():
        if any(p.search(cleaned) for p in pats):
            return canonical
    return cleaned


def normalize_skill_list(skills: List[str]) -> List[str]:
    seen: Dict[str, str] = {}
    for raw in skills:
        norm = normalize_skill(raw)
        if norm and norm.lower() not in seen:
            seen[norm.lower()] = norm
    return list(seen.values())


def split_evidence_segments(text: str) -> List[Tuple[str, int, int]]:
    """Split resume text into clean bullet/sentence segments with character spans."""
    segments: List[Tuple[str, int, int]] = []
    cursor = 0
    for line in text.splitlines(keepends=True):
        stripped = line.strip()
        if not stripped:
            cursor += len(line)
            continue
        # Remove leading bullet glyphs while tracking original offset
        bullet_match = re.match(r"^\s*[-*•▪◦‣–—]+\s*", line)
        inner_start = cursor + (bullet_match.end() if bullet_match else len(line) - len(line.lstrip()))
        clean_line = line[inner_start - cursor :].strip()
        if len(clean_line) <= 220:
            segments.append((clean_line, inner_start, inner_start + len(clean_line)))
        else:
            # Split long paragraphs on sentence boundaries
            for m in re.finditer(r"[^.!?\n]+[.!?]?", clean_line):
                piece = m.group(0).strip()
                if len(piece) >= 12:
                    s_off = inner_start + m.start()
                    segments.append((piece, s_off, s_off + len(piece)))
        cursor += len(line)
    return segments


def extract_skills_with_evidence(text: str) -> Tuple[List[str], Dict[str, List[Dict[str, object]]]]:
    """
    Extract canonical IT skills and up to 2 verbatim supporting quotes per skill.
    Each quote carries exact char offsets and matched term so the UI can highlight verbatim text.
    """
    segments = split_evidence_segments(text)
    evidence_map: Dict[str, List[Dict[str, object]]] = {}

    for canonical, patterns in SKILL_PATTERNS.items():
        quotes: List[Dict[str, object]] = []
        seen_quotes: set[str] = set()
        for seg_text, seg_start, seg_end in segments:
            matched_term = None
            for pat in patterns:
                m = pat.search(seg_text)
                if m:
                    matched_term = m.group(0)
                    break
            if matched_term:
                key = seg_text.lower()
                if key not in seen_quotes:
                    seen_quotes.add(key)
                    quotes.append(
                        {
                            "quote": seg_text[:240],
                            "matched_term": matched_term,
                            "start": seg_start,
                            "end": seg_end,
                        }
                    )
                if len(quotes) >= 2:
                    break
        if quotes:
            evidence_map[canonical] = quotes

    ordered_skills = sorted(evidence_map.keys())
    return ordered_skills, evidence_map


_EXPLICIT_YEARS_RE = re.compile(
    r"(\d{1,2})(?:\+)?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:experience|exp|in\s+software|building|engineering|developing)?",
    re.IGNORECASE,
)

_DATE_RANGE_RE = re.compile(
    r"(?:(\d{1,2})\s*/\s*)?(20\d{2}|199\d)\s*(?:-|–|—|to)\s*(?:(present|current|now)|(?:(\d{1,2})\s*/\s*)?(20\d{2}|199\d))",
    re.IGNORECASE,
)


def estimate_years_experience(text: str, reference_year: int | None = None) -> float:
    """
    Estimate experience years by merging overlapping timeline intervals (preventing double-counting
    concurrent roles) and cross-checking explicit 'X+ years' claims.
    """
    now_utc = datetime.now(timezone.utc)
    now_year = reference_year or now_utc.year
    now_month = 12 if reference_year else now_utc.month
    intervals: List[Tuple[int, int]] = []

    for m in _DATE_RANGE_RE.finditer(text):
        start_m = int(m.group(1)) if m.group(1) and 1 <= int(m.group(1)) <= 12 else 1
        start_y = int(m.group(2))
        if m.group(3):  # Present / Current
            end_y, end_m = now_year, now_month
        else:
            end_m = int(m.group(4)) if m.group(4) and 1 <= int(m.group(4)) <= 12 else 12
            end_y = int(m.group(5))

        # Ignore likely university degree ranges if clearly tagged as B.S./Bachelor/University on same line
        line_start = text.rfind("\n", 0, m.start()) + 1
        line_end = text.find("\n", m.end())
        line_ctx = text[line_start : (len(text) if line_end == -1 else line_end)].lower()
        if any(edu in line_ctx for edu in ("university", "bachelor", "b.s.", "b.sc", "master", "m.s.", "gpa", "college", "degree")):
            continue

        start_idx = start_y * 12 + (start_m - 1)
        end_idx = min(end_y, now_year) * 12 + (end_m - 1)
        if end_idx >= start_idx and (end_idx - start_idx) <= 360:
            intervals.append((start_idx, end_idx + 1))

    merged_months = 0
    if intervals:
        intervals.sort()
        cur_s, cur_e = intervals[0]
        for s, e in intervals[1:]:
            if s <= cur_e:
                cur_e = max(cur_e, e)
            else:
                merged_months += cur_e - cur_s
                cur_s, cur_e = s, e
        merged_months += cur_e - cur_s

    timeline_years = round(merged_months / 12.0, 1)

    explicit_candidates = [
        int(m.group(1)) for m in _EXPLICIT_YEARS_RE.finditer(text) if 0 < int(m.group(1)) <= 30
    ]
    explicit_years = float(max(explicit_candidates)) if explicit_candidates else 0.0

    if timeline_years > 0 and explicit_years > 0:
        # Prefer timeline if close, avoid extreme inflation
        return round(min(max(timeline_years, explicit_years), timeline_years + 2.0), 1)
    return round(max(timeline_years, explicit_years), 1)


_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def extract_contact_header(text: str, fallback_name: str = "Unnamed Candidate") -> Tuple[str, str]:
    email_match = _EMAIL_RE.search(text)
    email = email_match.group(0).lower() if email_match else "candidate@hirelens.local"

    for line in text.splitlines():
        clean = line.strip()
        if not clean or "@" in clean or len(clean) > 60:
            continue
        if any(clean.lower().startswith(h) for h in ("summary", "experience", "education", "skills", "resume", "curriculum")):
            continue
        words = clean.split()
        if 2 <= len(words) <= 5 and all(re.match(r"^[A-Za-zÀ-ỹ'.-]+$", w) for w in words):
            return clean, email
    return fallback_name, email


def list_taxonomy_catalog() -> List[Dict[str, object]]:
    return [
        {
            "canonical": s.canonical,
            "category": s.category,
            "aliases": list(s.aliases),
        }
        for s in SKILL_TAXONOMY
    ]
