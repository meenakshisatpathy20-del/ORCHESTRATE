"""Case planner: evidence -> constraints -> money -> written plan -> verified row.

Pipeline for one case
  1. Evidence engine builds per-(scope, ad) cells visible at the cutoff (evidence.py).
  2. Request terms are read from the question and the signed limit notes (block quotes, signed
     contributions, minimum outcomes, test prices and timing).
  3. Creative requirements written into spend limits are checked by a vision model against the
     footage that actually played, or the crop that was cleared (media.compliance_check).
  4. The allocator does the money (greedy by efficiency within caps, or one indivisible block).
  5. Trap radar + counterfactual thresholds + comparisons + creative timelines go into a compact
     dossier; one LLM call writes creative recommendations, comparisons and the rationale.
  6. A verifier checks schema, IDs and every number in the prose against the dossier; one repair
     call is made if it fails. Decision metrics and evidence refs are produced deterministically.
"""
from __future__ import annotations

import json
import math
import re
from datetime import date

from . import llm
from .allocator import allocate, project_block, test_feasibility
from .evidence import Evidence, r2
from .traps import counterfactuals, detect

WRITER_MODEL = "gemini-3.5-flash-lite"
ASKS_TEST_OR_CREATIVE = re.compile(
    r"\b(propos\w*|design(?!ated)\w*|sketch\w*|draft\w* a (controlled )?test|recommend a (single )?\w* ?edit|"
    r"write a testable|test next|next test|follow-up test|what to test|test a cut|opening edit|new creative|"
    r"creative brief|copy experiment|controlled (next )?test|useful next test|how would you test|single creative edit|"
    r"borrow that angle|next edit|a test for|an? (?:A/B|text-only A/B) test|comparison that tests|test (?:plan|idea)|"
    r"suggest (?:one|an?|a single) (?:idea|edit|change|test|creative)|idea from the peer|engagement target|"
    r"recommend a comparison|what to make|new (?:ad|creative|cut|version)|creative test|next creative)",
    re.I)
WORDNUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7}
MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                       "september", "october", "november", "december"], 1)}


# ====================================================================== request terms
def _money(s):
    return float(s.replace(",", ""))


def _date_in(text: str, year: int) -> str | None:
    m = re.search(r"(20\d\d-\d\d-\d\d)", text)
    if m:
        return m.group(1)
    m = re.search(r"\b(" + "|".join(MONTHS) + r")\s+(\d{1,2})\b", text, re.I)
    if m:
        return date(year, MONTHS[m.group(1).lower()], int(m.group(2))).isoformat()
    return None


def read_terms(ev: Evidence, case_id: str, cells: list[dict]) -> dict:
    c = ev.case_context(case_id)
    q = c["question"]
    year = int(c["as_of"][:4])
    elig = [x for x in cells if x["eligible"]]
    reasons = {x["ad_id"]: (x["ad_limit"].get("reason") or "") for x in elig}
    t: dict = {"min_outcomes": None, "mode": "greedy", "contribution": {}, "block_price": {}, "test": []}
    m = re.search(r"at least (\d+) confirmed outcomes", q)
    if m:
        t["min_outcomes"] = int(m.group(1))
    if re.search(r"at most one complete block|full-budget alternatives|Use at most one|one more \$\d+ block|"
                 r"book just one|can take one .* booking|reserved one .* block", q, re.I):
        t["mode"] = "single_block"
    # signed contributions
    for amt, ad in re.findall(r"\$(\d+(?:\.\d+)?)(?: per qualifying \w+)? for (ad_\d+)", q):
        t["contribution"][ad] = _money(amt)
    for ad, rs in reasons.items():
        m = re.search(r"Contribution is \$(\d+(?:\.\d+)?) per qualifying", rs)
        if m:
            t["contribution"][ad] = _money(m.group(1))
        m = re.search(r"\$(\d+(?:\.\d+)?) total, one market and ad|full \$(\d+(?:\.\d+)?) booking", rs)
        if m:
            t["block_price"][ad] = _money(m.group(1) or m.group(2))
    # test terms: request text + any signed note that carries them
    src = " ".join([q] + [r for r in reasons.values() if re.search(r"per arm|each arm|setup", r, re.I)])
    opts = re.findall(r"(\w+) costs \$(\d+(?:\.\d+)?) total, needs (\d+)(?: assigned users)? per arm, "
                      r"(?:has (\d+) available per arm in total, and delivers (\d+) per arm per day|"
                      r"can deliver (\d+) per arm per day, and has (\d+) approved unique users per arm)", src)
    start = None
    m = re.search(r"(?:test slot is|begins|Start|starts?(?: on)?)\s+((?:20\d\d-\d\d-\d\d)|(?:" +
                  "|".join(MONTHS) + r")\s+\d{1,2})", src, re.I)
    if m:
        start = _date_in(m.group(1), year)
    m = re.search(r"Allow (\w+) (?:more )?days? after delivery", src, re.I)
    review = (WORDNUM.get(m.group(1).lower()) or int(m.group(1))) if m and (
        m.group(1).isdigit() or m.group(1).lower() in WORDNUM) else 0
    m = re.search(r"(?:the )?(" + "|".join(MONTHS) + r")\s+(\d{1,2}) result deadline|result (?:is )?needed by "
                  r"(\S+ \d{1,2})|review date (?:is )?(\S+ \d{1,2})", q, re.I)
    readout = None
    if m:
        readout = _date_in(" ".join(g for g in m.groups() if g), year)
    for name, cost, need, avail1, perday1, perday2, avail2 in opts:
        t["test"].append({"option": name, "total_cost_usd": _money(cost), "users_per_arm": int(need),
                          "available_per_arm": int(avail1 or avail2), "per_day_per_arm": int(perday1 or perday2),
                          "start_date": start, "review_days": review, "readout_date": readout})
    if not opts:
        per_arm = None
        m = re.search(r"\$(\d+(?:\.\d+)?)(?: of media)? (?:for each|per|each) arm|media floor is \$(\d+(?:\.\d+)?) "
                      r"for each arm|Media is \$(\d+(?:\.\d+)?) per arm|experiment at \$(\d+(?:\.\d+)?) of media for "
                      r"each arm|at least \$(\d+(?:\.\d+)?) of media per arm|\$(\d+(?:\.\d+)?)-per-arm", src, re.I)
        if m:
            per_arm = _money(next(g for g in m.groups() if g))
        if per_arm is not None:
            setup = 0.0
            m = re.search(r"one-time \$(\d+(?:\.\d+)?) setup|setup (?:fee )?(?:is )?\$(\d+(?:\.\d+)?)|"
                          r"\$(\d+(?:\.\d+)?) (?:one-time )?setup|readout setup is \$(\d+(?:\.\d+)?)", src, re.I)
            if m:
                setup = _money(next(g for g in m.groups() if g))
            need = re.search(r"(\d+) (?:distinct |unique )?eligible (?:recipients|people) per arm|book (\d+) distinct|"
                             r"takes (\d+) unique eligible people per arm", src)
            avail = re.search(r"(\d+) available per arm", src)
            perday = re.search(r"(\d+) assigned per arm per day|assign (\d+) per arm each day|(\d+) per arm per day",
                               src)
            g = lambda mm: int(next(x for x in mm.groups() if x)) if mm else None  # noqa: E731
            t["test"].append({"option": "requested test", "per_arm_usd": per_arm, "setup_fee_usd": setup,
                              "users_per_arm": g(need), "available_per_arm": g(avail), "per_day_per_arm": g(perday),
                              "start_date": start, "review_days": review, "readout_date": readout})
    return t


