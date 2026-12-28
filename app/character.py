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

from app import languages, sarvam

PROMPTS = Path(__file__).resolve().parent / "prompts"
log = logging.getLogger("uvicorn.error")
pool = ThreadPoolExecutor(max_workers=8)

TEXT = {"type": "string"}
USEFUL = 0.5  # How sure Prism must be that a reply is a serious one about the topic.
FOLLOWS = 0.1  # How sure Prism must be that a question follows from the lesson.
CONTRADICTED = 0.8  # How sure Prism must be before a note is crossed out.
ENOUGH = 6  # With fewer facts than this, he asks only simple questions and no "what if".
NOTES = 6  # The most he writes down from one message. With 3, taught facts got lost.


@lru_cache
def settings() -> dict:
    """Return the students, scenes, depths and moods."""
    return json.loads((PROMPTS / "character.json").read_text(encoding="utf-8"))


def put(text: str, values: dict[str, str]) -> str:
    """Put the values into the {placeholders} of a text."""
    return re.sub(r"\{(\w+)\}", lambda match: values.get(match[1], match[0]), text)


def fill(filename: str, values: dict[str, str]) -> str:
    """Read a prompt file and put the values into its {placeholders}."""
    return put((PROMPTS / filename).read_text(encoding="utf-8"), values)


def persona(scene: str, student: str, language: str) -> dict[str, str]:
    """Return who the student is and what they call the player.

    To add a student, add their name and pronouns to "students" in character.json.
    """
    config = settings()
    world = config["scenes"][scene]
    return config["students"][student] | {
        "who": world["who"],
        "address": languages.get(language)["address"][scene],
        "address_english": world["address"],  # For the translation under the student's words.
    }


def ready(scene: str, student: str, language: str) -> dict:
    """Return a safe last line, for when he asks a question although the lesson is over."""
    words = persona(scene, student, language)
    line = {name: put(text, words) for name, text in languages.get(language)["ready"].items()}
    return {"mood": "happy", **line}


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


def contradicted(notes: list[str], message: str, before: str = "(nothing yet)") -> list[str]:
    """Return the notes that the teacher has just corrected, such as after "sorry, I said it wrongly".

    The note-taker often misses these, and then the notebook says two opposite things.
    """
    if not notes:
        return []
    checks = {
        str(n): {
            "type": "noul",
            "instructions": {
                "task": "Does the teacher's message contradict or take back this note?",
                "note": note,
            },
            "criteria": {
                "true": "The message says the opposite of the note, or corrects it",
                "false": "The note still stands, the message is about something else, or it says what "
                "would happen in a special case, such as a fault, an illness or a 'what if'",
            },
        }
        for n, note in enumerate(notes)
    }
    try:
        sure = sarvam.decide({"notebook": notes, "student_had_asked": before, "teacher_now_says": message}, checks)
    except (ApiError, httpx.TransportError) as error:
        log.warning("Skipped a check: %r", error)
        return []
    return [note for n, note in enumerate(notes) if sure[str(n)].noul >= CONTRADICTED]


def new_topic(topic: str, message: dict) -> str:
    """Return the subject the teacher is really teaching if it isn't the topic, or "" if it fits.

    Without this, an old topic left in the box gave an exam about the wrong subject.
    """
    other = {
        "type": "noul",
        "instructions": {
            "task": "Is the teacher teaching a different subject from the lesson's topic?",
            "topic": topic,
        },
        "criteria": {
            "true": "The message names or explains another subject that has nothing to do with "
            "the topic",
            "false": "The message fits the topic, is a part or example of it, or is only a "
            "greeting or small talk",
        },
    }
    try:
        sure = sarvam.decide({"teacher_said": message["content"]}, {"other": other})
    except (ApiError, httpx.TransportError) as error:
        log.warning("Skipped a check: %r", error)
        return ""
    if sure["other"].noul < 0.9:
        return ""
    named = check(fill("topic.md", {"topic": topic}), message["content"], ["topic"])
    name = named.get("topic", "").strip(" .")
    return "" if name.lower() in ("", "none") else name[:120]


