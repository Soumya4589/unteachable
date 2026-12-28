"""Helpers that look at which alphabet a text is written in."""

import unicodedata


def letters(text: str) -> list[str]:
    """Return the script of every letter, such as "TAMIL" or "LATIN"."""
    return [unicodedata.name(char, "?").split()[0] for char in text if char.isalpha()]


def has_script(text: str, script: str) -> bool:
    return script in letters(text)


def only_scripts(text: str, *allowed: str) -> bool:
    """Tell if every letter belongs to one of these scripts, so no other language slipped in."""
    return set(letters(text)) <= set(allowed)
