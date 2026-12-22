import type {
  CandidateDetailResponse,
  InterviewRecord,
  Job,
  RankingResponse,
} from "./types";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8083";

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    cache: "no-store",
  });
  if (!res.ok) {
    const errBody = await res.text().catch(() => "");
    throw new Error(errBody || `HTTP ${res.status}`);
  }
  return res.json() as Promise<T>;
}

export async function fetchJobs(): Promise<Job[]> {
  const data = await apiFetch<{ jobs: Job[] }>("/v1/jobs");
  return data.jobs;
}

export async function createJob(payload: {
  title: string;
  department: string;
  location: string;
  min_years: number;
  description: string;
  must_have_skills: string[];
  nice_to_have_skills: string[];
}): Promise<Job> {
  const data = await apiFetch<{ job: Job }>("/v1/jobs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return data.job;
}

export async function fetchJobRanking(
  jobId: number,
  query?: string
): Promise<RankingResponse> {
  const qs = query && query.trim() ? `?q=${encodeURIComponent(query.trim())}` : "";
  return apiFetch<RankingResponse>(`/v1/jobs/${jobId}/ranking${qs}`);
}

export async function fetchCandidateDetail(
  candidateId: number
): Promise<CandidateDetailResponse> {
  return apiFetch<CandidateDetailResponse>(`/v1/candidates/${candidateId}`);
}

export async function createCandidateText(
  jobId: number,
  payload: {
    full_name?: string;
    email?: string;
    resume_text: string;
    source_filename?: string;
  }
): Promise<{ candidate: { id: number } }> {
  return apiFetch(`/v1/jobs/${jobId}/candidates`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function uploadCandidateFile(
  jobId: number,
  file: File,
  fullName?: string,
  email?: string
): Promise<{ candidate: { id: number } }> {
  const form = new FormData();
  form.append("file", file);
  if (fullName?.trim()) form.append("full_name", fullName.trim());
  if (email?.trim()) form.append("email", email.trim());
  return apiFetch(`/v1/jobs/${jobId}/candidates/upload`, {
    method: "POST",
    body: form,
  });
}

export async function startCandidateInterview(
  candidateId: number
): Promise<InterviewRecord> {
  const data = await apiFetch<{ interview: InterviewRecord }>(
    `/v1/candidates/${candidateId}/interview/start`,
    { method: "POST" }
  );
  return data.interview;
}

export async function submitCandidateInterview(
  interviewId: number,
  answers: Array<{ question_id: string; answer: string }>
): Promise<InterviewRecord> {
  const data = await apiFetch<{ interview: InterviewRecord }>(
    `/v1/interviews/${interviewId}/submit`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ answers }),
    }
  );
  return data.interview;
}
