# Population data for the cascades (Indonesia, 2026)

The screening and treatment cascades need two numbers for every place:

| Indicator key | Meaning | Used for |
|---|---|---|
| `population.eligible_18plus` | Adults aged 18 and over | First bar of the screening cascade |
| `population.htn_prevalence_pct` | Share of adults 18+ with hypertension, as a percent (28.25 means 28.25%) | Estimated adults with hypertension = eligible 18+ × prevalence; first bar of the treatment cascade |

They arrive as an import version 3 zip with `source_key` **`eligible_population_and_prevelance`**: [`../sftp-upload/eligible_population_and_prevelance.zip`](../sftp-upload/eligible_population_and_prevelance.zip). Only that source may send these two keys, and only `screening_indicators` may send the screening keys. `restricted_indicator_groups` in `config/orgunit_mapping/mapping.yaml` enforces both rules. The source names are generic on purpose, so that anyone outside the H360 team can tell what each file holds. The spelling "prevelance" is the source key Gyan chose in H360-517 (4ec40b6); it is kept as is so the two branches agree.

This is a one-time upload. Upload it again only when a new year's figures are published.

## What is real and what is sample

| Data | Status | Source |
|---|---|---|
| Adults 18+ for 38 provinces and 514 regencies/cities | **Real, official** | KMK 920/2025 (below) |
| Hypertension prevalence 18+ for 38 provinces | **Real, official** | SKI 2023, Table 7.36 |
| Hypertension prevalence 18+ for 514 regencies/cities | **Real, but not from a public page.** It comes from the file "Data SKI 2023 per kabkota.xlsx" given to Naufal. Confirm the source with Naufal or BKPK before production. | SKI 2023 unit-level estimates |
| Kemendagri codes and names | **Real, official** | Kepmendagri 300.2.2-2138/2025, amended by 300.2.2-2430/2025 |
| Screening counts in `screening_indicators.zip` | **Sample (made up)**. Only 2 regencies/cities, July to December 2026. | Gyan's test data |

No sample numbers were used for population or prevalence.

## Sources

There is no single Indonesian dataset that has both numbers. We combine two Ministry of Health sources and join them on the Kemendagri code.

1. **Adults 18+: KMK HK.01.07/MENKES/920/2025**, *Data Penduduk Sasaran Program Pembangunan Kesehatan Tahun 2026–2030*, signed 16 December 2025. It gives the target population by age group, sex, province and regency/city, built from BPS population projections. The 18+ total is the sum of the age bands from 18 up.
   - Page: <https://kemkes.go.id/id/kmk-data-sasaran-program-kesehatan-2026-2030>
   - Indonesia, 18+, 2026: **207,188,439**. The build script checks this total.
2. **Prevalence: Survei Kesehatan Indonesia (SKI) 2023**, hypertension measured by blood pressure, age 18+. Indonesia is 30.8%.
   - Province table (7.36): <https://www.badankebijakan.kemkes.go.id/ski-2023-dalam-angka/>
   - The public report has no regency/city figures. The regency/city figures (with confidence intervals) are in the file named above.
3. **Codes: Kepmendagri 300.2.2-2138/2025**, the official list of province and regency/city codes (for example 31 = DKI Jakarta, 31.71 = Kota Jakarta Pusat). A machine-readable copy is at <https://github.com/cahyadsn/wilayah>.

Naufal joined these in *HEARTS360_Hypertension_Population_Province_City_EN_2026-11-18.xlsx* (sheet "Population and Comparison"). Every row cites its PDF page and table. [`population_2026.csv`](population_2026.csv) is a plain copy of that sheet, one row per place.

## What we checked

