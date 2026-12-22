import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "HireLens — Explainable AI Resume Screening & Rubric Interview ATS",
  description:
    "Hybrid PostgreSQL FTS + pgvector HNSW RRF candidate ranking, verbatim CV evidence citation, and anti-fluff gap-targeted rubric interviews.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="bg-slate-950 text-slate-100 antialiased selection:bg-indigo-500/30 selection:text-indigo-200">
        {children}
      </body>
    </html>
  );
}
