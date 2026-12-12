"""Evidence engine: turns raw report rows into decision-ready facts at a cutoff.

Every rule here comes from the data study (code/docs/DATA_STUDY.md) and is checked
against the worked samples by code/agent/selfcheck.py. All selections are
cutoff-aware: a row exists for the agent only if it was reported on or before as_of.
Rows reported later are kept in `after_cutoff` so the agent can explain *why* a
pending result cannot change today's booking.
"""
from __future__ import annotations

import math
from collections import defaultdict

from .store import Store, id_num

# Outcome-stage rows whose definition says they are not the qualifying count.
NON_QUALIFYING_MARKERS = ("operational dashboard export", "rolling 14-day")
# Funnel rows that look like results but are decoys.
DECOY_MARKERS = ("planning deck", "dashboard placeholder", "partial export", "final day is incomplete",
                 "old dashboard", "provisional browser-session")


def r2(x):
    return None if x is None else round(x + 0.0, 2)


def pct(n, d):
    if n is None or not d:
        return None
    return r2(100.0 * n / d)


def passes(value, operator, limit):
    if value is None:
        return None
    if operator == ">=":
        return value >= limit - 1e-9
    return value <= limit + 1e-9


class Evidence:
    def __init__(self, store: Store):
        self.s = store

    # ================================================================ outcomes
    def outcome_at(self, delivery_id: str, event: str, as_of: str) -> dict:
        """Qualifying outcome count for one delivery at the cutoff."""
        rows = [o for o in self.s.outcomes_by_delivery.get(delivery_id, [])
                if o["stage"] == "outcome" and o["event"] == event]
        rows.sort(key=lambda o: (o["reported_on"], id_num(o["report_id"])))
        visible = [o for o in rows if o["reported_on"] <= as_of]
        after = [o for o in rows if o["reported_on"] > as_of]
        ignored = [o for o in visible if any(m in (o["measurement_definition"] or "").lower()
                                             for m in NON_QUALIFYING_MARKERS)]
        usable = [o for o in visible if o not in ignored]
        res = {"delivery_id": delivery_id, "event": event, "count": None, "status": "unavailable",
               "report_id": None, "reported_on": None, "settles_on": None, "definition": None,
               "superseded": [o["report_id"] for o in usable[:-1]],
               "ignored_non_qualifying": [_brief(o) for o in ignored],
               "after_cutoff": [_brief(o) for o in after]}
        if usable:
            cur = usable[-1]
            res.update(report_id=cur["report_id"], reported_on=cur["reported_on"],
                       definition=cur["measurement_definition"], settles_on=cur["settles_on"])
            if cur["count"] is None:
                res["status"] = "pending"
            else:
                res["count"] = cur["count"]
                res["status"] = "confirmed"
        return res

    def funnel_at(self, delivery_id: str, as_of: str) -> list[dict]:
        out = []
        for o in sorted(self.s.outcomes_by_delivery.get(delivery_id, []), key=lambda o: o["reported_on"]):
            if o["stage"] != "funnel" or o["reported_on"] > as_of:
                continue
            d = (o["measurement_definition"] or "").lower()
            out.append({"report_id": o["report_id"], "event": o["event"], "count": o["count"],
                        "reported_on": o["reported_on"], "definition": o["measurement_definition"],
                        "decoy": any(m in d for m in DECOY_MARKERS) or o["event"] in (
                            "planning_deck_credited_outcomes", "dashboard_display_count")})
        return out

    # ================================================================ secondary
    def secondary_at(self, delivery_id: str, metric: str, as_of: str) -> dict:
        rows = [s for s in self.s.secondaries_by_delivery.get(delivery_id, []) if s["metric"] == metric]
        rows.sort(key=lambda s: (s["reported_on"], id_num(s["report_id"])))
        visible = [s for s in rows if s["reported_on"] <= as_of]
        after = [s for s in rows if s["reported_on"] > as_of]
        res = {"delivery_id": delivery_id, "metric": metric, "numerator": None, "denominator": None,
               "window_days": None, "status": "unavailable", "report_id": None, "reported_on": None,
               "settles_on": None, "superseded": [s["report_id"] for s in visible[:-1]],
               "after_cutoff": [{"report_id": s["report_id"], "reported_on": s["reported_on"],
                                 "numerator": s["numerator"], "denominator": s["denominator"],
                                 "settles_on": s["settles_on"]} for s in after]}
        if visible:
            cur = visible[-1]
            res.update(report_id=cur["report_id"], reported_on=cur["reported_on"],
                       denominator=cur["denominator"], window_days=cur["window_days"],
                       settles_on=cur["settles_on"])
            if cur["numerator"] is None:
                res["status"] = "pending"
            elif not cur["denominator"]:
                res["status"] = "unavailable"
                res["numerator"] = cur["numerator"]
            else:
                res["numerator"] = cur["numerator"]
                res["status"] = "confirmed"
        return res

    # ================================================================ limits
    def limit_at(self, scope_id: str, ad_id: str, as_of: str) -> dict:
        rows = sorted(self.s.limits_by_scope_ad.get((scope_id, ad_id), []),
                      key=lambda x: (x["effective_on"], x["reported_on"], id_num(x["limit_id"])))
        applicable = [x for x in rows if x["reported_on"] <= as_of and x["effective_on"] <= as_of]
        announced = [x for x in rows if x["reported_on"] <= as_of and x["effective_on"] > as_of]
        unseen = [x for x in rows if x["reported_on"] > as_of]
        cur = applicable[-1] if applicable else None
        return {"scope_id": scope_id, "ad_id": ad_id,
                "limit_id": cur["limit_id"] if cur else None,
                "max_spend_usd": cur["max_spend_usd"] if cur else None,
                "remaining_capacity": cur["remaining_capacity"] if cur else None,
                "effective_on": cur["effective_on"] if cur else None,
                "reason": cur["reason"] if cur else None,
                "superseded": [_lim(x) for x in applicable[:-1]],
                "announced_not_effective": [_lim(x) for x in announced],
                "not_yet_reported": [_lim(x) for x in unseen]}

    # ================================================================ cells
    def case_context(self, case_id: str) -> dict:
        r = self.s.requests[case_id]
        sec_limit = float(r["secondary_limit_pct"]) if r["secondary_limit_pct"] else None
        return {"case_id": case_id, "campaign_id": r["campaign_id"], "as_of": r["as_of"],
                "deadline": r["decision_deadline"], "budget": float(r["budget_usd"] or 0),
                "objective": r["objective"], "event": r["success_event"],
                "outcome_value": float(r["outcome_value_usd"]) if r["outcome_value_usd"] else None,
                "incentive": float(r["incentive_cost_usd"]) if r["incentive_cost_usd"] else None,
                "sec_metric": r["secondary_metric"], "sec_op": r["secondary_operator"] or "<=",
                "sec_limit": sec_limit, "question": r["question"]}

    def cells(self, case_id: str, include_ineligible: bool = True) -> list[dict]:
        """One cell per (eligible scope, ad) with pooled delivery evidence at the cutoff."""
        c = self.case_context(case_id)
        out = []
        for scope in sorted(self.s.scopes_by_case[case_id], key=lambda s: id_num(s["scope_id"])):
            if not scope["eligible"] and not include_ineligible:
                continue
            by_ad = defaultdict(list)
            for dl in self.s.deliveries_by_scope.get(scope["scope_id"], []):
                by_ad[dl["ad_id"]].append(dl)
            for ad_id, dls in by_ad.items():
                out.append(self._cell(c, scope, ad_id, dls))
        return out

    def _cell(self, c: dict, scope: dict, ad_id: str, dls: list[dict]) -> dict:
        outs = [self.outcome_at(d["delivery_id"], c["event"], c["as_of"]) for d in dls]
        secs = [self.secondary_at(d["delivery_id"], c["sec_metric"], c["as_of"]) for d in dls]
        spend = r2(sum(d["spend_usd"] for d in dls))
        # primary
        if all(o["status"] == "confirmed" for o in outs):
            outcomes = sum(o["count"] for o in outs)
            p_status = "confirmed"
        else:
            outcomes = None
            p_status = "pending" if any(o["status"] == "pending" for o in outs) else "unavailable"
        p_name, p_unit, p_value = c["objective"], "USD", None
        if outcomes is not None:
            if c["objective"] == "cost_per_outcome":
                p_value = r2(spend / outcomes) if outcomes else None
                if not outcomes:
                    p_status = "unavailable"
            elif c["objective"] == "net_value":
                if c["outcome_value"] is not None:
                    p_value = r2(outcomes * c["outcome_value"] - spend)
                else:
                    p_status = "unavailable"   # needs signed per-unit terms from the request
            else:
                p_unit, p_value = "count", outcomes
        # secondary (pooled numerators/denominators)
        if all(s["status"] == "confirmed" for s in secs):
            num, den = sum(s["numerator"] for s in secs), sum(s["denominator"] for s in secs)
            s_value, s_status = pct(num, den), "confirmed"
        else:
            num = den = None
            s_value = None
            s_status = "pending" if any(s["status"] == "pending" for s in secs) else "unavailable"
            if s_status == "pending":
                den = sum(s["denominator"] or 0 for s in secs) or None
        meets = passes(s_value, c["sec_op"], c["sec_limit"]) if s_status == "confirmed" else None
        lim = self.limit_at(scope["scope_id"], ad_id, c["as_of"])
        scope_cap = scope["max_spend_usd"]
        caps = [x for x in (scope_cap, lim["max_spend_usd"]) if x is not None]
        if lim["remaining_capacity"] == 0:
            caps.append(0.0)
        eff = None
        if outcomes is not None and spend:
            if c["objective"] == "cost_per_outcome":
                eff = outcomes / spend
            elif c["objective"] == "net_value" and p_value is not None:
                eff = p_value / spend
            else:
                eff = outcomes / spend
        pending_dates = sorted({x["settles_on"] for x in outs + secs if x["status"] == "pending" and x["settles_on"]})
        return {
            "ad_id": ad_id, "scope_id": scope["scope_id"], "eligible": bool(scope["eligible"]),
            "region": scope["region"], "country": scope["country"],
            "deliveries": [d["delivery_id"] for d in dls],
            "delivery_dates": [d["delivery_date"] for d in dls],
            "impressions": sum(d["impressions"] for d in dls), "clicks": sum(d["clicks"] for d in dls),
            "spend_usd": spend, "qualifying_outcomes": outcomes,
            "primary": {"name": p_name, "value": p_value, "unit": p_unit, "status": p_status},
            "secondary": {"name": c["sec_metric"], "value": s_value, "unit": "percent", "status": s_status,
                          "operator": c["sec_op"], "limit": c["sec_limit"], "meets_limit": meets,
                          "numerator": num, "denominator": den,
                          "window_days": secs[0]["window_days"] if secs else None},
            "efficiency": eff,
            "scope_cap_usd": scope_cap, "ad_limit": lim,
            "binding_cap_usd": min(caps) if caps else None,
            "outcome_reports": outs, "secondary_reports": secs,
            "pending_settles_on": pending_dates,
            "pending_after_deadline": bool(pending_dates) and all(p > c["deadline"] for p in pending_dates),
            "funnel": [f for d in dls for f in self.funnel_at(d["delivery_id"], c["as_of"])],
        }

    # ================================================================ A/B tests
    def comparisons_for_case(self, case_id: str) -> list[str]:
        dids = {d["delivery_id"] for s in self.s.scopes_by_case[case_id]
                for d in self.s.deliveries_by_scope.get(s["scope_id"], [])}
        return sorted({a["comparison_id"] for d in dids for a in self.s.ab_by_delivery.get(d, [])},
                      key=id_num)

    def comparison(self, comparison_id: str, case_id: str) -> dict:
        c = self.case_context(case_id)
        rows = sorted(self.s.ab_by_comparison[comparison_id], key=lambda a: (a["arm_id"], id_num(a["delivery_id"])))
        arms = defaultdict(list)
        for a in rows:
            dl = self.s.deliveries[a["delivery_id"]]
            scope = self.s.scopes[dl["scope_id"]]
            role = _role(a["assignment_method"])
            excluded = role == "refill" or not scope["eligible"]
            arms[a["arm_id"]].append({
                "delivery_id": a["delivery_id"], "ad_id": dl["ad_id"], "scope_id": dl["scope_id"],
                "scope_eligible": bool(scope["eligible"]), "role": role, "excluded_from_pool": excluded,
                "spend_usd": dl["spend_usd"], "delivery_date": dl["delivery_date"],
                "outcome": self.outcome_at(a["delivery_id"], c["event"], c["as_of"]),
                "secondary": self.secondary_at(a["delivery_id"], c["sec_metric"], c["as_of"]),
                "assignment_method": a["assignment_method"], "changed_element": a["changed_element"],
                "held_fixed": a["held_fixed"], "reported_on": a["reported_on"]})
        summary = {}
        for arm, members in arms.items():
            pool = [m for m in members if not m["excluded_from_pool"]]
            spend = r2(sum(m["spend_usd"] for m in pool))
            oc = [m["outcome"] for m in pool]
            sc = [m["secondary"] for m in pool]
            outcomes = sum(o["count"] for o in oc) if oc and all(o["status"] == "confirmed" for o in oc) else None
            num = sum(s["numerator"] for s in sc) if sc and all(s["status"] == "confirmed" for s in sc) else None
            den = sum(s["denominator"] or 0 for s in sc) if sc else None
            sval = pct(num, den) if num is not None else None
            prim = None
            if outcomes is not None:
                if c["objective"] == "cost_per_outcome":
                    prim = r2(spend / outcomes) if outcomes else None
                elif c["objective"] == "net_value" and c["outcome_value"] is not None:
                    prim = r2(outcomes * c["outcome_value"] - spend)
                else:
                    prim = outcomes
            summary[arm] = {"ad_ids": sorted({m["ad_id"] for m in pool}),
                            "pooled_deliveries": [m["delivery_id"] for m in pool],
                            "excluded_deliveries": [m["delivery_id"] for m in members if m["excluded_from_pool"]],
                            "spend_usd": spend, "qualifying_outcomes": outcomes,
                            "outcome_status": "confirmed" if outcomes is not None else (
                                "pending" if any(o["status"] == "pending" for o in oc) else "unavailable"),
                            "primary_value": prim,
                            "secondary_numerator": num, "secondary_denominator": den,
                            "secondary_value": sval,
                            "secondary_status": "confirmed" if num is not None else (
                                "pending" if any(s["status"] == "pending" for s in sc) else "unavailable"),
                            "meets_limit": passes(sval, c["sec_op"], c["sec_limit"]) if sval is not None else None}
        texts = " ".join(r["changed_element"] for r in rows).lower()
        flags = {
            "cta_changed": "cta changed" in texts or "cta difference" in texts,
            "language_changed": "language" in texts,
            "edition_or_destination_changed": "edition" in texts or "destination" in texts and "differ" in texts,
            "multiple_image_changes": "both cup composition and featured flavor" in texts or " and featured " in texts,
            "presentation_or_window": "playback window" in texts or "presentation" in texts,
            "attachment_changed": "attachment changed" in texts,
            "added_opening_line": "added an opening line" in texts or "caption adds" in texts,
        }
        flags["isolated_single_change"] = flags["added_opening_line"] and not any(
            flags[k] for k in ("cta_changed", "language_changed", "edition_or_destination_changed",
                               "multiple_image_changes", "presentation_or_window"))
        spends = [v["spend_usd"] for v in summary.values()]
        return {"comparison_id": comparison_id, "reported_on": rows[0]["reported_on"] if rows else None,
                "visible_at_cutoff": bool(rows) and rows[0]["reported_on"] <= c["as_of"],
                "arms": dict(arms), "arm_summary": summary, "design_flags": flags,
                "equal_arm_spend": len(set(spends)) == 1 if spends else None}

    # ================================================================ video
    def video_segments(self, delivery_id: str) -> dict:
        segs = self.s.segments_by_delivery.get(delivery_id, [])
        rows = []
        for v in segs:
            start = v["playbacks_at_start"]
            rows.append({"segment_report_id": v["segment_report_id"],
                         "start_ms": v["segment_start_ms"], "end_ms": v["segment_end_ms"],
                         "timestamp": f"{_ts(v['segment_start_ms'])}–{_ts(v['segment_end_ms'])}",
                         "playbacks_at_start": start, "playbacks_at_end": v["playbacks_at_end"],
                         "retention_pct": pct(v["playbacks_at_end"], start),
                         "cta_clicks": v["cta_clicks"],
                         "cta_per_100_playbacks": r2(100.0 * v["cta_clicks"] / start) if start else None,
                         "cta_per_100_per_second": r2(100.0 * v["cta_clicks"] / start /
                                                      max((v["segment_end_ms"] - v["segment_start_ms"]) / 1000, 1e-9))
                         if start else None,
                         "reported_on": v["reported_on"]})
        window = (min(r["start_ms"] for r in rows), max(r["end_ms"] for r in rows)) if rows else None
        best = max(rows, key=lambda r: r["cta_per_100_playbacks"] or 0) if rows else None
        return {"delivery_id": delivery_id, "segments": rows,
                "played_window_ms": window,
                "played_window": f"{_ts(window[0])}–{_ts(window[1])}" if window else None,
                "best_cta_segment": best}

    # ================================================================ peers
    def peers(self, campaign_id: str, as_of: str) -> list[dict]:
        out = []
        for scope in self.s.peer_scopes:
            for dl in self.s.deliveries_by_scope.get(scope["scope_id"], []):
                ad = self.s.ads[dl["ad_id"]]
                if ad["campaign_id"] != campaign_id:
                    continue
                reports = [o for o in self.s.outcomes_by_delivery.get(dl["delivery_id"], [])
                           if o["reported_on"] <= as_of]
                out.append({"delivery_id": dl["delivery_id"], "ad_id": ad["ad_id"], "brand": ad["brand"],
                            "scope": {k: scope[k] for k in ("scope_id", "country", "region", "audience",
                                                             "platform", "channel", "language")},
                            "delivery_date": dl["delivery_date"], "spend_usd": dl["spend_usd"],
                            "impressions": dl["impressions"], "clicks": dl["clicks"],
                            "interactions": dl["interactions"],
                            "reports": [_brief(o) | {"stage": o["stage"]} for o in reports]})
        return out


# ---------------------------------------------------------------- helpers
def _brief(o: dict) -> dict:
    return {"report_id": o["report_id"], "event": o["event"], "count": o["count"],
            "reported_on": o["reported_on"], "settles_on": o["settles_on"],
            "definition": o["measurement_definition"]}


def _lim(x: dict) -> dict:
    return {"limit_id": x["limit_id"], "max_spend_usd": x["max_spend_usd"],
            "remaining_capacity": x["remaining_capacity"], "effective_on": x["effective_on"],
            "reported_on": x["reported_on"], "reason": x["reason"]}


def _role(method: str) -> str:
    m = (method or "").lower()
    if m.startswith("refill"):
        return "refill"
    if m.startswith("second treatment"):
        return "treatment_batch_2"
    if m.startswith("first treatment"):
        return "treatment"
    if m.startswith("main control"):
        return "control"
    if "arm a" in m or "control" in m:
        return "control"
    return "treatment"


def _ts(ms: int) -> str:
    s = ms / 1000.0
    whole = int(math.floor(s))
    frac = s - whole
    base = f"{whole // 60:02d}:{whole % 60:02d}"
    if frac > 1e-6:
        base += f".{int(round(frac * 10)) if round(frac*10) < 10 else 9}"
    return base
