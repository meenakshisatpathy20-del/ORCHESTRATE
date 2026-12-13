# Campaign budget agent: "Are the Campaigns Working?"

The agent reads each marketing request and decides which ads to fund, where to run them, and how to split the
budget. It also writes creative and test advice and leaves unsupported money unallocated. It never trusts the
most attractive number in the dataset until it has checked where that number came from.

## Setup and the one command

```bash
pip install -r code/requirements.txt          # Pillow; ffmpeg/ffprobe must be on PATH
export GEMINI_API_KEY=...                     # free Google AI Studio key (see .env.example)
python3 code/main.py                          # writes ./output.csv for the 500 scored requests
python3 code/evaluation/main.py               # writes code/evaluation/evaluation.md and usage_report.md
```

Other entry points:
- `python3 code/main.py --split sample` runs the 37 worked samples and writes `code/runs/sample_output.csv`.
- `python3 -m agent.selfcheck`, run from `code/`, checks the evidence engine against every sample metric.
- `--no-llm` produces the same allocations and metrics with template text and no model calls.

The dataset is expected at `dataset/` next to `code/`, as in the challenge repository: extract `code.zip` into `code/` of the challenge checkout, then run the commands from the checkout root.

## How it works

```
request ─► evidence engine ─► request terms ─► vision compliance checks ─► allocator ─► trap radar + counterfactuals
             (cutoff-aware)     (blocks, signed     (served window / cleared      (greedy or one        │
                                 terms, test terms)  crop vs limit text)           indivisible block)   ▼
                                                                                     dossier + plan facts
                                                                                            │
                         deterministic columns ◄────────────────────────────────── LLM writer (1 call)
                         (allocations, metrics,                                      creative recs, comparisons,
                          evidence refs, test cost/timing)                           rationale
                                                                                            │
                                                                                 verifier ─► 1 repair call
```

1. **Evidence engine** (`agent/evidence.py`). This builds one cell per (scope, ad) from records visible on
   `as_of`. It takes the latest usable outcome snapshot: signed reviews replace cumulative ones, operational
   dashboard exports never override a signed count, and later or after-cutoff rows are ignored. The secondary
   metric is selected by its exact name. A limit applies only once it is both reported and effective. The scope's
   `eligible` flag is the only truth about bookability. Second treatment batches are pooled, refill deliveries
   are excluded, and video segment engagement is read only inside the window that actually played.
2. **Request terms** (`agent/plan.py`). These are read from the question and the signed limit notes: minimum
   confirmed outcomes, single indivisible blocks with their quoted prices, signed contribution per outcome net of
   incentives, and test prices with setup fees, sample sizes, delivery rates, review days and the result deadline.
3. **Vision compliance** (`agent/media.py`). Every image and video is inspected once by Gemini. Videos are turned
   into a timestamped contact sheet so the model can cite moments such as `00:03–00:04`. When a spend limit
   contains a creative requirement (for example "the cleared render is the top 76% of the photo" or "the slot
   needs the actual setup dialog"), the vision model is shown the cleared crop or only the footage that played,
   next to the requirement. An ad that fails is not funded.
4. **Allocator** (`agent/allocator.py`). It fills cells in order of efficiency (outcomes per dollar, or net value
   per dollar) within the remaining budget, the ad limit and the shared scope cap, in whole dollars. Only
   eligible, confirmed cells that pass the limit are funded. For indivisible blocks it projects
   `floor(price × outcomes / spend)` and books the single best block, or nothing if net value is not positive.
   Test cost is both arms plus fees, compared with the balance after the rollout. The result date is
   start + delivery days + review days.
5. **Trap radar and counterfactuals** (`agent/traps.py`). Before any prose is written, 16 trap types are named:
   an ineligible scope that looks best, a volume leader that fails the limit, superseded or late snapshots,
   decoy funnel counts, pending results landing after the deadline, limits announced but not yet effective,
   zero caps, A/B tests that are not isolated, and partial playback windows. The engine also computes what
   would change the plan, for example "at most 2 failures of 17 to pass, and that result lands a day after the
   deadline".
6. **LLM writer.** One call per case to `gemini-3.5-flash-lite` (when its free daily quota is used up the client falls back to `gemini-3.1-flash-lite`, then Gemma 4 and `gemini-3-flash-preview`; the model behind every row is recorded in the trace) receives a compact dossier, including plain-English
   `plan_facts`. It writes creative recommendations, analyzed comparison findings, the proposed test and the
   rationale. It never touches the money.
7. **Verifier.** It checks the schema and IDs, that every number in the prose appears in the evidence, that the
   rationale names exactly the funded ads, and that tests and creative advice appear only when the request asks
   for them, and that a proposed A/B test varies exactly one element. A failing answer gets one repair call; if a requested test is still missing or varies more than one element, code builds or narrows it from the plan's own creative edit. Decision metrics, evidence references and test cost and
   timing fields are always computed in code.

### How comparison results are used
For a completed A/B test that is visible at the cutoff, the agent pools each arm's eligible deliveries and
reports spend, outcomes, the primary value and the secondary counts for each arm. It credits a single element
only when nothing else changed: a CTA, language, edition, destination or playback-window difference blocks
element credit. A test result informs today's allocation only through the evidence it contributes in eligible
scopes. Proposed tests state the arms, what varies, what is held fixed and a decision rule on both metrics.
When the request prices a test, they also carry cost, balance after rollout, fit, shortfall and timing.

## Evaluator
`code/evaluation/main.py` re-derives the evidence from the raw tables with code written separately from the
agent's engine.
- **Evidence:** every cited report exists, belongs to this case's deliveries, and was published by the cutoff.
- **Reasoning:** metrics are recomputed; analyzed tests exist and are visible; proposed tests have a decision
  rule, plus cost fields when the request priced a test; creative timestamps are valid.
- **Decision:** funded cells are eligible, confirmed and pass the limit; ad and shared scope caps hold; the
  allocations plus the unallocated balance equal the budget.

It also scores the sample run against the worked plans and can run an LLM judge (`--judge`). Results and one
verdict per scored case are in `evaluation/evaluation.md`. Token use and cost are in
`evaluation/usage_report.md`. Per-case traces from the scored run are in `runs/scored_traces.jsonl`: terms read,
vision checks, test feasibility, traps raised, verifier results and token usage.

## Cost and reproducibility
The scored run uses the Gemini free tier, so the billed cost is $0. Estimated list-price costs are in the usage
report. Every model and vision response is cached on disk (`.llm_cache/`, `.media_cache/`) under a hash of the
exact request, so rerunning the command reproduces `output.csv` without new calls. A call that failed on every model is cached as a failure too, so a replay takes the same path; `LLM_RETRY_FAILED=1` tries those calls again. Without the cache, the
model's wording can vary between runs, but allocations, metrics, evidence references and test arithmetic are
deterministic. If the API is unavailable, a case falls back to template text and is flagged in the trace. `LLM_REDO_MODELS=gemma-4-26b-a4b-it,gemma-4-31b-it` re-asks the main model for rows a fallback model answered and keeps the earlier answer if the main model is still unavailable.
