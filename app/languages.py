"""The languages of the app. Each one is a single file in prompts/languages.

To add a language, copy a file there, translate it, and run the tests in tests/.
"""

import json
from functools import lru_cache
from pathlib import Path

FOLDER = Path(__file__).resolve().parent / "prompts" / "languages"


@lru_cache
def all_languages() -> dict[str, dict]:
    """Return every language by its id, in the order the first screen shows them."""
    files = {path.stem: json.loads(path.read_text(encoding="utf-8")) for path in FOLDER.glob("*.json")}
    return dict(sorted(files.items(), key=lambda item: item[1]["order"]))


def get(language: str) -> dict:
    return all_languages()[language]


def voices(language: str) -> list[str]:
    """Return the boys' and girls' voices of a language in one list."""
    return [voice for group in get(language)["voices"].values() for voice in group]
