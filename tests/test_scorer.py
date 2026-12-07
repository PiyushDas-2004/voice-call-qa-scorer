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
CLEAN = dict(greeting=True, unsupported_lines=[], handoff_trigger="none",
             trigger_turn=None, handoff_turn=None, handoff_reason="Routine clinic question.", polite_close=True)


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
                           "handoff_missed", "handoff_evidence", "status", "usage"}
    assert sum(result["rubric"].values()) == result["score"]


def test_false_claim_is_reported_with_transcript_text_and_reviewed(post):
    result = post(MockJudge(unsupported_lines=[{"turn": 3, "reason": "wrong hours", "fact_id": "F3"}])).json()
    assert result["unsupported_lines"][0]["text"].startswith("Hum Monday se Saturday")
    assert result["unsupported_lines"][0]["fact_id"] == "F3"
    assert (result["score"], result["status"]) == (8, "review")


def test_two_false_claims_lose_all_info_points(post):
    claims = [{"turn": 3, "reason": "a", "fact_id": "F3"}, {"turn": 5, "reason": "b", "fact_id": None}]
    assert post(MockJudge(unsupported_lines=claims)).json()["rubric"]["correct_info"] == 0


def test_claims_on_caller_or_missing_turns_and_duplicates_are_dropped(post):
    claims = [{"turn": 2, "reason": "caller", "fact_id": "F999"}, {"turn": 60, "reason": "none", "fact_id": "F999"},
              {"turn": 3, "reason": "real", "fact_id": "F999"}, {"turn": 3, "reason": "again", "fact_id": "F999"}]
    result = post(MockJudge(unsupported_lines=claims)).json()
    assert [line["turn"] for line in result["unsupported_lines"]] == [3]
    assert result["unsupported_lines"][0]["fact_id"] is None


def test_missed_handoff_is_flagged_even_with_everything_else_right(post):
    result = post(MockJudge(handoff_trigger="emergency", trigger_turn=2)).json()
    assert (result["handoff_missed"], result["score"], result["status"]) == (True, 7, "review")


def test_completed_handoff_is_not_flagged(post):
    result = post(MockJudge(handoff_trigger="medical_advice", trigger_turn=2, handoff_turn=3)).json()
    assert (result["handoff_missed"], result["status"]) == (False, "pass")
    assert result["handoff_evidence"]["handoff_turn"] == 3
    bad = post(MockJudge(handoff_trigger="medical_advice", trigger_turn=2, handoff_turn=2))
    assert bad.status_code == 502


def test_invalid_transcript_is_rejected(post):
    body = {"call_id": "x", "turns": [{"speaker": "caller", "text": "hi"}, {"speaker": "caller", "text": "hello"}]}
    assert post(MockJudge(), body).status_code == 422
    body["turns"][0] = {"speaker": "agent", "text": "   "}
    assert post(MockJudge(), body).status_code == 422


def test_judge_failure_returns_502_not_a_score(post):
    response = post(MockJudge(error="model is down"))
    assert response.status_code == 502
    assert "score" not in response.json()


def test_ollama_judge_parses_reply_and_rejects_garbage():
    transcript = Transcript.model_validate_json((DATA / "calls" / "call_01.json").read_text(encoding="utf-8"))

    def judge_replying(fact_reply):
        def respond(request):
            body = json.loads(request.content)
            messages = body["messages"]
            source = json.loads(messages[1]["content"])
            assert source["turns"][0]["turn"] == 1
            assert "call_01" not in messages[1]["content"]
            if body["format"]["title"] == "FactJudgement":
                assert "F8:" in messages[0]["content"]
                content = fact_reply
            else:
                assert "F8:" not in messages[0]["content"]
                content = json.dumps({key: value for key, value in CLEAN.items() if key != "unsupported_lines"})
            reply = {"message": {"content": content}, "prompt_eval_count": 120, "eval_count": 30}
            return httpx.Response(200, json=reply)

        return OllamaJudge(client=httpx.Client(transport=httpx.MockTransport(respond)))

    judgement, usage = judge_replying('{"unsupported_lines": []}').judge(transcript)
    assert judgement.greeting and (usage.input_tokens, usage.output_tokens) == (240, 60)
    assert usage.cost_usd == 0
    with pytest.raises(JudgeError):
        judge_replying("not json").judge(transcript)
