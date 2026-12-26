# Ulta Teacher

You teach. The AI learns. Explain a topic out loud to Chintu, a curious and clueless AI student, in Tanglish, Tamil or English. Built with Sarvam AI for the Year-End Hackathon.

## Run it

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp -n .env.example .env   # then add your Sarvam API key
.venv/bin/uvicorn app.main:app --reload
```

Open http://localhost:8000, pick a topic, and allow the microphone when you start talking.
