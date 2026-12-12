"""Deterministic budget allocator and plan arithmetic.

The LLM decides *which* candidates and constraints apply (from the question text and
creative inspection); this module does the money so the plan always reconciles.
"""
from __future__ import annotations

import math


def rank_key(cell: dict, objective: str):
    """Higher is better."""
    e = cell.get("efficiency")
    return e if e is not None else float("-inf")


def allocate(cells: list[dict], budget: float, objective: str, *, require_pass: bool = True,
             min_outcomes: int | None = None, exclude: set | None = None,
             cap_overrides: dict | None = None, shared_caps: list[dict] | None = None,
             require_positive_net: bool = True, whole_dollars: bool = True) -> dict:
    """Greedy fill in efficiency order.

    cells: evidence cells (eligible ones are used).
    cap_overrides: {(ad_id, scope_id): usd} replaces the binding cap of that cell.
    shared_caps: [{"ads": [...], "scope_ids": [...]|None, "cap_usd": x}] extra caps across cells.
    Returns allocations, the unallocated balance and a log of why each cell was skipped.
    """
    exclude = exclude or set()
    cap_overrides = cap_overrides or {}
    shared_caps = [dict(sc, used=0.0) for sc in (shared_caps or [])]
    log, eligible = [], []
    for c in cells:
        key = (c["ad_id"], c["scope_id"])
        why = None
        if not c["eligible"]:
            why = "scope not eligible"
        elif key in exclude or c["ad_id"] in exclude:
            why = "excluded by agent"
        elif c["primary"]["status"] != "confirmed" or c["primary"]["value"] is None:
            why = f"primary {c['primary']['status']}"
        elif require_pass and c["secondary"]["meets_limit"] is not True:
            why = ("secondary " + c["secondary"]["status"]) if c["secondary"]["status"] != "confirmed" \
                else "secondary misses limit"
        elif min_outcomes is not None and (c["qualifying_outcomes"] or 0) < min_outcomes:
            why = f"only {c['qualifying_outcomes']} outcomes < required {min_outcomes}"
        elif objective == "net_value" and require_positive_net and (c["primary"]["value"] or 0) <= 0:
            why = "non-positive net value"
        if why:
            log.append({"ad_id": c["ad_id"], "scope_id": c["scope_id"], "skipped": why})
        else:
            eligible.append(c)
    eligible.sort(key=lambda c: rank_key(c, objective), reverse=True)
    remaining = float(budget)
    scope_used: dict[str, float] = {}
    allocs = []
    for c in eligible:
        key = (c["ad_id"], c["scope_id"])
        cap = cap_overrides.get(key, c["binding_cap_usd"])
        room_scope = None
        if c["scope_cap_usd"] is not None:
            room_scope = c["scope_cap_usd"] - scope_used.get(c["scope_id"], 0.0)
        limits = [remaining]
        if cap is not None:
            limits.append(cap)
        if room_scope is not None and key not in cap_overrides:
            limits.append(room_scope)
        for sc in shared_caps:
            if c["ad_id"] in sc["ads"] and (not sc.get("scope_ids") or c["scope_id"] in sc["scope_ids"]):
                limits.append(sc["cap_usd"] - sc["used"])
        amt = max(0.0, min(limits))
        if whole_dollars:
            amt = math.floor(amt + 1e-9)
        if amt <= 0:
            log.append({"ad_id": c["ad_id"], "scope_id": c["scope_id"], "skipped": "no room (cap or budget)"})
            continue
        allocs.append({"ad_variant_id": c["ad_id"], "scope": {"scope_id": c["scope_id"]}, "allocation_usd": amt})
        remaining -= amt
        scope_used[c["scope_id"]] = scope_used.get(c["scope_id"], 0.0) + amt
        for sc in shared_caps:
            if c["ad_id"] in sc["ads"] and (not sc.get("scope_ids") or c["scope_id"] in sc["scope_ids"]):
                sc["used"] += amt
    total = sum(a["allocation_usd"] for a in allocs)
    return {"allocations": allocs, "allocated_usd": _num(total), "unallocated_budget_usd": _num(budget - total),
            "skipped": log, "order": [(c["ad_id"], c["scope_id"], round(c["efficiency"], 4)) for c in eligible]}


def _num(x: float):
    x = round(x, 2)
    return int(x) if abs(x - round(x)) < 1e-9 else x


# ---------------------------------------------------------------- arithmetic helpers
def max_failures_tolerated(denominator: int, limit_pct: float, operator: str = "<=") -> int:
    """Largest failure count that still meets a '<=' limit (or, for '>=' share floors,
    the largest number of non-qualifying items)."""
    if operator == ">=":
        return denominator - math.ceil(limit_pct / 100.0 * denominator - 1e-9)
    return math.floor(limit_pct / 100.0 * denominator + 1e-9)


def stress(numerator: int, denominator: int, extra: int = 1, limit_pct: float | None = None,
           operator: str = "<=", hold_denominator: bool = True) -> dict:
    n2 = numerator + extra
    d2 = denominator if hold_denominator else denominator + extra
    v = round(100.0 * n2 / d2, 2)
    out = {"numerator": n2, "denominator": d2, "rate_pct": v}
    if limit_pct is not None:
        out["meets_limit"] = v <= limit_pct + 1e-9 if operator == "<=" else v >= limit_pct - 1e-9
        out["cushion_pp"] = round((limit_pct - v) if operator == "<=" else (v - limit_pct), 2)
    return out


def project_block(price: float, hist_spend: float, hist_outcomes: int) -> int:
    """Whole outcomes a fixed block buys at historical outcomes per dollar (rounded down)."""
    return math.floor(price * hist_outcomes / hist_spend + 1e-9) if hist_spend else 0


def test_feasibility(*, per_arm_usd: float, arms: int = 2, setup_fee_usd: float = 0.0,
                     available_usd: float | None = None, start_date: str | None = None,
                     users_per_arm: int | None = None, per_day_per_arm: int | None = None,
                     available_per_arm: int | None = None, settle_days: int = 0,
                     readout_date: str | None = None) -> dict:
    from datetime import date, timedelta
    cost = per_arm_usd * arms + setup_fee_usd
    out = {"estimated_cost_usd": _num(cost)}
    if available_usd is not None:
        out["available_for_test_usd"] = _num(available_usd)
        out["fits_budget"] = cost <= available_usd + 1e-9
        out["shortfall_usd"] = _num(max(0.0, cost - available_usd))
        out["affordable_per_arm_usd"] = _num(max(0.0, (available_usd - setup_fee_usd) / arms))
    if users_per_arm and available_per_arm is not None:
        out["enough_sample"] = available_per_arm >= users_per_arm
    if start_date and users_per_arm and per_day_per_arm:
        # Dataset rule: the start date is day zero; add full delivery days, then full review days.
        days = math.ceil(users_per_arm / per_day_per_arm)
        last_delivery = date.fromisoformat(start_date) + timedelta(days=days)
        result = last_delivery + timedelta(days=settle_days)
        out.update(delivery_days=days, review_days=settle_days, start_date=start_date,
                   result_date=result.isoformat())
        if readout_date:
            out["result_needed_by"] = readout_date
            out["fits_deadline"] = result.isoformat() <= readout_date
    return out
