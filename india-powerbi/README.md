# NP-NCD Rajasthan dashboard in Power BI: how it works and how to use it

This rebuilds Chetan and Abhishek's Grafana dashboard (`Rajasthan_NPNCD_Grafana_Package`) as **one Power BI file**. It needs no database, server or Docker. You put the month's NCD portal reports in a folder and press **Refresh**.

![Overview preview](docs/preview-overview.png)
*Preview made from the validated numbers. It is not a Power BI screenshot. For Grafana screenshots, see `docs/grafana-reference/`.*

## 1. How it works

```
NCD portal reports  ──►  one folder  ──►  Power BI Refresh  ──►  9 report pages
 (CSV / Excel)          (PC, OneDrive      Power Query: read, clean,     Overview, Block Ranking,
                         or SharePoint)    pick latest file              Hypertension, Diabetes,
                                           DAX: add up counts, divide    HEARTS360 HTN, HEARTS360 DM,
                                                                         Drill-down, Data Quality, Data Loaded
```

- **Power Query** finds each file by its folder or file name. It reads the date from the file name and keeps the latest file of each kind. It also keeps one KPI extract per month, for the trend charts. This replaces Grafana's loader and Postgres tables.
- **DAX measures** copy the formulas in Grafana's `db/03_views.sql`. Counts are added up first and then divided, at block, district and state level. This replaces the SQL views.
  - Composite score: the average of 11 percentages.
  - Block ranking: 4 indicators, 0 to 5 points each, out of 20.
  - Also included: the HEARTS360 cascade and the source checks.
- **Checked against Grafana.** We ran the Grafana package on the sample files and compared every number. 458 rows were compared: every block, every district and the state. All of them match, as do the trends and the screening cascade. See `validate/RESULTS.md`.

## 2. First-time setup (about 5 minutes, Windows)

1. Install **Power BI Desktop** (free, from the Microsoft Store). Use a version from 2024 or later.
2. **The data lives in SharePoint** (or OneDrive for Business, which is SharePoint underneath). The model reads only from SharePoint, so the Power BI service refreshes it without a gateway. Upload a folder whose path contains `NPNCD`, with the same sub-folders as `sample-data/`:
   ```
   NPNCD/
     1 KPI extract/      all_disease_kpi_2026-11-01T23-40-29.csv   (All Disease KPI, cumulative)
     2 HTN FY report/    HTN_FY till 31 Oct 2026.xlsx
     3 DM FY report/     DM_FY till 31 Oct 2026.xlsx
     Targets/            District and Block Targets.xlsx  (optional: District Name, Block Name, Screening Target Annual)
   ```
   To try it straight away, upload the `sample-data` folder renamed to `NPNCD`.
3. Double-click **`NPNCD-Rajasthan.pbip`**. If Desktop asks, turn on *File > Options > Preview features > Power BI Project (.pbip) save option*, then restart.
4. Go to *Home > Transform data > Edit parameters*. Set **SharePointSite** to the site URL (for example `https://<tenant>.sharepoint.com/sites/NCD`; the default is a placeholder that will not load) and **SharePointFolder** to text the folder path contains (default `NPNCD`). Choose **OK**, sign in with your organisational account when asked, then **Refresh**. The first refresh takes 1 to 2 minutes.
5. **Smoke test.** Compare three numbers with Grafana on the same files:
   - Overview, HTN % Screening: 52.8% on the sample files
   - Overview, the composite score for Ajmer: 57.4
   - Block Ranking, pick Ajmer: the points for one block
6. *File > Save as* `NPNCD-Rajasthan.pbix` if you want a single file to share.

**Online.** *Publish* to a workspace and set *Scheduled refresh* to monthly or daily. The SharePoint source needs no gateway. Sharing in the Service needs Power BI Pro licences, or a Premium/Fabric workspace (F64 or higher for viewers without a licence).

## 3. Every month (about 2 minutes)

1. Download from the NCD portal:
   - the **All Disease KPI** extract (CSV)
   - the **HTN_FY** and **DM_FY** financial-year reports (Excel)
