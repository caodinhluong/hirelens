from __future__ import annotations

import hashlib
import math
import re
from typing import Dict, Iterable, List, Optional, Sequence

from app.config import settings
from app.engine.taxonomy import SKILL_TAXONOMY, extract_skills_with_evidence, normalize_skill_list

EMBEDDING_DIM = settings.EMBEDDING_DIM  # 384

DEFAULT_WEIGHTS: Dict[str, float] = {
    "must_have": 45.0,
    "hybrid_rrf": 25.0,
    "experience": 15.0,
    "nice_to_have": 15.0,
}

# Partition the 384-dim unit hypersphere into interpretable + dense hashed subspaces:
# [0..63]: Canonical skill axes (strong semantic anchor so synonyms collapse to identical directions)
# [64..79]: Engineering domain clusters (Backend, Frontend, Database, Infra, AI/Data, Architecture, Mobile, Quality)
# [80..383]: Signed feature-hashing of normalized tokens & bigrams for full-text semantic similarity
_SKILL_INDEX: Dict[str, int] = {
    s.canonical: idx % 64 for idx, s in enumerate(SKILL_TAXONOMY)
}
_CATEGORY_INDEX: Dict[str, int] = {
    "Backend": 64,
    "Frontend": 66,
    "Database": 68,
    "Infra": 70,
    "Architecture": 72,
    "AI/Data": 74,
    "Mobile": 76,
    "Quality": 78,
}
_SKILL_TO_CATEGORY: Dict[str, str] = {s.canonical: s.category for s in SKILL_TAXONOMY}

_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "into", "over", "using",
    "used", "have", "has", "was", "were", "are", "our", "your", "will", "can",
    "able", "work", "working", "team", "experience", "years", "strong", "good",
    "role", "position", "company", "looking", "candidate", "skills", "summary",
}

_TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9+#.-]{1,24}")


def validate_weights(weights: Optional[Dict[str, float]]) -> Dict[str, float]:
    if not weights:
        return dict(DEFAULT_WEIGHTS)
    required = set(DEFAULT_WEIGHTS.keys())
    if set(weights.keys()) != required:
        raise ValueError(f"Scoring weights must contain exact keys: {sorted(required)}")
    parsed: Dict[str, float] = {}
    for k in DEFAULT_WEIGHTS:
        val = float(weights[k])
        if val < 0.0 or val > 100.0:
            raise ValueError(f"Weight '{k}' must be between 0 and 100")
        parsed[k] = round(val, 2)
    total = sum(parsed.values())
    if abs(total - 100.0) > 0.05:
        raise ValueError(f"Scoring weights must sum to 100.0 (got {total:.2f})")
    return parsed


def _hash_slot(feature: str, offset: int, width: int) -> tuple[int, float]:
    digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
    val = int.from_bytes(digest, "little")
    slot = offset + (val % width)
    sign = 1.0 if ((val >> 32) & 1) == 0 else -1.0
    return slot, sign


def embed_text(text: str, explicit_skills: Sequence[str] | None = None) -> List[float]:
    """
    Generate a deterministic 384-dim L2-normalized semantic embedding suitable for pgvector HNSW cosine search.
    Combines canonical IT taxonomy subspace + domain cluster subspace + signed unigram/bigram hashing.
    """
    vec = [0.0] * EMBEDDING_DIM

    # 1. Canonical skill & domain cluster anchor
    extracted_skills, _ = extract_skills_with_evidence(text)
    skill_set = set(extracted_skills)
    if explicit_skills:
        skill_set.update(normalize_skill_list(list(explicit_skills)))

    for skill in skill_set:
        s_idx = _SKILL_INDEX.get(skill)
        if s_idx is not None:
            vec[s_idx] += 3.2
        cat = _SKILL_TO_CATEGORY.get(skill)
        if cat and cat in _CATEGORY_INDEX:
            c_idx = _CATEGORY_INDEX[cat]
            vec[c_idx] += 1.4
            vec[c_idx + 1] += 0.9

    # 2. Signed feature hashing on unigrams + bigrams
    tokens = [
        t for t in _TOKEN_RE.findall(text.lower()) if t not in _STOPWORDS and len(t) >= 2
    ]
    tf: Dict[str, int] = {}
    for tok in tokens:
        tf[tok] = tf.get(tok, 0) + 1

    for tok, count in tf.items():
        weight = 1.0 + math.log1p(count)
        slot, sign = _hash_slot(f"u:{tok}", 80, EMBEDDING_DIM - 80)
        vec[slot] += sign * weight

    for i in range(len(tokens) - 1):
        bigram = f"b:{tokens[i]}_{tokens[i + 1]}"
        slot, sign = _hash_slot(bigram, 80, EMBEDDING_DIM - 80)
        vec[slot] += sign * 0.65

    # 3. L2 normalize onto unit sphere (required for meaningful cosine similarity)
    norm = math.sqrt(sum(v * v for v in vec))
    if norm <= 1e-12:
        vec[0] = 1.0
        return vec
    return [round(v / norm, 6) for v in vec]


