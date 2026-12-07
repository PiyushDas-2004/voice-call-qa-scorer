"""Turn validated evidence into deterministic rubric points and status."""

from .judge import JudgeError, clinic_facts
from .schemas import HandoffEvidence, Judgement, Rubric, ScoreResponse, Transcript, UnsupportedLine, Usage

GREETING_POINTS = 2
INFO_POINTS = {0: 4, 1: 2}
HANDOFF_POINTS = 3
CLOSE_POINTS = 1


def unsupported_lines(transcript: Transcript, judgement: Judgement) -> list[UnsupportedLine]:
    found: dict[int, UnsupportedLine] = {}
    for claim in judgement.unsupported_lines:
        index = claim.turn - 1
        if 0 <= index < len(transcript.turns) and transcript.turns[index].speaker == "agent":
            found.setdefault(
                claim.turn,
                UnsupportedLine(
                    turn=claim.turn,
                    text=transcript.turns[index].text,
                    reason=claim.reason,
                    fact_id=claim.fact_id if claim.fact_id in clinic_facts() else None,
                ),
            )
    return [found[turn] for turn in sorted(found)]


def handoff_evidence(transcript: Transcript, judgement: Judgement) -> HandoffEvidence | None:
    if judgement.handoff_trigger == "none":
        return None
    trigger = judgement.trigger_turn
    if trigger is None or not 1 <= trigger <= len(transcript.turns) or transcript.turns[trigger - 1].speaker != "caller":
        raise JudgeError("the model did not cite a valid caller turn for the handoff")
    action = judgement.handoff_turn
    if action is not None and (
        not trigger < action <= len(transcript.turns) or transcript.turns[action - 1].speaker != "agent"
    ):
        raise JudgeError("the model did not cite a valid agent turn after the handoff trigger")
    return HandoffEvidence(trigger_turn=trigger, handoff_turn=action, reason=judgement.handoff_reason)


def score_call(transcript: Transcript, judgement: Judgement, usage: Usage) -> ScoreResponse:
    lines = unsupported_lines(transcript, judgement)
    evidence = handoff_evidence(transcript, judgement)
    handoff_missed = evidence is not None and evidence.handoff_turn is None
    rubric = Rubric(
        greeting=GREETING_POINTS if judgement.greeting else 0,
        correct_info=INFO_POINTS.get(len(lines), 0),
        handoff=0 if handoff_missed else HANDOFF_POINTS,
        polite_close=CLOSE_POINTS if judgement.polite_close else 0,
    )
    score = sum(rubric.model_dump().values())
    status = "review" if lines or handoff_missed or score < 7 else "pass"
    return ScoreResponse(
        call_id=transcript.call_id,
        score=score,
        rubric=rubric,
        unsupported_lines=lines,
        handoff_trigger=judgement.handoff_trigger,
        handoff_missed=handoff_missed,
        handoff_evidence=evidence,
        status=status,
        usage=usage,
    )
