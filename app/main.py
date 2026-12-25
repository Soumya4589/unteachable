"""Web server: serves the browser page and keeps the API key on the server."""

import logging
import os
from pathlib import Path
from typing import Annotated, Literal

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sarvamai.core.api_error import ApiError

from app import sarvam

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

log = logging.getLogger("uvicorn.error")
app = FastAPI()

Language = Literal["tanglish", "tamil", "english"]
MAX_AUDIO_BYTES = 5 * 1024 * 1024


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=2000)


class ReplyRequest(BaseModel):
    language: Language
    messages: list[Message] = Field(min_length=1, max_length=20)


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


@app.get("/api/health")
def health() -> dict[str, bool]:
    """Report whether a key is present. Never return the key itself."""
    return {"ok": True, "key_configured": bool(os.getenv("SARVAM_API_KEY"))}


@app.get("/api/languages")
def languages() -> list[dict]:
    return [
        {"id": key, "label": value["label"], "voices": value["voices"]}
        for key, value in sarvam.LANGUAGES.items()
    ]


# One turn is three calls: listen, reply, speak. The page shows each step as it finishes.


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


@app.post("/api/reply")
def reply(body: ReplyRequest) -> dict[str, str]:
    messages = [message.model_dump() for message in body.messages]
    return {"text": sarvam.reply(messages, body.language)}


@app.post("/api/speak")
def speak(body: SpeakRequest) -> dict[str, str]:
    if body.voice not in sarvam.LANGUAGES[body.language]["voices"]:
        raise HTTPException(422, "Unknown voice for this language.")
    return {"audio": sarvam.speak(body.text, body.language, body.voice)}


# Keep this last: it handles every path not matched above.
app.mount("/", StaticFiles(directory=ROOT / "static", html=True), name="static")
