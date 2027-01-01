"""Ready-made automations, in the language of the person who sets one up."""

import json
from pathlib import Path
import re

NAMES = [
    "appliance_finished",
    "low_batteries",
    "car_charged",
    "left_open",
    "camera_picture",
    "now_playing",
    "reminder",
]
_FOLDER = Path(__file__).parent / "ready_made"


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
