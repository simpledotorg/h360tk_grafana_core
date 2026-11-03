# Migrate from v0.6.1 to v0.7.0

*Folder: Upgrading between versions*

**Quick summary:** Version 0.7.0 lets the national dashboard (Central Node) accept monthly patient counts sent straight from an EHR, in the new v2 zip format. It also makes imports safer and error messages clearer. **There's no database change and no migration script.** You only change the version number. This guide applies to both **Leaf Nodes** and **Central Nodes**.

# Overview

| Area | In 0.6.1 | In 0.7.0 | Applies to |
|---|---|---|---|
| Data the national dashboard accepts | Zips from HEARTS360 Toolkit Leaf Nodes (v1 format) | v1 zips, and v2 zips sent straight from an EHR | Central |
| One broken zip | Could stop the import for every EHR | Fails on its own. Other zips still import. | Central |
| Error messages | Basic checks only | New checks with clear fixes, such as "name the file ehr-daffodil.zip". v2 errors list every problem with its line number. | Central |
| **Data available?** column after a failed zip | Could still say **Available** | Says **No data** | Central |
| **New rule:** zip name must match `source_key` | Not checked | A zip named differently fails | Central |
| Leaf Node dashboards, uploads and exports | No change | No change | Leaf |
| Database | No change | No change | Both |
| `.env` and `docker-compose.yml` | No change | Only `HEART360TK_VERSION` changes | Both |

**Leaf Nodes see no change in 0.7.0.** We recommend you upgrade anyway, so your Leaf Node and the national dashboard run the same version.

To learn about the v2 format, see [Send aggregate data to the national dashboard (v2 format)](LINK).

# Before you begin

* [ ] You're running version `0.6.1`. Check `HEART360TK_VERSION` in your `.env` file. If you're on `0.6.0`, follow [Migrate from v0.6.0 to v0.6.1](https://rtsl.atlassian.net/wiki/spaces/HT/pages/244711425) first.
* [ ] You have enough free disk space to download the new Docker images.
* [ ] You've backed up the database and your `.env` file (steps below).

**Why back up when nothing in the database changes?** It takes a minute and protects you if a step goes wrong. Your own changes in `.env` and `docker-compose.yml` stay as they are, because this upgrade only edits the version line.

Open a terminal in the folder that has your `docker-compose.yml` and `.env` files, then run:

## Back up the database

```bash
docker exec postgres pg_dump -U heart360tk_root -Fc heart360tk_database > heart360_backup_before_0.7.0_upgrade.dump
```

This command prints nothing when it works. Check that the file exists and isn't empty:

```bash
ls -lh heart360_backup_before_0.7.0_upgrade.dump
```

## Back up the config file

```bash
cp .env .env.0.6.1.bak
```

# Upgrade steps

Leaf Nodes and Central Nodes follow the same steps.

## Step 1. Write down one number

Open Grafana and write down one number from a dashboard, such as **% Controlled BP**. Note the location you selected. You'll compare it after the upgrade.

## Step 2. Stop the toolkit

```bash
docker compose down
```

Don't add `-v`. `docker compose down -v` can delete your data.

## Step 3. Change the version

In `.env`, change this line:

```bash
HEART360TK_VERSION=0.6.1
```

to:

```bash
HEART360TK_VERSION=0.7.0
```

Don't change anything else.

## Step 4. Download the new images

```bash
docker compose pull
```

## Step 5. Start the toolkit

```bash
docker compose up -d
docker compose ps
```

All services should show as running.

# Check the upgrade

## Both nodes

* [ ] The Hypertension and Diabetes dashboard opens and shows the same number you wrote down in step 1.
* [ ] Users, teams and permissions are unchanged.

## Leaf Node only

* [ ] The Overdue Patient List shows patients for a user with patient-level access.
* [ ] FileBrowser login works, and a test file uploads and is processed once.

## Central Node only

* [ ] The Overdue list tab is hidden.
* [ ] Open **Dashboards › Admin › Data source monitoring** and click **Force import**. Each source shows **Received**, or **Failed** with a reason in the Error column.

![Data source monitoring after the upgrade. A failed import says what to fix.](images/fig9-monitoring.png)

# Troubleshooting

| Problem | What to do |
|---|---|
| Will I lose data, users or permissions? | No. 0.7.0 doesn't change the database. Back up first anyway. |
| Containers don't start | Run `docker compose ps` and `docker compose logs --tail=100` to find the error. |
| `docker compose pull` says the image isn't found | Check the version line in `.env` is exactly `HEART360TK_VERSION=0.7.0`, with no spaces. |
| A source that worked in 0.6.1 now shows **Failed** with `does not match source_key` | 0.7.0 checks that the zip name matches `source_key`. Rename the zip as the message says. Leaf Nodes already name their zips this way, so this only affects zips made or renamed by hand. |
| Dashboards don't open | Run `docker restart grafana` and reload the page. |
| The upgrade can't be fixed | Roll back (next section). |

# Roll back to 0.6.1

## Step 1. Stop the toolkit

```bash
docker compose down
```

## Step 2. Restore the config file

```bash
cp .env.0.6.1.bak .env
```

## Step 3. Start the toolkit

```bash
docker compose pull
docker compose up -d
docker compose ps
```

## Step 4 (only if data was damaged). Restore the database

This replaces everything in the database with the backup. Make sure you use the right backup file.

```bash
docker compose stop grafana
docker exec -i postgres pg_restore -U heart360tk_root -d heart360tk_database --clean --if-exists --no-owner < heart360_backup_before_0.7.0_upgrade.dump
docker compose up -d
```

## Step 5. Check the rollback

* [ ] `HEART360TK_VERSION` in `.env` is `0.6.1`.
* [ ] Dashboards open and show your data.
* [ ] Central Node: v2 zips now fail. That's expected on 0.6.1.
