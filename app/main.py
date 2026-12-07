"""FastAPI score API and dashboard."""

import os
import time
from collections import deque
from functools import lru_cache
from pathlib import Path
from threading import BoundedSemaphore, Lock

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .judge import Assessment, Judge, JudgeError, build_judge
from .schemas import PastedTranscript, ScoreResponse, Transcript, Usage
from .scoring import score_call
from .transcript import parse_pasted

PAGES_ORIGIN = "https://piyushdas-2004.github.io"
MAX_BODY_BYTES = 100_000
app = FastAPI(title="Voice Call QA Scorer", version="2.0.0")


class HostedBudget:
    """Best-effort burst limits within this process. The provider enforces its account quota."""

    def __init__(self):
        self.events: deque[tuple[float, str]] = deque()
        self.lock = Lock()
        self.slots = BoundedSemaphore(2)

    def reserve(self, client: str) -> bool:
        with self.lock:
            now = time.monotonic()
            while self.events and self.events[0][0] <= now - 60:
                self.events.popleft()
            if len(self.events) >= 12 or sum(client == key for _, key in self.events) >= 4:
                return False
            if not self.slots.acquire(blocking=False):
                return False
            self.events.append((now, client))
            return True


class UnavailableJudge:
    def __init__(self, explanation: str):
        self.explanation = explanation

    def judge(self, _transcript: Transcript) -> Assessment:
        return Assessment(None, None, Usage(model="local-rules"), (self.explanation,))


hosted_budget = HostedBudget()


@lru_cache
def get_judge() -> Judge:
    try:
        return build_judge()
    except JudgeError as error:
        return UnavailableJudge(str(error))


@app.middleware("http")
async def limit_body(request: Request, call_next):
    if request.method == "POST" and request.url.path == "/score":
        size = request.headers.get("content-length")
        if size is not None and (not size.isdecimal() or len(size) > 9 or int(size) > MAX_BODY_BYTES):
            return JSONResponse(status_code=413, content={"detail": "The request is too large."})
    return await call_next(request)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[PAGES_ORIGIN],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@app.exception_handler(RequestValidationError)
async def invalid_input(_request: Request, error: RequestValidationError) -> JSONResponse:
    # FastAPI's default validation body can echo the transcript. Only return error locations and messages.
    detail = [{key: item[key] for key in ("loc", "msg", "type")} for item in error.errors()]
    return JSONResponse(status_code=422, content={"detail": detail})


@app.get("/healthz")
def health(judge: Judge = Depends(get_judge)) -> dict:
    return {"status": "ok", "model_configured": not isinstance(judge, UnavailableJudge)}


@app.get("/live-config.json", include_in_schema=False)
def dashboard_config() -> dict:
    return {"score_url": "./score"}


@app.post("/score", response_model=ScoreResponse)
def score(body: Transcript | PastedTranscript, request: Request, judge: Judge = Depends(get_judge)) -> ScoreResponse:
    if isinstance(body, PastedTranscript):
        try:
            transcript = parse_pasted(body)
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
    else:
        transcript = body

    hosted = bool(os.getenv("VERCEL") or os.getenv("QA_HOSTED"))
    if hosted:
        # Vercel overwrites this header at its edge. Use the direct peer on local deployments.
        client = request.client.host if request.client else "unknown"
        if os.getenv("VERCEL"):
            client = request.headers.get("x-vercel-forwarded-for", client).split(",")[0].strip()
        if not hosted_budget.reserve(client):
            assessment = Assessment(None, None, Usage(model="local-rules"), (
                "The live judge is busy. The score is provisional. Try again shortly.",
            ))
        else:
            try:
                assessment = _assess(judge, transcript)
            finally:
                hosted_budget.slots.release()
    else:
        assessment = _assess(judge, transcript)
    result = score_call(transcript, assessment)
    if isinstance(body, PastedTranscript):
        result.transcript_turns = transcript.turns
    return result


def _assess(judge: Judge, transcript: Transcript) -> Assessment:
    try:
        return judge.judge(transcript)
    except JudgeError as error:
        return Assessment(None, None, Usage(model="local-rules"), (str(error),))


# Mount last so it does not shadow the API or Swagger UI.
app.mount("/", StaticFiles(directory=Path(__file__).resolve().parent.parent / "docs", html=True), name="page")
