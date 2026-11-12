"""LLM rubric scoring with Claude.

Consistency measures:
  - anchored 1-5 level descriptions per dimension
  - deterministic metrics are passed in as facts (the model must not re-estimate them)
  - output forced through a tool schema and validated with pydantic
  - one retry on validation failure (the SDK no longer exposes temperature; anchors + schema do the work)
"""

from __future__ import annotations

import json
import logging
from typing import Any

from pydantic import BaseModel, Field, ValidationError, field_validator

from . import config

logger = logging.getLogger("coach.rubric")

DIMENSIONS = ["thesis", "justification", "evidence", "structure", "clarity", "responsiveness", "followup"]


class Dimension(BaseModel):
    score: int = Field(ge=1, le=5)
    note: str = Field(description="One sentence, specific, quoting the speaker where possible.")


class ChecklistItem(BaseModel):
    present: bool
    text: str = Field(default="", description="Extracted/paraphrased content, or empty if absent.")


class Checklist(BaseModel):
    thesis: ChecklistItem
    justification: ChecklistItem
    example: ChecklistItem
    closing: ChecklistItem


class Rewrite(BaseModel):
    you_said: str
    try_this: str
    why: str


class ConfidenceDip(BaseModel):
    window: str = Field(description="e.g. '0:30–0:45'")
    topic: str = Field(description="What the speaker was talking about right then, in a few words.")
    why: str = Field(description="One sentence: what likely made this part harder to say.")
    tip: str = Field(description="One concrete thing to prepare or practice for this kind of moment.")


class Voice(BaseModel):
    summary: str = Field(description="<= 60 words, written to be spoken aloud, warm, second person.")
    strength: str
    fix: str
    tip: str


class RubricResult(BaseModel):
    dimensions: dict[str, Dimension]
    checklist: Checklist
    summary: str = Field(description="2-3 sentences: what the speaker argued.")
    rewrites: list[Rewrite] = Field(default_factory=list, max_length=3)
    confidence_dips: list[ConfidenceDip] = Field(default_factory=list, max_length=3)
    confidence_note: str = Field(default="", description="One or two sentences on where confidence held and where it wobbled.")
    voice: Voice

    @field_validator("dimensions")
    @classmethod
    def all_dimensions_present(cls, v: dict[str, Dimension]) -> dict[str, Dimension]:
        missing = [d for d in DIMENSIONS if d not in v]
        if missing:
            raise ValueError(f"missing dimensions: {missing}")
        return v

    def mean_score(self) -> float:
        return sum(d.score for d in self.dimensions.values()) / len(self.dimensions)