2. **Keep the date in the file name.** The portal's KPI names already include it. For FY reports, rename them like `HTN_FY till 30 Nov 2026.xlsx`. If a file has no date in its name, the dashboard uses the last day of the month before the file was saved. The **Data Loaded** page says when it did that.
3. Drop the files into their folders. Old files can stay, because the latest date wins.
4. Open the report and press **Refresh**. Check the **Data Loaded** page: each file shows its date, whether it is used, and "Up to date" or "Older than…".

**To remove data,** delete the file and refresh. (This replaces Grafana's "Clean data" button.)

## 4. Using the pages

| Page | What it shows (same as the Grafana dashboard of the same name) |
|---|---|
| Overview | Raj-Drishti tiles, composite score by district, district scorecard, follow-up and control trend |
| Block Ranking | Top and bottom 10 districts and blocks, then the blocks of **one** chosen district: rank, points, indicator %, points by indicator, source checks |
| Hypertension / Diabetes | Screening, treatment, follow-up and control by district, plus the table by block |
| HEARTS360 HTN / DM | Control trend, treatment cascade, controlled / not controlled / no visit, registrations, sub-region comparison, annual screening cascade, and indicators the portal cannot supply |
| Drill-down | Block, PHC and subcenter slicers, subcenter summary and village detail |
| Data Quality | Indicator completeness, and blocks flagged by checks 1, 2 and 7 |
| Data Loaded | Every file found, its as-of date and whether it was used |

The **District** slicer at the top carries across pages. Click any bar to cross-filter the page.

## 5. Pros and cons compared with the Grafana package

| | Power BI (this) | Grafana + Postgres |
|---|---|---|
| Set-up | Open a file. No IT needed | Docker, Postgres, file watcher, upload site |
| Monthly upload | Copy files, press Refresh | Upload in browser; loads within a minute |
| Familiar to the State | Yes, the officer already uses Power BI | New tool |
| Sharing | .pbix file, or Power BI Service (licences needed) | Any browser on the network |
| Very large history | Fine for years of monthly district data. All village rows are kept for the latest month only | Database handles any size |
| Access control | None in v1. Row-level security by district can be added | Grafana logins |
| Visuals | Native visuals only. No gradient tiles. The "Historical vs current month" split is one line | As designed |
| Formulas | Same results, in DAX (`build/build_pbip.py`) | SQL views |

## 6. Known gaps and assumptions

- **Block 30+ targets file not supplied.** Without it, population = enrolled 30+, and pages say "Provisional", as Grafana does. Add the targets workbook to `Targets\` to get the official figures. The Grafana README quotes 56.4% / 51.7% HTN / DM screening with targets.
- **Not loaded in v1:** ABHA, SHC and PHC activity files and the roster. Data Quality checks 3 to 6 need them.
- **FY file names in the samples had no year** ("HTN_FY_NOV"). We renamed them `till 30 Sep 2026` and `till 31 Oct 2026`.
- **The composite is not capped at 100,** as in Grafana. The state has not yet confirmed this.
- **Not yet opened in Power BI Desktop.** The project was generated as text on Linux. The logic is verified, but before the demo someone must open it once on Windows and run the smoke test (step 2.5). If a visual looks off, edit or recreate it in Desktop. Every measure is in the *Measures* table, sorted into folders.

## 7. Files

| Path | What |
|---|---|
| `RUN-ON-LAPTOP.md` | How to run the Grafana package and open this report on your own machine |
| `NPNCD-Rajasthan.pbip`, `*.SemanticModel/`, `*.Report/` | The Power BI project (TMDL model and report) |
| `build/build_pbip.py` | Generates the project. Edit this and re-run it, or edit in Desktop and save |
| `validate/reference.py`, `validate/check.py`, `validate/RESULTS.md` | Same logic in Python, compared with Grafana's Postgres views (`validate/golden/`) |
| `validate/lint_pbip.py` | Checks that every measure, column and visual field resolves |
| `sample-data/` | The Rajasthan sample files in the folder layout |
| `docs/grafana-reference/` | Screenshots of the 9 Grafana dashboards on the same data |
| `../_bmad-output/india-powerbi/` | BMAD brief, PRD, UX spec, architecture and party-mode review |
