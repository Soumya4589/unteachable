"""The limits for the live link. No key or internet needed."""

import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import limits, sarvam
from app.main import app

client = TestClient(app)
SPEAK = {"language": "english", "voice": "dev_en_conversational", "text": "Hello"}


class Limits(unittest.TestCase):
    def setUp(self):
        limits.clear()
        self.addCleanup(limits.clear)
        self.set(LIMITS="on")
        fake = patch.object(sarvam, "speak", return_value="sound")
        self.speak = fake.start()
        self.addCleanup(fake.stop)

    def set(self, **values):
        change = patch.dict(os.environ, {name: str(value) for name, value in values.items()})
        change.start()
        self.addCleanup(change.stop)

    def start(self, who="1.1.1.1", old=""):
        headers = {"CF-Connecting-IP": who, "X-Round": old}
        return client.post("/api/round", headers=headers)

    def talk(self, name):
        return client.post("/api/speak", json=SPEAK, headers={"X-Round": name})

    def test_nothing_changes_when_off(self):
        self.set(LIMITS="")
        self.assertEqual(self.start().json(), {"round": ""})
        self.assertEqual(self.talk("").status_code, 200)

    def test_every_call_that_costs_credits_needs_a_round(self):
        free = {"/api/health", "/api/languages", "/api/round", "/api/transcript"}
        for route in app.routes:
            if route.path.startswith("/api/") and route.path not in free:
                used = {item.call for item in route.dependant.dependencies}
                self.assertTrue(used & {limits.check, limits.check_file}, route.path)

    def test_a_call_works_only_with_a_round(self):
        self.assertEqual(self.talk("made-up").status_code, 401)
        self.speak.assert_not_called()
        self.assertEqual(self.talk(self.start().json()["round"]).status_code, 200)

    def test_rounds_at_once(self):
        self.set(ROUNDS_AT_ONCE=2)
        first = self.start("1.1.1.1").json()["round"]
        self.start("2.2.2.2")
        self.assertEqual(self.start("3.3.3.3").status_code, 429)
        self.assertEqual(self.talk(first).status_code, 200)  # Those already in carry on.
        self.assertEqual(self.start("1.1.1.1", old=first).status_code, 200)  # Swaps, so it fits.
        for item in limits.rounds.values():
            item.last -= limits.IDLE_SECONDS + 1
        self.assertEqual(self.start("3.3.3.3").status_code, 200)

    def test_rounds_per_visitor(self):
        self.set(ROUNDS_PER_VISITOR=1)
        self.assertEqual(self.start().status_code, 200)
        self.assertEqual(self.start().status_code, 429)
        self.assertEqual(self.start("2.2.2.2").status_code, 200)

    def test_calls_per_round(self):
        self.set(CALLS_PER_ROUND=1)
        name = self.start().json()["round"]
        self.assertEqual([self.talk(name).status_code for _ in range(2)], [200, 429])

    def test_files_per_round(self):
        self.set(FILES_PER_ROUND=1)
        headers = {"X-Round": self.start().json()["round"]}
        file = {"file": ("a.png", b"x", "image/png")}
        with patch.object(sarvam, "start_reading", return_value="job-12345678"):
            codes = [client.post("/api/material", files=file, headers=headers).status_code for _ in range(2)]
        self.assertEqual(codes, [200, 429])

    def test_daily_cost_stops_new_rounds_first(self):
        self.set(DAILY_RUPEES=100)
        name = self.start().json()["round"]
        limits.spend(100)
        self.assertEqual(self.start("2.2.2.2").status_code, 429)
        self.assertEqual(self.talk(name).status_code, 200)
        limits.spend(25)
        self.assertEqual(self.talk(name).status_code, 429)

    def test_a_new_day_starts_from_zero(self):
        limits.spend(1000)
        limits.today.date = "2020-01-01"
        self.assertEqual(self.start().status_code, 200)

    def test_chat_waits_and_then_gives_up(self):
        self.set(CHATS_PER_MINUTE=1)
        clock = SimpleNamespace(now=1000.0)
        clock.monotonic = lambda: clock.now
        clock.sleep = lambda seconds: setattr(clock, "now", clock.now + seconds)
        with patch.object(limits, "time", clock):
            limits.wait_for_chat()
            with self.assertRaises(HTTPException):
                limits.wait_for_chat()  # A minute is too long to wait.
            clock.now += 50
            limits.wait_for_chat()
        self.assertGreaterEqual(clock.now, 1060)

    def test_very_big_requests_are_refused(self):
        self.assertEqual(client.post("/api/speak", content=b"x" * (12 * 1024 * 1024)).status_code, 413)


if __name__ == "__main__":
    unittest.main()
