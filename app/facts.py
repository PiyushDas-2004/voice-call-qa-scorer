"""The clinic reference data comes from a single, versioned file."""

import json
from functools import lru_cache
from pathlib import Path

FACTS_PATH = Path(__file__).resolve().parent.parent / "data" / "facts.json"


@lru_cache
def clinic_facts() -> dict[str, str]:
    facts = json.loads(FACTS_PATH.read_text(encoding="utf-8"))["facts"]
    return {fact["id"]: fact["text"] for fact in facts}
