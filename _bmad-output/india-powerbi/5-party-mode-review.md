# Party mode: design review round

*BMAD `bmad-party-mode`, session mode, non-interactive run on the brief, PRD, UX spec and architecture. Decisions are recorded at the end.*

📊 **Mary (Analyst):** Before anyone draws a box: the two FY workbooks are called `HTN_FY_NOV.xlsx` and `HTN_FY_30 sep_Actual.xlsx`. No year, and "NOV" isn't even a day. The Grafana loader would refuse both. So whatever we build, the date can't come from the name alone.

🏗️ **Winston (Architect):** Then the file name wins when it has a date. If it doesn't, the file's modified date is used, shifted to the last day of the previous month for the "NOV" style. And the Data Loaded page shows which rule applied, so nobody is fooled.

📋 **John (PM):** The officer will not read a rule. They'll read a red cell. Show "Out of date" on the Data Loaded page like Grafana does, and put "keep the date in the file name" in the guide. That's it.

🎨 **Sally (UX):** Grafana's tiles are gradients. Power BI cards can't do gradients without custom visuals. I'm not adding a custom visual to a state's tenant for a gradient. Flat colours, same hue per indicator family.

🏗️ **Winston:** Agreed. No custom visuals anywhere. Native visuals only, so it works under a locked-down tenant policy.

🧪 **Quinn (QA):** I care about one thing. Every number on those 9 Grafana pages has to come out the same in Power BI, or be on a list of gaps. You can't run Power BI on this Linux box, so prove the logic another way.

🏗️ **Winston:** A pandas copy of the M and DAX logic, run on the same files, diffed against Grafana's own Postgres views. If pandas matches Postgres, the DAX only has to be a faithful transcription.

🧪 **Quinn:** "Only". The DAX transcription is the risky part. I'll still want someone to open the file on Windows and eyeball three numbers against Grafana before the demo. State HTN screening, the Ajmer composite, and one block's points.

📋 **John:** Put that in the guide as a 3-number smoke test.

📊 **Mary:** Composite averages 11 uncapped percentages. Oral cancer screening is 85% and diagnosed is 0.06%. Are we sure the state means uncapped?

📋 **John:** Not our call. Grafana says "still open" and so do we. We match Grafana.

🎨 **Sally:** Block Ranking in Grafana uses a single-select district. In Power BI I'll use a single-select slicer on that page only, and not sync it with the multi-select one on the other pages. Otherwise the first click breaks everything.

🏗️ **Winston:** Fine. Also, the FY sum for ranking has to skip FY blocks that aren't in the KPI file, but the cascade includes them. Two different joins in the same SQL file. I'm keeping both on purpose and writing it down.

🧪 **Quinn:** Then the validation has to test both paths. Noted.

## Decisions
1. As-of date = file name; else the file's modified date. The source is shown on Data Loaded.
2. Native visuals only, with flat colours per indicator family.
3. Parity is proved by pandas against Grafana Postgres, plus a 3-number smoke test in Desktop.
4. The composite stays uncapped, as in Grafana. Open question for the state.
5. Single-select district on Block Ranking. Multi-select synced slicer elsewhere.
6. Two FY join paths, kept as in `03_views.sql` (AD3).