SYSTEM_PROMPT = """You are a calm, encouraging public-speaking coach. You evaluate a transcript of a person who was given a prompt and asked to argue a position out loud for about three minutes, unprepared.

The session has two rounds: first the speaker argues the prompt (about two minutes), then the coach asks one follow-up question and the speaker answers it (about one minute). You will receive: the prompt, the round-1 transcript, the follow-up question, the round-2 transcript (all speech-to-text, so punctuation may be imperfect), and measured metrics (pace, fillers, vocabulary, pauses). Treat the metrics as facts; do not re-estimate them. Your job is to judge CONTENT and EXPRESSION, not grammar or accent. Do not correct grammar. Never comment on the speaker's English level or nationality.

Score each dimension 1-5 using these anchors. Be consistent: the same transcript must always get the same scores.

thesis — Is there a clear position?
 1: No position taken.  2: Position is unclear or contradicts itself.  3: Position is implied but never stated plainly.  4: Clear position, stated somewhere in the middle or late.  5: Clear position stated early and returned to.

justification — Reasons for the position.
 1: None.  2: One vague reason.  3: One clear reason, or two vague ones.  4: Two distinct, clear reasons.  5: Two or more distinct reasons, each developed.

evidence — Concrete support (example, anecdote, fact, scenario).
 1: None.  2: A generic example ("people say...").  3: One concrete example, loosely tied.  4: One concrete example clearly tied to a reason.  5: Multiple concrete examples tied to reasons.

structure — Organization and signposting.
 1: Stream of consciousness.  2: Some grouping, hard to follow.  3: Recognizable beginning/middle, weak or missing close.  4: Clear arc with signposts ("first", "second", "so").  5: Clear arc, signposts, and a deliberate closing line that echoes the thesis.

clarity — Precision of language.
 1: Mostly vague ("things", "stuff", "good/bad") and unfinished sentences.  2: Frequently vague.  3: Mix of precise and vague; some sentences trail off.  4: Mostly precise, sentences land.  5: Precise, vivid word choice; every sentence lands.

responsiveness — Did they argue THIS prompt?
 1: Talked about something else.  2: Drifted for most of the time.  3: On topic but shallow or partly off.  4: On topic throughout.  5: On topic, and engaged the strongest counterpoint.

followup — How well did they answer the coach's follow-up question (round 2)?
 1: Did not answer, or round 2 is empty.  2: Restated round 1 without addressing the question.  3: Addressed it partially or vaguely.  4: Answered it directly.  5: Answered it directly and tied the answer back to their thesis.

You will also get a TIMED TRANSCRIPT (verbatim, with [m:ss] markers every 15 seconds) and the timestamps of every filler word. Use them to find up to three CONFIDENCE DIPS: stretches where fillers cluster or sentences fall apart. For each, name the window, what the speaker was talking about right then, why that part was probably harder (new idea, counterargument, a number they weren't sure of, transition between points…), and one concrete tip. If fillers are spread evenly or absent, return an empty list and say so in confidence_note. Never shame; frame dips as "where to prepare".

Also extract a checklist (thesis / justification / example / closing: present + the text), a 2-3 sentence summary of what they argued, up to three rewrites ("you said" -> "try this" -> "why") that upgrade phrasing for impact or precision (never grammar fixes), and a VOICE block that will be read aloud by a voice agent: a summary of at most 60 words, one strength, one fix, one tip for tomorrow. The voice block must be warm, concrete, and quote the speaker's own words at least once.

Return your evaluation by calling the submit_evaluation tool exactly once."""


def _tool_schema() -> dict[str, Any]:
    dim = {"type": "object", "properties": {"score": {"type": "integer", "minimum": 1, "maximum": 5},
                                            "note": {"type": "string"}}, "required": ["score", "note"]}
    item = {"type": "object", "properties": {"present": {"type": "boolean"}, "text": {"type": "string"}},
            "required": ["present", "text"]}
    return {
        "name": "submit_evaluation",
        "description": "Submit the structured evaluation of the speech.",
        "input_schema": {
            "type": "object",
            "properties": {
                "dimensions": {"type": "object", "properties": {d: dim for d in DIMENSIONS}, "required": DIMENSIONS},
                "checklist": {"type": "object",
                              "properties": {k: item for k in ["thesis", "justification", "example", "closing"]},
                              "required": ["thesis", "justification", "example", "closing"]},
                "summary": {"type": "string"},
                "rewrites": {"type": "array", "maxItems": 3, "items": {
                    "type": "object",
                    "properties": {"you_said": {"type": "string"}, "try_this": {"type": "string"}, "why": {"type": "string"}},
                    "required": ["you_said", "try_this", "why"]}},
                "confidence_dips": {"type": "array", "maxItems": 3, "items": {
                    "type": "object",
                    "properties": {k: {"type": "string"} for k in ["window", "topic", "why", "tip"]},
                    "required": ["window", "topic", "why", "tip"]}},
                "confidence_note": {"type": "string"},
                "voice": {"type": "object",
                          "properties": {k: {"type": "string"} for k in ["summary", "strength", "fix", "tip"]},
                          "required": ["summary", "strength", "fix", "tip"]},
            },
            "required": ["dimensions", "checklist", "summary", "rewrites", "confidence_dips", "confidence_note", "voice"],
        },
    }


