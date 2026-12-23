"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  Briefcase,
  CheckCircle2,
  ClipboardCheck,
  Columns3,
  Database,
  EyeOff,
  FileSearch,
  FileUp,
  FlaskConical,
  Layers,
  Lock,
  LogOut,
  Plus,
  Radio,
  Search,
  SlidersHorizontal,
  Sparkles,
  UserCheck,
  XCircle,
} from "lucide-react";
import {
  buildSseUrl,
  clearAuthSession,
  compareCandidates,
  downloadShortlistCsv,
  fetchAuditLogs,
  fetchCandidateDetail,
  fetchEvalRuns,
  fetchJobRanking,
  fetchJobs,
  getStoredToken,
  getStoredUser,
  roleAtLeast,
  runEvalBenchmark,
  transitionCandidateStage,
  updateJobWeights,
} from "@/lib/api";
import type {
  AuditLogEntry,
  CandidateDetailResponse,
  CompareResponse,
  EvalRun,
  Job,
  RankingResponse,
  ScoringWeights,
  StageName,
  UserProfile,
} from "@/lib/types";
import AuthGate from "./AuthGate";
import { CreateJobModal, UploadCandidateModal } from "./CandidateModals";
import ComparePanel from "./ComparePanel";
import EvalAuditPanel from "./EvalAuditPanel";
import ResumeHighlighter from "./ResumeHighlighter";
import RubricInterviewPanel from "./RubricInterviewPanel";

const NEXT_STAGE_MAP: Record<StageName, StageName[]> = {
  NEW: ["SCREENING", "REJECTED"],
  SCREENING: ["INTERVIEW", "REJECTED"],
  INTERVIEW: ["OFFER", "REJECTED"],
  OFFER: ["HIRED", "REJECTED"],
  REJECTED: ["SCREENING"],
  HIRED: [],
};

const STAGE_STYLES: Record<StageName, string> = {
  NEW: "bg-slate-800 text-slate-300 border-slate-700",
  SCREENING: "bg-cyan-500/15 text-cyan-300 border-cyan-500/40",
  INTERVIEW: "bg-indigo-500/20 text-indigo-300 border-indigo-500/40",
  OFFER: "bg-amber-500/20 text-amber-300 border-amber-500/40",
  HIRED: "bg-emerald-500/20 text-emerald-300 border-emerald-500/40",
  REJECTED: "bg-rose-500/15 text-rose-300 border-rose-500/40",
};

function scoreColor(score: number): string {
  if (score >= 80) return "text-emerald-400";
  if (score >= 60) return "text-sky-400";
  if (score >= 45) return "text-amber-400";
  return "text-rose-400";
}

function decisionPill(decision: string | null | undefined): string {
  switch (decision) {
    case "STRONG_HIRE":
      return "bg-emerald-500/20 text-emerald-300 border-emerald-500/40";
    case "HIRE":
      return "bg-sky-500/20 text-sky-300 border-sky-500/40";
    case "MAYBE":
      return "bg-amber-500/20 text-amber-300 border-amber-500/40";
    case "NO_HIRE":
      return "bg-rose-500/20 text-rose-300 border-rose-500/40";
    default:
      return "bg-slate-800 text-slate-400 border-slate-700";
  }
}

