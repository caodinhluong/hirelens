"use client";

import React from "react";
import {
  CheckCircle2,
  Download,
  FlaskConical,
  Lock,
  Play,
  ShieldCheck,
} from "lucide-react";
import { roleAtLeast } from "@/lib/api";
import type { AuditLogEntry, EvalRun, UserRole } from "@/lib/types";

interface EvalAuditPanelProps {
  role: UserRole;
  evalRuns: EvalRun[];
  auditLogs: AuditLogEntry[];
  busy: boolean;
  blindMode: boolean;
  onRunEval: () => void;
  onExportCsv: () => void;
}

export default function EvalAuditPanel({
  role,
  evalRuns,
  auditLogs,
  busy,
  blindMode,
  onRunEval,
  onExportCsv,
}: EvalAuditPanelProps) {
  const isManager = roleAtLeast(role, "HIRING_MANAGER");
  const latest = evalRuns[0] ?? null;

  return (
    <div className="space-y-5">
      <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="flex items-center gap-2 text-sm font-bold text-white">
            <FlaskConical className="h-4 w-4 text-cyan-400" />
            Golden-Set Retrieval &amp; Anti-Fluff Eval Harness
          </h3>
          <p className="mt-1 text-xs text-slate-400">
            Benchmarks FTS-only vs Dense Vector vs Hybrid RRF (k=60) on labeled queries (MRR, Recall@3, NDCG@3) and validates anti-fluff rubric separation.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            data-testid="export-csv-btn"
            onClick={onExportCsv}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs font-semibold text-slate-200 hover:bg-slate-800"
          >
            <Download className="h-3.5 w-3.5 text-emerald-400" />
            Export {blindMode ? "Blind " : ""}Shortlist CSV
          </button>
          <button
            type="button"
            data-testid="run-eval-btn"
            disabled={busy || !isManager}
            onClick={onRunEval}
            className="inline-flex items-center gap-1.5 rounded-lg bg-cyan-500 px-3.5 py-2 text-xs font-bold text-slate-950 hover:bg-cyan-400 disabled:opacity-40"
          >
            {isManager ? <Play className="h-3.5 w-3.5" /> : <Lock className="h-3.5 w-3.5" />}
            {isManager ? "Run Eval Benchmark" : "Hiring Manager Only"}
          </button>
        </div>
      </div>

      {latest ? (
        <div data-testid="eval-results-card" className="space-y-4">
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5">
              <div className="text-[11px] text-slate-400">Hybrid RRF MRR</div>
              <div
                data-testid="eval-hybrid-mrr"
                className="mt-1 font-mono text-xl font-bold text-emerald-400"
              >
                {latest.hybrid_mrr.toFixed(3)}
              </div>
              <div className="text-[10px] text-slate-500">
                FTS {latest.fts_mrr.toFixed(2)} · Vec {latest.vector_mrr.toFixed(2)}
              </div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5">
              <div className="text-[11px] text-slate-400">Hybrid Recall@3</div>
              <div
                data-testid="eval-recall-3"
                className="mt-1 font-mono text-xl font-bold text-cyan-400"
              >
                {(latest.hybrid_recall_at_3 * 100).toFixed(1)}%
              </div>
              <div className="text-[10px] text-slate-500">
                {latest.dataset_size} golden queries
              </div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5">
              <div className="text-[11px] text-slate-400">Hybrid NDCG@3</div>
              <div className="mt-1 font-mono text-xl font-bold text-indigo-400">
                {latest.hybrid_ndcg_at_3.toFixed(3)}
              </div>
              <div className="text-[10px] text-slate-500">k={latest.rrf_k} fusion</div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5">
              <div className="text-[11px] text-slate-400">Anti-Fluff Separation</div>
              <div className="mt-1 font-mono text-xl font-bold text-amber-300">
                +{latest.fluff_separation_delta.toFixed(1)} pts
              </div>
              <div className="text-[10px] text-emerald-400 inline-flex items-center gap-1">
                <CheckCircle2 className="h-3 w-3" />
                {latest.passed_quality_gate ? "GATE PASSED" : "BELOW GATE"}
              </div>
            </div>
          </div>

          {latest.details?.per_query && (
            <div className="rounded-xl border border-slate-800 bg-slate-950/60 overflow-hidden">
              <div className="border-b border-slate-800 px-4 py-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                Per-Query Retrieval Breakdown (Run #{latest.id})
              </div>
              <div className="divide-y divide-slate-800/70">
                {latest.details.per_query.map((q) => (
                  <div
                    key={q.query}
                    className="flex flex-wrap items-center justify-between gap-2 px-4 py-2 text-xs"
                  >
                    <span className="font-mono text-slate-200">{q.query}</span>
                    <span className="font-mono text-[11px] text-cyan-300">
                      RR {q.hybrid_rr.toFixed(2)} · R@3 {(q.recall_at_3 * 100).toFixed(0)}% · Top:{" "}
                      {q.top_3_hybrid.join(", ")}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      ) : (
        <div className="rounded-xl border border-dashed border-slate-800 p-6 text-center text-xs text-slate-400">
          No eval benchmarks recorded yet. Click &ldquo;Run Eval Benchmark&rdquo; as a Hiring Manager to verify IR recall and anti-fluff separation.
        </div>
      )}

      {/* Governance Audit Trail */}
      <div className="rounded-xl border border-slate-800 bg-slate-950/70 overflow-hidden">
        <div className="border-b border-slate-800 px-4 py-2.5 flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
          <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" />
          Hiring Governance Audit Trail
        </div>
        {!isManager ? (
          <div className="p-4 flex items-center gap-2 text-xs text-amber-300">
            <Lock className="h-4 w-4" />
            Governance audit logs are restricted to HIRING_MANAGER role.
          </div>
        ) : (
          <div
            data-testid="audit-log-list"
            className="divide-y divide-slate-800/70 max-h-64 overflow-y-auto"
          >
            {auditLogs.map((log) => (
              <div key={log.id} className="px-4 py-2.5 text-xs space-y-0.5">
                <div className="flex items-center justify-between font-mono text-[10px]">
                  <span className="font-bold text-emerald-300">{log.action}</span>
                  <span className="text-slate-500">
                    {log.actor_email} ({log.actor_role})
                  </span>
                </div>
                <div className="text-slate-300">{log.summary}</div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
