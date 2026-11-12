"""Runtime configuration, read from environment variables (and a local .env if present)."""

import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv() -> None:
    """Tiny .env loader so we don't need python-dotenv. Does not override existing env."""
    env_path = BACKEND_DIR / ".env"
    if not env_path.exists():
        return
    for raw in env_path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


_load_dotenv()

# --- Guava ---------------------------------------------------------------
# Create one with `guava webrtc create-code` (or leave empty to get a temporary
# one printed at startup — fine for a quick test, annoying for the frontend).
GUAVA_WEBRTC_CODE: str = os.environ.get("GUAVA_WEBRTC_CODE", "")

# --- Session timing ------------------------------------------------------
ROUND1_SECONDS: int = int(os.environ.get("ROUND1_SECONDS", "120"))   # the argument (soft limit)
ROUND2_SECONDS: int = int(os.environ.get("ROUND2_SECONDS", "60"))    # the follow-up answer (soft limit)
GRACE_SECONDS: int = int(os.environ.get("GRACE_SECONDS", "30"))      # after soft limit, hard stop
SPEAKING_SECONDS: int = ROUND1_SECONDS + ROUND2_SECONDS                # total floor time, for metrics

# --- Scoring (Claude) ----------------------------------------------------
ANTHROPIC_API_KEY: str = os.environ.get("ANTHROPIC_API_KEY", "")
ANTHROPIC_MODEL: str = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-4-5")

# --- Filler-preserving STT on the browser recording -----------------------
STT_PROVIDER: str = os.environ.get("STT_PROVIDER", "whisper")  # whisper | deepgram | assemblyai
WHISPER_MODEL: str = os.environ.get("WHISPER_MODEL", "small.en")  # tiny.en | base.en | small.en | medium.en
WHISPER_PYTHON: str = os.environ.get("WHISPER_PYTHON", "3.12")   # side env for faster-whisper wheels
WHISPER_TIMEOUT_S: int = int(os.environ.get("WHISPER_TIMEOUT_S", "180"))
DEEPGRAM_API_KEY: str = os.environ.get("DEEPGRAM_API_KEY", "")
ASSEMBLYAI_API_KEY: str = os.environ.get("ASSEMBLYAI_API_KEY", "")
AUDIO_UPLOAD_WAIT_S: float = float(os.environ.get("AUDIO_UPLOAD_WAIT_S", "10"))

# --- Storage / API -------------------------------------------------------
DB_PATH: Path = Path(os.environ.get("COACH_DB_PATH", BACKEND_DIR / "sessions.db"))
API_PORT: int = int(os.environ.get("COACH_API_PORT", "8000"))
