"""All calls to Sarvam live here: speech to text, chat replies, text to speech."""

import os
from functools import lru_cache

from sarvamai import SarvamAI

LISTEN_MODEL = "saaras:v4"
REPLY_MODEL = "sarvam-105b-conversations"
DECIDE_MODEL = "sarvam-prism"  # Picks from fixed options and never writes text.
SPEAK_MODEL = "bulbul:v4-flash"

TAMIL_VOICES = [
    "vijay_ta_narration",
    "gokul_ta_narration",
    "aravind_ta_ads",
    "aravind_ta_suspense",
]

# "codemix" keeps English words in Latin script and Tamil words in Tamil script.
# Bulbul reads mixed text best in that same form, so replies are written that way too.
LANGUAGES = {
    "tanglish": {
        "label": "Tanglish",
        "code": "ta-IN",
        "listen_mode": "codemix",
        "voices": TAMIL_VOICES,
        "style": "casual spoken Tanglish, the way friends in Chennai mix Tamil and English. "
        "Write Tamil words in Tamil script and English words in Latin script",
    },
    "tamil": {
        "label": "Tamil",
        "code": "ta-IN",
        "listen_mode": "transcribe",
        "voices": TAMIL_VOICES,
        "style": "simple spoken Tamil, in Tamil script",
    },
    "english": {
        "label": "English",
        "code": "en-IN",
        "listen_mode": "transcribe",
        "voices": ["dev_en_conversational", "deven_en_conversation"],
        "style": "simple, friendly English",
    },
}


@lru_cache
def client() -> SarvamAI:
    # Created on first use, so the server still starts without a key.
    return SarvamAI(api_subscription_key=os.environ["SARVAM_API_KEY"], timeout=30)


def listen(audio: bytes, content_type: str, language: str) -> str:
    settings = LANGUAGES[language]
    result = client().speech_to_text.transcribe(
        file=("recording", audio, content_type),
        model=LISTEN_MODEL,
        mode=settings["listen_mode"],
        language_code=settings["code"],
    )
    return (result.transcript or "").strip()


def chat(
    system: str, messages: list[dict[str, str]], response_format: dict, temperature: float
) -> str:
    """Return the reply as JSON text in the given format."""
    result = client().chat.completions_v2(
        model=REPLY_MODEL,
        messages=[{"role": "system", "content": system}, *messages],
        response_format=response_format,
        temperature=temperature,
        max_tokens=600,
    )
    return result.choices[0].message.content or ""


def decide(state: dict, questions: dict) -> dict:
    """Ask Sarvam Prism. Each answer holds a probability for every option."""
    result = client().decisions.create(model=DECIDE_MODEL, state=state, questions=questions)
    return result.answers


def speak(text: str, language: str, voice: str) -> str:
    """Return WAV audio as base64."""
    result = client().text_to_speech.convert(
        text=text,
        model=SPEAK_MODEL,
        language_code=LANGUAGES[language]["code"],
        speaker=voice,
        output_audio_codec="wav",
    )
    return result.audios[0]
