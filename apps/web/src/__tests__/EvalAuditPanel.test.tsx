import React from "react";
import { render, screen, fireEvent } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import EvalAuditPanel from "@/components/EvalAuditPanel";
import type { EvalRun } from "@/lib/types";

const SAMPLE_RUN: EvalRun = {
  id: 3,
  triggered_by: "manager@hirelens.dev",
  dataset_size: 6,
  rrf_k: 60,
  fts_mrr: 0.9167,
  vector_mrr: 0.95,
  hybrid_mrr: 1.0,
  hybrid_recall_at_3: 1.0,
  hybrid_ndcg_at_3: 0.985,
  fluff_separation_delta: 62.4,
  passed_quality_gate: true,
  details: { per_query: [] },
  created_at: new Date().toISOString(),
};

describe("EvalAuditPanel Component", () => {
  it("locks eval benchmark and audit trail for INTERVIEWER role", () => {
    render(
      <EvalAuditPanel
        role="INTERVIEWER"
        evalRuns={[SAMPLE_RUN]}
        auditLogs={[]}
        busy={false}
        blindMode={false}
        onRunEval={vi.fn()}
        onExportCsv={vi.fn()}
      />
    );

    expect(screen.getByTestId("run-eval-btn")).toBeDisabled();
    expect(screen.getByText(/restricted to HIRING_MANAGER role/i)).toBeInTheDocument();
  });

  it("displays Hybrid MRR / Recall@3 and triggers eval run for HIRING_MANAGER", () => {
    const onRun = vi.fn();
    render(
      <EvalAuditPanel
        role="HIRING_MANAGER"
        evalRuns={[SAMPLE_RUN]}
        auditLogs={[
          {
            id: 1,
            actor_email: "manager@hirelens.dev",
            actor_role: "HIRING_MANAGER",
            action: "EVAL_BENCHMARK_RUN",
            entity_id: "3",
            summary: "Ran eval benchmark",
            created_at: new Date().toISOString(),
          },
        ]}
        busy={false}
        blindMode={true}
        onRunEval={onRun}
        onExportCsv={vi.fn()}
      />
    );

    expect(screen.getByTestId("eval-hybrid-mrr")).toHaveTextContent("1.000");
    expect(screen.getByTestId("eval-recall-3")).toHaveTextContent("100.0%");
    const btn = screen.getByTestId("run-eval-btn");
    expect(btn).not.toBeDisabled();
    fireEvent.click(btn);
    expect(onRun).toHaveBeenCalledTimes(1);
    expect(screen.getByTestId("audit-log-list")).toHaveTextContent("EVAL_BENCHMARK_RUN");
  });
});
