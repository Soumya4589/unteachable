"""One turn with the character: what they say, how they feel and what they note down.

The personality lives in the prompts folder, so it can be changed without touching the code.
"""

import json
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

from app import sarvam

PROMPTS = Path(__file__).resolve().parent / "prompts"
log = logging.getLogger("uvicorn.error")
pool = ThreadPoolExecutor(max_workers=8)

TEXT = {"type": "string"}


@lru_cache
def settings() -> dict:
    """Return the scenes, depths and moods."""
    return json.loads((PROMPTS / "character.json").read_text(encoding="utf-8"))


def fill(filename: str, values: dict[str, str]) -> str:
    """Read a prompt file and put the values into its {placeholders}."""
    prompt = (PROMPTS / filename).read_text(encoding="utf-8")
    return re.sub(r"\{(\w+)\}", lambda match: values.get(match[1], match[0]), prompt)


def ask(prompt: str, messages: list[dict], fields: dict, temperature: float) -> dict:
    """Get an answer with exactly these fields, trying again if it is not valid JSON.

    Keep every field plain text. With lists, the model sometimes wrote blank lines until cut off.
    """
    response_format = {
        "type": "json_schema",
        "json_schema": {
            "name": "answer",
            "strict": True,
            "schema": {
                "type": "object",
                "properties": fields,
                "required": list(fields),
                "additionalProperties": False,
            },
        },
    }
    try:
        return json.loads(sarvam.chat(prompt, messages, response_format, temperature))
    except ValueError:
        log.warning("The answer was not valid JSON. Trying once more.")
        return json.loads(sarvam.chat(prompt, messages, response_format, temperature))


def update_notes(topic: str, numbered: str, notes: list[str], message: dict) -> dict:
    fields = {"remove": TEXT, "note1": TEXT, "note2": TEXT, "note3": TEXT}
    prompt = fill("notes.md", {"topic": topic, "notes": numbered})
    answer = ask(prompt, [message], fields, temperature=0)
    lines = [answer[name].strip() for name in ("note1", "note2", "note3")]
    numbers = {int(n) for n in re.findall(r"\d+", answer["remove"])}
    return {
        "remove": sorted(n for n in numbers if 1 <= n <= len(notes)),
        "add": [line for line in dict.fromkeys(lines) if line and line not in notes],
    }


def turn(
    topic: str, scene: str, depth: str, language: str, notes: list[str], messages: list[dict]
) -> dict:
    """Reply and update the notes at the same time, so the notes add no waiting."""
    config = settings()
    numbered = "\n".join(f"{i}. {note}" for i, note in enumerate(notes, 1)) or "(empty)"
    changes = pool.submit(update_notes, topic, numbered, notes, messages[-1])

    fields = {"mood": {"type": "string", "enum": config["moods"]}, "say": TEXT}
    if language == "tanglish":
        fields["show"] = TEXT  # The same words in English letters.
    if language != "english":
        fields["english"] = TEXT
    prompt = fill(
        "character.md",
        {
            "topic": topic,
            "scene": config["scenes"][scene],
            "depth": config["depths"][depth],
            "style": sarvam.LANGUAGES[language]["style"],
            "fields": config["fields"][language],
            "notes": numbered,
        },
    )
    answer = ask(prompt, messages, fields, temperature=0.8)
    return {
        **changes.result(),
        "mood": answer["mood"],
        "say": answer["say"],
        "show": answer.get("show") or answer["say"],
        "english": answer.get("english", ""),
    }
