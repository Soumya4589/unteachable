"""The exam: five questions, Chintu's answers from his notebook, and the marks.

Who does what:
1. Sarvam 105B writes the questions and the answer key when the lesson starts, and Prism
   keeps the most basic five.
2. Sarvam Prism finds the notebook line for each question. Chintu sees only that line,
   so what he was never taught, he can't know.
3. Sarvam Prism decides if the point is there, partly or fully. That gives 0, 1 or 2 marks.
4. Sarvam 105B writes why marks were lost, and Prism checks that it's true.
"""

import json
import logging
import re
from functools import lru_cache
from itertools import product

import httpx
from sarvamai.core.api_error import ApiError

from app import sarvam
from app.character import PROMPTS, TEXT, ask, fill, persona, put, settings

log = logging.getLogger("uvicorn.error")

QUESTIONS = 5
DRAFTS = 8  # Questions written before the five easiest are kept.
LINES = 4  # The most notebook lines used for one answer. With 2, things he was taught were missed.

# How sure Prism must be. Tested on answers marked by hand, and set to be kind, not strict.
SOME = 0.35  # Some of the point is there, so at least 1 mark.
ALL = 0.75  # All of it is there, so 2 marks.


@lru_cache
def wording() -> dict:
    """Return the examiners, what each mark means, and the answer fields."""
    return json.loads((PROMPTS / "exam.json").read_text(encoding="utf-8"))


def write_paper(topic: str, depth: str, language: str) -> list[dict]:
    """Return the five questions and their answer key.

    This runs before any teaching, so the key can't drift to suit what was said.
    The model writes eight, and Prism keeps the best five: points that a short lesson is likely
    to cover, with a question that the point really answers.
    """
    numbers = range(1, DRAFTS + 1)
    # Each key comes before its question, so every question asks about a basic point.
    fields = {}
    for n in numbers:
        fields |= {f"key{n}": TEXT, f"question{n}": TEXT}
    prompt = fill("exam_paper.md", {"topic": topic, "depth": settings()["depths"][depth]})
    start = [{"role": "user", "content": "Write the exam."}]
    draft = ask(prompt, start, fields, temperature=0.3)

    checks = {
        f"basic{n}": {
            "type": "noul",
            "instructions": {
                "task": "Would nearly every teacher say this in a three-minute first lesson?",
                "point": draft[f"key{n}"],
            },
            "criteria": {
                "true": "It is one of the main points that explain the topic to a beginner",
                "false": "It is a detail, a side fact or an advanced point that many would skip",
            },
        }
        for n in numbers
    } | {
        f"fits{n}": {
            "type": "noul",
            "instructions": {
                "task": "Is this the natural and complete answer to the question?",
                "question": draft[f"question{n}"],
                "answer": draft[f"key{n}"],
            },
            "criteria": {
                "true": "Someone who knows the topic would answer the question with this",
                "false": "The question asks for something else, such as a reason or a place, or the "
                "answer only repeats the question",
            },
        }
        for n in numbers
    }
    sure = sarvam.decide({"topic": topic}, checks)

    def score(n: int) -> float:
        # "How does it help?" means nothing on its own, so such a question goes last.
        vague = re.search(r"\b(it|its|this|that|they|them)\b", draft[f"question{n}"].lower())
        return 0 if vague else sure[f"basic{n}"].noul * sure[f"fits{n}"].noul

    ranked = sorted(numbers, key=score, reverse=True)
    paper = [
        {"question": draft[f"question{n}"], "key": draft[f"key{n}"]}
        for n in sorted(ranked[:QUESTIONS])
    ]

    spoken = [item["question"] for item in paper]
    if language == "tamil":
        listed = "\n".join(f"{i}. {question}" for i, question in enumerate(spoken, 1))
        fields = {f"tamil{i}": TEXT for i in range(1, QUESTIONS + 1)}
        message = [{"role": "user", "content": listed}]
        tamil = ask(fill("exam_tamil.md", {}), message, fields, temperature=0)
        spoken = [re.sub(r"^\d+\.\s*", "", tamil[name]) for name in fields]
    return [{**item, "spoken": words} for item, words in zip(paper, spoken, strict=True)]


def join(lines: list[str]) -> str:
    """Put notebook lines in one text, with a single full stop between them."""
    return ". ".join(line.rstrip(" .") for line in lines)


def find_lines(question: str, key: str, notes: list[str]) -> list[str]:
    """Return the notebook lines about the question, the best one first. Often there are none."""
    if not notes:
        return []
    about = {
        f"answers{n}": {
            "type": "noul",
            "instructions": {"question": question, "line": note},
            "criteria": {
                "true": "The line answers the question, even if the answer is vague or wrong",
                "false": "The line is about something else and does not answer the question",
            },
        }
        for n, note in enumerate(notes)
    } | {
        # The key helps to find the right line in a long notebook. He never sees the key itself.
        f"says{n}": {
            "type": "noul",
            "instructions": {"line": note, "point": key},
            "criteria": {
                "true": "The line says the same as the point, in any words",
                "false": "The line says something else",
            },
        }
        for n, note in enumerate(notes)
    }
    sure = sarvam.decide({"notebook": notes}, about)
    score = [
        sure[f"answers{n}"].noul + sure[f"says{n}"].noul
        for n in range(len(notes))
    ]
    ranked = sorted(range(len(notes)), key=lambda n: score[n], reverse=True)
    return [
        notes[n]
        for n in ranked
        if max(sure[f"answers{n}"].noul, sure[f"says{n}"].noul) >= 0.4
    ][:LINES]


