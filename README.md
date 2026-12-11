# HEARTS360 Toolkit — core

This repository holds the core code of the HEARTS360 Toolkit. It is not deployed anywhere. It builds the Docker images, and the Leaf Node and Central Node repositories deploy those images.

Full user and admin documentation: **https://hearts360.org/toolkit/docs/**

New to the project? Start with [ARCHITECTURE.md](ARCHITECTURE.md) for an overview of the components and data flow.

## Contents

- [What the HEARTS360 Toolkit is](#what-the-hearts360-toolkit-is)
- [What this repository is](#what-this-repository-is)
- [What's inside](#whats-inside)
- [Docker images and versions](#docker-images-and-versions)
- [Run it locally for development](#run-it-locally-for-development)
- [How it works](#how-it-works)
- [Leaf Node and Central Node](#leaf-node-and-central-node)
- [Configuration](#configuration)
- [User access and admin dashboards](#user-access-and-admin-dashboards)

---

## What the HEARTS360 Toolkit is

The HEARTS360 Toolkit is an open-source dashboard for hypertension and diabetes care. It reads the patient list exported from an electronic health record (EHR) and turns it into dashboards that show:

- **Hypertension:** how many patients are under care and how many have their blood pressure under control.
- **Diabetes:** how many patients have their blood sugar under control.
- **Overdue patients:** a list of patients who missed a follow-up visit, so staff can call them back.

Dashboards can be viewed for one facility or for a whole district, region or country.

HEARTS is the [World Health Organization's package](https://www.who.int/publications/i/item/9789241511377) for managing hypertension and diabetes in primary care. The **HEARTS indicators** are its standard measures, such as patients under care, blood pressure control and missed visits.

**Who it is for**

- Health programmes and EHR vendors that have patient data but no dashboard for the HEARTS indicators.
- Facility and district health teams that track hypertension and diabetes care.
- National or state teams that want one dashboard combining data from several EHRs.

**Main use cases**

| Use case | What happens |
| --- | --- |
| Routine monitoring | Facility staff upload their monthly patient list as a CSV or Excel file. The dashboards update and show trends, control rates and patients who need follow-up. |
| Dashboard validation | Staff upload a line list and compare the charts with their EHR's own reports to find data entry errors. |
| District oversight | Every facility uploads its data. The district team sees all facilities together without needing access to each one. |
| National dashboard | Several toolkits send their summary numbers (never patient records) to one Central Node that shows the whole country. |

## What this repository is

`h360tk_grafana_core` is the shared base. It contains the dashboards, database schema, upload processing, exporter and importer. It does **not** contain any country's settings or data, and it is **never deployed** on its own.

Only the Leaf Node and Central Node repositories are deployed.

Each Leaf Node and Central Node has its own small repository. It holds a `docker-compose.yml`, a `.env` file, branding and, for a Leaf Node, the script that reads that country's file format. It pulls the images built here and is the repository you deploy to a server.

| Repository | Node | Used for |
| --- | --- | --- |
| [h360tk_demo](https://github.com/simpledotorg/h360tk_demo) | Leaf Node | Demo |
| [h360tk_indonesia](https://github.com/simpledotorg/h360tk_indonesia) | Leaf Node | Indonesia |
| [h360tk_philippines](https://github.com/simpledotorg/h360tk_philippines) | Leaf Node | Philippines |
| [h360tk_india](https://github.com/simpledotorg/h360tk_india) | Leaf Node | India |
| [h360tk_central_dashboard](https://github.com/simpledotorg/h360tk_central_dashboard) | Central Node | National dashboard |
| [h360tk_indonesia_central_dashboard](https://github.com/simpledotorg/h360tk_indonesia_central_dashboard) | Central Node | Indonesia national dashboard |

A change made here reaches a Leaf Node or Central Node only when its repository moves to a new image version (see [Upgrade a Leaf Node or Central Node](#upgrade-a-leaf-node-or-central-node)).

## What's inside

### Containers

| Container | Port | What it does |
| --- | --- | --- |
| **Grafana** (`grafana`) | 3000 | Shows the dashboards. Handles login, users and teams. |
| **PostgreSQL** (`postgres`) | 5432 | Stores patient data, the summary tables that dashboards read, and Grafana's own settings. Runs the hourly refresh with `pg_cron`. |
| **FileBrowser** (`filebrowser-quantum`) | 8080 | Web page for uploading CSV and Excel files. |
| **File processor** (`file-upload-trigger`) | — | Watches the upload folder and loads each new file into the database. |
| **Exporter** (`h360tk-exporter`) | — | Leaf Node only. Packs the summary numbers into a zip and sends it to the Central Node on a schedule. |
| **Importer** (`h360tk-importer`) | — | Central Node only. Collects zips from Leaf Nodes and other sources and loads them. |
| **pgAdmin** (`pgadmin`) | 5050 | Web tool for looking inside the database. Optional, for admins and developers. |

### Folders

| Folder | What it holds |
| --- | --- |
| `docker_build/` | One Dockerfile per image, and the compose file CI uses to build them. |
| `grafana_provisioning/` | Dashboards (`dashboards/` for users, `dashboards_admin/` for admins), data sources, Grafana settings and the default logo. |
| `pg_init_scripts/` | SQL that creates a new database. `migrations/` holds the upgrade scripts for existing databases. |
| `inotify_scripts/` | The file processor: watches for uploads and runs the ingest script `ingest_file_h360tk.py`. |
| `exporter_scripts/` | The exporter. |
| `importer_scripts/` | The importer, one module per zip format (`import_versions/v1.py`, `v2.py`, `v3.py`) and the org unit mapping logic. |
| `config/orgunit_mapping/` | Example `mapping.yaml` that tells a Central Node where each source's places sit in its hierarchy. |
| `branding/` | Logo and login title. See [docs/branding-guide.md](docs/branding-guide.md). |
| `pgadmin_config/` | Pre-configured database connection for pgAdmin. |
| `data/` | Local folders: `upload/` (files from FileBrowser), `export/` (exporter output), `sftp-upload/` (sample zips for a Central Node). |
| `test_data/` | A sample patient file to try the toolkit with. |
| `ci-tests/` | Behaviour tests run by CI after each build. |
| `autodoc/` | Generates database documentation (SchemaSpy) in CI. |
| `docs/` | Guides for user access, branding and the Data Refresh dashboard. |
| `.github/workflows/` | CI: build, tag and push images, then run tests. Also holds `deploy-ec2-reusable.yml`, which the Leaf Node and Central Node repositories call to deploy themselves to a server. |

## Docker images and versions

### Images built from this repository

All images are published on Docker Hub under `simpledotorg`:

| Image | Built from |
| --- | --- |
| `simpledotorg/heart360tk-grafana` | `docker_build/heart360.grafana.docker` |
| `simpledotorg/heart360tk-postgresql` | `docker_build/heart360.pg_database.docker` |
| `simpledotorg/heart360tk-fileprocessor` | `docker_build/heart360.fileproc.docker` |
| `simpledotorg/heart360tk-exporter` | `docker_build/heart360.exporter.docker` |
| `simpledotorg/heart360tk-importer` | `docker_build/heart360.importer.docker` |
| `simpledotorg/heart360tk-pgadmin` | `docker_build/heart360.pgadmin.docker` |

FileBrowser is not built here. The Leaf Node repositories use the upstream `gtstef/filebrowser` image.

### How releases are tagged

Image tags follow the **branch name**. CI ([.github/workflows/build.yml](.github/workflows/build.yml)) builds all six images on every push and tags them with:

| Tag | Example |
| --- | --- |
| Branch name | `0.8.0`, `dev-0.8.0` |
| Branch name + build number | `0.8.0.142` |
| Branch name + commit | `0.8.0.c9e765d…` |
| Commit | `c9e765d…` |
| `latest` | The most recent build of **any** branch |

A release works like this:

1. Create a branch named after the version, for example `0.8.0`. Each push to it rebuilds the `0.8.0` images.
2. When the release is final, create a git tag with the same name (`0.8.0`). From then on CI skips builds on that branch, so the `0.8.0` image can never change.
3. A fix to a released version gets a new patch branch and tag, for example `0.6.1` after `0.6.0`.

Released versions so far: `0.4.0`, `0.5.0`, `0.5.1`, `0.6.0`, `0.6.1`, `0.7.0`, `0.8.0`. Release notes are on the [Releases page](https://hearts360.org/toolkit/docs/releases/).

> Don't run a Leaf Node or Central Node on `latest`. It changes with every push to any branch, including feature branches.

### How a Leaf Node or Central Node chooses a version

Each Leaf Node and Central Node repository sets one line in its `.env` file:

```ini
HEART360TK_VERSION=0.8.0
```

Its `docker-compose.yml` uses that value for every HEARTS360 image:

```yaml
image: simpledotorg/heart360tk-grafana:${HEART360TK_VERSION}
```

A test node can point at a development branch instead. For example, `h360tk_demo` uses `HEART360TK_VERSION=dev-0.8.0`.

### Upgrade a Leaf Node or Central Node

Follow the upgrade guide for the target version on the [Releases page](https://hearts360.org/toolkit/docs/releases/). In short:

1. **Back up the database.**

   ```bash
   docker exec postgres sh -c 'pg_dump -U "$POSTGRES_USER" -Fc heart360tk_database -f /tmp/backup.dump'
   docker cp postgres:/tmp/backup.dump ./heart360_backup.dump
   ```

2. **Change the version** in `.env`, for example `HEART360TK_VERSION=0.8.0`.
3. **Pull and restart.**

   ```bash
   docker compose pull
   docker compose up -d
   ```

4. **Run the database migration, if the release has one.**
5. **Restart Grafana** with `docker restart grafana`, then check the dashboards.

**When is a database change involved?** Only when the release ships a file named `<from>_to_<to>.sql` in [pg_init_scripts/migrations/](pg_init_scripts/migrations/):

| Upgrade | Database migration |
| --- | --- |
| 0.4.0 → 0.5.0 | `0.4.0_to_0.5.0.sql` |
| 0.5.0 → 0.5.1 | `0.5.0_to_0.5.1.sql` |
| 0.5.1 → 0.6.0 | `0.5.1_to_0.6.0.sql` |
| 0.6.0 → 0.6.1 | None |
| 0.6.1 → 0.7.0 | None |
| 0.7.0 → 0.8.0 | `0.7.0_to_0.8.0.sql` |

The migrations are copied into the PostgreSQL image. Run one like this:

```bash
docker exec postgres psql -U heart360tk_root -d heart360tk_database -v ON_ERROR_STOP=1 \
  -f /docker-entrypoint-initdb.d/migrations/0.7.0_to_0.8.0.sql
```

It succeeded only if the last line is `COMMIT`. When you skip versions, run each migration in order. A **new** installation needs no migration: its database is created at the current version.

## Run it locally for development

This repository's `docker-compose.yml` builds the images from the local code so you can develop and test changes. It is **not** used for deployment. To install a real Leaf Node or Central Node, use its repository and follow [Install a Leaf Node](https://hearts360.org/toolkit/docs/install/leaf-node/) or [Set up a Central Node](https://hearts360.org/toolkit/docs/install/central-node/) instead.

### 1. Install

You need Docker with Docker Compose (Docker Desktop on Mac or Windows), Git, and at least 4 GB of free memory.

```bash
git clone git@github.com:simpledotorg/h360tk_grafana_core.git
cd h360tk_grafana_core
```

### 2. Start

```bash
docker compose up -d --build
```

The first start builds the images and takes a few minutes. Check that everything is running:

```bash
docker compose ps
```

The exporter and importer need settings from a `.env` file (see [Configuration](#configuration)). Without one they stop at startup. The dashboards and uploads work without them.

### 3. Log in

| Service | URL | Login |
| --- | --- | --- |
| Dashboards (Grafana) | http://localhost:3000 | `admin` / `admin` (Grafana asks you to change it) |
| File upload (FileBrowser) | http://localhost:8080 | `admin` / `admin` |
| Database (pgAdmin) | http://localhost:5050 | `admin@heart360.org` / `admin` |
| PostgreSQL | `localhost:5432`, database `heart360tk_database` | App user `heart360tk`; password in `docker-compose.yml` |

### 4. Upload a sample file

1. Open FileBrowser at http://localhost:8080.
2. Upload the sample file from [test_data/](test_data/).
3. Watch it load:

   ```bash
   docker compose logs -f file-processor
   ```

CSV loads faster than Excel (`.xlsx`), but both work.

### 5. Refresh the data

The data is in the database now, but the charts don't show it until the summary tables are refreshed. That happens on its own every hour. To see it now:

1. Open the **Data Refresh Dashboard**: http://localhost:3000/d/heart360-data-refresh
2. Click **⟳ Refresh Dashboard** and confirm.
3. Wait until the status goes **Queued → Refreshing… → All Good**.
4. Open the Hypertension, Diabetes or Overdue dashboard.

### Stop and update

```bash
docker compose stop          # stop, keep the data
docker compose up -d --build # rebuild after pulling new code
```

> This compose file keeps the database inside the container. `docker compose down` deletes it, and the next start begins with an empty database. The Leaf Node and Central Node repositories keep the database in a `.database/` folder on the host.

## How it works

```mermaid
flowchart LR
    A[Staff upload a<br/>CSV or Excel file] --> B[FileBrowser<br/>saves it to data/upload]
    B --> C[File processor<br/>loads it into PostgreSQL]
    C --> D[Refresh: every hour,<br/>or by an admin]
    D --> E[Summary tables]
    E --> F[Grafana dashboards]
```

1. **Upload.** A user uploads a patient list in FileBrowser. A Leaf Node can also receive files by FTP or SFTP on a schedule, as `h360tk_demo` does.
2. **Process.** The file processor notices the new file, waits until it has finished uploading, and runs the ingest script. The script reads the patients, visits, blood pressures and blood sugars and saves them in PostgreSQL. Each Leaf Node repository supplies an ingest script for its own file format, for example `ingest_file_puskesmas.py` in `h360tk_indonesia`.
3. **Refresh.** Dashboards read precomputed summary tables, not the raw data. A `pg_cron` job refreshes them at the start of every hour. An admin can start a refresh at once from the Data Refresh Dashboard.
4. **Dashboards.** Grafana shows the refreshed numbers. Each user sees only the places their team gives them access to.

For detailed diagrams of these flows, see [ARCHITECTURE.md](ARCHITECTURE.md).

## Leaf Node and Central Node

A HEARTS360 setup has one or two parts.

**Leaf Node.** A toolkit installed by an EHR or health programme on its own server. It stores patient-level data, shows its own dashboards, and works on its own. Patient data never leaves it.
Guide: [Install a Leaf Node](https://hearts360.org/toolkit/docs/install/leaf-node/)

**Central Node.** The national or state dashboard. It holds **summary numbers only** (counts and totals per place and month) from many sources, with no patient records. It has no upload page or overdue list, and it does not run the hourly refresh.
Guide: [Set up a Central Node](https://hearts360.org/toolkit/docs/install/central-node/)

**How they connect**

```mermaid
flowchart LR
    L1[Leaf Node A<br/>exporter] -- zip by SFTP --> S[(Central Node<br/>SFTP folder)]
    L2[Leaf Node B<br/>exporter] -- zip by SFTP --> S
    E[EHR that already<br/>calculates indicators] -- zip by SFTP --> S
    S --> I[Importer] --> D[Central Node<br/>dashboards]
```

1. On each Leaf Node the **exporter** runs on a schedule (`EXPORT_CRON`, usually 5 minutes after the hourly refresh). It packs the summary numbers and the list of places into `<SOURCE_KEY>.zip` and uploads it by SFTP, to S3 or to a local folder.
2. On the Central Node the **importer** checks the SFTP folder on a schedule (`IMPORT_CRON`) and loads each new zip.
3. `config/orgunit_mapping/mapping.yaml` tells the Central Node where each source's places sit in the national hierarchy. See [Org unit mapping](https://hearts360.org/toolkit/docs/admin/org-unit-mapping/).
4. An EHR that already calculates the indicators can send the zip itself without installing a Leaf Node. See [Send aggregate data](https://hearts360.org/toolkit/docs/send-data/).

A node becomes a Central Node when PostgreSQL starts with `app.is_central_node=true`.

## Configuration

Each Leaf Node and Central Node repository sets these in its `.env` file. The defaults are those in the code; a repository's `.env` may override them.

**General**

| Setting | Default | What it does |
| --- | --- | --- |
| `HEART360TK_VERSION` | — | Image version the node runs, for example `0.8.0`. Set in each Leaf Node and Central Node repository. |
| `is_central_node` | `false` | `true` makes the node a Central Node. |
| `POSTGRES_HOST` | `postgres` | Database host for the exporter and importer. |
| `POSTGRES_DB` | `heart360tk_database` | Database name. |
| `POSTGRES_USER` | `heart360tk` | Database user for the exporter and importer. |
| `POSTGRES_PASSWORD` | — (required) | Password of that user. |
| `GF_PASSWORD` | `admin` | Grafana admin password. The Leaf Node and Central Node repositories pass it as `GF_SECURITY_ADMIN_PASSWORD`. |

**Exporter (Leaf Node)**

| Setting | Default | What it does |
| --- | --- | --- |
| `SOURCE_KEY` | — (required) | Name of this Leaf Node. The zip is called `<SOURCE_KEY>.zip`. Must match the source on the Central Node. |
| `EXPORT_CRON` | `0 * * * *` | When to export (cron format). `h360tk_demo` and `h360tk_philippines` use `5 * * * *`, after the hourly refresh. |
| `UPLOAD_PROTOCOL` | `file` | `file`, `sftp` or `s3`. |
| `UPLOAD_DEST_PATH` | `/export` | Folder for `file` mode. |
| `SFTP_HOST`, `SFTP_USER`, `SFTP_PASSWORD` | — | Central Node SFTP server. Required for `sftp`. |
| `SFTP_PORT` | `22` | SFTP port. The Central Node's SFTP container listens on `2222`. |
| `SFTP_DEST_PATH` | `/upload` | Folder on the SFTP server. |
| `SFTP_TIMEOUT` | `60` | Seconds before an SFTP connection gives up. |
| `S3_BUCKET`, `S3_ACCESS_KEY`, `S3_SECRET_KEY` | — | Required for `s3`. Optional: `S3_REGION`, `S3_KEY_PREFIX`, `S3_ENDPOINT_URL`. |

**Importer (Central Node)**

| Setting | Default | What it does |
| --- | --- | --- |
| `IMPORT_AGGREGATE_DATA` | `false` | Must be `true`, or the importer exits. |
| `IMPORT_CRON` | `0 * * * *` | When to check for new zips. The Central Node repositories use `10 * * * *`, after the exporters. |
| `IMPORT_PROTOCOL` | `sftp` | Only `sftp` is supported. |
| `IMPORT_FOLDER_PATH` | `/export` | Folder on the SFTP server to read. The Central Node repositories use `/upload`. |
| `SFTP_HOST`, `SFTP_PORT`, `SFTP_USER`, `SFTP_PASSWORD`, `SFTP_TIMEOUT` | —, `22`, —, —, `60` | SFTP server to read from. Inside the Central Node this is the `sftp` container on port `22`. |

**Fixed values**

| What | Value |
| --- | --- |
| Hourly dashboard refresh | Minute 0 of every hour (`pg_cron`, Leaf Nodes only) |
| Branding | `branding/logo.svg`, `branding/favicon.png`, `branding/text.env` (see [docs/branding-guide.md](docs/branding-guide.md)) |

## User access and admin dashboards

**User access.** Users and teams are managed in Grafana. A user's team decides which places they see and whether they can see patient-level lists.

- [docs/user-access-setup-guide.md](docs/user-access-setup-guide.md)
- [User access on the docs site](https://hearts360.org/toolkit/docs/admin/user-access/)

**Admin dashboards.** These are in Grafana's **Admin** folder and only admins can use them.

| Dashboard | Node | What it is for | Guide |
| --- | --- | --- | --- |
| Data Refresh Dashboard | Leaf | Refresh the dashboard data now and see past refreshes. | [docs/Grafana Data Refresh Dashboard – Visual Documentation.md](<docs/Grafana Data Refresh Dashboard – Visual Documentation.md>), [Refresh data](https://hearts360.org/toolkit/docs/install/refresh-data/) |
| Leaf Node - Monitoring Dashboard | Leaf | See the last export status and recent export attempts to the Central Node. | [Leaf export errors](https://hearts360.org/toolkit/docs/fix/leaf-export-errors/) |
| Data source monitoring | Central | See each source as Received or Failed, start an import, pause or purge a source. | [Add and manage data sources](https://hearts360.org/toolkit/docs/admin/data-sources/) |

**Other guides**

- [Branding](docs/branding-guide.md): change the logo, tab icon and login title.
- [Troubleshooting](https://hearts360.org/toolkit/docs/fix/): file errors, admin errors and missing numbers.
