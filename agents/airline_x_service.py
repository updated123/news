"""Fetch airline X posts (Nitter) and analyze seat price/demand impact via Groq."""

from __future__ import annotations

import os
import time
from typing import Any, Optional

from groq import Groq

from agents.airline_x_registry import AirlineXProfile, resolve_airline
from agents.groq_client import DEFAULT_MODEL, get_groq_client, parse_json_response
from agents.groq_utils import groq_chat_with_retry
from agents.indigo_x_prompts import INDIGO_X_SYSTEM, build_batch_prompt, build_summary_prompt
from fetch_indigo_x import fetch_via_nitter

AIRLINE_X_POST_LIMIT = int(os.getenv("INDIGO_X_POST_LIMIT", os.getenv("AIRLINE_X_POST_LIMIT", "5")))
AIRLINE_X_BATCH_SIZE = int(os.getenv("INDIGO_X_BATCH_SIZE", "3"))


def _clamp_score(value: Any) -> int:
    try:
        score = int(value)
    except (TypeError, ValueError):
        return 0
    if score > 0:
        return 1
    if score < 0:
        return -1
    return 0


def _score_label(score: int) -> str:
    return {1: "positive", -1: "negative", 0: "no_impact"}[score]


def _normalize_route(route: Any) -> dict[str, str] | None:
    if isinstance(route, str):
        text = route.strip().upper()
        if not text:
            return None
        if "-" in text:
            origin, destination = text.split("-", 1)
            return {"origin": origin or "*", "destination": destination or "*", "note": ""}
        return {"origin": text, "destination": "*", "note": ""}
    if not isinstance(route, dict):
        return None
    origin = (route.get("origin") or route.get("from") or "").strip().upper()
    destination = (route.get("destination") or route.get("to") or "").strip().upper()
    if not origin and not destination:
        return None
    return {
        "origin": origin or "*",
        "destination": destination or "*",
        "note": (route.get("note") or "").strip(),
    }


def _groq_json_call(client: Groq, messages: list[dict[str, str]], *, max_tokens: int) -> dict[str, Any]:
    last_error: Optional[Exception] = None
    for attempt in range(3):
        try:
            response = groq_chat_with_retry(
                client,
                model=DEFAULT_MODEL,
                messages=messages,
                temperature=0,
                max_tokens=max_tokens,
                response_format={"type": "json_object"},
            )
            return parse_json_response(response.choices[0].message.content or "{}")
        except Exception as exc:
            last_error = exc
            if "json_validate_failed" not in str(exc):
                raise
            time.sleep(1.0 + attempt)
    if last_error:
        raise last_error
    raise RuntimeError("Groq JSON call failed")


def _fallback_summary(analyzed_posts: list[dict[str, Any]], airline_name: str) -> dict[str, Any]:
    scores = [post["impact_score"] for post in analyzed_posts]
    net = 0
    if scores:
        net = max(set(scores), key=scores.count)
        if scores.count(-1) > len(scores) // 2:
            net = -1
        elif scores.count(1) > len(scores) // 2:
            net = 1
    routes: list[str] = []
    seen: set[str] = set()
    for post in analyzed_posts:
        for route in post.get("impacted_routes") or []:
            label = f"{route.get('origin', '*')}-{route.get('destination', '*')}"
            if label not in seen:
                seen.add(label)
                routes.append(label)
    negatives = sum(1 for score in scores if score < 0)
    return {
        "overall_impact_score": net,
        "overall_impact_label": _score_label(net),
        "overall_thinking": (
            f"{negatives} of {len(scores)} {airline_name} posts signal negative pressure on "
            f"price and seat demand."
        )[:200],
        "key_impacted_routes": routes[:8],
    }


