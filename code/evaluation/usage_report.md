# Token usage and cost

Run: the full scored dataset, 500 requests, which produced the submitted `output.csv`. Provider: Google Gemini API, free tier (billed cost $0). Estimated costs use list prices per 1M tokens: gemini-3.5-flash-lite $0.1/$0.4, gemini-3.5-flash $0.3/$2.5, gemini-3.1-flash-lite $0.1/$0.4, gemini-3.1-flash-lite-preview $0.1/$0.4, gemini-3-flash-preview $0.3/$2.5 (input/output).

Model calls that produced each row are counted once, whether the final pass read them from the response cache or not. Media inspection runs once per file (88 files) and is shared by every case that shows the creative. Creative compliance checks run once per (ad, requirement, played window).

| Stage | Model | Calls | Input tokens | Output tokens | Total tokens | Est. cost (USD) |
|---|---|---|---|---|---|---|
| creative compliance check | gemini-3.1-flash-lite | 22 | 29,175 | 1,980 | 31,155 | 0.0037 |
| creative compliance check | gemini-3.5-flash-lite | 46 | 65,575 | 4,515 | 70,090 | 0.0084 |
| creative compliance check | gemma-4-26b-a4b-it | 16 | 7,461 | 1,462 | 8,923 | 0.0013 |
| creative compliance check | gemma-4-31b-it | 2 | 905 | 176 | 1,081 | 0.0002 |
| media inspection | gemini-3.5-flash | 26 | 32,018 | 10,228 | 42,246 | 0.0352 |
| media inspection | gemini-3.5-flash-lite | 60 | 73,796 | 19,439 | 93,235 | 0.0152 |
| plan writer (+ repair) | gemini-3-flash-preview | 7 | 23,477 | 3,042 | 26,519 | 0.0146 |
| plan writer (+ repair) | gemini-3.1-flash-lite | 415 | 1,527,603 | 159,258 | 1,686,861 | 0.2165 |
| plan writer (+ repair) | gemini-3.1-flash-lite-preview | 4 | 15,321 | 1,368 | 16,689 | 0.0021 |
| plan writer (+ repair) | gemini-3.5-flash-lite | 160 | 565,209 | 60,593 | 625,802 | 0.0808 |
| plan writer (+ repair) | gemma-4-26b-a4b-it | 2 | 5,734 | 1,007 | 6,741 | 0.0010 |
| **Total** | | **760** | **2,346,274** | **263,068** | **2,609,342** | **0.3788** |

## Per model

| Model | Calls | Input | Output | Est. cost (USD) |
|---|---|---|---|---|
| gemini-3-flash-preview | 7 | 23,477 | 3,042 | 0.0146 |
| gemini-3.1-flash-lite | 437 | 1,556,778 | 161,238 | 0.2202 |
| gemini-3.1-flash-lite-preview | 4 | 15,321 | 1,368 | 0.0021 |
| gemini-3.5-flash | 26 | 32,018 | 10,228 | 0.0352 |
| gemini-3.5-flash-lite | 266 | 704,580 | 84,547 | 0.1043 |
| gemma-4-26b-a4b-it | 18 | 13,195 | 2,469 | 0.0023 |
| gemma-4-31b-it | 2 | 905 | 176 | 0.0002 |

## Per request

- Requests in the run: 500
- Total tokens: 2,609,342; average tokens per request: 5,219
- Model calls per request: 1.52
- Estimated total cost: $0.3788; estimated cost per request: $0.00076
- Rows that fell back to template text after a model failure: 0
- Wall time of the final pass: 1.3 s

Why the per-request footprint is small: allocations, decision metrics, evidence references and test arithmetic are computed in code. The model receives a compact dossier and writes only the creative, comparison and rationale parts. Free-tier daily quotas are per model, so the client moves to the next Gemini flash-lite model when one is used up; the model used for each row is recorded in `runs/scored_traces.jsonl`.
