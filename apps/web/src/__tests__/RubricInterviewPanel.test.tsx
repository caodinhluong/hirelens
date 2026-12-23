import React from "react";
import { render, screen } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import RubricInterviewPanel from "@/components/RubricInterviewPanel";
import type { InterviewRecord } from "@/lib/types";

const GRADED_INTERVIEW: InterviewRecord = {
  id: 12,
  status: "GRADED",
  questions: [
    {
      id: "q1",
      category: "CORE_DEEP_DIVE",
      target_skill: "PostgreSQL",
      weight: 1.0,
      cv_evidence_ref: null,
      prompt: "Explain lock contention under 10x write spike.",
      rubric_expectations: ["EXPLAIN ANALYZE", "indexes"],
    },
  ],
  answers: { q1: "I am a passionate team player with cutting-edge synergy." },
  rubric: {
    overall_score: 28.5,
    decision: "NO_HIRE",
    summary: "Insufficient technical specificity relative to role bar.",
    total_fluff_penalty: 16.5,
    dimension_averages: {
      technical_specificity: 0.5,
      quantified_impact: 0.8,
      tradeoff_reasoning: 0.6,
      structure_clarity: 1.4,
    },
    per_question: [
      {
        question_id: "q1",
        category: "CORE_DEEP_DIVE",
        target_skill: "PostgreSQL",
        weight: 1.0,
        score: 28.5,
        dimensions: {
          technical_specificity: 0.5,
          quantified_impact: 0.8,
          tradeoff_reasoning: 0.6,
          structure_clarity: 1.4,
        },
        signals: {
          technical_terms: [],
          metrics_found: [],
          tradeoff_markers: [],
          fluff_phrases: ["passionate team player", "synergy"],
          fluff_penalty: 16.5,
          word_count: 10,
        },
        feedback: "Anti-fluff penalty (-16.5 pts): generic buzzwords detected.",
      },
    ],
  },
  overall_score: 28.5,
  decision: "NO_HIRE",
  created_at: new Date().toISOString(),
  submitted_at: new Date().toISOString(),
};

describe("RubricInterviewPanel Component", () => {
  it("displays anti-fluff penalty badge and locks submit on GRADED session", () => {
    render(
      <RubricInterviewPanel
        candidateId={1}
        candidateName="Candidate #A1B2C3"
        interviews={[GRADED_INTERVIEW]}
        onInterviewUpdated={vi.fn()}
      />
    );

    expect(screen.getByTestId("rubric-decision-badge")).toHaveTextContent("NO HIRE");
    expect(screen.getByTestId("fluff-penalty-badge")).toHaveTextContent("-16.5 pts");
    expect(screen.getByTestId("submit-interview-btn")).toBeDisabled();
  });
});