def apply_signed_contribution(c: dict, cells: list[dict], terms: dict) -> None:
    """Net value uses the signed per-outcome contribution (minus any per-order incentive) when the
    request gives one per ad instead of a single outcome value."""
    if c["objective"] != "net_value":
        return
    for x in cells:
        contrib = terms["contribution"].get(x["ad_id"])
        if contrib is None or x["qualifying_outcomes"] is None:
            continue
        unit = contrib - (c["incentive"] or 0)
        net = r2(x["qualifying_outcomes"] * unit - x["spend_usd"])
        x["primary"] = {"name": "net_value", "value": net, "unit": "USD", "status": "confirmed"}
        x["efficiency"] = net / x["spend_usd"] if x["spend_usd"] else None
        x["contribution_per_outcome"] = contrib


# ====================================================================== creative checks
def creative_checks(ev: Evidence, case_id: str, cells: list[dict], use_vlm: bool = True) -> list[dict]:
    from .media import compliance_check
    from .traps import _is_creative_rule
    out = []
    for x in cells:
        rs = x["ad_limit"].get("reason") or ""
        if not (x["eligible"] and rs and _is_creative_rule(rs) and x["binding_cap_usd"]):
            continue
        if re.search(r"Signed indivisible booking|Contribution is \$|per arm|each arm", rs):
            continue
        win = None
        for did in x["deliveries"]:
            v = ev.video_segments(did)
            if v.get("played_window_ms"):
                win = v["played_window_ms"]
        if not use_vlm:
            continue
        try:
            r = compliance_check(ev.s, x["ad_id"], rs, win,
                                 scope_note=f"Placement: {x['region']}, {x['country']}.")
        except Exception as e:  # keep going; the verdict stays unknown
            r = {"ad_id": x["ad_id"], "satisfies": None, "reason": f"check failed: {e}"[:200]}
        r.update(scope_id=x["scope_id"], limit_id=x["ad_limit"].get("limit_id"))
        out.append(r)
    return out


# ====================================================================== money
def plan_money(ev: Evidence, case_id: str, cells: list[dict], terms: dict, checks: list[dict]) -> dict:
    c = ev.case_context(case_id)
    exclude = {(k["ad_id"], k["scope_id"]) for k in checks if k.get("satisfies") is False}
    if terms["mode"] == "single_block":
        options = []
        for x in cells:
            if not x["eligible"] or (x["ad_id"], x["scope_id"]) in exclude:
                continue
            price = terms["block_price"].get(x["ad_id"]) or x["binding_cap_usd"] or c["budget"]
            price = min(price, c["budget"])
            ok = x["secondary"]["meets_limit"] is True and x["primary"]["status"] == "confirmed"
            proj = project_block(price, x["spend_usd"], x["qualifying_outcomes"] or 0) if ok else None
            o = {"ad_id": x["ad_id"], "scope_id": x["scope_id"], "price_usd": price, "projected_outcomes": proj,
                 "qualifies": ok, "hist_spend_usd": x["spend_usd"], "hist_outcomes": x["qualifying_outcomes"]}
            if c["objective"] == "net_value":
                contrib = terms["contribution"].get(x["ad_id"], c["outcome_value"])
                if contrib is not None and proj is not None:
                    unit = contrib - (c["incentive"] or 0)
                    o.update(contribution_per_outcome=contrib, incentive=c["incentive"] or 0,
                             projected_net_value_usd=r2(proj * unit - price))
                o["score"] = o.get("projected_net_value_usd")
            else:
                o["score"] = proj
            options.append(o)
        good = [o for o in options if o["qualifies"] and o["score"] is not None
                and (c["objective"] != "net_value" or o["score"] > 0)]
        good.sort(key=lambda o: (o["score"], -o["price_usd"]), reverse=True)
        allocs = []
        if good:
            b = good[0]
            allocs = [{"ad_variant_id": b["ad_id"], "scope": {"scope_id": b["scope_id"]},
                       "allocation_usd": int(b["price_usd"]) if float(b["price_usd"]).is_integer() else b["price_usd"]}]
        total = sum(a["allocation_usd"] for a in allocs)
        un = r2(c["budget"] - total)
        return {"allocations": allocs, "unallocated_budget_usd": int(un) if float(un).is_integer() else un,
                "skipped": [], "block_options": options, "mode": "single_block"}
    a = allocate(cells, c["budget"], c["objective"], min_outcomes=terms["min_outcomes"], exclude=exclude)
    a["mode"] = "greedy"
    return a


def plan_tests(terms: dict, available: float) -> list[dict]:
    res = []
    for t in terms["test"]:
        if "total_cost_usd" in t:
            f = test_feasibility(per_arm_usd=t["total_cost_usd"] / 2, available_usd=available,
                                 start_date=t["start_date"], users_per_arm=t["users_per_arm"],
                                 per_day_per_arm=t["per_day_per_arm"], available_per_arm=t["available_per_arm"],
                                 settle_days=t["review_days"], readout_date=t["readout_date"])
        else:
            f = test_feasibility(per_arm_usd=t["per_arm_usd"], setup_fee_usd=t["setup_fee_usd"],
                                 available_usd=available, start_date=t["start_date"], users_per_arm=t["users_per_arm"],
                                 per_day_per_arm=t["per_day_per_arm"], available_per_arm=t["available_per_arm"],
                                 settle_days=t["review_days"], readout_date=t["readout_date"])
            f["per_arm_usd"] = t["per_arm_usd"]
            if t["setup_fee_usd"]:
                f["setup_fee_usd"] = t["setup_fee_usd"]
        if t.get("users_per_arm"):
            f["users_per_arm"] = t["users_per_arm"]
        if t.get("available_per_arm") is not None:
            f["available_per_arm"] = t["available_per_arm"]
        if not t.get("readout_date"):
            f.pop("fits_deadline", None)
        f["option"] = t["option"]
        res.append(f)
    return res


