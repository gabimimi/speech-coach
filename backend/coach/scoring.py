"""Combine deterministic metrics + LLM rubric into the result payload the browser and the agent use."""

from __future__ import annotations

import logging
from typing import Any

from . import config, metrics as metrics_mod, rubric as rubric_mod, stt
from .session import Session

logger = logging.getLogger("coach.scoring")

# Overall = weighted blend. The LLM never computes the overall; we do.
RUBRIC_WEIGHT = 0.6
DETERMINISTIC_WEIGHT = 0.4

# Tier names are placeholders until we settle the fun scale. Ordered low -> high.
TIERS: list[tuple[int, str]] = [
    (0, "Warming up"),
    (40, "Finding your voice"),
    (60, "Clear speaker"),
    (75, "Storyteller"),
    (90, "Orator"),
]


def tier_for(score: int) -> str:
    name = TIERS[0][1]
    for threshold, label in TIERS:
        if score >= threshold:
            name = label
    return name


def _base(session: Session) -> tuple[str, list[dict[str, Any]], dict[str, Any]]:
    """Returns (content_transcript, utterances, metrics).

    Two transcripts, two jobs:
      - Guava's live transcript (clean, dialog-optimized) -> content_transcript, used by the Claude rubric.
      - Whisper's verbatim transcript of the browser recording (keeps every "um") -> deterministic
        metrics: fillers, pace, vocabulary, pauses. Falls back to the live transcript if unavailable.
    """
    content_transcript = session.transcript_text()
    live_utterances = session.transcript_json()

    metric_text, metric_utts, source = content_transcript, live_utterances, "guava-live"
    if session.audio and stt.available():
        try:
            t = stt.transcribe(session.audio, session.audio_mime)
            if t.words:
                metric_text, metric_utts, source = t.text, t.as_utterances(), t.provider
        except Exception:
            logger.exception("[%s] recording transcription failed; metrics from live transcript", session.call_id)

    override = metrics_mod.fillers_from_versions(session.versions) if source == "guava-live" else None
    m = metrics_mod.compute_metrics(
        metric_text, metric_utts, session.speaking_duration_s(), target_seconds=config.SPEAKING_SECONDS,
        filler_override=override,
    )
    m["transcript_source"] = source
    m["verbatim_transcript"] = metric_text if source != "guava-live" else None
    if override is not None:
        m["fillers"]["recovered_from_partials"] = max(
            0, sum(override.values()) - sum(metrics_mod.count_fillers(content_transcript).values()))
    return content_transcript, live_utterances, m


def score_session(session: Session) -> dict[str, Any]:
    transcript, utterances, m = _base(session)
    r1, r2 = session.transcript_text(round=1), session.transcript_text(round=2)
    r = rubric_mod.evaluate(session.prompt["text"], r1, m, session.followup_question, r2)

    rubric_pct = (r.mean_score() - 1) / 4 * 100  # 1..5 -> 0..100
    overall = round(RUBRIC_WEIGHT * rubric_pct + DETERMINISTIC_WEIGHT * m["deterministic_score"])

    # Gates: fluent delivery can't rescue an answer that isn't an answer.
    caps: list[str] = []
    resp = r.dimensions["responsiveness"].score
    thesis = r.dimensions["thesis"].score
    if resp <= 1:
        overall, caps = min(overall, 20), caps + ["off-topic"]
    elif resp == 2:
        overall, caps = min(overall, 40), caps + ["mostly off-topic"]
    if thesis <= 1:
        overall, caps = min(overall, 45), caps + ["no position taken"]
    if m["words"] < 40:
        overall, caps = min(overall, 30), caps + ["too little said"]
    overall = max(0, min(100, overall))

    return {
        "call_id": session.call_id,
        "prompt": session.prompt,
        "followup_question": session.followup_question,
        "overall": overall,
        "tier": tier_for(overall),
        "transcript": transcript,
        "transcript_round1": r1,
        "transcript_round2": r2,
        "utterances": utterances,
        "metrics": m,
        "rubric": {
            "dimensions": {k: v.model_dump() for k, v in r.dimensions.items()},
            "mean": round(r.mean_score(), 2),
            "checklist": r.checklist.model_dump(),
            "summary": r.summary,
            "rewrites": [x.model_dump() for x in r.rewrites],
            "confidence_dips": [x.model_dump() for x in r.confidence_dips],
            "confidence_note": r.confidence_note,
        },
        "voice": r.voice.model_dump(),
        "flags": {
            "soft_limit_hit": session.soft_limit_hit,
            "hard_cap_hit": session.hard_cap_hit,
            "interruptions": session.interruptions,
            "rubric_available": True,
            "caps": caps,
        },
    }


def fallback_result(session: Session, error: str = "") -> dict[str, Any]:
    """Used when the LLM call fails: still return metrics so the session isn't wasted.
    The score is capped because delivery metrics alone say nothing about content."""
    transcript, utterances, m = _base(session)
    overall = min(m["deterministic_score"], 50)
    return {
        "call_id": session.call_id,
        "prompt": session.prompt,
        "followup_question": session.followup_question,
        "overall": overall,
        "tier": tier_for(overall),
        "transcript": transcript,
        "transcript_round1": session.transcript_text(round=1),
        "transcript_round2": session.transcript_text(round=2),
        "utterances": utterances,
        "metrics": m,
        "rubric": None,
        "voice": {
            "summary": (
                f"You spoke {m['words']} words at about {round(m['wpm'])} words per minute, with "
                f"{m['fillers']['total']} filler words. I couldn't run the full content review this time."
            ),
            "strength": (
                "You kept talking for the full time, which is the hardest part."
                if m["time_used_ratio"] >= 0.8 else
                f"You got started, and that's the hardest part. You used about {round(m['time_used_ratio'] * 100)} percent of your time."
            ),
            "fix": (
                "Watch the filler words." if m["fillers"]["per_100_words"] > 2
                else "Use more of your time next round." if m["time_used_ratio"] < 0.8
                else "Try varying your pace."
            ),
            "tip": "Tomorrow, state your position in your very first sentence.",
        },
        "flags": {
            "soft_limit_hit": session.soft_limit_hit,
            "hard_cap_hit": session.hard_cap_hit,
            "interruptions": session.interruptions,
            "rubric_available": False,
            "rubric_error": error[-400:],
            "caps": ["content review unavailable"],
        },
    }
