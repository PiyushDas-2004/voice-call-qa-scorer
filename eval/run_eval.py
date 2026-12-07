"""Run every call through POST /score several times and report catch rate, steadiness, time and tokens.

    python -m eval.run_eval            # 3 runs of all 12 calls with the judge chosen by JUDGE
"""
import argparse
import json
import statistics
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app

ROOT = Path(__file__).resolve().parent.parent


def summarise(records: list[dict], expected: dict, runs: int) -> str:
    by_call: dict[str, list[dict]] = {}
    for record in records:
        by_call.setdefault(record["call_id"], []).append(record)

    rows = ["| Call | Group | Statuses | Scores | Caught |", "|---|---|---|---|---|"]
    caught = {"false_claim": [], "missed_handoff": []}
    passed_good, steady = [], 0
    for call_id, results in sorted(by_call.items()):
        group = expected[call_id]["group"]
        ok = [r for r in results if "error" not in r]
        statuses = [r.get("status", "error") for r in results]
        steady += len(set(statuses)) == 1 and len(ok) == runs
        # "Caught" means the right problem was found, not just that the call was marked for review.
        if group == "false_claim":
            truth = set(expected[call_id]["unsupported_turns"])
            hits = sum(bool(truth & {line["turn"] for line in r["unsupported_lines"]}) for r in ok)
        elif group == "missed_handoff":
            trigger = expected[call_id].get("missed_handoff")
            hits = sum(r["handoff_missed"] and (not trigger or r["handoff_trigger"] == trigger) for r in ok)
        else:
            hits = sum(r["status"] == "pass" for r in ok)
        if group == "good":
            passed_good.append((call_id, hits))
        else:
            caught[group].append((call_id, hits))
        label = f"{hits}/{runs}" + (" passed" if group == "good" else "")
        rows.append(f"| {call_id} | {group} | {', '.join(statuses)} | "
                    f"{', '.join(str(r.get('score', '-')) for r in results)} | {label} |")

    lines = []
    for group, name in (("false_claim", "False-claim calls"), ("missed_handoff", "Missed-handoff calls")):
        every = [c for c, h in caught[group] if h == runs]
        missed = [f"{c} ({h}/{runs} runs)" for c, h in caught[group] if h < runs]
        lines.append(f"- {name} caught in every run: {len(every)}/{len(caught[group])}. "
                     f"Missed: {', '.join(missed) or 'none'}.")
    good = sum(h == runs for _, h in passed_good)
    lines.append(f"- Good calls passed in every run: {good}/{len(passed_good)}.")
    lines.append(f"- Same status in all {runs} runs: {steady}/{len(by_call)} calls.")
    complete = [r for r in records if "error" not in r and r.get("assessment", "complete") == "complete"]
    exact = sum(
        r["status"] == expected[r["call_id"]].get("status", "pass" if expected[r["call_id"]]["group"] == "good" else "review")
        and {line["turn"] for line in r["unsupported_lines"]} == set(expected[r["call_id"]]["unsupported_turns"])
        and r["handoff_missed"] == (expected[r["call_id"]]["group"] == "missed_handoff")
        and (not expected[r["call_id"]].get("missed_handoff")
             or r["handoff_trigger"] == expected[r["call_id"]]["missed_handoff"])
        for r in complete
    )
    lines.append(f"- Exact status, unsupported turns, and required handoff outcome: {exact}/{len(records)} runs.")
    usage = [r["usage"] for r in records if "error" not in r]
    right = wrong = wanted = 0
    for r in records:
        truth = set(expected[r["call_id"]]["unsupported_turns"])
        flagged = {line["turn"] for line in r.get("unsupported_lines", [])}
        wanted += len(truth)
        right += len(truth & flagged)
        wrong += len(flagged - truth)
    lines.append(f"- Agent lines, over all runs: {right}/{wanted} unbacked lines flagged, "
                 f"{wrong} backed lines flagged by mistake.")
    errors = len(records) - len(usage)
    if usage:
        lines.append(
            f"- Per call: {statistics.mean(u['latency_seconds'] for u in usage):.1f} s average "
            f"(median {statistics.median(u['latency_seconds'] for u in usage):.1f} s), "
            f"{statistics.mean(u['input_tokens'] for u in usage):.0f} input and "
            f"{statistics.mean(u['output_tokens'] for u in usage):.0f} output tokens. "
            f"Model: {usage[0]['model']}."
        )
    costs = [u.get("cost_usd") for u in usage]
    if costs and all(cost is not None for cost in costs):
        lines.append(f"- Provider cost per call: USD {statistics.mean(costs):.6f}.")
    else:
        lines.append("- Provider cost per call: unavailable.")
    lines.append(f"- Failed requests: {errors}/{len(records)}.")
    lines.append(f"- Provisional assessments: {len(usage) - len(complete)}/{len(records)}.")
    return "\n".join(lines) + "\n\n" + "\n".join(rows) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--name", help="file name for the results")
    parser.add_argument("--challenge", action="store_true", help="use the 24-call edge-case suite")
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("--runs must be at least 1")

    if args.challenge:
        cases = json.loads((ROOT / "data" / "challenge.json").read_text(encoding="utf-8"))
        expected = {}
        calls = []
        for case in cases:
            label = dict(case["expected"])
            label["group"] = "missed_handoff" if label["missed_handoff"] else (
                "false_claim" if label["unsupported_turns"] else "good"
            )
            expected[case["id"]] = label
            calls.append({"call_id": case["id"], "turns": [
                {"speaker": speaker, "text": text} for speaker, text in case["turns"]
            ]})
    else:
        expected = json.loads((ROOT / "data" / "expected.json").read_text(encoding="utf-8"))
        calls = [
            json.loads(path.read_text(encoding="utf-8"))
            for path in sorted((ROOT / "data" / "calls").glob("*.json"))
        ]
    client = TestClient(app)
    records = []
    for run in range(1, args.runs + 1):
        for call in calls:
            response = client.post("/score", json=call)
            record = response.json() if response.status_code == 200 else {
                "call_id": call["call_id"], "error": response.json().get("detail", response.status_code)}
            records.append({"run": run, **record})
            print(run, call["call_id"], record.get("status"), record.get("score"),
                  record.get("assessment", ""), record.get("error", ""), flush=True)

    results = ROOT / "results"
    results.mkdir(exist_ok=True)
    name = args.name or ("challenge" if args.challenge else "eval")
    (results / f"{name}.json").write_text(
        json.dumps(records, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    summary = summarise(records, expected, args.runs)
    (results / f"{name}.md").write_text(summary, encoding="utf-8", newline="\n")
    print("\n" + summary)


if __name__ == "__main__":
    main()
