# Architecture spine: Power BI only

*BMAD architect (Winston), `template-arch-spine.md`, short form.*

## Context and inherited invariants
The source of truth is `Rajasthan_NPNCD_Grafana_Package`:
- `db/01_schema.sql`: tables
- `db/02_config_rajasthan.sql`: rates and bands
- `db/03_views.sql`: formulas
- `loader/load.py`: file parsing
- `grafana/dashboards/*.json`: panel SQL

We copy semantics, not code.

## Design paradigm and boundaries
```
 Portal reports (.csv/.xlsx)        Power BI file (.pbip / published dataset)
 ┌──────────────────────┐  Refresh  ┌───────────────────────────────────────────────┐
 │ DataFolder            │ ───────► │ Power Query (M)                                │
 │  1 KPI extract/*.csv  │          │  Files → classify by folder/name → as-of date  │
 │  2 HTN FY report/*.xlsx│         │  KPI_Village (latest file, village grain)      │
 │  3 DM FY report/*.xlsx│          │  KPI_Trend   (latest file per month, district) │
 │  Targets/*.xlsx|csv   │          │  FY_Block    (latest FY date, block x disease) │
 └──────────────────────┘          │  District, Block (+Pop30 from Targets/proxy)   │
   local, OneDrive or               │  Params, Bands (Rajasthan config, inline)      │
   SharePoint folder                ├───────────────────────────────────────────────┤
                                    │ DAX measures (sum, then divide)                │
                                    ├───────────────────────────────────────────────┤
                                    │ 9 report pages                                 │
                                    └───────────────────────────────────────────────┘
```

## Invariants and decisions
- **AD1: No Postgres.** All of `03_views.sql` maps to M (reshape, filter, latest-file choice) or DAX (sum, divide, band points, rank). Nothing needs SQL.
- **AD2: Star model.**
  - `District` 1→* `Block` 1→* `KPI_Village`
  - `District` 1→* `KPI_Trend`
  - `Block` 1→* `FY_Block`
  - All relationships are single direction.
- **AD3: FY handling.** Ranking and screening measures use FY rows only for blocks in the KPI file (iterate `Block`), as `v_block_input_base` does through `LEFT JOIN fys`. The cascade uses all FY rows of the selected districts (`TREATAS`), as `v_screening_cascade` does.
- **AD4: Points.** `Bands` rows are read in measures: above cut_5 = 5, at least cut_4 = 4, and so on down to 1. A blank value = 0.
- **AD5: Months elapsed** = ((month − 4 + 12) mod 12) + 1 of the FY as-of date. If no FY file is loaded, the KPI as-of date is used.
- **AD6: Unranked blocks.** Once Targets are loaded, blocks with no target have Pop30 blank. They are excluded from ranks but kept in totals.
- **AD7: The upload pipeline is the folder.** On the Service, a SharePoint folder source refreshes on schedule with no gateway. A local folder needs a personal gateway or Desktop refresh.

## Stack
Power BI Desktop (Nov 2026+) with the PBIP format, a TMDL semantic model and a legacy `report.json` report (opens in all PBIP-capable versions). Python 3 + pandas for validation only.

## Structural seed
```
india-powerbi/
  NPNCD-Rajasthan.pbip
  NPNCD-Rajasthan.SemanticModel/definition/{model,tables/*.tmdl,relationships.tmdl,expressions.tmdl}
  NPNCD-Rajasthan.Report/{definition.pbir,report.json}
  build/build_pbip.py        generates the two folders above
  validate/reference.py      the same logic in pandas
  validate/check.py          compares with the Grafana golden CSVs
  sample-data/               Rajasthan sample files in the folder layout
```

## Explicitly deferred
ABHA, activity and roster files. RLS by district. Map visual.

## Open questions
Whether the State wants a Power BI Service workspace (Pro licences) or Desktop only.
