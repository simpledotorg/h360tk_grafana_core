# Run both dashboards on your laptop

Neither dashboard has a web link yet. The Grafana version only ran inside a cloud workspace that can't be reached from outside, and the Power BI version hasn't been published. Follow these steps to open both on your own machine.

## A. Grafana: your colleague's package (Mac or Windows)

You need **Docker Desktop**, installed and running.

1. Unzip `Rajasthan_NPNCD_Grafana_Package.zip` and open a terminal in the `Rajasthan_NPNCD_Grafana Package` folder.
2. Run `cp .env.example .env`. On Windows, use `copy .env.example .env`. You can change the 4 passwords in `.env` if you like.
3. Run `docker compose up -d --build`. The first start takes a few minutes, because Docker downloads Postgres, Grafana and the uploader.
4. **Upload the data** at http://localhost:8080.
   - User: `admin`
   - Password: the value of `FILEBROWSER_ADMIN_PASSWORD` (`change-me-four` by default)

   Put each file in its folder:

   | Folder | File |
   |---|---|
   | `1 KPI extract` | `all_disease_kpi_…csv` |
   | `2 HTN FY report` | `HTN_FY…xlsx` |
   | `3 DM FY report` | `DM_FY…xlsx` |

   Before uploading the FY files, rename them so the name has a date, for example `HTN_FY till 31 Oct 2026.xlsx`. If there is no date in the name, the file is dated the day you upload it. Each file loads within a minute. Check the `results` folder for a note on each file.
5. **Open the dashboards** at http://localhost:3000.
   - User: `admin`
   - Password: the value of `GF_SECURITY_ADMIN_PASSWORD` (`change-me-three` by default)

   Start on **NP-NCD Overview**. The other dashboards are under *Dashboards*.
6. To stop, run `docker compose down`. To stop and delete all loaded data, run `docker compose down -v`.

**If the Grafana password doesn't work:**
1. **Check that you're on the right Grafana.** If another Grafana, such as the HEARTS360 toolkit, already uses port 3000, the browser opens that one. Run `docker compose ps` in this folder and use the port shown for the `grafana` service.
2. **Reset the password.** Grafana sets the admin password only the first time it starts. If it started earlier with another password, `.env` no longer applies. Run:
   `docker compose exec grafana grafana cli admin reset-admin-password NewPassword123`
   Then log in as `admin` / `NewPassword123`.

If ports 3000 or 8080 are already in use, change them in `docker-compose.yml`. For example, `"3300:3000"` for Grafana and `"8380:80"` for uploads, then use those port numbers in the browser.

## B. Power BI prototype (Windows)

You need **Power BI Desktop** (free, from the Microsoft Store).

1. Get the branch `h360-426-kca1bm` of `simpledotorg/h360tk_grafana_core`. On GitHub: *Code > Download ZIP* for that branch, or use `git clone`.
2. Double-click `india-powerbi/NPNCD-Rajasthan.pbip`. If Desktop asks, turn on *File > Options > Preview features > Power BI Project (.pbip)* and restart.
3. Upload the `india-powerbi/sample-data` folder to SharePoint or OneDrive for Business, in a folder whose path contains `NPNCD`. Then go to *Home > Transform data > Edit parameters*. Set **SharePointSite** to the site URL and **SharePointFolder** to `NPNCD`. Choose **OK**, sign in with your organisational account, then **Refresh**. (The model reads only from SharePoint, so it no longer reads a local folder.)
4. **Smoke test.** Check three numbers against Grafana:
   - Overview, HTN % Screening: **52.8%**
   - Overview, composite score for Ajmer: **57.4**
   - Block Ranking, Ajmer: the points for one block
5. **To get a link others can open:** *Home > Publish* to a Power BI workspace, then *Share* the report. Viewers need Power BI Pro, unless the workspace is on Premium or Fabric capacity.

There is no separate login for Power BI. Use your own Microsoft or Power BI account.

See `README.md` for the monthly upload steps and how the report works.

## C. Power BI in the browser only (no Desktop)

The browser can't open a `.pbip` file. It can load this project straight from GitHub through **Fabric Git integration**. This needs a workspace on Fabric or Premium capacity (a Fabric trial works) and admin rights on that workspace.

1. **Put the data in SharePoint or OneDrive for Business.** Upload the `sample-data` folder (`1 KPI extract`, `2 HTN FY report`, `3 DM FY report`, `Targets`) to a document library.
2. **Connect the workspace to GitHub.**
   - Open the workspace and go to *Workspace settings > Git integration*.
   - Connect GitHub with a personal access token that can read `simpledotorg/h360tk_grafana_core`.
   - Choose branch `h360-426-powerbi-sharepoint` and folder `india-powerbi`, then **Connect and sync**. The `NPNCD-Rajasthan` semantic model and report appear in the workspace.
3. **Point the model at the data.**
   - Open the semantic model and go to *Settings > Parameters*.
   - Set **SharePointSite**, for example `https://<tenant>.sharepoint.com/sites/<site>`. The default is a placeholder and will not load.
   - Set **SharePointFolder** to text in the folder path, such as the folder name you uploaded (default `NPNCD`).
4. *Settings > Data source credentials*: sign in with **OAuth2**. Then **Refresh now**, and set a scheduled refresh if you want one. The model reads only from SharePoint, so no gateway is needed.
5. **Open the report and Share it.** That gives you the link to send.
