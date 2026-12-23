import type {
  AuditLogEntry,
  CandidateDetailResponse,
  CompareResponse,
  EvalRun,
  InterviewRecord,
  Job,
  RankingResponse,
  ScoringWeights,
  StageName,
  UserProfile,
  UserRole,
} from "./types";

export const API_BASE = (
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8083"
).replace(/\/$/, "");

const TOKEN_KEY = "hirelens_v2_jwt";
const USER_KEY = "hirelens_v2_user";

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function getStoredUser(): UserProfile | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = localStorage.getItem(USER_KEY);
    return raw ? (JSON.parse(raw) as UserProfile) : null;
  } catch {
    return null;
  }
}

export function saveAuthSession(token: string, user: UserProfile): void {
  if (typeof window === "undefined") return;
  try {
    localStorage.setItem(TOKEN_KEY, token);
    localStorage.setItem(USER_KEY, JSON.stringify(user));
  } catch {
    // ignore storage failures
  }
}

export function clearAuthSession(): void {
  if (typeof window === "undefined") return;
  try {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
  } catch {
    // ignore
  }
}

export function roleAtLeast(role: UserRole | undefined, min: UserRole): boolean {
  const rank: Record<UserRole, number> = {
    INTERVIEWER: 1,
    RECRUITER: 2,
    HIRING_MANAGER: 3,
  };
  if (!role) return false;
  return rank[role] >= rank[min];
}

export function buildSseUrl(token: string): string {
  return `${API_BASE}/v1/events/stream?token=${encodeURIComponent(token)}`;
}

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const token = getStoredToken();
  const headers: Record<string, string> = {
    ...((init?.headers as Record<string, string>) || {}),
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers,
    cache: "no-store",
  });
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      const body = (await res.json()) as { detail?: string; error?: string };
      msg = body.detail || body.error || msg;
    } catch {
      const txt = await res.text().catch(() => "");
      if (txt) msg = txt;
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export async function login(
  email: string,
  password: string
): Promise<{ token: string; user: UserProfile }> {
  return apiFetch("/v1/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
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

export async function updateJobWeights(
  jobId: number,
  weights: ScoringWeights
): Promise<Job> {
  const data = await apiFetch<{ job: Job }>(`/v1/jobs/${jobId}/weights`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(weights),
  });
  return data.job;
}

export async function fetchJobRanking(
  jobId: number,
  options?: { query?: string; blind?: boolean; stage?: string }
): Promise<RankingResponse> {
  const params = new URLSearchParams();
  if (options?.query && options.query.trim()) {
    params.set("q", options.query.trim());
  }
  if (options?.blind) {
    params.set("blind", "true");
  }
  if (options?.stage && options.stage !== "ALL") {
    params.set("stage", options.stage);
  }
  const qs = params.toString();
  return apiFetch<RankingResponse>(`/v1/jobs/${jobId}/ranking${qs ? `?${qs}` : ""}`);
}

export async function compareCandidates(
  jobId: number,
  ids: number[],
  blind = false
): Promise<CompareResponse> {
  const params = new URLSearchParams({ ids: ids.join(",") });
  if (blind) params.set("blind", "true");
  return apiFetch<CompareResponse>(`/v1/jobs/${jobId}/compare?${params.toString()}`);
}

export async function fetchCandidateDetail(
  candidateId: number,
  blind = false
): Promise<CandidateDetailResponse> {
  const qs = blind ? "?blind=true" : "";
  return apiFetch<CandidateDetailResponse>(`/v1/candidates/${candidateId}${qs}`);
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

export async function transitionCandidateStage(
  candidateId: number,
  toStage: StageName,
  note = ""
): Promise<{ candidate_id: number; from_stage: StageName; to_stage: StageName }> {
  return apiFetch(`/v1/candidates/${candidateId}/stage`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ to_stage: toStage, note }),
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

export async function runEvalBenchmark(): Promise<EvalRun> {
  const data = await apiFetch<{ eval_run: EvalRun }>("/v1/eval/run", {
    method: "POST",
  });
  return data.eval_run;
}

export async function fetchEvalRuns(): Promise<EvalRun[]> {
  const data = await apiFetch<{ runs: EvalRun[] }>("/v1/eval/runs");
  return data.runs;
}

export async function fetchAuditLogs(): Promise<AuditLogEntry[]> {
  const data = await apiFetch<{ logs: AuditLogEntry[] }>("/v1/audit-logs");
  return data.logs;
}

export async function downloadShortlistCsv(
  jobId: number,
  slug: string,
  blind = false
): Promise<string> {
  const token = getStoredToken();
  const qs = blind ? "?blind=true" : "";
  const res = await fetch(`${API_BASE}/v1/jobs/${jobId}/export.csv${qs}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!res.ok) {
    throw new Error(`CSV export failed (HTTP ${res.status})`);
  }
  const text = await res.text();
  const blob = new Blob([text], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `hirelens-${slug}${blind ? "-blind" : ""}.csv`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
  return text;
}
