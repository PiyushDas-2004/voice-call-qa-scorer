"""Serve POST /score and the local demo."""

from functools import lru_cache
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .judge import Judge, JudgeError, build_judge
from .schemas import ScoreResponse, Transcript
from .scoring import score_call

app = FastAPI(title="Voice Call QA Scorer", version="1.1.0")


@lru_cache
def get_judge() -> Judge:
    return build_judge()


@app.post(
    "/score",
    response_model=ScoreResponse,
    responses={502: {"description": "Judge unavailable or returned unusable evidence"}},
)
def score(transcript: Transcript, judge: Judge = Depends(get_judge)) -> ScoreResponse:
    judgement, usage = judge.judge(transcript)
    return score_call(transcript, judgement, usage)


@app.exception_handler(JudgeError)
async def judge_error(_request: Request, error: JudgeError) -> JSONResponse:
    return JSONResponse(status_code=502, content={"detail": str(error)})


# Mount last so the page does not shadow /score or /docs.
app.mount("/", StaticFiles(directory=Path(__file__).resolve().parent.parent / "docs", html=True), name="page")
