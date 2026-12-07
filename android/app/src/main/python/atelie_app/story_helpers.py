"""Operações leves de roteiro usadas pelas telas do app."""

from __future__ import annotations

import re
import sys
from typing import Any, Dict

from . import storage

if str(storage.ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(storage.ENGINE_DIR))

import story as story_engine  # noqa: E402


def prompt_template() -> str:
    return str(getattr(story_engine, "STORY_TEMPLATE", "") or "")


def example() -> str:
    return str(getattr(story_engine, "STORY_EXAMPLE", "") or "")


def page_count(text: str) -> int:
    try:
        return int(story_engine.count_pages(text or ""))
    except Exception:
        return 0


def has_pages(text: str) -> bool:
    return page_count(text) >= 2


def title(text: str) -> str:
    for line in re.split(r"\r?\n", text or ""):
        line = line.strip()
        if not line:
            continue
        if re.match(
            r"^(p[áa]gina\s+\d|texto\s+d[ao]|notas?\s+d[ae]|mensagem\s+educativa|fim)",
            line,
            re.IGNORECASE,
        ):
            return ""
        clean = re.sub(
            r"^[ \t]*(?:#{1,6}[ \t]*)?(?:[-*•][ \t]*)?(?:\*+|_+)?[ \t]*",
            "",
            line,
        )
        clean = re.sub(r"(?:\*+|_+)[ \t]*$", "", clean)
        clean = clean.strip(" \t-–—:")
        if 2 < len(clean) <= 120:
            return clean
        return ""
    return ""


def parse(text: str) -> Dict[str, Any]:
    return story_engine.parse_story(text or "")


def format_story(data: Dict[str, Any]) -> str:
    return story_engine.format_story(data)


def local_story(request: str = "", theme: str = "", seed: int = 0) -> Dict[str, Any]:
    return story_engine.local_story(request, theme, seed)
