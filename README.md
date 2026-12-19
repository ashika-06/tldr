# TLDR: Point. Ask. Understand.

Team Tesseract, VARCHAS 2026. An AI research-paper companion.

## Problem
Research papers are dense. A summary drops the details needed for an exam, and a general chatbot can state things
the paper never said without showing where its answer came from.

## Target users
Students and early researchers who need to understand a paper well enough to explain it.

## Solution
The PDF is on the left and learning tools are on the right:

- **Overview**: problem, gap, novelty, methodology, datasets, results, limitations, prerequisites and future scope,
  with page evidence.
- **Ask**: select text, an equation or a figure and ask by voice or typing. Answers are labelled paper, background
  or inference.
- **Workflow**: an animated graph of the method with a player and narration.
- **Equation** and **Figure**: symbol-by-symbol decoding and figure explanation.
- **Trace**: run the paper's method on your own input.
- **Validation**: coverage, verified quotes and grounded steps.

## Architecture
```mermaid
flowchart LR
  UI["React + Vite (PDF viewer, tool tabs, Web Speech)"] -->|/api| API["FastAPI"]
  API --> PDF["PyMuPDF: page text"]
  API --> VER["rapidfuzz: verify quotes"]
  API --> STORE["disk cache by file hash"]
  API --> LLM["llm.py"]
  LLM --> GEM["Gemini 3.5 Flash: analysis, figures, code execution"]
  LLM --> GROQ["Groq: short answers and fallbacks (gpt-oss, Qwen vision)"]
```

## Setup and run (Windows PowerShell)
Needs Python 3.10+, Node.js, and Chrome for voice.

Backend:
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env   # then add GEMINI_API_KEY and GROQ_API_KEY
.\.venv\Scripts\python.exe -m uvicorn main:app --port 8000
```

Frontend, in a second terminal:
```powershell
cd frontend
npm install
npm run dev
```
Open http://localhost:5173. For the demo, upload `samples/attention.pdf`; a saved analysis is in
`samples/attention.analysis.json` (use Import in the app).

Dependencies are listed in `backend/requirements.txt` and `frontend/package.json`.

## Tests and evaluation
From `backend/`:
```powershell
.\.venv\Scripts\python.exe -m pytest -q          # last run: 41 passed, 1 skipped (live model test)
.\.venv\Scripts\python.exe eval\run_eval.py      # writes evidence/eval_results.json
```

Evaluation on 19 December 2026, `gemini-3.5-flash`, one paper (`attention.pdf`):

| Measure | Result |
|---|---|
| Analysis pass | **Failed** (Gemini timeout, 504) |
| Coverage, steps grounded, analysis latency | Not measured, because the analysis failed |
| Answers with at least one verified quote | 100% (5 of 5) |
| Unanswerable questions reported as not in the paper | 2 of 2 |
| Answer latency | 0.9 to 2.0 s (all answered by Groq) |

The questions used a saved analysis made earlier with `gemini-3.8-flash`. Details are in
[evidence/eval_results.json](evidence/eval_results.json) and the failure log is
[evidence/build_log.md](evidence/build_log.md). Screenshots are not included.

## Limitations and failures observed
- Analysing a new paper currently times out on `gemini-3.5-flash`. The sample works from its saved analysis.
- The free Gemini tier allows 20 requests a day per model.
- Equation and figure requests can take about 90 s: Gemini times out before the Qwen fallback answers.
- Groq's free limits are small, so fallback figure replies are short and back-to-back requests must wait.
- Trace is slow and incomplete. The last full run took about 7 minutes: 4 steps computed, 5 not applicable, 1 failed.
  Only the scaled dot-product attention matrix was checked independently.
- Quote verification shows that a quote is on the page, not that the explanation is correct.
- Real microphone and speaker behaviour was not covered by automated tests.
- Only one sample paper was tested; there is no architecture-paper sample or saved trace input file.
- The Revise tab and 3D workflow are not built.

## Changes to the concept note
See [CHANGES.md](CHANGES.md).

## Member contributions
| Member | Files and parts |
|---|---|
| _to fill in_ | |
| _to fill in_ | |
| _to fill in_ | |
| _to fill in_ | |
