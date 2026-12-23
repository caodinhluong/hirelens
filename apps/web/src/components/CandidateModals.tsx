"use client";

import React, { useState } from "react";
import { FileUp, Plus, X } from "lucide-react";
import { createCandidateText, createJob, uploadCandidateFile } from "@/lib/api";

interface UploadCandidateModalProps {
  jobId: number;
  jobTitle: string;
  onClose: () => void;
  onCreated: (candidateId: number) => Promise<void>;
}

export function UploadCandidateModal({
  jobId,
  jobTitle,
  onClose,
  onCreated,
}: UploadCandidateModalProps) {
  const [mode, setMode] = useState<"file" | "text">("file");
  const [file, setFile] = useState<File | null>(null);
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [resumeText, setResumeText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      let res: { candidate: { id: number } };
      if (mode === "file") {
        if (!file) {
          throw new Error("Please select a .pdf or .txt resume file.");
        }
        res = await uploadCandidateFile(jobId, file, fullName, email);
      } else {
        if (resumeText.trim().length < 30) {
          throw new Error("Please paste at least 30 characters of resume text.");
        }
        res = await createCandidateText(jobId, {
          full_name: fullName || undefined,
          email: email || undefined,
          resume_text: resumeText,
          source_filename: "pasted-resume.txt",
        });
      }
      await onCreated(res.candidate.id);
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
      <div className="w-full max-w-xl rounded-2xl border border-slate-800 bg-slate-900 p-6 shadow-2xl">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-base font-bold text-white">Ingest Candidate CV</h2>
            <p className="text-xs text-slate-400">Target Role: {jobTitle}</p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="mt-4 flex gap-2 rounded-lg bg-slate-950 p-1">
          <button
            type="button"
            data-testid="upload-mode-file"
            onClick={() => setMode("file")}
            className={`flex-1 rounded-md py-1.5 text-xs font-semibold transition ${
              mode === "file"
                ? "bg-indigo-600 text-white"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            Upload PDF / TXT File
          </button>
          <button
            type="button"
            data-testid="upload-mode-text"
            onClick={() => setMode("text")}
            className={`flex-1 rounded-md py-1.5 text-xs font-semibold transition ${
              mode === "text"
                ? "bg-indigo-600 text-white"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            Paste Resume Text
          </button>
        </div>

        <form onSubmit={handleSubmit} className="mt-4 space-y-3">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="block text-[11px] font-medium text-slate-400">
                Candidate Name (optional — auto-extracted)
              </label>
              <input
                data-testid="candidate-name-input"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="e.g. Tran Gia Bao"
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white focus:border-indigo-500 focus:outline-none"
              />
            </div>
            <div>
              <label className="block text-[11px] font-medium text-slate-400">
                Email (optional — auto-extracted)
              </label>
              <input
                data-testid="candidate-email-input"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="candidate@domain.dev"
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white focus:border-indigo-500 focus:outline-none"
              />
            </div>
          </div>

          {mode === "file" ? (
            <label className="flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-slate-700 bg-slate-950/60 p-6 text-center transition hover:border-indigo-500">
              <FileUp className="h-7 w-7 text-indigo-400" />
              <span className="mt-2 text-xs font-medium text-slate-200">
                {file ? file.name : "Click to select PDF or TXT resume (max 5MB)"}
              </span>
              <span className="mt-1 text-[11px] text-slate-500">
                Parsed server-side via pypdf → SHA-256 deduplication → 384d pgvector HNSW index
              </span>
              <input
                type="file"
                accept=".pdf,.txt,.md,application/pdf,text/plain"
                className="hidden"
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              />
            </label>
          ) : (
            <div>
              <label className="block text-[11px] font-medium text-slate-400">
                Raw Resume Text
              </label>
              <textarea
                data-testid="candidate-resume-textarea"
                rows={7}
                value={resumeText}
                onChange={(e) => setResumeText(e.target.value)}
                placeholder="Paste resume bullets, experience timeline (e.g. 01/2021 - Present), and technical stack..."
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 p-3 font-mono text-xs text-slate-200 focus:border-indigo-500 focus:outline-none"
              />
            </div>
          )}

          {error && (
            <p
              data-testid="upload-error"
              className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-2.5 text-xs text-rose-300"
            >
              {error}
            </p>
          )}

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg border border-slate-700 px-3.5 py-2 text-xs font-medium text-slate-300 hover:bg-slate-800"
            >
              Cancel
            </button>
            <button
              type="submit"
              data-testid="submit-candidate-btn"
              disabled={busy}
              className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
            >
              {busy ? "Indexing & Embedding..." : "Extract & Rank Candidate"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

interface CreateJobModalProps {
  onClose: () => void;
  onCreated: (jobId: number) => Promise<void>;
}

export function CreateJobModal({ onClose, onCreated }: CreateJobModalProps) {
  const [title, setTitle] = useState("");
  const [department, setDepartment] = useState("Platform Engineering");
  const [location, setLocation] = useState("Ho Chi Minh City / Hybrid");
  const [minYears, setMinYears] = useState("3");
  const [mustHave, setMustHave] = useState("Python, FastAPI, PostgreSQL, Docker");
  const [niceToHave, setNiceToHave] = useState("Redis, Kubernetes, pgvector");
  const [description, setDescription] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const job = await createJob({
        title,
        department,
        location,
        min_years: Number(minYears) || 3,
        description,
        must_have_skills: mustHave
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
        nice_to_have_skills: niceToHave
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
      });
      await onCreated(job.id);
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create job");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
      <div className="w-full max-w-xl rounded-2xl border border-slate-800 bg-slate-900 p-6 shadow-2xl">
        <div className="flex items-center justify-between">
          <h2 className="flex items-center gap-2 text-base font-bold text-white">
            <Plus className="h-4 w-4 text-indigo-400" />
            Create Job Requisition
          </h2>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="mt-4 space-y-3">
          <div>
            <label className="block text-[11px] font-medium text-slate-400">
              Job Title
            </label>
            <input
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g. Senior Rust & Distributed Systems Engineer"
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white focus:border-indigo-500 focus:outline-none"
            />
          </div>

          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="block text-[11px] font-medium text-slate-400">
                Department
              </label>
              <input
                value={department}
                onChange={(e) => setDepartment(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
              />
            </div>
            <div>
              <label className="block text-[11px] font-medium text-slate-400">
                Location
              </label>
              <input
                value={location}
                onChange={(e) => setLocation(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
              />
            </div>
            <div>
              <label className="block text-[11px] font-medium text-slate-400">
                Min Years Exp
              </label>
              <input
                type="number"
                step="0.5"
                min="0"
                value={minYears}
                onChange={(e) => setMinYears(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-[11px] font-medium text-slate-400">
                Must-Have Skills (comma separated)
              </label>
              <input
                required
                value={mustHave}
                onChange={(e) => setMustHave(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
              />
            </div>
            <div>
              <label className="block text-[11px] font-medium text-slate-400">
                Nice-to-Have Skills
              </label>
              <input
                value={niceToHave}
                onChange={(e) => setNiceToHave(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
              />
            </div>
          </div>

          <div>
            <label className="block text-[11px] font-medium text-slate-400">
              Job Description
            </label>
            <textarea
              required
              rows={4}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Describe system scale, core architecture responsibilities, and production expectations..."
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 p-3 text-xs text-white focus:border-indigo-500 focus:outline-none"
            />
          </div>

          {error && (
            <p className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-2.5 text-xs text-rose-300">
              {error}
            </p>
          )}

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg border border-slate-700 px-3.5 py-2 text-xs font-medium text-slate-300 hover:bg-slate-800"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={busy}
              className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
            >
              {busy ? "Creating..." : "Create Job & Embed JD"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
