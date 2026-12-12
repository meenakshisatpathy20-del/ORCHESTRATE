# Token usage and cost

Run: full scored dataset, 500 requests, 0.6 s wall time. Provider: Google Gemini API (free tier; costs below are estimates at list price). Responses are cached, so a rerun of the same inputs makes no new calls.

| Stage | Model | Calls | Cache hits | Input tokens | Output tokens | Total tokens | Est. cost (USD) |
|---|---|---|---|---|---|---|---|
| Media inspection (one-time, cached) | gemini-3.5-flash-lite | 60 | 1 | 73,796 | 19,439 | 93,235 | 0.0152 |
| **Total** | | **60** | | **73,796** | **19,439** | **93,235** | **0.0152** |

- Average tokens per request: 186
- Estimated cost per request: $0.00003 (actual billed cost: $0 on the free tier)
- Model calls per request: 0.12
- Rows that fell back to template text after an LLM failure: 0

Token efficiency: money, metrics and evidence references are computed in code; the model only receives a compact dossier (traps, thresholds, creative timelines) and writes the creative, test and rationale parts. Each media file is inspected once and reused across cases.
