"""Trap radar and counterfactual engine.

The dataset is built so that the most attractive number is often the wrong one.
These detectors name each trap in a case *before* the LLM reasons, and compute the
exact thresholds that would change the plan ("what would change the decision").
"""
from __future__ import annotations

import re

from .allocator import max_failures_tolerated
from .evidence import Evidence, passes


def detect(ev: Evidence, case_id: str, cells: list[dict], alloc: dict) -> list[dict]:
    c = ev.case_context(case_id)
    traps: list[dict] = []
    elig = [x for x in cells if x["eligible"]]
    inel = [x for x in cells if not x["eligible"]]
    funded = {(a["ad_variant_id"], a["scope"]["scope_id"]) for a in alloc["allocations"]}

    # 1. ineligible scope that looks best
    def score(x):
        return x["efficiency"] if x["efficiency"] is not None else -1
    best_el = max((score(x) for x in elig), default=-1)
    for x in inel:
        if score(x) > best_el or (x["qualifying_outcomes"] or 0) > max((y["qualifying_outcomes"] or 0) for y in elig or [x]):
            s = ev.s.scopes[x["scope_id"]]
            traps.append({"trap": "ineligible_scope_looks_best", "ad_id": x["ad_id"], "scope_id": x["scope_id"],
                          "deliveries": x["deliveries"], "outcomes": x["qualifying_outcomes"], "spend_usd": x["spend_usd"],
                          "why_ineligible": f"{s['region']}, {s['country']}, {s['audience']}, {s['platform']}/{s['channel']}, "
                                            f"{s['device']}/{s['os']}, {s['language']}, age {s['age_band']} (eligible=0)"})
    # 2. volume leader fails / pending the secondary
    if elig:
        lead = max(elig, key=lambda x: x["qualifying_outcomes"] or -1)
        if lead["secondary"]["meets_limit"] is not True:
            traps.append({"trap": "volume_leader_not_qualified", "ad_id": lead["ad_id"], "scope_id": lead["scope_id"],
                          "outcomes": lead["qualifying_outcomes"], "secondary": _sec(lead)})
        cheapest = max(elig, key=score)
        if cheapest["secondary"]["meets_limit"] is not True and cheapest["efficiency"] is not None:
            traps.append({"trap": "most_efficient_not_qualified", "ad_id": cheapest["ad_id"],
                          "scope_id": cheapest["scope_id"], "primary": cheapest["primary"], "secondary": _sec(cheapest)})
    for x in cells:
        for o in x["outcome_reports"]:
            # 3. replaced / later snapshots
            if o["superseded"]:
                traps.append({"trap": "outcome_snapshot_superseded", "ad_id": x["ad_id"], "scope_id": x["scope_id"],
                              "current_report": o["report_id"], "current_count": o["count"],
                              "superseded": o["superseded"], "definition": o["definition"], "eligible": x["eligible"]})
            for a in o["after_cutoff"]:
                traps.append({"trap": "outcome_report_after_cutoff", "ad_id": x["ad_id"], "scope_id": x["scope_id"],
                              "report_id": a["report_id"], "reported_on": a["reported_on"],
                              "count": a["count"], "definition": a["definition"],
                              "note": "Not visible at as_of; cannot be used today", "eligible": x["eligible"]})
            for g in o["ignored_non_qualifying"]:
                traps.append({"trap": "non_qualifying_dashboard_ignored", "ad_id": x["ad_id"], "scope_id": x["scope_id"],
                              "report_id": g["report_id"], "count": g["count"], "definition": g["definition"]})
        # 4. decoy funnel rows
        for f in x["funnel"]:
            if f["decoy"]:
                traps.append({"trap": "decoy_funnel_metric", "ad_id": x["ad_id"], "scope_id": x["scope_id"],
                              "report_id": f["report_id"], "event": f["event"], "count": f["count"],
                              "definition": f["definition"]})
        # 5. pending results and whether they can land before the deadline
        if x["eligible"] and (x["primary"]["status"] == "pending" or x["secondary"]["status"] == "pending"):
            traps.append({"trap": "pending_result", "ad_id": x["ad_id"], "scope_id": x["scope_id"],
                          "which": "primary" if x["primary"]["status"] == "pending" else "secondary",
                          "settles_on": x["pending_settles_on"], "deadline": c["deadline"],
                          "lands_after_deadline": x["pending_after_deadline"]})
        # 6. limit versions / zero caps / creative requirements
        lim = x["ad_limit"]
        if x["eligible"]:
            if lim["announced_not_effective"]:
                traps.append({"trap": "limit_not_yet_effective", "ad_id": x["ad_id"], "scope_id": x["scope_id"],
                              "current": {k: lim[k] for k in ("limit_id", "max_spend_usd", "effective_on")},
                              "future": lim["announced_not_effective"]})
            if lim["superseded"]:
                traps.append({"trap": "limit_superseded", "ad_id": x["ad_id"], "scope_id": x["scope_id"],
                              "current": {k: lim[k] for k in ("limit_id", "max_spend_usd", "effective_on")},
                              "superseded": lim["superseded"]})
            if x["binding_cap_usd"] == 0:
                traps.append({"trap": "zero_cap", "ad_id": x["ad_id"], "scope_id": x["scope_id"],
                              "limit_id": lim["limit_id"], "reason": lim["reason"]})
            if lim["reason"] and _is_creative_rule(lim["reason"]):
                traps.append({"trap": "creative_requirement_in_limit", "ad_id": x["ad_id"], "scope_id": x["scope_id"],
                              "limit_id": lim["limit_id"], "requirement": lim["reason"],
                              "action": "inspect the served creative (copy, image or played video window) before funding"})
        if x["primary"]["status"] == "confirmed" and x["qualifying_outcomes"] == 0:
            traps.append({"trap": "zero_outcomes", "ad_id": x["ad_id"], "scope_id": x["scope_id"],
                          "spend_usd": x["spend_usd"], "note": "report spend and 0 outcomes, leave the ratio null"})
    # 7. reference extract named in the question
    for did in re.findall(r"delivery_\d+", c["question"]):
        dl = ev.s.deliveries.get(did)
        if not dl:
            continue
        s = ev.s.scopes[dl["scope_id"]]
        ad = ev.s.ads[dl["ad_id"]]
        traps.append({"trap": "question_reference_delivery", "delivery_id": did, "ad_id": dl["ad_id"],
                      "ad_source": ad["ad_source"], "brand": ad["brand"], "scope_id": dl["scope_id"],
                      "scope_case": s["case_id"], "scope_eligible": s["eligible"],
                      "delivery_date": dl["delivery_date"], "spend_usd": dl["spend_usd"],
                      "impressions": dl["impressions"], "clicks": dl["clicks"],
                      "interactions": dl.get("interactions"),
                      "ctr_pct": round(100 * dl["clicks"] / dl["impressions"], 2) if dl["impressions"] else None,
                      "interactions_per_100_impressions": round(100 * dl["interactions"] / dl["impressions"], 2)
                      if dl.get("interactions") is not None and dl["impressions"] else None,
                      "copy": ad.get("ad_copy"), "cta": ad.get("cta"),
                      "reports": [f for f in ev.funnel_at(did, c["as_of"])]
                      + [o for o in (ev.outcome_at(did, c["event"], c["as_of"]),) if o["report_id"]]})
    # 8. A/B design issues
    for cid in ev.comparisons_for_case(case_id):
        cmp = ev.comparison(cid, case_id)
        f = cmp["design_flags"]
        if not f["isolated_single_change"]:
            traps.append({"trap": "ab_change_not_isolated", "comparison_id": cid,
                          "flags": {k: v for k, v in f.items() if v}})
        for arm, mem in cmp["arms"].items():
            for m in mem:
                if m["excluded_from_pool"]:
                    traps.append({"trap": "ab_delivery_excluded_from_pool", "comparison_id": cid, "arm": arm,
                                  "delivery_id": m["delivery_id"], "role": m["role"],
                                  "scope_eligible": m["scope_eligible"]})
        if not cmp["visible_at_cutoff"]:
            traps.append({"trap": "ab_report_after_cutoff", "comparison_id": cid, "reported_on": cmp["reported_on"]})
    # 9. served video windows that differ from the full asset
    for x in cells:
        for did in x["deliveries"]:
            v = ev.video_segments(did)
            if v["played_window_ms"] and v["played_window_ms"][0] > 0:
                traps.append({"trap": "partial_playback_window", "ad_id": x["ad_id"], "delivery_id": did,
                              "played_window": v["played_window"],
                              "note": "judge the creative on the footage that played, not the full master"})
    return _dedupe(traps)


