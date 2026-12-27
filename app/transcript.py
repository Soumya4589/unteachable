"""Saves test rounds as text files, so we can read them later and judge Chintu.

Off unless .env has SAVE_TRANSCRIPTS=on. Keep it off on the live link, so that we never
store what strangers say.
"""

import os
from pathlib import Path

FOLDER = Path(__file__).resolve().parent.parent / "transcripts"
MAX_BYTES = 1024 * 1024  # Far more than one round needs.


def is_on() -> bool:
    return os.getenv("SAVE_TRANSCRIPTS", "").lower() == "on"


def add(name: str, text: str) -> None:
    """Add text to the end of one round's file. Each step is saved as it happens,
    so closing the page halfway loses nothing."""
    FOLDER.mkdir(exist_ok=True)
    path = FOLDER / f"{name}.md"
    if path.exists() and path.stat().st_size > MAX_BYTES:
        return
    with path.open("a", encoding="utf-8") as file:
        file.write(text + "\n\n")
