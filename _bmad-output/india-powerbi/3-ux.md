# UX spec: pages and visual mapping

*BMAD UX designer (Sally), `template-ux-quick.md`.*

## Goal and surfaces
Match the Grafana layout closely. Same order, same titles, and the same tile colours: magenta = screening, blue = treatment, brown = follow-up, green = control, gold = diagnosed. The canvas is 1280 x 720 per page, with long pages set to 1280 x 1600 or more. Tabs run along the bottom, in Grafana order.

| # | Page | Grafana dashboard | Power BI visuals |
|---|---|---|---|
| 1 | Overview | npncd-overview | Cards (Annual target, 5 HTN, 5 DM, 3 x 3 cancer), column chart of composite by district, district table, scorecard matrix, line chart of follow-up/control trend |
| 2 | Block Ranking | npncd-block-ranking | 4 bar charts (top/bottom 10 districts and blocks), block table (rank, state rank, points), bar chart of score % by block, indicator % matrix, points matrix, checks table. A single-select district slicer replaces `block_district` |
| 3 | Hypertension | npncd-htn | 4 bar charts by district + block table |
| 4 | Diabetes | npncd-dm | same as Hypertension |
| 5 | HEARTS360 HTN | npncd-hearts360-htn | line of BP controlled, cascade bar, 3 trend lines, 6 cards, registrations line, compare table, 100% stacked bar of outcomes, 8 screening cards, cascade stacked bar, gaps text |
| 6 | HEARTS360 DM | npncd-hearts360-dm | same + 2 co-morbidity cards |
| 7 | Drill-down | npncd-drilldown | District/Block/PHC/Subcenter slicers, subcenter matrix, village table (Top N 1,000 by enrolled) |
| 8 | Data Quality | npncd-data-quality | completeness table, check counts, flagged blocks |
| 9 | Data Loaded | npncd-data-admin | files table: folder, report, as-of date, rows, status |

## Key flow
A District slicer at the top left of every page replaces the `$district` variable. Pages share it through slicer sync. Clicking a bar cross-filters, which replaces Grafana's click_target links.

## States and microcopy
- Provisional banner on Overview and Block Ranking when no Targets file is loaded: "Population is enrolled 30+ (targets file not loaded): scores are provisional."
- No-data state: cards show "(Blank)". The guide tells the user to check the Data Loaded page.

## Visual direction and mockups
Grafana screenshots are the reference (`india-powerbi/docs/grafana-reference/`). Power BI gaps:
- Grafana's colour-gradient stat tiles become cards with a coloured background.
- The Business Text header becomes a text box with the title.
- The "Historical vs Current month" split lines become one line. The current month is shown with a data label.

## Open questions
- Does the officer want Hindi labels? Not in v1.
