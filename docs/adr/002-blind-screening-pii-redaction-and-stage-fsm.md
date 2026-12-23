# ADR-002: Blind Screening PII Redaction, SHA-256 Deduplication & Row-Locked ATS FSM

## Status
Accepted (v2.0.0)

## Context
Enterprise hiring teams require three guarantees that MVP v1.0 lacked:
1. **Unbiased Review**: Reviewers should be able to evaluate technical evidence without seeing candidate names, emails, phone numbers, social links, cities, or university prestige — without breaking character-exact `<mark>` citation offsets in the UI.
2. **Duplicate Upload Immunity**: Concurrent or repeated uploads of the same resume must never create duplicate candidate rows or return raw `500` errors.
3. **Atomic State Transitions & Grading**: ATS pipeline stages (`NEW → SCREENING → INTERVIEW → OFFER → HIRED / REJECTED`) and interview rubric grading must reject illegal jumps, unauthorized offer approvals, and concurrent double-submissions.

## Decision
1. **Offset-Preserving Blind Redaction (`engine/redaction.py`)**:
   - When `?blind=true` is requested, scrub candidate identity and PII from `resume_text`, substitute stable alias `Candidate #<sha256[:6]>`, and immediately re-extract verbatim evidence offsets against the scrubbed text so every highlighted `<mark>` slice remains 100% character-exact.
2. **Content-Fingerprint Deduplication**:
   - Store `resume_sha256` (over whitespace-normalized lowercase text) with PostgreSQL partial unique index `UNIQUE (job_id, resume_sha256)`. Catch `psycopg.errors.UniqueViolation` and map deterministically to `409 Conflict`.
3. **Row-Locked FSM & Interview Grading**:
   - Lock target rows via `SELECT ... FOR UPDATE` inside `get_conn()` for both `/v1/candidates/{id}/stage` and `/v1/interviews/{id}/submit`, enforcing `HIRING_MANAGER` RBAC for `OFFER`/`HIRED` and returning `409 Conflict` if an interview is already `GRADED`.

## Consequences
- Verified by Layer 4 Stress Tests: 12 concurrent duplicate CV uploads produce exact `1` `201 Created` and `11` `409 Conflict` (`0` 500s); 10 concurrent interview submissions produce exact `1` `200 OK` and `9` `409 Conflict` (`0` 500s).
