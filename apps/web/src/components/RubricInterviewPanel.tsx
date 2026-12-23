"use client";

import React, { useEffect, useState } from "react";
import {
  AlertTriangle,
  Award,
  CheckCircle2,
  ClipboardCheck,
  Lock,
  Play,
  Send,
  Sparkles,
  Zap,
} from "lucide-react";
import {
  startCandidateInterview,
  submitCandidateInterview,
} from "@/lib/api";
import type { InterviewRecord, ScreeningQuestion } from "@/lib/types";

interface RubricInterviewPanelProps {
  candidateId: number;
  candidateName: string;
  interviews: InterviewRecord[];
  onInterviewUpdated: () => Promise<void>;
}

const DECISION_STYLES: Record<string, string> = {
  STRONG_HIRE: "border-emerald-500/50 bg-emerald-500/15 text-emerald-300",
  HIRE: "border-sky-500/50 bg-sky-500/15 text-sky-300",
  MAYBE: "border-amber-500/50 bg-amber-500/15 text-amber-300",
  NO_HIRE: "border-rose-500/50 bg-rose-500/15 text-rose-300",
};

const CATEGORY_BADGES: Record<string, string> = {
  CORE_DEEP_DIVE: "bg-indigo-500/20 text-indigo-300 border-indigo-500/40",
  SYSTEM_TRADEOFF: "bg-sky-500/20 text-sky-300 border-sky-500/40",
  SKILL_GAP_PROBE: "bg-amber-500/20 text-amber-300 border-amber-500/40",
  ZERO_GAP_STRESS_TEST: "bg-emerald-500/20 text-emerald-300 border-emerald-500/40",
  INCIDENT_DEBUGGING: "bg-rose-500/20 text-rose-300 border-rose-500/40",
};

function buildStrongSample(q: ScreeningQuestion): string {
  if (q.category === "SKILL_GAP_PROBE") {
    return `I have not directly operated ${q.target_skill} in production, however I ran comparable workloads with Docker multi-stage builds, health probes, and canary rollback handling 8,000 req/s. Because container orchestration and pod eviction share similar failure modes, in week 1 I would audit readiness probes, connection pool limits, and Prometheus SLO alerts on staging to cut deployment error rate by 75% instead of guessing in production.`;
  }
  if (q.category === "INCIDENT_DEBUGGING") {
    return `Low CPU (<30%) paired with 4.2s p99 latency strongly indicates lock contention, connection pool exhaustion, or downstream timeouts rather than compute saturation. First I inspect OpenTelemetry spans, pg_stat_activity lock waits, and PgBouncer queue metrics, then mitigate immediately via Redis circuit breaker and rate limit backpressure before deploying a concurrent B-Tree index verified via EXPLAIN ANALYZE to restore p99 below 110ms.`;
  }
  return `In production on ${q.target_skill}, we hit lock contention and connection pool saturation at 14,000 req/s because unindexed queries and missing context timeouts stalled workers. We used EXPLAIN ANALYZE to add composite indexes concurrently, enforced idempotency with an outbox pattern, and added Redis caching with singleflight. This reduced p99 latency from 420ms to 48ms (88% faster), accepting a controlled 3s eventual consistency trade-off on secondary read replicas.`;
}

function buildFluffSample(): string {
  return "I am a passionate team player and fast learner who always follows best practices and leverages cutting-edge synergy to think outside the box in a dynamic environment and give 110%.";
}

