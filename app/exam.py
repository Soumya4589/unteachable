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

import httpx
from sarvamai.core.api_error import ApiError

from app import sarvam
from app.character import PROMPTS, TEXT, ask, fill, settings

log = logging.getLogger("uvicorn.error")

QUESTIONS = 5
DRAFTS = 8  # Questions written before the five easiest are kept.

# How sure Prism must be. Tested on 46 answers marked by hand: it gave 1 too many marks once.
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
                "false": "The question asks for something else, such as a reason or a place",
            },
        }
        for n in numbers
    }
    sure = sarvam.decide({"topic": topic}, checks)
    ranked = sorted(
        numbers, key=lambda n: sure[f"basic{n}"].noul * sure[f"fits{n}"].noul, reverse=True
    )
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


def find_lines(question: str, notes: list[str]) -> list[str]:
    """Return the notebook lines that say something about the question. Often there are none."""
    if not notes:
        return []
    about = {
        str(n): {
            "type": "noul",
            "instructions": {"question": question, "line": note},
            "criteria": {
                "true": "The line answers the question, even if the answer is vague or wrong",
                "false": "The line is about something else and does not answer the question",
            },
        }
        for n, note in enumerate(notes)
    }
    answers = sarvam.decide({"notebook": notes}, about)
    ranked = sorted(range(len(notes)), key=lambda n: answers[str(n)].noul, reverse=True)
    best = [n for n in ranked if answers[str(n)].noul >= 0.4][:2]
    return [notes[n] for n in sorted(best)]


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
        "notebook": ". ".join(lines) or "(nothing)",
        "student_said": said,
    }
    return sarvam.decide(state, {"slip": slip})["slip"].noul >= 0.4


def answer(
    topic: str,
    scene: str,
    language: str,
    question: str,
    key: str,
    notes: list[str],
    earlier: list[str],
) -> dict:
    """Return Chintu's answer to one question, and the lines he took it from.

    "earlier" is what he said to the other questions, so he doesn't repeat a joke.
    """
    lines = find_lines(question, notes)
    config = settings()
    if lines:
        knowledge = (
            "ALL YOU KNOW ABOUT THIS QUESTION (from your notebook)\n"
            + "\n".join(lines)
            + "\n\nSay exactly this in your own silly way, even if it sounds wrong or incomplete. "
            "Keep its meaning and its verb. Never correct it and never add another fact. If it "
            "doesn't really answer the question, say it anyway and sound unsure. Be funny by "
            "taking its words literally."
        )
    else:
        knowledge = (
            "NOTHING. Your notebook has nothing about this question, and you have no idea.\n"
            "Say that teacher never told you, then make one silly guess that is clearly wrong, "
            "by taking the words of the question too literally. If you happen to know the real answer, "
            "or part of it, keep it out completely. Never say that your notebook says something."
        )
    fields = {"mood": {"type": "string", "enum": config["moods"]}, "say": TEXT}
    if language == "tanglish":
        fields["show"] = TEXT
    if language != "english":
        fields["english"] = TEXT
    examiner = wording()["examiners"][scene]
    prompt = fill(
        "exam_answer.md",
        {
            "topic": topic,
            "scene": config["scenes"][scene],
            "examiner": examiner["name"],
            "address": examiner["address"],
            "knowledge": knowledge,
            "earlier": "\n".join(earlier) or "(nothing yet)",
            "style": sarvam.LANGUAGES[language]["style"],
            "fields": wording()["fields"][language],
        },
    )
    reply = ask(prompt, [{"role": "user", "content": question}], fields, temperature=0.8)
    if knows_too_much(question, key, lines, reply.get("english") or reply["say"]):
        log.info("He said something he was never taught. Using a safe line instead.")
        safe = wording()["only_this" if lines else "never_told"][language]
        reply = {name: text.replace("{lines}", ". ".join(lines)) for name, text in safe.items()}
        reply["mood"] = "confused" if lines else "panic"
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
    """
    questions = {}
    for n, item in enumerate(answers):
        for name in ("part", "full") if item["lines"] else ():
            check = wording()["marking"][name]
            questions[f"{name}{n}"] = {
                "type": "noul",
                "instructions": {
                    "task": check["task"],
                    "question": item["question"],
                    "answer_key": item["key"],
                    "student_answer": ". ".join(item["lines"]),
                },
                "criteria": {"true": check["true"], "false": check["false"]},
            }
    if not questions:
        return [0] * len(answers)
    decided = sarvam.decide({"exam": "A beginner's oral exam"}, questions)
    marks = []
    for n, item in enumerate(answers):
        if not item["lines"] or decided[f"part{n}"].noul < SOME:
            marks.append(0)
        else:
            marks.append(2 if decided[f"full{n}"].noul >= ALL else 1)
    return marks


def plain_reason(item: dict) -> str:
    """A reason that is always true, for when the written one is missing or wrong."""
    if not item["lines"]:
        return f"His notebook had nothing about this. The point was: {item['key']}"
    return f"He only wrote: {'. '.join(item['lines'])}. The point was: {item['key']}"


def true_reasons(answers: list[dict], reasons: dict[int, str], heard: list[str]) -> set[int]:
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
                "notebook": ". ".join(answers[n]["lines"]) or "(nothing)",
                "feedback": reason,
            },
            "criteria": {
                "true": "It is about this question, and what it says about the teaching is right",
                "false": "It says something was never said although the teacher or the notebook "
                "has it, or it is about another question, or it is unclear",
            },
        }
        for n, reason in reasons.items()
    }
    decided = sarvam.decide({"teacher_said": heard}, checks)
    return {n for n in reasons if decided[str(n)].noul >= 0.5}


def give_reasons(topic: str, answers: list[dict], marks: list[int], heard: list[str]) -> list[str]:
    """Return one line for each answer, saying why it got its marks."""
    lost = [n for n, mark in enumerate(marks) if mark < 2]
    written: dict = {}
    if lost:
        # Number them 1, 2, 3 with no gaps, and make the model repeat each question before its
        # reason. Without both, it sometimes wrote a reason under the wrong question.
        parts = [
            f"{i}. Question: {answers[n]['question']}\nAnswer key: {answers[n]['key']}\n"
            f"His notebook: {'. '.join(answers[n]['lines']) or '(nothing)'}"
            for i, n in enumerate(lost, 1)
        ]
        prompt = fill("exam_reasons.md", {"topic": topic, "heard": "\n".join(heard)})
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
        good = true_reasons(answers, reasons, heard)
    except (ApiError, httpx.TransportError) as error:
        log.warning("Could not check the reasons: %r", error)
        good = set()
    return [
        "You taught this clearly."
        if marks[n] == 2
        else reasons[n]
        if n in good
        else plain_reason(item)
        for n, item in enumerate(answers)
    ]


def mark(topic: str, answers: list[dict], heard: list[str]) -> dict:
    """Return the marks and the reason for each question. The page adds them up."""
    marks = give_marks(answers)
    reasons = give_reasons(topic, answers, marks, heard)
    return {
        "marks": [{"marks": m, "reason": r} for m, r in zip(marks, reasons, strict=True)],
    }
