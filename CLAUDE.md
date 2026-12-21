# CLAUDE.md — HEARTS360 Toolkit (h360tk_grafana_core)

Context for AI coding agents (and humans) working in this repo. This file is always loaded. More detailed context for each area lives in `.claude/rules/` and loads automatically when you work on matching files (see "Where to find more" at the bottom).

## What this is

HEARTS360 Toolkit (H360TK) is a self-hosted, Grafana-based system that District Health Offices use to monitor **hypertension and diabetes** care across facilities. It takes **patient line lists** (one row per patient visit) exported from EHRs and produces facility-level dashboards, district-level dashboards, and **overdue line lists** of patients who need follow-up. EHR integrations that send line lists automatically may not exist yet. Today the files are uploaded to a watched folder.

There are three use cases: routine monitoring, **validating** H360 numbers against the EHR's own dashboards, and district-level oversight. Public docs: https://hearts360.org/toolkit/docs/.

Countries run it themselves as a `docker compose` stack. Indonesia is the main deployment so far; "puskesmas" is the Indonesian word for a primary health centre. **Leaf nodes hold real patient data (PHI)**: names, phone numbers, dates of birth and BP/blood sugar readings.

### Leaf and central nodes

The same stack runs in two roles, chosen by the Postgres setting `app.is_central_node` (set by the `is_central_node` env var):

```
 Leaf node (one per facility/district/EHR)                Central node (national/regional)
 ─────────────────────────────────────────                ────────────────────────────────
 EHR line list (CSV/XLSX)                                  importer (IMPORT_CRON)
   → FileBrowser :8080 → data/upload/                        ← SFTP: <source_key>.zip from every leaf
   → inotify → ingest_file_h360tk.py                         → org unit mapping (mapping.yaml)
   → heart360tk_schema raw tables (PHI)                      → heart360tk_reporting tables
   → views → pg_cron hourly refresh → heart360tk_reporting   → Grafana (aggregates only, no patient lists)
   → Grafana :3000
   → exporter (EXPORT_CRON) → <source_key>.zip  ──────────→
     (aggregate indicators + org units only, no PHI)
```

## Tech stack

Grafana (provisioned dashboards, `grafana/grafana:latest`, unpinned), PostgreSQL 16 with pg_cron (most business logic is SQL), Python 3.12 services (psycopg2, APScheduler, paramiko, boto3, pandas), FileBrowser Quantum, an inotify watcher, and pgAdmin. CI is GitHub Actions, which builds and pushes `simpledotorg/heart360tk-*` images to Docker Hub.

## Repo map

```
pg_init_scripts/        00_schemas.sql (roles), 01_heart360_tables.sql (the whole schema), migrations/ (hand-run)
inotify_scripts/        Leaf ingestion of uploaded line lists
exporter_scripts/       Leaf → aggregate zip
importer_scripts/       Central import (import_versions/ = one class per zip format, orgunit_mapping.py)
config/orgunit_mapping/ Central mapping rules (mapping.yaml)
grafana_provisioning/   Dashboards, datasources, grafana.ini, branding entrypoint
docker-compose.yml, docker_build/, .github/, ci-tests/, autodoc/   Stack, images, CI, behave tests, SchemaSpy
docs/                   User-facing guides; docs/todo/ = AI-readiness follow-ups and known debt
test_data/, data/sftp-upload/   Sample line list (leaf) and sample zips (central)
```

## Common commands

```bash
docker compose up -d                       # whole stack; wait 30–60s
docker compose down -v                     # ALSO wipes the DB volume. Needed to re-run pg_init_scripts
docker compose logs -f file-upload-trigger # ingestion logs
docker compose logs -f h360tk-importer     # central import logs
docker compose build grafana && docker compose up -d grafana   # rebuild one image

cp test_data/*.xlsx data/upload/           # ingest a sample line list

docker exec -it postgres psql -U heart360tk -d heart360tk_database \
  -c "SELECT heart360tk_reporting.run_refresh_with_status('manual');"   # refresh dashboards now
```

