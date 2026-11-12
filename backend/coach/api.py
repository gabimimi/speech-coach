"""Small HTTP API for the frontend: config (WebRTC code), history, session detail.

Runs in a background thread next to the Guava agent (see main.py).
"""

from __future__ import annotations

import logging
import threading

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware

from . import config, store, stt
from .session import SessionRegistry

# Set by agent.py at import time so the upload endpoint can find live sessions.
sessions: SessionRegistry | None = None

logger = logging.getLogger("coach.api")

app = FastAPI(title="Speech Coach API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # dev convenience; the Vite dev server runs on another port
    allow_methods=["*"],
    allow_headers=["*"],
)

_runtime: dict[str, str] = {"webrtc_code": config.GUAVA_WEBRTC_CODE}


def set_webrtc_code(code: str) -> None:
    _runtime["webrtc_code"] = code


@app.get("/api/config")
def get_config():
    return {
        "webrtc_code": _runtime["webrtc_code"],
        "round1_seconds": config.ROUND1_SECONDS,
        "round2_seconds": config.ROUND2_SECONDS,
        "grace_seconds": config.GRACE_SECONDS,
        "scoring_enabled": bool(config.ANTHROPIC_API_KEY),
        "stt_enabled": stt.available(),
    }


@app.post("/api/audio/{call_id}")
async def upload_audio(call_id: str, request: Request):
    """Browser posts the speaking-phase recording here as soon as the review phase starts."""
    if sessions is None:
        raise HTTPException(503, "agent not running")
    s = sessions.get(call_id)
    if s is None:
        raise HTTPException(404, "no live session with that id")
    body = await request.body()
    s.audio = body
    s.audio_mime = request.headers.get("content-type", "audio/webm").split(";")[0]
    s.audio_ready.set()
    logger.info("[%s] received %d bytes of %s", call_id, len(body), s.audio_mime)
    return {"ok": True, "bytes": len(body)}


@app.get("/api/history")
def get_history(user_id: str = "anonymous"):
    return {"sessions": store.history(user_id), "streak_days": store.streak_days(user_id)}


@app.get("/api/session/{session_id}")
def get_session(session_id: str):
    res = store.get_session(session_id)
    if res is None:
        raise HTTPException(404, "session not found")
    return res


def start_in_background(port: int = config.API_PORT) -> threading.Thread:
    import uvicorn

    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    t = threading.Thread(target=server.run, name="coach-api", daemon=True)
    t.start()
    logger.info("API listening on http://127.0.0.1:%d", port)
    return t
