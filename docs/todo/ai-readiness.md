# AI readiness: follow-ups

Gaps found while writing `CLAUDE.md`. Each one makes it harder for an agent (or a new developer) to make and check a change safely.

- [ ] **CI tests**: `ci-tests/` is mostly scaffolding (a calculator example, and org-unit scenarios marked `## TODO: add some assert`). Add real coverage for ingestion, the importer (v1–v3, mapping, restricted indicators), the exporter, and the indicator views.
- [ ] **Linting/formatting**: none is configured, though a stray `# noqa: E501` suggests flake8 is used locally. Agree on a tool (e.g. ruff) and add it to CI.
- [ ] **Stale files**: decide whether to delete `prepare_date.py` (still mounted into the file-processor in `docker-compose.yml`) and `pg_init_scripts/02_load_data.sh`, both from the early bulk-load path.
- [ ] **Stale docs**:
  - The README says "facility staff upload" and lists old DB credentials (`metrics_db` / `grafana_user`).
  - `docs/user-access-setup-guide.md` (release 0.4.0) describes the removed "Facility Secure" dashboards.
- [ ] **`org_unit_code`**: H360-519 (Done) asks for an optional `org_unit_code` column, but commit "remove org_unit_code" took it out. Decide whether it's still wanted, then update the ticket or the code.
- [ ] **Confirm if deploys are manual per country**: `CLAUDE.md` assumes each country team triggers and releases its own deployment, from its deployment repo and `.env`. `deploy-ec2-reusable.yml` exists, but nothing in this repo calls it. Confirm the process and update `CLAUDE.md` and `.claude/rules/docker.md` if it's different.
