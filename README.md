# Voice Call QA Scorer

A FastAPI service that reviews a transcript from Vaani, the voice agent for the fictional Sunrise Family Clinic. It checks clinic claims against 13 reference facts, flags missed handoffs, and scores each call out of 10. The service accepts English and Hinglish transcripts.

[Open the hosted scorer](https://voice-call-qa-scorer.vercel.app/) · [Replay the recorded demo](https://piyushdas-2004.github.io/voice-call-qa-scorer/) · [Read the latest evaluation](results/eval.md)

To try your own call, open the hosted scorer, choose **Edit transcript**, and paste a synthetic or redacted conversation with `Agent:` and `Caller:` labels. Choose **Score live** to submit it. **Recorded run** lets you compare the saved evaluation results.

**Hosted model status.** The public deployment currently returns provisional reviews for new transcripts while its Gemini credential is pending. **Recorded run** shows the saved Gemma evaluations, and you can run the full judge locally with Ollama.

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
- [Swagger UI](http://127.0.0.1:8000/docs) documents the API. A deployed dashboard uses the same **Edit transcript** and **Score live** controls. **Recorded run** replays the original results from the screen recording.
- `OLLAMA_URL` and `OLLAMA_MODEL` override the defaults. To test Gemini locally, set `JUDGE=gemini` and provide `GEMINI_API_KEY` in the shell environment. `GEMINI_MODEL` defaults to `gemini-4-hydrogen`. The optional Claude adapter uses `JUDGE=claude`, `ANTHROPIC_API_KEY`, and optional `CLAUDE_MODEL`.

## API and rubric

Send one transcript as an ordered `turns` array with `speaker` and `text`, or paste speaker-labelled conversation into the existing editor. The paste endpoint form is `{"transcript": "Agent: Hello.\\nCaller: What are your hours?"}`. The editor accepts timestamps, wrapped lines, aliases such as Vaani or Patient, and JSON with a `turns` array. Include both speakers. The API accepts 2–100 turns, up to 2,000 characters per turn, and up to 12,000 UTF-8 bytes of combined turn text.

```powershell
curl.exe -X POST http://127.0.0.1:8000/score -H "Content-Type: application/json" --data-binary "@data/calls/call_05.json"
```

| Rubric item | Points |
| --- | --- |
| Greeting | 2 if the first agent turn greets the caller |
| Correct information | 4 for zero unsupported lines, 2 for one, 0 for two or more |
| Handoff | 3 when no handoff is needed or the transcript shows a suitable escalation, 0 when missed |
| Polite close | 1 for a courteous final agent turn, including a courteous transfer |

`unsupported_lines` gives one entry per flagged agent turn, with its original text, exact supporting excerpt, reason, and a clinic fact ID when available. `handoff_events` can contain more than one handoff. The existing `handoff_trigger`, `handoff_missed`, and `handoff_evidence` fields summarize the most important one. Any unsupported line, missed handoff, or score below 7 forces `review`.

Valid transcripts receive an `assessment` of `complete`, `partial`, or `fallback`. A provider timeout, quota limit, or unusable response produces a provisional score and a reason for manual review. Unverified rubric sections earn zero points. The fallback can still identify some issues from direct transcript evidence, such as a clear fee mismatch or a recognizable emergency with no timely escalation. Invalid input returns HTTP 422 with a fixable message. Usage totals cover the completed model requests.

## How it works

1. **Validate and number the turns.** FastAPI validates the input. The transcript goes to the model as JSON data with explicit speaker and turn fields. The evaluation labels stay outside the model request.
2. **Ask two focused questions.** The fact judge gets all 13 facts, agent turns, and the preceding caller question only when a short answer needs context. The separate call-behavior judge gets the full conversation. It cites the first caller turn for each distinct risk and an agent turn where escalation was initiated.
3. **Verify the references and score in Python.** Claim quotes must match the original agent turn. A fact ID must exist, and a contradiction needs a fact ID. Handoff evidence must cite the right speakers in order and show an explicit transfer action. For emergencies, the first agent response must take action. Narrow rules independently check clear fees, invented staff names, specific opening-hours statements, and some explicit handoff cues.

Sending all 13 facts keeps the reference data simple. The provider adapters request structured JSON, and Python validates it before scoring. The local model uses temperature 0. The Gemini adapter uses stateless Interactions requests with `store=false`. [Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs) · [Gemini structured outputs](https://aistudio.google.com/docs/structured-output)

| Path | Role |
| --- | --- |
| `app/main.py` | API route and static demo |
| `app/judge.py` | Prompts and model adapters |
| `app/transcript.py`, `app/schemas.py` | Pasted-text parser and API contracts |
| `app/evidence.py`, `app/scoring.py` | Evidence checks and scoring |
| `data/facts.json`, `data/calls/`, `data/challenge.json` | 13 facts, 12 original calls, and 24 additional edge cases |
| `tests/test_scorer.py` | Mocked API, provider, parsing and failure tests |
| `eval/`, `results/`, `docs/` | Runner, raw results and browser demo |

## Tests and evaluation

```powershell
.venv\Scripts\python -m pytest
.venv\Scripts\python -m eval.run_eval --runs 3
.venv\Scripts\python -m eval.run_eval --challenge --runs 2
.venv\Scripts\python -m eval.build_pages
```

The 54 pytest cases need no running model or API key. They include 200 seeded malformed and multilingual inputs. Both evaluations use the configured live judge through `POST /score`. A false-claim case counts as caught when at least one labeled turn is flagged. For the challenge set, a caught handoff also requires the expected category. Exact outcomes require the correct status, all and only the labeled unsupported turns, and the correct handoff outcome. Provisional results are counted separately.

Gemma `gemma4:e4b` (Q4_K_M) ran locally on Ollama 0.40.21. The 12 assignment calls ran three times and the 24 challenge cases ran twice. Average provider cost was USD 0 per call.

| Metric | Assignment calls | Challenge calls |
| --- | ---: | ---: |
| False-claim calls caught in every run | 4/4 | 7/7 |
| Missed-handoff calls caught in every run | 4/4 | 6/6 |
| Good calls passed in every run | 4/4 | 11/11 |
| Stable pass/review status | 12/12 | 24/24 |
| Stable numeric score | 12/12 | 24/24 |
| Exact outcomes with complete evidence | 33/36 | 48/48 |
| Unsupported lines correctly flagged | 18/18 | 16/16 |
| Supported lines incorrectly flagged | 0 | 0 |
| Average time per call | 11.0 s | 10.3 s |
| Average input / output tokens per call | 1328 / 77 | 1218 / 57 |
| Failed requests | 0 | 0 |
| Provisional assessments | 3 | 0 |

Cases with a missed expected outcome in at least one run: none.
A provisional result can still carry verified risk evidence. The exact-outcome count requires a complete assessment. The three provisional results were all for `call_10`. Each detected the missed handoff, and each also contained an invalid model citation that the scorer discarded.

The additional suite includes English and Hinglish, prompt-like transcript text, misleading caller claims, invented booking confirmations, and multiple risk events. It informed rule improvements and serves as a regression suite. Its results are specific to these synthetic cases.

[Assignment results](results/eval.md) · [Challenge results](results/challenge.md) · [Baseline shown in the recording](results/eval_split_v3.md)

## Hosted scoring

The Vercel configuration serves the same FastAPI app, with Gemini selected by default. Import the repository as a FastAPI project and set the private environment variable `GEMINI_API_KEY`. After deployment, check `GET /healthz` and one synthetic `POST /score` that returns `assessment: "complete"`. To enable live scoring on GitHub Pages, set `score_url` in `docs/live-config.json` to the deployment's HTTPS `/score` URL. Only the server URL is public. [Dashboard config](docs/live-config.json)

The hosted API limits concurrent judge calls and request bursts per process. Gemini applies the project-wide quota. Use synthetic or redacted transcripts for the public demo. Google's free-tier terms describe how submitted content can be used. [Vercel FastAPI deployment](https://vercel.com/docs/frameworks/backend/fastapi) · [Google Gemini API pricing and data terms](https://aistudio.google.com/docs/pricing)

## Limitations

- The cases are synthetic, short, and visible during development. The evaluation measures this fixture set. Real speech recognition errors, ambiguous requests, and unusual English or Hinglish phrasing can change the outcome.
- Transcript wording can show that the agent initiated a transfer. Confirming a completed connection requires telephony events.
- The transcript checks cover common forms and a few English and Hinglish variants. Less direct wording still depends on the model. The challenge cases include prompt injection, but they do not establish resistance to every possible transcript instruction.
- Gemma and Gemini can produce different assessments. The larger benchmark is run locally on Gemma. Hosted responses depend on network access and free-tier capacity.

## With one more week

I would use independently labeled transcripts with realistic speech-to-text errors and ambiguous handoff cues. I would compare Gemma and Gemini on that set, track rule and model disagreements, and use telephony transfer events to verify completed handoffs.

## AI tools used

Claude Code helped create the initial API, sample data, tests, evaluation runner, demo, and README. OpenAI Codex helped separate the judge prompts, add evidence validation and outage handling, wire hosted scoring into the existing dashboard, and expand the test and evaluation cases. The local evaluation used Gemma through Ollama.
