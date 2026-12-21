# CLAUDE.md — HEARTS360 Toolkit (h360tk_grafana_core)

Context for AI coding agents (and humans) working in this repo. It's a single file for now. See "Where to find more" at the bottom for the reference docs.

## What this is

HEARTS360 Toolkit (H360TK) is a self-hosted, Grafana-based system that District Health Offices use to monitor **hypertension and diabetes** care across facilities. It takes **patient line lists** (one row per patient visit) exported from EHRs and turns them into the views below. EHR integrations that send these lists automatically may not exist yet. Today the files are uploaded to a watched folder.

- **Facility-level dashboards**: each facility sees its own patients and indicators.
- **District-level dashboards**: aggregated across all facilities in the district.
- **Overdue line lists**: patients who need follow-up calls, with call outcomes.

There are three use cases: routine monitoring from EHR line lists, **validating** H360 numbers against the EHR's own dashboards, and district-level oversight. Public docs live at https://hearts360.org/toolkit/docs/.

It is shipped as a `docker compose` stack that countries run themselves (Indonesia is the main deployment so far; "puskesmas" in the UI and data is the Indonesian word for a primary health centre). The core repo must stay **country-neutral**: commit `revert(data): keep Indonesia population data and mapping rules out of the core product` shows the team pulling country data back out.

**Leaf nodes hold real patient data (PHI)**: names, phone numbers, dates of birth and BP/blood sugar readings. Correctness of indicators and keeping patient data on the leaf matter more than speed.

### Leaf and central nodes

The same stack runs in two roles, chosen by the Postgres setting `app.is_central_node` (`is_central_node=true` env var, see `docker-compose.yml`):

```
 Leaf node (one per facility/district/EHR)                Central node (national/regional)
 ─────────────────────────────────────────                ────────────────────────────────
 EHR line list (CSV/XLSX)                                  importer (APScheduler, IMPORT_CRON)
   → FileBrowser :8080 → data/upload/                        ← SFTP: <source_key>.zip from every leaf
   → inotify → ingest_file_h360tk.py                         → org unit mapping (mapping.yaml)
   → heart360tk_schema raw tables (PHI)                      → heart360tk_reporting tables
   → views → pg_cron hourly refresh → heart360tk_reporting   → Grafana (aggregates only, no patient lists)
   → Grafana :3000
   → exporter (EXPORT_CRON) → <source_key>.zip  ──────────→
     (aggregate indicators + org units only, no PHI)
```

- A **leaf** ingests line lists, computes indicators in Postgres, serves its own dashboards (including the overdue patient list), and optionally **exports aggregated indicators** as a zip.
- A **central** node only **imports** those zips (plus non-EHR sources such as screening or population files). It never sees patient rows. The dashboards hide patient-level panels and the manual refresh button when `is_central_node` is `true`.

## Tech stack

- **Grafana** (`grafana/grafana:latest`, unpinned) with plugins `volkovlabs-table-panel`, `yesoreyeram-infinity-datasource`, `marcusolsson-dynamictext-panel`, `volkovlabs-echarts-panel` and `equansdatahub-tree-panel`. Everything is provisioned from `grafana_provisioning/`, and Grafana's own DB is the same Postgres (schema `grafana_schema`).
- **PostgreSQL 16** (alpine) with **pg_cron** built from source (pinned v1.6.7) for the hourly refresh. Nearly all business logic is SQL: views, plpgsql functions and the refresh pipeline.
- **Python 3.12**: `psycopg2`, `APScheduler`, `paramiko` (SFTP), `boto3` (S3, exporter only), `PyYAML`, and `pandas`/`openpyxl` for ingestion. Versions are pinned inline in the Dockerfiles. There's no `requirements.txt` or `pyproject.toml` for the app code.
- **FileBrowser Quantum** (upload UI), **devodev/inotify** (file watcher), **pgAdmin** (DB admin, :5050).
- **CI**: GitHub Actions (`.github/workflows/build.yml`) runs on every push: build images → tag → SchemaSpy DB docs artifact → push to Docker Hub (`simpledotorg/heart360tk-*`) → behave integration tests.

