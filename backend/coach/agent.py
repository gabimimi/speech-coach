"""The coach agent.

Call flow (one call == one practice session):

    briefing  -> greet, read the prompt, wait for "ready"
    speaking  -> round 1: the argument (~2 min). Coach is silent.
    thinking  -> coach composes a follow-up question from what was said (small Claude call)
    speaking  -> round 2: answer the follow-up (~1 min). Coach is silent.
    reviewing -> score everything (Whisper metrics + Claude rubric)
    narrating -> deliver a short spoken summary; the browser shows the full breakdown
    ended     -> hang up

Everything the browser needs is pushed over Guava's WebRTC message channel
(call.send_webrtc_message). See `send()` for the message shapes.

On silence: Guava's dialog system is built to take turns, and every instruction we send gives it
a reason to speak. So during a round we send *nothing* until the timer fires, we fix the opening
line with a `Say` so it can't improvise a preamble, and if it talks anyway we count it and
correct it once.
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any

import guava
from guava.events import AgentSpeechEvent, BotSessionEnded, CallerSpeechEvent, WebRTCMessageEvent

from . import api, config, prompts, rubric, scoring, store
from .session import Phase, Session, SessionRegistry

logger = logging.getLogger("coach.agent")

sessions = SessionRegistry()
api.sessions = sessions

STT_LOG_DIR = config.BACKEND_DIR / "logs"

SILENCE_RULES = (
    "Rules, no exceptions: never respond, never acknowledge, never say 'mm-hm', 'right', 'great point', "
    "or any backchannel; never ask a question; never fill a pause; never repeat the start line. When the "
    "caller pauses, hesitates, says 'um', or goes quiet for a long time, that is NOT your turn: they are "
    "thinking, and you remain silent. Even if the caller seems to address you, stay silent unless they "
    "clearly say they are finished (for example 'I'm done', 'that's it', 'I'm finished'). You will "
    "receive an explicit instruction when time is up; until then, silence is the correct behavior."
)

COMPLETION_RULES = (
    "ONLY when the caller explicitly says they are finished, or after you receive the time-is-up "
    "instruction and the caller has stopped speaking. A pause is never completion."
)


def _stt_log(session: Session, who: str, text: str, utterance_id: str | None) -> None:
    """Append every raw speech event to logs/<call_id>.jsonl so we can inspect what the STT delivers."""
    try:
        STT_LOG_DIR.mkdir(exist_ok=True)
        with open(STT_LOG_DIR / f"{session.call_id}.jsonl", "a") as f:
            f.write(json.dumps({"t": round(time.time(), 3), "who": who, "phase": session.phase.value,
                                "round": session.round, "id": utterance_id, "text": text}) + "\n")
    except Exception:
        pass


agent = guava.Agent(
    name="Sol",
    organization="Speech Coach",
    purpose="Coach the caller through a short speaking exercise and give them feedback.",
)


# --------------------------------------------------------------------------
# Browser messaging
# --------------------------------------------------------------------------

def send(call: guava.Call, msg_type: str, **payload: Any) -> None:
    """Push a JSON message to the browser. Silently no-ops for non-WebRTC calls (chat/phone tests)."""
    try:
        call.send_webrtc_message({"type": msg_type, **payload})
    except Exception as exc:  # non-webrtc call, or channel closed
        logger.debug("send(%s) skipped: %s", msg_type, exc)


def set_phase(call: guava.Call, session: Session, phase: Phase) -> None:
    session.phase = phase
    logger.info("[%s] phase -> %s (round %d)", session.call_id, phase.value, session.round)
    send(call, "phase", phase=phase.value, round=session.round)


# --------------------------------------------------------------------------
# Briefing
# --------------------------------------------------------------------------

@agent.on_call_start
def on_call_start(call: guava.Call) -> None:
    user_id = "local"
    try:
        if call.call_info.call_type == "webrtc":
            user_id = str(call.call_info.custom_payload.get("userId") or "anonymous")
    except Exception:
        pass

    recent = store.recent_prompt_texts(user_id, limit=10)
    session = sessions.create(call.id, user_id)
    session.topics = prompts.pick_topics(exclude_texts=recent, n=3)
    logger.info("[%s] call started for user=%s topics=%s", call.id, user_id, [t["label"] for t in session.topics])

    send(call, "phase", phase=Phase.BRIEFING.value, round=1)
    send(call, "topics", topics=session.topics)
    send(call, "config", call_id=call.id, round1_seconds=config.ROUND1_SECONDS,
         round2_seconds=config.ROUND2_SECONDS, grace_seconds=config.GRACE_SECONDS)

    labels = [t["label"] for t in session.topics]
    menu = f"{labels[0]}, {labels[1]}, or {labels[2]}"
    call.set_task(
        "topic",
        objective="Welcome the caller, explain the format, and find out which topic they want today.",
        checklist=[
            guava.Say(
                "Hey, welcome back to your daily speaking practice! Here's how it works: I'll give you "
                "a prompt and you'll have two minutes to argue your point out loud. Then I'll ask you one "
                "follow-up question and you'll get one more minute to answer it."
            ),
            guava.Field(
                key="topic",
                field_type="multiple_choice",
                choices=labels,
                question=f"What do you feel like talking about today: {menu}?",
            ),
        ],
        completion_criteria="The caller has picked one of the three topics.",
    )


@agent.on_task_complete("topic")
def on_topic_complete(call: guava.Call) -> None:
    session = sessions.get(call.id)
    if not session:
        return
    choice = (call.get_field("topic") or "").strip().lower()
    chosen = next((t for t in session.topics if t["label"].lower() == choice), None)
    if chosen is None:  # fuzzy: the model sometimes returns the category or a paraphrase
        chosen = next((t for t in session.topics if choice and (choice in t["label"] or t["category"] in choice)), session.topics[0])
    session.prompt = chosen
    logger.info("[%s] topic=%r prompt=%r", call.id, choice, chosen["text"])
    send(call, "prompt", **chosen)

    call.set_task(
        "prompt",
        objective="Read the caller their prompt and confirm they're ready to start.",
        checklist=[
            guava.Say(f"{chosen['label'].capitalize()} it is. Here's your prompt. {chosen['framing']} {chosen['text']}"),
            "Ask the caller if they're ready to begin. If they want the prompt repeated, repeat it once. "
            "Do not give them any tips, examples, or opinions about the prompt.",
        ],
        completion_criteria="The caller has confirmed they are ready to begin speaking.",
    )


# --------------------------------------------------------------------------
# Round 1: the argument
# --------------------------------------------------------------------------

@agent.on_task_complete("prompt")
def on_prompt_complete(call: guava.Call) -> None:
    session = sessions.get(call.id)
    if not session:
        return
    _start_round(call, session, 1)


def _start_round(call: guava.Call, session: Session, n: int) -> None:
    """Hand the floor to the coach for its start line. The clock starts in _clock_start, once the
    coach has actually said it (detected in on_agent_speech), so the caller never loses seconds to
    the preamble and the coach never has a leftover line to blurt out mid-answer."""
    session.prepare_round(n)
    set_phase(call, session, Phase.SPEAKING)   # browser: mic closed, waiting for the start line

    if n == 1:
        opening = [guava.Say("Your two minutes start now.")]
        objective = (
            "SILENT LISTENING EXERCISE, ROUND ONE. Say the start line from the checklist and then say "
            "NOTHING for the next two minutes while the caller argues the prompt. " + SILENCE_RULES
        )
    else:
        opening = [
            guava.Say(f"Thanks. Here's my follow-up question. {session.followup_question}"),
            guava.Say("Your one minute starts now."),
        ]
        objective = (
            "SILENT LISTENING EXERCISE, ROUND TWO. Say the two lines from the checklist, in order, and "
            "then say NOTHING for the next minute while the caller answers. Do not rephrase the question, "
            "do not add hints. " + SILENCE_RULES
        )

    call.set_task(f"listen{n}", objective=objective, checklist=opening, completion_criteria=COMPLETION_RULES)

    # Safety net: if the start line is never detected (paraphrased), start the clock anyway.
    session.schedule(25 if n == 2 else 12, _clock_start, call, session, n, "fallback")


START_LINE_LEAD_S = 2.5   # on_agent_speech fires as the line begins; this is roughly how long it takes to say


def _clock_start(call: guava.Call, session: Session, n: int, why: str = "start-line") -> None:
    if session.phase != Phase.SPEAKING or session.round != n or session.clock_running:
        return
    session.start_clock(n)
    seconds = config.ROUND1_SECONDS if n == 1 else config.ROUND2_SECONDS
    logger.info("[%s] round %d clock started (%s): %ds", session.call_id, n, why, seconds)
    # browser: open mic, start/resume recording, mute the coach's audio
    send(call, "timer", round=n, seconds=seconds, started_at_ms=int(time.time() * 1000))
    session.schedule(seconds, _soft_stop, call, session, n)
    session.schedule(seconds + config.GRACE_SECONDS, _hard_stop, call, session, n)


def _soft_stop(call: guava.Call, session: Session, n: int) -> None:
    if session.phase != Phase.SPEAKING or session.round != n:
        return
    session.soft_limit_hit = True
    logger.info("[%s] round %d soft limit reached", session.call_id, n)
    send(call, "timer_end", round=n, reason="soft")
    call.send_instruction(
        f"Time is up. As soon as the caller pauses, say 'And that's time.' and complete the listen{n} "
        "task. Do not comment on what they said."
    )


def _hard_stop(call: guava.Call, session: Session, n: int) -> None:
    if session.phase != Phase.SPEAKING or session.round != n:
        return
    session.hard_cap_hit = True
    logger.info("[%s] round %d hard cap reached", session.call_id, n)
    send(call, "timer_end", round=n, reason="hard")
    call.send_instruction(
        "You must wrap up now. Politely interrupt at the next breath: 'I'm going to stop you there, "
        f"that's time.' Then complete the listen{n} task immediately."
    )


@agent.on_agent_speech
def on_agent_speech(call: guava.Call, event: AgentSpeechEvent) -> None:
    session = sessions.get(call.id)
    if not session:
        return
    text = (event.utterance or "").strip()
    _stt_log(session, "agent", text, getattr(event, "utterance_id", None))
    if session.phase != Phase.SPEAKING or not text:
        return
    low = text.lower()
    if not session.clock_announced:
        if "start" in low and "now" in low:   # "Your two minutes start now." / "Your one minute starts now."
            session.clock_announced = True
            session.schedule(START_LINE_LEAD_S, _clock_start, call, session, session.round)
        return  # the fixed opening lines (and, in round 2, the question) are expected
    if session.soft_limit_hit or session.hard_cap_hit:
        return  # wrap-up lines are expected
    # The agent spoke during the monologue. The browser has its audio muted, so the caller didn't
    # hear it; still count it and correct it once.
    session.interruptions += 1
    logger.warning("[%s] agent interrupted the caller (#%d): %r", session.call_id, session.interruptions, text)
    send(call, "interruption", count=session.interruptions)
    call.send_instruction(
        "You spoke while the caller was practicing. Do not apologize and do not say anything. "
        "Return to complete silence until you are told time is up."
    )


@agent.on_caller_speech
def on_caller_speech(call: guava.Call, event: CallerSpeechEvent) -> None:
    session = sessions.get(call.id)
    if not session or session.phase != Phase.SPEAKING:
        return
    _stt_log(session, "caller", event.utterance, event.utterance_id)
    u = session.record_utterance(event.utterance_id, event.utterance)
    if not session.clock_running:
        return  # the coach is still delivering the start line; the browser mic is closed anyway
    t0 = session.round_started_at.get(u.round, u.first_seen)
    send(call, "transcript", id=u.utterance_id, text=u.text, round=u.round, start_s=round(u.first_seen - t0, 2))


# --------------------------------------------------------------------------
# Between rounds: compose the follow-up
# --------------------------------------------------------------------------

@agent.on_task_complete("listen1")
def on_round1_complete(call: guava.Call) -> None:
    session = sessions.get(call.id)
    if not session:
        return
    session.cancel_timers()
    session.end_round(1)
    set_phase(call, session, Phase.THINKING)

    # Generating the question takes a few seconds; the coach says nothing here and the browser
    # keeps the mic closed and the recorder paused.
    t0 = time.monotonic()
    session.followup_question = rubric.followup_question(session.prompt["text"], session.transcript_text(round=1))
    logger.info("[%s] follow-up in %.1fs: %r", session.call_id, time.monotonic() - t0, session.followup_question)
    send(call, "followup", question=session.followup_question)

    _start_round(call, session, 2)


# --------------------------------------------------------------------------
# Review + narration
# --------------------------------------------------------------------------

@agent.on_task_complete("listen2")
def on_round2_complete(call: guava.Call) -> None:
    session = sessions.get(call.id)
    if not session:
        return
    session.cancel_timers()
    session.end_round(2)
    set_phase(call, session, Phase.REVIEWING)

    call.send_instruction(
        "Tell the caller you're going to take a careful look at what they said and it'll take a "
        "moment. Then wait silently for further instructions."
    )
    session.schedule(25, _still_reviewing, call, session)

    # The browser uploads its recording as soon as it sees the 'reviewing' phase; give it a moment.
    if session.audio_ready.wait(timeout=config.AUDIO_UPLOAD_WAIT_S):
        logger.info("[%s] audio received, scoring with recording", session.call_id)
    else:
        logger.warning("[%s] no audio upload within %.0fs; scoring from live transcript",
                       session.call_id, config.AUDIO_UPLOAD_WAIT_S)

    try:
        result = scoring.score_session(session)
    except Exception as exc:
        logger.exception("[%s] scoring failed", session.call_id)
        result = scoring.fallback_result(session, error=f"{type(exc).__name__}: {exc}")

    try:
        store.save_session(session, result)
    except Exception:
        logger.exception("[%s] could not persist session", session.call_id)

    send(call, "results", **result)
    set_phase(call, session, Phase.NARRATING)

    voice = result.get("voice", {})
    call.add_info(
        "feedback for the caller",
        {
            "overall_score_out_of_100": result.get("overall"),
            "tier": result.get("tier"),
            "spoken_summary": voice.get("summary"),
            "one_strength": voice.get("strength"),
            "one_thing_to_fix": voice.get("fix"),
            "one_tip_for_tomorrow": voice.get("tip"),
        },
    )
    call.set_task(
        "narrate",
        objective=(
            "Deliver the feedback warmly and specifically in about thirty to forty-five seconds, using "
            "the 'feedback for the caller' information: give the overall score, the spoken summary, "
            "one strength, one thing to fix, and one tip for tomorrow. Mention that the full breakdown "
            "is on their screen. Do NOT ask the caller any questions and do not invite questions. "
            "Finish with: 'Same time tomorrow. Bye for now!' and then complete this task."
        ),
        completion_criteria="The feedback has been delivered and the goodbye line has been said.",
    )


def _still_reviewing(call: guava.Call, session: Session) -> None:
    if session.phase == Phase.REVIEWING:
        call.send_instruction("Say one short line like 'Almost there, just finishing up.' and then wait silently.")


@agent.on_task_complete("narrate")
def on_narrate_complete(call: guava.Call) -> None:
    session = sessions.get(call.id)
    if session:
        set_phase(call, session, Phase.ENDED)
    call.hangup()


# --------------------------------------------------------------------------
# Buttons from the browser (for people with sound off)
# --------------------------------------------------------------------------

@agent.on_webrtc_message
def on_webrtc_message(call: guava.Call, event: WebRTCMessageEvent) -> None:
    session = sessions.get(call.id)
    if not session:
        return
    kind = event.payload.get("type")
    logger.info("[%s] browser message: %s", call.id, kind)

    if kind == "choose" and session.phase == Phase.BRIEFING:
        label = str(event.payload.get("label", ""))
        call.send_instruction(
            f"The caller tapped '{label}' on screen. Record the topic field as '{label}' and complete "
            "the topic task now, without asking again."
        )
    elif kind == "ready" and session.phase == Phase.BRIEFING:
        call.send_instruction(
            "The caller pressed the Ready button on screen. Treat that as confirmation that they are "
            "ready and complete the prompt task now."
        )
    elif kind == "done" and session.phase == Phase.SPEAKING and session.clock_running:
        session.soft_limit_hit = True  # so the wrap-up line isn't counted as an interruption
        session.cancel_timers()
        send(call, "timer_end", round=session.round, reason="done")  # browser unmutes the coach
        call.send_instruction(
            f"The caller pressed the Done button on screen. Say 'Great, that's time.' and complete the "
            f"listen{session.round} task now."
        )


@agent.on_session_end
def on_session_end(call: guava.Call, event: BotSessionEnded) -> None:
    logger.info("[%s] session ended", call.id)
    sessions.remove(call.id)
