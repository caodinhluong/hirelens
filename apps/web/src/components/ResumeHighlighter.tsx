"use client";

import React from "react";
import type { EvidenceQuote } from "@/lib/types";

interface ResumeHighlighterProps {
  resumeText: string;
  evidenceMap: Record<string, EvidenceQuote[]>;
  activeSkill: string | null;
}

interface Span {
  start: number;
  end: number;
  skill: string;
}

export default function ResumeHighlighter({
  resumeText,
  evidenceMap,
  activeSkill,
}: ResumeHighlighterProps) {
  const spans: Span[] = [];
  const entries = activeSkill
    ? [[activeSkill, evidenceMap[activeSkill] || []] as const]
    : Object.entries(evidenceMap);

  for (const [skill, quotes] of entries) {
    for (const q of quotes) {
      if (q.start >= 0 && q.end > q.start && q.end <= resumeText.length) {
        spans.push({ start: q.start, end: q.end, skill });
      }
    }
  }

  // Sort & merge overlapping spans cleanly so React renders exact verbatim substrings
  spans.sort((a, b) => a.start - b.start || b.end - a.end);
  const merged: Span[] = [];
  for (const s of spans) {
    const prev = merged[merged.length - 1];
    if (!prev || s.start >= prev.end) {
      merged.push({ ...s });
    } else if (s.end > prev.end) {
      prev.end = s.end;
      if (!prev.skill.includes(s.skill)) {
        prev.skill = `${prev.skill}, ${s.skill}`;
      }
    }
  }

  const parts: React.ReactNode[] = [];
  let cursor = 0;

  merged.forEach((span, idx) => {
    if (span.start > cursor) {
      parts.push(
        <span key={`txt-${idx}`}>{resumeText.slice(cursor, span.start)}</span>
      );
    }
    parts.push(
      <mark
        key={`hl-${idx}`}
        title={`Matched evidence: ${span.skill}`}
        className={
          activeSkill
            ? "rounded bg-indigo-500/35 px-1 py-0.5 text-indigo-100 ring-1 ring-indigo-400/60"
            : "rounded bg-emerald-500/20 px-0.5 text-emerald-100 ring-1 ring-emerald-500/30"
        }
      >
        {resumeText.slice(span.start, span.end)}
      </mark>
    );
    cursor = span.end;
  });

  if (cursor < resumeText.length) {
    parts.push(<span key="tail">{resumeText.slice(cursor)}</span>);
  }

  return (
    <pre className="max-h-96 overflow-y-auto whitespace-pre-wrap rounded-xl border border-slate-800 bg-slate-950/90 p-4 font-mono text-xs leading-6 text-slate-300">
      {parts}
    </pre>
  );
}
