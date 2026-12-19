# Changes to the concept note

The original features are kept: compact analysis, basic-to-advanced explanation, animated workflow, live voice bot,
math and diagrams.

| Change | Why it improves the idea |
|---|---|
| React (Vite) frontend with a FastAPI backend | The PDF and the learning tools sit side by side; API keys stay on the server. |
| Point-and-explain selection (text, equation or figure region) | The user asks "what does this mean?" without having to name the topic. |
| Evidence verification: quotes are fuzzy-matched to the page text | Made-up quotes are flagged, and verified ones can be clicked and checked in the PDF. |
| Trace: run the paper's method on the user's own input | Shows how the method works, not only what it says. Numbers come only from executed code. |
| Validation tab and evaluation script | Coverage and quote checks are visible to the user and measurable. |
| Saved analysis (import and export as `analysis.json`) | A paper is analysed once and can be shared or shown when the model is unavailable. |
| Groq fallback beside Gemini | Short questions are faster, and features keep working when Gemini times out. |
| Revise tab and 3D workflow not built | They were lowest priority; the time went into the core workflow. |
