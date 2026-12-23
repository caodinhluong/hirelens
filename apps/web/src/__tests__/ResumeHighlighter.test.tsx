import React from "react";
import { render, screen } from "@testing-library/react";
import { describe, it, expect } from "vitest";
import ResumeHighlighter from "@/components/ResumeHighlighter";

describe("ResumeHighlighter Component", () => {
  it("renders exact verbatim highlighted spans for active skill and blind-redacted text", () => {
    const text =
      "Candidate #A1B2C3\n[REDACTED_EMAIL] | [REDACTED_LOCATION]\nBuilt FastAPI and pgvector HNSW retrieval pipelines.";
    const start = text.indexOf("pgvector");
    const end = start + "pgvector".length;

    render(
      <ResumeHighlighter
        resumeText={text}
        evidenceMap={{
          pgvector: [{ quote: "pgvector", matched_term: "pgvector", start, end }],
        }}
        activeSkill="pgvector"
      />
    );

    const mark = screen.getByText("pgvector");
    expect(mark.tagName).toBe("MARK");
    expect(screen.getByText(/Candidate #A1B2C3/)).toBeInTheDocument();
  });
});
