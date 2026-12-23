from __future__ import annotations

import copy
import re
from typing import Any, Dict

from app.engine.taxonomy import extract_skills_with_evidence

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_URL_RE = re.compile(
    r"(?:https?://\S+|\b(?:linkedin\.com|github\.com|gitlab\.com|portfolio\.\w+)/\S*)",
    re.IGNORECASE,
)
_PHONE_RE = re.compile(r"(?<!\d)(?:\+\d{1,3}[\s.-]?)?(?:\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{3,4})(?!\d)")
_LOCATION_RE = re.compile(
    r"\b(?:Ho Chi Minh City|Ha Noi|Hanoi|Da Nang|Saigon|Singapore|San Francisco|New York|London)\b",
    re.IGNORECASE,
)
_INSTITUTION_RE = re.compile(
    r"\b(?:[A-Z][A-Za-z&.\s]{1,30}\s+(?:University|Institute of Technology|College)|HCMUT|HUST|UIT|FPT University)\b"
)


def redact_resume_text(
    resume_text: str,
    full_name: str,
    email: str,
    blind_alias: str,
) -> str:
    """
    Deterministic Blind-Screening PII redactor.
    Masks candidate name, email, phone numbers, personal URLs, city headers, and university names
    while keeping all technical skills, architecture bullets, and production metrics intact.
    """
    text = resume_text or ""

    if email and email.strip():
        text = re.sub(re.escape(email.strip()), "[REDACTED_EMAIL]", text, flags=re.IGNORECASE)
    text = _EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    text = _URL_RE.sub("[REDACTED_URL]", text)
    text = _PHONE_RE.sub("[REDACTED_PHONE]", text)
    text = _LOCATION_RE.sub("[REDACTED_LOCATION]", text)
    text = _INSTITUTION_RE.sub("[REDACTED_INSTITUTION]", text)

    clean_name = (full_name or "").strip()
    if clean_name:
        text = re.sub(re.escape(clean_name), blind_alias, text, flags=re.IGNORECASE)
        # Also mask individual multi-letter name tokens on the top 2 header lines
        lines = text.splitlines()
        tokens = [tok for tok in re.split(r"\s+", clean_name) if len(tok) >= 3]
        for i in range(min(2, len(lines))):
            line = lines[i]
            for tok in tokens:
                line = re.sub(rf"\b{re.escape(tok)}\b", "[REDACTED]", line, flags=re.IGNORECASE)
            lines[i] = line
        text = "\n".join(lines)

    return text


def apply_blind_mode_to_ranked_item(item: Dict[str, Any], blind_alias: str) -> Dict[str, Any]:
    masked = copy.deepcopy(item)
    masked["full_name"] = blind_alias
    masked["email"] = "redacted@blind.hirelens"
    masked["source_filename"] = "blind-resume.pdf"
    masked["blind_mode"] = True
    return masked


def apply_blind_mode_to_detail(detail: Dict[str, Any], blind_alias: str) -> Dict[str, Any]:
    masked = copy.deepcopy(detail)
    cand = masked["candidate"]
    orig_name = str(cand.get("full_name") or "")
    orig_email = str(cand.get("email") or "")
    scrubbed_resume = redact_resume_text(
        str(cand.get("resume_text") or ""),
        orig_name,
        orig_email,
        blind_alias,
    )
    # Recompute verbatim offsets on scrubbed resume so ResumeHighlighter <mark> spans stay 100% exact!
    _, scrubbed_evidence = extract_skills_with_evidence(scrubbed_resume)

    cand["full_name"] = blind_alias
    cand["email"] = "redacted@blind.hirelens"
    cand["source_filename"] = "blind-resume.pdf"
    cand["resume_text"] = scrubbed_resume
    cand["evidence_map"] = scrubbed_evidence
    cand["blind_mode"] = True
    if cand.get("ranking"):
        cand["ranking"] = apply_blind_mode_to_ranked_item(cand["ranking"], blind_alias)
    return masked
