# 0.7.0 Import matrix results

Summary: {'PASS': 50}

| ID | Title | Result | Key error / status |
|---|---|---|---|
| B1 | v2 single source leaf_node_1 | PASS | success:  |
| B2 | v2 two sources leaf_node_1 + leaf_node_2 | PASS | success:  |
| B3 | v2 bantul geography | PASS | success:  |
| B4 | v2 leaf_node_1 + leaf_node_1_v2 (unique names) | PASS | success:  |
| B5 | v1 leaf_node_1_v1 (unique names, full columns) | PASS | success:  |
| B6 | v1 + v2 together | PASS | success:  |
| E1 | Not a zip | PASS | failed: Validation failed for not_a_zip.zip: not a valid ZIP archive |
| E10 | Empty CSV only headers | PASS | failed: Validation failed for err_empty_csv.zip: no CSV files contain any data rows |
| E11 | Missing indicators file | PASS | failed: heart360_merged_indicators.csv not found in zip |
| E12 | Missing orgunit.csv | PASS | failed: orgunit.csv not found in zip |
| E13 | orgunit missing columns | PASS | failed: orgunit.csv is missing column(s): name, level |
| E14 | Blank org unit name | PASS | failed: orgunit.csv has 1 org unit(s) with an empty name (line 2); every org unit needs a name |
| E15 | Non-numeric org unit fields | PASS | failed: orgunit.csv has 2 problem(s): id 'A' is not a whole number (line 2); level 'x' is not a whole number (line 2) |
| E16 | Indicators missing columns | PASS | failed: heart360_merged_indicators.csv is missing column(s): ref_month, org_unit_id, indicator_key, value |
| E17 | Unknown indicator_key | PASS | failed: heart360_merged_indicators.csv has 1 problem(s): unknown indicator_key 'totally_fake_indicator' (line 2) |
| E18 | Shared column without prefix | PASS | failed: heart360_merged_indicators.csv has 1 problem(s): indicator_key 'nb_patients_under_care' is in several datasets, use one  |
| E19 | Bad ref_month format | PASS | failed: heart360_merged_indicators.csv has 1 problem(s): ref_month '2026/01/01' must be a valid YYYY-MM-DD date (line 2) |
| E2 | Missing metadata.json | PASS | failed: Validation failed for err_no_metadata.zip: metadata.json is missing |
| E20 | ref_month not 1st of month | PASS | failed: heart360_merged_indicators.csv has 1 problem(s): ref_month '2026-10-15' must be the first day of the month (line 2) |
| E21 | org_unit_id not in orgunit | PASS | failed: heart360_merged_indicators.csv has 1 problem(s): org_unit_id 99 is not in orgunit.csv (line 2) |
| E22 | value not integer | PASS | failed: heart360_merged_indicators.csv has 1 problem(s): value '9.5' is not a whole number (line 2) |
| E23 | Negative value | PASS | failed: heart360_merged_indicators.csv has 1 problem(s): value -3 is negative (line 2) |
| E24a | Repeated key same value | PASS | failed: heart360_merged_indicators.csv has 1 problem(s): patients_under_care.nb_patients_under_care for org unit 4 in 2026-01 is |
| E24b | Repeated key conflicting values | PASS | failed: heart360_merged_indicators.csv has 1 problem(s): patients_under_care.nb_patients_under_care for org unit 4 in 2026-01 ha |
| E25 | All indicator rows skipped (warning) | PASS | success: No indicator data in heart360_merged_indicators.csv: org units were imported but no numbers (2 row(s) without org unit o |
| E26 | Invalid mapping YAML | PASS | :  |
| E27 | mappings not a list | PASS | failed: /config/orgunit_mapping/mapping.yaml: 'leaf_node_2.mappings' must be a list |
| E28 | Both source selectors | PASS | failed: /config/orgunit_mapping/mapping.yaml: leaf_node_2.mappings[1] sets sourceOrgUnitId and sourceOrgUnitName — exactly one o |
| E28b | Neither source selector | PASS | failed: /config/orgunit_mapping/mapping.yaml: leaf_node_2.mappings[1] sets neither — exactly one of sourceOrgUnitId or sourceOrg |
| E29 | No target fields | PASS | failed: /config/orgunit_mapping/mapping.yaml: leaf_node_2.mappings[1] sets none of targetOrgUnitId, targetOrgUnitName or targetO |
| E3 | metadata.json not JSON | PASS | failed: Validation failed for err_bad_json.zip: metadata.json could not be parsed: Expecting property name enclosed in double qu |
| E30 | Non-numeric source id | PASS | failed: /config/orgunit_mapping/mapping.yaml: leaf_node_2.mappings[1] has a non-numeric sourceOrgUnitId 'abc' |
| E31 | Blank name in hierarchy | PASS | failed: /config/orgunit_mapping/mapping.yaml: leaf_node_2.mappings[1] has a blank entry in targetOrgUnitHierarchy |
| E32 | Hierarchy loop in mapping | PASS | failed: /config/orgunit_mapping/mapping.yaml: leaf_node_2.mappings: targetOrgUnitHierarchy entries place these rules under each  |
| E33 | Same name placed in two positions | PASS | failed: /config/orgunit_mapping/mapping.yaml: leaf_node_2.mappings[3] starts targetOrgUnitHierarchy at 'Ambiguous', which rules  |
| E34 | Mapping conflict two leaves same central OU | PASS | success:  |
| E34a | Seed leaf_node_1 for conflict | PASS | success:  |
| E35 | Empty SFTP folder | PASS |  |
| E36 | All zips invalid — prior data retained | PASS | failed: Validation failed for not_a_zip.zip: not a valid ZIP archive |
| E37 | One invalid + one valid | PASS | success:  |
| E38 | Paused source skipped | PASS |  |
| E39 | Hierarchy-only mapping rule | PASS | success:  |
| E4 | Blank source_key | PASS | failed: Validation failed for err_blank_source.zip: metadata.json is missing source_key |
| E5 | Filename != source_key | PASS | failed: Validation failed for leaf_node_1_as_v2.zip: zip file name 'leaf_node_1_as_v2.zip' does not match source_key 'leaf_node_ |
| E6 | Missing import_export_version | PASS | failed: Validation failed for err_no_version.zip: metadata.json is missing import_export_version |
| E7 | Version not whole number | PASS | failed: Validation failed for err_version_two.zip: metadata.json import_export_version 'two' is not a whole number |
| E8 | Unsupported version 3 | PASS | failed: Unsupported import_export_version: 3 |
| E9 | Indicators file with version 1 | PASS | failed: Validation failed for err_v1_with_indicators.zip: heart360_merged_indicators.csv is a version 2 file but metadata.json h |
| SEED | Seed good data before invalid-only | PASS | success:  |
| SEED2 | Seed for pause | PASS | success:  |