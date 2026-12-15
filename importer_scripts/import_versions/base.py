import csv
import hashlib
import json
import logging
import os
import zipfile
from collections import Counter
from datetime import datetime, timezone
from typing import NamedTuple

from psycopg2 import sql

from orgunit_mapping import MappingRule, find_matching_rule

log = logging.getLogger(__name__)

# Unique key of every monthly reporting table (see idx_*_org_month indexes).
AGGREGATE_KEY = ('org_unit_id', 'ref_month')

# The version 2 data file; version 1 looks for it to catch a mislabelled zip.
INDICATORS_FILE = 'heart360_merged_indicators.csv'


class ResolvedOrgUnit(NamedTuple): 
    """Where one leaf org unit ended up in the central hierarchy.

    ``level_shift`` is how far a mapping rule moved the org unit from the level
    its leaf node gave it.  Descendants inherit the shift so the subtree keeps
    its shape; it is 0 for everything that imports unmapped.
    """

    central_id: int
    level_shift: int


class BaseImportVersion:
    REPORTING_TABLES: list[str] = []
    SKIP_FILES = frozenset({'metadata.json', 'orgunit.csv'})
    # True lets a zip that has not changed skip the truncate and reimport.
    SKIP_REIMPORT_IF_UNCHANGED = False
    # Files the importer reads, which go into the hash; other files in the zip are ignored.
    HASHED_FILES: tuple[str, ...] = ()
    # metadata.json keys that change what gets imported, so they go into the hash.
    # The rest of metadata.json (export time, counts) changes on every export.
    HASHED_METADATA_KEYS: tuple[str, ...] = ()

    def __init__(self) -> None:
        # Problems that do not stop the import, noted on its import_run_log row.
        self.warnings: list[str] = []
        # False (can_create_org_units: no): org units are only found by name, never created.
        self.can_create_org_units = True
        # Built by _has_reporting_rows on first use.
        self._reporting_rows_sql: sql.Composable | None = None

    @classmethod
    def check_files(cls, names: list[str]) -> str | None:
        """Why a zip holding ``names`` cannot be this version, or None.

        Runs during validation, before any data is touched.
        """
        return None

    @classmethod
    def content_hash(cls, zip_path: str) -> str | None:
        """SHA-256 of what the zip would import, or None when this version must
        always reimport: the HASHED_FILES plus the HASHED_METADATA_KEYS."""
        if not cls.SKIP_REIMPORT_IF_UNCHANGED:
            return None
        with zipfile.ZipFile(zip_path) as zf:
            metadata = json.loads(zf.read('metadata.json'))
            digest = hashlib.sha256(
                json.dumps({key: metadata.get(key) for key in cls.HASHED_METADATA_KEYS}).encode()
            )
            names = {name.lower(): name for name in zf.namelist()}
            for wanted in cls.HASHED_FILES:
                # A fixed-length digest per file keeps file names and contents from blurring together.
                file_digest = hashlib.sha256()
                if wanted in names:
                    with zf.open(names[wanted]) as f:
                        while chunk := f.read(1024 * 1024):
                            file_digest.update(chunk)
                digest.update(f'{len(wanted)}:{wanted}:'.encode() + file_digest.digest())
        return digest.hexdigest()

    @classmethod
    def delete_source_data(cls, conn, source_key: str) -> None:
        """Delete the reporting rows an earlier import of ``source_key`` loaded.

        They are found through the source's org unit mapping. In indicator_metrics,
        only this source's rows are deleted, because a parent unit may also hold
        another source's values, such as a district's population. The mapping
        itself is replaced by import_org_units.
        """
        from import_versions import all_reporting_tables

        with conn.cursor() as cur:
            cur.execute(
                'SELECT DISTINCT central_org_unit_id '
                'FROM heart360tk_reporting.import_facility_mapping WHERE leaf_node_key = %s',
                (source_key,),
            )
            org_unit_ids = [row[0] for row in cur.fetchall()]
            if not org_unit_ids:
                return
            cur.execute(
                "SELECT table_name FROM information_schema.columns "
                "WHERE table_schema = 'heart360tk_reporting' AND column_name = 'org_unit_id' "
                "AND table_name = ANY(%s)",
                (all_reporting_tables(),),
            )
            for (table_name,) in cur.fetchall():
                own_rows = table_name == 'indicator_metrics'
                cur.execute(
                    sql.SQL(
                        'DELETE FROM heart360tk_reporting.{} WHERE org_unit_id = ANY(%s){}'
                    ).format(
                        sql.Identifier(table_name),
                        sql.SQL(' AND source_key = %s' if own_rows else ''),
                    ),
                    (org_unit_ids, source_key) if own_rows else (org_unit_ids,),
                )

    @classmethod
    def truncate_reporting_tables(cls, conn) -> None:
        from import_versions import all_reporting_tables

        with conn.cursor() as cur:
            for table_name in all_reporting_tables():
                cur.execute(
                    sql.SQL('TRUNCATE TABLE heart360tk_reporting.{}').format(
                        sql.Identifier(table_name)
                    )
                )
                log.info('  Truncated heart360tk_reporting.%s', table_name)

    def import_zip(
        self,
        conn,
        extract_dir: str,
        metadata: dict,
        mapping_rules: list[MappingRule] | None = None,
    ) -> None:
        raise NotImplementedError

    def csv_to_table_name(self, csv_filename: str) -> str | None:
        table_name = os.path.splitext(csv_filename)[0].lower()
        if table_name in self.REPORTING_TABLES:
            return table_name
        return None

    def _read_orgunit_rows(self, csv_path: str) -> list[dict]:
        with open(csv_path, 'r', encoding='utf-8') as csv_file:
            return self._build_orgunit_rows(csv.DictReader(csv_file))

    @staticmethod
    def _build_orgunit_rows(csv_rows) -> list[dict]:
        """orgunit.csv rows as org unit dicts, parents before children."""
        rows = []
        for row in csv_rows:
            parent_raw = (row.get('parent_id') or '').strip()
            rows.append({
                'leaf_id': int(row['id']),
                'name': row['name'].strip(),
                'level': int(row['level']),
                'leaf_parent_id': int(parent_raw) if parent_raw else None,
            })
        rows.sort(key=lambda item: (item['level'], item['leaf_id']))
        return rows

    def _upsert_org_unit_mapping(
        self,
        conn,
        source_key: str,
        leaf_org_unit_id: int,
        central_org_unit_id: int,
        metadata: dict,
        carries_data: bool,
    ) -> None:
        """Persist leaf→central org_unit id mapping (all hierarchy levels)."""
        extract_epoch = metadata.get('generated_at_epoch')
        last_extract_date = (
            datetime.fromtimestamp(extract_epoch, tz=timezone.utc)
            if extract_epoch is not None
            else None
        )

        with conn.cursor() as cur:
            cur.execute(
                '''
                INSERT INTO heart360tk_reporting.import_facility_mapping
                    (leaf_node_key, leaf_org_unit_id, central_org_unit_id,
                     last_updated_date, last_extract_date, carries_data)
                VALUES (%s, %s, %s, NOW(), %s, %s)
                ''',
                (source_key, leaf_org_unit_id, central_org_unit_id,
                 last_extract_date, carries_data),
            )

    def _org_unit_ids_with_data(self, extract_dir: str) -> set[int]:
        """Leaf org unit ids that have rows in this zip's reporting CSVs."""
        ids = set()
        for filename in os.listdir(extract_dir):
            if filename in self.SKIP_FILES or self.csv_to_table_name(filename) is None:
                continue
            with open(os.path.join(extract_dir, filename), 'r', encoding='utf-8') as csv_file:
                for row in csv.DictReader(csv_file):
                    value = (row.get('org_unit_id') or '').strip()
                    if value:
                        ids.add(int(value))
        return ids

    def _check_central_org_unit_free(
        self,
        cur,
        source_key: str,
        row: dict,
        central_id: int,
        carries_data: bool,
        used_by_this_leaf: dict[int, tuple[int, str, bool]],
    ) -> None:
        """Refuse to put two leaf org units on one central org unit when either carries numbers.

        Their numbers would otherwise be added together on one record.  Parents
        that carry no numbers of their own (a shared region or district) may be shared.

        indicator_metrics values (population, screening) never conflict with
        reporting numbers: they are in a different table, and every re-import or
        purge removes only its own source's rows.  So when the unit has no rows
        in the other reporting tables, a source with indicator_metrics values on
        it sends only those, and may share the unit, whether the unit is a
        district or a facility.  A source with no rows there at all (an EHR
        facility with no patients yet) still may not.  This source's own rows
        were deleted before the check, so any rows found belong to other sources.
        """
        owner = None
        same_leaf = used_by_this_leaf.get(central_id)
        if same_leaf is not None and (carries_data or same_leaf[2]):
            owner = f'org unit "{same_leaf[1]}" (id {same_leaf[0]}) of this leaf node'
        else:
            # Other sources on the unit; when this one carries no numbers, only
            # those that do.  Sources with indicator_metrics values sort last.
            cur.execute(
                '''
                SELECT m.leaf_node_key, m.leaf_org_unit_id,
                       EXISTS (
                           SELECT 1 FROM heart360tk_reporting.indicator_metrics im
                           WHERE im.source_key = m.leaf_node_key
                             AND im.org_unit_id = m.central_org_unit_id
                       )
                FROM heart360tk_reporting.import_facility_mapping m
                WHERE m.central_org_unit_id = %s
                  AND m.leaf_node_key <> %s
                  AND (m.carries_data OR %s)
                ORDER BY 3, 1, 2
                ''',
                (central_id, source_key, carries_data),
            )
            others = cur.fetchall()
            # Read the unit's rows only when it is shared: most units are not.
            if others and not self._has_reporting_rows(cur, central_id):
                if not carries_data:
                    return
                others = [other for other in others if not other[2]]
            if others:
                owner = f'{others[0][0]} (its org unit id {others[0][1]})'

        if owner is None:
            return
        cur.execute('SELECT name FROM heart360tk_schema.org_units WHERE id = %s', (central_id,))
        central_name = cur.fetchone()[0]
        raise ValueError(
            f'Mapping conflict: "{central_name}" (central id {central_id}) is already used by '
            f'{owner}. Use a different name or id for your org unit "{row["name"]}" '
            f'(id {row["leaf_id"]}) for mapping on central.'
        )

    def _has_reporting_rows(self, cur, central_id: int) -> bool:
        """Whether a reporting table other than indicator_metrics has a row for the unit.

        One query per call; it is built once per zip.
        """
        if self._reporting_rows_sql is None:
            from import_versions import all_reporting_tables

            cur.execute(
                "SELECT table_name FROM information_schema.columns "
                "WHERE table_schema = 'heart360tk_reporting' AND column_name = 'org_unit_id' "
                "AND table_name = ANY(%s) AND table_name <> 'indicator_metrics' "
                "ORDER BY table_name",
                (all_reporting_tables(),),
            )
            tables = [table_name for (table_name,) in cur.fetchall()]
            self._reporting_rows_sql = sql.SQL('SELECT {}').format(
                sql.SQL(' OR ').join(
                    sql.SQL(
                        'EXISTS (SELECT 1 FROM heart360tk_reporting.{} WHERE org_unit_id = %(id)s)'
                    ).format(sql.Identifier(table_name))
                    for table_name in tables
                ) if tables else sql.SQL('false')
            )
        cur.execute(self._reporting_rows_sql, {'id': central_id})
        return cur.fetchone()[0]

    def _upsert_org_unit(self, cur, name: str, level: int, parent_id: int | None) -> int:
        """Match or create one central org unit and return its id."""
        cur.execute(
            'SELECT heart360tk_schema.upsert_org_unit(%s, %s, %s)',
            (name, level, parent_id),
        )
        central_id = cur.fetchone()[0]
        if central_id is None:
            raise ValueError(
                f'Could not upsert org unit {name!r} '
                f'(level={level}, parent_id={parent_id})'
            )
        return central_id

    def _resolve_target_hierarchy(self, cur, hierarchy: tuple[str, ...]) -> int | None:
        """Resolve/create the ancestor chain of a mapping rule, top level first.

        Returns the central id of the last ancestor — the parent the mapped org
        unit is placed under — or None when the rule names no ancestors.
        """
        parent_id = None
        for level, ancestor_name in enumerate(hierarchy, start=1):
            parent_id = self._upsert_org_unit(cur, ancestor_name, level, parent_id)
        return parent_id

    def _sync_org_unit_id_sequence(self, cur) -> None:
        """Keep the SERIAL sequence ahead of explicitly inserted org unit ids."""
        cur.execute(
            '''
            SELECT setval(
                pg_get_serial_sequence('heart360tk_schema.org_units', 'id'),
                GREATEST(
                    nextval(pg_get_serial_sequence('heart360tk_schema.org_units', 'id')),
                    (SELECT COALESCE(MAX(id), 1) FROM heart360tk_schema.org_units)
                )
            )
            '''
        )

    def _leaf_placement(
        self,
        row: dict,
        parent: ResolvedOrgUnit | None,
    ) -> tuple[int, int | None]:
        """(level, parent id) the leaf node's own hierarchy gives an org unit."""
        central_level = row['level'] + (parent.level_shift if parent else 0)
        if central_level < 1:
            raise ValueError(
                f'Org unit {row["name"]!r} (leaf id {row["leaf_id"]}) would land at '
                f'level {central_level} — a mapping rule placed an ancestor too '
                'high in the central hierarchy'
            )
        return central_level, parent.central_id if parent else None

    def _rule_placement(self, cur, rule: MappingRule) -> tuple[int, int | None] | None:
        """(level, parent id) targetOrgUnitHierarchy asks for; None if it is not listed."""
        if rule.target_org_unit_hierarchy is None:
            return None
        parent_id = self._resolve_target_hierarchy(cur, rule.target_org_unit_hierarchy)
        return rule.target_level, parent_id

    def _place_mapped_org_unit(
        self,
        cur,
        rule: MappingRule,
        row: dict,
        parent: ResolvedOrgUnit | None,
    ) -> tuple[int, int]:
        """Pin an org unit onto the central record the rule names.

        With targetOrgUnitId the record is that id: created when it does not
        exist, otherwise the leaf org unit is merged into it.  Without one it is
        the record named targetOrgUnitName at its position, created on first use;
        a rule listing only targetOrgUnitHierarchy uses the leaf org unit's own name.

        Only what the rule lists is applied.  targetOrgUnitName names a record
        that is being created; an existing record is never renamed.
        targetOrgUnitHierarchy sets the position.  Anything left out keeps the
        existing record's value, or for a new record the leaf node's own.
        Returns its (central id, central level).
        """
        placement = self._rule_placement(cur, rule)
        if rule.target_org_unit_id is not None:
            return self._place_org_unit_by_id(cur, rule, row, parent, placement)

        level, parent_id = placement or self._leaf_placement(row, parent)
        name = rule.target_org_unit_name or row['name']
        central_id = self._upsert_org_unit(cur, name, level, parent_id)
        return central_id, level

    def _place_org_unit_by_id(
        self,
        cur,
        rule: MappingRule,
        row: dict,
        parent: ResolvedOrgUnit | None,
        placement: tuple[int, int | None] | None,
    ) -> tuple[int, int]:
        """Create the record with id targetOrgUnitId, or re-place the existing one (name unchanged)."""
        target_id = rule.target_org_unit_id

        cur.execute(
            '''
            SELECT name, level, parent_id
            FROM heart360tk_schema.org_units
            WHERE id = %s
            ''',
            (target_id,),
        )
        existing = cur.fetchone()

        if existing is None:
            name = rule.target_org_unit_name or row['name']
            level, parent_id = placement or self._leaf_placement(row, parent)
            self._check_name_free(cur, target_id, name, level, parent_id)
            cur.execute(
                '''
                INSERT INTO heart360tk_schema.org_units (id, name, level, parent_id)
                VALUES (%s, %s, %s, %s)
                ''',
                (target_id, name, level, parent_id),
            )
            self._sync_org_unit_id_sequence(cur)
            action = 'Created'
        else:
            # An existing record keeps its name; targetOrgUnitName only names a new one.
            name = existing[0]
            level, parent_id = placement or (existing[1], existing[2])
            if (name, level, parent_id) == tuple(existing):
                return target_id, level
            self._check_name_free(cur, target_id, name, level, parent_id)
            cur.execute(
                '''
                UPDATE heart360tk_schema.org_units
                SET name = %s, level = %s, parent_id = %s
                WHERE id = %s
                ''',
                (name, level, parent_id, target_id),
            )
            action = 'Updated'

        log.info(
            '    %s central org unit id=%d (%s, level=%d, parent_id=%s)',
            action, target_id, name, level, parent_id,
        )
        return target_id, level

    def _check_name_free(
        self,
        cur,
        target_id: int,
        name: str,
        level: int,
        parent_id: int | None,
    ) -> None:
        """Fail clearly when a different record already holds this name at this spot.

        org_units allows one name per (level, parent); without this check the
        write fails on the unique index with a much less helpful message.
        """
        cur.execute(
            '''
            SELECT id
            FROM heart360tk_schema.org_units
            WHERE name = %s
              AND level = %s
              AND parent_id IS NOT DISTINCT FROM %s
              AND id <> %s
            ''',
            (name, level, parent_id, target_id),
        )
        clash = cur.fetchone()
        if clash is not None:
            raise ValueError(
                f'Cannot give central org unit id={target_id} the name {name!r} at '
                f'level {level} under parent_id={parent_id}: id {clash[0]} already '
                'has that name there'
            )

    def _place_leaf_org_unit(
        self,
        cur,
        row: dict,
        parent: ResolvedOrgUnit | None,
    ) -> tuple[int, int]:
        """Resolve an unmapped org unit against the leaf node's own hierarchy.

        Returns its (central id, central level).
        """
        level, parent_id = self._leaf_placement(row, parent)
        return self._upsert_org_unit(cur, row['name'], level, parent_id), level

    def _resolve_parent(
        self,
        row: dict,
        resolved: dict[int, ResolvedOrgUnit],
        source_key: str,
    ) -> ResolvedOrgUnit | None:
        leaf_parent_id = row['leaf_parent_id']
        if leaf_parent_id is None:
            return None

        parent = resolved.get(leaf_parent_id)
        if parent is None:
            raise ValueError(
                f'orgunit.csv parent id {leaf_parent_id} for leaf id {row["leaf_id"]} '
                f'was not processed before its child (source_key={source_key})'
            )
        return parent

    def import_org_units(
        self,
        conn,
        extract_dir: str,
        source_key: str,
        metadata: dict,
        mapping_rules: list[MappingRule] | None = None,
    ) -> dict[int, int]:
        """Merge orgunit.csv into central org_units; return leaf_id -> central_id map.

        Each leaf node may define its own hierarchy depth (e.g. 2, 4, or 5 levels).
        Rows are processed parent-before-child using level order from the CSV.
        Every leaf org_unit id is recorded in import_facility_mapping for reporting
        table id remapping, regardless of level.

        An org unit matching one of mapping_rules is pinned onto the central
        record that rule names instead of being resolved against its leaf node's
        hierarchy.  Without a match — or without any rules — it imports exactly
        as it did before mapping existed.

        When can_create_org_units is False nothing is created: each org unit is
        found by its name alone, whatever its level or parent in either tree;
        mapping_rules are ignored.  Org unit names are unique in the central
        node.  An org unit whose name is not there is skipped and gets no
        import_facility_mapping row, so its data is not loaded.  Skipping is
        normal (a population file lists far more org units than the central node
        has), so it is only counted; a warning is raised only when none of the
        org units with data is found, so no data is imported.
        """
        csv_path = os.path.join(extract_dir, 'orgunit.csv')
        if not os.path.isfile(csv_path):
            raise FileNotFoundError('orgunit.csv not found in zip')

        org_rows = self._read_orgunit_rows(csv_path)
        if not self.can_create_org_units:
            self._check_names_unique(org_rows)
        mapping_rules = mapping_rules or []
        resolved: dict[int, ResolvedOrgUnit] = {}
        # A unit with no children still counts, so a facility with no patients
        # yet cannot be merged before its numbers arrive.
        parent_ids = {row['leaf_parent_id'] for row in org_rows}
        data_ids = self._org_unit_ids_with_data(extract_dir)
        used_by_this_leaf: dict[int, tuple[int, str, bool]] = {}
        # Org units of a no-create source whose name is not in the central node.
        missing = 0

        with conn.cursor() as cur:
            cur.execute(
                '''
                DELETE FROM heart360tk_reporting.import_facility_mapping
                WHERE leaf_node_key = %s
                ''',
                (source_key,),
            )

            by_name = (
                None if self.can_create_org_units
                else self._central_org_units_by_name(cur, {row['name'] for row in org_rows})
            )

            for row in org_rows:
                leaf_id, name, level = row['leaf_id'], row['name'], row['level']
                rule = None

                if by_name is not None:
                    if name not in by_name:
                        missing += 1  # counted, not logged one by one: there may be thousands
                        continue
                    central_id, central_level = by_name[name]
                elif (rule := find_matching_rule(mapping_rules, leaf_id, name)) is not None:
                    parent = self._resolve_parent(row, resolved, source_key)
                    central_id, central_level = self._place_mapped_org_unit(
                        cur, rule, row, parent
                    )
                else:
                    parent = self._resolve_parent(row, resolved, source_key)
                    central_id, central_level = self._place_leaf_org_unit(
                        cur, row, parent
                    )

                carries_data = leaf_id in data_ids or leaf_id not in parent_ids
                self._check_central_org_unit_free(
                    cur, source_key, row, central_id, carries_data, used_by_this_leaf
                )
                used_by_this_leaf.setdefault(central_id, (leaf_id, name, carries_data))

                resolved[leaf_id] = ResolvedOrgUnit(central_id, central_level - level)
                self._upsert_org_unit_mapping(
                    conn, source_key, leaf_id, central_id, metadata, carries_data
                )
                log.info(
                    '  Mapped org unit leaf_id=%d -> central_id=%d (%s, level=%d)%s',
                    leaf_id,
                    central_id,
                    name,
                    central_level,
                    f' by rule {rule.describe()}' if rule else '',
                )

        # Warn when no data loads: none of the org units with data was found.
        if not self.can_create_org_units and data_ids and not data_ids & resolved.keys():
            self.warnings.append(
                f'None of the {len(data_ids)} org unit(s) with data in orgunit.csv was found '
                'in the central node, so no data was imported (can_create_org_units: no)'
            )
        log.info(
            '  Merged %d org unit(s) for source_key=%s%s',
            len(resolved),
            source_key,
            '' if self.can_create_org_units else f'; skipped {missing} not in the central node',
        )
        return {leaf_id: unit.central_id for leaf_id, unit in resolved.items()}

    @staticmethod
    def _check_names_unique(org_rows: list[dict]) -> None:
        """Stop the import when orgunit.csv repeats a name.

        A can_create_org_units: no source finds org units by name, so a repeated
        name would put two org units' data on one central org unit.
        """
        counts = Counter(row['name'] for row in org_rows)
        # Blank names match nothing and are skipped, so they are not duplicates.
        repeated = sorted(name for name, count in counts.items() if name and count > 1)
        if repeated:
            raise ValueError(
                f'orgunit.csv has duplicate org unit names: {", ".join(repeated[:5])}'
                + (f' (+{len(repeated) - 5} more)' if len(repeated) > 5 else '')
                + '. With can_create_org_units: no each name may appear only once'
            )

    @staticmethod
    def _central_org_units_by_name(cur, names: set[str]) -> dict[str, tuple[int, int]]:
        """{name: (central id, level)} for the central org units with these names.

        One query for the whole zip.  Names match exactly, letter case included.
        """
        cur.execute(
            'SELECT name, id, level FROM heart360tk_schema.org_units WHERE name = ANY(%s)',
            (sorted(names),),
        )
        return {name: (central_id, level) for name, central_id, level in cur.fetchall()}

    def _get_table_columns(self, conn, table_name: str) -> list[str]:
        with conn.cursor() as cur:
            cur.execute(
                '''
                SELECT column_name
                FROM information_schema.columns
                WHERE table_schema = 'heart360tk_reporting'
                  AND table_name = %s
                ORDER BY ordinal_position
                ''',
                (table_name,),
            )
            return [row[0] for row in cur.fetchall()]

    def _mapped_insert_sql(
        self,
        table_name: str,
        table_columns: list[str],
        temp_table: str,
    ) -> sql.Composed:
        """INSERT that moves staged rows onto their central org units.

        When the table is keyed by (org_unit_id, ref_month), every other column
        is a patient count, so rows landing on the same central org unit and
        month are added together: within this zip by GROUP BY, and across leaf
        nodes imported earlier in the run by ON CONFLICT.  NULL + n keeps n.
        """
        target = sql.Identifier(table_name)
        temp = sql.Identifier(temp_table)
        mapped_from = sql.SQL(
            'FROM {temp} t '
            'JOIN heart360tk_reporting.import_facility_mapping m '
            '  ON m.leaf_node_key = %s '
            ' AND m.leaf_org_unit_id = t.org_unit_id'
        ).format(temp=temp)

        def staged(column: str) -> sql.Composable:
            if column == 'org_unit_id':
                return sql.SQL('m.central_org_unit_id')
            return sql.SQL('t.{}').format(sql.Identifier(column))

        columns = sql.SQL(', ').join(map(sql.Identifier, table_columns))

        if not set(AGGREGATE_KEY) <= set(table_columns):
            return sql.SQL('INSERT INTO heart360tk_reporting.{target} ({columns}) '
                           'SELECT {values} {mapped_from}').format(
                target=target,
                columns=columns,
                values=sql.SQL(', ').join(staged(c) for c in table_columns),
                mapped_from=mapped_from,
            )

        counts = [c for c in table_columns if c not in AGGREGATE_KEY]
        values = sql.SQL(', ').join(
            staged(c) if c in AGGREGATE_KEY
            else sql.SQL('SUM({})').format(staged(c))
            for c in table_columns
        )
        on_conflict = (
            sql.SQL('DO UPDATE SET {}').format(sql.SQL(', ').join(
                sql.SQL('{col} = COALESCE({target}.{col} + EXCLUDED.{col}, '
                        '{target}.{col}, EXCLUDED.{col})').format(
                    col=sql.Identifier(c), target=target,
                )
                for c in counts
            ))
            if counts else sql.SQL('DO NOTHING')
        )

        return sql.SQL(
            'INSERT INTO heart360tk_reporting.{target} ({columns}) '
            'SELECT {values} {mapped_from} '
            'GROUP BY {group_by} '
            'ON CONFLICT ({key}) {on_conflict}'
        ).format(
            target=target,
            columns=columns,
            values=values,
            mapped_from=mapped_from,
            group_by=sql.SQL(', ').join(staged(c) for c in AGGREGATE_KEY),
            key=sql.SQL(', ').join(map(sql.Identifier, AGGREGATE_KEY)),
            on_conflict=on_conflict,
        )

    def copy_csv_to_table(
        self,
        conn,
        table_name: str,
        csv_path: str,
        source_key: str,
    ) -> None:
        table_columns = self._get_table_columns(conn, table_name)
        if not table_columns:
            raise ValueError(f'No columns found for reporting table {table_name}')

        temp_table = f'tmp_import_{table_name}'

        with conn.cursor() as cur:
            cur.execute(
                sql.SQL(
                    'CREATE TEMP TABLE {} (LIKE heart360tk_reporting.{} INCLUDING DEFAULTS) '
                    'ON COMMIT DROP'
                ).format(
                    sql.Identifier(temp_table),
                    sql.Identifier(table_name),
                )
            )

            with open(csv_path, 'r', encoding='utf-8') as csv_file:
                cur.copy_expert(
                    sql.SQL(
                        'COPY {} FROM STDIN WITH (FORMAT CSV, HEADER TRUE)'
                    ).format(sql.Identifier(temp_table)).as_string(conn),
                    csv_file,
                )

            if 'org_unit_id' in table_columns:
                cur.execute(
                    self._mapped_insert_sql(table_name, table_columns, temp_table),
                    (source_key,),
                )
            else:
                cur.execute(
                    sql.SQL(
                        'INSERT INTO heart360tk_reporting.{target} '
                        'SELECT * FROM {temp}'
                    ).format(
                        target=sql.Identifier(table_name),
                        temp=sql.Identifier(temp_table),
                    )
                )

            inserted = cur.rowcount

        if inserted == 0:
            log.warning(
                '  No rows imported into %s from %s',
                table_name,
                os.path.basename(csv_path),
            )
        else:
            log.info(
                '  Imported %d row(s) into %s from %s',
                inserted,
                table_name,
                os.path.basename(csv_path),
            )
