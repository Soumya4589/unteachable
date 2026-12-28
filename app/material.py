"""Study material: a photo or PDF that the player adds, read by Sarvam Document AI.

The exam is written from it, and the player can look at it while teaching. The student never sees
it, so what the student knows still comes only from the player.
"""

import re

from app import sarvam
from app.character import check, fill

KINDS = {"application/pdf": ".pdf", "image/jpeg": ".jpg", "image/png": ".png"}
MAX_CHARACTERS = 8000  # About four textbook pages. More would crowd the exam prompt.


class Unreadable(Exception):
    """The material can't be used. The message is shown to the player."""


def clean(blocks: list[str]) -> str:
    """Join the blocks into plain text that is easy to read on a phone."""
    lines = []
    for block in blocks:
        text = re.sub(r"</(td|th)>\s*<(td|th)[^>]*>", " | ", block)  # Tables arrive as HTML.
        text = re.sub(r"</tr>|<br\s*/?>", "\n", text)
        text = re.sub(r"<[^>]+>|!\[[^\]]*\]\([^)]*\)|\*\*|^#+ ", "", text, flags=re.MULTILINE)
        if text.strip():
            lines.append(text.strip())
    return "\n\n".join(lines)


def result(job: str) -> dict:
    """Return the text and its topic once the job is finished, or {"ready": False} until then."""
    status = sarvam.reading_status(job)
    if status in ("failed", "rejected"):
        raise Unreadable("That file could not be read. Try a clearer photo or a shorter PDF.")
    if status not in ("completed", "partially_completed"):
        return {"ready": False}
    text = clean(sarvam.read_blocks(job))
    if len(text) < 40:
        raise Unreadable("There is not enough text in that file.")
    short = text[:MAX_CHARACTERS]
    topic = check(fill("material.md", {}), short, ["topic"]).get("topic", "").strip(" .")
    return {
        "ready": True,
        "text": short,
        "cut": len(text) > MAX_CHARACTERS,
        "topic": "" if topic.lower() == "none" else topic[:120],
    }