def counterfactuals(ev: Evidence, case_id: str, cells: list[dict], alloc: dict) -> list[dict]:
    """Exact thresholds that would change today's plan."""
    c = ev.case_context(case_id)
    out = []
    funded = {(a["ad_variant_id"], a["scope"]["scope_id"]): a["allocation_usd"] for a in alloc["allocations"]}
    by_scope = {}
    for x in cells:
        if (x["ad_id"], x["scope_id"]) in funded:
            by_scope.setdefault(x["scope_id"], x)
    for x in cells:
        if not x["eligible"] or (x["ad_id"], x["scope_id"]) in funded:
            continue
        rival = by_scope.get(x["scope_id"])
        sec = x["secondary"]
        if sec["status"] == "pending" and sec["denominator"]:
            tol = max_failures_tolerated(sec["denominator"], c["sec_limit"], c["sec_op"])
            item = {"ad_id": x["ad_id"], "scope_id": x["scope_id"], "type": "pending_secondary",
                    "settles_on": x["pending_settles_on"], "deadline": c["deadline"],
                    "lands_after_deadline": x["pending_after_deadline"],
                    "max_failures_to_pass": tol if c["sec_op"] == "<=" else None,
                    "max_non_qualifying_to_pass": tol if c["sec_op"] == ">=" else None,
                    "denominator": sec["denominator"], "primary_if_cleared": x["primary"]}
            if rival is not None and x["efficiency"] is not None and rival["efficiency"] is not None:
                item["would_beat_funded"] = x["efficiency"] > rival["efficiency"]
                item["funded_rival"] = {"ad_id": rival["ad_id"], "primary": rival["primary"]}
            out.append(item)
        elif sec["status"] == "confirmed" and sec["meets_limit"] is False and sec["denominator"]:
            tol = max_failures_tolerated(sec["denominator"], c["sec_limit"], c["sec_op"])
            out.append({"ad_id": x["ad_id"], "scope_id": x["scope_id"], "type": "fails_secondary",
                        "current": f"{sec['numerator']}/{sec['denominator']} = {sec['value']}%",
                        "limit": f"{c['sec_op']} {c['sec_limit']}%",
                        "needed": (f"at most {tol} of {sec['denominator']}" if c["sec_op"] == "<="
                                   else f"at least {sec['denominator'] - tol} of {sec['denominator']}"),
                        "primary": x["primary"]})
        elif x["primary"]["status"] == "pending":
            out.append({"ad_id": x["ad_id"], "scope_id": x["scope_id"], "type": "pending_primary",
                        "settles_on": x["pending_settles_on"], "lands_after_deadline": x["pending_after_deadline"],
                        "spend_usd": x["spend_usd"],
                        "outcomes_needed_to_beat_funded": (
                            int(x["spend_usd"] / rival["primary"]["value"]) + 1
                            if rival and c["objective"] == "cost_per_outcome" and rival["primary"]["value"] else None)})
        elif x["binding_cap_usd"] == 0 and x["secondary"]["meets_limit"]:
            out.append({"ad_id": x["ad_id"], "scope_id": x["scope_id"], "type": "zero_cap_blocks_qualified_ad",
                        "primary": x["primary"], "note": "would take budget if the cap reopens"})
    # room left on funded cells if more money appeared
    for x in cells:
        k = (x["ad_id"], x["scope_id"])
        if k in funded and x["binding_cap_usd"] is not None and funded[k] < x["binding_cap_usd"]:
            out.append({"ad_id": x["ad_id"], "scope_id": x["scope_id"], "type": "funded_cell_has_room",
                        "room_usd": round(x["binding_cap_usd"] - funded[k], 2)})
    if alloc["unallocated_budget_usd"]:
        out.append({"type": "unallocated_reason", "unallocated_usd": alloc["unallocated_budget_usd"],
                    "skipped": alloc["skipped"]})
    return out


# ---------------------------------------------------------------- helpers
_CREATIVE_WORDS = ("visible", "show", "artwork", "image", "footage", "cut", "copy", "caption", "render",
                   "still", "crop", "legible", "readable", "on screen", "telugu", "english", "language",
                   "cover", "opening", "frame", "cta", "button", "book now", "learn more")


def _is_creative_rule(reason: str) -> bool:
    r = reason.lower()
    generic = ("placement approval for this variant", "current signed spend clearance", "current approved ceiling",
               "approved local backup", "earlier provisional", "next allocation window", "provisional clearance",
               "revised placement clearance", "signed placement clearance for the current rollout.")
    if any(r.startswith(g) for g in generic) and len(r) < 120:
        return False
    return any(w in r for w in _CREATIVE_WORDS)


def _sec(x):
    s = x["secondary"]
    return {k: s[k] for k in ("value", "status", "numerator", "denominator", "meets_limit", "limit", "operator")}


def _dedupe(items):
    seen, out = set(), []
    for t in items:
        k = repr(sorted((k, repr(v)) for k, v in t.items()))
        if k not in seen:
            seen.add(k)
            out.append(t)
    return out
