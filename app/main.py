"""Web server: serves the browser page and keeps the API key on the server."""

import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

app = FastAPI()


@app.get("/api/health")
def health() -> dict[str, bool]:
    """Report whether a key is present. Never return the key itself."""
    return {"ok": True, "key_configured": bool(os.getenv("SARVAM_API_KEY"))}


# Keep this last: it handles every path not matched above.
app.mount("/", StaticFiles(directory=ROOT / "static", html=True), name="static")
