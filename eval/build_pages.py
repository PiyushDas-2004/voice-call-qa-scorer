"""Writes docs/data.json, the data the web page shows, from the transcripts and the recorded eval.

    python -m eval.build_pages
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load(path: str):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def main() -> None:
    expected = load("data/expected.json")
    records = load("results/eval.json")
    calls = []
    for path in sorted((ROOT / "data" / "calls").glob("*.json")):
        call = json.loads(path.read_text(encoding="utf-8"))
        runs = sorted((r for r in records if r["call_id"] == call["call_id"]), key=lambda r: r["run"])
        calls.append({**call, **expected[call["call_id"]], "runs": runs})
    data = {"facts": load("data/facts.json"), "calls": calls}
    (ROOT / "docs" / "data.json").write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
