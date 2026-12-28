"""All calls to Sarvam live here: listening, replies, decisions, voices, translation and documents."""

import os
from functools import lru_cache

from sarvamai import SarvamAI

from app import languages, limits

LISTEN_MODEL = "saaras:v4"
REPLY_MODEL = "sarvam-105b-conversations"
DECIDE_MODEL = "sarvam-prism"  # Picks from fixed options and never writes text.
SPEAK_MODEL = "bulbul:v4-flash"
TRANSLATE_MODEL = "mayura:v1"


@lru_cache
def client() -> SarvamAI:
    # Created on first use, so the server still starts without a key.
    return SarvamAI(api_subscription_key=os.environ["SARVAM_API_KEY"], timeout=30)


# What the calls cost, in rupees, from https://docs.sarvam.ai/api/getting-started/pricing (28 Dec
# 2026, before GST). Only for the daily limit in limits.py.
RECORDING = 0.25  # Up to 30 seconds. The real length isn't known here.
LETTER = 2 / 1000  # Speaking and translating.
PAGE = 0.5
TOKEN_IN, TOKEN_OUT = 10 / 1_000_000, 25 / 1_000_000
DECISION = 0.01  # About 2,500 tokens at Rs 4 a million.


def listen(audio: bytes, content_type: str, language: str) -> str:
    settings = languages.get(language)
    result = client().speech_to_text.transcribe(
        file=("recording", audio, content_type),
        model=LISTEN_MODEL,
        mode=settings["listen_mode"],
        language_code=settings["code"],
    )
    limits.spend(RECORDING)
    return (result.transcript or "").strip()


def chat(
    system: str, messages: list[dict[str, str]], response_format: dict, temperature: float
) -> str:
    """Return the reply as JSON text in the given format."""
    limits.wait_for_chat()
    result = client().chat.completions_v2(
        model=REPLY_MODEL,
        messages=[{"role": "system", "content": system}, *messages],
        response_format=response_format,
        temperature=temperature,
        max_tokens=600,
    )
    if result.usage:
        limits.spend(result.usage.prompt_tokens * TOKEN_IN + result.usage.completion_tokens * TOKEN_OUT)
    return result.choices[0].message.content or ""


def decide(state: dict, questions: dict) -> dict:
    """Ask Sarvam Prism. Each answer holds a probability for every option."""
    result = client().decisions.create(model=DECIDE_MODEL, state=state, questions=questions)
    limits.spend(DECISION)
    return result.answers


def speak(text: str, language: str, voice: str, codec: str = "wav") -> str:
    """Return the audio as base64."""
    result = client().text_to_speech.convert(
        text=text,
        model=SPEAK_MODEL,
        language_code=languages.get(language)["code"],
        speaker=voice,
        output_audio_codec=codec,
    )
    limits.spend(len(text) * LETTER)
    return result.audios[0]


def topic_from_speech(audio: bytes, content_type: str, language: str) -> str:
    """Return the spoken topic as a clean title. Dictate finds it among the other words."""
    result = client().dictate.transcribe(
        file=("recording", audio, content_type),
        language_code=languages.get(language)["code"],
        # "output_rules" makes something new from the whole recording. "style" only tidied the words,
        # so a long recording came back as full sentences.
        output_rules="Name the subject the speaker wants to teach, in English and in English "
        "letters, as a title of at most six words, such as: How the heart works. Write only the "
        "title, with no full stop. Write nothing if no subject is named.",
    )
    limits.spend(RECORDING)
    title = result.output.text if result.output else ""
    # For "nothing" it sends an invisible space, which strip() alone would keep.
    return (title or "").strip(' ."\n\u200b')


def translate(text: str, language: str) -> str:
    """Translate one English notebook line into the lesson's language."""
    settings = languages.get(language)
    result = client().text.translate(
        input=text,
        source_language_code="en-IN",
        target_language_code=settings["code"],
        model=TRANSLATE_MODEL,
        mode=settings["translate_mode"],
    )
    limits.spend(len(text) * LETTER)
    return result.translated_text.strip()


def start_reading(filename: str, data: bytes, content_type: str) -> str:
    """Send study material to Document AI, and return the job's id. Reading takes some seconds."""
    job = client().doc_ai.parse(file=[(filename, data, content_type)], output_format="md")
    return job.job_id


def reading_status(job_id: str) -> str:
    return client().doc_ai.get_status(job_id=job_id).status


def read_blocks(job_id: str) -> list[str]:
    """Return the text of a finished document, one string for each block, in reading order."""
    result = client().doc_ai.get_results(job_id=job_id)
    limits.spend(PAGE * sum(len(document.pages) for document in result.documents))
    return [
        block.text
        for document in result.documents
        for page in document.pages
        for block in sorted(page.blocks or [], key=lambda block: block.reading_order or 0)
        if block.text
    ]
