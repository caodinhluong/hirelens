from __future__ import annotations

import re
from typing import Dict, List, Sequence

# Concrete technical mechanisms that demonstrate real production depth
_TECH_MECHANISMS = {
    "index", "indexes", "btree", "b-tree", "gin", "gist", "hnsw", "ivfflat",
    "explain", "analyze", "lock", "deadlock", "pessimistic", "optimistic",
    "mvcc", "wal", "vacuum", "partition", "partitioning", "sharding", "replica",
    "connection pool", "pgbouncer", "idempotent", "idempotency", "outbox",
    "backoff", "retry", "circuit breaker", "rate limit", "backpressure",
    "p95", "p99", "latency", "throughput", "memory leak", "oom", "gc",
    "goroutine", "channel", "mutex", "context", "timeout", "cancellation",
    "kafka", "consumer group", "offset", "dlq", "dead letter", "redis",
    "lua", "pipeline", "ttl", "eviction", "cache stampede", "singleflight",
    "kubernetes", "pod", "hpa", "liveness", "readiness", "probe", "ingress",
    "helm", "rollback", "canary", "blue-green", "prometheus", "grafana",
    "opentelemetry", "trace", "span", "slo", "sli", "alert",
    "embedding", "cosine", "rerank", "rrf", "chunking", "hallucination",
    "eval", "precision", "recall", "token", "streaming", "sse", "websocket",
    "jwt", "oauth", "rbac", "hmac", "csrf", "xss", "sql injection", "rls",
    "hydration", "suspense", "memo", "bundle", "tree-shaking", "ssr", "rsc",
    "docker", "multi-stage", "alpine", "migration", "zero-downtime", "schema",
    "fastapi", "pydantic", "uvicorn", "async", "event loop", "worker",
}

_TRADEOFF_MARKERS = (
    "because", "trade-off", "tradeoff", "instead of", "rather than", "however", "whereas",
    "bottleneck", "downside", "mitigate", "mitigated", "mitigation", "fallback", "consistency",
    "availability", "root cause", "bottlenecks", "prevent", "prevented",
    "avoid", "avoided", "compared to", "versus", "vs ", "at the cost of",
    "rollback", "degrade", "gracefully", "observability", "verified", "measured",
    "failure mode", "load shedding", "concurrently", "before deploying",
)

# Generic interview fluff phrases penalized when unaccompanied by technical substance
_FLUFF_PHRASES = (
    "passionate team player",
    "fast learner",
    "quick learner",
    "think outside the box",
    "synergy",
    "world-class",
    "cutting-edge",
    "best practices",
    "hard worker",
    "dynamic environment",
    "go-getter",
    "rockstar",
    "ninja",
    "guru",
    "hit the ground running",
    "give 110%",
    "always strive for excellence",
    "leverage innovative solutions",
    "strong communication skills",
    "detail-oriented",
)

_METRIC_RE = re.compile(
    r"(?:\b\d[\d,]*(?:\.\d+)?\s*(?:%|(?:ms|s|sec|seconds|min|minutes|x|k|m|mb|gb|tb|rps|req/s|qps|ops/s|pods|nodes|users|records|rows|dollars|usd)\b)|\$\d[\d,.]*|\bp(?:50|90|95|99)\b)",
    re.IGNORECASE,
)


