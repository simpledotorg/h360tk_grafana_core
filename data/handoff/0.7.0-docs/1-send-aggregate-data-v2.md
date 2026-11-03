# Send aggregate data to the national dashboard (v2 format)

*Subpage of: Installation Guide*
*For electronic health record (EHR) vendors whose system already calculates the HEARTS indicators.*

From version 0.7.0, the HEARTS360 national dashboard can take monthly patient counts straight from your EHR. You send one zip file with three files in it. HEARTS360 checks it, adds up the numbers for every level above and shows them on the Hypertension and Diabetes dashboard.

## Should you use this format?

| Your situation | What to do |
|---|---|
| **Your EHR already calculates the HEARTS indicators** for each facility and month (blood pressure (BP) control, patients under care, registrations and so on, as listed in [The 22 indicator keys](#the-22-indicator-keys)) | **Use this v2 format.** You don't need to install anything. |
| **Your EHR does not calculate these indicators yet** | **Install the HEARTS360 Toolkit** instead. It calculates the indicators from your patient list, shows them on its own dashboard and sends them to the national dashboard for you. See [Installation Guide](LINK). |

## What you need from the national dashboard admin

Ask the national dashboard admin for:

1. **Your `source_key`:** the short name for your EHR, for example `ehr-daffodil`. It's used in your file name and inside `metadata.json`. Use lowercase letters, numbers and `-` only.
2. **SFTP access:** the server address, username, password and folder to upload to.
3. **Sandbox access:** a login to the sandbox national dashboard, so you can check your data before you send it to the live one.

## How it works

![Figure 1. From your EHR to the dashboard in five steps.](images/fig1-flow.png)

1. Write `metadata.json`: who you are and which format you use.
2. Write `orgunit.csv`: your list of places, such as region, district, primary health center (PHC) and sub health center (SHC).
3. Write `heart360_merged_indicators.csv`: one row per number, per place, per month.
4. Put the three files in one zip named `<source_key>.zip`.
5. Upload the zip to the SFTP folder. Replace the old zip each time.

**Send all months every time.** On every import run, HEARTS360 clears its data and reads every zip again. Your zip must hold your full history, not only the latest month. The total registrations line adds up monthly new registrations from the first month you send, so a missing month makes that line wrong.

## 1. Make the zip

Put the three files at the top of the zip. Don't put them inside a folder.

![Figure 2. Select the three files and zip them. Don't zip the folder.](images/fig2-zip-files.png)

```
<source_key>.zip
├── metadata.json
├── orgunit.csv
└── heart360_merged_indicators.csv
```

**Rules**

- Use these file names exactly, in lowercase. If `metadata.json` isn't at the top, the zip is rejected.
- Name the zip `<source_key>.zip`, for example `ehr-daffodil.zip`. The name must match `source_key` exactly, including upper and lower case.
- Files whose name starts with `.` or ends in `.tmp` are not read. Use this while you upload: upload as `ehr-daffodil.zip.tmp`, then rename it to `ehr-daffodil.zip`.
- Save the CSV files as UTF-8 without a BOM, with a header row and commas between values. Excel's "CSV UTF-8" option adds a BOM, and `orgunit.csv` then fails to load. Use plain "CSV", or save from a script.
- Any other file in the zip is ignored.

## 2. metadata.json

This file says who sent the zip and which format it uses. Two fields are required.

![Figure 3. metadata.json and what each field means.](images/fig3-metadata.png)

| Field | Required | Type | What to put |
|---|---|---|---|
| `import_export_version` | Yes | number | Always `2`. |
| `source_key` | Yes | text, in quotes | The name the admin gave you, for example `"ehr-daffodil"`. Use the same name as the zip. If it's a number, write it in quotes: `"1024"`, not `1024`. |
| `generated_at_epoch` | Recommended | whole number | When you made the file, in Unix seconds (UTC). Shown as "last extract date". |
| `generated_at` | No | text | The same time, easy to read, for example `2026-11-02 08:00:00 UTC`. For your records only. |
| `facility_count` | No | number | Number of facilities in the file. For your records only. |
| `patient_count` | No | number | Number of patients in the file. For your records only. |

HEARTS360 reads only `import_export_version`, `source_key` and `generated_at_epoch`. Example:

```json
{
  "import_export_version": 2,
  "source_key": "ehr-daffodil",
  "generated_at": "2026-11-02 08:00:00 UTC",
  "generated_at_epoch": 1793606400,
  "facility_count": 2,
  "patient_count": 1450
}
```

## 3. orgunit.csv

This file lists every place in your system, from the top level down to the lowest level. One row per place. The header must be exactly `id,name,level,parent_id`.

![Figure 4. Your places as a tree (left) and as rows in orgunit.csv (right).](images/fig4-orgunit-tree.png)

| Column | Required | Type | What to put |
|---|---|---|---|
| `id` | Yes | whole number | Your own database ID for the place. Unique in the file. Keep it the same over time. |
| `name` | Yes | text | The place name, for example `PHC Riverside`. Can't be empty. |
| `level` | Yes | whole number | 1 = top level, 2 = second level, 3 = third level and so on. A place's level is one more than its parent's. |
| `parent_id` | Yes, except level 1 | whole number | The `id` of the place one level up. Leave empty for level 1. |

**Rules**

- Every `parent_id` must be an `id` in this same file.
- Two places under the same parent can't have the same name.
- List every place, even one with no patients yet.

Example:

```
id,name,level,parent_id
1,North Region,1,
10,Green District,2,1
101,PHC Riverside,3,10
201,SHC Hilltop,4,101
202,SHC Lakeside,4,101
```

## 4. heart360_merged_indicators.csv

This file holds the numbers. Each row is one number for one place in one month.

### Count each patient once, where they are registered

Every patient is registered at one place, usually an SHC or a PHC. **Send that patient's numbers in the rows for that place only.** Using the places from the example above:

- A patient registered at **SHC Hilltop** is counted in the rows for SHC Hilltop (`org_unit_id` 201).
- A patient registered at **PHC Riverside itself**, not at one of its SHCs, is counted in the rows for PHC Riverside (`org_unit_id` 101).

### Don't send totals for higher levels

HEARTS360 adds up the numbers for each PHC, district and region itself. So the PHC Riverside row must hold **only the patients registered at PHC Riverside itself**, not the total for PHC Riverside and its SHCs. If you send the total, HEARTS360 adds the SHC patients a second time.

| You send | PHC Riverside shows | Green District shows |
|---|---|---|
| SHC Hilltop 25, SHC Lakeside 25, PHC Riverside 10 (registered at the PHC itself) | **60** ✓ | **60** ✓ |
| SHC Hilltop 25, SHC Lakeside 25, PHC Riverside 60 (the PHC total) | **110** ✗ | **110** ✗ |

Don't send rows for districts or regions at all, unless patients are registered there.

![Figure 5. Send a count only where patients are registered. HEARTS360 adds up the rest.](images/fig5-no-totals.png)

**Columns.** The file has these four columns. Extra columns are ignored.

| Column | Type | What to put |
|---|---|---|
| `ref_month` | date | First day of the month, as `YYYY-MM-01`, for example `2026-10-01`. |
| `org_unit_id` | whole number | The `id` of the place from `orgunit.csv`. |
| `indicator_key` | text | Which number this is. Pick from the 22 keys in the next section. |
| `value` | whole number | The count of patients. Zero or more. No decimals. |

![Figure 6. Example rows and what goes in each column.](images/fig6-indicator-rows.png)

**Rules**

- Count each patient once, at their own place only.
- One row per place, month and `indicator_key`. Don't repeat a row, even with the same value.
- Write `0` when the count is zero. Rows with an empty `org_unit_id` or `value` are skipped without a warning.
- Send `patients_registered.nb_new_patients` and `dm_patients_under_care.nb_new_dm_patients` for every place and every month, even when the count is 0. The registration charts (H5, D5) show a month only when this row exists.
- Send all 22 keys. Each one feeds a dashboard chart. If a key is missing, that chart is empty.

Example:

```
ref_month,org_unit_id,indicator_key,value
2026-09-01,201,patients_registered.nb_new_patients,3
2026-09-01,201,patients_category.nb_patients_controlled,11
2026-10-01,201,patients_registered.nb_new_patients,0
2026-10-01,201,patients_category.nb_patients_controlled,12
2026-10-01,202,patients_category.nb_patients_controlled,9
```

## The 22 indicator keys

These are the only keys the Hypertension and Diabetes dashboard uses: 8 for hypertension and 14 for diabetes. Each key has the form `<dataset>.<indicator>`. Copy the keys exactly as written, including the spelling `dm_patients_catagory`. The "Shown in" column points to the numbered charts in [Where each key shows](#where-each-key-shows-on-the-dashboard).

### How to count

- **This month** means the `ref_month` of the row. All time windows count whole calendar months and include this month.
- **In the last 3 months** means this month or the 2 months before. For `ref_month` 2026-10-01: August, September or October 2026.
- **In the last 12 months** means this month or the 11 months before.
- **Registered over 3 months ago** means registered 3 or more calendar months before this month. For `ref_month` 2026-10-01: registered in July 2026 or earlier.
- **Hypertension visit:** a visit with a BP reading, or a visit with neither a BP nor a blood sugar reading. A visit with only a blood sugar reading doesn't count.
- **Diabetes visit:** a visit with a blood sugar reading, or a visit with no BP reading. A visit with only a BP reading doesn't count.
- **Under care:** had a visit in the last 12 months. **Lost to follow-up:** no visit in the last 12 months.

### Hypertension (8 keys)

Patients with a hypertension diagnosis.

| indicator_key | What it counts | Shown in |
|---|---|---|
| `patients_registered.nb_new_patients` | Patients registered in this month. Write 0 if none. | H5, H7 |
| `patients_under_care.nb_patients_under_care` | Patients with a visit of any kind in the last 12 months. | H5, H7 |
| `patients_category.total_number_of_patients` | All patients registered up to the end of this month. | H2 to H4, H6, H7 |
| `patients_category.nb_patients_lost_to_follow_up` | Patients with no hypertension visit in the last 12 months. | H2 to H4, H6, H7 |
| `patients_category.nb_patients_newly_registered` | Patients under care who registered in the last 3 months. | H2 to H4, H7 |
| `patients_category.nb_patients_controlled` | Registered over 3 months ago. Last BP was in the last 3 months and is below 140 systolic and below 90 diastolic. | H1, H2, H7 |
| `patients_category.nb_patients_uncontrolled` | Registered over 3 months ago. Last BP was in the last 3 months and is 140 systolic or higher, or 90 diastolic or higher. | H3, H7 |
| `patients_category.nb_patients_no_visit` | Registered over 3 months ago and under care. Last hypertension visit was 3 to 12 months ago. | H4, H7 |

### Diabetes (14 keys)

Patients with a diabetes diagnosis. Blood sugar is controlled when the last reading is RBS below 140, FBS below 126 or HbA1c below 7%. **"DM base"** below means: registered over 3 months ago, with a diabetes visit in the last 12 months.

| indicator_key | What it counts | Shown in |
|---|---|---|
| `dm_patients_under_care.nb_new_dm_patients` | Patients registered in this month. Write 0 if none. | D5, D7 |
| `dm_patients_under_care.nb_dm_patients_under_care` | Patients with a diabetes visit in the last 12 months. | D5, D7 |
| `dm_patients_catagory.total_number_of_patients` | All patients registered up to the end of this month. | D6 |
| `dm_patients_catagory.nb_patients_lost_to_follow_up` | Patients with no diabetes visit in the last 12 months. | D6 |
| `blood_sugar_controlled.diabetes_patients_under_care` | DM base. | D2, D7 |
| `blood_sugar_controlled.diabetes_controlled` | Of the DM base: last blood sugar was in the last 3 months and is controlled. | D2, D7 |
| `blood_sugar_severity.diabetes_patients_under_care` | DM base (same number again). | D3, D7 |
| `blood_sugar_severity.uncontrolled_moderate` | Of the DM base: last blood sugar was in the last 3 months and is RBS 140 to 199, FBS 126 to 199 or HbA1c 7 to 8.9%. | D3, D7 |
| `blood_sugar_severity.uncontrolled_high` | Of the DM base: last blood sugar was in the last 3 months and is RBS or FBS 200 or higher, or HbA1c 9% or higher. | D3, D7 |
| `blood_sugar_missed_visits.diabetes_patients_under_care` | DM base (same number again). | D4, D7 |
| `blood_sugar_missed_visits.missed_visit` | Of the DM base: no diabetes visit in the last 3 months. | D4, D7 |
| `dm_bp_control.dm_patients_under_care` | DM base (same number again). | D1 |
| `dm_bp_control.bp_controlled_130_80` | Of the DM base: last BP was in the last 3 months and is below 130/80. | D1 |
| `dm_bp_control.bp_controlled_140_90` | Of the DM base: last BP was in the last 3 months and is below 140/90 but not below 130/80. The dashboard adds this to `bp_controlled_130_80` to get "below 140/90". | D1 |

**Why the DM base is sent four times:** each diabetes chart reads its own dataset, so the same number is needed in `blood_sugar_controlled`, `blood_sugar_severity`, `blood_sugar_missed_visits` and `dm_bp_control`. Send the same value in all four.

## Where each key shows on the dashboard

These screenshots come from a test import of a v2 zip with only the 22 keys above (place: "Level 1", last year).

![Figure 7. Hypertension tab. The red labels match the "Shown in" column.](images/fig7-htn-labeled.png)

| Label | Chart |
|---|---|
| H1 | Patients protected from heart attacks and strokes |
| H2 | % / # Controlled BP |
| H3 | % / # Uncontrolled BP |
| H4 | % / # No visit in past 3 months |
| H5 | Patients under care & registrations (HTN) |
| H6 | % 12 month lost to follow-up |
| H7 | Details table for the places one level down |

![Figure 8. Diabetes tab. The red labels match the "Shown in" column.](images/fig8-dm-labeled.png)

| Label | Chart |
|---|---|
| D1 | % DM patients with controlled BP |
| D2 | % / # Controlled blood sugar |
| D3 | % / # Uncontrolled blood sugar |
| D4 | % / # No visit in past 3 months (DM) |
| D5 | Patients under care & registrations (DM) |
| D6 | % 12 month lost to follow-up (DM) |
| D7 | Details table for the places one level down |

## Before you send

**One bad row rejects the whole zip.** Because HEARTS360 clears its data on every run, none of your data shows on the dashboard until you send a fixed zip, including months that loaded before. Other EHRs' data isn't affected.

- [ ] The zip has `metadata.json`, `orgunit.csv` and `heart360_merged_indicators.csv` at the top, not in a folder.
- [ ] `metadata.json` has `"import_export_version": 2` and your `source_key` as text in quotes.
- [ ] The zip is named `<source_key>.zip` and replaces the previous one.
- [ ] The zip holds all months, not only the newest.
- [ ] The CSV files are UTF-8 without a BOM.
- [ ] Every `parent_id` in `orgunit.csv` is an `id` in the same file.
- [ ] Every `org_unit_id` in the indicators file is an `id` in `orgunit.csv`.
- [ ] Each count is for the place where the patients are registered. No totals for higher levels.
- [ ] Every `ref_month` is the 1st of a month, as `YYYY-MM-01`.
- [ ] Every `value` is a whole number, 0 or more. Zero is written as `0`, not left empty.
- [ ] All 22 `indicator_key` values are sent, copied from [The 22 indicator keys](#the-22-indicator-keys).

## After you send

1. **Wait for the next import.** The national dashboard imports new zips on a schedule set by the admin. The default is once an hour, at 10 minutes past the hour. The admin can also start an import right away.
2. **Check the result in the sandbox.** Log in to the sandbox national dashboard and open **Dashboards › Admin › Data source monitoring**. Find your `source_key`.
   - **Received:** your data loaded. Open the Hypertension and Diabetes dashboard and check that the numbers match your EHR.
   - **Failed:** the Error column says what to fix. See [Fix a failed import (v2 format)](LINK).

![Figure 9. Data source monitoring shows each EHR's last import and any error.](images/fig9-monitoring.png)

3. **When the sandbox looks right**, tell the national dashboard admin. They'll switch you to the live national dashboard.

## If your import fails

The Error column in Data source monitoring says what's wrong. See [Fix a failed import (v2 format)](LINK) for each message and how to fix it.

Still stuck? Send the full error message and your zip to the national dashboard admin.
