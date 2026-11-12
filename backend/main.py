"""Speech Coach backend entrypoint.

    uv run main.py            # WebRTC agent + HTTP API (what the web app uses)
    uv run main.py --chat     # text-only terminal session, no audio, for testing the flow
    uv run main.py --local    # talk to the agent with your laptop mic/speakers, no browser

Env (see .env.example): GUAVA_API_KEY, GUAVA_WEBRTC_CODE, ANTHROPIC_API_KEY.
"""

from __future__ import annotations

import logging
import sys
import threading
from datetime import timedelta

from guava import logging_utils

from coach import api, config, news
from coach.agent import agent

logger = logging.getLogger("coach.main")


def main(argv: list[str]) -> None:
    logging_utils.configure_logging()

    if "--chat" in argv:
        logger.info("Starting text chat session (type to talk, Ctrl-C to quit)")
        agent.chat()
        return

    if "--local" in argv:
        logger.info("Starting local audio session")
        agent.call_local()
        return

    code = config.GUAVA_WEBRTC_CODE
    if not code:
        # Convenience for first runs: mint a temporary code so the frontend can connect.
        code = agent._client.create_webrtc_agent(ttl=timedelta(hours=12))
        logger.warning(
            "GUAVA_WEBRTC_CODE not set; created a temporary code %s (valid 12h). "
            "Run `guava webrtc create-code` and put it in .env for a permanent one.", code
        )
    api.set_webrtc_code(code)
    api.start_in_background()

    # Today's news prompts, generated once and cached, so the first caller doesn't wait on it.
    threading.Thread(target=news.warm_cache, name="news-warm", daemon=True).start()

    logger.info("Agent listening on WebRTC code %s", code)
    logger.info("Open the web app, it will fetch the code from http://127.0.0.1:%d/api/config", config.API_PORT)
    agent.listen_webrtc(code)  # blocks


if __name__ == "__main__":
    main(sys.argv[1:])
