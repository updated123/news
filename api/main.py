"""Airline impact API — X (Nitter) + aviationa2z.com via Groq."""

from __future__ import annotations

import os
import sys

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

load_dotenv(os.path.join(ROOT, ".env"))

from agents.airline_impact_service import analyze_airline_impact  # noqa: E402
from agents.airline_x_registry import list_airlines  # noqa: E402

app = FastAPI(
    title="Airline News Impact API",
    description="IndiGo, Air India, Akasa — X posts + aviationa2z.com impact scores",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "airline-news-impact"}


@app.get("/api/airlines")
def supported_airlines() -> dict:
    return {"airlines": list_airlines()}


def _run_airline_impact(airline: str) -> dict:
    try:
        return analyze_airline_impact(airline)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Airline impact analysis failed: {exc}") from exc


@app.get("/api/airline/impact")
def airline_impact(
    airline: str = Query(
        ...,
        description="indigo | air-india | akasa",
        examples=["indigo", "air-india", "akasa"],
    ),
) -> dict:
    """
    Unified impact: latest X posts + aviationa2z.com news.
    Scores: +1 positive, -1 negative, 0 no impact on price & seat demand.
    No booking input required.
    """
    return _run_airline_impact(airline)


@app.get("/api/airline/{airline}/impact")
def airline_impact_path(airline: str) -> dict:
    return _run_airline_impact(airline)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("api.main:app", host="0.0.0.0", port=8000, reload=True)
