"""Check the evidence engine against every decision metric in the worked samples.

Run:  python3 -m agent.selfcheck   (from code/)
"""
from __future__ import annotations

import csv
import json
import sys
from collections import Counter

from .evidence import Evidence
from .store import Store


def close(a, b):
    if a is None or b is None:
        return a is None and b is None
    return abs(float(a) - float(b)) < 0.011


def main(verbose: bool = False) -> int:
    st = Store()
    ev = Evidence(st)
    tally, misses = Counter(), []
    with (st.root / "sample_output.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            cid = row["case_id"]
            cells = {(c["ad_id"], c["scope_id"]): c for c in ev.cells(cid)}
            for m in json.loads(row["decision_metrics_json"]):
                key = (m.get("ad_variant_id"), (m.get("scope") or {}).get("scope_id"))
                cell = cells.get(key)
                if cell is None:
                    tally["no_cell"] += 1
                    misses.append((cid, key, "no cell"))
                    continue
                p, s = m.get("primary") or {}, m.get("secondary") or {}
                checks = {
                    "p_value": close(p.get("value"), cell["primary"]["value"]),
                    "p_status": p.get("status") == cell["primary"]["status"],
                    "s_value": close(s.get("value"), cell["secondary"]["value"]),
                    "s_status": s.get("status") == cell["secondary"]["status"],
                    "meets": s.get("meets_limit") == cell["secondary"]["meets_limit"],
                    "eligible": cell["eligible"],
                }
                for k, ok in checks.items():
                    tally[f"{k}_{'ok' if ok else 'bad'}"] += 1
                    if not ok:
                        misses.append((cid, key, k, {"expected_p": p, "expected_s": s,
                                                     "got_p": cell["primary"], "got_s": {
                                                         kk: cell["secondary"][kk] for kk in
                                                         ("value", "status", "meets_limit")}}))
    for k in sorted(tally):
        print(f"{k:16} {tally[k]}")
    if verbose:
        for mm in misses:
            print(mm)
    return 0 if not misses else 1


if __name__ == "__main__":
    sys.exit(main("-v" in sys.argv))
