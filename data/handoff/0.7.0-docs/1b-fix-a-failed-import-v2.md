# Fix a failed import (v2 format)

*Subpage of: Send aggregate data to the national dashboard (v2 format)*

The Error column in Data source monitoring shows the reason. When a file has several problems, the message lists all of them with their line numbers, so you can fix them all before you send again. Find the start of your message in the tables below. They're grouped by the file the problem is in.

**Where to find the message:** log in to the sandbox national dashboard, open **Dashboards › Admin › Data source monitoring** and find your `source_key`. The message is in the Error column.

**What a failed zip means:** none of your data shows on the dashboard until you send a fixed zip. Other EHRs' data isn't affected.

## Zip and file name

| Message starts with | What to fix |
|---|---|
| `zip file name 'X' does not match source_key 'Y'` | Rename the zip to `Y.zip`. Upper and lower case must match. |
| `not a valid ZIP archive` | The file isn't a real zip. Make it again with a zip tool. |
| `metadata.json is missing` | `metadata.json` isn't at the top of the zip. Zip the three files, not the folder they're in. |
| `orgunit.csv not found in zip` or `heart360_merged_indicators.csv not found in zip` | Add the missing file. Check the spelling. |
| `no CSV files contain any data rows` | Your CSV files have only a header row. Add the data. |
| `'utf-8' codec can't decode` | A CSV file isn't saved as UTF-8. Save it as UTF-8 and send again. |

## metadata.json

| Message starts with | What to fix |
|---|---|
| `metadata.json could not be parsed` | The JSON has a typo, such as a missing comma or quote. Check it with a JSON checker. |
| `metadata.json must be a JSON object` | The file must start with `{` and end with `}`. |
| `metadata.json is missing source_key` | Add `source_key`. It can't be empty or `null`. |
| `source_key 101 must be text in quotes` | Write the number in quotes: `"101"`. |
| `metadata.json is missing import_export_version` | Add `"import_export_version": 2`. |
| `import_export_version ... is not a whole number` | Write `2`. Not `2.0`, `"two"` or `true`. |
| `is a version 2 file but metadata.json has import_export_version 1` | Change `import_export_version` to `2`. |
| `Unsupported import_export_version` | Only `1` and `2` exist. Use `2`. |

## orgunit.csv

| Message starts with | What to fix |
|---|---|
| `orgunit.csv is missing column(s)` | The header must be exactly `id,name,level,parent_id`. |
| `org unit(s) with an empty name` | Give every place a name. Check for rows cut short. |
| `id '...' is not a whole number` or `level '...' is not a whole number` | Use whole numbers only, such as `4`, not `abc` or `one`. |
| `parent id 99 for leaf id 4 was not processed before its child` | The `parent_id` 99 isn't an `id` in the file. Add the parent place or fix the `parent_id`. |
| `Mapping conflict: "..." is already used by ...` | Another EHR already sends a place with the same name and `id`. Contact the national dashboard admin. |

## heart360_merged_indicators.csv

| Message starts with | What to fix |
|---|---|
| `heart360_merged_indicators.csv is missing column(s)` | The header must include `ref_month,org_unit_id,indicator_key,value`. |
| `unknown indicator_key` | Copy the key exactly from [The 22 indicator keys](LINK). |
| `indicator_key '...' is in several datasets` | Use the full key with the dataset in front, for example `patients_category.total_number_of_patients`. |
| `ref_month '...' must be a valid YYYY-MM-DD date` | Write the date as `2026-10-01`. |
| `ref_month '...' must be the first day of the month` | Use the 1st: `2026-10-01`, not `2026-10-15`. |
| `org_unit_id ... is not in orgunit.csv` | Add the place to `orgunit.csv`, or fix the `org_unit_id`. |
| `org_unit_id '...' is not a whole number` | Use the numeric `id` from `orgunit.csv`, such as `4`, not `PHC-4` or `4.0`. |
| `value ... is negative` | Counts must be 0 or more. |
| `value '...' is not a whole number` | Use whole numbers, such as `3`, not `3.5` or `ten`. |
| `... is repeated` or `... has values 820 and 835` | The same place, month and key appears twice. Keep one row. |

Still stuck? Send the full error message and your zip to the national dashboard admin.
