---
paths:
  - "grafana_provisioning/**"
  - "branding/**"
  - "docker_build/heart360.grafana.docker"
  - "docs/user-access-setup-guide.md"
  - "docs/branding-guide.md"
---

# Grafana dashboards and access control

## Layout

| Path | What |
|---|---|
| `dashboards/HEARTS360 Dashboards/heart360.home.json` | Home (uid `heart360-home`), set as `home_page` in `grafana.ini` |
| `dashboards/HEARTS360 Dashboards/heart360.hypertension-diabetes.program.json` | Main dashboard (uid `heart360_showcase`) with Hypertension, Diabetes and Overdue tabs |
| `dashboards_admin/` | Data Refresh (`heart360-data-refresh`), Leaf Node Monitoring, Central "Data source monitoring" |
| `datasources/` | `postgres-hypertension` (raw, role `heart360tk`), `postgres-hypertension-cached` (reporting tables, role `heart360tk_cached`), `postgres-grafana` (Grafana's DB), `GrafanaApi` (Infinity) |
| `config/` | `grafana.ini`, `apply_branding.sh` (the container entrypoint) |

## Editing dashboards

- Dashboards are provisioned from JSON and reloaded every 10s. **Edits made in the Grafana UI aren't saved to the repo.** Export the JSON and commit it.
- The main dashboard uses Grafana's **v2 schema** (`apiVersion: dashboard.grafana.app/v2`, `spec.elements`, `spec.layout`, `spec.variables`). Home and the admin dashboards use the classic schema.
- Most UI is HTML, CSS and Handlebars inside `marcusolsson-dynamictext-panel` (allowed by `GF_PANELS_DISABLE_SANITIZE_HTML=true`). Charts use `volkovlabs-echarts-panel`, and tables use `volkovlabs-table-panel`.
- Read aggregates from the **cached** datasource (reporting tables). Roll up with `get_descendant_ids(${org_unit})`.
- Every change must work on a leaf **and** a central node. Central-only or leaf-only content checks `COALESCE(current_setting('app.is_central_node', true), 'false')`, and the `isCentralNode` variable exposes it.
- Banner and label text is read by district health staff, so keep it plain and short.

## Access control

- Grafana local users only: no SSO, sign-up disabled, anonymous access off. Admins create users by hand (`docs/user-access-setup-guide.md`).
- **Location access is Grafana team membership, by naming convention**: `heart360tk_<level>_view_<patients|aggregated>_<slug>`.
  - `<level>` is the `hierarchy_config.var_name` (`region`, `district`, `facility`, `sub_facility`, …).
  - `<slug>` is the org unit name, lowercased with spaces turned into `_`, or `ALL`.
  - `patients` grants the overdue line list, and `aggregated` gives charts only.
  - **Renaming an org unit silently changes which team grants it.**
- The checks run in SQL against `grafana_schema.team` and `team_member` (`get_access_groups`, `get_user_visible_org_units`) through hidden dashboard variables: `userAccess`, `isAllowed`, `isPatientsAllowed`, `requiredGroups`, `isAdmin`, and `UserIsAdmin` on the admin dashboards.
- The datasources connect as one shared DB role, so **every patient-level panel must include both guards itself**: `'${isPatientsAllowed}' = '1'` and the `is_central_node <> 'true'` check. Copy them from an existing overdue-list query.
- "Admin" on the admin dashboards means Grafana `is_admin` **or** membership of any `…_ALL` team.
- Patient lists only show at facility level and below (`${selected_level} IN (3, …)`).

## Image and branding

- `docker_build/heart360.grafana.docker` builds from `grafana/grafana:latest`, which is **unpinned**. It installs the plugins and patches the title and logo with `sed`. The build fails if "Welcome to Grafana" isn't found, so a new Grafana release can break it.
- `apply_branding.sh` applies runtime overrides from `branding/` on each start: `logo.svg`, `favicon.png` (checked to be a real PNG), and `LOGIN_TITLE` from `text.env` (parsed, never sourced). See `docs/branding-guide.md`.
