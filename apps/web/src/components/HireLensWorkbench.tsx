"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  Briefcase,
  CheckCircle2,
  ClipboardCheck,
  Database,
  FileSearch,
  FileUp,
  Layers,
  Plus,
  Search,
  Sparkles,
  UserCheck,
  XCircle,
} from "lucide-react";
import { fetchCandidateDetail, fetchJobRanking, fetchJobs } from "@/lib/api";
import type {
  CandidateDetailResponse,
  Job,
  RankingResponse,
} from "@/lib/types";
import { CreateJobModal, UploadCandidateModal } from "./CandidateModals";
import ResumeHighlighter from "./ResumeHighlighter";
import RubricInterviewPanel from "./RubricInterviewPanel";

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
  const [jobs, setJobs] = useState<Job[]>([]);
  const [selectedJobId, setSelectedJobId] = useState<number | null>(null);
  const [ranking, setRanking] = useState<RankingResponse | null>(null);
  const [searchInput, setSearchInput] = useState("");
  const [appliedQuery, setAppliedQuery] = useState("");

  const [selectedCandidateId, setSelectedCandidateId] = useState<number | null>(
    null
  );
  const [detail, setDetail] = useState<CandidateDetailResponse | null>(null);
  const [activeTab, setActiveTab] = useState<"evidence" | "interview">(
    "evidence"
  );
  const [activeSkillFilter, setActiveSkillFilter] = useState<string | null>(
    null
  );

  const [showUploadModal, setShowUploadModal] = useState(false);
  const [showCreateJobModal, setShowCreateJobModal] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadJobs = useCallback(async (preferredJobId?: number) => {
    const list = await fetchJobs();
    setJobs(list);
    if (preferredJobId) {
      setSelectedJobId(preferredJobId);
    } else if (list.length > 0) {
      setSelectedJobId((prev) => prev ?? list[0].id);
    }
  }, []);

  const loadRanking = useCallback(
    async (jobId: number, query: string, preferredCandidateId?: number) => {
      const data = await fetchJobRanking(jobId, query);
      setRanking(data);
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

  const loadDetail = useCallback(async (candidateId: number) => {
    const d = await fetchCandidateDetail(candidateId);
    setDetail(d);
    setActiveSkillFilter(null);
  }, []);

  useEffect(() => {
    (async () => {
      try {
        setLoading(true);
        await loadJobs();
      } catch (e) {
        setError(e instanceof Error ? e.message : "Unable to reach HireLens API");
      } finally {
        setLoading(false);
      }
    })();
  }, [loadJobs]);

  useEffect(() => {
    if (!selectedJobId) return;
    loadRanking(selectedJobId, appliedQuery).catch((e) =>
      setError(e instanceof Error ? e.message : "Failed to load rankings")
    );
  }, [selectedJobId, appliedQuery, loadRanking]);

  useEffect(() => {
    if (!selectedCandidateId) return;
    loadDetail(selectedCandidateId).catch((e) =>
      setError(e instanceof Error ? e.message : "Failed to load candidate")
    );
  }, [selectedCandidateId, loadDetail]);

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setAppliedQuery(searchInput);
  };

  const clearSearch = () => {
    setSearchInput("");
    setAppliedQuery("");
  };

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      {/* Top Navigation & Telemetry Header */}
      <header className="sticky top-0 z-30 border-b border-slate-800/80 bg-slate-950/90 backdrop-blur-md">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-5 py-3.5">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-cyan-500 shadow-lg shadow-indigo-500/20">
              <FileSearch className="h-5 w-5 text-white" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-base font-bold tracking-tight text-white">
                  HireLens
                </h1>
                <span className="rounded-full border border-indigo-500/40 bg-indigo-500/15 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-indigo-300">
                  pgvector + FTS RRF
                </span>
              </div>
              <p className="text-xs text-slate-400">
                Explainable AI Resume Screening &amp; Anti-Fluff Rubric Interview ATS
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <button
              onClick={() => setShowCreateJobModal(true)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs font-medium text-slate-200 transition hover:border-slate-600 hover:bg-slate-800"
            >
              <Plus className="h-3.5 w-3.5 text-indigo-400" />
              New Job
            </button>
            {ranking && (
              <button
                onClick={() => setShowUploadModal(true)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white shadow-sm shadow-indigo-500/30 transition hover:bg-indigo-500"
              >
                <FileUp className="h-3.5 w-3.5" />
                Upload CV (PDF / Text)
              </button>
            )}
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-5 px-5 py-6">
        {error && (
          <div className="flex items-center gap-2 rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-xs text-rose-300">
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {/* Job Selector Strip */}
        <section className="flex flex-wrap items-center gap-2.5">
          {jobs.map((job) => {
            const active = job.id === selectedJobId;
            return (
              <button
                key={job.id}
                onClick={() => {
                  setSelectedJobId(job.id);
                  setSearchInput("");
                  setAppliedQuery("");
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

        {/* Active Job Criteria & Hybrid RRF Search Bar */}
        {ranking && (
          <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
            <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
              <div className="space-y-1.5">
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
                  {ranking.job.nice_to_have_skills.length > 0 && (
                    <>
                      <span className="ml-2 font-semibold text-slate-500">
                        Nice-to-Have:
                      </span>
                      {ranking.job.nice_to_have_skills.map((s) => (
                        <span
                          key={s}
                          className="rounded-md border border-slate-700 bg-slate-800/80 px-2 py-0.5 text-slate-300"
                        >
                          {s}
                        </span>
                      ))}
                    </>
                  )}
                </div>
              </div>

              <form
                onSubmit={handleSearchSubmit}
                className="flex w-full items-center gap-2 lg:w-96"
              >
                <div className="relative flex-1">
                  <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-500" />
                  <input
                    value={searchInput}
                    onChange={(e) => setSearchInput(e.target.value)}
                    placeholder="Hybrid RRF search (e.g. 'gRPC p99 latency' or 'pgvector')..."
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 py-2 pl-9 pr-3 text-xs text-white placeholder-slate-500 focus:border-indigo-500 focus:outline-none"
                  />
                </div>
                <button
                  type="submit"
                  className="rounded-lg bg-slate-800 px-3 py-2 text-xs font-semibold text-slate-200 hover:bg-slate-700"
                >
                  Search
                </button>
                {appliedQuery && (
                  <button
                    type="button"
                    onClick={clearSearch}
                    className="rounded-lg border border-slate-700 px-2.5 py-2 text-xs text-slate-400 hover:text-white"
                  >
                    Reset
                  </button>
                )}
              </form>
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
            {/* Left Column: Ranked Leaderboard */}
            <aside className="space-y-3 lg:col-span-5">
              <div className="flex items-center justify-between px-1">
                <h2 className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-slate-400">
                  <Database className="h-3.5 w-3.5 text-cyan-400" />
                  Ranked Pipeline ({ranking?.candidates.length ?? 0})
                </h2>
                <span className="text-[11px] text-slate-500">
                  {appliedQuery
                    ? `Query RRF (k=${ranking?.rrf_k ?? 60}): "${appliedQuery}"`
                    : `JD Hybrid RRF (k=${ranking?.rrf_k ?? 60})`}
                </span>
              </div>

              <div className="space-y-2.5">
                {ranking?.candidates.map((cand) => {
                  const selected = cand.id === selectedCandidateId;
                  const mustTotal =
                    cand.matched_must_have.length +
                    cand.missing_must_have.length;
                  return (
                    <button
                      key={cand.id}
                      onClick={() => setSelectedCandidateId(cand.id)}
                      className={`w-full rounded-xl border p-4 text-left transition ${
                        selected
                          ? "border-indigo-500/80 bg-slate-900 shadow-lg shadow-indigo-500/10"
                          : "border-slate-800 bg-slate-900/50 hover:border-slate-700 hover:bg-slate-900/80"
                      }`}
                    >
                      <div className="flex items-start justify-between gap-3">
                        <div className="min-w-0">
                          <div className="flex items-center gap-2">
                            <span className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-md bg-slate-800 text-[11px] font-bold text-slate-300">
                              #{cand.rank}
                            </span>
                            <span className="truncate text-sm font-bold text-white">
                              {cand.full_name}
                            </span>
                          </div>
                          <div className="mt-1 truncate text-[11px] text-slate-400">
                            {cand.years_experience.toFixed(1)} yrs exp •{" "}
                            {cand.source_filename}
                          </div>
                        </div>

                        <div className="text-right">
                          <div
                            className={`text-xl font-extrabold leading-none ${scoreColor(
                              cand.composite_score
                            )}`}
                          >
                            {cand.composite_score.toFixed(1)}
                          </div>
                          <div className="mt-0.5 text-[10px] uppercase tracking-wider text-slate-500">
                            Fit Score
                          </div>
                        </div>
                      </div>

                      {/* Transparent FTS + pgvector retrieval telemetry */}
                      <div className="mt-3 flex flex-wrap items-center gap-1.5 text-[10px]">
                        <span className="rounded bg-slate-950 px-2 py-0.5 text-cyan-300 ring-1 ring-slate-800">
                          FTS #{cand.retrieval.fts_rank}
                        </span>
                        <span className="rounded bg-slate-950 px-2 py-0.5 text-indigo-300 ring-1 ring-slate-800">
                          Vec #{cand.retrieval.vector_rank} (cos{" "}
                          {cand.retrieval.cosine_similarity.toFixed(2)})
                        </span>
                        <span className="rounded bg-slate-950 px-2 py-0.5 text-slate-300 ring-1 ring-slate-800">
                          Must-Have {cand.matched_must_have.length}/{mustTotal}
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
                        <div className="mt-2.5 flex flex-wrap gap-1">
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
                    </button>
                  );
                })}

                {ranking && ranking.candidates.length === 0 && (
                  <div className="rounded-xl border border-dashed border-slate-800 p-8 text-center text-xs text-slate-400">
                    No candidates for this job yet. Upload a PDF/TXT resume to evaluate.
                  </div>
                )}
              </div>
            </aside>

            {/* Right Column: Explainable Evidence & Rubric Interview Workbench */}
            <section className="lg:col-span-7">
              {!detail ? (
                <div className="flex h-full min-h-[420px] flex-col items-center justify-center rounded-2xl border border-dashed border-slate-800 bg-slate-900/30 p-10 text-center">
                  <Sparkles className="h-8 w-8 text-indigo-400/60" />
                  <p className="mt-3 text-sm font-medium text-slate-300">
                    Select a candidate to inspect verbatim CV citations &amp; run rubric screening
                  </p>
                </div>
              ) : (
                <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-5">
                  {/* Candidate Header */}
                  <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-800 pb-4">
                    <div>
                      <h2 className="text-lg font-bold text-white">
                        {detail.candidate.full_name}
                      </h2>
                      <p className="text-xs text-slate-400">
                        {detail.candidate.email} •{" "}
                        {detail.candidate.years_experience.toFixed(1)} years verified timeline •{" "}
                        {detail.candidate.extracted_skills.length} canonical skills extracted
                      </p>
                    </div>

                    <div className="flex rounded-lg border border-slate-800 bg-slate-950 p-1">
                      <button
                        onClick={() => setActiveTab("evidence")}
                        className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                          activeTab === "evidence"
                            ? "bg-indigo-600 text-white"
                            : "text-slate-400 hover:text-white"
                        }`}
                      >
                        <Layers className="h-3.5 w-3.5" />
                        Explainable Evidence
                      </button>
                      <button
                        onClick={() => setActiveTab("interview")}
                        className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                          activeTab === "interview"
                            ? "bg-indigo-600 text-white"
                            : "text-slate-400 hover:text-white"
                        }`}
                      >
                        <ClipboardCheck className="h-3.5 w-3.5" />
                        Rubric Interview
                      </button>
                    </div>
                  </div>

                  {activeTab === "evidence" ? (
                    <div className="mt-5 space-y-5">
                      {/* 4-Factor Transparent Score Breakdown */}
                      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                        {(
                          [
                            ["Must-Have (45%)", detail.candidate.ranking.breakdown.must_have_score, "bg-indigo-500"],
                            ["Hybrid RRF (25%)", detail.candidate.ranking.breakdown.hybrid_rrf_score, "bg-cyan-500"],
                            ["Experience (15%)", detail.candidate.ranking.breakdown.experience_score, "bg-emerald-500"],
                            ["Nice-to-Have (15%)", detail.candidate.ranking.breakdown.nice_to_have_score, "bg-violet-500"],
                          ] as const
                        ).map(([label, score, barColor]) => (
                          <div
                            key={label}
                            className="rounded-xl border border-slate-800 bg-slate-950/70 p-3"
                          >
                            <div className="text-[11px] text-slate-400">
                              {label}
                            </div>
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

                      {/* Missing Must-Have Gap Banner */}
                      {detail.candidate.ranking.missing_must_have.length > 0 ? (
                        <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-3.5">
                          <div className="flex items-center gap-2 text-xs font-semibold text-amber-300">
                            <AlertCircle className="h-4 w-4 shrink-0" />
                            Missing Must-Have Skills Detected (auto-probed in Rubric Interview):
                          </div>
                          <div className="mt-2 flex flex-wrap gap-1.5">
                            {detail.candidate.ranking.missing_must_have.map(
                              (skill) => (
                                <span
                                  key={skill}
                                  className="rounded-md border border-amber-500/40 bg-amber-500/15 px-2 py-0.5 text-xs font-medium text-amber-200"
                                >
                                  {skill}
                                </span>
                              )
                            )}
                          </div>
                        </div>
                      ) : (
                        <div className="flex items-center gap-2 rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3 text-xs font-medium text-emerald-300">
                          <UserCheck className="h-4 w-4 shrink-0" />
                          100% Must-Have Skill Coverage — zero mandatory skill gaps detected.
                        </div>
                      )}

                      {/* Clickable Verbatim Skill Evidence Selector */}
                      <div>
                        <div className="flex items-center justify-between">
                          <h3 className="text-xs font-bold uppercase tracking-wider text-slate-400">
                            Verbatim CV Skill Citations (click a skill to spotlight)
                          </h3>
                          {activeSkillFilter && (
                            <button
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
                              detail.candidate.ranking.matched_must_have.includes(
                                skill
                              );
                            const isActive = activeSkillFilter === skill;
                            return (
                              <button
                                key={skill}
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
                                {isMust && (
                                  <CheckCircle2 className="h-3 w-3 shrink-0" />
                                )}
                                {skill}
                              </button>
                            );
                          })}
                        </div>

                        {/* Verbatim Quotes List for Active Skill (or Top Matched Must-Haves) */}
                        <div className="mt-3 space-y-2">
                          {(activeSkillFilter
                            ? [activeSkillFilter]
                            : detail.candidate.ranking.matched_must_have.slice(
                                0,
                                4
                              )
                          ).map((skill) => {
                            const quotes =
                              detail.candidate.evidence_map[skill] || [];
                            if (quotes.length === 0) return null;
                            return (
                              <div
                                key={skill}
                                className="rounded-lg border border-slate-800 bg-slate-950/70 p-3"
                              >
                                <div className="text-[11px] font-bold text-indigo-300">
                                  {skill}
                                </div>
                                {quotes.map((q, qi) => (
                                  <blockquote
                                    key={qi}
                                    className="mt-1 border-l-2 border-indigo-500/60 pl-2.5 text-xs text-slate-300"
                                  >
                                    &ldquo;{q.quote}&rdquo;
                                  </blockquote>
                                ))}
                              </div>
                            );
                          })}
                        </div>
                      </div>

                      {/* Highlighted Full Resume Viewer */}
                      <div>
                        <h3 className="mb-2 text-xs font-bold uppercase tracking-wider text-slate-400">
                          Source Resume with Exact Offset Highlights
                        </h3>
                        <ResumeHighlighter
                          resumeText={detail.candidate.resume_text}
                          evidenceMap={detail.candidate.evidence_map}
                          activeSkill={activeSkillFilter}
                        />
                      </div>
                    </div>
                  ) : (
                    <div className="mt-5">
                      <RubricInterviewPanel
                        candidateId={detail.candidate.id}
                        candidateName={detail.candidate.full_name}
                        interviews={detail.interviews}
                        onInterviewUpdated={async () => {
                          await loadDetail(detail.candidate.id);
                          if (selectedJobId) {
                            await loadRanking(
                              selectedJobId,
                              appliedQuery,
                              detail.candidate.id
                            );
                          }
                        }}
                      />
                    </div>
                  )}
                </div>
              )}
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
            await loadRanking(ranking.job.id, appliedQuery, newCandId);
            await loadDetail(newCandId);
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
          }}
        />
      )}
    </div>
  );
}