- Adults 18+: the 38 provinces add up to 207,188,439, the KMK national total.
- In every province, the regencies/cities add up to the province total.
- Prevalence weighted by population across all 514 regencies/cities gives 30.8%, the SKI national figure. The weighted figure for each province is within 0.05 percentage points of the published province figure (DKI Jakarta 30.88 vs 30.9; Jawa Barat 34.37 vs 34.4; Kalimantan Tengah 40.72 vs 40.7).
- Gyan's importer (branch H360-517) ran against a new central database, Postgres with this branch's `pg_init_scripts` and `app.is_central_node=true`, reading the zips over SFTP:
  - Both zips passed validation and imported: 24 screening rows, and (before the zip was limited to places on central, see "Mapping" below) 552 org units and 12,336 population rows.
  - The screening and population sources landed on the **same** central org units. No duplicates were created.
  - A second run with all five sample zips (three EHR leaf nodes plus the two v3 zips) and the generated mapping imported everything. Kota Jakarta Pusat landed on `KOTA ADM. JAKARTA PUSAT` under `DKI JAKARTA`.
  - Summing regencies/cities under DKI Jakarta gives 7,937,946, the KMK province figure.
  - A second run with the same zips imported nothing ("unchanged"), as designed.
  - Both sources reported the status "Mapped".

**Name differences are expected.** Each source names places its own way. The mapping file decides which central org unit each place goes to (see "Mapping" below). In 6 rows, the KMK PDF itself prints a different name next to the same code. The rows follow the Kemendagri code; `review_note` in the CSV marks them:

| Code | Name |
|---|---|
| 71.10 | Bolaang Mongondow Timur |
| 71.11 | Bolaang Mongondow Selatan |
| 81.01 | Maluku Tengah |
| 81.03 | Kepulauan Tanimbar |
| 81.05 | Seram Bagian Timur |
| 81.07 | Kepulauan Aru |

## How the file is laid out

- **Only places that already exist on central are sent**: the 17 provinces and 34 regencies/cities that have a rule (see "Mapping" below). The CSV keeps all 552 places, and the build script still checks them against the KMK totals.
- `orgunit.csv`:
  - provinces at level 1, with `id` = the 2-digit code (31) and no parent;
  - regencies/cities at level 2, with `id` = the 4-digit code (3171) and the province as parent.
  - The mapping rules move each matched place onto its central org unit (see "Mapping" below). The demo `screening_indicators.zip` uses the same ids, so both sources land on the same units.
- `indicators.csv` has values **only for regencies/cities**. The dashboard works out province and national figures:
  - **eligible 18+** is summed;
  - **prevalence is never summed**. It is weighted by eligible 18+: sum(eligible × prevalence) ÷ sum(eligible).
  - This is why provinces get no rows. The importer adds values that land on the same unit and month, so province rows would be counted twice.
  - A province's weighted figure can differ slightly from the published SKI province figure (see the checks above).
- The figures are for the whole year. They are repeated for every month from 2026-01-01 to 2026-12-01, so whichever month the dashboard shows has them.

## Mapping: how a place finds its org unit on the central node

The central node already has org units from the EHR leaf nodes, with their own names: `DKI JAKARTA`, `KOTA ADM. JAKARTA PUSAT`, `Dinkes Aceh Singkil`. We don't rename anything. Each place in our zips keeps its Kemendagri code and name, and `config/orgunit_mapping/mapping.yaml` says where it goes.

- **Rules come from Naufal's comparison** with a snapshot of the national dashboard (2,532 org units, 18 Nov 2026). The build script writes one rule for every exact match: **17 provinces and 34 regencies/cities**. Both sources share these rules (the YAML anchor `kemendagri_to_central`).
- **A place with no rule is not sent.** If it were, the importer would create it on central as an extra location with no patients, and the location tree would list about 500 empty places. 21 provinces and 480 regencies/cities have no rule today.
- **What this means for the numbers:** population is counted only where there is EHR data, so the cascades compare the same places on both sides.
  - All Locations shows 17,978,504 adults, not the national 207,188,439.
  - DKI Jakarta (6 of 6 regencies/cities) and DI Yogyakarta (5 of 5) show their full KMK figures.
  - Most other matched provinces show only 1 to 3 regencies/cities, for example Jawa Barat 1,924,228 of 37,100,350.