def update_notes(topic: str, numbered: str, notes: list[str], messages: list[dict]) -> dict:
    """Return the note lines to add and the numbers of the lines to cross out."""
    # The student's last question gives a plain "yes" its meaning.
    before = messages[-2]["content"] if len(messages) > 1 else "(nothing yet)"
    names = [f"note{n}" for n in range(1, NOTES + 1)]
    fields = {"remove": TEXT} | dict.fromkeys(names, TEXT)
    prompt = fill("notes.md", {"topic": topic, "notes": numbered, "before": before})
    answer = ask(prompt, messages[-1:], fields, temperature=0)
    lines = [answer[name].strip() for name in names]
    numbers = {int(n) for n in re.findall(r"\d+", answer["remove"])}
    doubtful = [notes[n - 1] for n in sorted(numbers) if 1 <= n <= len(notes)]
    wrong = taken_back(topic, doubtful, before, messages[-1]) if doubtful else []
    wrong += contradicted(notes, messages[-1]["content"], before)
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


def signals(
    message: dict, before: str, exam: dict | None
) -> tuple[bool, list[int], list[int]]:
    """Return whether the player ended the lesson, which missed exam questions they just answered,
    and which of those they answered rightly.

    Prism takes about 0.1 seconds and understood Tanglish well here, so this runs before he replies.
    """
    missed = exam["missed"] if exam else []
    checks = {
        "done": {
            "type": "noul",
            "instructions": "Does the teacher say that the lesson is finished, or that it is time "
            "for the exam?",
            "criteria": {
                "true": "They say that's all, the topic is complete, or let's go to the exam",
                "false": "They are still explaining, asking or answering something",
            },
        }
    } | {
        str(n): {
            "type": "noul",
            "instructions": {
                "task": "Does what the teacher just said answer this exam question?",
                "question": item["question"],
            },
            "criteria": {
                "true": "It gives an answer to the question, in any words or language",
                "false": "It is about something else, or only mentions the subject",
            },
        }
        for n, item in enumerate(missed)
    } | {
        f"right{n}": {
            "type": "noul",
            "instructions": {
                "task": "Does what the teacher just said agree with this answer?",
                "question": item["question"],
                "answer": item["key"],
            },
            "criteria": {
                "true": "It carries the main idea of the answer, in any words or language",
                "false": "It says the opposite, something else, or nothing about it",
            },
        }
        for n, item in enumerate(missed)
    }
    try:
        sure = sarvam.decide(
            {"student_had_asked": before, "teacher_said": message["content"]}, checks
        )
    except (ApiError, httpx.TransportError) as error:
        log.warning("Skipped a check: %r", error)
        return False, [], []
    answered = [n for n in range(len(missed)) if sure[str(n)].noul >= 0.6]
    right = [n for n in answered if sure[f"right{n}"].noul >= 0.5]
    return sure["done"].noul >= 0.45, answered, right


def judge_question(topic: str, notes: str, heard: str, reply: str) -> dict[str, float]:
    """Ask Prism how sure it is of three things about a reply: that it stays on the topic, that it
    follows from what was taught, and that it brings in something from outside. {} if it failed."""
    checks = {
        "useful": {
            "type": "noul",
            "instructions": "Is this a sensible reply from a student who wants to understand the "
            "topic, with nothing silly in it?",
            "criteria": {
                "true": "It asks for a meaning, a reason, a step, an example, a difference or a "
                "case that would make the explanation more complete, or it sums up what was taught",
                "false": "It is a joke or a fantasy, it treats things as if they were alive, it "
                "takes a word in a silly way, or it is about the student's own things",
            },
        },
        "follows": {
            "type": "noul",
            "instructions": "Is the student's question directly about something the teacher has "
            "explained?",
            "criteria": {
                "true": "It asks about a thing or fact the teacher has said, or what happens when "
                "that very thing changes or goes wrong",
                "false": "It jumps to something the teacher hasn't mentioned",
            },
        },
        "prop": {
            "type": "noul",
            "instructions": "Does the student's reply bring in an outside object, animal or person "
            "that has nothing to do with the topic?",
            "criteria": {
                "true": "It names or compares with something unrelated, such as a food, vehicle, "
                "shop, tool, container, animal or job, which the teacher didn't mention",
                "false": "It uses only the topic's own things, actions or ordinary words, or a "
                "real example of what was taught",
            },
        },
    }
    state = {
        "topic": topic,
        "teacher_said_before": notes,
        "teacher_just_said": heard,
        "student_replied": reply,
    }
    try:
        return {name: answer.noul for name, answer in sarvam.decide(state, checks).items()}
    except (ApiError, httpx.TransportError) as error:
        log.warning("Skipped a check: %r", error)
        return {}


