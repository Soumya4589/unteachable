"""Save a short sample of every voice, so that hearing one on the first screen costs no credits.

Run this after adding a voice or a language. It makes only the samples that are missing:

    .venv/bin/python -m app.samples

To make one again, delete its file first.
"""

import base64
from pathlib import Path

from dotenv import load_dotenv

from app import languages, sarvam

ROOT = Path(__file__).resolve().parent.parent
FOLDER = ROOT / "static" / "samples"


def path(language: str, voice: str) -> Path:
    """The page builds the same name in static/voices.js."""
    return FOLDER / f"{language}-{voice}.mp3"


def line(language: str) -> str:
    """The student's hello, without "teacher" or "Pal", so that it fits both worlds."""
    return languages.get(language)["hello"]["say"].replace(" {you}", "")


def make_missing() -> None:
    FOLDER.mkdir(exist_ok=True)
    for language in languages.all_languages():
        for voice in languages.voices(language):
            file = path(language, voice)
            if not file.exists():
                audio = sarvam.speak(line(language), language, voice, codec="mp3")
                file.write_bytes(base64.b64decode(audio))
                print("Saved", file.name)


if __name__ == "__main__":
    load_dotenv(ROOT / ".env")
    make_missing()
