#!/usr/bin/env python3
"""Compare the Power BI reference logic (reference.py) with the Grafana package's Postgres views.

    python validate/check.py sample-data validate/golden

`golden/` holds CSV exports of v_ranking, v_kpi_trend and v_screening_cascade from the Grafana
package after loading the same files (see RESULTS.md for how they were made).
Writes validate/RESULTS.md.
"""
from __future__ import annotations

import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import reference as ref  # noqa: E402

TOL = 0.05  # percentage points / counts

COLS = ["pop30", "pct_01", "pct_02", "pct_05", "pct_06", "pct_07", "pct_08", "pct_09", "pct_10", "pct_11",
        "pct_16", "ov_scr_htn", "ov_scr_dm", "ov_scr_oral", "ov_scr_breast", "ov_scr_cervical",
        "composite_pct", "pts_01", "pts_02", "pts_05", "pts_16", "total_score", "score_pct", "rank", "state_rank"]
GOLD_NAME = {"pop30": "pop_30plus"}


def same(a, b):
    if pd.isna(a) and pd.isna(b):
        return True
    if pd.isna(a) or pd.isna(b):
        return False
    return abs(float(a) - float(b)) <= TOL


def main(folder, golden):
    model = ref.build(folder)
    mine = ref.levels(model)
    gold = pd.read_csv(os.path.join(golden, "v_ranking.csv"))
    gold["block_key"] = gold["block_key"].where(gold.level == "block")
    gold["district_key"] = gold["district_key"].where(gold.level != "state")
    k = ["level", "district_key", "block_key"]
    mine[k] = mine[k].astype(object).where(mine[k].notna(), "")
    gold[k] = gold[k].astype(object).where(gold[k].notna(), "")
    j = mine.merge(gold, on=k, how="outer", suffixes=("", "_g"), indicator=True)
    lines = ["# Validation: Power BI logic vs Grafana Postgres views", "",
             f"Files: `{os.path.relpath(folder)}`. KPI as of {model['kpi_asof']}, FY as of {model['fy_date']}, "
             f"months elapsed {model['months_elapsed']}.", "",
             f"Rows: {len(mine)} here, {len(gold)} in Grafana `v_ranking`, "
             f"{int((j._merge == 'both').sum())} matched on level + district + block.", "",
             "| Indicator | Rows compared | Mismatches | State value (Power BI logic) | State value (Grafana) |",
             "|---|---|---|---|---|"]
    total_bad = 0
    both = j[j._merge == "both"]
    st = both[both.level == "state"].iloc[0]
    for c in COLS:
        g = GOLD_NAME.get(c, c)
        bad = sum(not same(a, b) for a, b in zip(both[c], both[g]))
        total_bad += bad
        lines.append(f"| {c} | {len(both)} | {bad} | {st[c]:.2f} | {st[g]:.2f} |"
                     if not pd.isna(st[c]) and not pd.isna(st[g]) else f"| {c} | {len(both)} | {bad} | - | - |")

    # Trend
    tg = pd.read_csv(os.path.join(golden, "v_kpi_trend.csv"))
    tg["month"] = pd.to_datetime(tg["time"]).dt.date
    tg["district_key"] = tg["district"].str.replace(r"\s+", " ", regex=True).str.strip().str.upper()
    tm = model["trend"].copy()
    tj = tm.merge(tg, on=["month", "district_key"], suffixes=("", "_g"))
    tbad = sum(not same(tj[a].iloc[i], tj[b].iloc[i]) for a, b in
               [("under_treatment_htn", "ut_htn"), ("followup_htn", "fu_htn"), ("control_htn", "ctrl_htn"),
                ("under_treatment_dm", "ut_dm"), ("followup_dm", "fu_dm"), ("control_dm", "ctrl_dm")]
               for i in range(len(tj)))
    total_bad += tbad
    lines += ["", f"Trend (district x month): {len(tj)} of {len(tg)} rows matched, {tbad} value mismatches."]

    # Cascade
    cg = pd.read_csv(os.path.join(golden, "v_screening_cascade.csv"))
    lines += ["", "| Cascade (state) | Power BI logic | Grafana |", "|---|---|---|"]
    for dis in ("htn", "dm"):
        c = ref.cascade(model, dis)
        g = cg[cg.disease == dis]
        pop, tr = g.population.sum(), g.treated.sum()
        scr = g.screened.sum() + g.examined.sum() - g.referred.sum()
        due = (pop - tr) * g.months_elapsed.max() / 12.0
        for name, a, b in [("population", c["population"], pop), ("treated", c["treated"], tr),
                           ("screened FYTD", c["screened"], scr), ("target due", c["due"], due),
                           ("initiated FYTD", c["initiated"], g.initiated.sum())]:
            ok = same(a, b)
            total_bad += not ok
            lines.append(f"| {dis.upper()} {name} | {a:,.1f} | {b:,.1f} {'' if ok else '**MISMATCH**'} |")

    lines += ["", f"**Result: {'PASS' if total_bad == 0 else 'FAIL'}** ({total_bad} mismatches, tolerance {TOL})."]
    out = "\n".join(lines) + "\n"
    with open(os.path.join(os.path.dirname(__file__), "RESULTS.md"), "w") as f:
        f.write(out)
    print(out)
    return total_bad


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    folder = sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, "..", "sample-data")
    golden = sys.argv[2] if len(sys.argv) > 2 else os.path.join(here, "golden")
    sys.exit(1 if main(folder, golden) else 0)
