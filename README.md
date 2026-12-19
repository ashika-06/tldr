# TLDR: Point. Ask. Understand.

Team Tesseract, VARCHAS 2026. An AI research-paper companion. See [CLAUDE.md](CLAUDE.md) for the spec.

## Backend (Windows PowerShell)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env   # then paste GEMINI_API_KEY into .env
.\.venv\Scripts\python.exe -m uvicorn main:app --reload --port 8000
```

Tests: `.\.venv\Scripts\python.exe -m pytest -q` (from `backend/`).