# ====================================================================== deterministic columns
def decision_metrics(cells: list[dict], money: dict) -> list[dict]:
    blocks = {(o["ad_id"], o["scope_id"]): o for o in money.get("block_options", [])}
    out = []
    for x in cells:
        if not x["eligible"]:
            continue
        p = dict(x["primary"])
        s = {k: x["secondary"][k] for k in ("name", "value", "unit", "status", "operator", "limit", "meets_limit")}
        row = {"ad_variant_id": x["ad_id"], "scope": {"scope_id": x["scope_id"]},
               "spend_usd": x["spend_usd"], "qualifying_outcomes": x["qualifying_outcomes"],
               "primary": p, "secondary": s}
        if x["secondary"]["denominator"] is not None and x["secondary"]["numerator"] is not None:
            row["secondary_counts"] = {"numerator": x["secondary"]["numerator"],
                                       "denominator": x["secondary"]["denominator"]}
        b = blocks.get((x["ad_id"], x["scope_id"]))
        if b:
            row["projection"] = {k: b[k] for k in ("price_usd", "projected_outcomes", "projected_net_value_usd")
                                 if k in b}
            row["projection"]["status"] = "projected"
        if x["pending_settles_on"]:
            row["pending_settles_on"] = x["pending_settles_on"][0]
        out.append(row)
    return out


def _scope_desc(s):
    return f"{s['region']}, {s['audience']}, {s['platform']} {s['channel']}, {s['device']}/{s['os']}, {s['language']}"


def evidence_refs(ev: Evidence, case_id: str, cells: list[dict], money: dict, traps: list[dict],
                  checks: list[dict], recs: list[dict] | None = None, hints: list[dict] | None = None,
                  comps: list[dict] | None = None) -> list[dict]:
    c = ev.case_context(case_id)
    refs = [{"source_id": case_id, "detail": f"Budget ${c['budget']:g}, objective {c['objective']}, "
             f"{c['sec_metric']} {c['sec_op']} {c['sec_limit']:g}%, evidence cutoff {c['as_of']}, "
             f"decision deadline {c['deadline']}."}]
    funded = {(a["ad_variant_id"], a["scope"]["scope_id"]) for a in money["allocations"]}
    seen_scope = set()
    for x in cells:
        if not x["eligible"]:
            continue
        s = ev.s.scopes[x["scope_id"]]
        if x["scope_id"] not in seen_scope:
            seen_scope.add(x["scope_id"])
            cap = f" Spend cap ${s['max_spend_usd']:g}." if s.get("max_spend_usd") is not None else ""
            refs.append({"source_id": x["scope_id"], "detail": f"Eligible placement: {_scope_desc(s)}.{cap}"})
        for o in x["outcome_reports"]:
            if o["report_id"]:
                det = (f"{x['ad_id']} in {x['region']}: {o['count']} qualifying outcomes ({o['delivery_id']})"
                       if o["status"] == "confirmed" else
                       f"{x['ad_id']} in {x['region']}: qualifying outcomes pending, expected {o['settles_on']}")
                refs.append({"source_id": o["report_id"], "detail": det})
        for sr in x["secondary_reports"]:
            if sr.get("report_id"):
                det = (f"{x['ad_id']} in {x['region']}: {sr['numerator']} of {sr['denominator']} "
                       f"({c['sec_metric']}) over {sr['window_days']} days"
                       if sr["status"] == "confirmed" else
                       f"{x['ad_id']} in {x['region']}: {c['sec_metric']} pending, expected {sr.get('settles_on')}")
                refs.append({"source_id": sr["report_id"], "detail": det})
        lim = x["ad_limit"]
        if lim.get("limit_id"):
            cap = "no spend" if lim.get("max_spend_usd") == 0 else (
                f"cap ${lim['max_spend_usd']:g}" if lim.get("max_spend_usd") is not None else "no cap")
            refs.append({"source_id": lim["limit_id"],
                         "detail": f"{x['ad_id']} in {x['scope_id']}: {cap} effective {lim.get('effective_on')}."
                                   + (" " + lim["reason"][:160] if lim.get("reason") else "")})
        if True:  # every decision-relevant eligible cell: funded and rejected alike
            for did in x["deliveries"]:
                d = ev.s.deliveries[did]
                refs.append({"source_id": did, "detail": f"{x['ad_id']} ran in {x['region']} on {d['delivery_date']}: "
                             f"${d['spend_usd']:g} spent, {d['impressions']:,} impressions, {d['clicks']:,} clicks."})
    for t in traps:
        if t["trap"] == "ineligible_scope_looks_best":
            refs.append({"source_id": t["scope_id"], "detail": f"Not eligible ({t['why_ineligible']}); "
                         f"{t['ad_id']} result there is excluded."})
        elif t["trap"] == "question_reference_delivery":
            refs.append({"source_id": t["delivery_id"], "detail": f"Delivery named in the request: {t['ad_id']} in "
                         f"{t['scope_id']} (eligible={bool(t['scope_eligible'])}, case {t['scope_case']})."})
        elif t["trap"] == "outcome_report_after_cutoff":
            refs.append({"source_id": t["report_id"], "detail": f"Published {t['reported_on']}, after the cutoff; "
                         "not used."})
    for cid in ev.comparisons_for_case(case_id):
        refs.append({"source_id": cid, "detail": "Completed comparison used for the A/B finding."})
    for k in checks:
        if k.get("satisfies") is not None:
            refs.append({"source_id": k.get("limit_id") or k["ad_id"],
                         "detail": f"Creative check on {k['ad_id']}: {'meets' if k['satisfies'] else 'fails'} the "
                                   f"placement requirement. {k.get('what_is_visible', '')}"[:300]})
    # creatives: ads whose copy/creative is discussed, the segments behind a creative call, peers named
    recs = recs or []
    q = c["question"].lower()
    creative_q = bool(re.search(r"copy|wording|creative|image|video|still|render|crop|caption|headline|cta|opening|"
                                r"cut|footage|frame|sentence|message|language|peer|competitor", q))
    ad_ids = []
    for r in recs:
        if r.get("ad_variant_id"):
            ad_ids.append(r["ad_variant_id"])
    if creative_q:
        ad_ids += [a["ad_variant_id"] for a in money["allocations"]]
        ad_ids += [k["ad_id"] for k in checks]
    for cm in comps or []:
        if cm.get("status") == "proposed":
            ad_ids += re.findall(r"ad_\d+", json.dumps(cm))
    for ad in dict.fromkeys(ad_ids):
        if ad in ev.s.ads:
            a = ev.s.ads[ad]
            refs.append({"source_id": ad, "detail": f"{a['brand']} ad copy \"{(a['ad_copy'] or '')[:120]}\", "
                                                   f"CTA \"{a['cta']}\", linked creative {', '.join(f.rsplit('/', 1)[-1] for f in ev.s.media_files(a))[:120]}."})
    seg_ids = {r.get("source_id") for r in recs if str(r.get("source_id") or "").startswith("video-segment_")}
    for h in hints or []:
        if creative_q or any(r.get("ad_variant_id") == h["ad"] for r in recs):
            seg_ids |= {h["best_cta_segment"]["id"], h["opening_segment"]["id"]}
    for h in hints or []:
        v = ev.video_segments(h["delivery"])
        for sg in v.get("segments", []):
            if sg["segment_report_id"] in seg_ids:
                refs.append({"source_id": sg["segment_report_id"],
                             "detail": f"{h['ad']} {sg['timestamp']} in {h['delivery']}: {sg['playbacks_at_start']} "
                                       f"playbacks at start, {sg['playbacks_at_end']} at end, {sg['cta_clicks']} CTA "
                                       f"clicks ({sg['cta_per_100_playbacks']} per 100 playbacks)."})
                seg_ids.discard(sg["segment_report_id"])
    if re.search(r"peer|competitor|borrow|similar compan|benchmark|other brand", q):
        pads = []
        for p_ in ev.peers(c["campaign_id"], c["as_of"]):
            if p_["ad_id"] not in pads:
                pads.append(p_["ad_id"])
                a = ev.s.ads[p_["ad_id"]]
                refs.append({"source_id": p_["ad_id"], "detail": f"Peer {a['brand']} creative: "
                             f"\"{(a['ad_copy'] or '')[:120]}\" (benchmark only)."})
            refs.append({"source_id": p_["delivery_id"], "detail": f"Peer {p_['brand']} delivery in "
                         f"{p_['scope']['region']} on {p_['delivery_date']}: ${p_['spend_usd']:g} spent, "
                         f"{p_['impressions']:,} impressions, {p_['clicks']:,} clicks; not a client placement."})
            for o in p_["reports"][:3]:
                refs.append({"source_id": o["report_id"], "detail": f"Peer {p_['brand']} {o['event']}: "
                             f"{o['count']} ({o['stage']})."})
    out, by_id = [], {}
    for r in refs:  # one entry per source; a source cited for two reasons keeps both details
        prev = by_id.get(r["source_id"])
        if prev is None:
            by_id[r["source_id"]] = dict(r)
            out.append(by_id[r["source_id"]])
        elif r["detail"] not in prev["detail"]:
            prev["detail"] += " " + r["detail"]
    return out