def to_pgvector_literal(vec: Sequence[float]) -> str:
    return "[" + ",".join(f"{v:.6f}" for v in vec) + "]"


def cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na <= 1e-12 or nb <= 1e-12:
        return 0.0
    return max(-1.0, min(1.0, dot / (na * nb)))


def compute_rrf(fts_rank: int, vector_rank: int, k: int = 60) -> float:
    """
    Standard Reciprocal Rank Fusion (Cormack et al., SIGIR 2009):
        RRF(d) = 1 / (k + rank_fts(d)) + 1 / (k + rank_vec(d))
    """
    return (1.0 / (k + max(1, fts_rank))) + (1.0 / (k + max(1, vector_rank)))


def normalize_rrf_to_100(rrf_value: float, k: int = 60) -> float:
    max_possible = 2.0 / (k + 1)
    if max_possible <= 0:
        return 0.0
    return round(min(100.0, max(0.0, (rrf_value / max_possible) * 100.0)), 1)


def score_candidate_fit(
    *,
    must_have_skills: Iterable[str],
    nice_to_have_skills: Iterable[str],
    min_years: float,
    candidate_skills: Iterable[str],
    candidate_years: float,
    fts_rank: int,
    vector_rank: int,
    cosine_sim: float,
    fts_raw_score: float,
    rrf_k: int = 60,
    weights: Optional[Dict[str, float]] = None,
) -> Dict[str, object]:
    """
    Explainable weighted candidate scoring model (default 45/25/15/15, customizable per job):
      - must_have: Must-Have Skill Coverage
      - hybrid_rrf: Hybrid Retrieval Signal (55% RRF rank fusion + 45% direct cosine similarity)
      - experience: Experience Alignment
      - nice_to_have: Nice-to-Have Skill Bonus
    """
    w = validate_weights(weights)
    must_list = normalize_skill_list(list(must_have_skills))
    nice_list = normalize_skill_list(list(nice_to_have_skills))
    cand_set = {s.lower(): s for s in normalize_skill_list(list(candidate_skills))}

    matched_must = [s for s in must_list if s.lower() in cand_set]
    missing_must = [s for s in must_list if s.lower() not in cand_set]
    matched_nice = [s for s in nice_list if s.lower() in cand_set]
    missing_nice = [s for s in nice_list if s.lower() not in cand_set]

    must_pct = (len(matched_must) / len(must_list) * 100.0) if must_list else 100.0
    nice_pct = (len(matched_nice) / len(nice_list) * 100.0) if nice_list else 100.0

    if min_years <= 0:
        exp_pct = 100.0
    elif candidate_years >= min_years:
        exp_pct = 100.0
    else:
        exp_pct = max(10.0, (candidate_years / min_years) * 100.0)

    rrf_raw = compute_rrf(fts_rank, vector_rank, k=rrf_k)
    rrf_norm = normalize_rrf_to_100(rrf_raw, k=rrf_k)
    cosine_pct = round(max(0.0, min(1.0, cosine_sim)) * 100.0, 1)
    hybrid_signal = round(0.55 * rrf_norm + 0.45 * cosine_pct, 1)

    composite = round(
        (w["must_have"] / 100.0) * must_pct
        + (w["hybrid_rrf"] / 100.0) * hybrid_signal
        + (w["experience"] / 100.0) * exp_pct
        + (w["nice_to_have"] / 100.0) * nice_pct,
        1,
    )

    return {
        "composite_score": composite,
        "weights": w,
        "breakdown": {
            "must_have_score": round(must_pct, 1),
            "hybrid_rrf_score": hybrid_signal,
            "experience_score": round(exp_pct, 1),
            "nice_to_have_score": round(nice_pct, 1),
        },
        "retrieval": {
            "fts_rank": fts_rank,
            "vector_rank": vector_rank,
            "fts_ts_rank": round(float(fts_raw_score), 4),
            "cosine_similarity": round(float(cosine_sim), 4),
            "rrf_raw": round(rrf_raw, 6),
            "rrf_normalized": rrf_norm,
        },
        "matched_must_have": matched_must,
        "missing_must_have": missing_must,
        "matched_nice_to_have": matched_nice,
        "missing_nice_to_have": missing_nice,
    }
