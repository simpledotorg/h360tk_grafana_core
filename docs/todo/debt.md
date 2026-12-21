# Known debt

Current behavior that's documented in `CLAUDE.md` as it is. Nobody has decided yet whether it's intended or should change.

- [ ] **Grafana image is unpinned**: `docker_build/heart360.grafana.docker` builds from `grafana/grafana:latest`. A new Grafana release can change the v2 dashboard schema or break the branding `sed` patches, which grep for "Welcome to Grafana" and fail the build if it's missing.
- [ ] **File-processor installs packages on every start**: `inotify_scripts/init.sh` runs `apk add` and `pip install pandas openpyxl psycopg2-binary python-calamine` each time the container starts, so the site needs internet access. `docker_build/heart360.fileproc.docker` bakes these in, but `docker-compose.yml` uses `devodev/inotify` with mounted scripts instead.
- [ ] **Re-ingest ignores name and phone changes**: in `inotify_scripts/ingest_file_h360tk.py`, the patient upsert's `ON CONFLICT` only updates `registration_date = LEAST(...)`. A corrected patient name or phone number in a later line list is ignored.
