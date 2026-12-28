"""Web server: serves the browser page and keeps the API key on the server."""

import logging
import os
from pathlib import Path as FilePath
from typing import Annotated, Literal

import httpx
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, Form, HTTPException, Path, Request, Response, UploadFile
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import AfterValidator, BaseModel, Field
from sarvamai.core.api_error import ApiError

from app import character, exam, languages, limits, material, sarvam, transcript

ROOT = FilePath(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

log = logging.getLogger("uvicorn.error")
app = FastAPI()


def known_language(language: str) -> str:
    if language not in languages.all_languages():
        raise ValueError("Unknown language.")
    return language


Language = Annotated[str, AfterValidator(known_language)]
MAX_AUDIO_BYTES = 5 * 1024 * 1024
MAX_MATERIAL_BYTES = 10 * 1024 * 1024
MAX_REQUEST_BYTES = MAX_MATERIAL_BYTES + 1024 * 1024
LIMITED = [Depends(limits.check)]  # For every call that costs credits. See limits.py.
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
    material: str = Field("", max_length=material.MAX_CHARACTERS)  # The player's own study material.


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


class TranslateRequest(BaseModel):
    language: Language
    lines: list[Annotated[str, Field(min_length=1, max_length=200)]] = Field(
        min_length=1, max_length=120
    )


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
    if int(request.headers.get("content-length") or 0) > MAX_REQUEST_BYTES:
        return JSONResponse({"detail": "That file is too big. Use one under 10 MB."}, status_code=413)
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
def list_languages() -> list[dict]:
    """Return what the page needs for each language: names, voices and the student's fixed lines."""
    shown = ("label", "native", "voices", "address", "hello", "back")
    return [
        {"id": key, "translates": bool(value["translate_mode"])} | {name: value[name] for name in shown}
        for key, value in languages.all_languages().items()
    ]


@app.post("/api/round")
def start_round(request: Request) -> dict[str, str]:
    """Give the page a pass for one round, or say why it has to wait. Empty when limits are off."""
    return {"round": limits.start(limits.visitor(request), request.headers.get("x-round", ""))}


def read_audio(audio: UploadFile) -> tuple[bytes, str]:
    """Return a recording and its type, or stop with an error if it is too long."""
    data = audio.file.read(MAX_AUDIO_BYTES + 1)
    if len(data) > MAX_AUDIO_BYTES:
        raise HTTPException(413, "That recording is too long.")
    # Browsers send "audio/webm;codecs=opus". Sarvam wants only the first part.
    return data, (audio.content_type or "audio/webm").split(";")[0]


# Before the lesson: say the topic instead of typing it, or add study material.


@app.post("/api/topic", dependencies=LIMITED)
def spoken_topic(
    audio: Annotated[UploadFile, File()], language: Annotated[Language, Form()]
) -> dict[str, str]:
    data, content_type = read_audio(audio)
    return {"topic": sarvam.topic_from_speech(data, content_type, language)[:120]}


@app.post("/api/material", dependencies=[Depends(limits.check_file)])
def add_material(file: Annotated[UploadFile, File()]) -> dict[str, str]:
    """Start reading a photo or PDF. The page then asks for the result until it is ready."""
    kind = file.content_type or ""
    if kind not in material.KINDS:
        raise HTTPException(415, "Use a PDF, or a JPG or PNG photo.")
    data = file.file.read(MAX_MATERIAL_BYTES + 1)
    if len(data) > MAX_MATERIAL_BYTES:
        raise HTTPException(413, "That file is too big. Use one under 10 MB.")
    # A plain name of our own, because the player's file name could hold private details.
    return {"job": sarvam.start_reading(f"material{material.KINDS[kind]}", data, kind)}


@app.get("/api/material/{job}", dependencies=LIMITED)
def get_material(job: Annotated[str, Path(pattern=r"^[A-Za-z0-9_-]{8,80}$")]) -> dict:
    try:
        return material.result(job)
    except material.Unreadable as error:
        raise HTTPException(422, str(error)) from error


@app.post("/api/translate", dependencies=LIMITED)
def translate(body: TranslateRequest) -> dict[str, list[str]]:
    """Translate new notebook lines, which are kept in English, into the lesson's language."""
    if not languages.get(body.language)["translate_mode"]:
        raise HTTPException(422, "The notebook is already in this language.")
    return {"lines": list(character.pool.map(lambda line: sarvam.translate(line, body.language), body.lines))}


# One turn is three calls: listen, turn, speak. The page shows each step as it finishes.


@app.post("/api/listen", dependencies=LIMITED)
def listen(
    audio: Annotated[UploadFile, File()], language: Annotated[Language, Form()]
) -> dict[str, str]:
    data, content_type = read_audio(audio)
    return {"text": sarvam.listen(data, content_type, language)}


def check_choices(student: str = "chintu", scene: str = "school", depth: str = "how") -> None:
    """Stop with an error if the page asks for a student, scene or depth that doesn't exist."""
    config = character.settings()
    choices = {"students": student, "scenes": scene, "depths": depth}
    if any(choice not in config[name] for name, choice in choices.items()):
        raise HTTPException(422, "Unknown student, scene or depth.")


@app.post("/api/turn", dependencies=LIMITED)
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


@app.post("/api/exam/basics", dependencies=LIMITED)
def exam_basics(body: BasicsRequest) -> list[dict]:
    check_choices(depth=body.depth)
    try:
        return exam.write_basics(body.topic, body.depth, body.language, body.material)
    except (ValueError, KeyError, TypeError) as error:
        log.error("The basic questions were not in the expected format: %r", error)
        raise HTTPException(502, "The exam paper got mixed up. Try again.") from error


@app.post("/api/exam/paper", dependencies=LIMITED)
def exam_paper(body: PaperRequest) -> list[dict]:
    check_choices(depth=body.depth)
    basics = [item.model_dump() for item in body.basics]
    try:
        return exam.write_paper(
            body.topic, body.depth, body.language, body.notes, basics, body.material
        )
    except (ValueError, KeyError, TypeError) as error:
        log.error("The exam paper was not in the expected format: %r", error)
        raise HTTPException(502, "The exam paper got mixed up. Try again.") from error


@app.post("/api/exam/answer", dependencies=LIMITED)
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
        raise HTTPException(502, "The answer got mixed up. Try again.") from error


@app.post("/api/exam/marks", dependencies=LIMITED)
def exam_marks(body: MarkRequest) -> dict:
    check_choices(body.student)
    answers = [item.model_dump() for item in body.answers]
    return exam.mark(body.topic, body.student, answers, body.heard, body.notes)


@app.post("/api/speak", dependencies=LIMITED)
def speak(body: SpeakRequest) -> dict[str, str]:
    if body.voice not in languages.voices(body.language):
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
