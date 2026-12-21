---
paths:
  - "exporter_scripts/**"
  - "importer_scripts/**"
  - "config/orgunit_mapping/**"
  - "data/sftp-upload/**"
  - "docker_build/heart360.exporter.docker"
  - "docker_build/heart360.importer.docker"
---

# Leaf export and central import

## Exporter (leaf → zip)

`exporter_scripts/exporter.py` runs on `EXPORT_CRON` (APScheduler). Each run it writes `<SOURCE_KEY>.zip` and uploads it by `UPLOAD_PROTOCOL` (`file`, `sftp` or `s3`). The zip holds:

- `indicators.csv`: long format, `ref_month, org_unit_id, indicator_key, value`. Built from `EXPORT_TABLES` (default `DEFAULT_EXPORT_TABLES`), keeping only keys in `INDICATOR_REGISTRY` (`<table without heart360_>.<column>`).
- `orgunit.csv`: `id, name, level, parent_id`.
- `metadata.json`: `import_export_version` (`EXPORT_FORMAT_VERSION` = 3), `source_key`, `source_h360tk_version`, timestamps, facility and patient counts, and `includeIndicators`.

**Only aggregates leave the leaf.** Never add patient-level data to the zip.

## Importer (central)

`importer_scripts/importer.py` runs on `IMPORT_CRON`, only when `IMPORT_AGGREGATE_DATA=true` (otherwise it exits 0). It also polls `import_schedule_status.force_import_requested` every 5s for the dashboard's "Force import" button. Each job:

1. Load `mapping.yaml` and the restricted indicators. If they're broken, the job stops before anything is downloaded or truncated.
2. Download the zips from SFTP (`IMPORT_FOLDER_PATH`), skipping paused sources and retrying 3 times.
3. Validate each zip (`validate_zip` / `check_files`). Failures are recorded per source.
4. Hash each zip with its mapping (`import_signature`). An unchanged source is skipped. The first run after a purge or upgrade truncates the reporting tables.
5. Import each changed zip **in its own transaction**: delete that source's old rows, then load. Commit, or roll back just that source.

Outcomes go to `import_run_log` (`log_type` is `leaf_node` or `infrastructure`; `source_key` is the leaf key, or the failing layer such as `SFTP`, `Postgres`, `Mapping file` or `Importer`) and to `import_source_control` (`data_status`, `review_note`, `is_paused`, `loaded_signature`). The central "Data source monitoring" dashboard reads them. `delete_leaf_node_data()` purges one source.

## Zip formats are a contract

Leaf nodes in the field run older releases, so **never change how an existing `import_export_version` is read**. To change the format:

1. Add `import_versions/vN.py` with `ImportVersionN`, subclassing the previous version.
2. Register it in `VERSION_REGISTRY` (`import_versions/__init__.py`).
3. Bump `EXPORT_FORMAT_VERSION` in the exporter.

| Version | Data file | Notes |
|---|---|---|
| v1 | one CSV per reporting table | Rejects a zip that holds the v2 file |
| v2 | `heart360_merged_indicators.csv` | Pre-aggregated indicators |
| v3 | `indicators.csv` + `metadata.json` `includeIndicators` | Writes to `indicator_metrics` (tagged with `source_key`). The only version that skips unchanged zips (`SKIP_REIMPORT_IF_UNCHANGED`). Supports `restricted_indicator_groups` and refuses an indicator sent at two levels of one branch |

Class hooks in `base.py`:

- `REPORTING_TABLES`
- `HASHED_FILES` / `HASHED_METADATA_KEYS`
- `check_files`, `content_hash`, `delete_source_data`, `import_zip`

## Org unit mapping (`config/orgunit_mapping/mapping.yaml`)

The central admin maintains this file, keyed by leaf `source_key`. Each rule:

- selects one leaf org unit with `sourceOrgUnitId` or `sourceOrgUnitName`;
- places it with `targetOrgUnitId`, `targetOrgUnitName` and/or `targetOrgUnitHierarchy` (ancestor names, top first).

A hierarchy may start part-way down, at a unit another rule in the same block places. Descendants keep their shape (`level_shift`). A leaf with no block imports as-is, and an empty or missing file maps nothing.

`restricted_indicator_groups` is a reserved top-level key. It lists indicators that only `allowed_sources` may send. For example, only `screening_indicators` may send `screening.*`. Other sources' copies are dropped with a warning, and the rest of the zip still imports.

The module docstring in `orgunit_mapping.py` and the comments in `mapping.yaml` are the best explanation. Keep them current when you change the semantics.

## Testing locally

`data/sftp-upload/` has sample v3 zips: `leaf_node_1`–`leaf_node_3`, `screening_indicators` and `eligible_population_and_prevalence`. To run a central node, set `is_central_node=true` and `IMPORT_AGGREGATE_DATA=true`, then point the importer's SFTP settings at a server that serves these zips. `IMPORT_PROTOCOL` only supports `sftp`.

## Config

Both services read every setting from env (see `.env` in `docker.md`), and the Dockerfiles default secrets to `__CHANGE_THIS__`. The exporter also reads `SFTP_*`, `S3_*` and `EXPORT_TABLES`. These reach the container only if they're listed under the service's `environment:` in compose.
