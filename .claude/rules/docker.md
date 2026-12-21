---
paths:
  - "docker-compose.yml"
  - "docker_build/**"
  - ".github/**"
  - "ci-tests/**"
  - "autodoc/**"
---

# Docker, config, CI and deploys

## Services (`docker-compose.yml`)

| Service (container) | Image | Port | Role |
|---|---|---|---|
| grafana (`grafana`) | built `heart360.grafana.docker` | 3000 | Dashboards |
| postgres (`postgres`) | built `heart360.pg_database.docker` (PG16 + pg_cron) | 5432 | DB. `-c app.is_central_node=${is_central_node:-false}` sets the node role |
| pgadmin | `dpage/pgadmin4:9.14` | 5050 | DB admin |
| filebrowser (`filebrowser-quantum`) | `gtstef/filebrowser:1.5.8-stable-slim` | 8080 | Upload UI → `data/upload/` |
| file-processor (`file-upload-trigger`) | `devodev/inotify` + mounted `inotify_scripts/` | | Leaf ingestion |
| exporter (`h360tk-exporter`) | built `heart360.exporter.docker` | | Leaf → zip |
| importer (`h360tk-importer`) | built `heart360.importer.docker` | | Central import |

`docker_build/docker-compose.yml` is what CI uses to build the six images (`heart360tk-grafana`, `-postgresql`, `-fileprocessor`, `-pgadmin`, `-exporter`, `-importer`).

## Configuration comes from a `.env`

- Each country deployment has its own repo with a `.env` for that country. It sets the export and import schedules, `SOURCE_KEY`, the upload protocol, the SFTP and S3 credentials, and `is_central_node`. This repo has no `.env`.
- The root compose file passes `${VAR}` straight through, so **an unset var arrives as an empty string** and the in-code `os.getenv(..., default)` defaults don't apply.
- Locally, without a `.env`:
  - The exporter (empty `SOURCE_KEY` / `UPLOAD_PROTOCOL`) exits 1, and `restart: unless-stopped` keeps restarting it. Each restart writes a failed `export_run_log` row.
  - The importer exits 0 unless `IMPORT_AGGREGATE_DATA=true`.
- A new env var reaches a container only if it's also listed under that service's `environment:`.
- Default DB passwords are duplicated across compose, `00_schemas.sql`, the datasource YAML, `autodoc/`, `ci-tests/` and `pgadmin_config/`. Change them together.

## CI (`.github/workflows/build.yml`)

Runs on **every push to any branch**:

1. Build the images, with `SOURCE_VERSION` set to the branch name.
2. Tag them (`dockertag.sh`).
3. Generate the SchemaSpy DB docs artifact (`autodoc/`).
4. Push the images to Docker Hub as `simpledotorg/heart360tk-*` (`dockerpush.sh`).
5. Run the behave tests (`run-ci.sh` → `ci-tests/`), with a JUnit report.

Tags are `:latest`, `:<branch>`, `:<branch>.<run>`, `:<branch>.<sha>` and `:<sha>`, so **any branch push overwrites `:latest`**. This is a known problem the team is fixing (see `docs/todo/debt.md`). Don't rely on `:latest`, and reference images by version tag.

## Tests (`ci-tests/`)

- behave (BDD) tests run against two Postgres images (leaf and central) and two Grafana images, tagged `VERSION` from `ci-tests/.env`. Run them with `cd ci-tests && docker compose up --exit-code-from tester`.
- They're mostly scaffolding: a calculator example, and org-unit scenarios marked `## TODO: add some assert`. They don't exercise the importer, exporter or indicators.
- Write new scenarios as `features/*.feature` with steps in `features/steps/`, using `context.leaf_db_pool` from `environment.py`. Only the leaf DB has a pool so far.

## Deploys

Each country team triggers and releases its own deployment manually, from its deployment repo and `.env`. `.github/workflows/deploy-ec2-reusable.yml` (scp, then `docker compose up` on EC2) is a reusable workflow that nothing in this repo calls.
