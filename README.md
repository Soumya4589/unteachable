# Ulta Teacher

**You teach. The AI learns.**

Explain a topic out loud to Chintu, an AI student who knows only what you tell him. He asks questions, takes notes and then sits an exam using nothing but those notes. His marks show how well you explained it.

Built with [Sarvam AI](https://www.sarvam.ai) for the Sarvam Year-End Hackathon, December 2026.

## How a round works

1. **Pick a topic.** Choose Student or Professional, how deep the questions go (what is it, how and why, what if), and a language: Tanglish, Tamil or English.
2. **Teach by voice.** You get three minutes of talking time. Chintu replies aloud, his face changes with his mood, and his notebook fills up as you speak. If you correct yourself, he crosses out the old note.
3. **Say you're done.** Tell him the topic is finished, and he stops asking and gets ready for the exam.
4. **Watch the exam.** An examiner asks five questions: up to three on what you taught, and the rest on basics you may have missed. Chintu can use only his notebook.
5. **Read the report card.** You get marks out of 10, with a reason for every mark lost. He needs 6 to pass.
6. **Teach the missed parts again.** Chintu remembers the exam and links your new explanation to the question he got wrong. A "To fix" tab shows each missed question, what he said and what was missing. He then resits only those questions.

## The two Chintus

| | Student | Professional |
|---|---|---|
| Who he is | An 11-year-old on the last bench | A junior engineer in his first month at a startup |
| Good for | Science, maths | Tech topics |
| How he asks | Takes your words literally and gets funny ideas | Starts simple, then tries real situations built from what you taught |
| Examiner | The headmaster | A tough senior engineer |

## Built with Sarvam

| Job | Model |
|---|---|
| Hearing you, including mixed Tamil and English | `saaras:v4` |
| Chintu's replies and notes, the exam questions and the reasons for lost marks | `sarvam-105b-conversations` |
| Marking the exam and quick checks, such as whether you've ended the lesson | `sarvam-prism` |
| Speaking, for Chintu and the examiner | `bulbul:v4-flash` |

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

## Where things are

The server is Python with FastAPI. The page is plain HTML, CSS and JavaScript, with no build step.

- `app/main.py`: the web server and its API
- `app/character.py`: one turn with Chintu, meaning his reply, mood and notes
- `app/exam.py`: the questions, his answers and the marks
- `app/sarvam.py`: every call to Sarvam
- `app/transcript.py`: saves test rounds, when turned on
- `app/prompts/`: his personality and all the other prompts, kept apart from the code
- `static/`: everything the browser loads
