"""Deterministic speech metrics computed from the transcript + our own utterance timestamps.

Everything here is reproducible: same transcript in, same numbers out. These are handed to the
LLM rubric as ground truth so it never has to *estimate* pace or filler counts.

References (see README for full citations):
  - Speaking rate: conversational English ~150-190 wpm; presentation guidance 120-160 wpm.
  - Fillers: spontaneous speech averages roughly 2-3 disfluencies per 100 words (Bortfeld et al. 2001).
  - MTLD (Measure of Textual Lexical Diversity): McCarthy & Jarvis (2010). Length-robust, unlike TTR.
  - Pauses: Goldman-Eisler; silent pauses > ~1-2 s are typically planning/word-search pauses.
"""

from __future__ import annotations

import re
import statistics
from collections import Counter
from typing import Any

# --- word lists ------------------------------------------------------------

# "Hard" fillers: almost always disfluencies.
HARD_FILLERS = ["um", "uh", "er", "ah", "hmm", "mm", "mhm", "erm", "uhm"]

# "Soft" fillers: discourse markers that are fine in moderation. Multi-word first so they win.
SOFT_FILLERS = [
    "you know", "i mean", "sort of", "kind of", "kinda", "sorta",
    "basically", "actually", "literally", "honestly", "like",
]

STOPWORDS = set("""
a an the and or but if then so because as of at by for with about against between into through
during before after above below to from up down in out on off over under again further once here
there when where why how all any both each few more most other some such no nor not only own same
than too very s t can will just don should now i me my myself we our ours ourselves you your yours
yourself yourselves he him his himself she her hers herself it its itself they them their theirs
themselves what which who whom this that these those am is are was were be been being have has had
having do does did doing would could ought im youre hes shes its were theyre ive youve weve theyve
id youd hed shed wed theyd ill youll hell shell well theyll isnt arent wasnt werent hasnt havent
hadnt doesnt dont didnt wont wouldnt shant shouldnt cant cannot couldnt mustnt lets thats whos
whats heres theres whens wheres whys hows um uh yeah yes okay ok oh
""".split())

WORD_RE = re.compile(r"[a-zA-Z']+")
SENT_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")


# --- helpers ----------------------------------------------------------------

def tokenize(text: str) -> list[str]:
    return [w.lower().strip("'") for w in WORD_RE.findall(text) if w.strip("'")]


def count_fillers(text: str) -> dict[str, int]:
    """Count filler occurrences. Multi-word fillers are removed before single-word ones so
    'you know' doesn't also count as 'know'. Returns {filler: count} for non-zero fillers."""
    lowered = " " + re.sub(r"[^a-z' ]+", " ", text.lower()) + " "
    lowered = re.sub(r"\s+", " ", lowered)
    counts: dict[str, int] = {}
    for f in sorted(HARD_FILLERS + SOFT_FILLERS, key=lambda s: -len(s)):
        pattern = r"(?<![a-z'])" + re.escape(f) + r"(?![a-z'])"
        n = len(re.findall(pattern, lowered))
        if n:
            counts[f] = n
            lowered = re.sub(pattern, " ", lowered)
    return counts


def _mtld_pass(tokens: list[str], threshold: float = 0.72) -> float:
    factors = 0.0
    types: set[str] = set()
    count = 0
    for tok in tokens:
        count += 1
        types.add(tok)
        if len(types) / count <= threshold:
            factors += 1
            types = set()
            count = 0
    if count > 0:  # partial factor
        ttr = len(types) / count
        factors += (1 - ttr) / (1 - threshold) if ttr < 1 else 0.0
    return len(tokens) / factors if factors > 0 else float(len(tokens))


def mtld(tokens: list[str]) -> float:
    if len(tokens) < 10:
        return float(len(set(tokens)))
    return (_mtld_pass(tokens) + _mtld_pass(tokens[::-1])) / 2


def split_sentences(text: str) -> list[str]:
    return [s.strip() for s in SENT_SPLIT_RE.split(text.strip()) if s.strip()]


