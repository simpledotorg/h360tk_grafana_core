#!/usr/bin/env python3
"""Render a static HTML preview of the Overview page from the reference numbers (not Power BI)."""
import os, sys, html
sys.path.insert(0, os.path.dirname(__file__))
import reference as ref

here = os.path.dirname(os.path.abspath(__file__))
model = ref.build(os.path.join(here, "..", "sample-data"))
lv = ref.levels(model)
st = lv[lv.level == "state"].iloc[0]
dist = lv[lv.level == "district"].merge(model["block"].groupby("district_key", as_index=False)["district"].min(), on="district_key")
dist = dist.sort_values("composite_pct", ascending=False)

def tile(label, val, color, fmt="{:.1f}%"):
    v = "–" if val != val else (fmt.format(val))
    return f'<div class="t" style="background:{color}"><div class="l">{label}</div><div class="v">{v}</div></div>'

C = dict(b="#1F2A7A", s="#C2187F", t="#1E6FD9", f="#7A4A12", c="#2E7D32", d="#B7841B", g="#37474F")
mil = lambda x: f"{x/1e6:.2f} Mil"
row1 = (f'<div class="t big" style="background:{C["g"]}"><div class="l">Annual target 30+</div><div class="v">{mil(st.pop30)}</div></div>'
        '<div class="grp"><div class="h">Hypertension</div><div class="row">'
        + tile("Est. burden", st.pop30*0.18, C["b"], "{:,.0f}").replace(f"{st.pop30*0.18:,.0f}", mil(st.pop30*0.18))
        + tile("% Screening", st.ov_scr_htn, C["s"]) + tile("% Treatment", st.pct_06, C["t"])
        + tile("% Follow up", st.pct_07, C["f"]) + tile("% Control", st.pct_08, C["c"]) + '</div></div>'
        '<div class="grp"><div class="h">Diabetes</div><div class="row">'
        + tile("Est. burden", st.pop30*0.08, C["b"], "{:,.0f}").replace(f"{st.pop30*0.08:,.0f}", mil(st.pop30*0.08))
        + tile("% Screening", st.ov_scr_dm, C["s"]) + tile("% Treatment", st.pct_09, C["t"])
        + tile("% Follow up", st.pct_10, C["f"]) + tile("% Control", st.pct_11, C["c"]) + '</div></div>')
b = model["block"]; s = b.sum(numeric_only=True)
canc = ""
for c, nm in (("oral", "Oral"), ("breast", "Breast"), ("cervical", "Cervical")):
    num = s[f"screened_{c}"] + s[f"examined_{c}"] + (s["via_examination"] if c == "cervical" else 0)
    canc += (f'<div class="grp"><div class="h">{nm} cancer</div><div class="row">' + tile("% Screening", st[f"ov_scr_{c}"], C["s"])
             + tile("% Diagnosed", 100*s[f"diagnosed_{c}"]/num, C["d"], "{:.2f}%")
             + tile("% Treatment", 100*s[f"under_treatment_{c}"]/s[f"diagnosed_{c}"], C["c"]) + '</div></div>')
mx = dist.composite_pct.max()
bars = "".join(f'<div class="bar"><span>{html.escape(r.district)}</span><i style="width:{100*r.composite_pct/mx:.1f}%"></i><b>{r.composite_pct:.1f}</b></div>' for r in dist.itertuples())
page = f"""<!doctype html><html><head><meta charset="utf-8"><title>NP-NCD Overview preview</title><style>
body{{font-family:Segoe UI,Arial,sans-serif;background:#fff;color:#222;margin:16px;width:1240px}}
.top{{display:flex;justify-content:space-between;align-items:center}} .top h1{{font-size:20px;margin:0}}
.note{{color:#8A4B00;font-size:12px;margin:4px 0 10px}} .sl{{border:1px solid #bbb;padding:6px 10px;font-size:13px;border-radius:4px}}
.r{{display:flex;gap:8px;margin-bottom:10px}} .grp{{flex:1}} .h{{font-weight:600;font-size:13px;margin:0 0 4px}} .row{{display:flex;gap:6px}}
.t{{flex:1;color:#fff;border-radius:4px;padding:8px;min-height:62px}} .t .l{{font-size:12px}} .t .v{{font-size:22px;font-weight:600;margin-top:6px}}
.big{{flex:0 0 180px}} .big .v{{font-size:30px}}
.bars{{border:1px solid #ddd;padding:8px;columns:2;font-size:11px}} .bar{{display:flex;align-items:center;gap:6px;margin:2px 0;break-inside:avoid}}
.bar span{{width:110px}} .bar i{{display:block;height:10px;background:#1F2A7A}} .bar b{{font-weight:500}}
.wm{{position:fixed;right:20px;bottom:10px;color:#999;font-size:11px}}
</style></head><body>
<div class="top"><h1>Raj-Drishti | NP-NCD Dashboard - Rajasthan | Overview</h1><div class="sl">District: All ▾</div></div>
<div class="note">Provisional: population is enrolled 30+ (block targets file not loaded). KPI extract to {model['kpi_asof']:%d %b %Y}, FY reports to {model['fy_date']:%d %b %Y}.</div>
<div class="r">{row1}</div><div class="r">{canc}</div>
<div class="h">Ranking - composite score</div><div class="bars">{bars}</div>
<div class="wm">Preview rendered from validate/reference.py (same numbers as the Power BI measures). Not a Power BI screenshot.</div>
</body></html>"""
out = os.path.join(here, "..", "docs", "preview-overview.html")
open(out, "w").write(page); print(out)