def generate_screening_questions(
    *,
    job_title: str,
    must_have_skills: Sequence[str],
    matched_must_have: Sequence[str],
    missing_must_have: Sequence[str],
    evidence_map: Dict[str, List[Dict[str, object]]],
    years_experience: float,
) -> List[Dict[str, object]]:
    """
    Generate 4 targeted screening questions tailored to the candidate's actual CV evidence
    AND explicitly probing their missing must-have skill gaps.
    """
    questions: List[Dict[str, object]] = []

    # Q1: Core Deep-Dive anchored to the candidate's own CV quote
    primary_skill = matched_must_have[0] if matched_must_have else (must_have_skills[0] if must_have_skills else "Backend Architecture")
    primary_quotes = evidence_map.get(primary_skill, [])
    cited_quote = str(primary_quotes[0]["quote"]) if primary_quotes else None

    if cited_quote:
        q1_prompt = (
            f"Your CV mentions: \"{cited_quote}\". "
            f"Walk through the toughest production bottleneck you solved using {primary_skill}: "
            f"what metrics moved (e.g., p99 latency, throughput, error rate) and what trade-offs did you accept?"
        )
    else:
        q1_prompt = (
            f"For this {job_title} role, describe a production system you built with {primary_skill}. "
            f"What bottlenecks did you hit under load, what concrete metrics changed, and what trade-offs did you make?"
        )

    questions.append(
        {
            "id": "q1",
            "category": "CORE_DEEP_DIVE",
            "target_skill": primary_skill,
            "weight": 0.30,
            "cv_evidence_ref": cited_quote,
            "prompt": q1_prompt,
            "rubric_expectations": [
                f"Concrete {primary_skill} internals or design mechanisms",
                "Quantified before/after metrics (latency, QPS, cost, error rate)",
                "Explicit architectural trade-offs and failure handling",
            ],
        }
    )

    # Q2: Secondary Core Architecture Question
    secondary_skill = (
        matched_must_have[1]
        if len(matched_must_have) > 1
        else (must_have_skills[1] if len(must_have_skills) > 1 else "PostgreSQL")
    )
    sec_quotes = evidence_map.get(secondary_skill, [])
    sec_quote = str(sec_quotes[0]["quote"]) if sec_quotes else None
    questions.append(
        {
            "id": "q2",
            "category": "SYSTEM_TRADEOFF",
            "target_skill": secondary_skill,
            "weight": 0.25,
            "cv_evidence_ref": sec_quote,
            "prompt": (
                f"Suppose traffic on a {secondary_skill}-backed workflow spikes 10x during peak hours. "
                f"How would you isolate bottlenecks, prevent cascading failures, and verify zero data loss?"
            ),
            "rubric_expectations": [
                "Specific concurrency, caching, indexing, or backpressure strategy",
                "Clear diagnosis path using real observability signals",
                "Consistency vs latency trade-off reasoning",
            ],
        }
    )

    # Q3: Explicit Skill Gap Probe (or Edge-Case Depth if zero missing must-haves)
    if missing_must_have:
        gap_skills = list(missing_must_have[:2])
        gap_label = " & ".join(gap_skills)
        questions.append(
            {
                "id": "q3",
                "category": "SKILL_GAP_PROBE",
                "target_skill": gap_label,
                "weight": 0.25,
                "cv_evidence_ref": None,
                "prompt": (
                    f"Gap Probe — your resume shows no direct evidence of {gap_label}, which is required for {job_title}. "
                    f"What adjacent tools have you operated in production, how do their failure modes compare to {gap_skills[0]}, "
                    f"and what concrete steps would you take in week 1 to close this gap safely?"
                ),
                "rubric_expectations": [
                    "Honest acknowledgment of gap without buzzword bluffing",
                    "Accurate mental model mapping from adjacent production technology",
                    "Concrete technical ramp-up plan with verification guardrails",
                ],
            }
        )
    else:
        stretch_skill = matched_must_have[-1] if matched_must_have else "Distributed Systems"
        questions.append(
            {
                "id": "q3",
                "category": "ZERO_GAP_STRESS_TEST",
                "target_skill": stretch_skill,
                "weight": 0.25,
                "cv_evidence_ref": None,
                "prompt": (
                    f"You cover all must-have skills ({years_experience:.1f} yrs exp). "
                    f"Describe a time a schema migration, deployment, or {stretch_skill} change went wrong in production: "
                    f"how did you detect it, roll back safely, and prevent recurrence?"
                ),
                "rubric_expectations": [
                    "Clear incident timeline and root-cause analysis",
                    "Rollback / blast-radius containment mechanics",
                    "Automated guardrail added post-mortem",
                ],
            }
        )

    # Q4: Incident Debugging & Observability
    stack_focus = ", ".join(list(must_have_skills[:3])) if must_have_skills else "API & Database"
    questions.append(
        {
            "id": "q4",
            "category": "INCIDENT_DEBUGGING",
            "target_skill": "Observability & Debugging",
            "weight": 0.20,
            "cv_evidence_ref": None,
            "prompt": (
                f"At 2 AM, p99 latency on our {stack_focus} service jumps from 120ms to 4.2s while CPU stays under 30%. "
                f"List the exact hypotheses you test first, the commands/queries/metrics you inspect, and how you mitigate live impact."
            ),
            "rubric_expectations": [
                "Identifies I/O, lock contention, connection pool exhaustion, or downstream timeouts (low CPU + high latency signature)",
                "Names concrete diagnostics (EXPLAIN ANALYZE, pg_stat_activity, traces, pool metrics)",
                "Separates immediate mitigation from long-term fix",
            ],
        }
    )

    return questions