export default function HireLensWorkbench() {
  const [hydrated, setHydrated] = useState(false);
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<UserProfile | null>(null);
  const [sseConnected, setSseConnected] = useState(false);

  const [jobs, setJobs] = useState<Job[]>([]);
  const [selectedJobId, setSelectedJobId] = useState<number | null>(null);
  const [ranking, setRanking] = useState<RankingResponse | null>(null);
  const [searchInput, setSearchInput] = useState("");
  const [appliedQuery, setAppliedQuery] = useState("");
  const [stageFilter, setStageFilter] = useState<string>("ALL");
  const [blindMode, setBlindMode] = useState(false);

  const [selectedCandidateId, setSelectedCandidateId] = useState<number | null>(
    null
  );
  const [detail, setDetail] = useState<CandidateDetailResponse | null>(null);
  const [activeTab, setActiveTab] = useState<
    "evidence" | "interview" | "compare" | "eval"
  >("evidence");
  const [activeSkillFilter, setActiveSkillFilter] = useState<string | null>(
    null
  );

  // Compare, Weights, Eval & Audit
  const [compareIds, setCompareIds] = useState<number[]>([]);
  const [comparison, setComparison] = useState<CompareResponse | null>(null);
  const [compareLoading, setCompareLoading] = useState(false);
  const [showWeightTuner, setShowWeightTuner] = useState(false);
  const [weightDraft, setWeightDraft] = useState<ScoringWeights>({
    must_have: 45,
    hybrid_rrf: 25,
    experience: 15,
    nice_to_have: 15,
  });
  const [evalRuns, setEvalRuns] = useState<EvalRun[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLogEntry[]>([]);

  const [showUploadModal, setShowUploadModal] = useState(false);
  const [showCreateJobModal, setShowCreateJobModal] = useState(false);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setToken(getStoredToken());
    setUser(getStoredUser());
    setHydrated(true);
  }, []);

  const handleLogout = useCallback(() => {
    clearAuthSession();
    setToken(null);
    setUser(null);
    setJobs([]);
    setRanking(null);
    setDetail(null);
    setCompareIds([]);
    setComparison(null);
    setEvalRuns([]);
    setAuditLogs([]);
    setSseConnected(false);
    setError(null);
    setNotice(null);
  }, []);

  const loadJobs = useCallback(async (preferredJobId?: number) => {
    const list = await fetchJobs();
    setJobs(list);
    if (preferredJobId) {
      setSelectedJobId(preferredJobId);
    } else if (list.length > 0) {
      setSelectedJobId((prev) => prev ?? list[0].id);
    }
  }, []);

  const loadGovernanceData = useCallback(async () => {
    if (!user) return;
    try {
      if (roleAtLeast(user.role, "HIRING_MANAGER")) {
        const [runs, logs] = await Promise.all([fetchEvalRuns(), fetchAuditLogs()]);
        setEvalRuns(runs);
        setAuditLogs(logs);
      } else {
        const runs = await fetchEvalRuns();
        setEvalRuns(runs);
        setAuditLogs([]);
      }
    } catch {
      // non-fatal background refresh
    }
  }, [user]);

  const loadRanking = useCallback(
    async (
      jobId: number,
      query: string,
      blind: boolean,
      stage: string,
      preferredCandidateId?: number
    ) => {
      const data = await fetchJobRanking(jobId, { query, blind, stage });
      setRanking(data);
      setWeightDraft(data.job.weights);
      if (preferredCandidateId) {
        setSelectedCandidateId(preferredCandidateId);
      } else if (data.candidates.length > 0) {
        setSelectedCandidateId((prev) =>
          prev && data.candidates.some((c) => c.id === prev)
            ? prev
            : data.candidates[0].id
        );
      } else {
        setSelectedCandidateId(null);
        setDetail(null);
      }
    },
    []
  );

  const loadDetail = useCallback(async (candidateId: number, blind: boolean) => {
    const d = await fetchCandidateDetail(candidateId, blind);
    setDetail(d);
    setActiveSkillFilter(null);
  }, []);

  useEffect(() => {
    if (!token || !user) return;
    (async () => {
      try {
        setLoading(true);
        await Promise.all([loadJobs(), loadGovernanceData()]);
        setError(null);
      } catch (e) {
        const msg = e instanceof Error ? e.message : "Unable to reach HireLens API";
        if (msg.toLowerCase().includes("jwt") || msg.toLowerCase().includes("token")) {
          handleLogout();
        } else {
          setError(msg);
        }
      } finally {
        setLoading(false);
      }
    })();
  }, [token, user, loadJobs, loadGovernanceData, handleLogout]);

  useEffect(() => {
    if (!token || !selectedJobId) return;
    loadRanking(selectedJobId, appliedQuery, blindMode, stageFilter).catch((e) =>
      setError(e instanceof Error ? e.message : "Failed to load rankings")
    );
  }, [token, selectedJobId, appliedQuery, blindMode, stageFilter, loadRanking]);

  useEffect(() => {
    if (!token || !selectedCandidateId) return;
    loadDetail(selectedCandidateId, blindMode).catch((e) =>
      setError(e instanceof Error ? e.message : "Failed to load candidate")
    );
  }, [token, selectedCandidateId, blindMode, loadDetail]);

  useEffect(() => {
    if (!token || !selectedJobId || compareIds.length < 2) {
      setComparison(null);
      return;
    }
    setCompareLoading(true);
    compareCandidates(selectedJobId, compareIds, blindMode)
      .then((res) => setComparison(res))
      .catch((e) =>
        setError(e instanceof Error ? e.message : "Failed to compare candidates")
      )
      .finally(() => setCompareLoading(false));
  }, [token, selectedJobId, compareIds, blindMode]);

  // Live FastAPI SSE stream
  useEffect(() => {
    if (!token || !user || typeof EventSource === "undefined") return;
    const es = new EventSource(buildSseUrl(token));
    es.addEventListener("connected", () => setSseConnected(true));
    es.addEventListener("hirelens_event", () => {
      void loadGovernanceData();
      if (selectedJobId) {
        void loadRanking(selectedJobId, appliedQuery, blindMode, stageFilter);
      }
    });
    es.onerror = () => setSseConnected(false);
    return () => {
      es.close();
      setSseConnected(false);
    };
  }, [
    token,
    user,
    selectedJobId,
    appliedQuery,
    blindMode,
    stageFilter,
    loadGovernanceData,
    loadRanking,
  ]);

  if (!hydrated) {
    return (
      <div className="min-h-screen bg-slate-950 text-slate-400 flex items-center justify-center text-xs">
        Initializing HireLens v2.0...
      </div>
    );
  }

  if (!token || !user) {
    return (
      <AuthGate
        onAuthenticated={(newToken, newUser) => {
          setToken(newToken);
          setUser(newUser);
        }}
      />
    );
  }

  const canRecruit = roleAtLeast(user.role, "RECRUITER");
  const isManager = roleAtLeast(user.role, "HIRING_MANAGER");

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setAppliedQuery(searchInput);
  };

  const clearSearch = () => {
    setSearchInput("");
    setAppliedQuery("");
  };

  const toggleCompare = (candidateId: number) => {
    setCompareIds((prev) => {
      if (prev.includes(candidateId)) return prev.filter((id) => id !== candidateId);
      if (prev.length >= 4) return prev;
      return [...prev, candidateId];
    });
  };

  const handleStageTransition = async (candidateId: number, toStage: StageName) => {
    setBusy(true);
    setError(null);
    try {
      await transitionCandidateStage(
        candidateId,
        toStage,
        `Stage updated to ${toStage} via Workbench`
      );
      setNotice(`Candidate moved to stage ${toStage}`);
      if (selectedJobId) {
        await loadRanking(selectedJobId, appliedQuery, blindMode, stageFilter, candidateId);
      }
      await loadDetail(candidateId, blindMode);
      await loadGovernanceData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Stage transition failed");
    } finally {
      setBusy(false);
    }
  };

  const handleSaveWeights = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedJobId) return;
    setBusy(true);
    setError(null);
    try {
      await updateJobWeights(selectedJobId, weightDraft);
      setNotice(
        `Scoring weights updated (${weightDraft.must_have}/${weightDraft.hybrid_rrf}/${weightDraft.experience}/${weightDraft.nice_to_have})`
      );
      await loadRanking(selectedJobId, appliedQuery, blindMode, stageFilter);
      if (selectedCandidateId) {
        await loadDetail(selectedCandidateId, blindMode);
      }
      await loadGovernanceData();
      setShowWeightTuner(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update scoring weights");
    } finally {
      setBusy(false);
    }
  };

  const handleRunEval = async () => {
    setBusy(true);
    setError(null);
    try {
      const run = await runEvalBenchmark();
      setNotice(
        `AI Eval #${run.id} passed=${run.passed_quality_gate}: Hybrid MRR ${run.hybrid_mrr.toFixed(3)}, Recall@3 ${(run.hybrid_recall_at_3 * 100).toFixed(1)}%`
      );
      await loadGovernanceData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Eval benchmark failed");
    } finally {
      setBusy(false);
    }
  };

  const handleExportCsv = async () => {
    if (!ranking) return;
    try {
      await downloadShortlistCsv(ranking.job.id, ranking.job.slug, blindMode);
      setNotice(`Exported ${blindMode ? "blind " : ""}shortlist CSV for ${ranking.job.title}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "CSV export failed");
    }
  };

  const weightSum =
    Number(weightDraft.must_have) +
    Number(weightDraft.hybrid_rrf) +
    Number(weightDraft.experience) +
    Number(weightDraft.nice_to_have);

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      {/* Top Navigation & Telemetry Header */}
      <header className="sticky top-0 z-30 border-b border-slate-800/80 bg-slate-950/90 backdrop-blur-md">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-5 py-3">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-cyan-500 shadow-lg shadow-indigo-500/20">
              <FileSearch className="h-5 w-5 text-white" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="text-base font-bold tracking-tight text-white">
                  HireLens
                </h1>
                <span className="rounded-full border border-indigo-500/40 bg-indigo-500/15 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-indigo-300">
                  v2.0 · pgvector RRF
                </span>
                <span
                  data-testid="sse-status"
                  className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 font-mono text-[10px] ${
                    sseConnected
                      ? "border border-emerald-500/40 bg-emerald-500/15 text-emerald-300"
                      : "bg-slate-800 text-slate-400"
                  }`}
                >
                  <Radio className="h-2.5 w-2.5" />
                  {sseConnected ? "LIVE SSE" : "SYNC"}
                </span>
              </div>
              <p className="text-[11px] text-slate-400">
                Explainable Hybrid ATS · Blind PII Redaction · Golden-Set AI Eval
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              data-testid="blind-mode-toggle"
              onClick={() => setBlindMode((v) => !v)}
              className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-semibold transition ${
                blindMode
                  ? "border-amber-400 bg-amber-500/20 text-amber-200"
                  : "border-slate-700 bg-slate-900 text-slate-300 hover:bg-slate-800"
              }`}
            >
              <EyeOff className="h-3.5 w-3.5" />
              {blindMode ? "Blind Screening: ON" : "Blind Screening"}
            </button>

            <button
              type="button"
              data-testid="new-job-btn"
              disabled={!canRecruit}
              onClick={() => setShowCreateJobModal(true)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-800 disabled:opacity-40"
            >
              {canRecruit ? <Plus className="h-3.5 w-3.5 text-indigo-400" /> : <Lock className="h-3.5 w-3.5" />}
              New Job
            </button>

            {ranking && (
              <button
                type="button"
                data-testid="upload-cv-btn"
                disabled={!canRecruit}
                onClick={() => setShowUploadModal(true)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-indigo-500 disabled:opacity-40"
              >
                {canRecruit ? <FileUp className="h-3.5 w-3.5" /> : <Lock className="h-3.5 w-3.5" />}
                Upload CV
              </button>
            )}

            <div className="rounded-lg border border-slate-800 bg-slate-900 px-2.5 py-1.5 text-xs">
              <span className="text-slate-300 font-medium">{user.full_name}</span>
              <span
                data-testid="user-role-badge"
                className="ml-2 rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] font-bold text-emerald-300"
              >
                {user.role}
              </span>
            </div>

            <button
              type="button"
              data-testid="sign-out-btn"
              onClick={handleLogout}
              className="inline-flex items-center gap-1 rounded-lg border border-rose-500/40 bg-rose-950/30 px-2.5 py-1.5 text-xs text-rose-200 hover:bg-rose-950/60"
            >
              <LogOut className="h-3.5 w-3.5" /> Switch Role
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-4 px-5 py-5">
        {error && (
          <div
            data-testid="error-banner"
            className="flex items-center gap-2 rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-xs text-rose-300"
          >
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}
        {notice && (
          <div
            data-testid="notice-banner"
            className="flex items-center gap-2 rounded-xl border border-emerald-500/40 bg-emerald-500/10 px-4 py-3 font-mono text-xs text-emerald-300"
          >
            <CheckCircle2 className="h-4 w-4 shrink-0" />
            <span>{notice}</span>
          </div>
        )}

        {/* Job Selector Strip */}
        <section className="flex flex-wrap items-center gap-2.5">
          {jobs.map((job) => {
            const active = job.id === selectedJobId;
            return (
              <button
                key={job.id}
                type="button"
                onClick={() => {
                  setSelectedJobId(job.id);
                  setSearchInput("");
                  setAppliedQuery("");
                  setStageFilter("ALL");
                  setCompareIds([]);
                }}
                className={`flex items-center gap-2.5 rounded-xl border px-3.5 py-2.5 text-left transition ${
                  active
                    ? "border-indigo-500/70 bg-indigo-500/15 text-white shadow-sm shadow-indigo-500/10"
                    : "border-slate-800 bg-slate-900/60 text-slate-300 hover:border-slate-700 hover:bg-slate-900"
                }`}
              >
                <Briefcase
                  className={`h-4 w-4 shrink-0 ${
                    active ? "text-indigo-400" : "text-slate-500"
                  }`}
                />
                <div>
                  <div className="text-xs font-semibold">{job.title}</div>
                  <div className="text-[11px] text-slate-400">
                    {job.department} • Min {job.min_years}y •{" "}
                    {job.candidate_count ?? 0} candidates
                  </div>
                </div>
              </button>
            );
          })}
        </section>

        {/* Active Job Criteria, Weight Tuner & Hybrid RRF Search Bar */}
        {ranking && (
          <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 space-y-3">
            <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
              <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                <span className="font-semibold text-slate-400">Must-Have:</span>
                {ranking.job.must_have_skills.map((s) => (
                  <span
                    key={s}
                    className="rounded-md border border-indigo-500/30 bg-indigo-500/15 px-2 py-0.5 font-medium text-indigo-200"
                  >
                    {s}
                  </span>
                ))}
                <button
                  type="button"
                  data-testid="toggle-weight-tuner-btn"
                  disabled={!isManager}
                  onClick={() => setShowWeightTuner((v) => !v)}
                  className="ml-2 inline-flex items-center gap-1 rounded-md border border-slate-700 bg-slate-950 px-2 py-0.5 text-[11px] text-cyan-300 hover:bg-slate-800 disabled:opacity-40"
                >
                  {isManager ? <SlidersHorizontal className="h-3 w-3" /> : <Lock className="h-3 w-3" />}
                  Weights ({ranking.job.weights.must_have}/{ranking.job.weights.hybrid_rrf}/
                  {ranking.job.weights.experience}/{ranking.job.weights.nice_to_have})
                </button>
              </div>

              <form
                onSubmit={handleSearchSubmit}
                className="flex w-full items-center gap-2 lg:w-96"
              >
                <div className="relative flex-1">
                  <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-500" />
                  <input
                    data-testid="hybrid-search-input"
                    value={searchInput}
                    onChange={(e) => setSearchInput(e.target.value)}
                    placeholder="Hybrid RRF search (e.g. 'gRPC p99 latency' or 'pgvector')..."
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 py-1.5 pl-9 pr-3 text-xs text-white placeholder-slate-500 focus:border-indigo-500 focus:outline-none"
                  />
                </div>
                <button
                  type="submit"
                  className="rounded-lg bg-slate-800 px-3 py-1.5 text-xs font-semibold text-slate-200 hover:bg-slate-700"
                >
                  Search
                </button>
                {appliedQuery && (
                  <button
                    type="button"
                    onClick={clearSearch}
                    className="rounded-lg border border-slate-700 px-2.5 py-1.5 text-xs text-slate-400 hover:text-white"
                  >
                    Reset
                  </button>
                )}
              </form>
            </div>

            {showWeightTuner && isManager && (
              <form
                onSubmit={(e) => void handleSaveWeights(e)}
                data-testid="weight-tuner-form"
                className="rounded-xl border border-cyan-500/30 bg-slate-950/80 p-3 flex flex-wrap items-end gap-3 text-xs"
              >
                {(
                  [
                    ["must_have", "Must-Have %"],
                    ["hybrid_rrf", "Hybrid RRF %"],
                    ["experience", "Experience %"],
                    ["nice_to_have", "Nice-to-Have %"],
                  ] as const
                ).map(([key, label]) => (
                  <div key={key} className="w-28">
                    <label className="block text-[10px] text-slate-400 mb-1">{label}</label>
                    <input
                      data-testid={`weight-input-${key}`}
                      type="number"
                      min={0}
                      max={100}
                      value={weightDraft[key]}
                      onChange={(e) =>
                        setWeightDraft((prev) => ({
                          ...prev,
                          [key]: Number(e.target.value),
                        }))
                      }
                      className="w-full rounded border border-slate-700 bg-slate-900 px-2 py-1 font-mono text-white"
                    />
                  </div>
                ))}
                <div className="text-[11px] font-mono pb-1">
                  Sum:{" "}
                  <span
                    className={
                      Math.abs(weightSum - 100) < 0.05
                        ? "text-emerald-400 font-bold"
                        : "text-rose-400 font-bold"
                    }
                  >
                    {weightSum}%
                  </span>
                </div>
                <button
                  type="submit"
                  data-testid="save-weights-btn"
                  disabled={busy || Math.abs(weightSum - 100) > 0.05}
                  className="rounded-lg bg-cyan-500 px-3 py-1.5 text-xs font-bold text-slate-950 hover:bg-cyan-400 disabled:opacity-40"
                >
                  Apply Weights
                </button>
              </form>
            )}

            {/* ATS Stage Filter Pills */}
            <div className="flex flex-wrap items-center gap-1.5 pt-1 border-t border-slate-800/80">
              {["ALL", "NEW", "SCREENING", "INTERVIEW", "OFFER", "HIRED", "REJECTED"].map(
                (st) => {
                  const cnt =
                    st === "ALL"
                      ? Object.values(ranking.stage_counts).reduce((a, b) => a + b, 0)
                      : ranking.stage_counts[st] ?? 0;
                  return (
                    <button
                      key={st}
                      type="button"
                      data-testid={`stage-filter-${st}`}
                      onClick={() => setStageFilter(st)}
                      className={`rounded-md px-2.5 py-1 font-mono text-[10px] font-semibold transition ${
                        stageFilter === st
                          ? "bg-indigo-600 text-white"
                          : "bg-slate-950 text-slate-400 border border-slate-800 hover:text-slate-200"
                      }`}
                    >
                      {st} ({cnt})
                    </button>
                  );
                }
              )}
            </div>
          </section>
        )}

        {/* Split-Pane Leaderboard + Candidate Inspector */}
        {loading ? (
          <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-12 text-center text-sm text-slate-400">
            Loading PostgreSQL FTS + pgvector HNSW rankings...
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
            {/* Left Column: Ranked Pipeline */}
            <aside className="space-y-3 lg:col-span-5">
              <div className="flex items-center justify-between px-1">
                <h2 className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-slate-400">
                  <Database className="h-3.5 w-3.5 text-cyan-400" />
                  Ranked Pipeline ({ranking?.candidates.length ?? 0})
                </h2>
                <span className="text-[11px] text-slate-500">
                  {blindMode ? "BLIND PII SCRUBBED" : `RRF k=${ranking?.rrf_k ?? 60}`}
                </span>
              </div>

              <div className="space-y-2.5">
                {ranking?.candidates.map((cand) => {
                  const selected = cand.id === selectedCandidateId;
                  const checked = compareIds.includes(cand.id);
                  const mustTotal =
                    cand.matched_must_have.length + cand.missing_must_have.length;
                  return (
                    <div
                      key={cand.id}
                      data-testid={`candidate-card-${cand.id}`}
                      className={`rounded-xl border p-4 transition ${
                        selected
                          ? "border-indigo-500/80 bg-slate-900 shadow-lg shadow-indigo-500/10"
                          : "border-slate-800 bg-slate-900/50 hover:border-slate-700 hover:bg-slate-900/80"
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <button
                          type="button"
                          onClick={() => setSelectedCandidateId(cand.id)}
                          className="min-w-0 flex-1 text-left"
                        >
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-md bg-slate-800 text-[11px] font-bold text-slate-300">
                              #{cand.rank}
                            </span>
                            <span
                              data-testid={`candidate-name-${cand.id}`}
                              className="truncate text-sm font-bold text-white"
                            >
                              {cand.full_name}
                            </span>
                            <span
                              className={`rounded border px-1.5 py-0.5 font-mono text-[9px] font-bold ${
                                STAGE_STYLES[cand.stage] || STAGE_STYLES.NEW
                              }`}
                            >
                              {cand.stage}
                            </span>
                          </div>
                          <div className="mt-1 truncate text-[11px] text-slate-400">
                            {cand.years_experience.toFixed(1)} yrs • {cand.email}
                          </div>
                        </button>

                        <div className="text-right shrink-0">
                          <div
                            className={`text-xl font-extrabold leading-none ${scoreColor(
                              cand.composite_score
                            )}`}
                          >
                            {cand.composite_score.toFixed(1)}
                          </div>
                          <label className="mt-1.5 inline-flex items-center gap-1 text-[10px] text-slate-400 cursor-pointer">
                            <input
                              type="checkbox"
                              data-testid={`compare-check-${cand.id}`}
                              checked={checked}
                              onChange={() => toggleCompare(cand.id)}
                              className="rounded border-slate-700"
                            />
                            Compare
                          </label>
                        </div>
                      </div>

                      <div className="mt-2.5 flex flex-wrap items-center gap-1.5 text-[10px]">
                        <span className="rounded bg-slate-950 px-2 py-0.5 text-cyan-300 ring-1 ring-slate-800">
                          FTS #{cand.retrieval.fts_rank}
                        </span>
                        <span className="rounded bg-slate-950 px-2 py-0.5 text-indigo-300 ring-1 ring-slate-800">
                          Vec #{cand.retrieval.vector_rank} (cos{" "}
                          {cand.retrieval.cosine_similarity.toFixed(2)})
                        </span>
                        <span className="rounded bg-slate-950 px-2 py-0.5 text-slate-300 ring-1 ring-slate-800">
                          Must {cand.matched_must_have.length}/{mustTotal}
                        </span>
                        {cand.latest_interview?.decision && (
                          <span
                            className={`rounded border px-2 py-0.5 font-semibold ${decisionPill(
                              cand.latest_interview.decision
                            )}`}
                          >
                            {cand.latest_interview.decision.replace("_", " ")}
                          </span>
                        )}
                      </div>

                      {cand.missing_must_have.length > 0 && (
                        <div className="mt-2 flex flex-wrap gap-1">
                          {cand.missing_must_have.map((gap) => (
                            <span
                              key={gap}
                              className="inline-flex items-center gap-1 rounded bg-rose-500/10 px-1.5 py-0.5 text-[10px] text-rose-300"
                            >
                              <XCircle className="h-2.5 w-2.5" />
                              Gap: {gap}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  );
                })}

                {ranking && ranking.candidates.length === 0 && (
                  <div className="rounded-xl border border-dashed border-slate-800 p-8 text-center text-xs text-slate-400">
                    No candidates match the active filter.
                  </div>
                )}
              </div>
            </aside>

            {/* Right Column: 4-Tab Workbench */}
            <section className="lg:col-span-7">
              <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-5 space-y-5">
                {/* Workspace Tabs */}
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-3">
                  <div className="flex flex-wrap rounded-lg border border-slate-800 bg-slate-950 p-1 gap-1">
                    {(
                      [
                        { id: "evidence", label: "Evidence", icon: Layers },
                        { id: "interview", label: "Rubric Interview", icon: ClipboardCheck },
                        {
                          id: "compare",
                          label: `Compare (${compareIds.length})`,
                          icon: Columns3,
                        },
                        { id: "eval", label: "AI Eval & Audit", icon: FlaskConical },
                      ] as const
                    ).map((t) => {
                      const Icon = t.icon;
                      return (
                        <button
                          key={t.id}
                          type="button"
                          data-testid={`tab-${t.id}`}
                          onClick={() => setActiveTab(t.id)}
                          className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                            activeTab === t.id
                              ? "bg-indigo-600 text-white"
                              : "text-slate-400 hover:text-white"
                          }`}
                        >
                          <Icon className="h-3.5 w-3.5" />
                          {t.label}
                        </button>
                      );
                    })}
                  </div>
                </div>

                {activeTab === "compare" ? (
                  <ComparePanel
                    comparison={comparison}
                    selectedCount={compareIds.length}
                    loading={compareLoading}
                  />
                ) : activeTab === "eval" ? (
                  <EvalAuditPanel
                    role={user.role}
                    evalRuns={evalRuns}
                    auditLogs={auditLogs}
                    busy={busy}
                    blindMode={blindMode}
                    onRunEval={() => void handleRunEval()}
                    onExportCsv={() => void handleExportCsv()}
                  />
                ) : !detail ? (
                  <div className="flex min-h-[380px] flex-col items-center justify-center rounded-2xl border border-dashed border-slate-800 bg-slate-950/30 p-10 text-center">
                    <Sparkles className="h-8 w-8 text-indigo-400/60" />
                    <p className="mt-3 text-sm font-medium text-slate-300">
                      Select a candidate to inspect verbatim CV citations &amp; run rubric screening
                    </p>
                  </div>
                ) : (
                  <>
                    {/* Candidate Header + ATS Stage FSM Controls */}
                    <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-800 pb-4">
                      <div>
                        <div className="flex flex-wrap items-center gap-2">
                          <h2
                            data-testid="detail-candidate-name"
                            className="text-lg font-bold text-white"
                          >
                            {detail.candidate.full_name}
                          </h2>
                          <span
                            data-testid="detail-candidate-stage"
                            className={`rounded border px-2 py-0.5 font-mono text-[10px] font-bold ${
                              STAGE_STYLES[detail.candidate.stage]
                            }`}
                          >
                            {detail.candidate.stage}
                          </span>
                        </div>
                        <p className="text-xs text-slate-400 mt-0.5">
                          <span data-testid="detail-candidate-email">{detail.candidate.email}</span> •{" "}
                          {detail.candidate.years_experience.toFixed(1)} yrs verified •{" "}
                          {detail.candidate.extracted_skills.length} canonical skills
                        </p>
                      </div>

                      <div className="flex flex-wrap items-center gap-1.5">
                        {NEXT_STAGE_MAP[detail.candidate.stage].map((nextStage) => {
                          const requiresMgr = nextStage === "OFFER" || nextStage === "HIRED";
                          const allowed = requiresMgr ? isManager : canRecruit;
                          return (
                            <button
                              key={nextStage}
                              type="button"
                              data-testid={`transition-to-${nextStage}`}
                              disabled={busy || !allowed}
                              onClick={() =>
                                void handleStageTransition(detail.candidate.id, nextStage)
                              }
                              className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1.5 text-[11px] font-semibold transition disabled:opacity-40 ${
                                nextStage === "REJECTED"
                                  ? "border-rose-500/40 bg-rose-500/10 text-rose-300 hover:bg-rose-500/20"
                                  : "border-emerald-500/40 bg-emerald-500/15 text-emerald-200 hover:bg-emerald-500/25"
                              }`}
                            >
                              {!allowed && <Lock className="h-3 w-3" />}
                              Move → {nextStage}
                            </button>
                          );
                        })}
                      </div>
                    </div>

                    {activeTab === "evidence" ? (
                      <div className="space-y-5">
                        {/* 4-Factor Score Breakdown */}
                        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                          {(
                            [
                              [
                                `Must-Have (${detail.job.weights.must_have}%)`,
                                detail.candidate.ranking.breakdown.must_have_score,
                                "bg-indigo-500",
                              ],
                              [
                                `Hybrid RRF (${detail.job.weights.hybrid_rrf}%)`,
                                detail.candidate.ranking.breakdown.hybrid_rrf_score,
                                "bg-cyan-500",
                              ],
                              [
                                `Experience (${detail.job.weights.experience}%)`,
                                detail.candidate.ranking.breakdown.experience_score,
                                "bg-emerald-500",
                              ],
                              [
                                `Nice-to-Have (${detail.job.weights.nice_to_have}%)`,
                                detail.candidate.ranking.breakdown.nice_to_have_score,
                                "bg-violet-500",
                              ],
                            ] as const
                          ).map(([label, score, barColor]) => (
                            <div
                              key={label}
                              className="rounded-xl border border-slate-800 bg-slate-950/70 p-3"
                            >
                              <div className="text-[11px] text-slate-400">{label}</div>
                              <div className="mt-1 text-lg font-bold text-white">
                                {score.toFixed(1)}%
                              </div>
                              <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
                                <div
                                  className={`h-full rounded-full ${barColor}`}
                                  style={{ width: `${Math.min(100, score)}%` }}
                                />
                              </div>
                            </div>
                          ))}
                        </div>

                        {detail.candidate.ranking.missing_must_have.length > 0 ? (
                          <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-3.5">
                            <div className="flex items-center gap-2 text-xs font-semibold text-amber-300">
                              <AlertCircle className="h-4 w-4 shrink-0" />
                              Missing Must-Have Skills (auto-probed in Rubric Interview):
                            </div>
                            <div className="mt-2 flex flex-wrap gap-1.5">
                              {detail.candidate.ranking.missing_must_have.map((skill) => (
                                <span
                                  key={skill}
                                  className="rounded-md border border-amber-500/40 bg-amber-500/15 px-2 py-0.5 text-xs font-medium text-amber-200"
                                >
                                  {skill}
                                </span>
                              ))}
                            </div>
                          </div>
                        ) : (
                          <div className="flex items-center gap-2 rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3 text-xs font-medium text-emerald-300">
                            <UserCheck className="h-4 w-4 shrink-0" />
                            100% Must-Have Skill Coverage — zero mandatory skill gaps detected.
                          </div>
                        )}

                        {/* Verbatim Skill Evidence Selector */}
                        <div>
                          <div className="flex items-center justify-between">
                            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-400">
                              Verbatim CV Skill Citations
                            </h3>
                            {activeSkillFilter && (
                              <button
                                type="button"
                                onClick={() => setActiveSkillFilter(null)}
                                className="text-[11px] font-medium text-indigo-400 hover:text-indigo-300"
                              >
                                Show all highlights
                              </button>
                            )}
                          </div>
                          <div className="mt-2.5 flex flex-wrap gap-1.5">
                            {detail.candidate.extracted_skills.map((skill) => {
                              const isMust =
                                detail.candidate.ranking.matched_must_have.includes(skill);
                              const isActive = activeSkillFilter === skill;
                              return (
                                <button
                                  key={skill}
                                  type="button"
                                  onClick={() =>
                                    setActiveSkillFilter(isActive ? null : skill)
                                  }
                                  className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1 text-xs font-medium transition ${
                                    isActive
                                      ? "border-indigo-400 bg-indigo-600 text-white"
                                      : isMust
                                        ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300 hover:bg-emerald-500/20"
                                        : "border-slate-700 bg-slate-800/80 text-slate-300 hover:bg-slate-800"
                                  }`}
                                >
                                  {isMust && <CheckCircle2 className="h-3 w-3 shrink-0" />}
                                  {skill}
                                </button>
                              );
                            })}
                          </div>
                        </div>

                        {/* Highlighted Resume Viewer */}
                        <div>
                          <h3 className="mb-2 text-xs font-bold uppercase tracking-wider text-slate-400">
                            {blindMode
                              ? "Blind-Redacted Resume with Exact Verbatim Offsets"
                              : "Source Resume with Exact Offset Highlights"}
                          </h3>
                          <ResumeHighlighter
                            resumeText={detail.candidate.resume_text}
                            evidenceMap={detail.candidate.evidence_map}
                            activeSkill={activeSkillFilter}
                          />
                        </div>

                        {/* ATS Stage History */}
                        {detail.stage_history.length > 0 && (
                          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5 space-y-2">
                            <h3 className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
                              ATS Stage Transition History
                            </h3>
                            {detail.stage_history.map((h) => (
                              <div
                                key={h.id}
                                className="flex flex-wrap items-center justify-between gap-2 text-xs font-mono text-slate-300"
                              >
                                <span>
                                  {h.from_stage} →{" "}
                                  <strong className="text-emerald-300">{h.to_stage}</strong>{" "}
                                  {h.note && <span className="text-slate-400">({h.note})</span>}
                                </span>
                                <span className="text-[10px] text-slate-500">{h.actor_email}</span>
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    ) : (
                      <RubricInterviewPanel
                        candidateId={detail.candidate.id}
                        candidateName={detail.candidate.full_name}
                        interviews={detail.interviews}
                        onInterviewUpdated={async () => {
                          await loadDetail(detail.candidate.id, blindMode);
                          if (selectedJobId) {
                            await loadRanking(
                              selectedJobId,
                              appliedQuery,
                              blindMode,
                              stageFilter,
                              detail.candidate.id
                            );
                          }
                          await loadGovernanceData();
                        }}
                      />
                    )}
                  </>
                )}
              </div>
            </section>
          </div>
        )}
      </main>

      {showUploadModal && ranking && (
        <UploadCandidateModal
          jobId={ranking.job.id}
          jobTitle={ranking.job.title}
          onClose={() => setShowUploadModal(false)}
          onCreated={async (newCandId) => {
            await loadJobs(ranking.job.id);
            await loadRanking(
              ranking.job.id,
              appliedQuery,
              blindMode,
              "ALL",
              newCandId
            );
            setStageFilter("ALL");
            await loadDetail(newCandId, blindMode);
            await loadGovernanceData();
            setNotice("Candidate CV indexed into pgvector HNSW & ranked");
          }}
        />
      )}

      {showCreateJobModal && (
        <CreateJobModal
          onClose={() => setShowCreateJobModal(false)}
          onCreated={async (newJobId) => {
            await loadJobs(newJobId);
            setSearchInput("");
            setAppliedQuery("");
            setStageFilter("ALL");
            setCompareIds([]);
            await loadGovernanceData();
            setNotice("Created new job requisition & generated 384d JD embedding");
          }}
        />
      )}
    </div>
  );
}
