"""Unified airline impact: X (Nitter) + aviationa2z.com — one airline variable, no booking input."""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from agents.a2z_news_service import analyze_a2z_news_for_airline
from agents.airline_x_registry import list_airlines, resolve_airline
from agents.airline_x_service import _score_label, analyze_airline_x_posts
from agents.groq_client import DEFAULT_MODEL


def _merge_routes(*route_lists: list[str]) -> list[str]:
    seen: set[str] = set()
    merged: list[str] = []
    for routes in route_lists:
        for route in routes:
            label = str(route).upper()
            if label and label not in seen:
                seen.add(label)
                merged.append(label)
    return merged[:12]


def _merge_overall_score(scores: list[int]) -> int:
    if not scores:
        return 0
    if any(score < 0 for score in scores):
        return -1
    if any(score > 0 for score in scores):
        return 1
    return 0


def analyze_airline_impact(airline: str) -> dict[str, Any]:
    """
    Full impact analysis for one airline:
    - Latest X posts (Nitter)
    - Recent aviationa2z.com news
  Scoring: +1 positive, -1 negative, 0 no impact on price & seat demand.
    """
    profile = resolve_airline(airline)

    with ThreadPoolExecutor(max_workers=2) as executor:
        x_future = executor.submit(analyze_airline_x_posts, airline)
        a2z_future = executor.submit(analyze_a2z_news_for_airline, airline)
        x_data = x_future.result()
        a2z_data = a2z_future.result()

    combined_score = _merge_overall_score(
        [x_data.get("overall_impact_score", 0), a2z_data.get("overall_impact_score", 0)]
    )
    combined_routes = _merge_routes(
        x_data.get("key_impacted_routes") or [],
        a2z_data.get("key_impacted_routes") or [],
    )
    combined_thinking = (
        f"X: {x_data.get('overall_thinking', '')} | "
        f"A2Z: {a2z_data.get('overall_thinking', '')}"
    )[:400]

    return {
        "airline": profile.name,
        "airline_key": profile.key,
        "iata": profile.iata,
        "screen_name": profile.screen_name,
        "x_profile": f"https://x.com/{profile.screen_name}",
        "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "model": DEFAULT_MODEL,
        "overall_impact_score": combined_score,
        "overall_impact_label": _score_label(combined_score),
        "overall_thinking": combined_thinking,
        "key_impacted_routes": combined_routes,
        "sources": {
            "x": {
                "source": x_data.get("source"),
                "fetch_method": x_data.get("fetch_method"),
                "post_count": x_data.get("post_count"),
                "overall_impact_score": x_data.get("overall_impact_score"),
                "overall_thinking": x_data.get("overall_thinking"),
                "key_impacted_routes": x_data.get("key_impacted_routes"),
            },
            "aviation_a2z": {
                "source": a2z_data.get("source"),
                "fetch_method": a2z_data.get("fetch_method"),
                "recent_days": a2z_data.get("recent_days"),
                "article_count": a2z_data.get("article_count"),
                "overall_impact_score": a2z_data.get("overall_impact_score"),
                "overall_thinking": a2z_data.get("overall_thinking"),
                "key_impacted_routes": a2z_data.get("key_impacted_routes"),
            },
        },
        "x_posts": x_data.get("posts") or [],
        "aviation_a2z_articles": a2z_data.get("articles") or [],
    }
