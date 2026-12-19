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
  LLM --> GEM["Gemini: analysis, figures, code execution"]
  LLM --> GROQ["Groq: short answers and fallbacks (gpt-oss, Qwen vision)"]
```

## Models used
| Model | Used for |
|---|---|
| `gemini-3.5-flash` (the project model) | Paper analysis, figures and equations, code execution |
| `openai/gpt-oss-120b` (Groq) | Short answers, and the fallback for code execution |
| `qwen/qwen3.8-27b` (Groq) | Fallback for reading figure and equation images |

`gemini-3.8-flash` was used earlier in development. The saved sample analysis in `samples/` was made with it; the app
now runs on `gemini-3.5-flash`.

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
[evidence/build_log.md](evidence/build_log.md).

## Limitations
- Analysing a new paper currently times out on `gemini-3.5-flash`; the sample works from its saved analysis.
- Free-tier limits are small (Gemini: 20 requests a day per model).
- Equation and figure requests can take about 90 s before the fallback answers.
- Trace is slow (about 7 minutes) and incomplete: 4 steps computed, 5 not applicable, 1 failed on the last run.
- A verified quote shows the text is on the page, not that the explanation is correct.
- Tested on one paper only.

## Screenshots
![overview](evidence/tldr%20overview.png)

![workflow](evidence/tldr%20workflow.png)

![equation](evidence/tldr%20equation.png)

![figure](evidence/tldr%20figure.png)

![interactive](evidence/tldr%20interactive.png)

## Changes to the concept note
See [CHANGES.md](CHANGES.md).

## Member contributions
Each member owns and explains these parts. The code was written with the help of an AI coding assistant.

| Member | Area | Files |
|---|---|---|
| Member 1 | Upload, analysis, evidence checking | `main.py`, `pdf_utils.py`, `analysis.py`, `verify.py`, `store.py` |
| Member 2 | Model routing and voice assistant | `llm.py`, `groq_api.py`, `prompts.py`, `assist.py`, `VoiceAssistant`, `ExplainPanel`, `Answer`, `speech.js` |
| Member 3 | Workflow and trace | `tracing.py`, `tools.py`, `WorkflowPanel`, `StepNode`, `StepCard`, `graph.js`, `TracePanel`, `TraceCard` |
| Member 4 | PDF viewer, equation, figure, validation | `visual.py`, `PdfPane`, `crop.js`, `UploadBar`, `OverviewPanel`, `EquationPanel`, `FigurePanel`, `ValidationPanel`, `eval/`, `tests/` |
