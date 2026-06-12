"""Analyze aviationa2z.com news for an airline (no booking input)."""

from __future__ import annotations

import os
import time
from typing import Any

from agents.airline_x_registry import AirlineXProfile
from agents.groq_client import DEFAULT_MODEL, get_groq_client
from agents.airline_x_service import analyze_posts_batch, build_overall_summary
from fetch_aviation_news import fetch_recent_posts

A2Z_SOURCE = "https://aviationa2z.com"
A2Z_NEWS_LIMIT = int(os.getenv("A2Z_NEWS_LIMIT", "10"))
RECENT_NEWS_DAYS = int(os.getenv("RECENT_NEWS_DAYS", "2"))


def _airline_keywords(profile: AirlineXProfile) -> list[str]:
    keys = {
        profile.name.lower(),
        profile.key.replace("-", " "),
        profile.iata.lower(),
        profile.screen_name.lower(),
    }
    if profile.key == "indigo":
        keys.update({"indigo", "6e", "goindigo"})
    if profile.key in ("air-india", "airindia"):
        keys.update({"air india", "airindia", "ai"})
    if profile.key == "akasa":
        keys.update({"akasa", "qp", "akasa air"})
    return [keyword for keyword in keys if keyword]


def _article_matches_airline(article: dict[str, Any], keywords: list[str]) -> bool:
    blob = f"{article.get('title', '')} {article.get('excerpt', '')}".lower()
    return any(keyword in blob for keyword in keywords)


def _article_as_post(article: dict[str, Any]) -> dict[str, Any]:
    title = article.get("title") or "Untitled"
    excerpt = (article.get("excerpt") or "").strip()
    text = f"{title}. {excerpt}".strip() if excerpt else title
    return {
        "id": str(article.get("id") or article.get("link") or title),
        "url": article.get("link") or A2Z_SOURCE,
        "posted_at": article.get("date") or article.get("published_at") or "",
        "text": text[:1500],
    }


def fetch_a2z_articles_for_airline(profile: AirlineXProfile, limit: int) -> list[dict[str, Any]]:
    articles = fetch_recent_posts(
        days=RECENT_NEWS_DAYS,
        category=None,
        include_content=False,
        delay_seconds=0.05,
    )
    keywords = _airline_keywords(profile)
    matched = [article for article in articles if _article_matches_airline(article, keywords)]
    selected = matched[:limit] if matched else articles[:limit]
    return [_article_as_post(article) for article in selected]


def analyze_a2z_news_for_airline(airline: str, limit: int | None = None) -> dict[str, Any]:
    from agents.airline_x_registry import resolve_airline

    profile = resolve_airline(airline)
    item_limit = limit or A2Z_NEWS_LIMIT
    client = get_groq_client()

    posts = fetch_a2z_articles_for_airline(profile, item_limit)
    if not posts:
        raise RuntimeError("No aviationa2z articles fetched")

    analyzed = analyze_posts_batch(client, posts, profile)
    summary = build_overall_summary(client, analyzed, profile)

    return {
        "source": A2Z_SOURCE,
        "fetch_method": "aviationa2z_wordpress_api",
        "recent_days": RECENT_NEWS_DAYS,
        "article_count": len(analyzed),
        **summary,
        "articles": analyzed,
    }
