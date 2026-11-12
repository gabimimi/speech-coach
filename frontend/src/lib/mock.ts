/**
 * Mock session states for designing screens without doing a real call.
 *   http://localhost:5173/?mock=topics | briefing | waiting | speaking | thinking | followup | reviewing | results
 */
import type { CoachState } from "./useCoachCall";
import type { Prompt, Results } from "./types";

const topics: Prompt[] = [
  { id: "a", text: "Cities should ban private cars from their downtown cores.", framing: "Argue for or against this statement:", category: "society", label: "society", source: { kind: "nyt", title: "Paris Expands Car-Free Zones Despite Pushback From Suburbs", url: "https://www.nytimes.com" } },
  { id: "b", text: "Self-driving cars will make roads safer.", framing: "Argue for or against this statement:", category: "tech", label: "technology", source: { kind: "bundled", title: null, url: null } },
  { id: "c", text: "Tipping should be abolished and replaced with higher wages.", framing: "Argue for or against this statement:", category: "money", label: "money", source: { kind: "bundled", title: null, url: null } },
];

const results: Results = {
  call_id: "mock",
  prompt: topics[0],
  followup_question: "You said delivery vans would still need access — so who decides which vehicles count as essential?",
  overall: 74,
  tier: "Storyteller",
  transcript: "",
  transcript_round1:
    "I think cities should absolutely ban cars downtown. The main reason is safety. In Madrid, when they closed the center, pedestrian injuries dropped a lot. The second reason is that streets become places again, like cafes spill out onto them. Delivery vans would still need access though, so you'd need exceptions.",
  transcript_round2:
    "Honestly the city should decide, with permits. Deliveries before 10am, emergency vehicles always, and everyone else parks outside and walks or takes the tram.",
  utterances: [],
  metrics: {
    words: 118, speaking_seconds: 142, wpm: 112,
    fillers: {
      total: 7, hard: 3, soft: 4, per_100_words: 5.9, breakdown: { like: 3, um: 2, "you know": 1, uh: 1 },
      events: [{ t: 4, word: "um" }, { t: 48, word: "like" }, { t: 51, word: "um" }, { t: 55, word: "like" }, { t: 58, word: "you know" }, { t: 97, word: "uh" }, { t: 130, word: "like" }],
      timeline: [0, 15, 30, 45, 60, 75, 90, 105, 120, 135].map((s) => ({ start_s: s, end_s: s + 15, count: s === 0 ? 1 : s === 45 ? 4 : s === 90 ? 1 : s === 120 ? 1 : 0 })),
    },
    vocabulary: { unique_words: 84, ttr: 0.71, mtld: 62.3, content_word_ratio: 0.48, top_repeated: [{ word: "cars", count: 5 }, { word: "city", count: 4 }], immediate_repeats: 1 },
    sentences: { count: 9, mean_length: 13.1, length_std: 5.2 },
    pauses: { long_pause_count: 2, longest_pause_s: 3.1 },
    time_used_ratio: 0.79,
    sub_scores: { pace: 80, fillers: 51, vocabulary: 100, sentence_variety: 100, fluency: 100, time_use: 99 },
    deterministic_score: 88,
    transcript_source: "whisper-small.en",
    verbatim_transcript: "um I think cities should like absolutely ban cars downtown...",
    benchmarks: { wpm_ok_range: [120, 165], fillers_per_100_ok_max: 2, mtld_good_min: 55 },
  },
  rubric: {
    dimensions: {
      thesis: { score: 5, note: "Stated in the first sentence and returned to." },
      justification: { score: 4, note: "Two distinct reasons: safety and street life." },
      evidence: { score: 4, note: "The Madrid example is concrete and tied to safety." },
      structure: { score: 3, note: "Clear reasons, but no deliberate closing line." },
      clarity: { score: 4, note: "Mostly precise; 'a lot' is the vague spot." },
      responsiveness: { score: 5, note: "On the prompt throughout." },
      followup: { score: 4, note: "Answered directly with a permit scheme." },
    },
    mean: 4.14,
    checklist: {
      thesis: { present: true, text: "Cities should ban cars downtown." },
      justification: { present: true, text: "Safety; streets become places for people." },
      example: { present: true, text: "Madrid closing its center cut pedestrian injuries." },
      closing: { present: false, text: "" },
    },
    summary: "You argued for banning cars downtown on safety grounds, backed it with Madrid, and added that streets become social spaces. You flagged deliveries as the exception.",
    rewrites: [
      { you_said: "pedestrian injuries dropped a lot", try_this: "pedestrian injuries fell by a third", why: "A number lands harder than 'a lot', even an approximate one." },
    ],
    confidence_dips: [
      { window: "0:45–1:00", topic: "the Madrid numbers", why: "You reached for a statistic you weren't sure of, and the fillers piled up while you hedged it.", tip: "Decide in advance whether you'll cite a number. If not, say 'it dropped sharply' and move on." },
    ],
    confidence_note: "Steady for most of it. The one wobble was the moment you went for evidence.",
  },
  voice: {
    summary: "You took a clear side in your first breath and backed it with Madrid. Strong. The ending just trailed off.",
    strength: "You opened with your position: 'cities should absolutely ban cars downtown.'",
    fix: "Land the plane. One closing sentence that echoes your opening.",
    tip: "Tomorrow, say 'so that's why' before your last sentence and see what follows.",
  },
  flags: { soft_limit_hit: false, hard_cap_hit: false, interruptions: 0, rubric_available: true, caps: [] },
};

export function mockState(name: string): Partial<CoachState> {
  const base = { topics, prompt: topics[0], speakingSeconds: 120 };
  switch (name) {
    case "topics": return { phase: "briefing", topics, prompt: null };
    case "briefing": return { phase: "briefing", ...base };
    case "waiting": return { phase: "speaking", ...base, round: 1, waitingForClock: true };
    case "speaking": return { phase: "speaking", ...base, round: 1, timerStartedAt: Date.now() - 38000, utterances: [
      { id: "1", text: "I think cities should absolutely ban cars downtown.", start_s: 1, round: 1 },
      { id: "2", text: "The main reason is safety.", start_s: 6, round: 1 },
    ] };
    case "thinking": return { phase: "thinking", ...base };
    case "followup": return { phase: "speaking", ...base, round: 2, speakingSeconds: 60, followup: results.followup_question, timerStartedAt: Date.now() - 50000 };
    case "reviewing": return { phase: "reviewing", ...base };
    case "results": return { phase: "ended", ...base, results, followup: results.followup_question };
    default: return {};
  }
}