# ====================================================================== dossier for the writer
def derived(x, c) -> dict:
    """Arithmetic a request may ask for, computed once so the writer never has to calculate."""
    from .allocator import max_failures_tolerated, stress
    s = x["secondary"]
    d = {}
    if x["qualifying_outcomes"] is not None and x["spend_usd"]:
        d["outcomes_per_100_usd"] = r2(100 * x["qualifying_outcomes"] / x["spend_usd"])
        if c.get("outcome_value") is not None or x.get("contribution_per_outcome") is not None:
            d["net_value_per_dollar"] = r2((x["primary"]["value"] or 0) / x["spend_usd"])
    if s["value"] is not None and s["limit"] is not None:
        d["gap_to_limit_pp"] = r2(s["value"] - s["limit"])
    if s["denominator"]:
        tol = max_failures_tolerated(s["denominator"], s["limit"], s["operator"])
        if s["operator"] == "<=":
            d["max_bad_tolerated"] = f"{tol} of {s['denominator']}"
            st = stress(s["numerator"], s["denominator"], 1, s["limit"], "<=") if s["numerator"] is not None else None
            if st:
                d["if_one_more_bad"] = f"{st['numerator']} of {st['denominator']} = {st['rate_pct']}% " \
                                       f"({'still passes' if st['meets_limit'] else 'fails'})"
        else:
            need = s["denominator"] - tol
            d["min_good_needed"] = f"{need} of {s['denominator']}"
            if s["numerator"] is not None and s["numerator"] > 0:
                v = r2(100 * (s["numerator"] - 1) / s["denominator"])
                d["if_one_fewer_good"] = f"{s['numerator'] - 1} of {s['denominator']} = {v}% " \
                                         f"({'still passes' if v >= s['limit'] - 1e-9 else 'fails'})"
    starts = [f for f in x.get("funnel", []) if not f.get("decoy") and f.get("count")]
    for f in starts[:2]:
        if x["qualifying_outcomes"] is not None and f["count"]:
            d[f"share_of_{f['event']}_reaching_outcome_pct"] = r2(100 * x["qualifying_outcomes"] / f["count"])
    if x["impressions"]:
        d["ctr_pct"] = r2(100 * x["clicks"] / x["impressions"])
    return d


def _compact_cell(x, c=None):
    s = x["secondary"]
    return {"derived": derived(x, c or {}),"ad": x["ad_id"], "scope": x["scope_id"], "region": x["region"], "spend": x["spend_usd"],
            "outcomes": x["qualifying_outcomes"], "primary": [x["primary"]["value"], x["primary"]["status"]],
            "secondary": [s["value"], s["status"], f"{s['numerator']}/{s['denominator']}", s["meets_limit"]],
            "cap": x["binding_cap_usd"], "pending_settles_on": x["pending_settles_on"] or None,
            "ctr_pct": r2(100 * x["clicks"] / x["impressions"]) if x["impressions"] else None}


def _creative(ev, ad_id, played=None):
    from .media import CACHE
    import hashlib
    ad = ev.s.ads[ad_id]
    d = {"ad": ad_id, "brand": ad["brand"], "copy": ad["ad_copy"], "cta": ad["cta"], "media": []}
    for f in ev.s.media_files(ad):
        cp = CACHE / f"{hashlib.sha256(f.encode()).hexdigest()[:16]}.json"
        if cp.exists():
            m = json.loads(cp.read_text())
            m.pop("media_path", None)
            d["media"].append({"file": f.rsplit("/", 1)[-1], **m})
        else:
            d["media"].append({"file": f.rsplit("/", 1)[-1], "description": "not inspected"})
    if played:
        d["played_windows"] = played
    return d


