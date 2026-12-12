"""Run the campaign-planning agent over the marketing requests and write output.csv.

Usage (from the repository root or code/):
    python3 code/main.py                       # 500 scored requests -> ./output.csv
    python3 code/main.py --split sample        # 37 sample requests -> code/runs/sample_output.csv
    python3 code/main.py --cases case_01,case_02 --no-llm

The model key is read from GEMINI_API_KEY (or injected by a proxy). LLM and vision responses are cached
in code/.llm_cache and code/.media_cache, so a rerun reproduces the same output without new calls.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from agent import llm  # noqa: E402
from agent.evidence import Evidence  # noqa: E402
from agent.plan import plan_case  # noqa: E402
from agent.store import Store  # noqa: E402

COLUMNS = ["case_id", "allocations_json", "unallocated_budget_usd", "decision_metrics_json",
           "creative_recommendations_json", "comparisons_json", "evidence_refs_json", "rationale"]


def to_csv_row(row: dict) -> dict:
    out = {}
    for k in COLUMNS:
        v = row[k]
        out[k] = json.dumps(v, ensure_ascii=False, separators=(",", ":")) if k.endswith("_json") else v
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["scored", "sample"], default="scored")
    ap.add_argument("--cases", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--no-llm", action="store_true")
    args = ap.parse_args()

    st = Store()
    ev = Evidence(st)
    if args.cases:
        ids = args.cases.split(",")
    else:
        ids = [c for c, r in st.requests.items() if r["_split"] == args.split]
    out_path = Path(args.out) if args.out else (HERE.parent / "output.csv" if args.split == "scored" and not args.cases
                                                else HERE / "runs" / f"{args.split}_output.csv")
    runs = HERE / "runs"
    runs.mkdir(exist_ok=True)
    t0 = time.time()
    results, traces = {}, {}

    def work(cid):
        try:
            return cid, *plan_case(ev, cid, use_llm=not args.no_llm)
        except Exception as e:  # never lose a row
            from agent.plan import plan_case as pc
            row, tr = pc(ev, cid, use_llm=False)
            tr["error"] = repr(e)[:400]
            return cid, row, tr

    with ThreadPoolExecutor(args.workers) as ex:
        for i, (cid, row, tr) in enumerate(ex.map(work, ids), 1):
            results[cid], traces[cid] = row, tr
            if i % 10 == 0 or i == len(ids):
                print(f"[{i}/{len(ids)}] {time.time()-t0:.0f}s usage={llm.usage_summary()}", flush=True)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        for cid in ids:
            w.writerow(to_csv_row(results[cid]))
    tag = args.split if not args.cases else "adhoc"
    (runs / f"{tag}_traces.jsonl").write_text("\n".join(json.dumps(traces[c], default=str) for c in ids))
    usage = {"split": tag, "requests": len(ids), "seconds": round(time.time() - t0, 1), "models": llm.usage_summary(),
             "fallback_rows": sum(1 for c in ids if traces[c].get("llm_error") or traces[c].get("error"))}
    (runs / f"{tag}_usage.json").write_text(json.dumps(usage, indent=2))
    print(json.dumps(usage, indent=2))
    print(f"wrote {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