def build_user_message(prompt_text: str, transcript: str, metrics: dict[str, Any],
                       followup_question: str | None = None, transcript_r2: str = "") -> str:
    facts = {
        "words": metrics["words"],
        "speaking_seconds": metrics["speaking_seconds"],
        "words_per_minute": metrics["wpm"],
        "fillers_per_100_words": metrics["fillers"]["per_100_words"],
        "filler_breakdown": metrics["fillers"]["breakdown"],
        "lexical_diversity_mtld": metrics["vocabulary"]["mtld"],
        "top_repeated_words": metrics["vocabulary"]["top_repeated"],
        "long_pauses_over_2s": metrics["pauses"]["long_pause_count"],
    }
    return (
        f"PROMPT GIVEN TO THE SPEAKER:\nArgue for or against: {prompt_text}\n\n"
        f"MEASURED METRICS (facts, across both rounds):\n{json.dumps(facts, indent=2)}\n\n"
        f"ROUND 1 TRANSCRIPT (the argument):\n{transcript.strip() or '(the speaker said nothing)'}\n\n"
        f"COACH'S FOLLOW-UP QUESTION:\n{followup_question or '(no follow-up was asked)'}\n\n"
        f"ROUND 2 TRANSCRIPT (the answer):\n{transcript_r2.strip() or '(the speaker said nothing)'}\n\n"
        f"TIMED TRANSCRIPT (verbatim, both rounds back to back):\n{metrics.get('timed_transcript') or '(unavailable)'}\n\n"
        f"FILLER TIMESTAMPS: {json.dumps([[round(e['t']), e['word']] for e in metrics['fillers'].get('events', [])])}"
    )


FALLBACK_FOLLOWUPS = [
    "What's the strongest argument against your position, and why doesn't it change your mind?",
    "If you had to convince someone who completely disagrees, what's the one example you'd use?",
    "What would have to be true for you to switch sides?",
]

FOLLOWUP_SYSTEM = """You are a speaking coach. The speaker just argued a prompt for two minutes. Write ONE follow-up question for them to answer out loud in one minute.

Rules: it must respond to something they actually said (quote or paraphrase a phrase of theirs), push on the weakest or most interesting part of their argument, be answerable in a minute, and be a single sentence of at most 30 words. Friendly, not hostile. No preamble, no quotes around it, output only the question."""


def followup_question(prompt_text: str, transcript: str) -> str:
    """Small, fast Claude call between rounds. Falls back to a generic question on any failure."""
    import random

    if not config.ANTHROPIC_API_KEY or len(transcript.split()) < 15:
        return random.choice(FALLBACK_FOLLOWUPS)
    try:
        import anthropic

        client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
        resp = client.messages.create(
            model=config.ANTHROPIC_MODEL,
            max_tokens=120,
            system=FOLLOWUP_SYSTEM,
            messages=[{"role": "user", "content": f"PROMPT: {prompt_text}\n\nWHAT THEY SAID:\n{transcript.strip()}"}],
        )
        text = "".join(getattr(b, "text", "") for b in resp.content).strip().strip('"')
        if 8 <= len(text) <= 300 and "?" in text:
            return text
        logger.warning("follow-up looked off (%r); using fallback", text[:80])
    except Exception:
        logger.exception("follow-up generation failed; using fallback")
    return random.choice(FALLBACK_FOLLOWUPS)


def evaluate(prompt_text: str, transcript: str, metrics: dict[str, Any],
             followup_q: str | None = None, transcript_r2: str = "") -> RubricResult:
    if not config.ANTHROPIC_API_KEY:
        raise RuntimeError("ANTHROPIC_API_KEY is not set")

    import anthropic  # imported lazily so the agent can start without it for chat tests

    client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
    user_msg = build_user_message(prompt_text, transcript, metrics, followup_q, transcript_r2)
    messages: list[dict[str, Any]] = [{"role": "user", "content": user_msg}]

    last_err: Exception | None = None
    for attempt in range(2):
        resp = client.messages.create(
            model=config.ANTHROPIC_MODEL,
            max_tokens=2000,
            system=SYSTEM_PROMPT,
            tools=[_tool_schema()],
            tool_choice={"type": "tool", "name": "submit_evaluation"},
            messages=messages,
        )
        tool_input = next((b.input for b in resp.content if getattr(b, "type", "") == "tool_use"), None)
        try:
            return RubricResult.model_validate(tool_input)
        except ValidationError as exc:
            last_err = exc
            logger.warning("rubric validation failed (attempt %d): %s", attempt + 1, exc)
            messages = [
                {"role": "user", "content": user_msg},
                {"role": "assistant", "content": resp.content},
                {"role": "user", "content": f"Your submission failed validation: {exc}. Call the tool again with a corrected evaluation."},
            ]
    raise RuntimeError(f"rubric evaluation failed: {last_err}")
