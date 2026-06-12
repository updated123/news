"""Shared Groq client helpers (no LangGraph dependency)."""

from __future__ import annotations

import json
import os
import re
from typing import Any

from dotenv import load_dotenv
from groq import Groq

load_dotenv()

DEFAULT_MODEL = os.getenv("GROQ_MODEL", "qwen/qwen3-32b")


def get_groq_client() -> Groq:
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise RuntimeError("GROQ_API_KEY is not set")
    return Groq(api_key=api_key)


def parse_json_response(text: str) -> dict[str, Any]:
    text = text.strip()
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL | re.IGNORECASE)
    if re.search(r"<think>", text, re.IGNORECASE):
        text = re.split(r"<think>", text, maxsplit=1, flags=re.IGNORECASE)[-1].strip()
    think_close = "</" + "think>"
    if think_close in text:
        text = text.split(think_close, 1)[-1].strip()
    think_open = "<" + "think>"
    if think_open in text and think_close not in text:
        text = re.split(re.escape(think_open), text, maxsplit=1)[-1].strip()
    decoder = json.JSONDecoder()
    for match in re.finditer(r"\{", text):
        try:
            obj, _end = decoder.raw_decode(text, match.start())
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            continue
    raise ValueError(f"No JSON object in model response: {text[:200]}")
