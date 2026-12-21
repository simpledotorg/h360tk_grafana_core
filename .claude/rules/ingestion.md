---
paths:
  - "inotify_scripts/**"
  - "prepare_date.py"
  - "test_data/**"
  - "data/upload/**"
---

# Leaf ingestion: line list → raw tables

Line lists are uploaded through FileBrowser (http://localhost:8080) or copied into `data/upload/`. The `file-processor` container (`devodev/inotify`) watches that folder and runs `inotify_scripts/fileproc.sh` → `ingest_file_h360tk.py <file>`. EHR integrations that send line lists automatically may not exist yet, so today every file comes in this way.

To test, copy `test_data/*.xlsx` into `data/upload/`, watch `docker compose logs -f file-upload-trigger`, then trigger a refresh (see `CLAUDE.md`).

## Line list format

The column names are constants at the top of `ingest_file_h360tk.py`:

`Patient ID, First Name, Middle Name, Last Name, Gender, Phone Number, Date of Birth | Age, Region, District, Facility, Sub Facility, Registration Date, Visit Time, Systolic, Diastolic, Blood Sugar Type, Blood Sugar Value, Diagnosis 1, Diagnosis 2`

- The header is on row 1 (`HEADER_ROW`). CSV is faster to ingest than XLSX.
- Accepted date formats are listed in `CSV_DATE_FORMATS`.
- `HIERARCHY_LEVELS` maps columns to org unit levels (Region → District → Facility → Sub-Facility). A missing Region defaults to `Demo Region`, and a missing Facility to `UNKNOWN`. On each run, `sync_hierarchy_config` upserts `hierarchy_config` from it.
- **`patient_id`** is a SHA-256 of the EHR "Patient ID", truncated to 53 bits (`uuid_to_int_hash`). The raw EHR id isn't stored.

## Row rules

- A row with no Patient ID is skipped.
- If the visit date is missing, the registration date is used instead, and vice versa. A row with neither is skipped.
- If Date of Birth is missing, it's derived from Age relative to the registration date.
- Blood sugar: only `RBS`, `FBS`, `PPBS` and `HBA1C` are accepted, and a missing type defaults to `RBS`. An unknown type drops that reading.
- Diagnosis: only `I10` and `E11` are kept, and other codes are silently ignored. There's no fallback, so a patient with no diagnosis column gets no diagnosis row and doesn't appear in any cohort.

## Behavior to know

- `autocommit = True`, one row at a time. A failure mid-file leaves the earlier rows loaded. Re-ingesting is idempotent through the upserts.
- **On conflict, changes to patient name and phone number are ignored.** The patient upsert only updates `registration_date = LEAST(...)`.
- Every row is printed as JSON to stdout, and the summary goes to stderr. Both end up in the container logs.
- `fileproc.sh` debounces by polling size and mtime every 5s, because Docker Desktop on macOS doesn't deliver `CLOSE_WRITE` across containers. Re-uploading an identical file (same size and mtime) is skipped until the container restarts, because the processed-file state lives in `/tmp`.
- `init.sh` runs `apk add` and `pip install pandas openpyxl psycopg2-binary python-calamine` **on every container start**, so the site needs internet. `docker_build/heart360.fileproc.docker` bakes these packages in, but `docker-compose.yml` uses `devodev/inotify` with mounted scripts instead.

## Code style here

This is the oldest Python in the repo (prints, hand-built SQL through `to_sql_literal`). New code should follow `python.md`: parameterized queries and `logging`. Don't extend `to_sql_literal`.

`prepare_date.py` is a legacy one-off transformer for an Indonesian export format. It's mounted into the file-processor but never run. Don't build on it.
