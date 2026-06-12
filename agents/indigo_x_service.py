"""Backward-compatible wrapper — use agents.airline_x_service."""

from agents.airline_x_service import analyze_airline_x_posts


def analyze_indigo_x_posts(limit: int | None = None) -> dict:
    return analyze_airline_x_posts("indigo", limit=limit)
