"""Prompt templates for airline X impact analysis — keep wording aligned with product spec."""

from __future__ import annotations

import json
from typing import Any

# User spec (do not drift from this):
# - Fetch latest 10 IndiGo X posts
# - No ticket / booking input required
# - Score each post: +1 positive, -1 negative, 0 no impact on price AND demand of seats
# - Include thinking (reasoning) per post
# - Include which routes will be impacted, if any

INDIGO_X_SYSTEM = (
    "You output ONLY a single valid JSON object. "
    "No markdown, no code fences, no text before or after JSON. "
    "Use double quotes for all strings. Escape newlines inside strings. "
    "impact_score values must be integers: -1, 0, or 1 only."
)

AIRLINE_X_BATCH_PROMPT = """You are an aviation analyst reviewing {airline_name} (@{screen_name}) X posts.

No ticket or booking details are provided. Judge each post on its own.

For EACH post, score impact on **price of seats** and **demand of seats** together:

- **+1** = positive impact on price and/or demand
- **-1** = negative impact on price and/or demand (delays, cancellations, weather, closures, unrest, reduced bookings)
- **0** = no impact on price and demand of seats (PR, greetings, stories with no booking effect)

For every post return:
- impact_score: integer -1, 0, or 1 (not string)
- thinking: max 180 characters, one line, no quotes inside
- impacted_routes: array of strings like "DEL-*" or "IXC-BOM". Use [] if score is 0.

Posts:
{posts_json}

Return exactly this JSON shape with {post_count} items in analyses:
{{"analyses":[{{"index":1,"impact_score":-1,"thinking":"short reason","impacted_routes":["DEL-*"]}}]}}
"""

AIRLINE_X_SUMMARY_PROMPT = """Summarize net impact on price and demand of seats for {airline_name}.

Input: per-post scores and routes only (no ticket details).

Rules:
- overall_impact_score: integer -1, 0, or 1 (net across all posts)
- overall_thinking: max 200 characters, one line, no quotes
- key_impacted_routes: up to 8 unique route strings like "DEL-*", "IXC-*"

Scores summary:
{summary_json}

Return ONLY:
{{"overall_impact_score":-1,"overall_thinking":"short net summary","key_impacted_routes":["DEL-*"]}}
"""


def build_batch_prompt(
    posts: list[dict[str, Any]],
    *,
    airline_name: str = "IndiGo",
    screen_name: str = "IndiGo6E",
) -> str:
    items = [
        {
            "index": index,
            "id": post.get("id"),
            "posted_at": post.get("posted_at"),
            "text": post.get("text", "")[:1200],
        }
        for index, post in enumerate(posts, start=1)
    ]
    return AIRLINE_X_BATCH_PROMPT.format(
        airline_name=airline_name,
        screen_name=screen_name,
        posts_json=json.dumps(items, indent=2),
        post_count=len(posts),
    )


def _route_strings(routes: Any) -> list[str]:
    if not isinstance(routes, list):
        return []
    out: list[str] = []
    for route in routes:
        if isinstance(route, str) and route.strip():
            out.append(route.strip().upper())
        elif isinstance(route, dict):
            origin = (route.get("origin") or "*").strip().upper()
            dest = (route.get("destination") or "*").strip().upper()
            out.append(f"{origin}-{dest}")
    return out


def build_summary_prompt(
    analyzed_posts: list[dict[str, Any]],
    *,
    airline_name: str = "IndiGo",
) -> str:
    compact = [
        {
            "impact_score": post["impact_score"],
            "routes": _route_strings(post.get("impacted_routes")),
        }
        for post in analyzed_posts
    ]
    return AIRLINE_X_SUMMARY_PROMPT.format(
        airline_name=airline_name,
        summary_json=json.dumps(compact, separators=(",", ":")),
    )


# Backward-compatible aliases
INDIGO_X_BATCH_PROMPT = AIRLINE_X_BATCH_PROMPT
INDIGO_X_SUMMARY_PROMPT = AIRLINE_X_SUMMARY_PROMPT
