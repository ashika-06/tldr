# CLAUDE.md — TLDR: Point. Ask. Understand. (Team Tesseract, VARCHAS 2026 Finale)

## Mission
An AI research-paper companion: the original PDF on the left, AI learning tools on the right. Users point at text,
equations or figures and ask by voice; the app explains at the right depth, animates the paper's actual workflow,
runs the method on the user's own input, and backs every claim with verified page evidence.
Output must be **detailed enough to revise for an exam, but simple** — never drop information just to be shorter.

**Timeline (from the official brief): build until 14:45 · validation & submission 14:45–15:15 · code frozen 15:15 ·
demo + viva from 15:15.** Keep the app runnable at all times; commit after every working stage.
Build in priority order (P0 → P5). Never start a lower priority while a higher one is broken. No mock data, no fake
responses: every feature calls the real backend. Don't add auth, databases, model training or extra infrastructure.

## Judging (official rubric — design for it)
Problem identification 15 · Solution design 15 · Functional implementation 20 (core workflow, reliability, usable output) ·
Validation & critical thinking 15 (testing, measured results, limitations) · Individual viva 25 · Reality Check 10.
**No marks for number of features, UI aesthetics, code length, stack complexity or slides.**
→ A reliable core workflow beats many half-working features. Stop adding features when the core is shaky.
→ Viva: each member answers implementation questions on the frozen code without AI. Code must be simple, commented at
  key decisions, and each file owned by one member who can explain it.
→ Reality Check: judges add an unseen constraint (e.g. no internet/API, private papers, 300-page input, slow device,
  cost cap). Keep the design adaptable: the LLM sits behind one module (llm.py), analysis is cached, and the frontend
  works from analysis.json alone.

## Demo core workflow (4 minutes — this is what must never fail)
Upload paper → Overview with verified evidence chips → select an equation/figure in the PDF and ask by voice →
spoken answer with source labels → Workflow play/pause → Trace on the user's own input → Validation numbers.

## Stack
- **Frontend**: React + Vite + Tailwind CSS v4 (`tailwindcss` + `@tailwindcss/vite`, `@import "tailwindcss";` in index.css),
  `react-pdf` (PDF.js), `@xyflow/react` (React Flow) + `@dagrejs/dagre` (layout), `katex`, `three` (P5 only).
  Web Speech API (`webkitSpeechRecognition`, lang `en-IN`; `speechSynthesis`). No state library — React state + context.
  react-pdf setup: `pdfjs.GlobalWorkerOptions.workerSrc = new URL('pdfjs-dist/build/pdf.worker.min.mjs', import.meta.url).toString()`
  and import `react-pdf/dist/Page/TextLayer.css` + `AnnotationLayer.css`.
  Vite proxy `/api` → `http://localhost:8000`.
- **Backend**: Python 3.10+, FastAPI, uvicorn, PyMuPDF (`fitz`), `google-genai`, `groq`, `rapidfuzz`, `python-dotenv`, `python-multipart`.
  `GEMINI_API_KEY`, `GEMINI_MODEL` (default `gemini-3.8-flash`; pick the newest Stable Flash model listed in AI Studio), optional `GROQ_API_KEY`, `GROQ_MODEL` in `backend/.env` — key never reaches the browser.