def _secs(ts):
    m = re.match(r"(\d+):(\d+(?:\.\d+)?)", str(ts or ""))
    return int(m.group(1)) * 60 + float(m.group(2)) if m else None


def creative_hints(ev, cells) -> list[dict]:
    """Best-engagement video moment per ad, paired with what is on screen then (from the cached inspection)."""
    from .media import CACHE
    import hashlib
    hints, seen = [], set()
    for x in cells:
        for did in x["deliveries"]:
            v = ev.video_segments(did)
            segs = v.get("segments") or []
            if not segs or x["ad_id"] in seen:
                continue
            seen.add(x["ad_id"])
            best = max(segs, key=lambda sg: (sg["cta_per_100_playbacks"] or 0))
            first = min(segs, key=lambda sg: sg["start_ms"])
            a, b = best["start_ms"] / 1000, best["end_ms"] / 1000
            shows = []
            for f in ev.s.media_files(ev.s.ads[x["ad_id"]]):
                cp = CACHE / f"{hashlib.sha256(f.encode()).hexdigest()[:16]}.json"
                if not cp.exists():
                    continue
                for item in json.loads(cp.read_text()).get("timeline") or []:
                    fa, fb = _secs(item.get("from")), _secs(item.get("to"))
                    if fa is None:
                        continue
                    fb = fb if fb is not None else fa + 1
                    if fa < b + 0.5 and fb > a - 0.5:
                        shows.append({"from": item.get("from"), "to": item.get("to"), "shows": item.get("shows"),
                                      "on_screen_text": item.get("on_screen_text")})
            hints.append({"ad": x["ad_id"], "delivery": did, "played_window": v.get("played_window"),
                          "best_cta_segment": {"id": best["segment_report_id"], "timestamp": best["timestamp"],
                                               "cta_per_100_playbacks": best["cta_per_100_playbacks"],
                                               "retention_pct": best["retention_pct"]},
                          "opening_segment": {"id": first["segment_report_id"], "timestamp": first["timestamp"],
                                              "cta_per_100_playbacks": first["cta_per_100_playbacks"]},
                          "on_screen_during_best_segment": shows[:3]})
    return hints


def plan_facts(ev, case_id, cells, money, tests) -> list[str]:
    """Plain-English statements of the computed plan; the writer must not contradict them."""
    c = ev.case_context(case_id)
    lim = f"{c['sec_op']} {c['sec_limit']:g}%"
    by = {(x["ad_id"], x["scope_id"]): x for x in cells}
    facts = []
    for a in money["allocations"]:
        x = by[(a["ad_variant_id"], a["scope"]["scope_id"])]
        s = x["secondary"]
        facts.append(f"FUNDED: {x['ad_id']} in {x['region']} ({x['scope_id']}) gets ${a['allocation_usd']:g} "
                     f"(cap ${x['binding_cap_usd']:g}); {c['objective']} {x['primary']['value']}; "
                     f"{c['sec_metric']} {s['value']}% ({s['numerator']} of {s['denominator']}) passes {lim}."
                     if x["binding_cap_usd"] is not None else
                     f"FUNDED: {x['ad_id']} in {x['region']} ({x['scope_id']}) gets ${a['allocation_usd']:g}.")
    funded = {(a["ad_variant_id"], a["scope"]["scope_id"]) for a in money["allocations"]}
    for x in cells:
        if (x["ad_id"], x["scope_id"]) in funded:
            continue
        s = x["secondary"]
        if not x["eligible"]:
            why = "scope is not eligible for this client (excluded regardless of its numbers)"
        elif x["primary"]["status"] != "confirmed":
            why = f"qualifying outcomes are {x['primary']['status']}" + (
                f", expected {x['pending_settles_on'][0]}" if x["pending_settles_on"] else "")
        elif s["status"] == "pending":
            why = f"{c['sec_metric']} is pending until {x['pending_settles_on'][0] if x['pending_settles_on'] else '?'}" \
                  f"{' (after the decision deadline ' + c['deadline'] + ')' if x['pending_after_deadline'] else ''}"
        elif s["meets_limit"] is False:
            why = f"{c['sec_metric']} {s['value']}% ({s['numerator']} of {s['denominator']}) misses {lim}"
        elif s["meets_limit"] is None:
            why = f"{c['sec_metric']} is {s['status']}"
        elif x["binding_cap_usd"] == 0:
            why = "its current spend limit is $0"
        else:
            sk = next((k["skipped"] for k in money.get("skipped", []) if k["ad_id"] == x["ad_id"]
                       and k["scope_id"] == x["scope_id"]), None)
            why = sk or "lower efficiency than the funded options, and the budget or caps ran out"
        facts.append(f"NOT FUNDED: {x['ad_id']} in {x['region']} ({x['scope_id']}): {why}.")
    tot = sum(a["allocation_usd"] for a in money["allocations"])
    facts.append(f"TOTAL FUNDED: ${tot:g}. UNALLOCATED: ${money['unallocated_budget_usd']:g} of ${c['budget']:g}.")
    for t in tests:
        if "available_for_test_usd" in t:
            room = r2(t["available_for_test_usd"] - t["estimated_cost_usd"])
            facts.append(f"TEST ({t.get('option')}): costs ${t['estimated_cost_usd']:g} for both arms"
                         f"{' incl. setup' if t.get('setup_fee_usd') else ''}; balance after rollout "
                         f"${t['available_for_test_usd']:g}; " + (f"fits with ${room:g} to spare" if room >= 0 else
                                                                   f"short by ${-room:g}") +
                         (f"; each arm could afford ${t['affordable_per_arm_usd']:g}" if room < 0 else "") +
                         (f"; result date {t['result_date']}" if t.get("result_date") else "") +
                         (f" vs needed by {t['result_needed_by']} -> {'in time' if t.get('fits_deadline') else 'too late'}"
                          if t.get("result_needed_by") else "") + ".")
    return facts


