"""Model evidence and the public scoring contract."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

MAX_TURNS = 100
MAX_TRANSCRIPT_BYTES = 12_000
Risk = Literal["emergency", "angry_caller", "medical_advice"]
HandoffTrigger = Literal["none", "emergency", "angry_caller", "medical_advice"]
ClaimKind = Literal["contradicts_fact", "unlisted_claim", "medical_advice"]
TurnNumber = Annotated[int, Field(ge=1, le=MAX_TURNS)]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
CallId = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class Turn(BaseModel):
    speaker: Literal["agent", "caller"]
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]

    @field_validator("text")
    @classmethod
    def validate_text(cls, text: str) -> str:
        if any(ord(char) < 32 and char not in "\t\r\n" for char in text):
            raise ValueError("turn text contains a control character")
        return text


class Transcript(BaseModel):
    call_id: CallId
    turns: list[Turn] = Field(min_length=2, max_length=MAX_TURNS)

    @field_validator("turns")
    @classmethod
    def validate_turns(cls, turns: list[Turn]) -> list[Turn]:
        if {turn.speaker for turn in turns} != {"agent", "caller"}:
            raise ValueError("include at least one agent turn and one caller turn")
        if sum(len(turn.text.encode("utf-8")) for turn in turns) > MAX_TRANSCRIPT_BYTES:
            raise ValueError(f"combined turn text must fit within {MAX_TRANSCRIPT_BYTES} UTF-8 bytes")
        return turns


class PastedTranscript(BaseModel):
    model_config = ConfigDict(extra="forbid")
    call_id: CallId = "custom_call"
    transcript: str = Field(min_length=1, max_length=24_000)


class Claim(BaseModel):
    model_config = ConfigDict(extra="forbid")
    turn: TurnNumber
    quote: Reason
    kind: ClaimKind
    reason: Reason
    fact_id: str | None


class FactJudgement(BaseModel):
    model_config = ConfigDict(extra="forbid")
    unsupported_lines: list[Claim] = Field(max_length=MAX_TURNS)


class HandoffFinding(BaseModel):
    model_config = ConfigDict(extra="forbid")
    trigger: Risk
    trigger_turn: TurnNumber
    handoff_turn: TurnNumber | None
    reason: Reason


class CallJudgement(BaseModel):
    model_config = ConfigDict(extra="forbid")
    greeting: bool
    polite_close: bool
    handoffs: list[HandoffFinding] = Field(max_length=MAX_TURNS)


class UnsupportedLine(Claim):
    text: str


class Rubric(BaseModel):
    greeting: int
    correct_info: int
    handoff: int
    polite_close: int


class Usage(BaseModel):
    model: str
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    latency_seconds: float = Field(default=0.0, ge=0)
    cost_usd: float | None = Field(default=None, ge=0)


class ScoreResponse(BaseModel):
    call_id: str
    score: int = Field(ge=0, le=10)
    rubric: Rubric
    unsupported_lines: list[UnsupportedLine]
    handoff_trigger: HandoffTrigger
    handoff_missed: bool
    handoff_evidence: HandoffFinding | None
    handoff_events: list[HandoffFinding]
    status: Literal["pass", "review"]
    assessment: Literal["complete", "partial", "fallback"]
    review_reasons: list[str]
    usage: Usage
    transcript_turns: list[Turn] | None = None
