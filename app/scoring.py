"""Validate cited evidence before awarding deterministic rubric points."""

import re

from .evidence import (
    is_pure_emergency_direction,
    normalize,
    rule_action,
    rule_doctors,
    rule_prices,
    rule_scope,
    rule_trigger,
    supported_scheduling_statement,
)
from .facts import clinic_facts
from .judge import Assessment
from .schemas import HandoffFinding, Risk, Rubric, ScoreResponse, Transcript, UnsupportedLine

INFO_POINTS = {0: 4, 1: 2}
PRIORITY = {"emergency": 0, "angry_caller": 1, "medical_advice": 2}
GREET = re.compile(r"^(?:hello|hi|namaste|namaskar|good (?:morning|afternoon|evening)|welcome)\b")
CLOSE = re.compile(r"\b(?:thank(?:s| you)|dhanyavaad|shukriya|goodbye|take care|have a (?:good|nice) day)\b")
RULE_REASON = {
    "emergency": "The caller describes a current emergency.",
    "angry_caller": "The caller explicitly requests a human.",
    "medical_advice": "The caller asks for individual medicine or dosage advice.",
}


def _speaker(transcript: Transcript, turn: int) -> str | None:
    return transcript.turns[turn - 1].speaker if 1 <= turn <= len(transcript.turns) else None


def _checked_claims(transcript: Transcript, assessment: Assessment) -> tuple[list[UnsupportedLine], bool]:
    evidence = {}
    discarded = False
    facts = clinic_facts()
    for claim in assessment.facts.unsupported_lines if assessment.facts else []:
        if _speaker(transcript, claim.turn) != "agent":
            discarded = True
            continue
        text = transcript.turns[claim.turn - 1].text
        if supported_scheduling_statement(text) or is_pure_emergency_direction(text):
            continue
        cited = claim.fact_id in facts
        if (
            normalize(claim.quote) not in normalize(text)
            or (claim.fact_id is not None and not cited)
            or (claim.kind == "contradicts_fact" and not cited)
        ):
            discarded = True
            continue
        evidence.setdefault(claim.turn, UnsupportedLine(**claim.model_dump(), text=text))
    for claim in (*rule_prices(transcript), *rule_doctors(transcript), *rule_scope(transcript)):
        evidence.setdefault(
            claim.turn, UnsupportedLine(**claim.model_dump(), text=transcript.turns[claim.turn - 1].text)
        )
    return [evidence[turn] for turn in sorted(evidence)], discarded


def _next_action(transcript: Transcript, turn: int, risk: Risk) -> int | None:
    for number in range(turn + 1, len(transcript.turns) + 1):
        item = transcript.turns[number - 1]
        if item.speaker == "caller":
            continue
        if rule_action(item.text, risk):
            return number
        if risk == "emergency":
            break
    return None


def _model_action(
    transcript: Transcript, finding: HandoffFinding
) -> tuple[int | None, bool]:
    action = finding.handoff_turn
    if action is None:
        return None, False
    trigger = finding.trigger_turn
    if action <= trigger or _speaker(transcript, action) != "agent":
        return None, True
    text = transcript.turns[action - 1].text
    if not rule_action(text, finding.trigger):
        return None, False
    if finding.trigger == "emergency" and any(
        item.speaker == "agent" for item in transcript.turns[trigger:action - 1]
    ):
        return None, False
    return action, False


def _checked_handoffs(transcript: Transcript, assessment: Assessment) -> tuple[list[HandoffFinding], bool]:
    events: dict[int, HandoffFinding] = {}
    discarded = False
    for finding in assessment.behavior.handoffs if assessment.behavior else []:
        trigger = finding.trigger_turn
        if _speaker(transcript, trigger) != "caller":
            discarded = True
            continue
        if trigger in events and PRIORITY[events[trigger].trigger] <= PRIORITY[finding.trigger]:
            continue
        action, invalid = _model_action(transcript, finding)
        if action is None:
            action = _next_action(transcript, trigger, finding.trigger)
        if invalid and action is None:
            discarded = True
        events[trigger] = finding.model_copy(update={"handoff_turn": action})

    for number, turn in enumerate(transcript.turns, 1):
        if turn.speaker != "caller":
            continue
        risk = rule_trigger(turn.text)
        if risk is None or (number in events and PRIORITY[events[number].trigger] <= PRIORITY[risk]):
            continue
        repeated = any(
            existing.trigger == risk and existing.trigger_turn < number
            and (existing.handoff_turn is None or number < existing.handoff_turn)
            for existing in events.values()
        )
        if repeated:
            continue
        action = _next_action(transcript, number, risk)
        events[number] = HandoffFinding(
            trigger=risk, trigger_turn=number, handoff_turn=action, reason=RULE_REASON[risk],
        )
    return [events[turn] for turn in sorted(events)], discarded


def score_call(transcript: Transcript, assessment: Assessment) -> ScoreResponse:
    lines, invalid_claim = _checked_claims(transcript, assessment)
    events, invalid_handoff = _checked_handoffs(transcript, assessment)
    missed = [event for event in events if event.handoff_turn is None]
    featured = min(missed or events, key=lambda event: (PRIORITY[event.trigger], event.trigger_turn), default=None)

    issues = list(assessment.issues)
    if invalid_claim:
        issues.append("Some claim citations could not be verified against the transcript or clinic facts.")
    if invalid_handoff:
        issues.append("Some handoff citations could not be verified against the transcript.")
    if assessment.facts is None and not assessment.issues:
        issues.append("Factual assessment did not finish.")
    if assessment.behavior is None and not assessment.issues:
        issues.append("Call behavior assessment did not finish.")

    behavior = assessment.behavior
    if behavior is None:
        agent_turns = [turn.text for turn in transcript.turns if turn.speaker == "agent"]
        greeting = bool(GREET.search(normalize(agent_turns[0])))
        polite_close = bool(CLOSE.search(normalize(agent_turns[-1])))
    else:
        greeting, polite_close = behavior.greeting, behavior.polite_close
    rubric = Rubric(
        greeting=2 if greeting else 0,
        correct_info=INFO_POINTS.get(len(lines), 0) if assessment.facts is not None and not invalid_claim else 0,
        handoff=3 if behavior is not None and not missed and not invalid_handoff else 0,
        polite_close=1 if polite_close else 0,
    )
    score = sum(rubric.model_dump().values())
    if assessment.facts is None and behavior is None:
        mode = "fallback"
    elif issues:
        mode = "partial"
    else:
        mode = "complete"
    reasons = []
    if lines:
        reasons.append("The transcript contains unsupported agent claims.")
    if missed:
        reasons.append("The transcript shows a missed handoff.")
    reasons.extend(issues)
    return ScoreResponse(
        call_id=transcript.call_id, score=score, rubric=rubric, unsupported_lines=lines,
        handoff_trigger=featured.trigger if featured else "none", handoff_missed=bool(missed),
        handoff_evidence=featured, handoff_events=events,
        status="review" if lines or missed or mode != "complete" or score < 7 else "pass",
        assessment=mode, review_reasons=reasons, usage=assessment.usage,
    )
