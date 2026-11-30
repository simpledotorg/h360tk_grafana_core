#!/usr/bin/env python3
"""Reference implementation of the Power BI model, in pandas.

It follows the same steps as the Power Query (M) queries and DAX measures in
NPNCD-Rajasthan.SemanticModel, so its numbers are what Power BI should show.
check.py compares them with the Grafana package's Postgres views.

    python validate/reference.py sample-data            # prints state headline numbers
"""
from __future__ import annotations

import os
import re
import sys
from datetime import date, datetime

import numpy as np
import pandas as pd

MONTHS = {m: i for i, m in enumerate(
    ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"], 1)}

# Rajasthan config (db/02_config_rajasthan.sql) - the same values sit in the Params and Bands tables in Power BI
PARAMS = {"htn_case_rate": 0.18, "dm_case_rate": 0.08, "htn_dm_treatment_share": 0.20, "cervical_share": 0.49}
BANDS = {  # indicator_no: (cut_5, cut_4, cut_3, cut_2, cut_1)
    1: (90, 80, 70, 60, 50), 2: (90, 80, 70, 60, 50), 16: (70, 60, 50, 40, 30), 5: (50, 40, 30, 20, 10)}

KPI_GEO = {"State": "state", "District": "district", "Taluka": "block", "PHC": "phc",
           "Subcenter": "subcenter", "Village": "village"}


# ---------------------------------------------------------------------------------------------- files
def kind_of(path: str) -> str | None:
    """Report type from the subfolder, else from the file name (same rules as the Grafana loader)."""
    p = path.replace("\\", "/").lower()
    name = os.path.basename(p)
    if "/1 kpi extract/" in p or name.startswith("all_disease_kpi"):
        return "kpi" if name.endswith(".csv") else None
    if "/2 htn fy report/" in p or name.startswith("htn_fy"):
        return "htn_fy" if name.endswith((".xlsx", ".xls")) else None
    if "/3 dm fy report/" in p or name.startswith("dm_fy"):
        return "dm_fy" if name.endswith((".xlsx", ".xls")) else None
    if "/targets/" in p or "target" in name:
        return "targets" if name.endswith((".xlsx", ".xls", ".csv")) else None
    return None


def asof_from_name(path: str) -> date | None:
    name = os.path.basename(path)
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", name)
    if m:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    m = re.search(r"(\d{1,2})[_\- ]([A-Za-z]{3})[A-Za-z]*[_\- ](\d{4})", name)
    if m and m.group(2).upper() in MONTHS:
        return date(int(m.group(3)), MONTHS[m.group(2).upper()], int(m.group(1)))
    return None


def asof(path: str) -> date:
    d = asof_from_name(path)
    if d:
        return d
    # Fallback used by Power Query too: the last day of the month before the file was saved
    mt = datetime.fromtimestamp(os.path.getmtime(path)).date().replace(day=1)
    return (pd.Timestamp(mt) - pd.Timedelta(days=1)).date()


def list_files(folder: str) -> pd.DataFrame:
    rows = []
    for root, _, files in os.walk(folder):
        for f in files:
            p = os.path.join(root, f)
            k = kind_of(p)
            if k:
                rows.append({"path": p, "kind": k, "asof": asof(p)})
    return pd.DataFrame(rows, columns=["path", "kind", "asof"])


# ---------------------------------------------------------------------------------------------- cleaning
def clean(s: pd.Series) -> pd.Series:
    return s.fillna("").astype(str).str.replace(r"\s+", " ", regex=True).str.strip()


def key(s: pd.Series) -> pd.Series:
    return clean(s).str.upper()


def metric_name(h: str) -> str:
    n = re.sub(r"[^a-z0-9]+", "_", h.strip().lower()).strip("_")
    n = n.replace("referred_by_screening_", "referred_").replace("followup_adherence_", "followup_")
    return n.replace("comorbidity_htn_n_dm", "comorbidity_htn_dm")


def read_kpi(path: str) -> pd.DataFrame:
    df = pd.read_csv(path, low_memory=False, keep_default_na=False, na_values=[""])
    df = df.rename(columns={**KPI_GEO, **{c: metric_name(c) for c in df.columns if c not in KPI_GEO}})
    for c in ["state", "district", "block", "phc", "subcenter", "village"]:
        df[c] = clean(df[c]).replace("", "(blank)")
    metrics = [c for c in df.columns if c not in KPI_GEO.values()]
    for c in metrics:
        df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0).astype("int64")
    df["district_key"] = df["district"].str.upper()
    df["block_key"] = df["block"].str.upper()
    return df


def read_fy(path: str, disease: str) -> pd.DataFrame:
    sheets = pd.read_excel(path, sheet_name=None)
    name = next((n for n in sheets if n.lower().endswith("taluka")), None)
    df = sheets[name].copy()
    df.columns = [str(c).strip() for c in df.columns]
    out = pd.DataFrame({
        "district": clean(df["District"]), "block": clean(df["Taluka"]),
        "screened": pd.to_numeric(df["Screened"], errors="coerce"),
        "referred": pd.to_numeric(df["Referred By Screening"], errors="coerce"),
        "examined": pd.to_numeric(df["Examined"], errors="coerce"),
        "under_treatment": pd.to_numeric(df["Under Treatment"], errors="coerce"),
    })
    out = out[(out["district"] != "") & (out["block"] != "") & (out["district"].str.lower() != "total")]
    out["district_key"] = out["district"].str.upper()
    out["block_key"] = out["block"].str.upper()
    out["disease"] = disease
    return out


def read_targets(path: str) -> pd.DataFrame:
    df = pd.read_csv(path) if path.lower().endswith(".csv") else pd.read_excel(path)
    cols = {c.strip().lower(): c for c in df.columns}
    d = cols.get("district name") or cols.get("district")
    b = cols.get("block name") or cols.get("block")
    t = cols.get("screening target annual") or cols.get("population_30plus")
    out = pd.DataFrame({"district_key": key(df[d]), "block_key": key(df[b]),
                        "pop30": pd.to_numeric(df[t], errors="coerce")})
    return out.groupby(["district_key", "block_key"], as_index=False)["pop30"].sum()


# ---------------------------------------------------------------------------------------------- model
def months_elapsed(d: date) -> int:
    return ((d.month - 4 + 12) % 12) + 1


def build(folder: str) -> dict:
    files = list_files(folder)
    kpi_files = files[files.kind == "kpi"].sort_values("asof")
    latest_kpi = kpi_files.iloc[-1]
    kpi = read_kpi(latest_kpi.path)

    # KPI_Trend: latest file in each month, district x month sums
    kf = kpi_files.copy()
    kf["month"] = kf["asof"].map(lambda d: d.replace(day=1))
    trend_parts = []
    for _, r in kf.sort_values("asof").groupby("month").tail(1).iterrows():
        t = read_kpi(r.path)
        g = t.groupby("district_key", as_index=False)[
            ["under_treatment_htn", "followup_htn", "control_htn", "diagnosed_htn",
             "under_treatment_dm", "followup_dm", "control_dm", "diagnosed_dm"]].sum()
        g["month"] = r["month"]
        trend_parts.append(g)
    trend = pd.concat(trend_parts, ignore_index=True)

    # FY_Block: rows at the latest FY as-of date (both diseases)
    fyf = files[files.kind.isin(["htn_fy", "dm_fy"])]
    fy = pd.DataFrame()
    fy_date = None
    if len(fyf):
        fy_date = fyf["asof"].max()
        parts = [read_fy(r.path, "htn" if r.kind == "htn_fy" else "dm")
                 for _, r in fyf[fyf["asof"] == fy_date].iterrows()]
        fy = pd.concat(parts, ignore_index=True)

    tf = files[files.kind == "targets"]
    targets = pd.concat([read_targets(p) for p in tf.path], ignore_index=True) if len(tf) else None

    # Block dimension (from the latest KPI file)
    sums = ["enrolled_over_30", "diagnosed_htn", "diagnosed_dm", "under_treatment_htn", "followup_htn",
            "control_htn", "under_treatment_dm", "followup_dm", "control_dm", "comorbidity_htn_dm",
            "screened_htn", "screened_dm", "examined_htn", "examined_dm",
            "screened_oral", "examined_oral", "diagnosed_oral", "under_treatment_oral",
            "screened_breast", "examined_breast", "diagnosed_breast", "under_treatment_breast",
            "screened_cervical", "examined_cervical", "via_examination", "diagnosed_cervical",
            "under_treatment_cervical", "cbac"]
    blk = kpi.groupby(["district_key", "block_key"], as_index=False).agg(
        district=("district", "min"), block=("block", "min"), **{c: (c, "sum") for c in sums})
    if targets is not None:
        blk = blk.merge(targets, on=["district_key", "block_key"], how="left")
        blk["population_basis"] = np.where(blk.pop30.notna(), "approved 30+ population",
                                           "not in the approved population list (no target)")
    else:
        blk["pop30"] = blk["enrolled_over_30"].astype(float)
        blk["population_basis"] = "proxy: enrolled 30+ (approved population not loaded)"

    if fy_date is not None:
        fys = fy.pivot_table(index=["district_key", "block_key"], columns="disease",
                             values=["screened", "examined"], aggfunc="sum")
        fys.columns = [f"fy_{a}_{b}" for a, b in fys.columns]
        blk = blk.merge(fys.reset_index(), on=["district_key", "block_key"], how="left")
        blk["scr_htn"], blk["scr_dm"] = blk.fy_screened_htn, blk.fy_screened_dm
        blk["exam_htn"], blk["exam_dm"] = blk.fy_examined_htn, blk.fy_examined_dm
        me = months_elapsed(fy_date)
    else:
        blk["scr_htn"], blk["scr_dm"] = blk.screened_htn, blk.screened_dm
        blk["exam_htn"], blk["exam_dm"] = blk.examined_htn, blk.examined_dm
        me = months_elapsed(latest_kpi["asof"])

    return {"files": files, "kpi": kpi, "kpi_asof": latest_kpi["asof"], "trend": trend, "fy": fy,
            "fy_date": fy_date, "months_elapsed": me, "block": blk}


# ---------------------------------------------------------------------------------------------- measures
def _s(df, c):
    """SUM that stays blank when every value is blank (DAX SUM behaviour)."""
    v = df[c]
    return np.nan if v.isna().all() else v.sum()


def div(a, b):
    return np.nan if (b is None or pd.isna(b) or b == 0 or pd.isna(a)) else a / b


def points(v, ind):
    c5, c4, c3, c2, c1 = BANDS[ind]
    if v is None or pd.isna(v):
        return 0
    return 5 if v > c5 else 4 if v >= c4 else 3 if v >= c3 else 2 if v >= c2 else 1 if v >= c1 else 0


def measures(b: pd.DataFrame, me: int) -> dict:
    """All indicator measures for a set of blocks (one block, a district or the state)."""
    s = {c: _s(b, c) for c in b.columns if b[c].dtype.kind in "fiu"}
    pop = s["pop30"]
    m = {"pop30": pop, "prop_target": None if pd.isna(pop) else pop * me / 12.0,
         "htn_target": pop * PARAMS["htn_case_rate"] if not pd.isna(pop) else np.nan,
         "dm_target": pop * PARAMS["dm_case_rate"] if not pd.isna(pop) else np.nan,
         "tx_target": pop * PARAMS["htn_dm_treatment_share"] if not pd.isna(pop) else np.nan,
         "cx_target": pop * PARAMS["cervical_share"] if not pd.isna(pop) else np.nan}
    scr_htn, scr_dm = s["scr_htn"], s["scr_dm"]
    exam_htn, exam_dm = s["exam_htn"], s["exam_dm"]
    z = lambda x: 0 if pd.isna(x) else x  # noqa: E731
    m["pct_01"] = 100 * div(scr_htn + z(exam_htn), m["prop_target"])
    m["pct_02"] = 100 * div(scr_dm + z(exam_dm), m["prop_target"])
    m["pct_05"] = 100 * div(s["screened_cervical"] + s["examined_cervical"] + s["via_examination"], m["cx_target"])
    m["pct_06"] = 100 * div(s["under_treatment_htn"], m["htn_target"])
    m["pct_07"] = 100 * div(s["followup_htn"], s["under_treatment_htn"])
    m["pct_08"] = 100 * div(s["control_htn"], s["under_treatment_htn"])
    m["pct_09"] = 100 * div(s["under_treatment_dm"], m["dm_target"])
    m["pct_10"] = 100 * div(s["followup_dm"], s["under_treatment_dm"])
    m["pct_11"] = 100 * div(s["control_dm"], s["under_treatment_dm"])
    m["pct_16"] = 100 * div(s["under_treatment_htn"] + s["under_treatment_dm"] - s["comorbidity_htn_dm"], m["tx_target"])
    m["ov_scr_htn"] = 100 * div(scr_htn + z(exam_htn), pop - s["diagnosed_htn"])
    m["ov_scr_dm"] = 100 * div(scr_dm + z(exam_dm), pop - s["diagnosed_dm"])
    m["ov_scr_oral"] = 100 * div(s["screened_oral"] + s["examined_oral"], pop - s["diagnosed_oral"])
    m["ov_scr_breast"] = 100 * div(s["screened_breast"] + s["examined_breast"], pop - s["diagnosed_breast"])
    m["ov_scr_cervical"] = 100 * div(s["screened_cervical"] + s["examined_cervical"] + s["via_examination"],
                                     pop - s["diagnosed_cervical"])
    parts = ["ov_scr_htn", "ov_scr_dm", "pct_06", "pct_09", "pct_07", "pct_10", "pct_08", "pct_11",
             "ov_scr_oral", "ov_scr_breast", "ov_scr_cervical"]
    m["composite_pct"] = sum(z(m[p]) for p in parts) / 11
    for i in (1, 2, 5, 16):
        m[f"pts_{i:02d}"] = points(m[f"pct_{i:02d}"], i)
    m["total_score"] = sum(m[f"pts_{i:02d}"] for i in (1, 2, 5, 16))
    m["score_pct"] = 100 * m["total_score"] / 20
    m.update({k: s[k] for k in ("under_treatment_htn", "followup_htn", "control_htn", "diagnosed_htn",
                                "under_treatment_dm", "followup_dm", "control_dm", "diagnosed_dm")})
    return m


def levels(model: dict) -> pd.DataFrame:
    b, me = model["block"], model["months_elapsed"]
    rows = []
    for _, r in b.iterrows():
        rows.append({"level": "block", "district_key": r.district_key, "block_key": r.block_key,
                     **measures(b.loc[[_]], me)})
    for dk, g in b.groupby("district_key"):
        rows.append({"level": "district", "district_key": dk, "block_key": None, **measures(g, me)})
    rows.append({"level": "state", "district_key": None, "block_key": None, **measures(b, me)})
    out = pd.DataFrame(rows)
    blocks = out.level == "block"
    ranked = blocks & out.pop30.notna()
    out.loc[ranked, "rank"] = out[ranked].groupby("district_key")["total_score"].rank(method="min", ascending=False)
    out.loc[ranked, "state_rank"] = out.loc[ranked, "total_score"].rank(method="min", ascending=False)
    d = out.level == "district"
    out.loc[d, "state_rank"] = out.loc[d, "total_score"].rank(method="min", ascending=False)
    return out


def cascade(model: dict, disease: str) -> dict:
    """HEARTS360 annual screening cascade for the whole state (all districts selected)."""
    b, fy = model["block"], model["fy"]
    fyd = fy[(fy.disease == disease) & fy.district_key.isin(b.district_key.unique())]
    pop = b.pop30.sum()
    treated = b[f"under_treatment_{disease}"].sum()
    screened = fyd.screened.sum() + fyd.examined.sum() - fyd.referred.sum()
    untreated = pop - treated
    due = untreated * model["months_elapsed"] / 12.0
    return {"population": pop, "treated": treated, "untreated": untreated, "due": due,
            "screened": screened, "gap": max(due - screened, 0), "initiated": fyd.under_treatment.sum()}


if __name__ == "__main__":
    folder = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "..", "sample-data")
    mdl = build(folder)
    st = levels(mdl).query("level == 'state'").iloc[0]
    print(f"KPI as of {mdl['kpi_asof']}, FY as of {mdl['fy_date']}, months elapsed {mdl['months_elapsed']}")
    for k in ("ov_scr_htn", "ov_scr_dm", "pct_06", "pct_07", "pct_08", "pct_09", "pct_10", "pct_11",
              "composite_pct", "total_score"):
        print(f"  {k:15s} {st[k]:.2f}")
