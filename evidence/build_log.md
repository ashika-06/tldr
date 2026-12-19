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
