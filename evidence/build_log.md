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
