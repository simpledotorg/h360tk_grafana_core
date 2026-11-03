# A. Release History: new entry at the top

*Page: HEARTS360 Toolkit — Release History. Add as a new expand above v0.6.1, in the same style.*

**Expand title:** v0.7.0: Send monthly counts straight from your EHR

How-to: [Migrate from v0.6.1 to v0.7.0](LINK) · [Send aggregate data to the national dashboard (v2 format)](LINK)

**For EHR vendors that already calculate the HEARTS indicators**

- **Send aggregate data (v2 format):** Your EHR can now send monthly patient counts for each facility straight to the national dashboard, without installing the toolkit. You upload one zip with three files. The national dashboard adds up the numbers for every level above. ([view guide](LINK))

  ![](images/fig1-flow.png)

**For the national dashboard receiving data from multiple EHRs (Central Node)**

- **Two formats at once:** The national dashboard accepts zips from toolkit Leaf Nodes (v1) and from EHRs (v2) side by side.
- **Safer imports:** One broken zip no longer stops the import for every EHR. Before, a zip that couldn't be read, or a `source_key` written as a number, stopped the whole run.
- **Clearer errors in Data source monitoring:** New checks catch common mistakes and say how to fix them, for example a zip name that doesn't match its `source_key`. For v2 files, every problem is listed with its line number. When a zip fails, **Data available?** now shows **No data** instead of **Available**.

  ![](images/fig9-monitoring.png)

**For EHRs connected to the toolkit (Leaf Nodes)**

- **No change.** Leaf Nodes keep sending data in the v1 format. Upgrade to keep the same version as your national dashboard.

---

# B. Installation Guide: changes

*Page: Installation Guide. Two changes: a new section at the top, and fixes to outdated facts. Everything else stays.*

## B1. New section at the top: "Choose your setup"

> ## Choose your setup
>
> There are three ways to connect to HEARTS360. Pick the one that fits your system.
>
> | You are | What you have | What to do |
> |---|---|---|
> | **A health program or EHR vendor without the HEARTS indicators** | A patient list from your electronic health record (EHR), but no system that calculates BP control, patients under care and the other HEARTS indicators | **Install the toolkit as a Leaf Node.** It calculates the indicators, shows them on its own dashboard and sends them to the national dashboard. Follow this guide from [Quickstart](#quickstart-local). |
> | **An EHR vendor that already calculates the HEARTS indicators** | Monthly counts for each facility, such as patients with controlled BP | **Don't install anything.** Send your counts as a zip file. See [Send aggregate data to the national dashboard (v2 format)](LINK). |
> | **A national or state team** | Data coming from several Leaf Nodes or EHRs | **Install the national dashboard (Central Node).** See [Set up a new Central Node](LINK to "Upgrade a Central Node" › Set Up a New Central Node). |

## B2. Fixes to outdated facts

| Where on the page | Now says | Change to | Why |
|---|---|---|---|
| Quickstart and Step 2: Grafana password | `your_secure_password` | "The password set in `GF_PASSWORD` in your `.env` file." | Since 0.6.1, the password lives in `.env`. The old value is wrong. |
| Quickstart: upload | Only the SFTPGo web admin (port 8090) | Add: "Or upload files in FileBrowser at `http://localhost:8080`." | FileBrowser is the main upload page, but the guide never mentions it. |
| Important Security Note | "They should be changed in the `docker-compose.yml` file" | "Change them in the `.env` file before you go live: `GF_PASSWORD`, `POSTGRES_PASSWORD` and `SFTP_PASSWORD`." | Passwords moved to `.env` in 0.6.1. |
| New note after Step 2 | (nothing) | "**Send data to your national dashboard.** Your Leaf Node sends summary numbers every hour. Before you go live, set `SFTP_HOST`, `SFTP_USER`, `SFTP_PASSWORD` and `SOURCE_KEY` in `.env` to the values your national dashboard admin gives you." | The demo `.env` points at a test server by default. A new install sends data there unless the vendor changes it. |

## B3. Subpage

Add **Send aggregate data to the national dashboard (v2 format)** as a child page of the Installation Guide. Draft: `1-send-aggregate-data-v2.md`.

Under it, add **Fix a failed import (v2 format)**. Draft: `1b-fix-a-failed-import-v2.md`.

---

# C. Other small fixes

| Page | Now says | Change to |
|---|---|---|
| Space home: "What is HEARTS360 Toolkit" | "The system processes patient line list data and generates visual dashboards" | "The system processes patient line list data, or monthly counts sent from an EHR, and generates visual dashboards" |
| Upgrade a Central Node | "This guide explains how to upgrade the HEARTS360 Toolkit from **0.5.1 to 0.6.0**." (and the page sits under the 0.5.1 to 0.6.0 folder) | Leave as is. It's correct for that upgrade. But the Choose your setup table links to its "Set Up a New Central Node" section, so check that section still works for a new 0.7.0 install. |
