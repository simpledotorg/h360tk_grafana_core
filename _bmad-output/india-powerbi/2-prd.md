# PRD: NP-NCD Power BI (Rajasthan pilot)

*BMAD PM (John), `template-prd.md`, short form.*

## Problem and users
See the brief. Primary user: the State Nodal Officer. They are not technical and use Power BI Desktop or the Power BI Service.

## OKRs
- O1: Grafana parity. Each KR is one dashboard: its indicators match the golden CSVs exported from the Grafana package's Postgres.
- O2: No-IT operation. Monthly upload means copying files into a folder and pressing Refresh. Nothing else.

## Scope and non-goals
- Goals: the 9 pages listed in the UX spec, a folder upload, and validation.
- Non-goals:
  - patient-level HEARTS360 indicators (12-month LTFU, cohorts, overdue). The portal extract cannot supply them, and Grafana lists them as gaps too.
  - a database
  - row-level security in v1. Power BI RLS can be added later; the guide notes it.

## Invariants
1. Sum counts first, then divide. This holds at every level (block, district, state), as in Grafana and HEARTS360.
2. "Latest" means the KPI file with the latest as-of date. FY figures come from the FY workbook with the latest as-of date.
3. Population is the approved 30+ target when a Targets file is present. Otherwise it is enrolled 30+, and the page shows "provisional".
4. Block keys are upper-cased with spaces collapsed, as the Grafana `*_key` columns are.

## Shared nouns and seams
- **Data folder**: one parameter. It holds the subfolders `1 KPI extract`, `2 HTN FY report`, `3 DM FY report` and `Targets`. Files dropped at the top level are recognised by name, as in the Grafana loader.
- **As-of date**: read from the file name with the same patterns as `loader/load.py`. If there is none, the file's modified date is used.

## Journeys
1. **First setup (5 min).** Open `NPNCD-Rajasthan.pbip`, set the `DataFolder` parameter, and press Refresh.
2. **Monthly (2 min).** Download the 3 portal reports, drop them in their folders, and press Refresh. Check the "Data loaded" page for green status.
3. **Review.** Open Overview, choose a district, then go to Block Ranking and HEARTS360.

## Epic map
- E1 Ingest (Power Query)
- E2 Model + DAX
- E3 Pages
- E4 Validation
- E5 Guide

## Deferred decisions and risks
- R1: the `.pbip` is authored as text on Linux and has not been opened in Desktop yet. Mitigation: Tony opens it once before the demo. The validation script proves the logic.
- R2: the Targets file was not supplied. The prototype uses the proxy, as Grafana does.
- R3: the dates in the FY file names ("NOV", "30 sep") are unclear. The guide asks for a date in the name. For the samples we used 30 Sep 2026 and 31 Oct 2026.
- D1: whether to cap percentages at 100 before the composite average. It stays uncapped, as in Grafana, and the state has not confirmed.
