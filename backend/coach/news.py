"""Fresh prompts from today's news.

NYT RSS (free, no key) -> Claude turns headlines into 2-minute-arguable statements -> cached per
day in SQLite. Every prompt keeps its source headline + URL so the UI can show "inspired by…".
If anything fails (offline, no key), callers fall back to the bundled list in prompts.py.
"""

from __future__ import annotations

import json
import logging
import sqlite3
import xml.etree.ElementTree as ET
from datetime import date
from typing import Any

import httpx

from . import config

logger = logging.getLogger("coach.news")

FEEDS = {
    "technology": "https://rss.nytimes.com/services/xml/rss/nyt/Technology.xml",
    "science": "https://rss.nytimes.com/services/xml/rss/nyt/Science.xml",
    "money": "https://rss.nytimes.com/services/xml/rss/nyt/Business.xml",
    "society": "https://rss.nytimes.com/services/xml/rss/nyt/Opinion.xml",
    "culture": "https://rss.nytimes.com/services/xml/rss/nyt/Arts.xml",
    "world": "https://rss.nytimes.com/services/xml/rss/nyt/World.xml",
    "health": "https://rss.nytimes.com/services/xml/rss/nyt/Health.xml",
    "sports": "https://rss.nytimes.com/services/xml/rss/nyt/Sports.xml",
}

SYSTEM = """You write speaking-practice prompts from news headlines.

For each headline you're given, write ONE statement a person could argue for or against, out loud, for two minutes, with no special knowledge: no names of specific people or companies, no numbers, no jargon, no breaking-news details. Lift the general question underneath the headline. Neutral wording, so both sides are arguable. At most 16 words. Skip headlines about tragedies, crime, war casualties, or anything that would be grim to argue for fun — return null for those.

Return JSON: {"prompts": [{"i": <index of headline>, "text": "<statement>" | null}, ...]}"""


def _fetch_feed(url: str, limit: int = 8) -> list[dict[str, str]]:
    r = httpx.get(url, timeout=10, headers={"User-Agent": "speech-coach/0.1"})
    r.raise_for_status()
    root = ET.fromstring(r.text)
    items = []
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        desc = (it.findtext("description") or "").strip()
        if title and link:
            items.append({"title": title, "url": link, "description": desc[:240]})
        if len(items) >= limit:
            break
    return items


def _generate(category: str, items: list[dict[str, str]]) -> list[dict[str, Any]]:
    import anthropic

    client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
    listing = "\n".join(f"{i}. {it['title']} — {it['description']}" for i, it in enumerate(items))
    resp = client.messages.create(
        model=config.ANTHROPIC_MODEL,
        max_tokens=1200,
        system=SYSTEM,
        messages=[{"role": "user", "content": f"Section: {category}\n\n{listing}"}],
    )
    text = "".join(getattr(b, "text", "") for b in resp.content)
    start, end = text.find("{"), text.rfind("}")
    data = json.loads(text[start:end + 1])
    out = []
    for p in data.get("prompts", []):
        if not isinstance(p, dict) or not p.get("text") or "i" not in p:
            continue
        try:
            src = items[int(p["i"])]
        except (ValueError, IndexError):
            continue
        out.append({
            "id": f"nyt-{date.today().isoformat()}-{category}-{p['i']}",
            "text": p["text"].strip().rstrip("."),
            "framing": "Argue for or against this statement:",
            "category": category,
            "label": category,
            "source": {"kind": "nyt", "title": src["title"], "url": src["url"]},
        })
    return out


# --- cache -------------------------------------------------------------------

SCHEMA = """
CREATE TABLE IF NOT EXISTS daily_prompts (
    day      TEXT NOT NULL,
    category TEXT NOT NULL,
    prompts  TEXT NOT NULL,
    PRIMARY KEY (day, category)
);
"""


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(config.DB_PATH, check_same_thread=False)
    conn.executescript(SCHEMA)
    return conn


def todays_prompts(category: str) -> list[dict[str, Any]]:
    """Cached-for-today prompts for a category; generates on first request. Empty list on failure."""
    day = date.today().isoformat()
    with _conn() as conn:
        row = conn.execute("SELECT prompts FROM daily_prompts WHERE day=? AND category=?", (day, category)).fetchone()
    if row:
        return json.loads(row[0])
    if not config.ANTHROPIC_API_KEY or category not in FEEDS:
        return []
    try:
        items = _fetch_feed(FEEDS[category])
        prompts = _generate(category, items) if items else []
    except Exception:
        logger.exception("news prompts failed for %s", category)
        return []
    with _conn() as conn:
        conn.execute("INSERT OR REPLACE INTO daily_prompts VALUES (?,?,?)", (day, category, json.dumps(prompts)))
    logger.info("generated %d news prompts for %s", len(prompts), category)
    return prompts


def warm_cache(categories: list[str] | None = None) -> None:
    """Call at startup (in a thread) so the first session of the day doesn't wait on the news."""
    for c in categories or list(FEEDS):
        todays_prompts(c)
