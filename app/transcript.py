"""Convert pasted speaker-labelled dialogue into the regular request shape."""

import json
import re

from pydantic import ValidationError

from .schemas import MAX_TURNS, PastedTranscript, Transcript

AGENTS = {"agent", "ai", "assistant", "bot", "receptionist", "vaani", "एजेंट"}
CALLERS = {"caller", "customer", "human", "patient", "user", "you", "कॉलर", "मरीज"}
SPEAKERS = "|".join(sorted(AGENTS | CALLERS))
TIMESTAMP = r"\d{1,2}:\d{2}(?::\d{2})?(?:[.,]\d{1,3})?"
HEADER = re.compile(
    rf"^\s*(?:[-*•]\s*)?(?:(?:\[{TIMESTAMP}\]|\({TIMESTAMP}\)|{TIMESTAMP})\s*(?:[-–]\s*)?)?"
    rf"(?:\*\*)?(?P<speaker>{SPEAKERS})(?:\*\*)?\s*[:：–—]\s*(?:\*\*)?\s*(?P<text>.*)$",
    re.IGNORECASE,
)


def parse_pasted(request: PastedTranscript) -> Transcript:
    body = request.transcript.lstrip("\ufeff").strip()
    if body.startswith("{"):
        try:
            data = json.loads(body)
            return Transcript.model_validate({"call_id": request.call_id, "turns": data.get("turns")})
        except (RecursionError, ValueError) as error:
            raise ValueError("pasted JSON must contain valid Agent and Caller turns in a turns array") from error

    turns: list[dict] = []
    active = None
    for number, raw in enumerate(body.splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        header = HEADER.fullmatch(line)
        if header:
            speaker = "agent" if header["speaker"].casefold() in AGENTS else "caller"
            active = {"speaker": speaker, "parts": [header["text"]] if header["text"] else []}
            turns.append(active)
            if len(turns) > MAX_TURNS:
                raise ValueError(f"keep the transcript within {MAX_TURNS} speaker turns")
        elif active is not None:
            active["parts"].append(line)
        elif not line.startswith("```"):
            raise ValueError(f"line {number} must begin with a speaker, such as Agent: or Caller:")

    if turns and turns[-1]["parts"] and turns[-1]["parts"][-1] == "```":
        turns[-1]["parts"].pop()
    try:
        return Transcript.model_validate({
            "call_id": request.call_id,
            "turns": [{"speaker": turn["speaker"], "text": "\n".join(turn["parts"])} for turn in turns],
        })
    except ValidationError as error:
        message = error.errors(include_input=False, include_url=False)[0]["msg"]
        raise ValueError(message) from error
