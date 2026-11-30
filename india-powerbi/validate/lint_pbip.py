#!/usr/bin/env python3
"""Static checks on the generated PBIP (no Power BI needed).

- every JSON file parses
- every DAX [Measure] / Table[Column] reference resolves to a measure or column in the model
- brackets and quotes balance in every DAX and M expression
- every report field (Entity.Property) exists in the model
- every M query name referenced from a table exists

    python validate/lint_pbip.py
"""
from __future__ import annotations

import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "build"))
import build_pbip as b  # noqa: E402

errors: list[str] = []


def balanced(text: str, where: str):
    # strip string literals and // comments first
    t = re.sub(r'"(?:[^"]|"")*"', '""', text)
    t = re.sub(r"//[^\n]*", "", t)
    for o, c in ("()", "[]", "{}"):
        depth = 0
        for ch in t:
            depth += (ch == o) - (ch == c)
            if depth < 0:
                break
        if depth != 0:
            errors.append(f"{where}: unbalanced {o}{c}")


columns = {t: {c["name"] for c in cols} for t, (cols, _) in b.TABLES.items()}
measures = {name for _, name, _, _ in b.MEASURES}
dupes = {n for n in measures if [m[1] for m in b.MEASURES].count(n) > 1}
if dupes:
    errors.append(f"duplicate measures: {sorted(dupes)}")

for folder, name, expr, fmt in b.MEASURES:
    where = f"measure [{name}]"
    balanced(expr, where)
    e = re.sub(r'"(?:[^"]|"")*"', '""', expr)
    for tbl, colname in re.findall(r"([A-Za-z_][A-Za-z0-9_]*)\[([^\]]+)\]", e):
        if tbl not in columns:
            errors.append(f"{where}: unknown table {tbl}")
        elif colname not in columns[tbl]:
            errors.append(f"{where}: unknown column {tbl}[{colname}]")
    for ref in re.findall(r"(?<![A-Za-z0-9_\]])\[([^\]]+)\]", e):
        if ref not in measures:
            errors.append(f"{where}: unknown measure [{ref}]")

known_queries = {n for n, *_ in b.EXPRESSIONS} | set(b.TABLES)
for n, body, *_ in b.EXPRESSIONS:
    balanced(body, f"expression {n}")
for t, (_, mexpr) in b.TABLES.items():
    balanced(mexpr, f"partition {t}")
    for ident in re.findall(r"\b(FilesIndex|KPI_Latest|Targets|fnReadKPI|fnAsOf|fnClean)\b", mexpr):
        if ident not in known_queries:
            errors.append(f"partition {t}: unknown query {ident}")

for root, _, files in os.walk(b.ROOT):
    for f in files:
        if f.endswith((".json", ".pbir", ".pbism", ".pbip")):
            p = os.path.join(root, f)
            if "sample-data" in p or "validate" in p:
                continue
            try:
                json.load(open(p, encoding="utf-8"))
            except Exception as ex:  # noqa: BLE001
                errors.append(f"{p}: invalid JSON ({ex})")

report = json.load(open(os.path.join(b.RP, "report.json"), encoding="utf-8"))
n_visuals = 0
for sec in report["sections"]:
    for vc in sec["visualContainers"]:
        n_visuals += 1
        cfg = json.loads(vc["config"])
        for sel in cfg["singleVisual"].get("prototypeQuery", {}).get("Select", []):
            ent, prop = sel["Name"].split(".", 1)
            if ent == "Measures":
                if prop not in measures:
                    errors.append(f"page {sec['displayName']}: unknown measure {prop}")
            elif prop not in columns.get(ent, set()):
                errors.append(f"page {sec['displayName']}: unknown column {ent}.{prop}")

# TMDL indentation: properties under a measure must be one tab deeper than the measure line
for root, _, files in os.walk(os.path.join(b.SM, "definition")):
    for f in files:
        lines = open(os.path.join(root, f), encoding="utf-8").read().split("\n")
        for i, line in enumerate(lines):
            if line.startswith(" "):
                errors.append(f"{f}:{i + 1}: space indentation (TMDL needs tabs)")

print(f"{len(b.TABLES)} tables, {len(measures)} measures, {len(report['sections'])} pages, {n_visuals} visuals")
if errors:
    print("\n".join(errors))
    sys.exit(1)
print("lint: OK")
