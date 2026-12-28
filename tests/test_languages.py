"""Checks every language file and the server, without the internet or an API key.

Run all of these with: .venv/bin/python -m unittest
"""

import re
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import character, exam, languages, material, samples, sarvam
from app.main import app
from tests.scripts import has_script, only_scripts

client = TestClient(app)

EXPECTED = ["tanglish", "tamil", "english", "hindi", "telugu", "kannada", "malayalam"]
LINES = {  # Each fixed line, and the {placeholders} it must keep.
    "hello": {"you"},
    "back": {"you", "full", "total", "question"},
    "ready": {"address"},
    "never_told": set(),
    "only_this": {"lines"},
}


def placeholders(text: str) -> set[str]:
    return set(re.findall(r"\{(\w+)\}", text))


class EveryLanguage(unittest.TestCase):
    def each(self):
        """Go through the languages one by one, naming the language when a check fails."""
        for name, language in languages.all_languages().items():
            with self.subTest(language=name):
                yield name, language

    def test_all_are_there_in_order(self):
        self.assertEqual(list(languages.all_languages()), EXPECTED)

    def test_files_have_the_same_parts(self):
        parts = set(languages.get("tamil"))
        for _, language in self.each():
            self.assertEqual(set(language), parts)

    def test_fixed_lines_are_in_the_right_script(self):
        for name, language in self.each():
            for line, needed in LINES.items():
                say = language[line]["say"]
                self.assertTrue(needed <= placeholders(say), f"{line} lost a placeholder")
                self.assertTrue(has_script(re.sub(r"\{\w+\}", "", say), language["script"]), line)
                self.assertTrue(only_scripts(say, language["script"], "LATIN"), line)
                if name != "english":
                    self.assertTrue(only_scripts(language[line]["english"], "LATIN"), line)

    def test_calls_the_player_something_in_both_worlds(self):
        for _, language in self.each():
            self.assertEqual(set(language["address"]), set(character.settings()["scenes"]))
            self.assertTrue(all(language["address"].values()))

    def test_has_a_different_voice_for_the_examiner(self):
        for name, language in self.each():
            self.assertTrue(language["voices"]["boy"] and language["voices"]["girl"])
            self.assertGreater(len(set(languages.voices(name))), 1)
            tag = f"_{language['code'][:2]}_"
            self.assertTrue(all(tag in voice for voice in languages.voices(name)))

    def test_every_voice_has_a_sample_to_play(self):
        """If this fails, run: .venv/bin/python -m app.samples"""
        wanted = {samples.path(name, voice) for name, _ in self.each() for voice in languages.voices(name)}
        self.assertEqual(wanted, set(samples.FOLDER.glob("*.mp3")))
        self.assertTrue(all(file.stat().st_size > 1000 for file in wanted))

    def test_prompts_are_filled_for_both_students(self):
        for name, _ in self.each():
            for student in character.settings()["students"]:
                for scene in character.settings()["scenes"]:
                    words = character.persona(scene, student, name)
                    ready = character.ready(scene, student, name)
                    self.assertFalse(placeholders(" ".join(ready.values())))
                    self.assertTrue(words["address"] and words["gender"] in ("boy", "girl"))


class Exam(unittest.TestCase):
    def test_says_so_when_it_was_never_taught(self):
        """No guess and no call to the chat model, in any language, for either student."""
        for name, language in languages.all_languages().items():
            for student in character.settings()["students"]:
                with self.subTest(language=name, student=student):
                    with patch.object(exam, "find_lines", return_value=[]):
                        reply = exam.answer("Physics", "school", name, student, "Q?", "K.", ["A"], [])
                    self.assertEqual(reply["say"], language["never_told"]["say"])
                    self.assertEqual(reply["lines"], [])


    def test_reasons_go_to_the_right_question_in_any_order(self):
        answers = [{"question": q, "key": "K.", "lines": []} for q in ("Why is it hot?", "What is mass?")]
        written = {"question1": "What is mass?", "reason1": "You never said what mass is."}
        written |= {"question2": "Why is it hot", "reason2": "You never said why it is hot."}
        who = character.settings()["students"]["chinni"]
        with (
            patch.object(exam, "ask", return_value=written),
            patch.object(exam, "true_reasons", side_effect=lambda answers, reasons, *_: set(reasons)),
        ):
            reasons = exam.give_reasons("Physics", who, answers, [0, 0], [], [])
        self.assertEqual(reasons, ["You never said why it is hot.", "You never said what mass is."])


class Server(unittest.TestCase):
    def test_page_gets_what_it_needs(self):
        listed = client.get("/api/languages").json()
        self.assertEqual([language["id"] for language in listed], EXPECTED)
        for language in listed:
            self.assertTrue({"native", "voices", "address", "hello", "back"} <= set(language))

    def test_unknown_language_is_refused(self):
        body = {"language": "klingon", "voice": "x", "text": "hi"}
        self.assertEqual(client.post("/api/speak", json=body).status_code, 422)

    def test_voice_must_belong_to_the_language(self):
        body = {"language": "hindi", "voice": languages.voices("tamil")[0], "text": "hi"}
        self.assertEqual(client.post("/api/speak", json=body).status_code, 422)

    def test_translates_line_by_line_in_order(self):
        with patch.object(sarvam, "translate", side_effect=lambda line, _: f"<{line}>"):
            body = {"language": "telugu", "lines": ["one", "two", "three"]}
            lines = client.post("/api/translate", json=body).json()["lines"]
        self.assertEqual(lines, ["<one>", "<two>", "<three>"])

    def test_english_notebook_needs_no_translation(self):
        body = {"language": "english", "lines": ["one"]}
        self.assertEqual(client.post("/api/translate", json=body).status_code, 422)


class StudyMaterial(unittest.TestCase):
    def test_other_files_are_refused(self):
        files = {"file": ("notes.exe", b"x", "application/octet-stream")}
        self.assertEqual(client.post("/api/material", files=files).status_code, 415)

    def test_the_players_file_name_is_not_sent(self):
        with patch.object(sarvam, "start_reading", return_value="job-12345678") as start:
            files = {"file": ("my name.pdf", b"x", "application/pdf")}
            self.assertEqual(client.post("/api/material", files=files).json(), {"job": "job-12345678"})
        self.assertEqual(start.call_args.args[0], "material.pdf")

    def test_waits_until_it_is_read(self):
        with patch.object(sarvam, "reading_status", return_value="running"):
            self.assertEqual(client.get("/api/material/job-12345678").json(), {"ready": False})

    def test_unreadable_file_gives_a_clear_message(self):
        with patch.object(sarvam, "reading_status", return_value="failed"):
            answer = client.get("/api/material/job-12345678")
        self.assertEqual(answer.status_code, 422)
        self.assertIn("could not be read", answer.json()["detail"])

    def test_tables_and_marks_become_plain_text(self):
        blocks = ["# Leaves", "<table><tr><td>Part</td><td>Job</td></tr><tr><td>Root</td><td>Drinks</td></tr></table>"]
        self.assertEqual(material.clean(blocks), "Leaves\n\nPart | Job\nRoot | Drinks")

    def test_exam_prompt_uses_it_only_when_there_is_some(self):
        self.assertEqual(exam.from_material("", "Use it."), "")
        self.assertIn("Roots drink water", exam.from_material("Roots drink water", "Use it."))


if __name__ == "__main__":
    unittest.main()
