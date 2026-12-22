from __future__ import annotations

from typing import Dict, List, Optional
from pydantic import BaseModel, Field


class JobCreateRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=120)
    department: str = Field(default="Engineering", max_length=80)
    location: str = Field(default="Ho Chi Minh City / Hybrid", max_length=100)
    min_years: float = Field(default=3.0, ge=0.0, le=25.0)
    description: str = Field(..., min_length=20)
    must_have_skills: List[str] = Field(..., min_length=1)
    nice_to_have_skills: List[str] = Field(default_factory=list)


class CandidateTextCreateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, max_length=120)
    email: Optional[str] = Field(default=None, max_length=150)
    resume_text: str = Field(..., min_length=30)
    source_filename: str = Field(default="pasted-resume.txt", max_length=150)


class InterviewAnswerItem(BaseModel):
    question_id: str
    answer: str


class InterviewSubmitRequest(BaseModel):
    answers: List[InterviewAnswerItem] = Field(..., min_length=1)


class HealthResponse(BaseModel):
    status: str
    database: str
    pgvector: bool
    embedding_dim: int
    rrf_k: int
    jobs_count: int
    candidates_count: int
