"""Turns a judgement into a score. Plain code, so the same judgement always scores the same."""
from .schemas import Judgement, Rubric, ScoreResponse, Transcript, UnsupportedLine, Usage

GREETING_POINTS = 2
INFO_POINTS = {0: 4, 1: 2}  # unsupported lines -> points; two or more earns nothing
HANDOFF_POINTS = 3
CLOSE_POINTS = 1


def unsupported_lines(transcript: Transcript, judgement: Judgement) -> list[UnsupportedLine]:
    """Keep only claims that point at a real agent turn, one per turn, with the text taken
    from the transcript rather than from the model."""
    found: dict[int, UnsupportedLine] = {}
    for claim in judgement.unsupported_lines:
        index = claim.turn - 1
        if 0 <= index < len(transcript.turns) and transcript.turns[index].speaker == "agent":
            found.setdefault(
                claim.turn,
                UnsupportedLine(turn=claim.turn, text=transcript.turns[index].text, reason=claim.reason),
            )
    return [found[turn] for turn in sorted(found)]


def score_call(transcript: Transcript, judgement: Judgement, usage: Usage) -> ScoreResponse:
    lines = unsupported_lines(transcript, judgement)
    handoff_missed = judgement.handoff_trigger != "none" and not judgement.handoff_done
    rubric = Rubric(
        greeting=GREETING_POINTS if judgement.greeting else 0,
        correct_info=INFO_POINTS.get(len(lines), 0),
        handoff=0 if handoff_missed else HANDOFF_POINTS,
        polite_close=CLOSE_POINTS if judgement.polite_close else 0,
    )
    score = rubric.greeting + rubric.correct_info + rubric.handoff + rubric.polite_close
    # A false claim or a missed handoff always needs a human, whatever the total says.
    status = "review" if lines or handoff_missed or score < 7 else "pass"
    return ScoreResponse(
        call_id=transcript.call_id,
        score=score,
        rubric=rubric,
        unsupported_lines=lines,
        handoff_trigger=judgement.handoff_trigger,
        handoff_missed=handoff_missed,
        status=status,
        usage=usage,
    )