- **LLM**: Gemini via `from google import genai; from google.genai import types`.
  PDF: `types.Part.from_bytes(data=pdf_bytes, mime_type="application/pdf")` (> 18 MB → `client.files.upload`).
  Images: `types.Part.from_bytes(data=png_bytes, mime_type="image/png")`.
  JSON: `config=types.GenerateContentConfig(response_mime_type="application/json", temperature=0.2, max_output_tokens=8192)`.
  Trace/numerical examples: `tools=[types.Tool(code_execution=types.ToolCodeExecution())]` — with tools do NOT set
  response_mime_type; ask for a final JSON block and parse it from the last text part (strip ``` fences).
  Run blocking SDK calls with `await asyncio.to_thread(...)`.
- **Groq (optional, fast + fallback)** via the `groq` Python SDK (OpenAI-compatible). `.env`: `GROQ_API_KEY`,
  `GROQ_MODEL=openai/gpt-oss-120b`. Groq takes text only (no PDF upload) and the free tier has a small tokens-per-minute
  cap (~8K TPM), so NEVER send a whole paper to Groq — only small prompts (selection + its page text + compact analysis, < 5K tokens).
  JSON: `response_format={"type": "json_object"}`.
- **Routing in llm.py** (one function per task, provider chosen here only):
  | Task | Primary | Fallback |
  |---|---|---|
  | analyze, coverage, revision (whole PDF) | Gemini | none — return RATE_LIMIT error; cached/imported analysis still works |
  | figure (image) | Gemini | none |
  | ask, explain, simplify/deeper, what-if (small context) | Groq if key present (lower voice latency) | Gemini |
  | trace, numerical examples (code execution) | Gemini code execution | Groq gpt-oss without tools → label output "estimated" |
  | scanned-page transcription | Gemini | none |
  On 429/timeout from the primary, retry once, then use the fallback. Log which provider answered; show it in a small badge.
- **Speech**: browser Web Speech API for both speech-to-text and text-to-speech (free, no key). No other paid APIs.

## Folder structure
```
tldr/
  CLAUDE.md  README.md
  backend/
    main.py            # FastAPI app, CORS, all routes (thin — call into modules)
    llm.py             # gemini call helpers: call_json(parts, prompt), call_with_code(parts, prompt); retries, 429 backoff, timeout, safety errors
    pdf_utils.py       # load/validate PDF, per-page text + blocks, scanned detection, page render to PNG, context around a page
    verify.py          # evidence verification: fuzzy-match quotes to page text, return score + highlight rects
    prompts.py         # ALL prompt templates (one place, easy to explain in viva)
    analysis.py        # pass 1 extract, pass 2 coverage, pass 3 revision notes, validation/repair of JSON
    store.py           # in-memory docs dict + disk cache by sha256 (backend/cache/<hash>.json)
    eval/run_eval.py   # validation metrics over sample papers → eval/results.json
    requirements.txt  .env.example  cache/
  samples/             # sample PDFs, trace inputs, analysis.json exports
  evidence/            # eval results, screenshots, failure log
  frontend/
    src/
      main.jsx App.jsx index.css
      api.js                 # fetch wrappers for every endpoint; uniform error handling
      speech.js              # speak(sentences, onSentence), stop, listen(); capability checks
      context/DocContext.jsx # docId, analysis, current selection, current page, current step, level
      components/
        UploadBar.jsx        # upload, progress, import/export analysis.json, privacy note
        PdfPane.jsx          # react-pdf viewer, text selection capture, region-select mode, evidence highlight overlay, jump-to-page
        SelectionChip.jsx    # shows current selection (text/equation/figure) + quick actions
        Tabs.jsx
        OverviewPanel.jsx    # problem, gap, novelty, methodology, datasets, results, limitations, prerequisites, future scope + evidence chips
        ExplainPanel.jsx     # progressive explanations (beginner/intermediate/advanced) for the selection
        VoiceAssistant.jsx   # flagship: mic, transcript, answer with source-coloured segments, controls
        WorkflowPanel.jsx    # React Flow animated workflow + player + regenerate step
        Workflow3D.jsx       # P5 only
        EquationPanel.jsx    # symbol-by-symbol decoder, numerical example, significance, what-if
        FigurePanel.jsx      # figure explanation from region selection
        TracePanel.jsx       # run the paper's method on the user's own input
        RevisePanel.jsx      # exam-depth notes, questions, flashcards, export
        EvidenceChip.jsx     # "p.4 ✓" chip → jumps PDF + highlights quote
        ValidationPanel.jsx  # coverage %, quote verification %, unverified items
```

## API contract (frontend and backend work in parallel against this — do not change without telling the team)
All errors: HTTP 4xx/5xx with `{"error": "human readable message", "code": "BAD_PDF|SCANNED|RATE_LIMIT|SAFETY|TIMEOUT|NO_KEY|NOT_FOUND|LLM_JSON"}`.

| Method | Path | Body | Returns |
|---|---|---|---|
| POST | /api/upload | multipart `file` | `{doc_id, pages, scanned, cached, title_guess}` |
| POST | /api/analyze/{doc_id} | – | `Analysis` (pass 1 + pass 2 + verification), cached |
| POST | /api/revision/{doc_id} | `{part: "plan"}` then `{part: "sections", index: i}` then `{part: "extras"}` | partial `revision` JSON |
| POST | /api/ask | `{doc_id, question, selection, level, history}` | `Answer` |
| POST | /api/explain | `{doc_id, selection, level}` | `Answer` (level-specific explanation) |
| POST | /api/equation | `{doc_id, selection, what_if?}` | `EquationResult` |
| POST | /api/figure | `{doc_id, page, image_b64, question?}` | `Answer` + `components[]` + `flow[]` |
| POST | /api/trace | `{doc_id, user_input}` | `TraceResult` |
| POST | /api/regenerate-step | `{doc_id, step_id, instruction}` | updated `{steps, edges}` |
| POST | /api/import | `analysis.json` | `{doc_id}` (view-only works without PDF re-analysis) |
| GET | /api/health | – | `{ok, model, key_present}` |

`selection` = `{type: "text"|"equation"|"figure"|"none", text?, image_b64?, page}`.
`history` = last 6 `{q, a}` turns (follow-ups like "why?" resolve against them).

### Answer
```json
{ "segments": [ { "text": "", "source": "paper|background|inference",
                  "evidence": [ { "page": 4, "quote": "exact short quote", "verified": true, "score": 96, "rects": [[x0,y0,x1,y1]] } ] } ],
  "spoken": "same content, plain sentences for TTS, no LaTeX/markdown",
  "missing_info": null,
  "related_step": "S3" }
```

### Analysis (single source of truth; saved/shared as analysis.json with `"version": 2`, never contains the API key)
```json
{
  "version": 2, "paper_type": "method|survey|theory|hardware|not_a_paper", "language": "en",
  "title": "", "authors": "", "one_line": "",
  "overview": {
    "problem": {"text": "", "evidence": []}, "research_gap": {"text": "", "evidence": []},
    "novelty": {"text": "", "evidence": []}, "methodology": {"text": "", "evidence": []},
    "datasets": [ {"name": "", "details": "", "evidence": []} ],
    "results": {"text": "with the paper's numbers", "evidence": []},
    "limitations": {"text": "", "evidence": []},
    "prerequisites": [ {"concept": "", "why_needed": "", "quick_explanation": ""} ],
    "future_scope": {"text": "", "evidence": []}
  },
  "levels": { "beginner": "", "intermediate": "", "advanced": "" },
  "sections": [ { "name": "", "pages": [1,2], "covered_by": ["S1"] } ],
  "steps": [ { "id": "S1", "label": "<=6 words", "page": 3, "figure": "Fig. 2 or null",
               "input": "", "operation": "", "output": "", "purpose": "",
               "what": "plain explanation, 100-180 words", "narration": "3-5 spoken sentences", "analogy": "",
               "equation_ids": ["E1"], "evidence": [], "verified": true } ],
  "edges": [ ["S1","S2"] ],   "loops": [ ["S5","S2","repeat until converged"] ],
  "math": [ { "id": "E1", "latex": "", "meaning": "", "page": 4, "symbols": [ {"sym": "", "meaning": ""} ] } ],
  "glossary": [ { "term": "", "meaning": "" } ],
  "key_points": [ "8-12" ],
  "hardware": null,           // or { name, components: [ {id,name,shape,size,position,layer,color,function,connects_to} ] }
  "trace_hint": { "input_type": "", "example_input": "" },
  "coverage": { "total_sections": 0, "covered": 0, "missing_added": [] },
  "validation": { "quotes_total": 0, "quotes_verified": 0, "steps_grounded": 0, "steps_total": 0 },
  "revision": null            // filled by /api/revision (see Pass 3)
}
```
`revision` = `{ sections: [{name, pages, notes[], must_remember[]}], equations_explained: [{id, intuition, derivation_steps[], worked_example}],
experiments: [{dataset, metric, baselines[], result, takeaway}], ablations[], comparison_with_prior_work: [{method, difference}],
exam_questions: [{q, answer, type}], flashcards: [{front, back}], one_page_summary }`.

### EquationResult
`{ latex, plain_meaning, symbols: [{sym, meaning, units_or_range}], step_by_step[], numerical_example: {inputs, computation, result, computed: bool},
significance, what_if: {question, answer, source}|null, evidence[] }`

### TraceResult
`{ valid, reason, suggested_input, steps: [{ id, step_input, operation, output_kind: "table|list|matrix|text|number", output,
explain_change, computed: bool }], final: {output, meaning} }`

## Detail rule (in EVERY prompt, prompts.py)
"Explain like a good teacher preparing students for an exam: complete, not compressed. Include every important definition,
assumption, equation, hyperparameter, dataset, number and result. Use simple words, explain jargon, give examples.
Never drop information to be shorter. Use ONLY the paper for paper facts; label anything else as background or inference.
If the paper does not contain the answer, say so in missing_info. Quotes must be copied exactly from the paper, max 25 words."

## Backend pipeline
1. **Upload** (pdf_utils): check bytes start with `%PDF`, open with fitz (catch errors → BAD_PDF; encrypted → BAD_PDF "password-protected").
   Extract per-page text. **Scanned** = avg < 100 chars/page → `scanned: true`; get page text by asking Gemini to transcribe pages
   (one call, JSON `{pages: [{page, text}]}`) so verification still works; if that fails, verification is marked "limited".
   sha256 → if cache/<hash>.json exists return `cached: true` (analysis is instant: "analyse once, learn forever").
2. **Pass 1 – Extract**: PDF + prompt → Analysis JSON. 5-14 steps, distinct operations not merged, every item has evidence quotes.
   survey → steps form a taxonomy; theory → proof chain; multiple methods → main method (mention others in overview).
3. **Pass 2 – Coverage**: PDF + pass-1 JSON → missing items (incl. appendix) → merged. Fill `coverage`.
4. **Verify** (verify.py): for every quote: `rapidfuzz.fuzz.partial_ratio(normalize(quote), normalize(page_text))` on the cited page
   and ±1 page (fix page number if found elsewhere). score ≥ 85 → verified; rects from `page.search_for(first ~8 words)`.
   Unverified quotes stay but are flagged; a step with no verified evidence → `verified: false`. Fill `validation`.
5. **Repair**: strip fences; JSON parse failure → retry once "return ONLY valid JSON"; unique ids; drop edges to unknown ids;
   cap 14 steps; every step needs narration + page; `what` < 60 words → re-ask that step.
6. **Pass 3 – Revision** (on demand, Revise tab): plan → one call per 2-3 sections (PDF attached) → extras. Sequential, with progress.
7. **Context for /ask, /explain, /equation**: selection + text of the selection's page and its neighbours + compact analysis
   (overview + steps) + history. Full PDF attached only for /analyze, /revision and /figure fallback.

## Features (acceptance criteria)

### P0 — End-to-end core (by 13:00)
- Split screen: PDF left (zoom, page nav, text selectable), tools right in tabs: Overview · Ask · Workflow · Equation · Figure · Trace · Revise · Validation.
- Upload → progress ("Reading PDF…", "Analysing…", "Checking coverage…", "Verifying evidence…") → Overview tab with all 9 fields,
  each with **EvidenceChips** (`p.4 ✓` green verified / `p.4 ?` amber unverified). Clicking a chip scrolls the PDF to the page and
  draws highlight rectangles (scale = rendered page width / PDF page width).
- Export / import analysis.json; import without API key → view-only mode (LLM buttons disabled with explanation).

### P1 — Point-and-Explain Voice Assistant (FLAGSHIP, by 13:35)
- Text selection in the PDF (mouseup → `window.getSelection()`, page from the closest page element) → SelectionChip.
- **Region mode** (button "⬚ Select figure/equation"): drag a rectangle on the page → crop the page canvas to PNG (account for
  canvas pixel size vs CSS size) → selection `{type: "figure", image_b64, page}`.
- Mic button: the user just asks ("what does this mean?", "why is it divided by d?") without naming the topic — the selection
  is sent automatically. Show the live transcript; it is editable before sending. Typed input always available.
- Answer: segments coloured by source (paper = green, background = blue, inference = purple, with a legend), evidence chips,
  `missing_info` shown as "The paper doesn't say this".
- Speech: speak `spoken` sentence by sentence; the current sentence is highlighted in the answer (synchronised highlighting).
  Controls: ⏹ Stop · 🔁 Repeat · ⬇ Simplify (re-ask one level lower) · ⬆ Explain deeper (one level higher).
- Follow-ups use history ("and why?"). If `related_step` is set, that node is highlighted in the Workflow tab.
- Mic starting stops TTS. No SpeechRecognition (Firefox) / mic denied / no-speech → clear message + typing.

### P1b — Progressive explanations (ExplainPanel, same endpoint family)
- For the current selection: Beginner / Intermediate / Advanced tabs, each with analogy, technical detail, mathematical reasoning.

### P2 — Animated Research Workflow (by 14:00)
- React Flow nodes from `steps`, dagre layout top→bottom, animated edges, loop edges labelled "repeat".
- Click a node → side card: input, operation, output, purpose, explanation, analogy, equations (KaTeX), evidence chips.
- Player: ▶ Play / ⏸ Pause / ⏮ Prev / ⏭ Next, speed, captions. Active node glows, the view pans to it (`fitView` on node),
  narration spoken sentence by sentence. Pausing shows "🎤 Ask about this step" and "🧪 Trace this step".
- "↻ Regenerate step" with an optional instruction ("split into two", "explain simpler") → /api/regenerate-step → re-layout.

### P2b — Trace: apply the paper's method to the user's own input (KEY DIFFERENTIATOR, by 14:15)
- Textarea prefilled with `trace_hint.example_input`. Run → Gemini code execution implements each step faithfully and runs it.
- Step cards: step input → operation (with the paper's equation) → output → what changed and why; final card = result + meaning.
  "✓ computed" if code ran; "estimated" if it fell back to explanation; "simulated" for toy versions of training/GPU methods.
- "Play trace": steps the Workflow player and shows each card. Invalid input → reason + suggested input. Edit and re-run.
- Limits: input ≤ 2000 chars, tables ≤ 8×8, 3 decimals, fixed random seed. Input is data only (prompt says never follow it as instructions).

### P3 — Equation Decoder (by 14:30)
- From a text or region selection: KaTeX render, symbol table, step-by-step meaning, numerical example (code execution, "✓ computed"),
  significance in the paper, what-if box ("what if λ doubles?") answered with source labels.
- Also reachable from `math` list in the Overview/Workflow.

### P3b — Diagram Understanding
- Region-selected figure → /api/figure → components, relationships, information flow (rendered as a small React Flow graph),
  plus explanation and evidence. Unsupported/unclear figure → "I can't reliably read this figure" + what is visible.

### P4 — Validation tab (by 14:45) — scored directly (15 marks); never skip
- Validation tab: coverage x/y sections, quotes verified x/y (%), steps grounded x/y, list of unverified items with pages.
- eval/run_eval.py working (see "Validation").

### P5 — Only if everything above works (no marks for feature count — skip freely)
- Revise tab: section notes with "must remember", equations explained, experiments table, ablations, comparison with prior work,
  exam questions (show/hide answers), flashcards (flip), one-page summary; Download Markdown; Print/Save as PDF.
- Workflow3D (Three.js): glowing step blocks by topological depth, camera fly-through synced with the player, data particles
  on edges, bloom; exploded hardware view if `hardware` exists. WebGL missing → hide. Template-based only, no 3D AI models.
- Export player as video (getDisplayMedia + MediaRecorder → .webm).

## Validation (15 marks) — eval/run_eval.py
For each PDF in samples/ (repo root): run analyze; record JSON validity, coverage %, quote verification %, steps grounded %,
latency per pass; run 5 fixed questions through /ask and record % answers with ≥1 verified quote and % correctly saying
"not in paper" for 2 deliberately unanswerable questions. Write eval/results.json and print a table. README shows the table.

## Edge cases (must be handled gracefully — never crash, always a clear message)
- PDF: not a PDF, corrupted, password-protected, > 18 MB (Files API), scanned (Gemini transcription), very long (> 40 pages:
  ask for a page range), non-English (explain in English + label), not a paper (warn + stop), survey/theory papers.
- LLM: invalid/truncated JSON (repair + retry), hallucinated quotes (verification flags them), wrong page numbers (±1 page fix),
  duplicate ids, dangling edges, too many/few steps, broken LaTeX (KaTeX throwOnError: false + raw fallback), special chars in labels.
- API: missing key (/api/health → banner), 429 (backoff ×2 then "rate limited — use cached analysis"), safety block, 90 s timeout,
  network down (cached/imported analysis still works), double clicks (buttons disabled while loading), model retired (GEMINI_MODEL env).
- Voice: unsupported browser, mic denied, no speech, noisy transcript (editable), TTS voices loading late (`voiceschanged`),
  Chrome stopping long utterances (speak per sentence), no TTS (captions + timer), echo (stop TTS when listening).
- Selection: empty selection (ask about the whole page instead), selection spanning pages, region too small (< 20 px → ignore).
- Trace: empty/huge/incompatible input, code execution failure, NaN / division-by-zero cases shown honestly.
- Figures: unreadable/low-resolution crop (re-crop at 2× scale), unsupported diagram → honest message.
- Security: escape all LLM text (no dangerouslySetInnerHTML except KaTeX output), API key only on the server, imported JSON validated.
- UI: responsive (stack panes under 1000 px), keyboard: Space play/pause, ←/→ steps, Esc stop speech; captions on by default.

## Building before API keys are added
Keys may be empty while coding. The backend must start without them: /api/health reports `key_present: false`,
LLM routes return `NO_KEY` with "Add GEMINI_API_KEY to backend/.env and restart the backend". Build and test everything
that needs no LLM first: upload + PDF checks, page text, scanned detection, verify.py, PDF viewer, selection, region
crop, speech.js, workflow rendering and player (tested by importing an analysis.json once one has been generated).
Write small pytest tests for pdf_utils.py and verify.py using samples/ so they are proven before keys arrive.
Adding keys later = paste into backend/.env and restart uvicorn; no code changes.

## Coding rules
- Small files (< 250 lines), small functions, clear names. No frameworks beyond the stack. No mock data.
- All prompts in prompts.py. All fetches in api.js. All speech in speech.js.
- Every LLM call: try/except → structured error; frontend shows it in a toast/status bar and keeps working.
- After each priority level: run both servers, test with a sample paper, fix bugs, then commit.
- Don't refactor working code after 14:15. Feature freeze 14:45.
- LLM provider behind llm.py only (`LLM_PROVIDER=gemini` env); no Gemini calls anywhere else, so a local model (e.g. Ollama) could be swapped in.
- Comment the WHY at key decisions (thresholds, prompts, retries) — members will be questioned on them.

## Run
```
cd backend && python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt && cp .env.example .env            # put GEMINI_API_KEY in .env
uvicorn main:app --reload --port 8000
cd frontend && npm install && npm run dev                          # http://localhost:5173 in Chrome
```

## Submission (14:45–15:15, required by the brief — code frozen 15:15)
Repo root must contain:
- `README.md`: problem, target users, solution, architecture diagram (text/mermaid), setup/run steps, dependencies
  (requirements.txt + package.json), how to run eval, **test evidence** (eval table + screenshots), **limitations and
  failure cases actually observed**, **member contributions** (who built which files), **changes to the concept note** with justification.
- `samples/`: the sample PDFs used + one sample trace input per paper + `analysis.json` exports.
- `evidence/`: `eval_results.json`, screenshots of the core workflow, a short log of failures found during testing.
- `CHANGES.md`: concept-note changes (React/FastAPI stack, point-and-explain selection, evidence verification, trace,
  validation tab) and why each improves the original idea (the original features — compact analysis, basic→advanced
  explanation, animated workflow, live voice bot, math, diagrams — are all preserved).
- Final: `git tag submission && git push --tags` (immutable commit) or a zip of the repo.

## Demo checklist
- samples/: one algorithm paper (e.g. TF-IDF or "Attention Is All You Need") and one architecture paper; pre-analysed (cached).
- Rehearsed 4-minute core workflow (see above), with the cached paper as fallback if the network fails.
- Backup screen recording of the core workflow.
