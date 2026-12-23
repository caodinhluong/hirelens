from __future__ import annotations

import hashlib
import re
from typing import Dict, Set, Tuple

STAGES = ("NEW", "SCREENING", "INTERVIEW", "OFFER", "HIRED", "REJECTED")

ALLOWED_TRANSITIONS: Dict[str, Set[str]] = {
    "NEW": {"SCREENING", "REJECTED"},
    "SCREENING": {"INTERVIEW", "REJECTED"},
    "INTERVIEW": {"OFFER", "REJECTED"},
    "OFFER": {"HIRED", "REJECTED"},
    "REJECTED": {"SCREENING"},
    "HIRED": set(),
}

MANAGER_ONLY_TARGETS: Set[str] = {"OFFER", "HIRED"}


def compute_resume_sha256(resume_text: str) -> str:
    """Deterministic SHA-256 over whitespace-normalized lowercase resume text for deduplication."""
    normalized = re.sub(r"\s+", " ", (resume_text or "").strip().lower())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def make_blind_alias(resume_sha256: str) -> str:
    """Generate a stable PII-free alias for Blind Screening mode."""
    prefix = (resume_sha256 or "000000")[:6].upper()
    return f"Candidate #{prefix}"


def validate_stage_transition(
    from_stage: str,
    to_stage: str,
    actor_role: str,
) -> Tuple[bool, int, str]:
    """
    Validate an ATS candidate hiring stage transition against the FSM and RBAC rules.
    Returns (allowed, http_status, message).
    """
    src = (from_stage or "").strip().upper()
    dst = (to_stage or "").strip().upper()
    role = (actor_role or "").strip().upper()

    if dst not in ALLOWED_TRANSITIONS:
        return False, 422, f"Unknown target stage '{dst}'. Valid stages: {', '.join(STAGES)}"
    if src not in ALLOWED_TRANSITIONS:
        return False, 422, f"Unknown current stage '{src}'"
    if src == dst:
        return False, 422, f"Candidate is already in stage {dst}"
    if dst not in ALLOWED_TRANSITIONS[src]:
        allowed = ", ".join(sorted(ALLOWED_TRANSITIONS[src])) or "none (terminal state)"
        return (
            False,
            422,
            f"Invalid ATS stage transition {src} -> {dst}. Allowed next stages: {allowed}",
        )
    if dst in MANAGER_ONLY_TARGETS and role != "HIRING_MANAGER":
        return (
            False,
            403,
            f"Only HIRING_MANAGER may transition a candidate into {dst} (current role: {role})",
        )
    return True, 200, "ok"