def knows_too_much(question: str, key: str, lines: list[str], said: str) -> bool:
    """Tell if he said some of the real answer that isn't in his notebook.

    The model knows the topic, so the answer can slip out. He would then sound right and get 0.
    """
    slip = {
        "type": "noul",
        "instructions": "Did the student say part of the answer key that his notebook lacks?",
        "criteria": {
            "true": "He says some of the answer key, even as a joke or a question, and his "
            "notebook doesn't say that",
            "false": "What he says is in his notebook, or is a silly wrong guess, or he only says "
            "that he doesn't know",
        },
    }
    state = {
        "question": question,
        "answer_key": key,
        "notebook": join(lines) or "(nothing)",
        "student_said": said,
    }
    return sarvam.decide(state, {"slip": slip})["slip"].noul >= 0.4


def answer(
    topic: str,
    scene: str,
    language: str,
    student: str,
    question: str,
    key: str,
    notes: list[str],
    earlier: list[str],
) -> dict:
    """Return Chintu's answer to one question, and the lines he took it from.

    "earlier" is what he said to the other questions, so he doesn't repeat a joke.
    """
    lines = find_lines(question, key, notes)
    config = settings()
    if lines:
        knowledge = (
            "ALL YOU KNOW ABOUT THIS QUESTION (from your notebook)\n"
            + "\n".join(lines)
            + "\n\nThe first line matters most. Say one or two of these lines in your own way, even if "
            "it sounds wrong or incomplete. "
            "Keep its meaning and its verb. Never correct it and never add another fact. If it "
            "doesn't really answer the question, say it anyway and sound unsure."
        )
    else:
        knowledge = (
            "NOTHING. Your notebook has nothing about this question, and you have no idea.\n"
            "Say that {address} never told you, then make one silly guess that is clearly wrong, "
            "by taking the words of the question too literally. If you happen to know the real answer, "
            "or part of it, keep it out completely. Never say that your notebook says something."
        )
    fields = {"mood": {"type": "string", "enum": config["moods"]}, "say": TEXT}
    if language == "tanglish":
        fields["show"] = TEXT
    if language != "english":
        fields["english"] = TEXT
    examiner = wording()["examiners"][scene]
    words = persona(scene, student, language)
    prompt = fill(
        "exam_answer.md",
        words
        | {
            "topic": topic,
            "examiner": examiner["name"],
            "sir": examiner["address"],
            "knowledge": put(knowledge, words),
            "earlier": "\n".join(earlier) or "(nothing yet)",
            "style": sarvam.LANGUAGES[language]["style"],
            "fields": wording()["fields"][language],
        },
    )
    message = [{"role": "user", "content": question}]
    reply = ask(prompt, message, fields, temperature=0.8)
    if knows_too_much(question, key, lines, reply.get("english") or reply["say"]):
        prompt += "\n\nYour last try used something that you were never taught. Stay closer to the "
        prompt += "words above, and add nothing."
        reply = ask(prompt, message, fields, temperature=0.4)
    if knows_too_much(question, key, lines, reply.get("english") or reply["say"]):
        log.info("He said something he was never taught. Using a safe line instead.")
        safe = wording()["only_this" if lines else "never_told"][language]
        words["lines"] = join(lines[:2])
        reply = {name: put(text, words) for name, text in safe.items()}
        reply["mood"] = "confused" if lines else "panic"
    elif reply["mood"] == "confused" and lines:
        # He often looked confused while saying the right thing.
        if give_marks([{"question": question, "key": key, "lines": lines}]) == [2]:
            reply["mood"] = "happy"
    return {
        "mood": reply["mood"],
        "say": reply["say"],
        "show": reply.get("show") or reply["say"],
        "english": reply.get("english", ""),
        "lines": lines,
    }


