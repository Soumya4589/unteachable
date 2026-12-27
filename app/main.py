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
Notes = Annotated[list[Annotated[str, Field(max_length=200)]], Field(max_length=120)]


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=2000)


class MissedQuestion(BaseModel):
    question: str = Field(min_length=1, max_length=300)
    key: str = Field(max_length=300)  # Only for checking. He never sees it.
    said: str = Field(max_length=500)
    marks: int = Field(ge=0, le=2)
    answered: bool = True  # False if his notebook had nothing about it.
    covered: bool = False  # The player has explained it rightly since.


class PastExam(BaseModel):
    total: int = Field(ge=0)
    full: int = Field(ge=1)
    missed: list[MissedQuestion] = Field(max_length=exam.QUESTIONS)


class TurnRequest(BaseModel):
    language: Language
    student: str = "chintu"
    exam: PastExam | None = None  # Only in a second lesson, after an exam.
    done: bool = False  # The player has said that the topic is finished.
    check_topic: bool = False  # At the start: is the player really teaching this topic?
    topic: str = Field(min_length=1, max_length=120)
    scene: str
    depth: str
    notes: Notes
    messages: list[Message] = Field(min_length=1, max_length=20)


class BasicsRequest(BaseModel):
    language: Language
    topic: str = Field(min_length=1, max_length=120)
    depth: str


class ExamQuestion(BaseModel):
    question: str = Field(min_length=1, max_length=300)
    key: str = Field(min_length=1, max_length=300)
    spoken: str = Field(min_length=1, max_length=300)


class PaperRequest(BasicsRequest):
    notes: Notes
    basics: list[ExamQuestion] = Field(min_length=1, max_length=exam.QUESTIONS)


class ExamAnswerRequest(BaseModel):
    language: Language
    student: str = "chintu"
    topic: str = Field(min_length=1, max_length=120)
    scene: str
    question: str = Field(min_length=1, max_length=300)
    key: str = Field(min_length=1, max_length=300)
    notes: Notes
    earlier: list[Annotated[str, Field(max_length=500)]] = Field(max_length=exam.QUESTIONS)


class ExamAnswer(BaseModel):
    question: str = Field(min_length=1, max_length=300)
    key: str = Field(min_length=1, max_length=300)
    lines: list[Annotated[str, Field(max_length=200)]] = Field(max_length=exam.LINES)


class MarkRequest(BaseModel):
    student: str = "chintu"
    notes: Notes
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


def check_choices(student: str = "chintu", scene: str = "school", depth: str = "how") -> None:
    """Stop with an error if the page asks for a student, scene or depth that doesn't exist."""
    config = character.settings()
    choices = {"students": student, "scenes": scene, "depths": depth}
    if any(choice not in config[name] for name, choice in choices.items()):
        raise HTTPException(422, "Unknown student, scene or depth.")


@app.post("/api/turn")
def turn(body: TurnRequest) -> dict:
    """Return what the character says, their mood and the changes to their notes."""
    check_choices(body.student, body.scene, body.depth)
    messages = [message.model_dump() for message in body.messages]
    try:
        return character.turn(
            body.topic,
            body.scene,
            body.depth,
            body.language,
            body.student,
            body.notes,
            messages,
            body.exam.model_dump() if body.exam else None,
            body.done,
            body.check_topic,
        )
    except (ValueError, KeyError, TypeError) as error:
        log.error("The reply was not in the expected format: %r", error)
        raise HTTPException(502, "The reply got mixed up. Try again.") from error


# The exam: basic questions before the lesson, the full paper after it, an answer to each question,
# then marks for all the answers.


@app.post("/api/exam/basics")
def exam_basics(body: BasicsRequest) -> list[dict]:
    check_choices(depth=body.depth)
    try:
        return exam.write_basics(body.topic, body.depth, body.language)
    except (ValueError, KeyError, TypeError) as error:
        log.error("The basic questions were not in the expected format: %r", error)
        raise HTTPException(502, "The exam paper got mixed up. Try again.") from error


@app.post("/api/exam/paper")
def exam_paper(body: PaperRequest) -> list[dict]:
    check_choices(depth=body.depth)
    basics = [item.model_dump() for item in body.basics]
    try:
        return exam.write_paper(body.topic, body.depth, body.language, body.notes, basics)
    except (ValueError, KeyError, TypeError) as error:
        log.error("The exam paper was not in the expected format: %r", error)
        raise HTTPException(502, "The exam paper got mixed up. Try again.") from error


@app.post("/api/exam/answer")
def exam_answer(body: ExamAnswerRequest) -> dict:
    check_choices(body.student, body.scene)
    try:
        return exam.answer(
            body.topic,
            body.scene,
            body.language,
            body.student,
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
    check_choices(body.student)
    answers = [item.model_dump() for item in body.answers]
    return exam.mark(body.topic, body.student, answers, body.heard, body.notes)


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
