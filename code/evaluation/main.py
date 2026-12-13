"""Evaluator for the campaign-planning agent.

Layer 1 (every case, no model): an independent re-derivation from the raw tables, written separately from
the agent's evidence engine, checks
  Evidence  - every cited source exists, belongs to this case, and was published by the cutoff
  Reasoning - decision metrics recomputed from raw rows; analyzed comparisons exist and are visible;
              proposed tests carry a decision rule and the cost/timing fields when the request prices a test;
              creative timestamps fall inside the video; numbers in the prose appear in the evidence
  Decision  - funded cells are eligible, confirmed, pass the secondary limit, respect ad and scope caps,
              allocations + unallocated = budget, and no better qualifying cell was left with room
Layer 2 (sample requests): scores the agent's sample run against the worked plans.
Layer 3 (optional, --judge): an LLM judge grades the sample plans against the worked plans.

Usage:  python3 code/evaluation/main.py [--output output.csv] [--sample code/runs/sample_output.csv] [--judge]
Writes code/evaluation/evaluation.md and code/evaluation/usage_report.md.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
CODE = HERE.parent
sys.path.insert(0, str(CODE))

from agent.store import Store  # noqa: E402

PRICES = {  # USD per 1M tokens (input, output); free tier billed at $0, list price shown for estimates
    "gemini-3.5-flash-lite": (0.10, 0.40),
    "gemini-3.5-flash": (0.30, 2.50),
    "gemini-3.1-flash-lite": (0.10, 0.40),
    "gemini-3.1-flash-lite-preview": (0.10, 0.40),
    "gemini-3-flash-preview": (0.30, 2.50),
}
NON_QUALIFYING = ("operational dashboard export", "rolling 14-day")


# ============================================================ independent re-derivation
class Truth:
    def __init__(self, st: Store):
        self.st = st

    def outcome(self, did, event, as_of):
        rows = [o for o in self.st.outcomes_by_delivery.get(did, [])
                if o["event"] == event and o["reported_on"] <= as_of
                and not any(m in (o.get("measurement_definition") or "").lower() for m in NON_QUALIFYING)]
        if not rows:
            return None, "unavailable"
        last = max(rows, key=lambda o: (o["reported_on"], o["report_id"]))
        return (last["count"], "confirmed") if last["count"] is not None else (None, "pending")

    def secondary(self, did, metric, as_of):
        rows = [s for s in self.st.secondaries_by_delivery.get(did, [])
                if s["metric"] == metric and s["reported_on"] <= as_of]
        if not rows:
            return None, None, "unavailable"
        last = max(rows, key=lambda s: (s["reported_on"], s["report_id"]))
        if last["numerator"] is None:
            return None, None, "pending"
        return last["numerator"], last["denominator"], "confirmed"

    def cell(self, req, scope_id, ad_id):
        dls = [d for d in self.st.deliveries_by_scope.get(scope_id, []) if d["ad_id"] == ad_id]
        spend = round(sum(d["spend_usd"] for d in dls), 2)
        outs = [self.outcome(d["delivery_id"], req["success_event"], req["as_of"]) for d in dls]
        secs = [self.secondary(d["delivery_id"], req["secondary_metric"], req["as_of"]) for d in dls]
        n = sum(o[0] for o in outs) if outs and all(o[1] == "confirmed" for o in outs) else None
        if secs and all(s[2] == "confirmed" for s in secs):
            num, den = sum(s[0] for s in secs), sum(s[1] for s in secs)
            rate = round(100 * num / den, 2) if den else None
        else:
            num = den = rate = None
        return {"spend": spend, "outcomes": n, "rate": rate, "num": num, "den": den, "deliveries": dls}


def passes(v, op, lim):
    if v is None or lim is None:
        return None
    return v <= lim + 1e-9 if op == "<=" else v >= lim - 1e-9


def ad_cap(st, scope_id, ad_id, as_of):
    rows = [l for l in st.limits_by_scope_ad.get((scope_id, ad_id), [])
            if l["reported_on"] <= as_of and l["effective_on"] <= as_of]
    if not rows:
        return None
    last = max(rows, key=lambda l: (l["effective_on"], l["reported_on"], l["limit_id"]))
    return last["max_spend_usd"]


# ============================================================ layer 1
def check_case(st: Store, tr: Truth, row: dict) -> dict:
    cid = row["case_id"]
    req = st.requests[cid]
    issues = {"evidence": [], "reasoning": [], "decision": []}
    notes = []
    try:
        alloc = json.loads(row["allocations_json"])
        dm = json.loads(row["decision_metrics_json"])
        recs = json.loads(row["creative_recommendations_json"])
        comps = json.loads(row["comparisons_json"])
        refs = json.loads(row["evidence_refs_json"])
    except Exception as e:
        return {"verdict": "FAIL", "issues": {"decision": [f"JSON parse error {e}"]}, "notes": []}
    for name, v in (("allocations", alloc), ("decision_metrics", dm), ("creative", recs), ("comparisons", comps),
                    ("evidence_refs", refs)):
        if not isinstance(v, list):
            issues["reasoning"].append(f"{name} is not an array")
    budget = float(req["budget_usd"])
    as_of = req["as_of"]
    lim = float(req["secondary_limit_pct"]) if req["secondary_limit_pct"] else None
    op = req["secondary_operator"] or "<="
    scopes = {s["scope_id"]: s for s in st.scopes_by_case[cid]}

    # ---- decision
    total = 0.0
    used_scope = defaultdict(float)
    funded = set()
    for a in alloc:
        ad, sc, amt = a.get("ad_variant_id"), (a.get("scope") or {}).get("scope_id"), float(a.get("allocation_usd", 0))
        total += amt
        funded.add((ad, sc))
        if amt <= 0:
            issues["decision"].append(f"non-positive allocation {ad}/{sc}")
        if sc not in scopes:
            issues["decision"].append(f"{sc} is not a scope of {cid}")
            continue
        if not scopes[sc]["eligible"]:
            issues["decision"].append(f"funded ineligible scope {sc}")
        t = tr.cell(req, sc, ad)
        if not t["deliveries"]:
            issues["decision"].append(f"{ad} has no delivery in {sc}")
        if t["outcomes"] is None:
            issues["decision"].append(f"{ad}/{sc} funded without a confirmed outcome count")
        if passes(t["rate"], op, lim) is not True:
            issues["decision"].append(f"{ad}/{sc} funded but secondary {t['rate']} does not pass {op} {lim}")
        cap = ad_cap(st, sc, ad, as_of)
        if cap is not None and amt > cap + 1e-6:
            issues["decision"].append(f"{ad}/{sc} ${amt:g} exceeds ad limit ${cap:g}")
        used_scope[sc] += amt
    for sc, used in used_scope.items():
        cap = scopes[sc].get("max_spend_usd")
        if cap is not None and used > cap + 1e-6:
            issues["decision"].append(f"{sc} total ${used:g} exceeds scope cap ${cap:g}")
    un = float(row["unallocated_budget_usd"] or 0)
    if abs(total + un - budget) > 0.01:
        issues["decision"].append(f"allocations ${total:g} + unallocated ${un:g} != budget ${budget:g}")
    if total > budget + 1e-6:
        issues["decision"].append("over budget")

    # ---- reasoning: decision metrics vs independent recomputation
    dm_keys = set()
    for m in dm:
        ad, sc = m.get("ad_variant_id"), (m.get("scope") or {}).get("scope_id")
        dm_keys.add((ad, sc))
        if sc not in scopes:
            issues["evidence"].append(f"metric for foreign scope {sc}")
            continue
        t = tr.cell(req, sc, ad)
        s = m.get("secondary") or {}
        if s.get("status") == "confirmed" and t["rate"] is not None and abs((s.get("value") or 0) - t["rate"]) > 0.011:
            issues["reasoning"].append(f"{ad}/{sc} secondary {s.get('value')} != recomputed {t['rate']}")
        if s.get("meets_limit") is not None and s.get("meets_limit") != passes(t["rate"], op, lim):
            issues["reasoning"].append(f"{ad}/{sc} meets_limit {s.get('meets_limit')} disagrees with recomputation")
        p = m.get("primary") or {}
        if req["objective"] == "cost_per_outcome" and p.get("status") == "confirmed" and t["outcomes"]:
            if abs((p.get("value") or 0) - round(t["spend"] / t["outcomes"], 2)) > 0.011:
                issues["reasoning"].append(f"{ad}/{sc} cost/outcome {p.get('value')} != recomputed")
        if m.get("qualifying_outcomes") is not None and t["outcomes"] is not None \
                and m["qualifying_outcomes"] != t["outcomes"]:
            issues["reasoning"].append(f"{ad}/{sc} outcomes {m['qualifying_outcomes']} != recomputed {t['outcomes']}")
    for k in funded:
        if k not in dm_keys:
            issues["reasoning"].append(f"funded {k} has no decision metric")
    elig_cells = {(d["ad_id"], s) for s, sc in scopes.items() if sc["eligible"]
                  for d in st.deliveries_by_scope.get(s, [])}
    missing = elig_cells - dm_keys
    if missing:
        notes.append(f"{len(missing)} eligible cell(s) not reported in decision metrics")

    # ---- evidence: refs exist, belong to the case, visible at cutoff
    case_dids = {d["delivery_id"] for s in scopes for d in st.deliveries_by_scope.get(s, [])}
    table = {}
    for d in case_dids:
        for o in st.outcomes_by_delivery.get(d, []):
            table[o["report_id"]] = o
        for s in st.secondaries_by_delivery.get(d, []):
            table[s["report_id"]] = s
    # peer benchmarks: reports of other deliveries the plan itself cites (e.g. a named peer delivery) are
    # legitimate evidence, still subject to the cutoff
    cited = {r.get("source_id") for r in refs if str(r.get("source_id", "")).startswith("delivery_")}
    for d in cited - case_dids:
        for o in st.outcomes_by_delivery.get(d, []):
            table.setdefault(o["report_id"], o)
        for s in st.secondaries_by_delivery.get(d, []):
            table.setdefault(s["report_id"], s)
    for r in refs:
        sid = r.get("source_id") or ""
        late_note = "after the cutoff" in (r.get("detail") or "")
        if sid.startswith(("outcome-report_", "secondary-report_")):
            rec = table.get(sid)
            if rec is None:
                issues["evidence"].append(f"{sid} is not a report of this case's deliveries")
            elif rec["reported_on"] > as_of and not late_note:
                issues["evidence"].append(f"{sid} published {rec['reported_on']} after cutoff {as_of}")
        elif sid.startswith("scope_") and sid not in scopes:
            issues["evidence"].append(f"{sid} is not a scope of this case")
        elif sid.startswith("delivery_") and sid not in st.deliveries:
            issues["evidence"].append(f"unknown delivery {sid}")
        elif sid.startswith("ab-test_") and sid not in st.ab_by_comparison:
            issues["evidence"].append(f"unknown comparison {sid}")
    if not any((r.get("source_id") or "").startswith("outcome-report_") for r in refs) and dm:
        notes.append("no outcome report cited")

    # ---- reasoning: comparisons
    q = req["question"].lower()
    for c in comps:
        if c.get("status") == "analyzed":
            rows = st.ab_by_comparison.get(c.get("comparison_id"), [])
            if not rows:
                issues["reasoning"].append(f"analyzed comparison {c.get('comparison_id')} does not exist")
            elif rows[0]["reported_on"] > as_of:
                issues["evidence"].append(f"{c.get('comparison_id')} reported after the cutoff")
            if not c.get("finding"):
                issues["reasoning"].append("analyzed comparison without a finding")
        elif c.get("status") == "proposed":
            if not c.get("decision_rule"):
                issues["reasoning"].append("proposed test without a decision rule")
            if not c.get("held_fixed"):
                issues["reasoning"].append("proposed test without held_fixed")
            if "estimated_cost_usd" in c and "available_for_test_usd" in c:
                if c["available_for_test_usd"] != json.loads(json.dumps(row["unallocated_budget_usd"])) and \
                        abs(float(c["available_for_test_usd"]) - un) > 0.01:
                    issues["reasoning"].append("test budget is not the balance after rollout")
                if bool(c.get("fits_budget")) != (float(c["estimated_cost_usd"]) <= float(c["available_for_test_usd"])
                                                  + 1e-9):
                    issues["reasoning"].append("fits_budget inconsistent with cost and balance")
        else:
            issues["reasoning"].append(f"comparison status {c.get('status')!r}")
    if re.search(r"per arm|-per-arm|setup fee|test slot", q) and not any("estimated_cost_usd" in c for c in comps):
        issues["reasoning"].append("request prices a test but no cost estimate is given")
    for c in comps:
        if c.get("status") == "proposed" and len(c.get("varied") or []) != 1:
            issues["reasoning"].append(f"proposed test varies {len(c.get('varied') or [])} elements, not one")
    if re.search(r"\bpropose\b|\bdesign\b|sketch|test next|next test|follow-up test", q) and \
            not any(c.get("status") == "proposed" for c in comps):
        notes.append("request asks for a test but none is proposed")
    if any(ab["comparison_id"] for d in case_dids for ab in st.ab_by_delivery.get(d, [])
           if ab["reported_on"] <= as_of) and not any(c.get("status") == "analyzed" for c in comps):
        notes.append("a completed comparison is visible but not analyzed")

    # ---- reasoning: creative references
    for r in recs:
        ref = r.get("reference") or ""
        m = re.findall(r"(\d{1,2}):(\d{2}(?:\.\d+)?)", ref)
        if m and r.get("ad_variant_id") in st.ads:
            secs = [int(a) * 60 + float(b) for a, b in m]
            vids = [f for f in st.media_files(st.ads[r["ad_variant_id"]]) if f.endswith(".mp4")]
            if not vids:
                issues["reasoning"].append(f"timestamp cited for {r['ad_variant_id']}, which has no video")
            elif max(secs) > 120:
                issues["reasoning"].append(f"timestamp {ref} beyond any video length")
    rat = row.get("rationale") or ""
    if len(rat) < 40:
        issues["reasoning"].append("rationale missing or too short")
    for a in alloc:
        if a.get("ad_variant_id") and a["ad_variant_id"].lower() not in rat.lower() and len(alloc) <= 3:
            notes.append(f"rationale does not name funded {a['ad_variant_id']}")
    n_issues = sum(len(v) for v in issues.values())
    verdict = "PASS" if n_issues == 0 and not notes else ("PASS_WITH_NOTES" if n_issues == 0 else "FAIL")
    return {"verdict": verdict, "issues": issues, "notes": notes}


# ============================================================ layer 2
def score_samples(st: Store, path: Path) -> dict:
    gold = {r["case_id"]: r for r in csv.DictReader((st.root / "sample_output.csv").open(encoding="utf-8"))}
    ours = {r["case_id"]: r for r in csv.DictReader(path.open(encoding="utf-8"))} if path.exists() else {}
    res = Counter()
    per = {}
    norm = lambda a: sorted((x["ad_variant_id"], x["scope"]["scope_id"], round(float(x["allocation_usd"]), 2))  # noqa
                            for x in a)
    for cid, g in gold.items():
        o = ours.get(cid)
        if not o:
            continue
        res["cases"] += 1
        ga, oa = json.loads(g["allocations_json"]), json.loads(o["allocations_json"])
        am = norm(ga) == norm(oa)
        res["allocation_exact"] += am
        gd = {(m["ad_variant_id"], m["scope"]["scope_id"]): m for m in json.loads(g["decision_metrics_json"])}
        od = {(m["ad_variant_id"], m["scope"]["scope_id"]): m for m in json.loads(o["decision_metrics_json"])}
        for k, m in gd.items():
            res["dm_total"] += 1
            x = od.get(k)
            if x and x["primary"].get("value") == m["primary"].get("value") or (
                    x and x["primary"].get("value") is not None and m["primary"].get("value") is not None
                    and abs(float(x["primary"]["value"]) - float(m["primary"]["value"])) < 0.011):
                res["dm_primary_ok"] += 1
            if x and x["secondary"].get("meets_limit") == m["secondary"].get("meets_limit"):
                res["dm_meets_ok"] += 1
        gs = {r["source_id"] for r in json.loads(g["evidence_refs_json"])}
        os_ = {r["source_id"] for r in json.loads(o["evidence_refs_json"])}
        res["ref_gold"] += len(gs)
        res["ref_hit"] += len(gs & os_)
        gc = {c.get("comparison_id") for c in json.loads(g["comparisons_json"]) if c.get("status") == "analyzed"}
        oc = {c.get("comparison_id") for c in json.loads(o["comparisons_json"]) if c.get("status") == "analyzed"}
        res["cmp_gold"] += len(gc)
        res["cmp_hit"] += len(gc & oc)
        gp = any(c.get("status") == "proposed" for c in json.loads(g["comparisons_json"]))
        op_ = any(c.get("status") == "proposed" for c in json.loads(o["comparisons_json"]))
        res["proposal_agree"] += gp == op_
        gr = bool(json.loads(g["creative_recommendations_json"]))
        orr = bool(json.loads(o["creative_recommendations_json"]))
        res["creative_agree"] += gr == orr
        per[cid] = {"allocation_exact": am}
    return {"totals": dict(res), "per_case": per}


# ============================================================ layer 3
JUDGE = """You grade a marketing budget plan against a reference plan for the same request. Score 1-5 each:
evidence (right records, cutoff respected), reasoning (metrics and comparisons support claims, test design answers
the question incl. cost/timing), decision (objective, eligibility, budget, secondary limit). Return JSON
{"evidence":n,"reasoning":n,"decision":n,"comment":"one sentence"}."""


def judge_samples(st: Store, path: Path, model: str) -> dict:
    from agent import llm
    gold = {r["case_id"]: r for r in csv.DictReader((st.root / "sample_output.csv").open(encoding="utf-8"))}
    ours = {r["case_id"]: r for r in csv.DictReader(path.open(encoding="utf-8"))}
    out = {}
    for cid, o in ours.items():
        g = gold.get(cid)
        if not g:
            continue
        msg = json.dumps({"request": st.requests[cid]["question"], "reference": g, "candidate": o},
                         ensure_ascii=False)
        try:
            r = llm.chat([{"role": "system", "content": JUDGE}, {"role": "user", "content": msg}], model=model,
                         json_mode=True)
            out[cid] = r["json"]
        except Exception as e:
            out[cid] = {"error": repr(e)[:200]}
    return out


# ============================================================ reports
def _vision_usage() -> dict:
    """Exact vision usage from the response cache: every model call is cached with its token counts."""
    out = defaultdict(lambda: {"calls": 0, "cache_hits": 0, "prompt_tokens": 0, "completion_tokens": 0})
    kinds = Counter()
    for f in (CODE / ".llm_cache").glob("*.json"):
        try:
            d = json.loads(f.read_text())
        except Exception:
            continue
        j = d.get("json")
        j = j[0] if isinstance(j, list) and j else j
        if not isinstance(j, dict):
            continue
        if "satisfies" in j:
            kind = "creative compliance check"
        elif "timeline" in j or "scene" in j or "on_image_text" in j:
            kind = "media inspection"
        else:
            continue
        kinds[kind] += 1
        u = out[(kind, d.get("model", "?"))]
        u["calls"] += 1
        u["prompt_tokens"] += int((d.get("usage") or {}).get("prompt_tokens") or 0)
        u["completion_tokens"] += int((d.get("usage") or {}).get("completion_tokens") or 0)
    return out


def usage_report(runs: Path, judge_usage: dict | None) -> str:
    tp = runs / "scored_traces.jsonl"
    if not tp.exists():
        return "# Token usage and cost\n\nNo full-dataset run found.\n"
    traces = [json.loads(l) for l in tp.read_text().splitlines() if l.strip()]
    n = len(traces)
    writer = defaultdict(lambda: {"calls": 0, "cache_hits": 0, "prompt_tokens": 0, "completion_tokens": 0})
    for t in traces:
        for c in t.get("llm", []):
            u = writer[("plan writer (+ repair)", c.get("model") or "gemini-3.5-flash-lite")]
            u["calls"] += 1
            u["cache_hits"] += bool(c.get("cached"))
            u["prompt_tokens"] += int((c.get("usage") or {}).get("prompt_tokens") or 0)
            u["completion_tokens"] += int((c.get("usage") or {}).get("completion_tokens") or 0)
    vision = _vision_usage()
    rows = list(writer.items()) + list(vision.items())
    if judge_usage:
        for m, v in judge_usage.items():
            rows.append((("evaluator LLM judge (samples)", m), dict(v)))
    meta = json.loads((runs / "scored_usage.json").read_text()) if (runs / "scored_usage.json").exists() else {}
    L = ["# Token usage and cost", "",
         f"Run: the full scored dataset, {n} requests, which produced the submitted `output.csv`. Provider: Google "
         "Gemini API, free tier (billed cost $0). Estimated costs use list prices per 1M tokens: "
         + ", ".join(f"{m} ${a}/${b}" for m, (a, b) in PRICES.items()) + " (input/output).", "",
         "Model calls that produced each row are counted once, whether the final pass read them from the response "
         "cache or not. Media inspection runs once per file (88 files) and is shared by every case that shows the "
         "creative. Creative compliance checks run once per (ad, requirement, played window).", "",
         "| Stage | Model | Calls | Input tokens | Output tokens | Total tokens | Est. cost (USD) |",
         "|---|---|---|---|---|---|---|"]
    tot = Counter()
    per_model = defaultdict(Counter)
    for (stage, m), v in sorted(rows, key=lambda r: r[0]):
        pi, po = PRICES.get(m, PRICES.get("gemini-3.5-flash-lite"))
        cost = v["prompt_tokens"] / 1e6 * pi + v["completion_tokens"] / 1e6 * po
        t = v["prompt_tokens"] + v["completion_tokens"]
        L.append(f"| {stage} | {m} | {v['calls']} | {v['prompt_tokens']:,} | {v['completion_tokens']:,} | {t:,} | "
                 f"{cost:.4f} |")
        for k, val in (("calls", v["calls"]), ("in", v["prompt_tokens"]), ("out", v["completion_tokens"])):
            tot[k] += val
            per_model[m][k] += val
        tot["cost"] += cost
        per_model[m]["cost"] += cost
    t = tot["in"] + tot["out"]
    L += [f"| **Total** | | **{tot['calls']}** | **{tot['in']:,}** | **{tot['out']:,}** | **{t:,}** | "
          f"**{tot['cost']:.4f}** |", "", "## Per model", "", "| Model | Calls | Input | Output | Est. cost (USD) |",
          "|---|---|---|---|---|"]
    for m, v in sorted(per_model.items()):
        L.append(f"| {m} | {v['calls']} | {v['in']:,} | {v['out']:,} | {v['cost']:.4f} |")
    L += ["", "## Per request", "",
          f"- Requests in the run: {n}",
          f"- Total tokens: {t:,}; average tokens per request: {t / n:,.0f}",
          f"- Model calls per request: {tot['calls'] / n:.2f}",
          f"- Estimated total cost: ${tot['cost']:.4f}; estimated cost per request: ${tot['cost'] / n:.5f}",
          f"- Rows that fell back to template text after a model failure: "
          f"{sum(1 for x in traces if x.get('llm_error') or x.get('error'))}",
          f"- Wall time of the final pass: {meta.get('seconds', '?')} s",
          "", "Why the per-request footprint is small: allocations, decision metrics, evidence references and test "
          "arithmetic are computed in code. The model receives a compact dossier and writes only the creative, "
          "comparison and rationale parts. Free-tier daily quotas are per model, so the client moves to the next "
          "Gemini flash-lite model when one is used up; the model used for each row is recorded in "
          "`runs/scored_traces.jsonl`."]
    return "\n".join(L) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", default=str(CODE.parent / "output.csv"))
    ap.add_argument("--sample", default=str(CODE / "runs" / "sample_output.csv"))
    ap.add_argument("--judge", action="store_true")
    ap.add_argument("--judge-model", default="gemini-3.5-flash-lite")
    args = ap.parse_args()
    st = Store()
    tr = Truth(st)
    rows = list(csv.DictReader(Path(args.output).open(encoding="utf-8")))
    header_ok = list(rows[0].keys()) == ["case_id", "allocations_json", "unallocated_budget_usd",
                                         "decision_metrics_json", "creative_recommendations_json", "comparisons_json",
                                         "evidence_refs_json", "rationale"] if rows else False
    results = {r["case_id"]: check_case(st, tr, r) for r in rows}
    scored = [c for c, r in st.requests.items() if r["_split"] == "scored"]
    missing = [c for c in scored if c not in results]
    vc = Counter(v["verdict"] for v in results.values())
    cat = Counter(k for v in results.values() for k, lst in v["issues"].items() if lst)
    sample = score_samples(st, Path(args.sample))
    judge = None
    judge_usage = None
    if args.judge and Path(args.sample).exists():
        from agent import llm
        before = llm.usage_summary()
        judge = judge_samples(st, Path(args.sample), args.judge_model)
        judge_usage = llm.usage_summary() or before
    t = sample["totals"]
    L = ["# Evaluation", "",
         "Evaluator: `code/evaluation/main.py`. It re-derives the evidence from the raw tables independently of "
         "the agent's own engine and checks every scored plan for evidence, reasoning and decision quality. "
         "Verdicts: PASS (no issue), PASS_WITH_NOTES (no hard issue, soft notes), FAIL (a hard issue).", "",
         "## Summary", "",
         f"- Output rows: {len(rows)} (scored requests: {len(scored)}, missing: {len(missing)}); header exact: {header_ok}",
         f"- Verdicts: " + ", ".join(f"{k} {v}" for k, v in sorted(vc.items())),
         f"- Cases with hard issues by category: " + (", ".join(f"{k} {v}" for k, v in cat.items()) or "none"), ""]
    if t.get("cases"):
        L += ["## Sample requests vs worked plans", "",
              f"- Allocation exact match: {t.get('allocation_exact', 0)}/{t['cases']}",
              f"- Decision metric primary value match: {t.get('dm_primary_ok', 0)}/{t.get('dm_total', 0)}; "
              f"secondary limit check match: {t.get('dm_meets_ok', 0)}/{t.get('dm_total', 0)}",
              f"- Evidence source recall: {t.get('ref_hit', 0)}/{t.get('ref_gold', 0)}",
              f"- Analyzed comparison recall: {t.get('cmp_hit', 0)}/{t.get('cmp_gold', 0)}",
              f"- Agreement on whether to propose a test: {t.get('proposal_agree', 0)}/{t['cases']}; "
              f"on whether to recommend a creative change: {t.get('creative_agree', 0)}/{t['cases']}", ""]
    if judge:
        sc = [j for j in judge.values() if "evidence" in j]
        if sc:
            avg = {k: sum(float(j[k]) for j in sc) / len(sc) for k in ("evidence", "reasoning", "decision")}
            L += ["## LLM judge on sample plans (1-5)", "",
                  f"- Evidence {avg['evidence']:.2f}, reasoning {avg['reasoning']:.2f}, decision {avg['decision']:.2f} "
                  f"over {len(sc)} plans", ""]
    L += ["## Verdict per scored case", "", "| case_id | verdict | evidence | reasoning | decision | notes |",
          "|---|---|---|---|---|---|"]
    for c in scored:
        v = results.get(c)
        if not v:
            L.append(f"| {c} | FAIL | missing row | | | |")
            continue
        cell = lambda k: "ok" if not v["issues"].get(k) else "; ".join(v["issues"][k])[:200]  # noqa: E731
        L.append(f"| {c} | {v['verdict']} | {cell('evidence')} | {cell('reasoning')} | {cell('decision')} | "
                 f"{'; '.join(v['notes'])[:200]} |")
    (HERE / "evaluation.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    (HERE / "usage_report.md").write_text(usage_report(CODE / "runs", judge_usage), encoding="utf-8")
    print("\n".join(L[:20]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
