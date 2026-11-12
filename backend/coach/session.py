"""Per-call state: which phase we're in and the timestamped transcript of what the user said."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class Phase(str, Enum):
    BRIEFING = "briefing"     # agent greets + reads the prompt
    SPEAKING = "speaking"     # user talks (round 1 = the argument, round 2 = the follow-up); we record
    THINKING = "thinking"     # coach is composing the follow-up question
    REVIEWING = "reviewing"   # scoring in progress
    NARRATING = "narrating"   # agent delivers feedback
    ENDED = "ended"


@dataclass
class Utterance:
    utterance_id: str
    text: str
    first_seen: float   # monotonic seconds, first partial for this id
    last_seen: float    # monotonic seconds, most recent update
    round: int = 1

    def to_dict(self, t0: float) -> dict[str, Any]:
        return {
            "id": self.utterance_id,
            "text": self.text,
            "start_s": round(self.first_seen - t0, 2),
            "end_s": round(self.last_seen - t0, 2),
            "round": self.round,
        }


@dataclass
class Session:
    call_id: str
    user_id: str
    prompt: dict[str, Any] = field(default_factory=dict)
    phase: Phase = Phase.BRIEFING
    round: int = 1                                   # 1 = argument, 2 = follow-up answer
    round_started_at: dict[int, float] = field(default_factory=dict)   # monotonic
    round_ended_at: dict[int, float] = field(default_factory=dict)
    followup_question: str | None = None
    soft_limit_hit: bool = False
    hard_cap_hit: bool = False
    interruptions: int = 0   # times the agent spoke during the speaking phase
    clock_announced: bool = False  # agent has said the start line
    clock_running: bool = False
    topics: list[dict[str, Any]] = field(default_factory=list)   # the 3 offered prompts
    audio: bytes | None = None          # browser recording of the speaking phase
    audio_mime: str = "audio/webm"
    audio_ready: threading.Event = field(default_factory=threading.Event)
    utterances: list[Utterance] = field(default_factory=list)
    _by_id: dict[str, Utterance] = field(default_factory=dict)
    # Every version of every utterance (interim + final). Guava's STT "corrects" partials and tends
    # to drop fillers in the process, so we count fillers across all versions, not just the last.
    versions: dict[str, list[str]] = field(default_factory=dict)
    _timers: list[threading.Timer] = field(default_factory=list)
    lock: threading.Lock = field(default_factory=threading.Lock)

    # --- transcript -------------------------------------------------------
    def record_utterance(self, utterance_id: str | None, text: str) -> Utterance:
        now = time.monotonic()
        key = utterance_id or f"anon-{len(self.utterances)}"
        with self.lock:
            self.versions.setdefault(key, []).append(text)
            u = self._by_id.get(key)
            if u is None:
                u = Utterance(key, text, now, now, round=self.round)
                self._by_id[key] = u
                self.utterances.append(u)
            else:
                u.text = text
                u.last_seen = now
        return u

    @property
    def speaking_started_at(self) -> float | None:
        return self.round_started_at.get(1)

    def transcript_text(self, round: int | None = None) -> str:
        with self.lock:
            return " ".join(u.text.strip() for u in self.utterances
                            if u.text.strip() and (round is None or u.round == round))

    def transcript_json(self) -> list[dict[str, Any]]:
        t0 = self.speaking_started_at or (self.utterances[0].first_seen if self.utterances else 0.0)
        with self.lock:
            return [u.to_dict(t0) for u in self.utterances]

    def prepare_round(self, n: int) -> None:
        """Coach is about to deliver the start line; the clock has NOT started."""
        self.round = n
        self.soft_limit_hit = False
        self.hard_cap_hit = False
        self.clock_announced = False
        self.clock_running = False

    def start_clock(self, n: int) -> None:
        self.round_started_at[n] = time.monotonic()
        self.clock_running = True

    def end_round(self, n: int) -> None:
        self.round_ended_at[n] = time.monotonic()

    def round_duration_s(self, n: int) -> float:
        start = self.round_started_at.get(n)
        if start is None:
            return 0.0
        end = self.round_ended_at.get(n)
        if end is None:
            last = [u.last_seen for u in self.utterances if u.round == n]
            end = max(last) if last else time.monotonic()
        return max(0.0, end - start)

    def speaking_duration_s(self) -> float:
        """Total time the user had the floor, across rounds."""
        return sum(self.round_duration_s(n) for n in self.round_started_at)

    # --- timers -----------------------------------------------------------
    def schedule(self, delay_s: float, fn, *args) -> None:
        t = threading.Timer(delay_s, fn, args=args)
        t.daemon = True
        self._timers.append(t)
        t.start()

    def cancel_timers(self) -> None:
        for t in self._timers:
            t.cancel()
        self._timers.clear()


class SessionRegistry:
    """Thread-safe map of call_id -> Session."""

    def __init__(self) -> None:
        self._sessions: dict[str, Session] = {}
        self._lock = threading.Lock()

    def create(self, call_id: str, user_id: str, prompt: dict[str, Any] | None = None) -> Session:
        s = Session(call_id=call_id, user_id=user_id, prompt=prompt or {})
        with self._lock:
            self._sessions[call_id] = s
        return s

    def get(self, call_id: str) -> Session | None:
        with self._lock:
            return self._sessions.get(call_id)

    def remove(self, call_id: str) -> None:
        with self._lock:
            s = self._sessions.pop(call_id, None)
        if s:
            s.cancel_timers()
