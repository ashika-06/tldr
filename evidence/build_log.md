# Build log

## P0 Overview
**Works (browser test, 8/8):** nine overview fields with evidence chips, chip → page + highlight, export,
import with an open PDF (quotes re-checked against it), view-only import without a PDF, bad-file message.

**Failures seen**
- `gemini-2.5-flash` returned "not found" for our key; switched to `gemini-3.8-flash`.
- A quote with swapped BLEU scores (41.8 for 28.4) passed fuzzy matching; numbers must now be in the matched passage.
- PDFs over 18 MB: the Gemini client was closed before the upload finished (found by reading the code, fixed; not tested with a large file).

**Limits**
- `samples/attention.analysis.json` is one real Gemini run. Verified means the quote exists on the page, not that the explanation is correct.

## P1 Voice assistant
**Works (browser test, 13/13):** box-selected equation + spoken question → answer, transcript shown before sending,
sentence highlighting, Stop, Simplify, Explain levels, answers kept across tabs, clear messages for mic denied /
no speech / no recognition. API: an unanswerable question ("carbon footprint") was reported as not in the paper.

**Not verified:** a real microphone and audible speech. The test used a scripted recogniser in headless Edge.

**Failures seen**
- One follow-up took 111 s: Groq hit its free per-minute token limit, waited, then fell back to Gemini.
  Changed: smaller page context, low reasoning effort, immediate fallback. Gemini answers still take 15-35 s.
- Figure/equation (image) questions always go to Gemini (Groq has no image input): 15-33 s.
- Some "paper" quotes in explanations fail verification and show as amber "?".
- A backend restart loses uploaded PDFs: the next question says "Upload the PDF again".

## P2 Workflow and Trace
**Works (browser test):** dagre workflow with loop edges, step card with KaTeX and evidence, player with captions
and speed, active node follows, "Ask about / Trace this step", regenerate (split 10 → 11 steps), trace cards,
"Play trace", 2000-character limit.

**Not yet proven:** a "computed" trace. Gemini code execution timed out or was overloaded on every try through the app,
so results came from the Groq fallback, labelled "estimated".

**Failures seen**
- Gemini service trouble: 503 UNAVAILABLE and 504 DEADLINE_EXCEEDED on 3.8, 3.7 and 3.5 Flash. A six-token prompt took 81 s.
- Groq fallback (low reasoning effort) gave a WRONG attention result, [[1,2],[3,4]] instead of [[1.66,2.66],[2.34,3.34]].
  With medium effort the retest was correct. Estimated traces now carry a warning that the numbers may be wrong.
- The model repeated workflow edges, giving duplicate React keys (fixed by de-duplicating).
- `uvicorn --reload` sometimes hung on Windows and kept serving old code.

## P3 Equations and figures
**Works (browser test, 9/9):** equations listed in Overview and Workflow, decoder (KaTeX, symbol table, steps, numerical
example, significance), what-if with a source label, box-selected Figure 1 → components, flow and evidence
(18 s for the figure, 56 s for the equation).

**Not tested:** the "I can't reliably read this figure" path with a truly unreadable figure.

**Failures seen**
- **Gemini free tier allows 20 requests per day per model.** Development used up `gemini-3.8-flash` (HTTP 429,
  `GenerateRequestsPerDayPerProjectPerModel-FreeTier`). Figures, computed traces and new analyses then fail until reset
  or a different `GEMINI_MODEL`. The error message now says so.
- Long edge labels made the figure graph unreadable; they are now listed under the graph.
