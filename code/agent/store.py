"""In-memory, read-only view of the challenge dataset.

Every table is loaded once and indexed by the keys the evidence engine joins on
(case -> scopes -> deliveries -> reports). Nothing here applies business rules.
"""
from __future__ import annotations

import csv
import re
import sqlite3
from collections import defaultdict
from functools import cached_property
from pathlib import Path

DEFAULT_DATASET = Path(__file__).resolve().parents[2] / "dataset"


def _rows(db: Path, table: str) -> list[dict]:
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        cur = con.execute(f'SELECT * FROM "{table}"')
        cols = [c[0] for c in cur.description]
        return [dict(zip(cols, r)) for r in cur]
    finally:
        con.close()


def id_num(identifier: str) -> int:
    """Numeric suffix of ids such as 'outcome-report_123' (used for stable ordering)."""
    m = re.search(r"(\d+)$", identifier or "")
    return int(m.group(1)) if m else 0


class Store:
    def __init__(self, dataset_dir: Path | str = DEFAULT_DATASET):
        self.root = Path(dataset_dir)
        d = self.root
        self.ads = {r["ad_id"]: r for r in _rows(d / "ads.sqlite", "ads")}
        self.scopes = {r["scope_id"]: r for r in _rows(d / "case_scopes.sqlite", "case_scopes")}
        self.deliveries = {r["delivery_id"]: r for r in _rows(d / "delivery_report.sqlite", "delivery_report")}
        self.outcomes = _rows(d / "outcome_reports.sqlite", "outcome_reports")
        self.secondaries = _rows(d / "secondary_reports.sqlite", "secondary_reports")
        self.limits = _rows(d / "ad_limits.sqlite", "ad_limits")
        self.ab_rows = _rows(d / "ab_tests.sqlite", "ab_tests")
        self.segments = _rows(d / "video_segment_metrics.sqlite", "video_segment_metrics")
        self.requests = self._read_requests()
        self._index()

    # ------------------------------------------------------------------ loading
    def _read_requests(self) -> dict[str, dict]:
        out = {}
        for name, split in (("marketing_requests.csv", "scored"), ("sample_marketing_requests.csv", "sample")):
            p = self.root / name
            if not p.exists():
                continue
            with p.open(encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    r["_split"] = split
                    out[r["case_id"]] = r
        return out

    def _index(self) -> None:
        self.scopes_by_case: dict[str, list[dict]] = defaultdict(list)
        self.peer_scopes: list[dict] = []
        for s in self.scopes.values():
            (self.scopes_by_case[s["case_id"]] if s["case_id"] else self.peer_scopes).append(s)
        self.deliveries_by_scope: dict[str, list[dict]] = defaultdict(list)
        for dl in self.deliveries.values():
            self.deliveries_by_scope[dl["scope_id"]].append(dl)
        for v in self.deliveries_by_scope.values():
            v.sort(key=lambda x: id_num(x["delivery_id"]))
        self.outcomes_by_delivery: dict[str, list[dict]] = defaultdict(list)
        for o in self.outcomes:
            self.outcomes_by_delivery[o["delivery_id"]].append(o)
        self.secondaries_by_delivery: dict[str, list[dict]] = defaultdict(list)
        for s in self.secondaries:
            self.secondaries_by_delivery[s["delivery_id"]].append(s)
        self.limits_by_scope_ad: dict[tuple, list[dict]] = defaultdict(list)
        for lim in self.limits:
            self.limits_by_scope_ad[(lim["scope_id"], lim["ad_id"])].append(lim)
        self.ab_by_delivery: dict[str, list[dict]] = defaultdict(list)
        self.ab_by_comparison: dict[str, list[dict]] = defaultdict(list)
        for a in self.ab_rows:
            self.ab_by_delivery[a["delivery_id"]].append(a)
            self.ab_by_comparison[a["comparison_id"]].append(a)
        self.segments_by_delivery: dict[str, list[dict]] = defaultdict(list)
        for s in self.segments:
            self.segments_by_delivery[s["delivery_id"]].append(s)
        for v in self.segments_by_delivery.values():
            v.sort(key=lambda x: x["segment_start_ms"])
        self.ads_by_campaign: dict[str, list[dict]] = defaultdict(list)
        for a in self.ads.values():
            self.ads_by_campaign[a["campaign_id"]].append(a)

    # ------------------------------------------------------------------ briefs
    @cached_property
    def briefs(self) -> dict[str, dict]:
        out = {}
        for p in sorted((self.root / "campaign_briefs").glob("*.md")):
            text = p.read_text(encoding="utf-8")
            m = re.search(r"`(campaign_\d+)`", text)
            if not m:
                continue
            title = text.splitlines()[0].lstrip("# ").strip()

            def grab(label: str) -> str | None:
                mm = re.search(rf"\*\*{label}\*\*\s*(.+)", text)
                return mm.group(1).strip() if mm else None

            total = grab("Total budget")
            allowance = grab("Testing allowance")
            num = lambda s: float(re.search(r"([\d,.]+)", s).group(1).replace(",", "").rstrip(".")) if s else None
            out[m.group(1)] = {
                "campaign_id": m.group(1),
                "file": p.name,
                "title": title,
                "brand": title.split("·")[0].strip(),
                "total_budget_usd": num(total),
                "testing_allowance_usd": num(allowance),
                "decision_deadline_rule": grab("Decision deadline"),
                "primary_metric": grab("Primary metric"),
                "qualifying_outcome": grab("Qualifying outcome"),
                "text": text,
            }
        return out

    # ------------------------------------------------------------------ media
    def media_files(self, ad: dict) -> list[str]:
        """media_path may hold several newline-separated files (carousels / galleries)."""
        raw = (ad or {}).get("media_path") or ""
        return [p.strip() for p in raw.splitlines() if p.strip()]

    def media_abspath(self, rel: str) -> Path:
        return self.root / rel
