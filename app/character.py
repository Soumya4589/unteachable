"""One turn with the character: what they say, how they feel and what they note down.

The personality lives in the prompts folder, so it can be changed without touching the code.
"""

import json
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

import httpx
from sarvamai.core.api_error import ApiError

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


def check(prompt: str, text: str, texts: list[str], verdicts: list[str] | None = None) -> dict:
    """Ask a small question about one text. A failed check gives {}, so it never costs him his reply."""
    fields: dict = dict.fromkeys(texts, TEXT)
    if verdicts:
        fields["verdict"] = {"type": "string", "enum": verdicts}
    try:
        return ask(prompt, [{"role": "user", "content": text}], fields, temperature=0)
    except (ApiError, httpx.TransportError, ValueError) as error:
        log.warning("Skipped a check: %r", error)
        return {}


def taken_back(topic: str, lines: list[str], before: str, message: dict) -> list[str]:
    """Return only the lines the teacher really took back.

    When the teacher says no to a silly question, the note-taker often crosses out good notes too.
    So first find what the teacher denied, then compare that with each line.
    """
    prompt = fill("denied.md", {"topic": topic, "before": before})
    denied = check(prompt, message["content"], ["english", "denied"]).get("denied", "nothing")
    if denied.strip(" .").lower() in ("", "nothing"):
        return []
    same = fill("same.md", {})
    return [
        line
        for line in lines
        if check(same, f"1. {line}. 2. {denied}", [], ["same", "different"]).get("verdict") == "same"
    ]


def only_topic(line: str, topic: str) -> bool:
    """Tell if a note just repeats the topic, which the screen already shows at the top."""
    words = set(re.findall(r"\w+", line.lower())) - {"today", "s", "the", "topic", "is", "about"}
    return words <= set(re.findall(r"\w+", topic.lower()))


def update_notes(topic: str, numbered: str, notes: list[str], messages: list[dict]) -> dict:
    """Return the note lines to add and the numbers of the lines to cross out."""
    # The student's last question gives a plain "yes" its meaning.
    before = messages[-2]["content"] if len(messages) > 1 else "(nothing yet)"
    fields = {"remove": TEXT, "note1": TEXT, "note2": TEXT, "note3": TEXT}
    prompt = fill("notes.md", {"topic": topic, "notes": numbered, "before": before})
    answer = ask(prompt, messages[-1:], fields, temperature=0)
    lines = [answer[name].strip() for name in ("note1", "note2", "note3")]
    numbers = {int(n) for n in re.findall(r"\d+", answer["remove"])}
    doubtful = [notes[n - 1] for n in sorted(numbers) if 1 <= n <= len(notes)]
    wrong = taken_back(topic, doubtful, before, messages[-1]) if doubtful else []
    return {
        "remove": [n for n, note in enumerate(notes, 1) if note in wrong],
        "add": [
            line
            for line in dict.fromkeys(lines)
            if line and line not in notes and not only_topic(line, topic)
        ],
    }


def goes_back(topic: str, numbered: str, messages: list[dict], say: str) -> str:
    """Return the question if the reply asks about something settled, or "" if the reply is fine."""
    earlier = [message["content"] for message in messages if message["role"] == "assistant"]
    prompt = fill(
        "repeat.md",
        {
            "topic": topic,
            "notes": numbered,
            "heard": messages[-1]["content"],
            "earlier": "\n".join(earlier) or "(nothing yet)",
        },
    )
    verdicts = ["fine", "answered", "asked before", "not related"]
    result = check(prompt, say, ["asks", "answer"], verdicts)
    verdict = result.get("verdict", "fine")
    # It sometimes says "answered" without finding an answer. Then the question is a new one.
    no_answer = result.get("answer", "").strip(" .").lower() in ("", "none")
    if verdict == "fine" or (verdict == "answered" and no_answer):
        return ""
    return result["asks"]


def turn(
    topic: str, scene: str, depth: str, language: str, notes: list[str], messages: list[dict]
) -> dict:
    """Reply and update the notes at the same time, so the notes add no waiting."""
    config = settings()
    numbered = "\n".join(f"{i}. {note}" for i, note in enumerate(notes, 1)) or "(empty)"
    changes = pool.submit(update_notes, topic, numbered, notes, messages)

    # He picks his question ("new") before he speaks, so he checks it against his notes.
    fields = {"new": TEXT, "mood": {"type": "string", "enum": config["moods"]}, "say": TEXT}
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
    # Prompt rules alone did not stop him asking again, so check the reply and let him try once more.
    settled = goes_back(topic, numbered, messages, answer["say"])
    if settled:
        log.info("He went back to something settled (%s). Trying another reply.", settled)
        prompt += f"\n\nYou were about to ask this, but it is already settled: {settled}. "
        prompt += "Leave it out completely. Ask about something else, or ask nothing."
        answer = ask(prompt, messages, fields, temperature=0.8)
    return {
        **changes.result(),
        "mood": answer["mood"],
        "say": answer["say"],
        "show": answer.get("show") or answer["say"],
        "english": answer.get("english", ""),
    }
