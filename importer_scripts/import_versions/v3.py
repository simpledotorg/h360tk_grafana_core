import csv
import logging
from decimal import Decimal, InvalidOperation

from psycopg2 import sql

from import_versions.v2 import ImportVersion2
from orgunit_mapping import MappingRule

log = logging.getLogger(__name__)

EXTRA_TABLE = 'indicator_metrics'
# The v3 data file; v2 keeps heart360_merged_indicators.csv.
INDICATORS_FILE = 'indicators.csv'


class ImportVersion3(ImportVersion2):
    """Version 2 plus dynamic indicators.

    Every indicator_key in indicators.csv must be listed in metadata.json
    includeIndicators, or the whole zip is rejected and nothing is imported.
    Listed indicators that are reporting columns load into the reporting tables
    as in version 2; any other listed key loads into indicator_metrics.
    """

    INDICATORS_FILE = INDICATORS_FILE
    REPORTING_TABLES = ImportVersion2.REPORTING_TABLES + [EXTRA_TABLE]
    SKIP_REIMPORT_IF_UNCHANGED = True
    HASHED_FILES = ('orgunit.csv', INDICATORS_FILE)
    HASHED_METADATA_KEYS = ('includeIndicators',)

    def __init__(self) -> None:
        super().__init__()
        self._listed: dict[str, str] = {}
        self._resolved_table: str | None = None

    def import_zip(
        self,
        conn,
        extract_dir: str,
        metadata: dict,
        mapping_rules: list[MappingRule] | None = None,
    ) -> None:
        self._listed = self._listed_indicators(metadata)
        super().import_zip(conn, extract_dir, metadata, mapping_rules=mapping_rules)

    def delete_previous_data(self, conn, source_key, extract_dir, metadata) -> None:
        """Clear only the indicators this zip carries; the source's others stay."""
        self._listed = self._listed_indicators(metadata)
        with conn.cursor() as cur:
            cur.execute(
                'SELECT DISTINCT central_org_unit_id '
                'FROM heart360tk_reporting.import_facility_mapping WHERE leaf_node_key = %s',
                (source_key,),
            )
            org_unit_ids = [row[0] for row in cur.fetchall()]
            if not org_unit_ids:
                return

            table_columns = {t: self._get_table_columns(conn, t) for t in self.REPORTING_TABLES}
            catalog, shared = self._indicator_catalog(table_columns)
            by_table: dict[str, set[str]] = {EXTRA_TABLE: set(self._listed.values())}
            for key in self._indicator_keys(extract_dir):
                try:
                    table, column = self._resolve_indicator(key, catalog, shared)
                except ValueError:
                    continue  # the import reports an unknown key with its lines
                by_table.setdefault(table, set()).add(column)

            cur.execute(
                'DELETE FROM heart360tk_reporting.indicator_metrics '
                'WHERE org_unit_id = ANY(%s) AND indicator_key = ANY(%s)',
                (org_unit_ids, sorted(by_table.pop(EXTRA_TABLE))),
            )
            for table, columns in by_table.items():
                cur.execute(
                    sql.SQL('UPDATE heart360tk_reporting.{} SET {} WHERE org_unit_id = ANY(%s)').format(
                        sql.Identifier(table),
                        sql.SQL(', ').join(
                            sql.SQL('{} = NULL').format(sql.Identifier(c)) for c in sorted(columns)
                        ),
                    ),
                    (org_unit_ids,),
                )

    def _indicator_keys(self, extract_dir: str) -> set[str]:
        """Distinct indicator_key values in the zip's indicators file."""
        path = self._find_file(extract_dir, self.INDICATORS_FILE)
        with open(path, 'r', encoding='utf-8-sig', newline='') as csv_file:
            reader = csv.DictReader(csv_file, skipinitialspace=True)
            reader.fieldnames = [name.strip().lower() for name in reader.fieldnames or []]
            return {
                key.strip().lower()
                for key in (row.get('indicator_key') or '' for row in reader)
                if key.strip()
            }

    @staticmethod
    def _listed_indicators(metadata: dict) -> dict[str, str]:
        listed = metadata.get('includeIndicators')
        if not isinstance(listed, list) or not all(
            isinstance(key, str) and key.strip() for key in listed
        ):
            raise ValueError(
                'metadata.json must have includeIndicators, a list of indicator keys'
            )
        return {key.strip().lower(): key.strip() for key in listed}

    def _indicator_catalog(self, table_columns):
        # indicator_metrics' own columns are not indicators.
        return super()._indicator_catalog(
            {table: cols for table, cols in table_columns.items() if table != EXTRA_TABLE}
        )

    def _resolve_indicator(self, key, catalog, shared):
        if key not in self._listed:
            raise ValueError(
                f'indicator_key {key!r} is not listed in metadata.json includeIndicators'
            )
        try:
            resolved = super()._resolve_indicator(key, catalog, shared)
        except ValueError:
            if key in shared or key not in self._listed:
                raise
            resolved = EXTRA_TABLE, self._listed[key]
        self._resolved_table = resolved[0]
        return resolved

    def _parse_value(self, raw: str):
        # v2 parses a value right after resolving its key, without the table.
        if self._resolved_table != EXTRA_TABLE:
            return super()._parse_value(raw)
        try:
            value = Decimal(raw)
        except InvalidOperation:
            raise ValueError(f'value {raw!r} is not a number') from None
        if not value.is_finite():
            raise ValueError(f'value {raw!r} is not a number')
        return value

    @staticmethod
    def _write_table_csv(path: str, columns: list[str], rows) -> None:
        if 'indicator_key' not in columns:
            ImportVersion2._write_table_csv(path, columns, rows)
            return
        with open(path, 'w', encoding='utf-8', newline='') as csv_file:
            writer = csv.writer(csv_file)
            writer.writerow(columns)
            for (ref_month, org_unit_id), values in sorted(rows.items()):
                for indicator_key, value in sorted(values.items()):
                    record = {
                        'org_unit_id': org_unit_id,
                        'indicator_key': indicator_key,
                        'ref_month': ref_month.isoformat(),
                        'value': value,
                    }
                    writer.writerow(record[column] for column in columns)

    def _mapped_insert_sql(self, table_name, table_columns, temp_table):
        if table_name != EXTRA_TABLE:
            return super()._mapped_insert_sql(table_name, table_columns, temp_table)
        # Keyed by indicator_key too, and value is not a count of the base kind.
        return sql.SQL(
            'INSERT INTO heart360tk_reporting.{table} (org_unit_id, indicator_key, ref_month, value) '
            'SELECT m.central_org_unit_id, t.indicator_key, t.ref_month, SUM(t.value) '
            'FROM {temp} t '
            'JOIN heart360tk_reporting.import_facility_mapping m '
            '  ON m.leaf_node_key = %s AND m.leaf_org_unit_id = t.org_unit_id '
            'GROUP BY m.central_org_unit_id, t.indicator_key, t.ref_month '
            'ON CONFLICT (org_unit_id, indicator_key, ref_month) DO UPDATE '
            'SET value = COALESCE({table}.value + EXCLUDED.value, {table}.value, EXCLUDED.value)'
        ).format(table=sql.Identifier(table_name), temp=sql.Identifier(temp_table))
