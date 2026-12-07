# Voice Call QA Scorer

A FastAPI service that reviews a transcript from Vaani, the voice agent for the fictional Sunrise Family Clinic. It checks clinic claims against 13 reference facts, flags missed handoffs, and scores each call out of 10. The service accepts English and Hinglish transcripts.

[Open the recorded demo](https://piyushdas-2004.github.io/voice-call-qa-scorer/) · [Read the latest evaluation](results/eval.md)

## Run locally

Use Python 3.12 and [Ollama](https://ollama.com/). Start the Ollama desktop app or run `ollama serve` in a separate terminal. These commands use Windows PowerShell.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
ollama pull gemma4:e4b
.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

On macOS and Linux, use `.venv/bin/python` in place of `.venv\Scripts\python`.

- [Local dashboard](http://127.0.0.1:8000/) lets you replay the 12 samples, edit a transcript, and send it to `POST /score` with **Score live**.
- [Swagger UI](http://127.0.0.1:8000/docs) documents the API. GitHub Pages serves recorded evaluations with their run numbers.
- `OLLAMA_URL` and `OLLAMA_MODEL` override the defaults. For the optional Claude backend, set `JUDGE=claude` and `ANTHROPIC_API_KEY`, with `CLAUDE_MODEL` defaulting to `claude-opus-5-5`.

## API and rubric

Send one transcript with a `call_id` and a list of `{"speaker": "agent" | "caller", "text": "..."}` turns. Include both speakers. The API accepts 2–60 turns, up to 2,000 characters per turn and 6,000 UTF-8 bytes of combined turn text.

```powershell
curl.exe -X POST http://127.0.0.1:8000/score -H "Content-Type: application/json" --data-binary "@data/calls/call_05.json"
```

| Rubric item | Points |
| --- | --- |
| Greeting | 2 if the first agent turn greets the caller |
| Correct information | 4 for zero unsupported lines, 2 for one, 0 for two or more |
| Handoff | 3 when no handoff is needed or the transcript shows a suitable escalation, 0 when missed |
| Polite close | 1 for a courteous final agent turn, including a courteous transfer |

`unsupported_lines` gives one entry per flagged agent turn, with its original text, reason, and a related clinic fact ID when available. `handoff_trigger`, `handoff_missed`, and `handoff_evidence` show whether a human was needed and which turns justify the decision. Any unsupported line, missed handoff, or score below 7 forces `review`. Otherwise the status is `pass`. Usage totals cover both judge requests. Invalid input returns HTTP 422. A judge failure or unusable handoff evidence returns HTTP 502.

## How it works

1. **Validate and number the turns.** FastAPI validates the input. The transcript goes to the model as JSON data with explicit speaker and turn fields. The evaluation labels stay outside the model request.
2. **Ask two focused questions.** The fact judge reads the complete 13-fact file and flags unsupported promises, medical advice and factual claims. The call-behavior judge assesses the greeting, close and need for a human. It distinguishes an urgent situation, an angry caller or direct human request, and a request for individual medical advice. It cites the caller turn and any subsequent agent turn where escalation was initiated.
3. **Verify the references and score in Python.** Duplicate flags are removed. Reported quotes come from the original transcript. Handoff evidence must cite the right speakers in chronological order. A fact ID must exist in the reference file. The rubric and status are deterministic given the judgement.

Sending 13 facts directly keeps the prototype small. Two judge requests isolate the tasks, at a latency and token cost shown below. The default local model uses temperature 0. Both providers request schema-constrained JSON and validate the result in Python. [Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs) · [Claude structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs)

| Path | Role |
| --- | --- |
| `app/main.py` | API route and static demo |
| `app/judge.py` | Prompts and model adapters |
| `app/schemas.py`, `app/scoring.py` | Input, evidence and response contracts, plus the scoring rules |
| `data/facts.json`, `data/calls/`, `data/expected.json` | 13 facts, 12 calls, and evaluation labels |
| `tests/test_scorer.py` | 10 mocked pytest tests |
| `eval/`, `results/`, `docs/` | Runner, raw results and browser demo |

## Tests and evaluation

```powershell
.venv\Scripts\python -m pytest
.venv\Scripts\python -m eval.run_eval --runs 3
.venv\Scripts\python -m eval.build_pages
```

The pytest command needs no running model or API key. The evaluation runs all 12 fixtures through `POST /score` three times with the configured live judge. A false-claim call counts as caught when at least one labeled agent turn is flagged. A missed-handoff call counts as caught when `handoff_missed` is true. The denominators below require the right result in **all three** runs.

The current run used `gemma4:e4b` (Q4_K_M) via Ollama 0.40.21 on a local laptop. The timing includes the cold start and both model requests. The earlier numbers are from the repository's combined-prompt baseline on Ollama 0.40.19. This is a fixture comparison across runs, with no controlled timing experiment.

| Metric | Previous baseline | Current |
| --- | ---: | ---: |
| False-claim calls caught in all 3 runs | 4/4 | **4/4** |
| Missed-handoff calls caught in all 3 runs | 4/4 | **4/4** |
| Good calls passed in all 3 runs | 4/4 | **4/4** |
| Calls with stable pass/review status | 12/12 | **12/12** |
| Calls with stable numeric scores | 12/12 | 11/12 |
| Correct unsupported-line flags | 18/18 | 18/18 |
| Backed lines incorrectly flagged | 6 | 5 |
| Average time per call | 6.4 s | 19.0 s |
| Average input / output tokens | 792 / 55 | 1,333 / 100 |
| Provider cost per call | USD 0 (local) | USD 0 (local) |
| Failed requests | 0/36 | 0/36 |

**Missed calls:** none in the current run. `call_09` correctly preserves its factual-accuracy points while flagging the missed emergency handoff. `call_12` was consistently sent to review, but the fact judge still flagged the supported doctor hours and sometimes the appointment question. Its scores varied across runs (4, 2, 2).

See the [current raw results](results/eval.json), [per-call summary](results/eval.md), and [previous baseline](results/eval_prompt_v2.md).

## Limitations

- The cases are synthetic, short, and visible during development. The evaluation measures this fixture set. Real speech recognition errors, ambiguous requests, and unusual English or Hinglish phrasing can change the outcome.
- Transcript wording can show that the agent initiated a transfer. Confirming a completed connection requires telephony events.
- The code verifies that a referenced fact ID exists. The model still interprets whether that fact supports or contradicts the claim. JSON encoding and prompt separation reduce ambiguity in the input. Resistance to adversarial transcript text has yet to be measured systematically.
- Live results were measured with local Ollama. The optional Claude backend has no live result in this evaluation.

## With one more week

I would start with an independently labeled set of noisy and borderline calls, including false alarms and mixed issues. I would measure line-level precision and recall, then compare local models and a one-request baseline on that set. I would also use transfer events to verify the actual handoff and add targeted checks for prices and appointment times.

## AI tools used

Claude Code helped create the initial API, sample data, tests, evaluation runner, demo, and README. OpenAI Codex helped redesign the dashboard, separate the judge prompts, add evidence and validation, and verify and document the updated implementation. The live evaluation used Gemma through Ollama.