def find_problem(topic: str, numbered: str, messages: list[dict], answer: dict) -> str:
    """Return what is wrong with the reply, written as advice to the student, or "" if it is fine."""
    english = answer.get("english") or answer["say"]
    heard = messages[-1]["content"]
    judged = pool.submit(judge_question, topic, numbered, heard, english)
    settled = goes_back(topic, numbered, messages, answer["say"])
    sure = judged.result()
    problem = ""
    if sure.get("useful", 1) < USEFUL:
        problem += "It is silly, or doesn't help you understand the topic. Ask a serious question "
        problem += "about a gap in what the player explained. "
    if "?" in english and sure.get("follows", 1) < FOLLOWS:
        problem += "The question is about something the player never mentioned. Ask something "
        problem += "simpler, about a thing they said. "
    if sure.get("prop", 0) >= 0.4 or re.search(r"\blike (an?|the|my|when)\b", english.lower()):
        problem += "It compares with something, or brings in something from outside the topic. "
        problem += "Leave that out, and use only the topic's own things and the player's words. "
    if settled:
        problem += f"This is already settled: {settled}. Ask about something else, or ask nothing. "
    return f'You were about to say this: "{english}" {problem}' if problem else ""


def second_lesson(exam: dict) -> str:
    """Return the part of the prompt that tells him about the exam he has already sat.

    He knows the questions and what he said, but not the right answers or the reasons.
    """
    parts = [
        "THE EXAM YOU HAVE ALREADY SAT",
        f"This is a second lesson, after your exam. You got {exam['total']} out of {exam['full']}. "
        "You remember it well and you want to do better. These answers lost marks:",
    ]
    for n, item in enumerate(exam["missed"], 1):
        parts.append(
            f"{n}. You were asked: {item['question']} You said: {item['said']} "
            f"({item['marks']} out of 2{', but the player has now explained it' if item['covered'] else ''})"
        )
    parts.append("You don't know what the right answers are, only that yours were not good enough.")
    return "\n".join(parts) + "\n\n"


def link_to_exam(item: dict, words: dict, language: str, message: dict, fields: dict) -> dict:
    """Return his reply when the player has just explained a missed exam question.

    It has a prompt of its own. Inside the long lesson prompt, he mostly forgot about the exam.
    """
    values = words | {
        "question": item["question"],
        "said": item["said"],
        # Without this, he claimed that he had said nothing even when he had answered.
        "mistake": "in a few words what you had answered, which was not enough"
        if item["answered"]
        else "that you had no answer",
        "exam": languages.get(language)["exam_word"],
        "style": languages.get(language)["style"],
        "fields": put(languages.get(language)["link_fields"], words),
    }
    return ask(fill("exam_link.md", values), [message], fields, temperature=0.6)


def next_question(exam: dict) -> str:
    """Return what he should ask about when the player hasn't explained a missed question yet."""
    left = [item["question"] for item in exam["missed"] if not item["covered"]]
    if not left:
        return "Every missed exam question is now explained. Ask nothing. Say you want the resit."
    return (
        "What the player just said doesn't answer any of your missed exam questions, so don't claim "
        "that it does. React to it in a few words, then say that you still need the answer to this "
        f'exam question: "{left[0]}"'
    )


