export type Phase = "idle" | "connecting" | "briefing" | "speaking" | "thinking" | "reviewing" | "narrating" | "ended";

export interface Prompt {
  id: string;
  text: string;
  framing: string;
  category: string;
  label: string;
  source: { kind: string; title: string | null; url: string | null };
}

export interface Utterance {
  id: string;
  text: string;
  start_s: number;
  round: number;
}

export interface Metrics {
  words: number;
  speaking_seconds: number;
  wpm: number;
  fillers: {
    total: number; hard: number; soft: number; per_100_words: number;
    breakdown: Record<string, number>;
    events?: { t: number; word: string }[];
    timeline?: { start_s: number; end_s: number; count: number }[];
  };
  timed_transcript?: string;
  vocabulary: {
    unique_words: number;
    ttr: number;
    mtld: number;
    content_word_ratio: number;
    top_repeated: { word: string; count: number }[];
    immediate_repeats: number;
  };
  sentences: { count: number; mean_length: number; length_std: number };
  pauses: { long_pause_count: number; longest_pause_s: number };
  time_used_ratio: number;
  sub_scores: Record<string, number>;
  deterministic_score: number;
  transcript_source?: string;
  verbatim_transcript?: string | null;
  benchmarks: { wpm_ok_range: [number, number]; fillers_per_100_ok_max: number; mtld_good_min: number };
}

export interface ChecklistItem { present: boolean; text: string }

export interface Rubric {
  dimensions: Record<string, { score: number; note: string }>;
  mean: number;
  checklist: { thesis: ChecklistItem; justification: ChecklistItem; example: ChecklistItem; closing: ChecklistItem };
  summary: string;
  rewrites: { you_said: string; try_this: string; why: string }[];
  confidence_dips?: { window: string; topic: string; why: string; tip: string }[];
  confidence_note?: string;
}

export interface Results {
  call_id: string;
  prompt: Prompt;
  followup_question: string | null;
  overall: number;
  tier: string;
  transcript: string;
  transcript_round1?: string;
  transcript_round2?: string;
  utterances?: { id: string; text: string; start_s: number; end_s: number; round?: number }[];
  metrics: Metrics;
  rubric: Rubric | null;
  voice: { summary: string; strength: string; fix: string; tip: string };
  flags: {
    soft_limit_hit: boolean;
    hard_cap_hit: boolean;
    interruptions: number;
    rubric_available: boolean;
    rubric_error?: string;
    caps?: string[];
  };
}

export interface HistoryEntry {
  id: string;
  started_at: string;
  prompt_text: string;
  duration_s: number;
  overall: number;
  tier: string;
  wpm: number | null;
  fillers_per_100: number | null;
  mtld: number | null;
  rubric_mean: number | null;
}

export interface ServerConfig {
  webrtc_code: string;
  round1_seconds: number;
  round2_seconds: number;
  grace_seconds: number;
  scoring_enabled: boolean;
  stt_enabled: boolean;
}