def band_score(x: float, zero_lo: float, ok_lo: float, ok_hi: float, zero_hi: float) -> int:
    """Piecewise-linear 0-100: 100 inside [ok_lo, ok_hi], falling to 0 at zero_lo / zero_hi."""
    if ok_lo <= x <= ok_hi:
        return 100
    if x < ok_lo:
        if x <= zero_lo:
            return 0
        return round(100 * (x - zero_lo) / (ok_lo - zero_lo))
    if x >= zero_hi:
        return 0
    return round(100 * (zero_hi - x) / (zero_hi - ok_hi))


def falling_score(x: float, ok_max: float, zero_at: float) -> int:
    """100 when x <= ok_max, linearly to 0 at zero_at."""
    if x <= ok_max:
        return 100
    if x >= zero_at:
        return 0
    return round(100 * (zero_at - x) / (zero_at - ok_max))


# --- timing helpers ---------------------------------------------------------

def timed_words(utterances: list[dict[str, Any]]) -> list[tuple[str, float]]:
    """[(word, start_s)] from utterances. Whisper gives one word per utterance; for multi-word
    utterances (live transcript) we spread the words evenly across the utterance's span."""
    out: list[tuple[str, float]] = []
    for u in sorted(utterances, key=lambda x: x.get("start_s", 0)):
        words = tokenize(u.get("text", ""))
        if not words:
            continue
        start, end = float(u.get("start_s", 0)), float(u.get("end_s", u.get("start_s", 0)))
        step = (end - start) / len(words) if len(words) > 1 and end > start else 0.0
        out.extend((w, round(start + i * step, 2)) for i, w in enumerate(words))
    return out


def filler_events(words: list[tuple[str, float]]) -> list[dict[str, Any]]:
    """Timestamped filler occurrences; multi-word fillers matched on adjacent words."""
    events: list[dict[str, Any]] = []
    i = 0
    multi = [f.split() for f in SOFT_FILLERS if " " in f]
    singles = set(HARD_FILLERS + [f for f in SOFT_FILLERS if " " not in f])
    while i < len(words):
        matched = False
        for m in multi:
            if [w for w, _ in words[i:i + len(m)]] == m:
                events.append({"t": words[i][1], "word": " ".join(m)})
                i += len(m)
                matched = True
                break
        if matched:
            continue
        w, t = words[i]
        if w in singles:
            events.append({"t": t, "word": w})
        i += 1
    return events


