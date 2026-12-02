"""POST /score: score one call transcript. The demo page is served at /."""
from functools import lru_cache
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .judge import Judge, JudgeError, build_judge
from .schemas import ScoreResponse, Transcript
from .scoring import score_call

PAGES_ORIGIN = "https://piyushdas-2004.github.io"

app = FastAPI(title="Voice Call QA Scorer")
# Lets the hosted demo page call a server running on the visitor's own machine, and no other website.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[PAGES_ORIGIN],
    allow_methods=["POST"],
    allow_headers=["Content-Type"],
    allow_private_network=True,
)


@lru_cache
def get_judge() -> Judge:
    return build_judge()


@app.post("/score", response_model=ScoreResponse)
def score(transcript: Transcript, judge: Judge = Depends(get_judge)) -> ScoreResponse:
    try:
        judgement, usage = judge.judge(transcript)
    except JudgeError as error:
        # Never invent a score when the judge fails.
        raise HTTPException(status_code=502, detail=str(error)) from error
    return score_call(transcript, judgement, usage)


# Mounted last so it does not shadow /score or /docs.
app.mount("/", StaticFiles(directory=Path(__file__).resolve().parent.parent / "docs", html=True), name="page")
