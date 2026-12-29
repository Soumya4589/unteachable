# Ulta Teacher

**You teach. The AI learns.**

Explain a topic out loud to Chintu or Chinni, AI students who know only what you tell them. They ask questions, take notes and then sit an exam using nothing but those notes. Their marks show how well you explained it.

**Try it: [ulta-teacher.onrender.com](https://ulta-teacher.onrender.com/)**. Allow the microphone when you start talking. If nobody has used it for a while, the server is asleep, so the first load can take about a minute. If you see an error, wait a little and reload.

<!-- VIDEO: when the YouTube link is ready, replace this line with: **Watch the demo: [YouTube](LINK)** -->

Built with [Sarvam AI](https://www.sarvam.ai) for the Sarvam Year-End Hackathon, December 2026.

## What it can do

- **A real voice lesson** in seven languages: Tanglish, Tamil, English, Hindi, Telugu, Kannada and Malayalam
- **Two students**, Chintu and Chinni, as a school student or a junior engineer, with voices you can hear before you choose
- **Questions that look for gaps** in your explanation, at three depths
- **A live notebook** that crosses out what you correct, in English or your language
- **An honest exam:** the student says "I wasn't taught that" instead of guessing
- **A report card** with a reason for every mark lost, then a second lesson on only those parts
- **Your own study material:** add a photo or PDF, and the exam comes from it

## How a round works

1. **Pick a topic.** Choose Student or Professional, how deep the questions go (what is it, how and why, what if), and a language: Tanglish, Tamil, English, Hindi, Telugu, Kannada or Malayalam. You can say the topic instead of typing it.
   You can also add a photo or PDF of your study material. The exam then comes from it, and you can look at it while you teach. The student never sees it.
2. **Teach by voice.** First choose the student’s voice, and tap play to hear each one. You get three minutes of talking time. The student replies aloud, with a face that changes with the mood, and the notebook fills up as you speak. If you correct yourself, the old note is crossed out. You can read the notebook in English or in your language.
3. **Say you're done.** Say that the topic is finished, and the questions stop.
4. **Watch the exam.** An examiner asks five questions: up to three on what you taught, and the rest on basics you may have missed. The student can use only the notebook. If you never taught something, the student says so instead of guessing.
5. **Read the report card.** You get marks out of 10, with a reason for every mark lost. 6 is a pass.
6. **Teach the missed parts again.** The student remembers the exam and links your new explanation to the question that went wrong. A "To fix" tab shows each missed question, the answer given and what was missing. The resit has only those questions.

## The students

Chintu is a boy and Chinni is a girl, each with their own drawings and voices. Both come in two worlds:

| | Student | Professional |
|---|---|---|
| Who they are | An 11-year-old on the last bench | A junior engineer in the first month at a startup |
| Good for | Science, maths | Tech topics |
| How they ask | Look for a gap: a word, a reason or a step you haven't explained | The same, then try real situations built from what you taught |
| Examiner | The headmaster | A tough senior engineer |

## Built with Sarvam

Seven Sarvam products, each with its own job:

| Job | Model |
|---|---|
| Hearing you, including languages mixed with English | `saaras:v4` |
| The student's replies and notes, the exam questions and the reasons for lost marks | `sarvam-105b-conversations` |
| Marking the exam and quick checks, such as whether you've ended the lesson | `sarvam-prism` |
| Speaking, for the student and the examiner | `bulbul:v4-flash` |
| Showing the notebook in your language | `mayura:v1` (Translate) |
| Turning a spoken topic into a short title | Dictate |
| Reading study material from a photo or PDF | Document AI |

The answer key says what is true, not what the notebook says, so teaching something wrong loses marks. Marks go by meaning, not exact words. AI does the marking, so it can sometimes be a little strict or a little kind.

## Run it

You need Python 3 and a Sarvam API key.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp -n .env.example .env   # then add your Sarvam API key
.venv/bin/uvicorn app.main:app --reload
```

Open http://localhost:8000 and allow the microphone when you start talking. Browsers allow the microphone only on `localhost` or HTTPS.

The key stays on the server and is never sent to the browser. To save test rounds as text in `transcripts/`, set `SAVE_TRANSCRIPTS=on` in `.env`. It is off by default.

## Put it online

`render.yaml` holds the settings for [Render](https://render.com). Create a Blueprint from this repo and enter the API key when Render asks for it. New commits don't go live by themselves: use **Manual Deploy**.

`LIMITS=on` caps the daily cost, the rounds at once and the rounds per visitor. The numbers are in `app/limits.py`. They are kept in memory, so run one server process.

## Tests

The normal tests need no key or internet. The live ones call Sarvam for every language, use a few credits, and print what the student said so that you can check it with a translator.

```bash
.venv/bin/python -m unittest
LIVE=on .venv/bin/python -m unittest tests.test_live -v
```

To add a language, copy a file in `app/prompts/languages/`, translate it, add its name and a teaching line to the tests, and run them.

## Where things are

The server is Python with FastAPI. The page is plain HTML, CSS and JavaScript, with no build step.

- `app/main.py`: the web server and its API
- `app/character.py`: one turn with the student: the reply, mood and notes
- `app/exam.py`: the questions, answers and marks
- `app/material.py`: study material
- `app/languages.py`: loads the language files
- `app/sarvam.py`: every call to Sarvam
- `app/limits.py`: limits for the live link, so visitors can’t use up the credits
- `app/samples.py`: saves a sample of each voice for the first screen. Run it after adding a voice
- `app/transcript.py`: saves test rounds, when turned on
- `app/prompts/`: the personality, the languages and all the other prompts, kept apart from the code
- `static/`: everything the browser loads
- `tests/`: the tests