def dossier(ev, case_id, cells, money, terms, tests, traps, cfs, checks) -> dict:
    c = ev.case_context(case_id)
    b = ev.s.briefs.get(c["campaign_id"], {})
    elig = [x for x in cells if x["eligible"]]
    ads = sorted({x["ad_id"] for x in cells})
    played, segs = {}, []
    for x in cells:
        for did in x["deliveries"]:
            v = ev.video_segments(did)
            if v.get("segments"):
                played.setdefault(x["ad_id"], []).append({"delivery": did, "window": v.get("played_window")})
                segs.append({"delivery": did, "ad": x["ad_id"], "eligible_scope": x["eligible"],
                             "segments": [{k: sg[k] for k in ("segment_report_id", "timestamp", "retention_pct",
                                                              "cta_per_100_playbacks")} for sg in v["segments"]]})
    comps = []
    for cid in ev.comparisons_for_case(case_id):
        cm = ev.comparison(cid, case_id)
        comps.append({"comparison_id": cid, "visible_at_cutoff": cm["visible_at_cutoff"],
                      "design_flags": {k: v for k, v in cm["design_flags"].items() if v},
                      "arm_summary": cm.get("arm_summary"),
                      "arms": {arm: [{"delivery": m["delivery_id"], "ad": m["ad_id"], "scope": m["scope_id"],
                                      "role": m["role"], "excluded_from_pool": m["excluded_from_pool"],
                                      "changed_element": (m.get("changed_element") or "")[:400],
                                      "held_fixed": (m.get("held_fixed") or "")[:300]} for m in mem]
                               for arm, mem in cm["arms"].items()}})
    out = {
        "plan_facts": plan_facts(ev, case_id, cells, money, tests),
        "request_asks_for_test_or_creative": bool(ASKS_TEST_OR_CREATIVE.search(c["question"])) or bool(tests),
        "case": {k: c[k] for k in ("case_id", "as_of", "deadline", "budget", "objective", "event", "outcome_value",
                                   "incentive", "sec_metric", "sec_op", "sec_limit", "question")},
        "brief": {"title": b.get("title"), "primary_metric": b.get("primary_metric"),
                  "qualifying_outcome": (b.get("qualifying_outcome") or "")[:300]},
        "eligible_cells": [_compact_cell(x, c) for x in elig],
        "ineligible_cells": [{"ad": x["ad_id"], "scope": x["scope_id"], "region": x["region"],
                              "outcomes": x["qualifying_outcomes"], "primary": x["primary"]["value"]}
                             for x in cells if not x["eligible"]][:8],
        "allocation": {"mode": money["mode"], "allocations": money["allocations"],
                       "unallocated_budget_usd": money["unallocated_budget_usd"],
                       "skipped": money.get("skipped", [])[:12], "block_options": money.get("block_options")},
        "request_terms": {k: v for k, v in terms.items() if v},
        "test_feasibility": tests,
        "traps": [{k: v for k, v in t.items() if k not in ("reports",)} for t in traps][:25],
        "what_would_change_the_plan": cfs[:10],
        "creative_checks": checks,
        "comparisons": comps,
        "video_segments": segs[:6],
        "creative_hints": creative_hints(ev, cells),

        "creatives": [_creative(ev, a, played.get(a)) for a in ads][:8],
    }
    if re.search(r"peer|competitor|borrow|similar compan|benchmark|other brand", c["question"], re.I):
        out["peer_note"] = ("Peer ads are other brands: use them only as creative ideas or a benchmark, say whether "
                            "goal, audience and measurement window are comparable, and never fund them.")
        out["peers"] = [{"ad": p_["ad_id"], "brand": p_["brand"], "delivery": p_["delivery_id"],
                   "region": p_["scope"]["region"], "audience": p_["scope"]["audience"],
                   "date": p_["delivery_date"], "spend": p_["spend_usd"], "impressions": p_["impressions"],
                   "clicks": p_["clicks"], "interactions": p_["interactions"],
                   "reports": [{"id": o["report_id"], "event": o["event"], "count": o["count"],
                                "definition": (o.get("definition") or "")[:120]} for o in p_["reports"][:4]],
                   "creative": _creative(ev, p_["ad_id"])}
                  for p_ in ev.peers(c["campaign_id"], c["as_of"])][:4]
    return out


SYSTEM = """You are the senior media planner at a marketing agency. Today's money split has ALREADY been
computed and verified by the planning engine from evidence visible at the cutoff. Do not change it. Your job is
to explain it and to write the creative and test parts of the plan.

Return ONE JSON object with exactly these keys:
Scope rule: if request_asks_for_test_or_creative is true, give 1-2 creative_recommendations AND exactly one
proposed test built on the same edit. If it is false, return [] for creative_recommendations and no proposed
test. Analyzed comparisons are always reported when one is listed in the dossier and visible at the cutoff.
"creative_recommendations": array of {"ad_variant_id": ad id or null for a new idea, "element": the creative
   part (e.g. "video opening", "headline", "CTA", "image crop", "caption line"), "action": "keep"|"edit"|"make",
   "proposed_change": what to do, "reference": exact timestamp (mm:ss–mm:ss from the start of the original
   video), image detail or quoted line of copy, or null, "reason": the campaign evidence behind it,
   "source_id": a segment/report/ad id that supports it or null}. 1-3 items. Prefer edits grounded in the
   video segment engagement or the inspected creative. If the request asks for a new creative brief, include
   scene, headline/copy and CTA in proposed_change.
"comparisons": array. For each completed comparison in the dossier that is visible at the cutoff:
   {"status": "analyzed", "comparison_id", "arms": [arm ids], "varied": [..], "held_fixed": [..], "finding":
   2-3 sentences with each arm's pooled spend, outcomes, primary value and secondary counts/value, which arm met
   the limit, and whether the change was isolated (only credit a single element if the design isolates it)}.
   Then, when the request asks for a test or more evidence would change the plan, ONE proposed test:
   {"status": "proposed", "comparison_id": null, "arms": [short names], "varied": [..], "held_fixed": [audience,
   placement, offer, CTA, spend per arm ...], "decision_rule": which primary and secondary result would make
   the client switch}. Do NOT add cost or timing fields; the engine attaches them.
"rationale": 3-5 short sentences (under 120 words). FIRST answer every explicit ask in the request, in order
   (e.g. "say whether...", "explain why...", "calculate...", "which...", "how much room..."), using the
   numbers in plan_facts, derived, traps or test_feasibility; then: what is funded and why, what was rejected and why (cite the trap: ineligible
   scope, failed or pending secondary, superseded or late report, cap), and what would change the plan. Use
   only numbers that appear in the dossier.
"term_reading": your own reading of the request's numeric terms, as {"min_outcomes": int|null,
   "per_arm_usd": number|null, "setup_fee_usd": number|null, "single_block": bool}.
Calculations: never compute a number yourself when derived, plan_facts, block_options, test_feasibility or the
traps already give it; quote it. A delivery named in the request appears in traps as question_reference_delivery
with its CTR and interactions; for a peer engagement target use that delivery's rate as the target and say it is
a benchmark only.
Ground truth: plan_facts states the computed plan. Never contradict it: name exactly the FUNDED ads and markets
it lists, give the NOT FUNDED reasons it gives, and use its test cost/balance/room numbers verbatim.
proposed_change must be a concrete creative instruction (the new line of copy, the shot to open with, the crop),
never a restatement of the request. Never use the words "trap", "cell", "engine" or "dossier".
Style: write like a senior planner briefing a client. Use money as "$6.00 per order", rates as "12% (3 of 25)",
dates as "Jun 8". Never mention the engine, greedy rules, cells or JSON field names. Name markets by region.
Facts to respect: a comparison whose design_flags include isolated_single_change=true DID isolate one change, so
the varied element may get the credit; if the flag is absent, say the arms differ in more than one way and judge
only the full ads. Pooled arm results are in arm_summary. In creative recommendations, quote what is visible or
said in the creative (from the creatives' media timeline, on-screen text or copy) at the cited timestamp, and
use video segment engagement to choose the moment: creative_hints pairs the best CTA segment with what is on
screen then; a strong later moment is a candidate for a new opening (cite its segment id as source_id). Timestamps must
fall inside the window that played when played_windows are given.
No markdown. Every number you write must come from the dossier."""


