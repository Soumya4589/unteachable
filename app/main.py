"""Web server: serves the browser page and keeps the API key on the server."""

import logging
import os
from pathlib import Path
from typing import Annotated, Literal

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sarvamai.core.api_error import ApiError

from app import character, exam, sarvam, transcript

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

log = logging.getLogger("uvicorn.error")
app = FastAPI()

Language = Literal["tanglish", "tamil", "english"]
MAX_AUDIO_BYTES = 5 * 1024 * 1024


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=2000)


class TurnRequest(BaseModel):
    language: Language
    topic: str = Field(min_length=1, max_length=120)
    scene: str
    depth: str
    notes: list[Annotated[str, Field(max_length=200)]] = Field(max_length=40)
    messages: list[Message] = Field(min_length=1, max_length=20)


class PaperRequest(BaseModel):
    language: Language
    topic: str = Field(min_length=1, max_length=120)
    depth: str


class ExamAnswerRequest(BaseModel):
    language: Language
    topic: str = Field(min_length=1, max_length=120)
    scene: str
    question: str = Field(min_length=1, max_length=300)
    key: str = Field(min_length=1, max_length=300)
    notes: list[Annotated[str, Field(max_length=200)]] = Field(max_length=40)
    earlier: list[Annotated[str, Field(max_length=500)]] = Field(max_length=exam.QUESTIONS)


class ExamAnswer(BaseModel):
    question: str = Field(min_length=1, max_length=300)
    key: str = Field(min_length=1, max_length=300)
    lines: list[Annotated[str, Field(max_length=200)]] = Field(max_length=2)


class MarkRequest(BaseModel):
    topic: str = Field(min_length=1, max_length=120)
    answers: list[ExamAnswer] = Field(min_length=1, max_length=exam.QUESTIONS)
    heard: list[Annotated[str, Field(max_length=2000)]] = Field(max_length=60)


class TranscriptRequest(BaseModel):
    # The name becomes a file name, so allow only a date and time, never a path.
    name: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}$")
    text: str = Field(min_length=1, max_length=10_000)


class SpeakRequest(BaseModel):
    language: Language
    voice: str
    text: str = Field(min_length=1, max_length=2000)


@app.exception_handler(ApiError)
def sarvam_error(_: Request, error: ApiError) -> JSONResponse:
    log.error("Sarvam returned %s: %s", error.status_code, error.body)
    reasons = {
        402: "The Sarvam credits have run out.",
        403: "Sarvam rejected the API key. Check it in .env.",
        429: "Too many requests. Wait a few seconds and try again.",
    }
    detail = reasons.get(error.status_code, "Sarvam could not handle that. Try again.")
    return JSONResponse({"detail": detail}, status_code=502)


@app.exception_handler(httpx.TransportError)
def network_error(_: Request, error: httpx.TransportError) -> JSONResponse:
    log.error("Could not reach Sarvam: %r", error)
    return JSONResponse(
        {"detail": "Could not reach Sarvam. Check your internet."}, status_code=502
    )


@app.middleware("http")
async def check_for_new_files(request: Request, call_next) -> Response:
    """Make browsers ask if a file has changed. Without this, a refresh could mix old and new files."""
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-cache"
    return response


@app.get("/api/health")
def health() -> dict[str, bool]:
    """Report whether a key is present. Never return the key itself."""
    return {
        "ok": True,
        "key_configured": bool(os.getenv("SARVAM_API_KEY")),
        "transcripts": transcript.is_on(),
    }


@app.get("/api/languages")
def languages() -> list[dict]:
    return [
        {"id": key, "label": value["label"], "voices": value["voices"]}
        for key, value in sarvam.LANGUAGES.items()
    ]


# One turn is three calls: listen, turn, speak. The page shows each step as it finishes.


@app.post("/api/listen")
def listen(
    audio: Annotated[UploadFile, File()], language: Annotated[Language, Form()]
) -> dict[str, str]:
    data = audio.file.read(MAX_AUDIO_BYTES + 1)
    if len(data) > MAX_AUDIO_BYTES:
        raise HTTPException(413, "That recording is too long.")
    # Browsers send "audio/webm;codecs=opus". Sarvam wants only the first part.
    content_type = (audio.content_type or "audio/webm").split(";")[0]
    return {"text": sarvam.listen(data, content_type, language)}


@app.post("/api/turn")
def turn(body: TurnRequest) -> dict:
    """Return what the character says, their mood and the changes to their notes."""
    config = character.settings()
    if body.scene not in config["scenes"] or body.depth not in config["depths"]:
        raise HTTPException(422, "Unknown scene or depth.")
    messages = [message.model_dump() for message in body.messages]
    try:
        return character.turn(
            body.topic, body.scene, body.depth, body.language, body.notes, messages
        )
    except (ValueError, KeyError, TypeError) as error:
        log.error("The reply was not in the expected format: %r", error)
        raise HTTPException(502, "The reply got mixed up. Try again.") from error


# The exam is three steps: write the paper, answer each question, mark all the answers.


@app.post("/api/exam/paper")
def exam_paper(body: PaperRequest) -> list[dict]:
    if body.depth not in character.settings()["depths"]:
        raise HTTPException(422, "Unknown depth.")
    try:
        return exam.write_paper(body.topic, body.depth, body.language)
    except (ValueError, KeyError, TypeError) as error:
        log.error("The exam paper was not in the expected format: %r", error)
        raise HTTPException(502, "The exam paper got mixed up. Try again.") from error


@app.post("/api/exam/answer")
def exam_answer(body: ExamAnswerRequest) -> dict:
    if body.scene not in character.settings()["scenes"]:
        raise HTTPException(422, "Unknown scene.")
    try:
        return exam.answer(
            body.topic,
            body.scene,
            body.language,
            body.question,
            body.key,
            body.notes,
            body.earlier,
        )
    except (ValueError, KeyError, TypeError) as error:
        log.error("The exam answer was not in the expected format: %r", error)
        raise HTTPException(502, "His answer got mixed up. Try again.") from error


@app.post("/api/exam/marks")
def exam_marks(body: MarkRequest) -> dict:
    return exam.mark(body.topic, [item.model_dump() for item in body.answers], body.heard)


@app.post("/api/speak")
def speak(body: SpeakRequest) -> dict[str, str]:
    if body.voice not in sarvam.LANGUAGES[body.language]["voices"]:
        raise HTTPException(422, "Unknown voice for this language.")
    return {"audio": sarvam.speak(body.text, body.language, body.voice)}


@app.post("/api/transcript")
def save_transcript(body: TranscriptRequest) -> dict[str, bool]:
    if not transcript.is_on():
        raise HTTPException(404, "Transcripts are turned off.")
    transcript.add(body.name, body.text)
    return {"saved": True}


# Keep this last: it handles every path not matched above.
app.mount("/", StaticFiles(directory=ROOT / "static", html=True), name="static")