def timeline(events: list[dict[str, Any]], total_s: float, bin_s: int = 15) -> list[dict[str, Any]]:
    n = max(1, int(total_s // bin_s) + 1)
    bins = [{"start_s": b * bin_s, "end_s": (b + 1) * bin_s, "count": 0} for b in range(n)]
    for e in events:
        b = min(n - 1, int(e["t"] // bin_s))
        bins[b]["count"] += 1
    return bins


def timed_transcript(words: list[tuple[str, float]], bin_s: int = 15) -> str:
    """'[0:00] words… \n[0:15] words…' so an LLM can reason about *when* something was said."""
    if not words:
        return ""
    lines: list[str] = []
    cur, cur_bin = [], int(words[0][1] // bin_s)
    for w, t in words:
        b = int(t // bin_s)
        if b != cur_bin and cur:
            lines.append(f"[{cur_bin * bin_s // 60}:{cur_bin * bin_s % 60:02d}] " + " ".join(cur))
            cur, cur_bin = [], b
        cur.append(w)
    if cur:
        lines.append(f"[{cur_bin * bin_s // 60}:{cur_bin * bin_s % 60:02d}] " + " ".join(cur))
    return "\n".join(lines)


# --- main entry -------------------------------------------------------------

def fillers_from_versions(versions: dict[str, list[str]]) -> dict[str, int]:
    """Per utterance, take the max count of each filler across all interim/final versions, then sum.
    Recovers fillers that the STT's final pass normalized away."""
    total: Counter[str] = Counter()
    for texts in versions.values():
        best: Counter[str] = Counter()
        for t in texts:
            for f, n in count_fillers(t).items():
                best[f] = max(best[f], n)
        total.update(best)
    return dict(total)


def compute_metrics(transcript_text: str, utterances: list[dict[str, Any]], speaking_duration_s: float,
                    target_seconds: int = 180, filler_override: dict[str, int] | None = None) -> dict[str, Any]:
    """utterances: [{id, text, start_s, end_s}], times relative to the start of the speaking phase.
    filler_override: if given and larger than what the transcript shows, use it (see fillers_from_versions)."""
    tokens = tokenize(transcript_text)
    n_words = len(tokens)
    minutes = max(speaking_duration_s, 1.0) / 60.0

    # Pace
    wpm = n_words / minutes if n_words else 0.0

    # Fillers
    fillers = count_fillers(transcript_text)
    if filler_override and sum(filler_override.values()) > sum(fillers.values()):
        fillers = filler_override
    hard = sum(v for k, v in fillers.items() if k in HARD_FILLERS)
    soft = sum(v for k, v in fillers.items() if k in SOFT_FILLERS)
    filler_total = hard + soft
    filler_per_100 = (filler_total / n_words * 100) if n_words else 0.0

    # Vocabulary
    content = [t for t in tokens if t not in STOPWORDS and len(t) > 2]
    ttr = len(set(tokens)) / n_words if n_words else 0.0
    mtld_val = mtld(tokens)
    content_ratio = len(content) / n_words if n_words else 0.0

    # Repetition (content lemmas approximated by lowercase token)
    rep = Counter(content).most_common(5)
    top_repeated = [{"word": w, "count": c} for w, c in rep if c >= 3]
    immediate_repeats = sum(1 for a, b in zip(tokens, tokens[1:]) if a == b)

    # Sentences
    sentences = split_sentences(transcript_text)
    sent_lens = [len(tokenize(s)) for s in sentences] or [n_words]
    sent_mean = statistics.fmean(sent_lens) if sent_lens else 0.0
    sent_std = statistics.pstdev(sent_lens) if len(sent_lens) > 1 else 0.0

    # Pauses (gaps between consecutive utterances)
    gaps = []
    ordered = sorted(utterances, key=lambda u: u.get("start_s", 0))
    for a, b in zip(ordered, ordered[1:]):
        gap = float(b.get("start_s", 0)) - float(a.get("end_s", 0))
        if gap > 0:
            gaps.append(gap)
    long_pauses = [g for g in gaps if g >= 2.0]
    longest_pause = max(gaps) if gaps else 0.0

    # Fillers over time
    words_t = timed_words(utterances)
    events = filler_events(words_t)
    bins = timeline(events, max(speaking_duration_s, (words_t[-1][1] if words_t else 0.0)))

    # Time use
    time_used_ratio = min(speaking_duration_s / target_seconds, 1.0) if target_seconds else 1.0

    sub_scores = {
        "pace": band_score(wpm, 70, 120, 165, 230),
        "fillers": falling_score(filler_per_100, 2.0, 10.0),
        "vocabulary": band_score(mtld_val, 20, 55, 1e9, 1e9),
        "sentence_variety": band_score(sent_std, 0, 4.0, 1e9, 1e9) if len(sent_lens) > 2 else 60,
        "fluency": falling_score(len(long_pauses), 2, 10),
        "time_use": round(100 * min(1.0, time_used_ratio / 0.8)),
    }
    deterministic_score = round(statistics.fmean(sub_scores.values()))

    return {
        "words": n_words,
        "speaking_seconds": round(speaking_duration_s, 1),
        "wpm": round(wpm, 1),
        "fillers": {
            "total": filler_total,
            "hard": hard,
            "soft": soft,
            "per_100_words": round(filler_per_100, 2),
            "breakdown": dict(sorted(fillers.items(), key=lambda kv: -kv[1])),
            "events": events,
            "timeline": bins,
        },
        "timed_transcript": timed_transcript(words_t),
        "vocabulary": {
            "unique_words": len(set(tokens)),
            "ttr": round(ttr, 3),
            "mtld": round(mtld_val, 1),
            "content_word_ratio": round(content_ratio, 3),
            "top_repeated": top_repeated,
            "immediate_repeats": immediate_repeats,
        },
        "sentences": {
            "count": len(sentences),
            "mean_length": round(sent_mean, 1),
            "length_std": round(sent_std, 1),
        },
        "pauses": {
            "long_pause_count": len(long_pauses),
            "longest_pause_s": round(longest_pause, 1),
        },
        "time_used_ratio": round(time_used_ratio, 2),
        "sub_scores": sub_scores,
        "deterministic_score": deterministic_score,
        "benchmarks": {
            "wpm_ok_range": [120, 165],
            "fillers_per_100_ok_max": 2.0,
            "mtld_good_min": 55,
        },
    }
