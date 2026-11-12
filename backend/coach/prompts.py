"""Prompt selection.

v1: a bundled list of evergreen, 3-minute-arguable prompts. Each session gets one the
user hasn't seen recently. v2 (planned): generate fresh prompts daily from NYT RSS via Claude
and fall back to this list when offline.
"""

from __future__ import annotations

import random
from typing import Any

BUNDLED_PROMPTS: list[dict[str, Any]] = [
    {"text": "Cities should ban private cars from their downtown cores.", "category": "society"},
    {"text": "Remote work makes people better at their jobs, not worse.", "category": "work"},
    {"text": "Social media has done more harm than good for teenagers.", "category": "tech"},
    {"text": "Every student should be required to learn to code.", "category": "education"},
    {"text": "A four-day work week should become the standard.", "category": "work"},
    {"text": "Space exploration is worth the money we spend on it.", "category": "science"},
    {"text": "Tipping should be abolished and replaced with higher wages.", "category": "society"},
    {"text": "AI-generated art should not be allowed in art competitions.", "category": "tech"},
    {"text": "College should be free for everyone.", "category": "education"},
    {"text": "Zoos do more good than harm.", "category": "science"},
    {"text": "Phones should be banned in classrooms.", "category": "education"},
    {"text": "It is better to rent a home than to own one.", "category": "money"},
    {"text": "Video games should be considered a sport.", "category": "culture"},
    {"text": "Public transportation should be free.", "category": "society"},
    {"text": "Companies should be allowed to monitor employees' work computers.", "category": "work"},
    {"text": "The voting age should be lowered to sixteen.", "category": "society"},
    {"text": "Self-driving cars will make roads safer.", "category": "tech"},
    {"text": "Homework does more harm than good.", "category": "education"},
    {"text": "Everyone should spend a year living abroad.", "category": "culture"},
    {"text": "Nuclear power is the best answer to climate change.", "category": "science"},
    {"text": "Streaming services have made music worse.", "category": "culture"},
    {"text": "Billionaires should not exist.", "category": "money"},
    {"text": "It's better to be a specialist than a generalist.", "category": "work"},
    {"text": "Fast fashion should be taxed like tobacco.", "category": "society"},
    {"text": "Schools should start later in the morning.", "category": "education"},
    {"text": "Printed books are better than e-books.", "category": "culture"},
    {"text": "Humans should try to colonize Mars within this century.", "category": "science"},
    {"text": "Working from a coffee shop is more productive than working from home.", "category": "work"},
    {"text": "Every city should have a car-free day each month.", "category": "society"},
    {"text": "Grades should be replaced with written feedback.", "category": "education"},
    {"text": "Online friendships can be as meaningful as in-person ones.", "category": "culture"},
    {"text": "Governments should pay people to move to small towns.", "category": "money"},
    {"text": "Advertising to children should be illegal.", "category": "society"},
    {"text": "Learning a musical instrument should be mandatory in school.", "category": "education"},
    {"text": "Airlines should charge passengers by weight.", "category": "money"},
    {"text": "Cities should replace parking lots with parks.", "category": "society"},
    {"text": "Voice assistants make us lazier thinkers.", "category": "tech"},
    {"text": "Professional athletes are paid too much.", "category": "culture"},
    {"text": "Everyone should be able to work from anywhere in the world.", "category": "work"},
    {"text": "We should bring back extinct animals if we can.", "category": "science"},
]

FRAMING = "Argue for or against this statement:"

CATEGORY_LABELS = {
    "society": "society", "work": "work life", "tech": "technology", "education": "education",
    "science": "science", "money": "money", "culture": "culture",
}


def _as_prompt(chosen: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": f"bundled-{BUNDLED_PROMPTS.index(chosen)}",
        "text": chosen["text"],
        "framing": FRAMING,
        "category": chosen["category"],
        "label": CATEGORY_LABELS.get(chosen["category"], chosen["category"]),
        "source": {"kind": "bundled", "title": None, "url": None},
    }


def pick_topics(exclude_texts: set[str] | None = None, n: int = 3) -> list[dict[str, Any]]:
    """n prompts from n distinct categories for the 'what do you want to talk about?' menu.
    Prefers today's news-derived prompts (with an 'inspired by' source); fills gaps from the bundled list."""
    from . import news  # local import: news needs httpx/anthropic, prompts shouldn't

    exclude = exclude_texts or set()
    out: list[dict[str, Any]] = []
    seen: set[str] = set()

    cats = list(news.FEEDS)
    random.shuffle(cats)
    for c in cats:
        fresh = [p for p in news.todays_prompts(c) if p["text"] not in exclude]
        if fresh:
            out.append(random.choice(fresh))
            seen.add(c)
        if len(out) == n:
            return out

    pool = [p for p in BUNDLED_PROMPTS if p["text"] not in exclude and p["category"] not in seen] or list(BUNDLED_PROMPTS)
    random.shuffle(pool)
    for p in pool:
        if p["category"] in seen:
            continue
        seen.add(p["category"])
        out.append(_as_prompt(p))
        if len(out) == n:
            break
    return out


def pick_prompt(exclude_texts: set[str] | None = None) -> dict[str, Any]:
    """Return a prompt dict {id, text, category, source}. Avoids recently used texts if possible."""
    exclude = exclude_texts or set()
    pool = [p for p in BUNDLED_PROMPTS if p["text"] not in exclude] or BUNDLED_PROMPTS
    return _as_prompt(random.choice(pool))