def _post_from_analysis(post: dict[str, Any], match: dict[str, Any]) -> dict[str, Any]:
    score = _clamp_score(match.get("impact_score"))
    routes = [_normalize_route(route) for route in (match.get("impacted_routes") or [])]
    routes = [route for route in routes if route]

    return {
        "id": post.get("id"),
        "url": post.get("url"),
        "posted_at": post.get("posted_at"),
        "text": post.get("text"),
        "impact_score": score,
        "impact_label": _score_label(score),
        "thinking": (match.get("thinking") or "").strip()[:200],
        "impacted_routes": routes,
    }


def _analyze_posts_chunk(
    client: Groq,
    posts: list[dict[str, Any]],
    profile: AirlineXProfile,
) -> list[dict[str, Any]]:
    if not posts:
        return []

    prompt = build_batch_prompt(
        posts,
        airline_name=profile.name,
        screen_name=profile.screen_name,
    )
    try:
        parsed = _groq_json_call(
            client,
            [
                {"role": "system", "content": INDIGO_X_SYSTEM},
                {"role": "user", "content": prompt},
            ],
            max_tokens=min(350 * len(posts), 1200),
        )
        raw_analyses = parsed.get("analyses") or []
    except Exception:
        raw_analyses = []

    results: list[dict[str, Any]] = []
    for index, post in enumerate(posts):
        match = raw_analyses[index] if index < len(raw_analyses) else {}
        if not match:
            match = {"impact_score": 0, "thinking": "Analysis unavailable.", "impacted_routes": []}
        results.append(_post_from_analysis(post, match))
    return results


def analyze_posts_batch(
    client: Groq,
    posts: list[dict[str, Any]],
    profile: AirlineXProfile,
) -> list[dict[str, Any]]:
    batch_size = max(1, AIRLINE_X_BATCH_SIZE)
    analyzed: list[dict[str, Any]] = []
    for start in range(0, len(posts), batch_size):
        chunk = posts[start : start + batch_size]
        analyzed.extend(_analyze_posts_chunk(client, chunk, profile))
    return analyzed


def build_overall_summary(
    client: Groq,
    analyzed_posts: list[dict[str, Any]],
    profile: AirlineXProfile,
) -> dict[str, Any]:
    prompt = build_summary_prompt(analyzed_posts, airline_name=profile.name)
    try:
        parsed = _groq_json_call(
            client,
            [
                {"role": "system", "content": INDIGO_X_SYSTEM},
                {"role": "user", "content": prompt},
            ],
            max_tokens=400,
        )
        score = _clamp_score(parsed.get("overall_impact_score"))
        routes = parsed.get("key_impacted_routes") or []
        if not isinstance(routes, list):
            routes = []
        return {
            "overall_impact_score": score,
            "overall_impact_label": _score_label(score),
            "overall_thinking": (parsed.get("overall_thinking") or "").strip()[:200],
            "key_impacted_routes": [str(route).upper() for route in routes[:8]],
        }
    except Exception:
        return _fallback_summary(analyzed_posts, profile.name)


def analyze_airline_x_posts(airline: str = "indigo", limit: int | None = None) -> dict[str, Any]:
    """Fetch latest X posts for an airline via Nitter, score each with Groq."""
    profile = resolve_airline(airline)
    post_limit = limit or AIRLINE_X_POST_LIMIT
    client = get_groq_client()

    fetched = fetch_via_nitter(post_limit, screen_name=profile.screen_name)
    posts = fetched.get("posts") or []
    if not posts:
        raise RuntimeError(f"No {profile.name} posts fetched from Nitter")

    analyzed = analyze_posts_batch(client, posts, profile)
    summary = build_overall_summary(client, analyzed, profile)

    return {
        "airline": profile.name,
        "airline_key": profile.key,
        "iata": profile.iata,
        "screen_name": profile.screen_name,
        "source": fetched.get("source"),
        "x_profile": f"https://x.com/{profile.screen_name}",
        "fetch_method": fetched.get("fetch_method", "nitter_rss"),
        "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "model": DEFAULT_MODEL,
        "post_count": len(analyzed),
        **summary,
        "posts": analyzed,
    }