def give_marks(answers: list[dict]) -> list[int]:
    """Let Prism mark every answer in one request. A lucky guess with no notebook line gets 0.

    Asking for 0, 1 or 2 directly gave a free mark to lines that were true but off the point.
    Two yes/no questions work better: is any of the point there, and is all of it there?
    They are asked for all the lines together and for each line alone, and the best result counts,
    because one good line could get lost among others.
    """
    questions = {}
    for n, item in enumerate(answers):
        texts = [join(item["lines"]), *item["lines"]] if item["lines"] else []
        for (i, text), name in product(enumerate(texts), ("part", "full")):
            check = wording()["marking"][name]
            questions[f"{name}{n}_{i}"] = {
                "type": "noul",
                "instructions": {
                    "task": check["task"],
                    "question": item["question"],
                    "answer_key": item["key"],
                    "student_answer": text,
                },
                "criteria": {"true": check["true"], "false": check["false"]},
            }
    if not questions:
        return [0] * len(answers)
    decided = sarvam.decide({"exam": "A beginner's oral exam"}, questions)
    marks = []
    for n, item in enumerate(answers):
        if not item["lines"]:
            marks.append(0)
            continue
        tries = range(len(item["lines"]) + 1)
        part, full = (
            max(decided[f"{name}{n}_{i}"].noul for i in tries) for name in ("part", "full")
        )
        marks.append(0 if part < SOME else 2 if full >= ALL else 1)
    return marks


def plain_reason(item: dict, who: dict[str, str]) -> str:
    """A reason that is always true, for when the written one is missing or wrong."""
    if not item["lines"]:
        return f"{who['name']}’s notebook had nothing about this."
    return f"{who['name']} only wrote: {join(item['lines'][:2])}."


def true_reasons(
    answers: list[dict], reasons: dict[int, str], heard: list[str], notes: list[str]
) -> set[int]:
    """Return the numbers of the reasons that Prism finds true and about the right question."""
    if not reasons:
        return set()
    checks = {
        str(n): {
            "type": "noul",
            "instructions": {
                "task": "Is this feedback to the teacher true, and does it name what was missing?",
                "question": answers[n]["question"],
                "answer_key": answers[n]["key"],
                "notebook": join(answers[n]["lines"]) or "(nothing)",
                "feedback": reason,
            },
            "criteria": {
                "true": "It is about this question, and what it says about the teaching is right",
                "false": "It says something was never said although the teacher or the notebook "
                "has it, or it is about another question, or it is unclear",
            },
        }
        for n, reason in reasons.items()
    } | {
        f"taught{n}": {
            "type": "noul",
            "instructions": {
                "task": "Did the teacher already say the thing that this feedback calls missing?",
                "feedback": reason,
            },
            "criteria": {
                "true": "The teacher or the notebook says it, in any words or language",
                "false": "Nobody said it, or it was said vaguely or wrongly",
            },
        }
        for n, reason in reasons.items()
    }
    decided = sarvam.decide({"teacher_said": heard, "notebook": notes}, checks)
    return {
        n for n in reasons if decided[str(n)].noul >= 0.5 and decided[f"taught{n}"].noul < 0.6
    }


def give_reasons(
    topic: str,
    who: dict[str, str],
    answers: list[dict],
    marks: list[int],
    heard: list[str],
    notes: list[str],
) -> list[str]:
    """Return one line for each answer, saying why it got its marks."""
    lost = [n for n, mark in enumerate(marks) if mark < 2]
    written: dict = {}
    if lost:
        # Number them 1, 2, 3 with no gaps, and make the model repeat each question before its
        # reason. Without both, it sometimes wrote a reason under the wrong question.
        parts = [
            f"{i}. Question: {answers[n]['question']}\nAnswer key: {answers[n]['key']}\n"
            f"The notebook: {join(answers[n]['lines']) or '(nothing)'}"
            for i, n in enumerate(lost, 1)
        ]
        prompt = fill("exam_reasons.md", who | {"topic": topic, "heard": "\n".join(heard)})
        fields = {}
        for i in range(1, len(lost) + 1):
            fields |= {f"question{i}": TEXT, f"reason{i}": TEXT}
        message = [{"role": "user", "content": "\n\n".join(parts)}]
        try:
            written = ask(prompt, message, fields, temperature=0.2)
        except (ApiError, httpx.TransportError, ValueError) as error:
            # The marks are what matter, so a failed reason must not lose them.
            log.warning("Could not write the reasons: %r", error)

    reasons = {}
    for i, n in enumerate(lost, 1):
        reason = written.get(f"reason{i}", "").strip()
        said = " ".join([*heard, *answers[n]["lines"]]).lower()
        quotes = re.findall(r'["“](.+?)["”]', reason)
        if reason and all(quote.lower().strip(" .,") in said for quote in quotes):
            reasons[n] = reason
    try:
        good = true_reasons(answers, reasons, heard, notes)
    except (ApiError, httpx.TransportError) as error:
        log.warning("Could not check the reasons: %r", error)
        good = set()
    return [
        "You taught this clearly."
        if marks[n] == 2
        else reasons[n]
        if n in good
        else plain_reason(item, who)
        for n, item in enumerate(answers)
    ]


def mark(
    topic: str, student: str, answers: list[dict], heard: list[str], notes: list[str]
) -> dict:
    """Return the marks and the reason for each question. The page adds them up."""
    marks = give_marks(answers)
    reasons = give_reasons(
        topic, settings()["students"][student], answers, marks, heard, notes
    )
    return {
        "marks": [{"marks": m, "reason": r} for m, r in zip(marks, reasons, strict=True)],
    }
