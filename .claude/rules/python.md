---
paths:
  - "**/*.py"
---

# Python conventions

Python 3.12. Dependencies are pinned inline in each Dockerfile (`docker_build/heart360.*.docker`); there's no `requirements.txt` or `pyproject.toml` for the app code. The importer and exporter are the reference style. `inotify_scripts/ingest_file_h360tk.py` is older, so don't copy its patterns.

- **Config**: module-level constants read from env at import time, then `validate_config()` at startup. A config failure calls `exit_with_*_error()`, which writes a run-log row and `sys.exit(1)`s.
- **Logging**: `log = logging.getLogger(__name__)`, not `print`. Run outcomes also go into the `*_run_log` tables so the monitoring dashboards can show them. Log failures that the dashboards need to show before a rollback, which can itself fail.
- **SQL**: parameterized only (`cur.execute(sql, params)`), with `psycopg2.sql.Identifier` / `sql.SQL` for table names. Schema-qualify (`heart360tk_reporting.…`).
- **Types**: modern hints (`str | None`, `dict[str, str]`, `frozenset[str]`). Use `NamedTuple` or frozen `@dataclass` for value types.
- **Errors**: custom exceptions carry text worded for the user who will read it on a dashboard. Examples are `ZipProblem`, `OrgUnitMappingError`, and `InfrastructureError` with a `layer`.
- **Failure isolation**: one bad input (a zip, a source, a row) must never stop the others. Don't truncate or delete good data unless the replacement has been downloaded and validated.
- **Comments and docstrings** explain *why* and the edge cases, in plain sentences. Match the density of the importer and exporter.
- **Style**: no linter or formatter is configured (a stray `# noqa: E501` suggests flake8 locally). Follow PEP 8 with 4-space indents, and match the quote style of the file you're editing (single quotes in the importer).
- There are no unit tests. Verify by running the stack (see `CLAUDE.md`).