export default function RubricInterviewPanel({
  candidateId,
  candidateName,
  interviews,
  onInterviewUpdated,
}: RubricInterviewPanelProps) {
  const [activeInterview, setActiveInterview] = useState<InterviewRecord | null>(
    interviews[0] ?? null
  );
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const latest = interviews[0] ?? null;
    setActiveInterview(latest);
    setAnswers(latest?.answers ?? {});
    setError(null);
  }, [candidateId, interviews]);

  const handleStart = async () => {
    setBusy(true);
    setError(null);
    try {
      const iv = await startCandidateInterview(candidateId);
      setActiveInterview(iv);
      setAnswers({});
      await onInterviewUpdated();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to start interview");
    } finally {
      setBusy(false);
    }
  };

  const handleSubmit = async () => {
    if (!activeInterview) return;
    setBusy(true);
    setError(null);
    try {
      const payload = activeInterview.questions.map((q) => ({
        question_id: q.id,
        answer: answers[q.id] ?? "",
      }));
      const graded = await submitCandidateInterview(activeInterview.id, payload);
      setActiveInterview(graded);
      await onInterviewUpdated();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to grade interview");
    } finally {
      setBusy(false);
    }
  };

  const fillPreset = (mode: "strong" | "fluff") => {
    if (!activeInterview) return;
    const next: Record<string, string> = {};
    for (const q of activeInterview.questions) {
      next[q.id] = mode === "strong" ? buildStrongSample(q) : buildFluffSample();
    }
    setAnswers(next);
  };

  const isGraded = activeInterview?.status === "GRADED";

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900/70 p-4">
        <div>
          <h3 className="flex items-center gap-2 text-sm font-semibold text-white">
            <ClipboardCheck className="h-4 w-4 text-indigo-400" />
            Gap-Targeted Rubric Screening — {candidateName}
          </h3>
          <p className="mt-1 text-xs text-slate-400">
            Auto-generates 4 tailored technical probes anchored to CV quotes &amp; missing must-have skills, then grades on a 4-dimension anti-fluff rubric.
          </p>
        </div>
        <button
          type="button"
          data-testid="start-interview-btn"
          onClick={handleStart}
          disabled={busy}
          className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-indigo-500 disabled:opacity-50"
        >
          <Play className="h-3.5 w-3.5" />
          {activeInterview ? "New Screening Session" : "Generate Targeted Questions"}
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-300">
          {error}
        </div>
      )}

      {!activeInterview ? (
        <div className="rounded-xl border border-dashed border-slate-800 bg-slate-900/40 p-10 text-center">
          <Sparkles className="mx-auto h-8 w-8 text-indigo-400/70" />
          <p className="mt-3 text-sm font-medium text-slate-200">
            No screening interview started yet
          </p>
          <p className="mt-1 text-xs text-slate-400">
            Click &ldquo;Generate Targeted Questions&rdquo; to inspect CV-grounded deep dives and missing-skill gap probes.
          </p>
        </div>
      ) : (
        <>
          {activeInterview.rubric && (
            <div
              data-testid="rubric-scorecard"
              className="rounded-xl border border-slate-800 bg-slate-900/80 p-5"
            >
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div>
                  <div className="flex items-center gap-2.5">
                    <span
                      data-testid="rubric-decision-badge"
                      className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-bold tracking-wide ${
                        DECISION_STYLES[activeInterview.rubric.decision] || ""
                      }`}
                    >
                      <Award className="h-3.5 w-3.5" />
                      {activeInterview.rubric.decision.replace("_", " ")}
                    </span>
                    <span className="text-2xl font-bold text-white">
                      {activeInterview.rubric.overall_score.toFixed(1)}
                      <span className="text-sm font-normal text-slate-400">/100</span>
                    </span>
                  </div>
                  <p className="mt-2 text-xs text-slate-300">
                    {activeInterview.rubric.summary}
                  </p>
                </div>

                {activeInterview.rubric.total_fluff_penalty > 0 && (
                  <div
                    data-testid="fluff-penalty-badge"
                    className="flex items-center gap-2 rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-300"
                  >
                    <AlertTriangle className="h-4 w-4 shrink-0" />
                    <span>
                      Anti-Fluff Penalty:{" "}
                      <strong>-{activeInterview.rubric.total_fluff_penalty} pts</strong>
                    </span>
                  </div>
                )}
              </div>

              <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
                {(
                  [
                    ["Technical Specificity", activeInterview.rubric.dimension_averages.technical_specificity],
                    ["Quantified Metrics", activeInterview.rubric.dimension_averages.quantified_impact],
                    ["Trade-off Reasoning", activeInterview.rubric.dimension_averages.tradeoff_reasoning],
                    ["Structure & Clarity", activeInterview.rubric.dimension_averages.structure_clarity],
                  ] as const
                ).map(([label, val]) => (
                  <div
                    key={label}
                    className="rounded-lg border border-slate-800 bg-slate-950/70 p-3"
                  >
                    <div className="text-[11px] text-slate-400">{label}</div>
                    <div className="mt-1 flex items-baseline gap-1">
                      <span className="text-lg font-bold text-indigo-300">
                        {val.toFixed(1)}
                      </span>
                      <span className="text-xs text-slate-500">/ 5.0</span>
                    </div>
                    <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
                      <div
                        className="h-full rounded-full bg-indigo-500"
                        style={{ width: `${Math.min(100, (val / 5) * 100)}%` }}
                      />
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs font-medium text-slate-400">
              Session #{activeInterview.id} • Status:{" "}
              <span className="text-slate-200">{activeInterview.status}</span>
            </span>
            {!isGraded && (
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  data-testid="fill-strong-answers-btn"
                  onClick={() => fillPreset("strong")}
                  className="inline-flex items-center gap-1.5 rounded-md border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1.5 text-[11px] font-medium text-emerald-300 hover:bg-emerald-500/20"
                >
                  <Zap className="h-3 w-3" />
                  Fill Strong Engineering Answers
                </button>
                <button
                  type="button"
                  data-testid="fill-fluff-answers-btn"
                  onClick={() => fillPreset("fluff")}
                  className="inline-flex items-center gap-1.5 rounded-md border border-amber-500/30 bg-amber-500/10 px-2.5 py-1.5 text-[11px] font-medium text-amber-300 hover:bg-amber-500/20"
                >
                  <AlertTriangle className="h-3 w-3" />
                  Fill Buzzword Fluff Answers
                </button>
              </div>
            )}
          </div>

          <div className="space-y-4">
            {activeInterview.questions.map((q, idx) => {
              const graded = activeInterview.rubric?.per_question.find(
                (item) => item.question_id === q.id
              );
              return (
                <div
                  key={q.id}
                  className="rounded-xl border border-slate-800 bg-slate-900/60 p-4"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-xs font-bold text-slate-400">
                        Q{idx + 1}
                      </span>
                      <span
                        className={`rounded-md border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${
                          CATEGORY_BADGES[q.category] ||
                          "border-slate-700 bg-slate-800 text-slate-300"
                        }`}
                      >
                        {q.category.replace(/_/g, " ")}
                      </span>
                      <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px] font-medium text-slate-200">
                        Target: {q.target_skill}
                      </span>
                      <span className="text-[11px] text-slate-500">
                        Weight {Math.round(q.weight * 100)}%
                      </span>
                    </div>
                    {graded && (
                      <span className="text-sm font-bold text-indigo-300">
                        {graded.score.toFixed(1)}/100
                      </span>
                    )}
                  </div>

                  <p className="mt-2.5 text-sm leading-relaxed text-slate-100">
                    {q.prompt}
                  </p>

                  <textarea
                    rows={3}
                    disabled={isGraded}
                    value={answers[q.id] ?? ""}
                    onChange={(e) =>
                      setAnswers((prev) => ({ ...prev, [q.id]: e.target.value }))
                    }
                    placeholder="Enter candidate response (include concrete tools, numbers, and trade-offs)..."
                    className="mt-3 w-full rounded-lg border border-slate-700/80 bg-slate-950 p-3 text-xs leading-relaxed text-slate-200 placeholder-slate-500 focus:border-indigo-500 focus:outline-none disabled:opacity-70"
                  />

                  {graded && (
                    <div className="mt-3 rounded-lg border border-slate-800 bg-slate-950/80 p-3 text-xs">
                      <div className="flex items-start gap-2 text-slate-300">
                        <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-indigo-400" />
                        <span>{graded.feedback}</span>
                      </div>
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {graded.signals.technical_terms.map((t) => (
                          <span
                            key={t}
                            className="rounded bg-emerald-500/15 px-1.5 py-0.5 text-[10px] text-emerald-300"
                          >
                            +{t}
                          </span>
                        ))}
                        {graded.signals.metrics_found.map((m, mi) => (
                          <span
                            key={`${m}-${mi}`}
                            className="rounded bg-sky-500/15 px-1.5 py-0.5 text-[10px] text-sky-300"
                          >
                            #{m}
                          </span>
                        ))}
                        {graded.signals.fluff_phrases.map((f) => (
                          <span
                            key={f}
                            className="rounded bg-rose-500/20 px-1.5 py-0.5 text-[10px] text-rose-300"
                          >
                            fluff: &ldquo;{f}&rdquo;
                          </span>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>

          <div className="flex justify-end">
            <button
              type="button"
              data-testid="submit-interview-btn"
              onClick={handleSubmit}
              disabled={busy || isGraded}
              className="inline-flex items-center gap-2 rounded-lg bg-emerald-600 px-4 py-2.5 text-xs font-semibold text-white transition hover:bg-emerald-500 disabled:opacity-40"
            >
              {isGraded ? <Lock className="h-3.5 w-3.5" /> : <Send className="h-3.5 w-3.5" />}
              {isGraded
                ? "Session Finalized (Locked)"
                : busy
                  ? "Grading Rubric..."
                  : "Grade Responses with Rubric"}
            </button>
          </div>
        </>
      )}
    </div>
  );
}