- **When an EHR district is added to central**, set its `central_name` and `central_parent` in `population_2026.csv`, run the build script and upload the zip again.
- **Needs a person to decide:**
  - Jawa Tengah and DI Yogyakarta each have **two** province roots on the dashboard. The rules use the first; confirm which one.
  - 8 regencies/cities are "review only" aliases, so no rule was written for them: Subulussalam, Pelalawan, Demak, Paser, Sitaro, Pangkajene, and Kabupaten and Kota Jayapura (both match one "Dinkes Jayapura"). Add a rule by hand in `population_2026.csv` (`central_name`, `central_parent`) once confirmed.
  - Refresh the snapshot before go-live, because the dashboard gains units over time.

### Districts that EHR facilities sit under (fixed locally, waiting for review)

Tested on 3 Dec 2026 with the importer from H360-517. If a population or screening place is mapped onto a district that is **also the parent of an EHR leaf node's facilities**, the file that imports second fails with `Mapping conflict: "<district>" ... is already used by eligible_population_and_prevelance`. None of its data is imported.

- **Why:** the importer lets two sources share a parent only when neither one puts numbers on it. When an EHR file is uploaded again, the importer clears that source's rows on every place it maps, including the district. Without the refusal, that would delete the district's population.
- **What this means:** in Indonesia, the districts we most want, the ones with puskesmas on Heart360, are the ones that fail.
- **Fix on H360-321 (not yet reviewed by Gyan):** in `importer_scripts/import_versions/base.py` and `v3.py`, an EHR upload now clears only its own rows in `indicator_metrics`. A district whose only values are in `indicator_metrics`, such as population and screening, may then be shared with EHR sources that use it only as a parent. The check looks at the rows on the district, because the importer stores no version per source and a purge clears `loaded_signature`. Still refused: two sources sending numbers for the same puskesmas, EHR numbers on the district itself, and a version 3 file sending EHR columns for a district that EHR sources use. Tested end to end on a local leaf and central node on 3 Dec 2026, including re-uploads, both upload orders and a purge.

## What to do in production

1. **Each year**, or when Kemenkes publishes a new KMK target-population decree:
   - take adults 18+ per regency/city for the new year;
   - take the latest SKI prevalence per regency/city (SKI 2023 until a newer survey is out);
   - write them into `population_2026.csv`, or a new year's file in the same columns.
   - If the source is a new copy of Naufal's workbook, `--from-xlsx` does this step.
2. **Check the codes** against the current Kepmendagri list. New regencies/cities are created from time to time, for example the Papua splits in 2022. A new code needs a new row, and every source's `orgunit.csv` must use the same name and parent.
3. **Build the zip and the mapping rules**:
   ```bash
   python3 data/population/build_population_zip.py --from-xlsx PATH/TO/workbook.xlsx
   ```
   Without `--from-xlsx`, it builds from the CSV already in the folder.
   - The script stops if the totals don't add up: 38 provinces, 514 regencies/cities, the national 18+ total, and every province equal to the sum of its regencies/cities.
   - **For a new year:** update `YEAR` and `NATIONAL_18PLUS` in the script. Also update the 514 count if regencies/cities change.
4. **Deploy the new `mapping.yaml`** to the central node, then **upload** `eligible_population_and_prevelance.zip` to its SFTP import folder. The next import run loads it. Re-uploading the same file changes nothing.
5. **Check on the central node** that DKI Jakarta adds up to its KMK figure, that a few regencies/cities show the right numbers, and that no new locations appeared in the location tree.

In production, the screening zip (`screening_indicators.zip`) comes from Kemenkes's CKG screening data. It is uploaded several times a month. Each upload replaces everything that source sent before, so **every upload must hold all months so far this year**, not only the new ones. If it uses Kemendagri codes as ids, the shared mapping rules cover it; if it uses other ids, it needs its own rules. **It must send only places that exist on central** (the same 51 as the population zip). Any other place would be created on central as an extra location. The sample here is not real data and has only two regencies/cities, both on central.

## Open questions

- Confirm the source of the regency/city prevalence file with Naufal or BKPK, and whether we may use it in a public dashboard.
- Decide what to show at province and national level: the weighted figure we calculate, or the published SKI province figure. Today the dashboard would show the weighted figure.
- Confirm the 6 rows with a code/name mismatch.
- Gyan to review the importer fix above and bring it into H360-517.
