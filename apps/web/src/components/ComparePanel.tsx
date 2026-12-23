"use client";

import React from "react";
import { Award, CheckCircle2, Columns3, XCircle } from "lucide-react";
import type { CompareResponse } from "@/lib/types";

interface ComparePanelProps {
  comparison: CompareResponse | null;
  selectedCount: number;
  loading: boolean;
}

export default function ComparePanel({
  comparison,
  selectedCount,
  loading,
}: ComparePanelProps) {
  if (selectedCount < 2) {
    return (
      <div
        data-testid="compare-empty"
        className="rounded-xl border border-dashed border-slate-800 bg-slate-950/50 p-10 text-center space-y-2"
      >
        <Columns3 className="mx-auto h-7 w-7 text-indigo-400/70" />
        <p className="text-sm font-semibold text-slate-200">
          Select 2 to 4 candidates from the left pipeline to compare side-by-side
        </p>
        <p className="text-xs text-slate-400">
          Use the &ldquo;Compare&rdquo; checkbox on each candidate card to benchmark skill coverage, pgvector cosine similarity, experience, and rubric decisions.
        </p>
      </div>
    );
  }

  if (loading || !comparison) {
    return (
      <div className="rounded-xl border border-slate-800 bg-slate-950/50 p-8 text-center text-xs text-slate-400">
        Computing side-by-side pgvector &amp; taxonomy comparison matrix...
      </div>
    );
  }

  return (
    <div data-testid="compare-matrix" className="space-y-4">
      <div className="overflow-x-auto rounded-xl border border-slate-800 bg-slate-950/70">
        <table className="w-full text-left text-xs">
          <thead>
            <tr className="border-b border-slate-800 bg-slate-900/70">
              <th className="px-4 py-3 font-semibold text-slate-400">Metric / Skill</th>
              {comparison.candidates.map((c) => (
                <th key={c.id} className="px-4 py-3 font-bold text-white">
                  <div className="flex items-center gap-1.5">
                    <span>{c.full_name}</span>
                    {comparison.highlights.top_composite_id === c.id && (
                      <span className="inline-flex items-center gap-0.5 rounded bg-emerald-500/20 px-1.5 py-0.5 text-[10px] text-emerald-300">
                        <Award className="h-3 w-3" /> Top Fit
                      </span>
                    )}
                  </div>
                  <div className="mt-0.5 font-mono text-[10px] font-normal text-slate-400">
                    Stage: {c.stage} · Rank #{c.rank}
                  </div>
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/70">
            <tr>
              <td className="px-4 py-2.5 font-medium text-slate-300">Composite Fit Score</td>
              {comparison.candidates.map((c) => (
                <td key={c.id} className="px-4 py-2.5 font-mono font-bold text-emerald-400">
                  {c.composite_score.toFixed(1)} / 100
                </td>
              ))}
            </tr>
            <tr>
              <td className="px-4 py-2.5 font-medium text-slate-300">pgvector Cosine / FTS Rank</td>
              {comparison.candidates.map((c) => (
                <td key={c.id} className="px-4 py-2.5 font-mono text-indigo-300">
                  cos {c.retrieval.cosine_similarity.toFixed(2)} · FTS #{c.retrieval.fts_rank} / Vec #
                  {c.retrieval.vector_rank}
                </td>
              ))}
            </tr>
            <tr>
              <td className="px-4 py-2.5 font-medium text-slate-300">Verified Experience</td>
              {comparison.candidates.map((c) => (
                <td key={c.id} className="px-4 py-2.5 font-mono text-slate-200">
                  {c.years_experience.toFixed(1)} yrs
                </td>
              ))}
            </tr>
            <tr>
              <td className="px-4 py-2.5 font-medium text-slate-300">Rubric Interview</td>
              {comparison.candidates.map((c) => (
                <td key={c.id} className="px-4 py-2.5 font-mono text-slate-200">
                  {c.latest_interview?.decision
                    ? `${c.latest_interview.decision.replace("_", " ")} (${c.latest_interview.overall_score?.toFixed(1)})`
                    : "Not screened"}
                </td>
              ))}
            </tr>
            {comparison.skill_matrix.map((row) => (
              <tr key={row.skill}>
                <td className="px-4 py-2 text-slate-300">
                  <span>{row.skill}</span>
                  <span
                    className={`ml-2 rounded px-1.5 py-0.5 text-[9px] font-semibold ${
                      row.required
                        ? "bg-indigo-500/20 text-indigo-300"
                        : "bg-slate-800 text-slate-400"
                    }`}
                  >
                    {row.required ? "MUST" : "NICE"}
                  </span>
                </td>
                {comparison.candidates.map((c) => {
                  const has = row.coverage[String(c.id)];
                  return (
                    <td key={c.id} className="px-4 py-2">
                      {has ? (
                        <span className="inline-flex items-center gap-1 text-emerald-400">
                          <CheckCircle2 className="h-3.5 w-3.5" /> Verified
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-rose-400/80">
                          <XCircle className="h-3.5 w-3.5" /> Missing
                        </span>
                      )}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
