# Say It — five minutes a day to speak better

A daily speaking drill built on the [Guava](https://goguava.ai) voice SDK. Your coach reads you a
prompt, you argue it out loud for two minutes, the coach asks one follow-up question about what you
said, you answer it in one minute, and you get a score, a breakdown, and one thing to fix — narrated
by the coach and shown on screen. Think Duolingo, but for how well you express yourself.

```
browser (React + Vite) ──WebRTC audio──▶ Guava Dialog System ◀──WebSocket──▶ backend/ (Python)
        ▲                                                                    │ guava.Agent (the coach)
        └───────────── Guava WebRTC message channel (JSON) ◀────────────────┤ metrics + Claude rubric
        └───────────── HTTP /api/history, /api/config ◀─────────────────────┘ FastAPI + SQLite
```

## Run it

Two terminals.

**1. Backend** (Guava agent + scoring + API)

```bash
cd backend
cp .env.example .env         # fill in GUAVA_API_KEY, GUAVA_WEBRTC_CODE, ANTHROPIC_API_KEY
guava webrtc create-code     # paste the grtc-... code into .env
uv sync                      # installs guava-sdk, anthropic, fastapi, uvicorn
uv run main.py               # agent listens on the WebRTC code; API on http://127.0.0.1:8000
```

Other modes for testing without the browser:

```bash
uv run main.py --chat        # text-only session in the terminal
uv run main.py --local       # talk with your laptop mic/speakers
uv run pytest                # metric unit tests
```

**2. Frontend**

```bash
cd frontend
npm install
npm run dev                  # http://localhost:5173  (proxies /api to the backend)
```

Open the page, click **Start today's session**, allow the microphone, and talk.

## How a session works

| Phase | Coach (Guava task) | Screen |
| --- | --- | --- |
| briefing | greets, offers three topics (`multiple_choice` Field), then reads the chosen prompt and waits for "ready" | three topic cards (tap or say it), then the prompt card + *I'm ready* |
| speaking (round 1) | fixed `Say("Your two minutes start now.")`, then silence | countdown ring (calm → alarming), live mic waveform, live transcript |
| soft stop @ 2:00 | `send_instruction`: let them finish their thought, then wrap up | ring says *time!* |
| hard cap @ 2:30 | `send_instruction`: politely interrupt | |
| thinking | a small Claude call writes one follow-up question from the round-1 transcript | "thinking of a follow-up…" |
| speaking (round 2) | `Say(question)` + `Say("Your one minute starts now.")`, then silence | follow-up card, 1:00 ring |
| reviewing | "let me take a look…" while scoring runs (~5–10 s) | thinking animation |
| narrating | `add_info` + narrate task: score, summary, strength, fix, tip | full results dashboard + progress line |
| ended | `hangup` | *Go again* |

Everything the screen shows during the call arrives over `call.send_webrtc_message(...)` from the
agent; the browser's buttons go back through `call.sendMessage(...)` so the whole thing works with
sound off.

## Scoring

Two layers, combined in code (60 % rubric, 40 % metrics):

**Where the transcript comes from.** Guava's live transcript is tuned for clean dialog and drops most
"um"/"uh". So the browser records the mic during the speaking phase (`MediaRecorder`), uploads it to
`POST /api/audio/{call_id}` when the review starts, and the backend transcribes it with a
disfluency-preserving STT (`coach/stt.py`: Deepgram `filler_words=true`, or AssemblyAI
`disfluencies=true`). Word timestamps from that pass also give precise pause measurements. If no STT
key is set or the upload is late, we fall back to the live transcript and say so on screen.

**Deterministic metrics** (`backend/coach/metrics.py`, unit-tested): words per minute, filler
words per 100 words (hard: um/uh/er…; soft: like/you know/I mean/basically…), lexical diversity
(MTLD, which unlike TTR doesn't punish you for talking longer), content-word ratio, sentence-length
variation, long pauses (> 2 s between utterances), time used.

**Claude rubric** (`backend/coach/rubric.py`): thesis, justification, evidence, structure,
clarity, responsiveness, follow-up — each 1–5 against anchored level descriptions, plus a checklist
(thesis / justification / example / closing with extracted text), a summary, up to three
"you said → try this" phrasing upgrades, and a ≤60-word spoken summary for the coach. The
metrics are passed in as facts; output is forced through a tool schema, validated with pydantic,
temperature 0.

Reference points used for the benchmark bands (to be cited properly in the write-up):
conversational English ≈ 150–190 wpm and presentation guidance ≈ 120–160 wpm (Tauroza & Allison, 1990);
spontaneous speech ≈ 2–3 disfluencies per 100 words (Bortfeld et al., 2001);
MTLD (McCarthy & Jarvis, 2010); planning pauses > 1–2 s (Goldman-Eisler, 1968).

**Gates.** Delivery can't rescue content: responsiveness 1 caps the overall at 20, 2 caps at 40;
no thesis caps at 45; under 40 words caps at 30; if the Claude review fails, metrics-only caps at 50.
The page shows why a score was capped.

**Keeping the coach quiet — and the clock honest.** There's no server-side mute, and every
`send_instruction` during a round gives the dialog system a reason to take a turn (a periodic "stay
silent" reminder made it *repeat the start line*; a leftover start line once got delivered mid-answer).
So:

- The clock doesn't start when the task is issued. `on_agent_speech` watches for the fixed start line
  (`Say("Your two minutes start now.")`) and starts the clock ~2.5 s later; a fallback starts it anyway
  if the line is never detected.
- The browser gates both directions with the SDK's `setMicrophoneMuted` / `setRemoteMuted`: while the
  coach delivers its lines the user's mic is closed (no barge-in, so no leftover lines); while the clock
  runs the coach's audio is muted (anything it says is inaudible — it's still logged and counted as an
  interruption); at the deadline the coach is unmuted and the mic closes after a 3 s grace.
- The recorder pauses during "thinking" and while the coach talks, so Whisper only ever hears the user.

## Layout

```
backend/
  main.py            entrypoint (webrtc | --chat | --local)
  coach/agent.py     the Guava agent: tasks, handlers, browser messages
  coach/session.py   per-call state + timestamped transcript
  coach/metrics.py   deterministic metrics
  coach/rubric.py    Claude rubric (tool schema + pydantic)
  coach/scoring.py   blend + tiers + fallback
  coach/store.py     SQLite
  coach/api.py       FastAPI (config, history, session)
  coach/prompts.py   bundled prompts (NYT pipeline: next)
  tests/
frontend/
  src/App.tsx                 phase-driven single page
  src/lib/useCoachCall.ts     Guava WebRTC Call + message protocol
  src/components/             Countdown, Waveform, Results, Progress, Bits
```

## Next

- Daily prompts from NYT RSS → Claude, with the bundled list as offline fallback
- Golden-set consistency benchmark + transcript preprocessing experiment
- Prosody metrics from the post-call recording (Guava Conversations API)
- `--require-token` WebRTC codes if this ever goes public
