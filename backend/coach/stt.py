"""Disfluency-preserving transcription of the user's recorded audio.

Guava's live transcript is tuned for clean dialog and tends to drop "um"/"uh". For honest filler
counts we transcribe the browser recording ourselves with a provider that keeps them.

Providers (pick via STT_PROVIDER env):
  - whisper    : open-source Whisper (faster-whisper) run locally in a side uv env — default
  - deepgram   : POST /v1/listen?filler_words=true   (hosted; off unless a key is set)
  - assemblyai : upload + create transcript with disfluencies=true, then poll (hosted)

Returns a Transcript(text, words=[{word, start_s, end_s}]) or raises.
"""

from __future__ import annotations

import json
import logging
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

from . import config

WORKER = Path(__file__).resolve().parent / "whisper_worker.py"

logger = logging.getLogger("coach.stt")


@dataclass
class Transcript:
    text: str
    words: list[dict[str, Any]] = field(default_factory=list)  # {word, start_s, end_s}
    provider: str = ""

    def as_utterances(self) -> list[dict[str, Any]]:
        """One pseudo-utterance per word so metrics.compute_metrics can measure pauses precisely."""
        return [{"id": str(i), "text": w["word"], "start_s": w["start_s"], "end_s": w["end_s"]}
                for i, w in enumerate(self.words)]


def available() -> bool:
    p = config.STT_PROVIDER
    if p == "whisper":
        return shutil.which("uv") is not None
    return (p == "deepgram" and bool(config.DEEPGRAM_API_KEY)) or (p == "assemblyai" and bool(config.ASSEMBLYAI_API_KEY))


def transcribe(audio: bytes, mime: str = "audio/webm") -> Transcript:
    if config.STT_PROVIDER == "whisper":
        return _whisper(audio, mime)
    if config.STT_PROVIDER == "deepgram":
        return _deepgram(audio, mime)
    if config.STT_PROVIDER == "assemblyai":
        return _assemblyai(audio)
    raise RuntimeError(f"unknown STT_PROVIDER {config.STT_PROVIDER!r}")


# --- Whisper (local, open source) ---------------------------------------------

_EXT = {"audio/webm": ".webm", "audio/ogg": ".ogg", "audio/mp4": ".m4a", "audio/wav": ".wav", "audio/mpeg": ".mp3"}


def _whisper(audio: bytes, mime: str) -> Transcript:
    t0 = time.monotonic()
    with tempfile.NamedTemporaryFile(suffix=_EXT.get(mime, ".webm"), delete=False) as f:
        f.write(audio)
        path = f.name
    try:
        cmd = ["uv", "run", "--python", config.WHISPER_PYTHON, "--no-project",
               "--with", "faster-whisper", "--with", "av==15.0.0",  # newer PyAV breaks faster-whisper
               str(WORKER), path, config.WHISPER_MODEL]
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=config.WHISPER_TIMEOUT_S)
        if out.returncode != 0:
            raise RuntimeError(f"whisper worker failed: {out.stderr[-800:]}")
        data = json.loads(out.stdout.strip().splitlines()[-1])
    finally:
        Path(path).unlink(missing_ok=True)
    logger.info("whisper(%s): %d words in %.1fs", config.WHISPER_MODEL, len(data["words"]), time.monotonic() - t0)
    return Transcript(text=data["text"], words=data["words"], provider=f"whisper-{config.WHISPER_MODEL}")


# --- Deepgram ----------------------------------------------------------------

def _deepgram(audio: bytes, mime: str) -> Transcript:
    t0 = time.monotonic()
    r = httpx.post(
        "https://api.deepgram.com/v1/listen",
        params={"model": "nova-3", "filler_words": "true", "punctuate": "true", "smart_format": "false"},
        headers={"Authorization": f"Token {config.DEEPGRAM_API_KEY}", "Content-Type": mime},
        content=audio,
        timeout=60,
    )
    r.raise_for_status()
    alt = r.json()["results"]["channels"][0]["alternatives"][0]
    words = [{"word": w["word"], "start_s": round(w["start"], 2), "end_s": round(w["end"], 2)}
             for w in alt.get("words", [])]
    logger.info("deepgram: %d words in %.1fs", len(words), time.monotonic() - t0)
    return Transcript(text=alt.get("transcript", ""), words=words, provider="deepgram")


# --- AssemblyAI --------------------------------------------------------------

def _assemblyai(audio: bytes) -> Transcript:
    t0 = time.monotonic()
    h = {"authorization": config.ASSEMBLYAI_API_KEY}
    up = httpx.post("https://api.assemblyai.com/v2/upload", headers=h, content=audio, timeout=60)
    up.raise_for_status()
    job = httpx.post(
        "https://api.assemblyai.com/v2/transcript",
        headers=h,
        json={"audio_url": up.json()["upload_url"], "disfluencies": True, "punctuate": True, "format_text": False},
        timeout=30,
    )
    job.raise_for_status()
    tid = job.json()["id"]
    while True:
        st = httpx.get(f"https://api.assemblyai.com/v2/transcript/{tid}", headers=h, timeout=30).json()
        if st["status"] == "completed":
            break
        if st["status"] == "error":
            raise RuntimeError(f"assemblyai: {st.get('error')}")
        time.sleep(1.0)
    words = [{"word": w["text"], "start_s": round(w["start"] / 1000, 2), "end_s": round(w["end"] / 1000, 2)}
             for w in st.get("words", [])]
    logger.info("assemblyai: %d words in %.1fs", len(words), time.monotonic() - t0)
    return Transcript(text=st.get("text", ""), words=words, provider="assemblyai")
