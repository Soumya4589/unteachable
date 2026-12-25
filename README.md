A year-end hackathon project built with Sarvam AI.

## Run it

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp -n .env.example .env   # then add your Sarvam API key
.venv/bin/uvicorn app.main:app --reload
```

Open http://localhost:8000 and allow the microphone.
