"""Checks every language with the real Sarvam services. It uses a few rupees of credits.

Skipped unless you ask for it, so the normal tests stay free and fast:
    LIVE=on .venv/bin/python -m unittest tests.test_live -v

It prints what the student said, so you can paste it into a translator and judge it.
"""

import base64
import os
import re
import unittest
from difflib import SequenceMatcher

from fastapi.testclient import TestClient

from app import languages
from app.main import app
from tests.scripts import has_script, only_scripts

client = TestClient(app)
TOPIC = "How plants make food"

# "Plants use sunlight to make food. Roots take water from the soil."
TEACH = {
    "tanglish": "Plants sunlight use பண்ணி food make பண்ணும். Roots மண்ணுல இருந்து water எடுக்கும்",
    "tamil": "செடிகள் சூரிய ஒளியை வைத்து உணவு தயாரிக்கும். வேர்கள் மண்ணில் இருந்து தண்ணீர் எடுக்கும்",
    "english": "Plants use sunlight to make food. Roots take water from the soil.",
    "hindi": "Plants sunlight से अपना खाना बनाते हैं। Roots मिट्टी से पानी लेती हैं",
    "telugu": "Plants sunlight తో ఆహారం తయారు చేసుకుంటాయి. Roots మట్టి నుంచి నీళ్ళు తీసుకుంటాయి",
    "kannada": "Plants sunlight ಬಳಸಿ ಆಹಾರ ತಯಾರಿಸುತ್ತವೆ. Roots ಮಣ್ಣಿನಿಂದ ನೀರು ತಗೊಳ್ಳುತ್ತವೆ",
    "malayalam": "Plants sunlight ഉപയോഗിച്ച് ഭക്ഷണം ഉണ്ടാക്കുന്നു. Roots മണ്ണിൽ നിന്ന് വെള്ളം എടുക്കുന്നു",
}


def post(path: str, body: dict) -> dict:
    answer = client.post(path, json=body)
    if answer.status_code != 200:
        raise AssertionError(f"{path}: {answer.status_code} {answer.text}")
    return answer.json()


def alike(first: str, second: str) -> float:
    """Return how similar two texts sound on paper, from 0 to 1, ignoring spaces and marks."""
    plain = [re.sub(r"[\W_]", "", text).lower() for text in (first, second)]
    return SequenceMatcher(None, *plain).ratio()


class LiveLanguage:
    """The checks for one language. The classes below run them for each language."""

    name = ""

    def setUp(self):
        self.language = languages.get(self.name)

    def assert_written_right(self, text: str):
        self.assertTrue(has_script(text, self.language["script"]), text)
        self.assertTrue(only_scripts(text, self.language["script"], "LATIN"), text)

    def test_voices_can_be_understood(self):
        """Each voice says a line, and Sarvam's own listening must hear the same line."""
        line = TEACH[self.name]
        for voice in languages.voices(self.name):
            with self.subTest(voice=voice):
                body = {"language": self.name, "voice": voice, "text": line}
                audio = base64.b64decode(post("/api/speak", body)["audio"])
                files = {"audio": ("line.wav", audio, "audio/wav")}
                heard = client.post("/api/listen", files=files, data={"language": self.name})
                self.assertEqual(heard.status_code, 200, heard.text)
                # Listening may write an English word in either alphabet, so don't ask for 100%.
                self.assertGreater(alike(line, heard.json()["text"]), 0.55, heard.json()["text"])

    def test_students_reply_and_take_notes(self):
        for student, scene in (("chintu", "school"), ("chinni", "office")):
            with self.subTest(student=student, scene=scene):
                body = {"language": self.name, "student": student, "scene": scene, "depth": "how"}
                body |= {"topic": TOPIC, "notes": []}
                body["messages"] = [{"role": "user", "content": TEACH[self.name]}]
                reply = post("/api/turn", body)
                print(f"\n{self.language['label']}, {student}: {reply['say']}\n   ({reply['english']})")
                self.assert_written_right(reply["say"])
                self.assertTrue(reply["add"], "Nothing was written down")
                self.assertTrue(only_scripts(" ".join(reply["add"]), "LATIN"), reply["add"])

    def test_topic_can_be_spoken(self):
        body = {"language": self.name, "voice": languages.voices(self.name)[0], "text": TEACH[self.name]}
        audio = base64.b64decode(post("/api/speak", body)["audio"])
        files = {"audio": ("topic.wav", audio, "audio/wav")}
        answer = client.post("/api/topic", files=files, data={"language": self.name})
        self.assertEqual(answer.status_code, 200, answer.text)
        topic = answer.json()["topic"]
        self.assertIn("plant", topic.lower())
        self.assertTrue(only_scripts(topic, "LATIN") and len(topic.split()) <= 8, topic)

    def test_exam_and_notebook_translation(self):
        about = {"language": self.name, "topic": TOPIC, "depth": "how"}
        notes = ["Plants use sunlight to make food", "Roots take water from the soil"]
        basics = post("/api/exam/basics", about)
        paper = post("/api/exam/paper", about | {"notes": notes, "basics": basics})
        self.assertEqual(len(paper), 5)
        body = {"language": self.name, "topic": TOPIC, "scene": "school", "student": "chinni"}
        body |= {"question": paper[0]["question"], "key": paper[0]["key"], "notes": notes}
        answer = post("/api/exam/answer", body | {"earlier": []})
        print(f"\n{self.language['label']} exam: {paper[0]['spoken']}\n   {answer['say']} ({answer['english']})")
        self.assert_written_right(answer["say"])
        if self.language["exam_style"]:
            for item in paper:
                self.assert_written_right(item["spoken"])
        if self.language["translate_mode"]:
            lines = post("/api/translate", {"language": self.name, "lines": notes})["lines"]
            print(f"   Notebook: {' | '.join(lines)}")
            for line in lines:
                self.assert_written_right(line)


def make_tests(name: str) -> type:
    made = type(f"Live{name.capitalize()}", (LiveLanguage, unittest.TestCase), {"name": name})
    return unittest.skipUnless(os.getenv("LIVE") == "on", "set LIVE=on to run")(made)


globals().update({f"Live{name.capitalize()}": make_tests(name) for name in languages.all_languages()})