def grade_single_answer(question: Dict[str, object], answer_text: str) -> Dict[str, object]:
    """
    Grade a candidate's response across 4 structured rubric dimensions (0-5 each)
    plus an explicit anti-fluff buzzword penalty.
    """
    raw = (answer_text or "").strip()
    lower = raw.lower()
    words = re.findall(r"[A-Za-z0-9_+#.-]+", lower)
    word_count = len(words)

    # 1. Technical specificity (0-5)
    tech_hits = sorted({term for term in _TECH_MECHANISMS if re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", lower)})
    target_tokens = [
        tok.lower()
        for tok in re.findall(r"[A-Za-z0-9+#.]{2,}", str(question.get("target_skill", "")))
    ]
    target_hit = any(tok in lower for tok in target_tokens if tok not in {"and", "the"})
    raw_tech_count = len(tech_hits) + (1 if target_hit else 0)
    if raw_tech_count >= 7:
        tech_score = 5.0
    elif raw_tech_count >= 5:
        tech_score = 4.2
    elif raw_tech_count >= 3:
        tech_score = 3.2
    elif raw_tech_count >= 1:
        tech_score = 1.8
    else:
        tech_score = 0.5

    # 2. Quantified impact / concrete numbers (0-5)
    metric_matches = _METRIC_RE.findall(raw)
    metric_count = len(metric_matches)
    if metric_count >= 4:
        metric_score = 5.0
    elif metric_count == 3:
        metric_score = 4.3
    elif metric_count == 2:
        metric_score = 3.5
    elif metric_count == 1:
        metric_score = 2.4
    else:
        metric_score = 0.8

    # 3. Trade-off & causal reasoning (0-5)
    tradeoff_hits = sorted({m for m in _TRADEOFF_MARKERS if m in lower})
    if len(tradeoff_hits) >= 4:
        tradeoff_score = 5.0
    elif len(tradeoff_hits) == 3:
        tradeoff_score = 4.2
    elif len(tradeoff_hits) == 2:
        tradeoff_score = 3.3
    elif len(tradeoff_hits) == 1:
        tradeoff_score = 2.0
    else:
        tradeoff_score = 0.6

    # 4. Structure & substantive clarity (0-5)
    sentences = [s.strip() for s in re.split(r"[.!?\n]+", raw) if len(s.strip()) >= 12]
    if word_count >= 55 and len(sentences) >= 3:
        clarity_score = 4.8
    elif word_count >= 35 and len(sentences) >= 2:
        clarity_score = 3.9
    elif word_count >= 18:
        clarity_score = 2.6
    elif word_count >= 8:
        clarity_score = 1.4
    else:
        clarity_score = 0.4

    # 5. Anti-fluff buzzword penalty
    fluff_hits = [phrase for phrase in _FLUFF_PHRASES if phrase in lower]
    fluff_penalty = 0.0
    if fluff_hits:
        # Penalize heavily when buzzwords substitute for technical mechanisms
        severity = 5.5 if raw_tech_count <= 2 else 2.0
        fluff_penalty = min(18.0, round(len(fluff_hits) * severity, 1))
    if word_count < 15:
        fluff_penalty = min(18.0, round(fluff_penalty + 6.0, 1))

    # Raw 0..100 score from the 4 dimensions (weighted towards technical specificity & trade-offs)
    weighted_five = (
        0.35 * tech_score
        + 0.25 * metric_score
        + 0.25 * tradeoff_score
        + 0.15 * clarity_score
    )
    score_100 = round(max(0.0, min(100.0, (weighted_five / 5.0) * 100.0 - fluff_penalty)), 1)

    feedback_notes: List[str] = []
    if tech_score >= 4.0:
        feedback_notes.append(f"Strong technical depth ({len(tech_hits)} concrete mechanisms cited).")
    else:
        feedback_notes.append("Low technical specificity — lacks concrete architecture/tooling details.")
    if metric_count >= 2:
        feedback_notes.append(f"Backed by concrete metrics ({', '.join(metric_matches[:3])}).")
    else:
        feedback_notes.append("Missing quantified metrics (latency, QPS, percentage impact).")
    if fluff_hits:
        feedback_notes.append(f"Anti-fluff penalty (-{fluff_penalty} pts): generic buzzwords detected ({', '.join(fluff_hits[:3])}).")

    return {
        "question_id": question["id"],
        "category": question["category"],
        "target_skill": question["target_skill"],
        "weight": question["weight"],
        "score": score_100,
        "dimensions": {
            "technical_specificity": round(tech_score, 1),
            "quantified_impact": round(metric_score, 1),
            "tradeoff_reasoning": round(tradeoff_score, 1),
            "structure_clarity": round(clarity_score, 1),
        },
        "signals": {
            "technical_terms": tech_hits[:10],
            "metrics_found": metric_matches[:6],
            "tradeoff_markers": tradeoff_hits[:6],
            "fluff_phrases": fluff_hits,
            "fluff_penalty": fluff_penalty,
            "word_count": word_count,
        },
        "feedback": " ".join(feedback_notes),
    }


def grade_interview(
    questions: Sequence[Dict[str, object]],
    answers_by_id: Dict[str, str],
) -> Dict[str, object]:
    """Aggregate weighted rubric scores across all interview questions and compute hiring recommendation."""
    per_question: List[Dict[str, object]] = []
    total_weight = sum(float(q.get("weight", 0.25)) for q in questions) or 1.0
    weighted_sum = 0.0
    total_fluff_penalty = 0.0

    dim_totals = {
        "technical_specificity": 0.0,
        "quantified_impact": 0.0,
        "tradeoff_reasoning": 0.0,
        "structure_clarity": 0.0,
    }

    for q in questions:
        qid = str(q["id"])
        graded = grade_single_answer(q, answers_by_id.get(qid, ""))
        w = float(q.get("weight", 0.25)) / total_weight
        weighted_sum += graded["score"] * w
        total_fluff_penalty += float(graded["signals"]["fluff_penalty"])
        for k in dim_totals:
            dim_totals[k] += float(graded["dimensions"][k]) * w
        per_question.append(graded)

    overall_score = round(weighted_sum, 1)
    if overall_score >= 82.0:
        decision = "STRONG_HIRE"
        summary = "Demonstrates strong production depth, quantified engineering impact, and clear trade-off reasoning."
    elif overall_score >= 68.0:
        decision = "HIRE"
        summary = "Solid technical specificity and practical troubleshooting; ready for final architecture/team round."
    elif overall_score >= 52.0:
        decision = "MAYBE"
        summary = "Mixed signal — partial technical detail or unverified skill gaps require targeted live follow-up."
    else:
        decision = "NO_HIRE"
        summary = "Insufficient technical specificity or high buzzword fluff relative to role bar."

    return {
        "overall_score": overall_score,
        "decision": decision,
        "summary": summary,
        "total_fluff_penalty": round(total_fluff_penalty, 1),
        "dimension_averages": {k: round(v, 2) for k, v in dim_totals.items()},
        "per_question": per_question,
    }
