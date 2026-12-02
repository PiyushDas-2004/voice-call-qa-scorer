"""Endpoint, scoring and output-format tests. The model is mocked: no API key, no network."""
import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.judge import JudgeError, OllamaJudge
from app.main import app, get_judge
from app.schemas import Judgement, Transcript, Usage

DATA = Path(__file__).resolve().parent.parent / "data"
USAGE = Usage(model="mock", input_tokens=10, output_tokens=5, latency_seconds=0.01)
CLEAN = dict(greeting=True, unsupported_lines=[], handoff_trigger="none", handoff_done=False, polite_close=True)


class MockJudge:
    def __init__(self, error: str | None = None, **changes):
        self.error = error
        self.judgement = Judgement.model_validate({**CLEAN, **changes})

    def judge(self, transcript):
        if self.error:
            raise JudgeError(self.error)
        return self.judgement, USAGE


@pytest.fixture
def post():
    def send(judge, body=None):
        app.dependency_overrides[get_judge] = lambda: judge
        body = body or json.loads((DATA / "calls" / "call_01.json").read_text(encoding="utf-8"))
        return TestClient(app).post("/score", json=body)

    yield send
    app.dependency_overrides.clear()


def test_good_call_scores_ten_and_passes(post):
    result = post(MockJudge()).json()
    assert (result["score"], result["status"], result["handoff_missed"]) == (10, "pass", False)


def test_response_has_the_documented_fields(post):
    result = post(MockJudge()).json()
    assert set(result) == {"call_id", "score", "rubric", "unsupported_lines", "handoff_trigger",
                           "handoff_missed", "status", "usage"}
    assert sum(result["rubric"].values()) == result["score"]


def test_false_claim_is_reported_with_transcript_text_and_reviewed(post):
    result = post(MockJudge(unsupported_lines=[{"turn": 3, "reason": "not in facts"}])).json()
    assert result["unsupported_lines"][0]["text"].startswith("Hum Monday se Saturday")
    assert (result["score"], result["status"]) == (8, "review")


def test_two_false_claims_lose_all_info_points(post):
    claims = [{"turn": 3, "reason": "a"}, {"turn": 5, "reason": "b"}]
    assert post(MockJudge(unsupported_lines=claims)).json()["rubric"]["correct_info"] == 0


def test_claims_on_caller_or_missing_turns_and_duplicates_are_dropped(post):
    claims = [{"turn": 2, "reason": "caller"}, {"turn": 99, "reason": "none"}, {"turn": 0, "reason": "none"},
              {"turn": 3, "reason": "real"}, {"turn": 3, "reason": "again"}]
    result = post(MockJudge(unsupported_lines=claims)).json()
    assert [line["turn"] for line in result["unsupported_lines"]] == [3]


def test_missed_handoff_is_flagged_even_with_everything_else_right(post):
    result = post(MockJudge(handoff_trigger="emergency")).json()
    assert (result["handoff_missed"], result["score"], result["status"]) == (True, 7, "review")


def test_completed_handoff_is_not_flagged(post):
    result = post(MockJudge(handoff_trigger="medical_advice", handoff_done=True)).json()
    assert (result["handoff_missed"], result["status"]) == (False, "pass")


def test_invalid_transcript_is_rejected(post):
    body = {"call_id": "x", "turns": [{"speaker": "caller", "text": "hi"}, {"speaker": "caller", "text": "hello"}]}
    assert post(MockJudge(), body).status_code == 422


def test_judge_failure_returns_502_not_a_score(post):
    response = post(MockJudge(error="model is down"))
    assert response.status_code == 502
    assert "score" not in response.json()


def test_ollama_judge_parses_reply_and_rejects_garbage():
    transcript = Transcript.model_validate_json((DATA / "calls" / "call_01.json").read_text(encoding="utf-8"))

    def judge_replying(content):
        reply = {"message": {"content": content}, "prompt_eval_count": 120, "eval_count": 30}
        transport = httpx.MockTransport(lambda request: httpx.Response(200, json=reply))
        return OllamaJudge(client=httpx.Client(transport=transport))

    judgement, usage = judge_replying(json.dumps(CLEAN)).judge(transcript)
    assert judgement.greeting and (usage.input_tokens, usage.output_tokens) == (120, 30)
    with pytest.raises(JudgeError):
        judge_replying("not json").judge(transcript)
