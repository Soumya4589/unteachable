"""Limits for the live link, so that visitors can't use up the Sarvam credits.

They are off unless LIMITS=on. The counts live in memory: one server process, and a restart clears
them. Every number below can be changed with an environment variable of the same name.
"""

import logging
import os
import secrets
import threading
import time
from collections import Counter, deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Request

log = logging.getLogger("uvicorn.error")
INDIA = timezone(timedelta(hours=5, minutes=30))
DEFAULTS = {
    "DAILY_RUPEES": 200,  # New rounds stop here. Rounds already going may use a quarter more.
    "ROUNDS_AT_ONCE": 4,
    "ROUNDS_PER_VISITOR": 10,  # In a day. People in one office can count as one visitor.
    "CALLS_PER_ROUND": 300,  # A lesson, exam, second lesson and resit need about 100.
    "FILES_PER_ROUND": 3,
    "CHATS_PER_MINUTE": 50,  # Sarvam allows 60 for the whole account.
}
IDLE_SECONDS = 120  # A round this quiet no longer counts as going on.
ROUND_SECONDS = 2 * 60 * 60
MAX_WAIT_SECONDS = 20


def limit(name: str) -> int:
    return int(os.getenv(name) or DEFAULTS[name])


def is_on() -> bool:
    return os.getenv("LIMITS", "").lower() == "on"


@dataclass
class Round:
    started: float
    last: float
    calls: int = 0
    files: int = 0


@dataclass
class Today:
    date: str = ""
    rupees: float = 0
    visitors: Counter = field(default_factory=Counter)


lock = threading.Lock()
rounds: dict[str, Round] = {}
today = Today()
chats: deque[float] = deque()  # When each chat call of the last minute happened.


def clear() -> None:
    """Forget everything. For the tests."""
    global today
    with lock:
        today = Today()
        rounds.clear()
        chats.clear()


def new_day() -> None:
    """Start the counts again after midnight in India. Call this while holding the lock."""
    global today
    date = datetime.now(INDIA).date().isoformat()
    if today.date != date:
        if today.date:
            log.info("Used about Rs %.0f on %s.", today.rupees, today.date)
        today = Today(date)


def visitor(request: Request) -> str:
    """Return the visitor's address. The host's network sets the first header, so it can't be faked."""
    headers = request.headers
    forwarded = headers.get("x-forwarded-for", "").split(",")[0].strip()
    return headers.get("cf-connecting-ip") or forwarded or (request.client.host if request.client else "")


def start(who: str, old: str = "") -> str:
    """Begin a round and return its pass, or stop with a message. "old" is the visitor's last round."""
    if not is_on():
        return ""
    now = time.monotonic()
    with lock:
        new_day()
        rounds.pop(old, None)
        for key in [key for key, item in rounds.items() if now - item.started > ROUND_SECONDS]:
            del rounds[key]
        if today.rupees >= limit("DAILY_RUPEES"):
            raise HTTPException(429, "Today’s classes are full. Please come back tomorrow.")
        if today.visitors[who] >= limit("ROUNDS_PER_VISITOR"):
            raise HTTPException(429, "You have taught a lot today! Please come back tomorrow.")
        if sum(now - item.last < IDLE_SECONDS for item in rounds.values()) >= limit("ROUNDS_AT_ONCE"):
            raise HTTPException(429, "All the classrooms are busy. Try again in a minute or two.")
        today.visitors[who] += 1
        name = secrets.token_urlsafe(16)
        rounds[name] = Round(started=now, last=now)
        return name


def check(request: Request) -> None:
    """Let a call through only if it belongs to a round that has something left."""
    if not is_on():
        return
    now = time.monotonic()
    with lock:
        new_day()
        current = rounds.get(request.headers.get("x-round", ""))
        if not current or now - current.started > ROUND_SECONDS:
            # The page then asks for a new round by itself, such as after the server restarts.
            raise HTTPException(401, "This class has ended. Start a new one.")
        if today.rupees >= limit("DAILY_RUPEES") * 1.25:
            raise HTTPException(429, "Today’s classes are full. Please come back tomorrow.")
        if current.calls >= limit("CALLS_PER_ROUND"):
            raise HTTPException(429, "This class has gone on for very long. Start a new one.")
        current.calls += 1
        current.last = now


def check_file(request: Request) -> None:
    """Study material costs more than anything else, so it has its own limit."""
    check(request)
    if not is_on():
        return
    with lock:
        current = rounds.get(request.headers.get("x-round", ""))
        if not current or current.files >= limit("FILES_PER_ROUND"):
            raise HTTPException(429, "That is enough study material for one class.")
        current.files += 1


def spend(rupees: float) -> None:
    """Add the cost of a Sarvam call to today's total."""
    if is_on():
        with lock:
            new_day()
            today.rupees += rupees


def wait_for_chat() -> None:
    """Space out the chat calls when several people teach at once, instead of failing."""
    if not is_on():
        return
    give_up = time.monotonic() + MAX_WAIT_SECONDS
    while True:
        with lock:
            now = time.monotonic()
            while chats and now - chats[0] >= 60:
                chats.popleft()
            if len(chats) < limit("CHATS_PER_MINUTE"):
                chats.append(now)
                return
            ready = chats[0] + 60
        if ready > give_up:
            raise HTTPException(429, "The school is very busy. Wait a few seconds and try again.")
        time.sleep(max(0.05, ready - time.monotonic()))
