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
| plan writer (+ repair) | gemini-3-flash-preview | 8 | 27,739 | 3,785 | 31,524 | 0.0178 |
| plan writer (+ repair) | gemini-3.1-flash-lite | 407 | 1,502,440 | 155,434 | 1,657,874 | 0.2124 |
| plan writer (+ repair) | gemini-3.1-flash-lite-preview | 4 | 15,321 | 1,368 | 16,689 | 0.0021 |
| plan writer (+ repair) | gemini-3.5-flash | 2 | 8,328 | 1,021 | 9,349 | 0.0051 |
| plan writer (+ repair) | gemini-3.5-flash-lite | 2 | 5,843 | 923 | 6,766 | 0.0010 |
| plan writer (+ repair) | gemma-4-26b-a4b-it | 139 | 497,487 | 46,516 | 544,003 | 0.0684 |
| plan writer (+ repair) | gemma-4-31b-it | 16 | 58,671 | 7,690 | 66,361 | 0.0089 |
| **Total** | | **750** | **2,324,759** | **254,537** | **2,579,296** | **0.3795** |

## Per model

| Model | Calls | Input | Output | Est. cost (USD) |
|---|---|---|---|---|
| gemini-3-flash-preview | 8 | 27,739 | 3,785 | 0.0178 |
| gemini-3.1-flash-lite | 429 | 1,531,615 | 157,414 | 0.2161 |
| gemini-3.1-flash-lite-preview | 4 | 15,321 | 1,368 | 0.0021 |
| gemini-3.5-flash | 28 | 40,346 | 11,249 | 0.0402 |
| gemini-3.5-flash-lite | 108 | 145,214 | 24,877 | 0.0245 |
| gemma-4-26b-a4b-it | 155 | 504,948 | 47,978 | 0.0697 |
| gemma-4-31b-it | 18 | 59,576 | 7,866 | 0.0091 |

## Per request

- Requests in the run: 500
- Total tokens: 2,579,296; average tokens per request: 5,159
- Model calls per request: 1.50
- Estimated total cost: $0.3795; estimated cost per request: $0.00076
- Rows that fell back to template text after a model failure: 0
- Wall time of the final pass: 690.5 s

Why the per-request footprint is small: allocations, decision metrics, evidence references and test arithmetic are computed in code. The model receives a compact dossier and writes only the creative, comparison and rationale parts. Free-tier daily quotas are per model, so the client moves to the next Gemini flash-lite model when one is used up; the model used for each row is recorded in `runs/scored_traces.jsonl`.
