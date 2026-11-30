# Brief: NP-NCD Rajasthan dashboard in Power BI

*BMAD analyst (Mary), using `template-brief.md`. Fast track, 30 Nov 2026.*

## Executive summary
Chetan and Abhishek rebuilt Rajasthan's Raj-Drishti NP-NCD dashboard in Grafana + Postgres. It runs on the monthly NCD portal extracts and adds HEARTS360 views. The State Nodal Officer works in Power BI. We will rebuild the same dashboard as one Power BI file. The officer drops the month's files into a folder and presses Refresh. There is no server, database or Docker.

## Problem
- The Grafana package needs Docker, Postgres, a file watcher and an upload site. A state office cannot run that without IT help.
- The old Power BI dashboard is out of date. The new Grafana definitions (composite score, block ranking, HEARTS360 cascade) exist only in SQL.

## Solution
A Power BI Project (`.pbip`) that holds:
- Power Query steps for every portal file type the Grafana loader accepts (KPI extract, HTN_FY, DM_FY, block 30+ targets).
- DAX measures that copy `db/03_views.sql`, formula by formula. They add counts up first and then divide.
- 9 report pages, one per Grafana dashboard.

## What makes it different
- Same numbers as Grafana. A Python check compares them with Grafana's Postgres views.
- The upload step is a folder. It works locally, on OneDrive or on SharePoint. Power BI Service can refresh it on a schedule without a gateway.

## Who it serves
- State Nodal Officer (NP-NCD): reads Overview and Block Ranking monthly, and downloads the portal reports.
- District officers: filter to their district.
- RTSL / HEARTS360 team: compares HEARTS360 indicators.

## Success criteria
- Every indicator on the 9 Grafana dashboards is either shown in Power BI with the same value (within 0.1 percentage points) or listed as a known gap.
- A first-time user goes from files to a filled dashboard in under 10 minutes using the guide.

## Scope
In scope:
- KPI, HTN_FY, DM_FY and Targets files
- all Overview, Block Ranking, HTN, DM and HEARTS360 indicators
- Drill-down
- Data Quality checks 1, 2 and 7
- a Data Loaded page

Out (v1):
- ABHA, SHC and PHC activity files and roster: checks 3 to 6
- the purge button (delete the file instead)
- a map

## The ask
Build it now on branch `h360-426-kca1bm`, in demo-ready form. Tony opens it on Windows before the demo.

## Vision
One template per state. Only the `Params` and `Bands` tables change between states, as `02_config_<state>.sql` does in Grafana.
