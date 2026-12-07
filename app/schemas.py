"""Request, model judgement and API response contracts."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

HandoffTrigger = Literal["none", "emergency", "angry_caller", "medical_advice"]
TurnNumber = Annotated[int, Field(ge=1, le=60)]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class Turn(BaseModel):
    speaker: Literal["agent", "caller"]
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class Transcript(BaseModel):
    call_id: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    turns: list[Turn] = Field(min_length=2, max_length=60)

    @field_validator("turns")
    @classmethod
    def validate_turns(cls, turns: list[Turn]) -> list[Turn]:
        if {turn.speaker for turn in turns} != {"agent", "caller"}:
            raise ValueError("include at least one agent turn and one caller turn")
        if sum(len(turn.text.encode("utf-8")) for turn in turns) > 6000:
            raise ValueError("combined turn text must fit within 6000 UTF-8 bytes")
        return turns


class Claim(BaseModel):
    """One agent turn that contains at least one unsupported statement."""

    model_config = ConfigDict(extra="forbid")
    turn: TurnNumber
    reason: Reason
    fact_id: str | None = Field(description="One related clinic fact ID, or null.")


class FactJudgement(BaseModel):
    model_config = ConfigDict(extra="forbid")
    unsupported_lines: list[Claim] = Field(max_length=60)


class CallJudgement(BaseModel):
    model_config = ConfigDict(extra="forbid")
    greeting: bool
    polite_close: bool
    handoff_trigger: HandoffTrigger
    trigger_turn: TurnNumber | None
    handoff_turn: TurnNumber | None
    handoff_reason: Reason


class Judgement(FactJudgement, CallJudgement):
    """Combined judgements. Points and status are computed separately."""


class UnsupportedLine(Claim):
    text: str


class HandoffEvidence(BaseModel):
    trigger_turn: TurnNumber
    handoff_turn: TurnNumber | None
    reason: str


class Rubric(BaseModel):
    greeting: int
    correct_info: int
    handoff: int
    polite_close: int


class Usage(BaseModel):
    model: str
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    latency_seconds: float = Field(ge=0)
    cost_usd: float | None = Field(default=None, ge=0)


class ScoreResponse(BaseModel):
    call_id: str
    score: int = Field(ge=0, le=10)
    rubric: Rubric
    unsupported_lines: list[UnsupportedLine]
    handoff_trigger: HandoffTrigger
    handoff_missed: bool
    handoff_evidence: HandoffEvidence | None
    status: Literal["pass", "review"]
    usage: Usage
