---
paths:
  - "pg_init_scripts/**"
  - "autodoc/**"
  - "pgadmin_config/**"
---

# Database: schema, indicators, refresh, migrations

Nearly all business logic is SQL in `pg_init_scripts/01_heart360_tables.sql` (~2300 lines): raw tables, hierarchy functions, indicator views, reporting tables, refresh and purge functions, grants, and pg_cron jobs. Postgres 16 (alpine), with **pg_cron** built from source (pinned v1.6.7) in `docker_build/heart360.pg_database.docker`.

## Schemas and roles

`00_schemas.sql` creates them:

- `heart360tk_schema`: raw tables, views and helper functions.
- `heart360tk_reporting`: reporting tables, import/export bookkeeping, refresh functions.
- `grafana_schema`: Grafana's own database.

| Role | Used by |
|---|---|
| `heart360tk` | Owns the app schemas. Used by ingestion, importer, exporter and the raw Grafana datasource |
| `heart360tk_cached` | Read-mostly. Used by the cached datasource (`searchPath: heart360tk_reporting,…`) |
| `grafana` | Grafana's own DB, plus a few grants for hierarchy and access checks |
| `heart360tk_root` | Superuser, init only |

When you add a table, view or function that dashboards read, add the matching `GRANT`s for `heart360tk_cached` (and `grafana` if access-check SQL needs it). They're at the bottom of `01_heart360_tables.sql`.

## Schema changes go in two places

1. Edit `01_heart360_tables.sql`. It only runs for **fresh installs**, because the Postgres entrypoint runs init scripts only on an empty volume. Locally, `docker compose down -v` (destroys data) re-runs them.
2. Add the same change to `pg_init_scripts/migrations/<prev>_to_<new>.sql` for **existing installs**. Migrations are hand-run (`docker exec -i postgres psql -U heart360tk_root -d heart360tk_database < …`), start with `BEGIN; SET ROLE heart360tk; SET search_path TO heart360tk_schema;`, and must be **idempotent**: use `IF NOT EXISTS`, `CREATE OR REPLACE`, and guarded `DO $$` blocks.

A release without schema changes has no migration (e.g. 0.6.x → 0.7.0). `02_load_data.sh` is a legacy bulk-CSV loader (it reads `prepare_date.py` output) and isn't copied into the image. Don't build on it.

## Tables

- **org_units**: a dynamic `id, name, level, parent_id` tree, unique on `(name, level, parent_id)`. Levels 1–5 have fixed variable names in `hierarchy_config` (`region`, `district`, `facility`, `sub_facility`, `village`); deeper levels are `level_N`. Helpers:
  - `upsert_org_unit` / `upsert_org_unit_chain`
  - `get_descendant_ids` (an id of `0` or NULL means all)
  - the `org_unit_lineage` view
  - `get_breadcrumb_path`, `build_drill_url`, `get_child_level_name`
  - `get_access_groups`, `get_user_visible_org_units` (see `dashboards.md`)
- **Raw clinical tables** (populated on leaf nodes only):
  - `patients`: the PK `patient_id` is a hash of the EHR id (see `ingestion.md`).
  - `patient_diagnoses`: a CHECK constraint allows only `I10` and `E11`.
  - `encounters`: unique on `patient_id, encounter_date`.
  - `blood_pressures` and `blood_sugars`: one each per encounter.
  - `scheduled_visits`, `call_results`.
- **Central bookkeeping** (`heart360tk_reporting`): `import_source_control`, `import_run_log`, `export_run_log`, `import_schedule_status`, `import_facility_mapping`, `indicator_metrics`. See `import-export.md`.

## Indicator views → reporting tables → refresh

- **Views** (`HEART360_*` in `heart360tk_schema`):
  - HTN: `PATIENTS_REGISTERED`, `PATIENTS_UNDER_CARE`, `PATIENTS_CATEGORY`.
  - DM: `DM_PATIENTS_UNDER_CARE`, `DM_PATIENTS_CATAGORY`, `BLOOD_SUGAR_CONTROLLED`, `BLOOD_SUGAR_SEVERITY`, `BLOOD_SUGAR_MISSED_VISITS`, `DM_BP_CONTROL`.
  - Overdue: `OVERDUE_PATIENTS` (patient-level), `OVERDUE_START_OF_MONTH`, `OVERDUE_PATIENTS_CALLED`, `OVERDUE_RETURNED_TO_CARE`, `COHORT_PATIENT_DETAILS`.

  Each is monthly (`ref_month`) per **leaf** `org_unit_id`. Dashboards roll up through `get_descendant_ids`.
- **Reporting tables** (`heart360tk_reporting.*`, same names) are plain tables. `refresh_all_reporting_tables()` truncates them and refills them from the views. They used to be materialized views (see `migrations/0.4.0_to_0.5.0.sql`).
- **Refresh**:
  - pg_cron runs `run_refresh_with_status('cron')` hourly, and the Data Refresh dashboard calls `start_async_refresh()`.
  - Status is kept in `reporting_table_refresh_status` and `reporting_table_refresh_log`.
  - A per-minute pg_cron watchdog (`reset_stale_refresh_status`) resets stuck runs.
  - Dashboards read the reporting tables, so **new uploads aren't visible until a refresh**.

### Adding an indicator (it fails silently if you miss a step)

1. Add or extend the view in `heart360tk_schema`.
2. Add the reporting table copy: `CREATE TABLE IF NOT EXISTS heart360tk_reporting.X AS SELECT * FROM heart360tk_schema.X WHERE 1=0;` plus a unique `(org_unit_id, ref_month)` index.
3. Add it to the `v_tables` array in `refresh_all_reporting_tables()`.
4. Grant `SELECT` to `heart360tk_cached`.
5. If central should see it, add it to `DEFAULT_EXPORT_TABLES` / `INDICATOR_REGISTRY` in `exporter_scripts/exporter.py` and to the importer version's `REPORTING_TABLES` (see `import-export.md`).
6. Add the dashboard panels.
7. Repeat steps 1–4 in a migration.

## SQL conventions

- Uppercase keywords and `HEART360_*` view names.
- Views are CTE-heavy and built on a `KNOWN_MONTHS` month spine (`generate_series` from `min(registration_date)` to the current month, using `DATE_TRUNC('month', …)`).
- The disease cohort is `LOWER(patient_status) <> 'dead'` plus an `EXISTS` on `patient_diagnoses` for `I10` or `E11`.
- Comment non-obvious indicator logic inline, as the existing views do.
- Schema-qualify names inside functions (`heart360tk_schema.` / `heart360tk_reporting.`).

## Gotchas

- `HEART360_DM_PATIENTS_CATAGORY` (sic) is referenced by that spelling in SQL, the exporter and the importer. Don't rename it in only one place.
- `patients.registration_date` is NOT NULL, and every view's month spine starts at `min(registration_date)`. One bad old date (e.g. 1900) creates a huge month series and slows every refresh.
- Default DB passwords are duplicated in `00_schemas.sql`, `docker-compose.yml`, `grafana_provisioning/datasources/*.yml`, `autodoc/`, `ci-tests/` and `pgadmin_config/`. They must agree, so change them all together.
- SchemaSpy (`autodoc/`) generates schema docs as a CI artifact on every build.
