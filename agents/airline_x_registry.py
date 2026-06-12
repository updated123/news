"""Registered airlines for X (Twitter) impact analysis via Nitter."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AirlineXProfile:
    key: str
    name: str
    screen_name: str
    iata: str


AIRLINE_X_PROFILES: dict[str, AirlineXProfile] = {
    "indigo": AirlineXProfile("indigo", "IndiGo", "IndiGo6E", "6E"),
    "air-india": AirlineXProfile("air-india", "Air India", "airindia", "AI"),
    "airindia": AirlineXProfile("airindia", "Air India", "airindia", "AI"),
    "akasa": AirlineXProfile("akasa", "Akasa Air", "AkasaAir", "QP"),
}


def list_airlines() -> list[dict[str, str]]:
    unique: dict[str, AirlineXProfile] = {}
    for profile in AIRLINE_X_PROFILES.values():
        unique[profile.key] = profile
    return [
        {
            "key": profile.key,
            "name": profile.name,
            "iata": profile.iata,
            "screen_name": profile.screen_name,
        }
        for profile in unique.values()
    ]


def resolve_airline(key: str) -> AirlineXProfile:
    raw = (key or "").strip()
    normalized = raw.lower().replace("_", "-")
    profile = AIRLINE_X_PROFILES.get(normalized)
    if profile:
        return profile

    fuzzy = raw.lower().replace("_", " ").replace("-", " ")
    for candidate in AIRLINE_X_PROFILES.values():
        name_lower = candidate.name.lower()
        if fuzzy == name_lower or fuzzy in name_lower or name_lower in fuzzy:
            return candidate
        if fuzzy == candidate.iata.lower():
            return candidate

    supported = ", ".join(p["key"] for p in list_airlines())
    raise ValueError(f"Unknown airline '{key}'. Supported: {supported}")