def drop_comparisons(text: str) -> str:
    """Cut "like a ..." from an English reply. That is how most stray things came in."""
    verbs = "look|looks|sound|sounds|feel|feels|taste|smell|is|are|it's|they|you|i|we|to|would"
    pattern = rf"(?<![\w'’])(?!(?:{verbs})\b)(\w+) like (?:an?|my|tiny|little|small|big)\b[^,.?!]*"
    return re.sub(pattern, r"\1", text, flags=re.IGNORECASE)


def turn(
    topic: str,
    scene: str,
    depth: str,
    language: str,
    student: str,
    notes: list[str],
    messages: list[dict],
    exam: dict | None = None,
    done: bool = False,
    check_topic: bool = False,
) -> dict:
    """Reply and update the notes at the same time, so the notes add no waiting.

    "exam" is what he remembers of the exam in a second lesson. "done" means the player already
    said that the topic is finished, so he asks nothing more. "check_topic" is for the start of a
    lesson: if the player teaches something else, that becomes the topic.
    """
    config = settings()
    changed = new_topic(topic, messages[-1]) if check_topic else ""
    topic = changed or topic
    numbered = "\n".join(f"{i}. {note}" for i, note in enumerate(notes, 1)) or "(empty)"
    changes = pool.submit(update_notes, topic, numbered, notes, messages)
    before = messages[-2]["content"] if len(messages) > 1 else "(nothing yet)"
    ended, answered, right = signals(messages[-1], before, exam)
    done = done or ended
    # Link each question to the exam only once.
    new = [n for n in answered if not exam["missed"][n]["covered"]]

    # He picks his question ("new") before he speaks, so he checks it against his notes.
    fields = {"new": TEXT, "mood": {"type": "string", "enum": config["moods"]}, "say": TEXT}
    if language == "tanglish":
        fields["show"] = TEXT  # The same words in English letters.
    if language != "english":
        fields["english"] = TEXT
    words = persona(scene, student, language) | {"topic": topic}
    world = config["scenes"][scene]
    early = len(notes) < ENOUGH
    if early and depth == "whatif":
        depth = "how"  # A "what if" needs some facts to start from.
    prompt = fill(
        "character.md",
        words
        | {
            "depth": config["depths"][depth],
            "style": languages.get(language)["style"],
            "fields": put(languages.get(language)["fields"], words),
            "words": put(world["words"], words),
            "asks": world.get("asks_early", world["asks"]) if early else world["asks"],
            "notes": numbered,
            "session": second_lesson(exam) if exam else "",
            "length": "20",
        },
    )
    if done:
        prompt += "\n\nTHE LESSON IS OVER. The topic is finished or the time is up. Ask no question at "
        prompt += 'all: "new" is "nothing". In one short happy sentence, say that you are ready for '
        prompt += "the exam. You may name one thing you learned from your notebook."
    elif exam and not new:
        prompt += "\n\nTHIS REPLY\n" + next_question(exam)
    if new and not done:
        del fields["new"]
        answer = link_to_exam(exam["missed"][new[0]], words, language, messages[-1], fields)
    else:
        answer = ask(prompt, messages, fields, temperature=0.8)
    if done:
        if "?" in answer["say"]:
            answer = ready(scene, student, language)
    elif not new:
        # Prompt rules alone did not stop silly or repeated questions, so check the reply and
        # allow another try, at most twice.
        for _ in range(2):
            if language == "english":
                answer["say"] = drop_comparisons(answer["say"])
            problem = find_problem(topic, numbered, messages, answer)
            if not problem:
                break
            log.info("Trying another reply. %s", problem)
            prompt += f"\n\n{problem}"
            answer = ask(prompt, messages, fields, temperature=0.8)
    return {
        **changes.result(),
        "mood": answer["mood"],
        "say": answer["say"],
        "show": answer.get("show") or answer["say"],
        "english": answer.get("english", ""),
        "answered": answered,
        "right": right,
        "done": done,
        "topic": changed,
    }
