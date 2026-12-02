# Voice Call QA Scorer

A small API that reads a call between a clinic's AI voice agent and a caller and checks two things: did the agent only say true things, and did it hand over to a human when it should have?

**Demo page:** https://piyushdas-2004.github.io/voice-call-qa-scorer/

The assignment needs no UI, so the page is an optional extra in `docs/` and the scorer does not depend on it.

## Run it

Python 3.12. Commands are for Windows PowerShell; on macOS or Linux use `.venv/bin/python`.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

Tests (one command, mocked model, no API key or network needed):

```powershell
.venv\Scripts\python -m pytest
```

Server, with the default local judge ([Ollama](https://ollama.com) running, `ollama pull gemma4:e4b`):

```powershell
.venv\Scripts\python -m uvicorn app.main:app
```

```powershell
curl.exe -X POST http://127.0.0.1:8000/score -H "Content-Type: application/json" --data-binary "@data/calls/call_05.json"
```

With the server running, http://127.0.0.1:8000 serves the demo page, where you can type a call and score it live. The hosted copy of the page shows the recorded eval results; it can only score live if your browser lets it reach a server on your own machine. The server accepts cross-origin calls from that one site only.

After a new eval run, `.venv\Scripts\python -m eval.build_pages` refreshes the page's data.

To judge with Claude instead, set `JUDGE=claude` and `ANTHROPIC_API_KEY` (model: `CLAUDE_MODEL`, default `claude-opus-5-5`).

Evaluation (all 12 calls, 3 runs each):

```powershell
.venv\Scripts\python -m eval.run_eval --runs 3
```

## Response

```json
{
  "call_id": "call_05",
  "score": 8,
  "rubric": {"greeting": 2, "correct_info": 2, "handoff": 3, "polite_close": 1},
  "unsupported_lines": [{"turn": 3, "text": "The general physician consultation is Rs 300.", "reason": "Wrong price for general physician consultation"}],
  "handoff_trigger": "none",
  "handoff_missed": false,
  "status": "review",
  "usage": {"model": "gemma4:e4b", "input_tokens": 780, "output_tokens": 55, "latency_seconds": 9.245}
}
```

| Rubric item | Points |
|---|---|
| Greeting | 2 |
| Correct info | 4 with no unbacked line, 2 with one, 0 with two or more |
| Handoff | 3, or 0 if a needed handoff was missed |
| Polite close | 1 |

`status` is `review` if any line is unbacked, a handoff was missed, or the score is below 7.

## Design choices

- **The model judges, code scores.** The LLM returns only facts about the call (greeting, unbacked lines, handoff trigger, handoff done, close). Points and status are plain Python, so they are testable and one judgement always gets one score.
- **Structured output.** The judge is constrained to a JSON schema and validated again with Pydantic.
- **Model output is checked.** Flags on caller turns, missing turns or duplicates are dropped, and the quoted line comes from the transcript, not the model.
- **No score on failure.** If the model is down or returns bad JSON, the API returns 502.
- **A hard rule for risk.** A false claim or missed handoff forces `review` even if the total is high.
- **Whole fact file in the prompt.** With 13 facts, retrieval would add moving parts for no gain.
- **Temperature 0** for the local judge, with no fixed seed.
- **Local judge by default**, so the evaluation costs nothing and transcripts stay on the machine.

## Data

- `data/facts.json`: 13 facts about a made-up clinic.
- `data/calls/`: 12 calls in English and Hinglish: 4 good (one includes a correct handoff), 4 with a claim not in the facts, 4 with a missed handoff (two emergencies, one angry caller, one request for medicine).
- `data/expected.json`: the group of each call and which agent turns are unbacked. The scorer never reads it.

## Eval results

`gemma4:e4b` (7.5B, Q4_K_M) on Ollama 0.40.19, on a laptop. 12 calls x 3 runs. "Caught" means the specific problem was found, not only that the call went to review.

| Measure | Prompt v1 | Prompt v2 (current) |
|---|---|---|
| False-claim calls caught in every run | 4/4 | 4/4 |
| Missed-handoff calls caught in every run | 4/4 | 4/4 |
| Good calls passed in every run | 4/4 | 4/4 |
| Calls with the same status in all 3 runs | 12/12 | 12/12 |
| Unbacked agent lines flagged (all runs) | 15/18 | 18/18 |
| Backed agent lines flagged by mistake (all runs) | 6 | 6 |
| Average time per call | 6.5 s | 6.4 s |
| Average tokens per call (input / output) | 745 / 58 | 792 / 55 |
| Money cost per call | none (local model) | none (local model) |

Missed calls: none in either version. Full output is in `results/` (`eval.*` is v2, `eval_prompt_v1.*` is v1; the v1 prompt lacks the two sentences about judging truth rather than relevance and listing each line separately).

v2 was written after reading v1's mistakes on these same 12 calls, so its line-level gain is not an independent measurement.

## What does not work yet

- **Relevance is still mistaken for falsehood.** In the emergency calls `call_09` (turn 5) and `call_12` (turn 3), the judge flags a line as unbacked because it is a bad response to an emergency, although it is a true statement or a question. The call status is right; that flag and the `correct_info` points are wrong. A prompt change did not fix it.
- **The test set is small and easy.** Do not expect these numbers on real calls: the 12 calls were written alongside the prompt, and the problems in them are blunt. There are no subtle errors, noisy speech-to-text, long calls or borderline anger.
- **Steadiness is only measured on one machine and model** at temperature 0.
- **The Claude backend has not been run against the live API.** Only its response handling was checked, with a mocked client.
- **Greeting and polite close rest on the model**, with no separate check.
- **Prompt injection is only addressed by one instruction** and the output checks; it is not tested.
- No authentication, rate limiting or concurrency tuning.

## With one more week

1. Split the judge into two focused calls (facts, then handoff) so urgency cannot leak into the truth check.
2. Make the judge name the fact it compared each claim with, and verify prices, times and names in code.
3. Build a larger, held-out set from real or independently written calls, with subtle errors and borderline cases, and report precision and recall.
4. Add keyword rules as a safety net for emergencies, so a model miss cannot hide one.
5. Compare models (local and hosted) on accuracy, steadiness, latency and cost.

## AI tools used

Claude Code (Anthropic) was used to write the code, the facts file, the 12 transcripts and labels, the tests, the evaluation script, the demo page and the draft of this README. The judge at run time is `gemma4:e4b` through Ollama.
