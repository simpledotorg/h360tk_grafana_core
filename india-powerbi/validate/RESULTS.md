# Validation: Power BI logic vs Grafana Postgres views

Files: `sample-data`. KPI as of 2026-11-01, FY as of 2026-10-31, months elapsed 7.

Rows: 458 here, 458 in Grafana `v_ranking`, 458 matched on level + district + block.

| Indicator | Rows compared | Mismatches | State value (Power BI logic) | State value (Grafana) |
|---|---|---|---|---|
| pop30 | 458 | 0 | 39517822.00 | 39517822.00 |
| pct_01 | 458 | 0 | 81.38 | 81.38 |
| pct_02 | 458 | 0 | 79.14 | 79.14 |
| pct_05 | 458 | 0 | 49.50 | 49.50 |
| pct_06 | 458 | 0 | 55.76 | 55.76 |
| pct_07 | 458 | 0 | 42.05 | 42.05 |
| pct_08 | 458 | 0 | 30.80 | 30.80 |
| pct_09 | 458 | 0 | 60.09 | 60.09 |
| pct_10 | 458 | 0 | 40.11 | 40.11 |
| pct_11 | 458 | 0 | 32.43 | 32.43 |
| pct_16 | 458 | 0 | 60.74 | 60.74 |
| ov_scr_htn | 458 | 0 | 52.80 | 52.80 |
| ov_scr_dm | 458 | 0 | 48.51 | 48.51 |
| ov_scr_oral | 458 | 0 | 85.86 | 85.86 |
| ov_scr_breast | 458 | 0 | 40.81 | 40.81 |
| ov_scr_cervical | 458 | 0 | 24.26 | 24.26 |
| composite_pct | 458 | 0 | 46.68 | 46.68 |
| pts_01 | 458 | 0 | 4.00 | 4.00 |
| pts_02 | 458 | 0 | 3.00 | 3.00 |
| pts_05 | 458 | 0 | 4.00 | 4.00 |
| pts_16 | 458 | 0 | 4.00 | 4.00 |
| total_score | 458 | 0 | 15.00 | 15.00 |
| score_pct | 458 | 0 | 75.00 | 75.00 |
| rank | 458 | 0 | - | - |
| state_rank | 458 | 0 | - | - |

Trend (district x month): 84 of 84 rows matched, 0 value mismatches.

| Cascade (state) | Power BI logic | Grafana |
|---|---|---|
| HTN population | 39,517,822.0 | 39,517,822.0  |
| HTN treated | 3,966,005.0 | 3,966,005.0  |
| HTN screened FYTD | 18,179,925.0 | 18,179,925.0  |
| HTN target due | 20,738,559.9 | 20,738,559.9  |
| HTN initiated FYTD | 2,322,300.0 | 2,322,300.0  |
| DM population | 39,517,822.0 | 39,517,822.0  |
| DM treated | 1,899,856.0 | 1,899,856.0  |
| DM screened FYTD | 17,939,786.0 | 17,939,786.0  |
| DM target due | 21,943,813.5 | 21,943,813.5  |
| DM initiated FYTD | 1,098,526.0 | 1,098,526.0  |

**Result: PASS** (0 mismatches, tolerance 0.05).