Local URLs: Grafana http://localhost:3000 (`admin`/`admin`), FileBrowser http://localhost:8080 (`admin`/`admin`), pgAdmin http://localhost:5050 (`admin@heart360.org`/`admin`), Postgres `localhost:5432`, DB `heart360tk_database`. The DB credentials in the README (`metrics_db`/`grafana_user`) are wrong. The real ones are in `pg_init_scripts/00_schemas.sql`.

**Verify changes by running the stack.** The CI tests are mostly scaffolding and there are no unit tests. Ingest `test_data/`, refresh, and check the dashboards. For central, see `.claude/rules/import-export.md`.

## Rules that apply everywhere

1. **Patient data never leaves the leaf.** Exports carry only `ref_month × org_unit_id × indicator_key × value`, org units and counts. Never add patient-level data to an export, a central import, or a log line.
2. **A schema change goes in two places**: `01_heart360_tables.sql` (fresh installs) and an idempotent `migrations/<prev>_to_<new>.sql` (existing installs). Init scripts run only on an empty volume.
3. **A new indicator touches the whole pipeline**: the view, the reporting table, the refresh list, grants, exporter and importer registries, and the dashboard. Missing a step fails silently. The checklist is in `.claude/rules/database.md`.
4. **Leaf and central both have to work.** Dashboard and SQL changes must work with `is_central_node` `true` and `false`. Patient-level panels must keep the `is_central_node` and `${isPatientsAllowed}` guards.
5. **Zip formats are a contract between versions.** Leaves in the field run older releases, so never change how an existing `import_export_version` is read. Add a new one instead.
6. **Keep the core country-neutral.** No country names, real facility names, or country data in `config/`, `data/` or dashboards. Use generic names ("Level 1", "leaf_node_1").

User-facing text (docs, dashboard banners, errors written into run logs) is plain, short and non-technical, because district health staff read it.

## Workflow

- **Jira**: the "Heart360" project (key `H360`) at https://rtsl.atlassian.net/browse/H360-<N>. Epics carry a `release-<version>` label. Branches are named after the ticket (`H360-519`), or use `fix/…`, `feature/…` or `demo/…`.
- **Branching model** (inferred from git history, so this needs revisiting with the team):
  - Each release has a version branch (`0.8.0`) and a matching tag. The GitHub **default branch is the latest release branch**, not `main`. Check `git remote show origin` before branching.
  - Ticket and fix branches open PRs into `dev-<version>` (e.g. `dev-0.8.1`).
  - `dev-<version>` merges into `<version>`, which merges into `main`. Older release branches get merged forward.
- **Commits** use conventional commits with a scope (`feat(importer): …`, `fix(dashboard): …`, `refactor(mapping): …`, `docs`, `chore`, `perf`), with lowercase subjects that describe the behavior.
- There's no PR template or CODEOWNERS.
- **Every push to any branch** builds images and pushes them to Docker Hub, overwriting `:latest`. This is known debt.
- Each country team deploys manually from its own deployment repo and `.env`.

## Where to find more

Area rules load automatically when you touch matching files. Read them directly if you need them earlier:

| File | Covers |
|---|---|
| `.claude/rules/database.md` | Schemas and roles, tables, indicator views → reporting tables → refresh, the new-indicator checklist, migrations, SQL style |
| `.claude/rules/ingestion.md` | Line list format, row rules, patient id hashing, upload debounce, file-processor behavior |
| `.claude/rules/import-export.md` | Exporter zip, central importer job, zip format versions, org unit mapping, restricted indicators |
| `.claude/rules/dashboards.md` | Dashboard layout and editing, v2 schema, team-based access control, Grafana image and branding |
| `.claude/rules/python.md` | Python conventions (importer and exporter are the reference style) |
| `.claude/rules/docker.md` | Compose services, `.env` config, CI and Docker Hub tags, behave tests, deploys |
| `docs/todo/ai-readiness.md`, `docs/todo/debt.md` | Open follow-ups and known debt |

Reference docs (not auto-loaded): `README.md` (partly stale), `docs/user-access-setup-guide.md` (0.4.0, partly stale), `docs/Grafana Data Refresh Dashboard – Visual Documentation.md`, `docs/branding-guide.md`, `config/orgunit_mapping/mapping.yaml` (worked examples), and the SchemaSpy artifact on each CI run.
