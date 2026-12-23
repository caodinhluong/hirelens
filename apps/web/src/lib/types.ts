export type UserRole = "INTERVIEWER" | "RECRUITER" | "HIRING_MANAGER";

export type StageName =
  | "NEW"
  | "SCREENING"
  | "INTERVIEW"
  | "OFFER"
  | "HIRED"
  | "REJECTED";

export interface UserProfile {
  id: number;
  email: string;
  full_name: string;
  role: UserRole;
}

export interface ScoringWeights {
  must_have: number;
  hybrid_rrf: number;
  experience: number;
  nice_to_have: number;
}

export interface Job {
  id: number;
  slug: string;
  title: string;
  department: string;
  location: string;
  min_years: number;
  description: string;
  must_have_skills: string[];
  nice_to_have_skills: string[];
  weights: ScoringWeights;
  candidate_count?: number;
  created_at: string;
}

export interface ScoreBreakdown {
  must_have_score: number;
  hybrid_rrf_score: number;
  experience_score: number;
  nice_to_have_score: number;
}

export interface RetrievalSignals {
  fts_rank: number;
  vector_rank: number;
  fts_ts_rank: number;
  cosine_similarity: number;
  rrf_raw: number;
  rrf_normalized: number;
}

export interface LatestInterviewSummary {
  id: number;
  status: string;
  overall_score: number | null;
  decision: "STRONG_HIRE" | "HIRE" | "MAYBE" | "NO_HIRE" | null;
}

export interface RankedCandidate {
  id: number;
  job_id: number;
  rank: number;
  full_name: string;
  email: string;
  blind_alias: string;
  blind_mode?: boolean;
  stage: StageName;
  source_filename: string;
  years_experience: number;
  extracted_skills: string[];
  evidence_count: number;
  composite_score: number;
  breakdown: ScoreBreakdown;
  retrieval: RetrievalSignals;
  matched_must_have: string[];
  missing_must_have: string[];
  matched_nice_to_have: string[];
  missing_nice_to_have: string[];
  latest_interview: LatestInterviewSummary | null;
  created_at: string;
}

export interface RankingResponse {
  job: Job;
  search_mode: string;
  query: string | null;
  blind_mode: boolean;
  stage_counts: Record<string, number>;
  rrf_k: number;
  candidates: RankedCandidate[];
}

export interface EvidenceQuote {
  quote: string;
  matched_term: string;
  start: number;
  end: number;
}

export interface StageHistoryItem {
  id: number;
  from_stage: StageName;
  to_stage: StageName;
  note: string;
  actor_email: string;
  created_at: string;
}

export interface ScreeningQuestion {
  id: string;
  category: string;
  target_skill: string;
  weight: number;
  cv_evidence_ref: string | null;
  prompt: string;
  rubric_expectations: string[];
}

export interface GradedQuestion {
  question_id: string;
  category: string;
  target_skill: string;
  weight: number;
  score: number;
  dimensions: {
    technical_specificity: number;
    quantified_impact: number;
    tradeoff_reasoning: number;
    structure_clarity: number;
  };
  signals: {
    technical_terms: string[];
    metrics_found: string[];
    tradeoff_markers: string[];
    fluff_phrases: string[];
    fluff_penalty: number;
    word_count: number;
  };
  feedback: string;
}

export interface InterviewRubric {
  overall_score: number;
  decision: "STRONG_HIRE" | "HIRE" | "MAYBE" | "NO_HIRE";
  summary: string;
  total_fluff_penalty: number;
  dimension_averages: {
    technical_specificity: number;
    quantified_impact: number;
    tradeoff_reasoning: number;
    structure_clarity: number;
  };
  per_question: GradedQuestion[];
}

export interface InterviewRecord {
  id: number;
  candidate_id?: number;
  job_id?: number;
  status: string;
  questions: ScreeningQuestion[];
  answers?: Record<string, string>;
  rubric?: InterviewRubric | null;
  overall_score?: number | null;
  decision?: "STRONG_HIRE" | "HIRE" | "MAYBE" | "NO_HIRE" | null;
  created_at: string;
  submitted_at?: string | null;
}

export interface CandidateDetailResponse {
  candidate: {
    id: number;
    job_id: number;
    full_name: string;
    email: string;
    blind_alias: string;
    blind_mode?: boolean;
    stage: StageName;
    source_filename: string;
    resume_text: string;
    years_experience: number;
    extracted_skills: string[];
    evidence_map: Record<string, EvidenceQuote[]>;
    created_at: string;
    ranking: RankedCandidate;
  };
  job: Job;
  stage_history: StageHistoryItem[];
  interviews: InterviewRecord[];
}

export interface CompareResponse {
  job: Job;
  blind_mode: boolean;
  candidates: RankedCandidate[];
  skill_matrix: Array<{
    skill: string;
    required: boolean;
    coverage: Record<string, boolean>;
  }>;
  highlights: {
    top_composite_id: number;
    top_experience_id: number;
    top_semantic_id: number;
  };
}

export interface EvalRun {
  id: number;
  triggered_by: string;
  dataset_size: number;
  rrf_k: number;
  fts_mrr: number;
  vector_mrr: number;
  hybrid_mrr: number;
  hybrid_recall_at_3: number;
  hybrid_ndcg_at_3: number;
  fluff_separation_delta: number;
  passed_quality_gate: boolean;
  details: {
    strong_rubric_score?: number;
    fluff_rubric_score?: number;
    per_query?: Array<{
      query: string;
      relevant: string[];
      top_3_hybrid: string[];
      fts_rr: number;
      vector_rr: number;
      hybrid_rr: number;
      recall_at_3: number;
      ndcg_at_3: number;
    }>;
  };
  created_at: string;
}

export interface AuditLogEntry {
  id: number;
  actor_email: string;
  actor_role: string;
  action: string;
  entity_id: string | null;
  summary: string;
  created_at: string;
}