def _canon_ids(text: str) -> str:
    """IDs are lowercase in the data; a sentence-initial 'Ad_21' is the same id, written canonically."""
    return re.sub(r"\b(ad|scope|delivery|case|report)[_ ](\d+)\b", lambda m: m.group(1).lower() + "_" + m.group(2),
                  text, flags=re.I)


def _single_change(prop: dict, recs: list) -> None:
    """A clean A/B test varies one element. Keep the element the creative edit targets; hold the rest fixed."""
    target = next((str(r.get("element")) for r in recs if isinstance(r, dict) and r.get("element")), None)
    varied = prop.get("varied") or []
    if len(varied) == 1:
        return
    if not varied:
        prop["varied"] = [target or "single creative element"]
        return
    keep = next((v for v in varied if target and (target.lower() in v.lower() or v.lower() in target.lower())),
                varied[0])
    prop["varied"] = [keep]
    held = prop.get("held_fixed") or []
    prop["held_fixed"] = held + [v for v in varied if v != keep and v not in held]


def _as_obj(j):
    """Some models wrap the object in a list; unwrap it, else return {} so verify() asks for a repair."""
    if isinstance(j, list):
        j = next((x for x in j if isinstance(x, dict)), {})
    return j if isinstance(j, dict) else {}


def write(dossier_obj: dict, feedback: str | None = None) -> dict:
    msgs = [{"role": "system", "content": SYSTEM},
            {"role": "user", "content": "DOSSIER\n" + json.dumps(dossier_obj, ensure_ascii=False, default=str,
                                                                  separators=(",", ":"))}]
    if feedback:
        msgs.append({"role": "user", "content": "Your previous answer failed verification:\n" + feedback +
                     "\nReturn the corrected JSON object."})
    return llm.chat(msgs, model=WRITER_MODEL, json_mode=True, temperature=0.2)


# ====================================================================== verifier
NUM = re.compile(r"(?<![\w.])\$?(\d+(?:,\d{3})*(?:\.\d+)?)%?")


def _numbers(obj) -> set:
    out = set()
    for m in NUM.finditer(json.dumps(obj, default=str)):
        v = float(m.group(1).replace(",", ""))
        out.add(round(v, 2))
    return out


def verify(out: dict, d: dict) -> list[str]:
    issues = []
    for k in ("creative_recommendations", "comparisons", "rationale"):
        if k not in out:
            issues.append(f"missing key {k}")
    if issues:
        return issues
    if d.get("request_asks_for_test_or_creative"):
        if not out.get("creative_recommendations"):
            issues.append("the request asks for a test or creative edit: give 1-2 creative_recommendations")
        if not any(isinstance(c, dict) and c.get("status") == "proposed" for c in out.get("comparisons", [])):
            issues.append("the request asks for a test: add exactly one proposed test")
    for c in out.get("comparisons", []):
        if isinstance(c, dict) and c.get("status") == "proposed":
            v = c.get("varied")
            n = len(v) if isinstance(v, list) else (1 if v else 0)
            if n != 1:
                issues.append("a proposed A/B test must vary exactly ONE element (list it in varied) and hold "
                              f"everything else fixed; yours varies {n}")
    funded = {a["ad_variant_id"] for a in d["allocation"]["allocations"]}
    rat = out.get("rationale", "")
    for sent in re.split(r"(?<=[.!?])\s+", rat):
        if re.search(r"\bfund|\bbook|\ballocat|\bgets\b|\breserve", sent, re.I) and not re.search(
                r"\bnot\b|reject|skip|exclud|instead|rather|cannot|n't|no ", sent, re.I):
            for ad in re.findall(r"ad_\d+", sent, re.I):
                if ad.lower() not in funded:
                    issues.append(f"rationale says {ad} is funded but it is not (funded: {sorted(funded) or 'none'})")
    for ad in funded:
        if ad.lower() not in rat.lower():
            issues.append(f"rationale must name funded {ad}")
    known = _numbers(d)
    derived = set()
    for a in known:
        derived.update({round(a * 100, 2), round(a / 100, 2)})
    text = out.get("rationale", "") + " " + " ".join(c.get("finding", "") for c in out.get("comparisons", []))
    bad = []
    for m in NUM.finditer(text):
        v = round(float(m.group(1).replace(",", "")), 2)
        if v in known or v in derived or v <= 10 and float(v).is_integer():
            continue
        if any(abs(v - k) <= 0.011 for k in known):
            continue
        bad.append(m.group(0))
    if bad:
        issues.append("numbers not found in the dossier: " + ", ".join(sorted(set(bad))[:8]))
    ids = set(re.findall(r"(?:ad|scope|ab-test|arm|video-segment|outcome-report|secondary-report|ad-limit|delivery)"
                         r"_\d+", json.dumps(d)))
    for c in out.get("creative_recommendations", []):
        if c.get("ad_variant_id") and c["ad_variant_id"] not in ids:
            issues.append(f"unknown ad {c['ad_variant_id']}")
    for c in out.get("comparisons", []):
        if c.get("status") == "analyzed" and c.get("comparison_id") not in ids:
            issues.append(f"unknown comparison {c.get('comparison_id')}")
    return issues


