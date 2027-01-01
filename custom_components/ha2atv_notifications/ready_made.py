"""Ready-made automations, in the language of the person who sets one up."""

from collections.abc import Mapping
import json
from pathlib import Path
import re
from typing import Any

NAMES = [
    "appliance_finished",
    "low_batteries",
    "car_charged",
    "left_open",
    "camera_picture",
    "now_playing",
    "reminder",
]
# Those that changed since 1.4 say so in a variable, as Home Assistant drops comments.
_NEWEST = {"low_batteries": 2, "car_charged": 2, "left_open": 2}
_FOLDER = Path(__file__).parent / "ready_made"


def outdated(name: str, saved: Mapping[str, Any]) -> bool:
    """Return whether a newer version of a saved blueprint exists."""
    version = (saved.get("variables") or {}).get("ready_made", 1)
    return isinstance(version, int) and version < _NEWEST.get(name, 1)


def language_of(name: str, title: str) -> str | None:
    """Return the language of a saved blueprint, or None if its owner renamed it."""
    words = json.loads((_FOLDER / "words.json").read_text(encoding="utf-8"))
    text = (_FOLDER / f"{name}.yaml").read_text(encoding="utf-8")
    found = re.search(r'^  name: "?\[\[([a-z_]+)\]\]', text, re.MULTILINE)
    return next(
        (one for one, its in words.items() if found and its[found[1]] == title), None
    )


def ready_made(name: str, language: str = "en") -> str:
    """Return a blueprint for Home Assistant, as YAML."""
    words = json.loads((_FOLDER / "words.json").read_text(encoding="utf-8"))
    words = words.get(language.split("-")[0], words["en"])
    text = (_FOLDER / f"{name}.yaml").read_text(encoding="utf-8")
    text = re.sub(
        r"^#include (\S+)\n",
        lambda found: (_FOLDER / found[1]).read_text(encoding="utf-8"),
        text,
        flags=re.MULTILINE,
    )
    return re.sub(r"\[\[([a-z_]+)\]\]", lambda found: words[found[1]], text)