## Repo map

```
docker-compose.yml                  Full local/deploy stack (grafana, postgres, pgadmin, filebrowser, file-processor, exporter, importer)
docker_build/                       One Dockerfile per image + compose file CI uses to build them
pg_init_scripts/
  00_schemas.sql                    Roles + schemas (runs once, on a fresh volume only)
  01_heart360_tables.sql            THE schema: raw tables, hierarchy functions, indicator views, reporting tables,
                                    refresh/purge functions, grants, pg_cron jobs (~2300 lines)
  02_load_data.sh                   Legacy bulk CSV load (from prepare_date.py output); not copied into the image
  migrations/X_to_Y.sql             Hand-run upgrade scripts between releases (NOT auto-run)
inotify_scripts/                    Leaf ingestion: init.sh (pip installs at startup), fileproc.sh (debounce), ingest_file_h360tk.py
exporter_scripts/exporter.py        Leaf → zip (indicators.csv + orgunit.csv + metadata.json) → file/SFTP/S3
importer_scripts/
  importer.py                       Central: SFTP download → validate → hash/skip → import, plus run logs and force-import poller
  import_versions/{base,v1,v2,v3}.py  One class per zip format (import_export_version); VERSION_REGISTRY in __init__.py
  orgunit_mapping.py                Parses config/orgunit_mapping/mapping.yaml (leaf → central placement, restricted indicators)
config/orgunit_mapping/mapping.yaml Central-node mapping rules (heavily commented example)
grafana_provisioning/
  dashboards/HEARTS360 Dashboards/  heart360.home.json (uid heart360-home), heart360.hypertension-diabetes.program.json
                                    (uid heart360_showcase, v2 schema, tabs: Hypertension/Diabetes/Overdue)
  dashboards_admin/                 Data Refresh, Leaf Node Monitoring, Central Node "Data source monitoring"
  datasources/                      postgres-hypertension (raw), postgres-hypertension-cached (reporting), postgres-grafana, GrafanaApi
  config/                           grafana.ini, apply_branding.sh (entrypoint)
branding/                           Runtime logo/favicon/title overrides (docs/branding-guide.md)
data/sftp-upload/                   Sample v3 zips (leaf_node_1..3, screening, population) for central-node testing
ci-tests/                           behave (BDD) integration tests against leaf + central DB images
autodoc/                            SchemaSpy DB documentation (run in CI)
prepare_date.py                     Legacy one-off transformer for an Indonesian export format (mounted, not run)
test_data/                          Sample 40-patient XLSX line list
```

## Common commands

```bash
docker compose up -d                       # whole stack; wait 30–60s
docker compose down -v                     # ALSO wipes the DB volume. Needed to re-run pg_init_scripts
docker compose logs -f file-upload-trigger # watch ingestion of an uploaded file
docker compose logs -f h360tk-importer     # central import logs

# Rebuild one image after changing its Dockerfile or the files baked into it
docker compose build grafana && docker compose up -d grafana

# Ingest a file without the UI: copy it into the watched folder
cp test_data/*.xlsx data/upload/

# Trigger the reporting refresh by hand (same as the Data Refresh dashboard button)
docker exec -it postgres psql -U heart360tk -d heart360tk_database \
  -c "SELECT heart360tk_reporting.run_refresh_with_status('manual');"

# Apply an upgrade migration to an existing DB
docker exec -i postgres psql -U heart360tk_root -d heart360tk_database < pg_init_scripts/migrations/0.7.0_to_0.8.0.sql

# CI integration tests (needs images tagged ${VERSION} from ci-tests/.env)
cd ci-tests && docker compose up --exit-code-from tester
```

Local URLs: Grafana http://localhost:3000 (`admin`/`admin`), FileBrowser http://localhost:8080 (`admin`/`admin`), pgAdmin http://localhost:5050 (`admin@heart360.org`/`admin`), Postgres `localhost:5432`, DB `heart360tk_database`. The README lists old DB credentials (`metrics_db`/`grafana_user`), which are wrong. The real ones are in `pg_init_scripts/00_schemas.sql`.