# ====================================================================== assemble
def plan_case(ev: Evidence, case_id: str, use_llm: bool = True) -> tuple[dict, dict]:
    c = ev.case_context(case_id)
    cells = ev.cells(case_id)
    terms = read_terms(ev, case_id, cells)
    apply_signed_contribution(c, cells, terms)
    checks = creative_checks(ev, case_id, cells, use_vlm=use_llm)
    money = plan_money(ev, case_id, cells, terms, checks)
    tests = plan_tests(terms, float(money["unallocated_budget_usd"]))
    traps = detect(ev, case_id, cells, money)
    cfs = counterfactuals(ev, case_id, cells, money)
    d = dossier(ev, case_id, cells, money, terms, tests, traps, cfs, checks)
    trace = {"case_id": case_id, "terms": terms, "checks": checks, "tests": tests,
             "traps": [t["trap"] for t in traps], "llm": []}
    written = {"creative_recommendations": [], "comparisons": [], "rationale": ""}
    if use_llm:
        try:
            r = write(d)
            written = _as_obj(r["json"])
            trace["llm"].append({"model": r.get("model"), "cached": r["cached"], "usage": r["usage"]})
            issues = verify(written, d)
            if issues:
                trace["verify_first"] = issues
                try:
                    r2_ = write(d, "; ".join(issues))
                    cand = _as_obj(r2_["json"])
                    trace["llm"].append({"model": r2_.get("model"), "cached": r2_["cached"], "usage": r2_["usage"]})
                    if len(verify(cand, d)) <= len(issues):
                        written = cand
                except Exception as e:  # repair unavailable: keep the first draft if it is usable
                    trace["repair_error"] = repr(e)[:300]
            trace["verify_final"] = verify(written, d)
            if any(i.startswith("missing key") for i in trace["verify_final"]):
                raise ValueError("writer output missing keys after repair")
        except Exception as e:
            trace["llm_error"] = repr(e)[:400]
            written = fallback_text(ev, case_id, cells, money, traps)
    else:
        written = fallback_text(ev, case_id, cells, money, traps)
    comps = [x for x in written.get("comparisons", []) if isinstance(x, dict)]
    asks = d["request_asks_for_test_or_creative"]
    if not asks:
        comps = [x for x in comps if x.get("status") != "proposed"]
        written["creative_recommendations"] = []
    else:
        props = [x for x in comps if x.get("status") == "proposed"]
        comps = [x for x in comps if x.get("status") != "proposed"] + props[:1]
    for x in comps:
        for k in ("arms", "varied", "held_fixed"):
            v = x.get(k)
            x[k] = [str(i) for i in v] if isinstance(v, list) else ([str(v)] if v else [])
        if x.get("status") == "proposed":
            _single_change(x, written.get("creative_recommendations", []) or [])
        for k in ("estimated_cost_usd", "available_for_test_usd", "fits_budget", "fits_deadline"):
            x.pop(k, None)
    if asks and re.search(r"\bpropose\b.{0,40}\btest|\btest\b.{0,30}\bpropos|follow-up (?:a/b )?test|next test",
                          c["question"], re.I) and not any(x.get("status") == "proposed" for x in comps):
        # the writer skipped a requested test: build it from the plan's own creative edit, one element varied
        rec = next((x for x in written.get("creative_recommendations", []) or []
                    if isinstance(x, dict) and x.get("proposed_change")), None)
        funded = [a["ad_variant_id"] for a in money["allocations"]]
        base = (rec or {}).get("ad_variant_id") or (funded[0] if funded else "current approved creative")
        el = str((rec or {}).get("element") or "single creative element")
        fixed = ["audience", "placement", "offer", "destination", "dates", "spend per arm"]
        if "cta" not in el.lower():
            fixed.insert(3, "CTA")
        comps.append({"status": "proposed", "comparison_id": None,
                      "arms": [f"{base} as approved", f"{base} with the {el} edit"],
                      "varied": [el], "held_fixed": fixed,
                      "change": (rec or {}).get("proposed_change"),
                      "decision_rule": f"Roll out the edit if {c['objective']} improves per dollar and "
                                       f"{c['sec_metric']} stays {c['sec_op']} {c['sec_limit']:g}%."})
        trace["proposal_backstop"] = True
    if tests:
        props = [x for x in comps if x.get("status") == "proposed"]
        if not props:
            props = [{"status": "proposed", "comparison_id": None, "arms": ["current version", "edited version"],
                      "varied": ["the single creative element named in the request"],
                      "held_fixed": ["audience", "placement", "offer", "CTA", "spend per arm"],
                      "decision_rule": f"Switch if the edit improves {c['objective']} and "
                                       f"{c['sec_metric']} stays {c['sec_op']} {c['sec_limit']:g}%."}]
            comps.append(props[0])
        main = {k: v for k, v in tests[0].items() if k != "option"}
        props[0].update(main)
        if len(tests) > 1:
            props[0]["options"] = tests
    recs = []
    for x in written.get("creative_recommendations", []) or []:
        if isinstance(x, dict) and x.get("proposed_change"):
            recs.append({k: x.get(k) for k in ("ad_variant_id", "element", "action", "proposed_change", "reference",
                                               "reason", "source_id")})
    trace["term_reading_llm"] = written.get("term_reading")
    row = {
        "case_id": case_id,
        "allocations_json": money["allocations"],
        "unallocated_budget_usd": money["unallocated_budget_usd"],
        "decision_metrics_json": decision_metrics(cells, money),
        "creative_recommendations_json": recs,
        "comparisons_json": comps,
        "evidence_refs_json": evidence_refs(ev, case_id, cells, money, traps, checks, recs,
                                            d.get("creative_hints"), comps),
        "rationale": _canon_ids((written.get("rationale") or "").strip()),
    }
    trace["dossier_chars"] = len(json.dumps(d, default=str))
    return row, trace


def fallback_text(ev, case_id, cells, money, traps) -> dict:
    c = ev.case_context(case_id)
    parts = []
    for a in money["allocations"]:
        x = next(y for y in cells if y["ad_id"] == a["ad_variant_id"] and y["scope_id"] == a["scope"]["scope_id"])
        parts.append(f"Fund {x['ad_id']} in {x['region']} with ${a['allocation_usd']:g} "
                     f"({c['objective']} {x['primary']['value']}, {c['sec_metric']} {x['secondary']['value']}% "
                     f"{c['sec_op']} {c['sec_limit']:g}%).")
    if not parts:
        parts.append("No eligible option passes the limits with confirmed evidence, so the budget stays unallocated.")
    parts.append(f"${money['unallocated_budget_usd']:g} stays unallocated.")
    return {"creative_recommendations": [], "comparisons": [], "rationale": " ".join(parts)}
