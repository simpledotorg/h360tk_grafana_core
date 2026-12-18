import csv
import logging
from decimal import Decimal, InvalidOperation

from psycopg2 import sql

from import_versions.v2 import ImportVersion2
from orgunit_mapping import IndicatorRestrictions, MappingRule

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

    Org units and reporting tables are ingested as in version 2.  On top of it:
      * the zip is re-imported only when indicators.csv, orgunit.csv,
        includeIndicators or its mapping.yaml rules changed (see importer.py);
      * an indicator in one of mapping.yaml's restricted_indicator_groups may
        only be sent by that group's allowed_sources; from any other source it
        is left out (its rows in indicators.csv are skipped), the rest of the
        zip imports, and a warning names what was dropped;
      * two version 3 sources may map onto the same central org unit, but not
        send the same indicator for it, and a zip sending only indicator_metrics
        values may share an EHR (version 1/2) facility — see
        _check_central_org_unit_free;
      * within one branch of the hierarchy an indicator_metrics key has values
        at one level only — see _check_indicator_levels.
    """

    INDICATORS_FILE = INDICATORS_FILE
    REPORTING_TABLES = ImportVersion2.REPORTING_TABLES + [EXTRA_TABLE]
    SKIP_REIMPORT_IF_UNCHANGED = True
    # An empty value keeps its (ref_month, org_unit) row with a NULL, as version 1's
    # table files did, so months without activity stay in the table.
    KEEP_EMPTY_VALUES = True
    HASHED_FILES = ('orgunit.csv', INDICATORS_FILE)
    HASHED_METADATA_KEYS = ('includeIndicators',)

    def __init__(self) -> None:
        super().__init__()
        self._listed: dict[str, str] = {}
        self._dropped: set[str] = set()
        self._resolved_table: str | None = None
        self._restrictions = IndicatorRestrictions()
        self._catalog: tuple[dict, dict] = ({}, {})
        self._own_indicators: frozenset[str] = frozenset()
        # This zip's indicators by where they are stored: reporting table ->
        # columns, and lower-cased indicator_metrics keys.
        self._own_columns: dict[str, set[str]] = {}
        self._own_metric_keys: set[str] = set()
        # Per-zip caches: the importer is created afresh for every zip.
        self._table_columns: dict[str, list[str]] = {}
        self._canonical: dict[str, str] = {}

    def use_indicator_rules(self, restrictions: IndicatorRestrictions) -> None:
        """Set mapping.yaml's restricted_indicator_groups."""
        self._restrictions = restrictions

    def import_zip(
        self,
        conn,
        extract_dir: str,
        metadata: dict,
        mapping_rules: list[MappingRule] | None = None,
    ) -> None:
        table_columns = {t: self._get_table_columns(conn, t) for t in self.REPORTING_TABLES}
        self._catalog = self._indicator_catalog(table_columns)
        self._drop_restricted_indicators(metadata)
        catalog, shared = self._catalog
        self._own_columns, self._own_metric_keys = {}, set()
        for key in self._listed:
            try:
                table, column = ImportVersion2._resolve_indicator(self, key, catalog, shared)
            except ValueError:
                self._own_metric_keys.add(key)
            else:
                self._own_columns.setdefault(table, set()).add(column)
        super().import_zip(conn, extract_dir, metadata, mapping_rules=mapping_rules)
        if self._dropped and not self._listed:
            # The warning about dropped indicators already says nothing was imported.
            self.warnings = [w for w in self.warnings if not w.startswith('No indicator data')]
        # After the values are written, in the same transaction: a conflict rolls them back.
        self._check_indicator_levels(conn, metadata.get('source_key', ''))
        self._record_sent_indicators(conn, metadata.get('source_key', ''))

    def _record_sent_indicators(self, conn, source_key: str) -> None:
        """Add this zip's indicators to the ones the source has sent, so a later
        re-import or purge clears only those (import_source_indicator)."""
        sent = [(table, column) for table, columns in self._own_columns.items() for column in columns]
        sent += [(EXTRA_TABLE, key) for key in self._own_metric_keys]
        with conn.cursor() as cur:
            cur.executemany(
                'INSERT INTO heart360tk_reporting.import_source_indicator (source_key, table_name, column_name) '
                'VALUES (%s, %s, %s) ON CONFLICT DO NOTHING',
                [(source_key, table, column) for table, column in sent],
            )

    def _check_indicator_levels(self, conn, source_key: str) -> None:
        """Refuse an indicator_metrics key with values at two levels of one branch.

        Roll-ups add an org unit's own value to its descendants' values, so a
        district value plus its facilities' values would count twice.  Each org
        unit with a value for one of this zip's keys is walked up to the top;
        an ancestor with a value for the same key is a conflict when this
        source sent either value.  Keys match exactly, as the dashboards read them.
        """
        if not self._own_metric_keys:
            return
        with conn.cursor() as cur:
            cur.execute(
                '''
                WITH RECURSIVE val AS (
                    -- One source per key and org unit: _check_central_org_unit_free.
                    SELECT indicator_key, org_unit_id, min(source_key) AS source_key
                    FROM heart360tk_reporting.indicator_metrics
                    WHERE indicator_key = ANY(%(keys)s)
                    GROUP BY 1, 2
                ), up AS (
                    SELECT val.*, org_unit_id AS ancestor_id FROM val
                    UNION
                    SELECT up.indicator_key, up.org_unit_id, up.source_key, ou.parent_id
                    FROM up JOIN heart360tk_schema.org_units ou ON ou.id = up.ancestor_id
                )
                SELECT up.indicator_key, low.name, low.level, up.source_key,
                       high.name, high.level, above.source_key
                FROM up
                JOIN val above ON above.indicator_key = up.indicator_key
                              AND above.org_unit_id = up.ancestor_id
                JOIN heart360tk_schema.org_units low ON low.id = up.org_unit_id
                JOIN heart360tk_schema.org_units high ON high.id = up.ancestor_id
                WHERE up.ancestor_id <> up.org_unit_id
                  AND %(source_key)s IN (up.source_key, above.source_key)
                LIMIT 1
                ''',
                {'keys': [self._listed[key] for key in self._own_metric_keys], 'source_key': source_key},
            )
            conflict = cur.fetchone()
        if conflict:
            key, low, low_level, low_source, high, high_level, high_source = conflict
            if low_source == high_source:
                raise ValueError(
                    f'Indicator {key} is sent at level {high_level} ("{high}") and level '
                    f'{low_level} ("{low}") in the same hierarchy. Send it at one level only.'
                )
            if low_source == source_key:
                name, level, other_name, other_level, other_source = (
                    low, low_level, high, high_level, high_source
                )
            else:
                name, level, other_name, other_level, other_source = (
                    high, high_level, low, low_level, low_source
                )
            raise ValueError(
                f'Indicator {key} already exists at level {other_level} ("{other_name}", from '
                f'{other_source}), so it cannot be sent at level {level} ("{name}") in the '
                f'same hierarchy.'
            )

    def _get_table_columns(self, conn, table_name: str) -> list[str]:
        # Asked for by delete_previous_data, both import_zip levels and every
        # table copy; the columns do not change during an import.
        if table_name not in self._table_columns:
            self._table_columns[table_name] = super()._get_table_columns(conn, table_name)
        return self._table_columns[table_name]

    def _canonical_indicator(self, key: str) -> str:
        """One spelling per indicator, so ``nb_x``, ``table.nb_x`` and
        ``heart360_table.nb_x`` compare equal: ``<table>.<column>`` for a
        reporting column, else the lower-cased key.

        ImportVersion2's lookup is used so the includeIndicators check in
        _resolve_indicator does not apply here.
        """
        key = key.strip().lower()
        if key not in self._canonical:
            catalog, shared = self._catalog
            try:
                table, column = ImportVersion2._resolve_indicator(self, key, catalog, shared)
            except ValueError:
                self._canonical[key] = key
            else:
                self._canonical[key] = f'{table.removeprefix(self.TABLE_PREFIX)}.{column}'
        return self._canonical[key]

    def _canonical_indicators(self, keys) -> frozenset[str]:
        return frozenset(map(self._canonical_indicator, keys))

    def _drop_restricted_indicators(self, metadata: dict) -> None:
        """Leave out the restricted indicators this source may not send.

        The rest of the zip imports; the dropped ones are named in a warning.
        """
        source_key = metadata.get('source_key', '')
        forbidden = {
            self._canonical_indicator(key)
            for key in self._restrictions.forbidden_for(source_key)
        }
        self._dropped = {
            key for key in self._listed_indicators(metadata)
            if self._canonical_indicator(key) in forbidden
        }
        self.ignored_keys = frozenset(self._dropped)
        self._listed = self._listed_indicators(metadata)
        # includeIndicators alone: a key in indicators.csv that is not listed
        # rejects the zip anyway, so the file need not be read for this.
        self._own_indicators = self._canonical_indicators(self._listed)
        if self._dropped:
            head = (
                f'Source {source_key!r} contains {len(self._dropped)} restricted indicator(s) '
                f'it is not allowed to send. They were dropped'
            )
            self.warnings.append(
                f'{head} and the other indicators were imported: {", ".join(sorted(self._dropped))}'
                if self._listed else
                f'{head}. The zip has no other indicators, so no indicator data was imported: '
                f'{", ".join(sorted(self._dropped))}'
            )

    def _check_central_org_unit_free(
        self,
        cur,
        source_key: str,
        row: dict,
        central_id: int,
        carries_data: bool,
        used_by_this_leaf: dict[int, tuple[int, str, bool]],
    ) -> None:
        """Version 2's check, except that a version 3 source may share an org unit
        as long as no indicator is sent twice for it.

        Runs after delete_previous_data, so this source's own earlier values
        are gone: any value already stored on the org unit for one of this
        zip's indicators comes from another source and would be added to it.
        A zip that sends only indicator_metrics values (population, screening)
        may share a unit with any source, an EHR facility included: its values
        never mix with reporting numbers, and each re-import or purge deletes
        only its own indicator_metrics rows.  A zip that also sends reporting
        columns may share only with version 3 sources, which list theirs.
        """
        same_leaf = used_by_this_leaf.get(central_id)
        if same_leaf is not None and (carries_data or same_leaf[2]):
            # Two org units of this zip on one central org unit: version 2's error.
            super()._check_central_org_unit_free(
                cur, source_key, row, central_id, carries_data, used_by_this_leaf
            )

        # A version 3 source saves a loaded_signature; versions 1 and 2 do not.  A purge
        # clears it; version 2's check then decides by the rows on the unit.
        cur.execute(
            '''
            SELECT m.leaf_node_key,
                   bool_and(m.carries_data),
                   bool_and(s.loaded_signature IS NOT NULL)
            FROM heart360tk_reporting.import_facility_mapping m
            LEFT JOIN heart360tk_reporting.import_source_control s
              ON s.source_key = m.leaf_node_key
            WHERE m.central_org_unit_id = %s
              AND m.leaf_node_key <> %s
              AND (m.carries_data OR %s)
            GROUP BY 1
            ORDER BY 1
            ''',
            (central_id, source_key, carries_data),
        )
        others = cur.fetchall()
        if not others:
            return
        if self._own_columns and not all(is_v3 for _, _, is_v3 in others):
            # Version 1 and 2 sources do not list their columns, so any of this
            # zip's reporting columns could be added to theirs.
            super()._check_central_org_unit_free(
                cur, source_key, row, central_id, carries_data, used_by_this_leaf
            )
            return

        duplicates = self._indicators_stored_on(cur, central_id)
        if not duplicates:
            return
        cur.execute('SELECT name FROM heart360tk_schema.org_units WHERE id = %s', (central_id,))
        central_name = cur.fetchone()[0]
        raise ValueError(
            f'Duplicate indicator: "{central_name}" (central id {central_id}) already has '
            f'{", ".join(duplicates)} from {", ".join(key for key, _, _ in others)}. '
            f'Two sources may share an org unit only for different indicators. Stop '
            f'sending these indicators for your org unit "{row["name"]}" (id '
            f'{row["leaf_id"]}), or map it to a different central org unit.'
        )

    def _indicators_stored_on(self, cur, central_id: int) -> list[str]:
        """This zip's indicators that already have a value on the central org unit."""
        found = []
        if self._own_metric_keys:
            cur.execute(
                'SELECT DISTINCT lower(indicator_key) FROM heart360tk_reporting.indicator_metrics '
                'WHERE org_unit_id = %s AND lower(indicator_key) = ANY(%s)',
                (central_id, sorted(self._own_metric_keys)),
            )
            found += [key for (key,) in cur.fetchall()]
        for table, columns in sorted(self._own_columns.items()):
            columns = sorted(columns)
            cur.execute(
                sql.SQL('SELECT {} FROM heart360tk_reporting.{} WHERE org_unit_id = %s').format(
                    sql.SQL(', ').join(
                        sql.SQL('bool_or({} IS NOT NULL)').format(sql.Identifier(c))
                        for c in columns
                    ),
                    sql.Identifier(table),
                ),
                (central_id,),
            )
            dataset = table.removeprefix(self.TABLE_PREFIX)
            found += [f'{dataset}.{c}' for c, has in zip(columns, cur.fetchone()) if has]
        return sorted(found)

    def delete_previous_data(self, conn, source_key, extract_dir, metadata) -> None:
        """Clear only the indicators this zip carries; the source's others stay."""
        self._listed = self._listed_indicators(metadata)
        with conn.cursor() as cur:
            # indicator_metrics rows carry their source: clear this source's rows
            # for the listed indicators wherever they are.
            cur.execute(
                'DELETE FROM heart360tk_reporting.indicator_metrics '
                'WHERE source_key = %s AND indicator_key = ANY(%s)',
                (source_key, sorted(self._listed.values())),
            )

            cur.execute(
                'SELECT DISTINCT central_org_unit_id '
                'FROM heart360tk_reporting.import_facility_mapping WHERE leaf_node_key = %s',
                (source_key,),
            )
            org_unit_ids = [row[0] for row in cur.fetchall()]
            if not org_unit_ids:
                return

            # Reporting columns this source sent before.  Only those are cleared: a
            # newly listed column may hold another source's values on a shared org
            # unit, which must stay so the import reports the duplicate indicator.
            # None recorded (imported before this was kept): every listed column.
            cur.execute(
                'SELECT table_name, column_name FROM heart360tk_reporting.import_source_indicator '
                'WHERE source_key = %s',
                (source_key,),
            )
            sent_before = set(cur.fetchall())

            table_columns = {t: self._get_table_columns(conn, t) for t in self.REPORTING_TABLES}
            catalog, shared = self._indicator_catalog(table_columns)
            by_table: dict[str, set[str]] = {}
            # Every listed indicator: a key in indicators.csv that is not
            # listed rejects the zip, so the file need not be read here.
            for key in self._listed:
                try:
                    table, column = self._resolve_indicator(key, catalog, shared)
                except ValueError:
                    continue  # the import reports an unknown key with its lines
                if table != EXTRA_TABLE and (not sent_before or (table, column) in sent_before):
                    by_table.setdefault(table, set()).add(column)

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

    def _listed_indicators(self, metadata: dict) -> dict[str, str]:
        listed = metadata.get('includeIndicators')
        if not isinstance(listed, list) or not all(
            isinstance(key, str) and key.strip() for key in listed
        ):
            raise ValueError(
                'metadata.json must have includeIndicators, a list of indicator keys'
            )
        keys = {key.strip().lower(): key.strip() for key in listed}
        return {k: v for k, v in keys.items() if k not in self._dropped}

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

    def _keeps_empty_value(self, table: str) -> bool:
        # indicator_metrics has one row per indicator value: no value, no row.
        return table != EXTRA_TABLE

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
                    # source_key is left empty (NULL): the insert sets it.
                    writer.writerow(record.get(column, '') for column in columns)

    def _mapped_insert_sql(self, table_name, table_columns, temp_table):
        if table_name != EXTRA_TABLE:
            return super()._mapped_insert_sql(table_name, table_columns, temp_table)
        # Keyed by indicator_key too, and value is not a count of the base kind.
        # source_key records the leaf node that sent the value, so deleting
        # (re-import, purge) removes exactly its rows.
        return sql.SQL(
            'INSERT INTO heart360tk_reporting.{table} '
            '(org_unit_id, indicator_key, ref_month, value, source_key) '
            'SELECT m.central_org_unit_id, t.indicator_key, t.ref_month, SUM(t.value), m.leaf_node_key '
            'FROM {temp} t '
            'JOIN heart360tk_reporting.import_facility_mapping m '
            '  ON m.leaf_node_key = %s AND m.leaf_org_unit_id = t.org_unit_id '
            'GROUP BY m.central_org_unit_id, t.indicator_key, t.ref_month, m.leaf_node_key '
            'ON CONFLICT (org_unit_id, indicator_key, ref_month) DO UPDATE '
            'SET value = COALESCE({table}.value + EXCLUDED.value, {table}.value, EXCLUDED.value)'
        ).format(table=sql.Identifier(table_name), temp=sql.Identifier(temp_table))
