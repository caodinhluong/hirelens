"use client";

import React, { useState } from "react";
import { Briefcase, Eye, FileSearch, Lock, ShieldCheck } from "lucide-react";
import { login, saveAuthSession } from "@/lib/api";
import type { UserProfile } from "@/lib/types";

interface AuthGateProps {
  onAuthenticated: (token: string, user: UserProfile) => void;
}

const DEMO_ACCOUNTS = [
  {
    label: "Hiring Manager",
    role: "HIRING_MANAGER",
    email: "manager@hirelens.dev",
    password: "Manager@2026",
    desc: "Full ATS · Offer/Hire Sign-Off · Scoring Weight Tuner · AI Eval Harness · Audit Log",
    icon: ShieldCheck,
    accent: "border-emerald-500/40 bg-emerald-950/30 hover:border-emerald-400",
  },
  {
    label: "Tech Recruiter",
    role: "RECRUITER",
    email: "recruiter@hirelens.dev",
    password: "Recruiter@2026",
    desc: "Create Jobs · Upload/Batch CVs · Advance Screening/Interview · Shortlist CSV",
    icon: Briefcase,
    accent: "border-indigo-500/40 bg-indigo-950/30 hover:border-indigo-400",
  },
  {
    label: "Staff Interviewer",
    role: "INTERVIEWER",
    email: "interviewer@hirelens.dev",
    password: "Interviewer@2026",
    desc: "Blind Screening · Verbatim CV Evidence · Rubric Interview Grading",
    icon: Eye,
    accent: "border-amber-500/40 bg-amber-950/30 hover:border-amber-400",
  },
] as const;

export default function AuthGate({ onAuthenticated }: AuthGateProps) {
  const [email, setEmail] = useState("manager@hirelens.dev");
  const [password, setPassword] = useState("Manager@2026");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const performLogin = async (targetEmail: string, targetPassword: string) => {
    setBusy(true);
    setError(null);
    try {
      const res = await login(targetEmail, targetPassword);
      saveAuthSession(res.token, res.user);
      onAuthenticated(res.token, res.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setBusy(false);
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    void performLogin(email, password);
  };

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex items-center justify-center p-6">
      <div className="w-full max-w-3xl rounded-2xl border border-slate-800 bg-slate-900/80 p-8 shadow-2xl space-y-6">
        <div className="flex items-center gap-3.5">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-cyan-500 shadow-lg shadow-indigo-500/20">
            <FileSearch className="h-6 w-6 text-white" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-xl font-bold tracking-tight text-white">
                HireLens v2.0
              </h1>
              <span className="rounded-full border border-indigo-500/40 bg-indigo-500/15 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-indigo-300">
                pgvector HNSW · Hybrid RRF · AI Eval
              </span>
            </div>
            <p className="text-xs text-slate-400 mt-0.5">
              Explainable AI Resume Screening, Blind PII Redaction &amp; Anti-Fluff Rubric ATS — Select a Hiring Role
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          {DEMO_ACCOUNTS.map((acc) => {
            const Icon = acc.icon;
            return (
              <button
                key={acc.role}
                type="button"
                disabled={busy}
                data-testid={`demo-login-${acc.role}`}
                onClick={() => void performLogin(acc.email, acc.password)}
                className={`rounded-xl border p-4 text-left transition-all disabled:opacity-50 ${acc.accent}`}
              >
                <div className="flex items-center justify-between">
                  <span className="text-sm font-bold text-white">{acc.label}</span>
                  <Icon className="h-4 w-4 text-slate-200" />
                </div>
                <div className="mt-1 font-mono text-[10px] text-slate-300">
                  {acc.role}
                </div>
                <p className="mt-2 text-[11px] leading-relaxed text-slate-400">
                  {acc.desc}
                </p>
              </button>
            );
          })}
        </div>

        <form
          onSubmit={handleSubmit}
          className="rounded-xl border border-slate-800 bg-slate-950/70 p-5 space-y-3"
        >
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
            <Lock className="h-3.5 w-3.5 text-indigo-400" /> Hiring Team Credentials
          </div>

          {error && (
            <div
              data-testid="auth-error"
              className="rounded-lg border border-rose-500/40 bg-rose-950/40 px-3 py-2 text-xs text-rose-200"
            >
              {error}
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
            <div>
              <label htmlFor="hl-email" className="block text-slate-400 mb-1">
                Work Email
              </label>
              <input
                id="hl-email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-white"
              />
            </div>
            <div>
              <label htmlFor="hl-password" className="block text-slate-400 mb-1">
                Password
              </label>
              <input
                id="hl-password"
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-white"
              />
            </div>
          </div>

          <button
            type="submit"
            disabled={busy}
            className="w-full rounded-lg bg-indigo-600 py-2.5 text-xs font-bold text-white hover:bg-indigo-500 disabled:opacity-50"
          >
            {busy ? "Signing In..." : "Sign In to HireLens Workbench"}
          </button>
        </form>
      </div>
    </div>
  );
}
