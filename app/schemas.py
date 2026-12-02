"""Request, judge and response shapes."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Turn(BaseModel):
    speaker: Literal["agent", "caller"]
    text: str = Field(min_length=1, max_length=2000)


class Transcript(BaseModel):
    call_id: str = Field(min_length=1, max_length=100)
    turns: list[Turn] = Field(min_length=2, max_length=60)

    @field_validator("turns")
    @classmethod
    def needs_an_agent_turn(cls, turns: list[Turn]) -> list[Turn]:
        if not any(t.speaker == "agent" for t in turns):
            raise ValueError("the transcript has no agent turn")
        return turns


class Claim(BaseModel):
    """An agent line the judge could not back with the facts."""
    model_config = ConfigDict(extra="forbid")
    turn: int
    reason: str


class Judgement(BaseModel):
    """What the model is asked to decide. It never produces the score."""
    model_config = ConfigDict(extra="forbid")
    greeting: bool
    unsupported_lines: list[Claim]
    handoff_trigger: Literal["none", "emergency", "angry_caller", "medical_advice"]
    handoff_done: bool
    polite_close: bool


class UnsupportedLine(BaseModel):
    turn: int
    text: str
    reason: str


class Rubric(BaseModel):
    greeting: int
    correct_info: int
    handoff: int
    polite_close: int


class Usage(BaseModel):
    model: str
    input_tokens: int
    output_tokens: int
    latency_seconds: float


class ScoreResponse(BaseModel):
    call_id: str
    score: int = Field(ge=0, le=10)
    rubric: Rubric
    unsupported_lines: list[UnsupportedLine]
    handoff_trigger: str
    handoff_missed: bool
    status: Literal["pass", "review"]
    usage: Usage