## Rules that apply everywhere

1. **Patient data never leaves the leaf.** The exporter sends only `ref_month × org_unit_id × indicator_key × value`, org units, and counts. Never add patient-level columns to an export, a central import, or any log line.
2. **A schema change goes in two places.** Edit `01_heart360_tables.sql` (fresh installs) **and** add the same change to `pg_init_scripts/migrations/<prev>_to_<new>.sql` (existing installs). Migrations are hand-run, wrapped in `BEGIN; … SET ROLE heart360tk;`, and must be **idempotent** (`IF NOT EXISTS`, `CREATE OR REPLACE`, guarded `DO $$` blocks).
3. **A new indicator touches the whole pipeline.** That means the view in `heart360tk_schema` → the reporting table copy (`CREATE TABLE … AS SELECT * … WHERE 1=0` + unique `(org_unit_id, ref_month)` index) → the `v_tables` array in `refresh_all_reporting_tables()` → `DEFAULT_EXPORT_TABLES` / `INDICATOR_REGISTRY` in `exporter.py` (if central should see it) → the importer version's `REPORTING_TABLES` → dashboard panels → grants for `heart360tk_cached`. Missing one fails silently: empty panels, or a "not found in export tables" warning.
4. **Leaf and central both have to work.** Any dashboard or SQL change must work with `is_central_node` `true` and `false`. Patient-level panels must keep the `COALESCE(current_setting('app.is_central_node', true), 'false') <> 'true'` guard and the `${isPatientsAllowed}` guard.
5. **Zip formats are a contract between versions.** Leaves in the field run older releases. Never change how an existing `import_export_version` is read. Add a new `ImportVersionN` (subclass the previous one), register it in `VERSION_REGISTRY`, and bump `EXPORT_FORMAT_VERSION` in the exporter.
6. **Keep the core country-neutral.** No country names, real facility names, or country-specific data in `config/`, `data/`, or dashboards. Use generic names ("Level 1", "leaf_node_1").

## Core domain

