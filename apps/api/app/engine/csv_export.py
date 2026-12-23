from __future__ import annotations

from typing import Any, Dict, List


def csv_escape(raw: Any) -> str:
    """RFC 4180 CSV field serializer with spreadsheet formula-injection neutralization."""
    s = "" if raw is None else str(raw)
    if s:
        first = s[0]
        formula_risk = first in ("=", "+", "@", "\t", "\r")
        if first == "-":
            try:
                float(s)
            except ValueError:
                formula_risk = True
        if formula_risk:
            s = "'" + s
    if any(ch in s for ch in (",", '"', "\n", "\r")):
        return '"' + s.replace('"', '""') + '"'
    return s


def export_shortlist_csv(
    job_title: str,
    candidates: List[Dict[str, Any]],
) -> str:
    headers = [
        "rank",
        "job_title",
        "candidate",
        "email",
        "stage",
        "composite_score",
        "must_have_pct",
        "hybrid_rrf_score",
        "fts_rank",
        "vector_rank",
        "cosine_similarity",
        "years_experience",
        "matched_must_have",
        "missing_must_have",
        "interview_decision",
        "interview_score",
    ]
    lines = [",".join(headers)]
    for c in candidates:
        iv = c.get("latest_interview") or {}
        row = [
            csv_escape(c.get("rank")),
            csv_escape(job_title),
            csv_escape(c.get("full_name")),
            csv_escape(c.get("email")),
            csv_escape(c.get("stage", "NEW")),
            csv_escape(c.get("composite_score")),
            csv_escape(c["breakdown"]["must_have_score"]),
            csv_escape(c["breakdown"]["hybrid_rrf_score"]),
            csv_escape(c["retrieval"]["fts_rank"]),
            csv_escape(c["retrieval"]["vector_rank"]),
            csv_escape(c["retrieval"]["cosine_similarity"]),
            csv_escape(c.get("years_experience")),
            csv_escape("; ".join(c.get("matched_must_have", []))),
            csv_escape("; ".join(c.get("missing_must_have", []))),
            csv_escape(iv.get("decision") or ""),
            csv_escape(iv.get("overall_score") if iv.get("overall_score") is not None else ""),
        ]
        lines.append(",".join(row))
    return "\n".join(lines) + "\n"