- **org_units** (`heart360tk_schema.org_units`): a dynamic `id, name, level, parent_id` tree. Levels 1–5 have fixed variable names in `hierarchy_config` (`region`, `district`, `facility`, `sub_facility`, `village`). Deeper levels are `level_N`. Uniqueness is `(name, level, parent_id)`. Helpers: `upsert_org_unit[_chain]`, `get_descendant_ids` (an id of `0`/NULL means all), `org_unit_lineage` view, `get_breadcrumb_path`, `build_drill_url`.
- **Raw clinical tables** (leaf only): `patients` (PK `patient_id` = **SHA-256 of the EHR "Patient ID", truncated to 53 bits**. The raw EHR id isn't stored), `patient_diagnoses` (`I10`/`E11` only, CHECK constraint), `encounters` (unique `patient_id, encounter_date`), `blood_pressures` and `blood_sugars` (one per encounter; types `RBS`/`FBS`/`PPBS`/`HBA1C`), `scheduled_visits`, `call_results`.
- **Line list format** (`ingest_file_h360tk.py` constants): `Patient ID, First/Middle/Last Name, Gender, Phone Number, Date of Birth | Age, Region, District, Facility, Sub Facility, Registration Date, Visit Time, Systolic, Diastolic, Blood Sugar Type, Blood Sugar Value, Diagnosis 1, Diagnosis 2`. The header is row 1, and accepted date formats are in `CSV_DATE_FORMATS`. A missing visit date falls back to the registration date and vice versa. An unknown blood sugar type drops that reading. An unknown diagnosis code is silently ignored.
- **Indicator views** (`HEART360_*` in `heart360tk_schema`): HTN `PATIENTS_REGISTERED`, `PATIENTS_UNDER_CARE`, `PATIENTS_CATEGORY`. DM `DM_PATIENTS_UNDER_CARE`, `DM_PATIENTS_CATAGORY` (misspelling is load-bearing, keep it), `BLOOD_SUGAR_CONTROLLED`/`SEVERITY`/`MISSED_VISITS`, `DM_BP_CONTROL`. Overdue: `OVERDUE_PATIENTS` (patient-level), `OVERDUE_START_OF_MONTH`, `OVERDUE_PATIENTS_CALLED`, `OVERDUE_RETURNED_TO_CARE`, `COHORT_PATIENT_DETAILS`. They're monthly (`ref_month`) per **leaf** `org_unit_id`. Dashboards roll up via `get_descendant_ids`.
- **Reporting tables** (`heart360tk_reporting.*`, same names): plain tables that `refresh_all_reporting_tables()` truncates and refills from the views. They used to be materialized views (see `migrations/0.4.0_to_0.5.0.sql`). pg_cron runs `run_refresh_with_status('cron')` hourly, and the Data Refresh dashboard calls `start_async_refresh()`. Status lives in `reporting_table_refresh_status`/`_log`, and a per-minute watchdog resets stuck runs. **Dashboards read these tables, so uploads aren't visible until a refresh.**
- **Central import** (`heart360tk_reporting`): `import_source_control` (per-`source_key` status, pause, `loaded_signature` used to skip unchanged zips), `import_run_log`/`export_run_log` (`log_type` `leaf_node`|`infrastructure`), `import_schedule_status` (singleton, holds `force_import_requested`, polled every 5s), `import_facility_mapping` (leaf org unit → central org unit), `indicator_metrics` (v3 generic `indicator_key` rows, tagged with `source_key`), and `delete_leaf_node_data()` (purge one source).
- **Zip formats**: v1 = one CSV per reporting table. v2 = `heart360_merged_indicators.csv`. v3 = `indicators.csv` (long format) + `metadata.json` `includeIndicators`. v3 is the only one that skips unchanged zips, and it supports `restricted_indicator_groups` (e.g. only the `screening_indicators` source may send `screening.*`). The current exporter writes v3.
- **Org unit mapping** (`mapping.yaml`, central only): per `source_key`, rules select a leaf org unit by `sourceOrgUnitId`/`sourceOrgUnitName` and place it via `targetOrgUnitId`/`targetOrgUnitName`/`targetOrgUnitHierarchy`. A leaf with no block imports as-is. A broken file stops the whole import job before anything is truncated.

## Auth and access control

- **Grafana local users only** (no SSO). `GF_USERS_ALLOW_SIGN_UP=false`, anonymous off. Admins create users by hand (`docs/user-access-setup-guide.md`).
- **Location access = Grafana team membership by naming convention**: `heart360tk_<level>_view_<patients|aggregated>_<slug>`, where the slug is the lowercase org unit name with spaces → `_`, or `ALL`. `patients` grants the overdue line list, and `aggregated` gives charts only. The SQL reads `grafana_schema.team`/`team_member` directly (`get_access_groups`, `get_user_visible_org_units`, and the hidden `userAccess`/`isAllowed`/`isPatientsAllowed` dashboard variables). **Renaming an org unit silently changes which team grants it.**
- **"Admin" in the dashboards** means Grafana `is_admin` (server admin) **or** a member of any `…_ALL` team, including `aggregated` ones. That's the `UserIsAdmin` variable on the admin dashboards.
- **The checks live in the dashboard SQL** (the hidden variables above), and the datasources connect as one shared DB role. So every new patient-level panel has to include the `${isPatientsAllowed}` guard itself (rule 4).
- **DB roles** (`00_schemas.sql`): `heart360tk` (owner of the app schemas, used by ingestion/importer/exporter and the raw datasource), `heart360tk_cached` (read-mostly, used by the cached datasource), `grafana` (Grafana's own DB plus a few grants), and `heart360tk_root` (superuser, init only).

## Code conventions

- **Python** (importer/exporter are the reference style; `ingest_file_h360tk.py` is older):
  - Module-level config read from env at import time, then `validate_config()` → `exit_with_*_error()` (logs a run-log row, `sys.exit(1)`).
  - Use `logging` (`log = logging.getLogger(__name__)`), not `print`. Run outcomes also go into `*_run_log` tables so the monitoring dashboards can show them.
  - **Parameterized SQL** (`cur.execute(sql, params)`, `psycopg2.sql.Identifier` for table names). Don't extend the hand-quoted `to_sql_literal` pattern in the ingestion script.
  - Modern type hints (`str | None`, `dict[str, str]`, `frozenset[str]`), `NamedTuple`/frozen `dataclass` for value types, and custom exceptions for "worded for the user" errors (`ZipProblem`, `OrgUnitMappingError`, `InfrastructureError` with a `layer`).
  - Docstrings and comments explain **why** and edge cases in plain sentences (e.g. "Recorded before the rollback, which fails too when the connection is gone…"). Match that.
  - One bad zip must never stop the others. Never truncate reporting tables unless at least one zip downloaded and validated. Per-zip work runs in its own transaction.
- **SQL**: uppercase keywords and `HEART360_*` view names, CTE-heavy views with a `KNOWN_MONTHS` month spine, `DATE_TRUNC('month', …)`, `LOWER(patient_status) <> 'dead'`, and `EXISTS` on `patient_diagnoses` for the disease cohort. Comment non-obvious indicator logic inline. Schema-qualify in functions (`heart360tk_schema.`/`heart360tk_reporting.`).
- **Dashboards** are provisioned JSON. The main dashboard uses Grafana's **v2 schema** (`apiVersion: dashboard.grafana.app/v2`, `spec.elements`/`spec.layout`), and home/admin are classic. Most UI is HTML/CSS/Handlebars inside `marcusolsson-dynamictext-panel` (`GF_PANELS_DISABLE_SANITIZE_HTML=true`). Editing in the Grafana UI doesn't persist: export the JSON and commit it. Provisioning reloads files every 10s.
- **No linter, formatter, or unit tests are configured.** A stray `# noqa: E501` suggests someone runs flake8 locally. Keep to PEP 8, 4-space indent, single quotes in the importer and single/double as the file already uses.
- **User-facing text** (README, docs, dashboard banners, errors written into run logs) is plain, short and non-technical, because district health staff read it.

## Workflow

- **Jira**: the "Heart360" project (key `H360`) at https://rtsl.atlassian.net/browse/H360-<N>. Epics carry a `release-<version>` label (e.g. `release-0.8.0`). Branch names are the ticket key (`H360-519`), or `fix/…`, `feature/…`, `demo/…` for unticketed work.
- **Branching model** (inferred from git history, so this needs revisiting with the team):
  - Each release has a branch named by version (`0.6.0`, `0.6.1`, `0.7.0`, `0.8.0`), and each release is tagged (`0.8.0`). The **GitHub default branch is the latest release branch** (`0.8.0` now). Check `git remote show origin` before branching.
  - Ticket branches (`H360-<N>`) and `fix/…` branches open PRs into the release's `dev-<version>` branch (`dev-0.8.0`). Up to 0.7.0, they merged straight into the version branch.
  - `dev-<version>` merges into `<version>`, which then merges into `main` (PR #103, `0.8.0` → `main`). Older release branches get merged forward (`0.6.1` → `0.7.0` → `dev-0.8.0`).
  - Patch work goes on the next `dev-` branch (`dev-0.8.1` is open). Its latest commit freezes CI builds on a branch once that branch's release tag exists.
- **Commit messages** use conventional commits with a scope: `feat(importer): …`, `fix(dashboard): …`, `refactor(mapping): …`, `docs(…)`, `chore(…)`, `perf(docker): …`. Subjects are lowercase, describe the behavior, and are often long.
- There's no PR template or CODEOWNERS.
- **Every push to any branch builds and pushes all six images to Docker Hub**, tagged `:latest`, `:<branch>`, `:<branch>.<run>`, `:<branch>.<sha>` and `:<sha>`. So **any branch push overwrites `:latest`**. This is a known problem the team is fixing. Don't rely on `:latest`, and reference images by version tag.
- **Deploys are manual.** Each country team triggers and releases its own deployment, from its deployment repo and `.env`. `deploy-ec2-reusable.yml` (scp + `docker compose up` on EC2) is a reusable workflow that nothing in this repo calls.
- A release that changes the schema needs a migration script `migrations/<prev>_to_<new>.sql`. Releases without schema changes have none (e.g. 0.6.x → 0.7.0).

## Gotchas

- **Init scripts run only on an empty volume.** Edits to `00_`/`01_*.sql` do nothing to an existing DB. Use `docker compose down -v` (destroys data) locally, or a migration.
- **Configuration comes from a `.env`.** Each country deployment has its own repo with a `.env` for that country, which sets the exporter/importer schedules, `SOURCE_KEY`, upload protocol and SFTP/S3 credentials. This repo has no `.env`. The root `docker-compose.yml` passes `${VAR}` straight through, so unset vars arrive as empty strings and the in-code `os.getenv(..., default)` defaults don't apply. Locally, without a `.env`, the exporter (empty `SOURCE_KEY`/`UPLOAD_PROTOCOL`) exits 1 and `restart: unless-stopped` loops it, writing a failed `export_run_log` row each time. The importer exits 0 when `IMPORT_AGGREGATE_DATA` isn't `true`. A new env var reaches a container only if it's also listed under that service's `environment:` in compose.
- **Default DB passwords appear in several places**: `docker-compose.yml`, `00_schemas.sql`, datasource YAML, `autodoc/`, `ci-tests/` and `pgadmin_config/`. They must agree, so change them all together.
- The file-processor container `pip install`s pandas etc. **on every start** (`init.sh`), so it needs internet. `docker_build/heart360.fileproc.docker` exists, but compose uses `devodev/inotify` with mounted scripts instead.
- `fileproc.sh` debounces by polling size/mtime every 5s, because Docker Desktop on macOS doesn't deliver `CLOSE_WRITE`. Re-uploading an identical file is skipped until the container restarts (state in `/tmp`).
- Ingestion uses `autocommit = True` and commits row by row. A failure mid-file leaves the rows before it loaded. Re-ingest is idempotent through the upserts. On conflict, changes to patient name and phone number are ignored; only `registration_date = LEAST(...)` is updated.
- `patients.registration_date` is NOT NULL, and every view's month spine starts at `min(registration_date)`, so one bad old date (e.g. 1900) creates a huge month series and slows the refresh.
- `HEART360_DM_PATIENTS_CATAGORY` (sic) is referenced by that spelling in SQL, the exporter and the importer. Don't rename one place.
- `grafana/grafana:latest` is unpinned. A Grafana release can break the v2 dashboard schema or the branding `sed` patches in `heart360.grafana.docker` (it greps for "Welcome to Grafana" and fails the build if that's not found).
- `ci-tests/` is mostly scaffolding: a calculator example and org-unit scenarios marked `## TODO: add some assert`. It doesn't exercise the importer, exporter or indicators. **Verify changes by running the stack**: ingest `test_data/`, refresh, and check the dashboards. For central, set `is_central_node=true`, `IMPORT_AGGREGATE_DATA=true`, and point the importer at `data/sftp-upload/` zips.
- Stale docs: the README says "Facility staff upload CSV or Excel" and mentions `metrics_db`. `user-access-setup-guide.md` (labelled release 0.4.0) describes "Facility Secure" dashboards that were since merged into one tabbed dashboard.
- `prepare_date.py` and `02_load_data.sh` are legacy, from an early Indonesian bulk-load path. Don't build on them.

## Where to find more

| File | Covers |
|---|---|
| `README.md` | Install, architecture, data flow, refresh behavior (partly stale) |
| `docs/user-access-setup-guide.md` | Team naming convention, who sees what |
| `docs/Grafana Data Refresh Dashboard – Visual Documentation.md` | Refresh dashboard states and admin-only behavior |
| `docs/branding-guide.md` | Logo/favicon/title overrides |
| `config/orgunit_mapping/mapping.yaml` | Worked example of every mapping rule type |
| `importer_scripts/orgunit_mapping.py` (module docstring) | Mapping semantics |
| SchemaSpy artifact on each CI run | Generated DB schema docs |
| https://hearts360.org/toolkit/docs/ | Public user/admin documentation |
