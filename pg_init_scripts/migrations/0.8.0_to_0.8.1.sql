BEGIN;

SET ROLE heart360tk;
SET search_path TO heart360tk_schema;

-- Indicators each version 3 source has sent, until it is purged: a reporting table
-- column, or (table_name 'indicator_metrics') an indicator_key. Re-imports and purges
-- clear only these, so another source's values on a shared org unit stay. A source
-- with no rows (version 1/2) has its whole rows deleted on its org units.
CREATE TABLE IF NOT EXISTS heart360tk_reporting.import_source_indicator (
    source_key  TEXT NOT NULL,
    table_name  TEXT NOT NULL,
    column_name TEXT NOT NULL,
    PRIMARY KEY (source_key, table_name, column_name)
);

-- Lookups by org unit: dashboard panels, purge, and the version 3 duplicate check.
CREATE INDEX IF NOT EXISTS idx_indicator_metrics_org_month
    ON heart360tk_reporting.indicator_metrics (org_unit_id, ref_month);

-- Sources imported before 0.8.1 have no list yet. Re-import each version 3 source
-- once so it records its indicators: the signature stays non-NULL (it still marks
-- version 3, and the importer does not empty every table), it just no longer matches.
UPDATE heart360tk_reporting.import_source_control
SET loaded_signature = 'imported-before-0.8.1'
WHERE loaded_signature IS NOT NULL;

-- A purge clears only the purged source's indicators on org units shared with
-- another source (see import_source_indicator).
CREATE OR REPLACE FUNCTION heart360tk_reporting.delete_leaf_node_data(
    p_source_keys text[],
    p_delete_hierarchy boolean DEFAULT false,
    p_purge_everything boolean DEFAULT false
)
RETURNS jsonb
LANGUAGE plpgsql
AS $$
DECLARE
    v_table_name text;
    v_central_org_unit_ids integer[];
    v_hierarchy_org_unit_ids integer[];
    v_valid_leaf_nodes text[] := ARRAY[]::text[];
    v_failed_leaf_nodes text[] := ARRAY[]::text[];
    v_error_message text;
    v_org_unit_id integer;
    v_own_org_unit_ids integer[];
    v_shared_org_unit_ids integer[];
    v_deleted bigint;
    v_shared_rows_deleted bigint := 0;
    v_set_columns text;

    v_report_tables text[] := ARRAY[
        'heart360_patients_category',
        'heart360_patients_under_care',
        'heart360_patients_registered',
        'heart360_blood_sugar_controlled',
        'heart360_blood_sugar_severity',
        'heart360_blood_sugar_missed_visits',
        'heart360_dm_bp_control',
        'heart360_dm_patients_under_care',
        'heart360_overdue_patients',
        'heart360_overdue_start_of_month',
        'heart360_overdue_patients_called',
        'heart360_overdue_returned_to_care',
        'heart360_cohort_patient_details',
        'heart360_dm_patients_catagory'
    ];

BEGIN
    -- delete everything if requested
    IF p_purge_everything THEN
        BEGIN
            -- 1. Delete all reporting data
            FOREACH v_table_name IN ARRAY v_report_tables
            LOOP
                EXECUTE format( 'TRUNCATE TABLE heart360tk_reporting.%I', v_table_name );
            END LOOP;

            -- 2. Delete all leaf-node mappings
            TRUNCATE TABLE heart360tk_reporting.import_facility_mapping;

            -- 3. Delete complete hierarchy
            TRUNCATE TABLE heart360tk_schema.org_units CASCADE;

            -- 4. Reset hierarchy sequence
            ALTER SEQUENCE heart360tk_schema.org_units_id_seq RESTART WITH 1;

            -- 5. Reset source status
            UPDATE heart360tk_reporting.import_source_control SET data_status = 'no_data', last_purged_at = NOW();

            -- 7. Delete indicator metrics
            TRUNCATE TABLE heart360tk_reporting.indicator_metrics;

            -- 8. Reset load signature
            UPDATE heart360tk_reporting.import_source_control SET loaded_signature = NULL;

            -- 9. Forget the indicators each source sent
            TRUNCATE TABLE heart360tk_reporting.import_source_indicator;

            RETURN jsonb_build_object(
                'success', true,
                'purge_everything', true,
                'message', 'All reporting data, facility mappings and hierarchy data purged successfully',
                'failed_count', 0
            );

        EXCEPTION WHEN OTHERS THEN
            RETURN jsonb_build_object(
                'success', false,
                'purge_everything', true,
                'message', 'Failed to purge all data: ' || SQLERRM,
                'failed_count', 0
            );
        END;
    END IF;

    -- At least one leaf node is required.
    IF p_source_keys IS NULL OR cardinality(p_source_keys) = 0 THEN
        RETURN jsonb_build_object(
            'success', false,
            'message', 'At least one leaf node is required',
            'failed_count', 0
        );
    END IF;

    -- 1. Identify valid (mapped) and invalid (unmapped) leaf nodes in bulk
    WITH mapped AS (
        SELECT leaf_node_key, ARRAY_AGG(DISTINCT central_org_unit_id) as c_ids
        FROM heart360tk_reporting.import_facility_mapping
        WHERE leaf_node_key = ANY(p_source_keys)
        GROUP BY leaf_node_key
    )
    SELECT 
        COALESCE(ARRAY_AGG(leaf_node_key), ARRAY[]::text[]),
        COALESCE(
            (SELECT ARRAY_AGG(DISTINCT unnest_c_ids) 
             FROM (SELECT unnest(c_ids) AS unnest_c_ids FROM mapped) sub),
            ARRAY[]::integer[]
        )
    INTO v_valid_leaf_nodes, v_central_org_unit_ids
    FROM mapped;

    -- Find nodes without mapping and format error directly
    SELECT COALESCE(ARRAY_AGG(k || ': No central org unit mapping found for leaf node: ' || k), ARRAY[]::text[])
    INTO v_failed_leaf_nodes
    FROM unnest(p_source_keys) k
    WHERE k <> ALL(v_valid_leaf_nodes);

    -- If no valid nodes to process, return early
    IF cardinality(v_valid_leaf_nodes) = 0 THEN
        RETURN jsonb_build_object(
            'success', false,
            'message', 'Data deletion failed for leaf nodes: ' || array_to_string(v_failed_leaf_nodes, ', '),
            'failed_count', cardinality(v_failed_leaf_nodes)
        );
    END IF;

    BEGIN
        -- 2a. indicator_metrics rows carry the leaf node that sent them
        DELETE FROM heart360tk_reporting.indicator_metrics
        WHERE source_key = ANY (v_valid_leaf_nodes);

        -- 2b. Reporting tables. Org units no leaf node outside this purge uses hold
        -- only purged data: whole rows go.  Org units shared with another leaf node
        -- may also hold its values.
        SELECT
            COALESCE(ARRAY_AGG(id) FILTER (WHERE NOT shared), ARRAY[]::integer[]),
            COALESCE(ARRAY_AGG(id) FILTER (WHERE shared), ARRAY[]::integer[])
        INTO v_own_org_unit_ids, v_shared_org_unit_ids
        FROM (
            SELECT u.id, EXISTS (
                SELECT 1
                FROM heart360tk_reporting.import_facility_mapping o
                WHERE o.central_org_unit_id = u.id
                  AND o.leaf_node_key <> ALL(v_valid_leaf_nodes)
            ) AS shared
            FROM unnest(v_central_org_unit_ids) AS u(id)
        ) units;

        FOREACH v_table_name IN ARRAY v_report_tables
        LOOP
            EXECUTE format(
                'DELETE FROM heart360tk_reporting.%I WHERE org_unit_id = ANY ($1)',
                v_table_name
            ) USING v_own_org_unit_ids;
        END LOOP;
        -- Rows with no source_key (written before it existed) on those org units
        DELETE FROM heart360tk_reporting.indicator_metrics
        WHERE org_unit_id = ANY (v_own_org_unit_ids);

        -- Shared org units also hold other sources' values. When every purged source
        -- lists the indicators it sent (version 3), clear only its columns, as its
        -- re-import does; a source that sent only indicator_metrics leaves the
        -- reporting tables alone.
        IF cardinality(v_shared_org_unit_ids) > 0 AND NOT EXISTS (
            SELECT 1 FROM unnest(v_valid_leaf_nodes) AS k(source_key)
            WHERE NOT EXISTS (
                SELECT 1 FROM heart360tk_reporting.import_source_indicator i
                WHERE i.source_key = k.source_key
            )
        ) THEN
            FOR v_table_name, v_set_columns IN
                SELECT table_name, string_agg(DISTINCT format('%I = NULL', column_name), ', ')
                FROM heart360tk_reporting.import_source_indicator
                WHERE source_key = ANY (v_valid_leaf_nodes) AND table_name <> 'indicator_metrics'
                GROUP BY table_name
            LOOP
                EXECUTE format(
                    'UPDATE heart360tk_reporting.%I SET %s WHERE org_unit_id = ANY ($1)',
                    v_table_name, v_set_columns
                ) USING v_shared_org_unit_ids;
                -- Rows left with no value held only purged data: delete them, as above
                EXECUTE format(
                    'DELETE FROM heart360tk_reporting.%I t WHERE org_unit_id = ANY ($1)
                       AND jsonb_strip_nulls(to_jsonb(t) - ''ref_month'' - ''org_unit_id'') = ''{}''::jsonb',
                    v_table_name
                ) USING v_shared_org_unit_ids;
            END LOOP;

        -- Otherwise (version 1/2) reporting rows on shared org units cannot be told
        -- apart by leaf node. Usually there are none (data from external sources is
        -- in indicator_metrics); when there are, delete them and re-import the other
        -- leaf nodes on those org units to restore their values.
        ELSIF cardinality(v_shared_org_unit_ids) > 0 THEN
            FOREACH v_table_name IN ARRAY v_report_tables
            LOOP
                EXECUTE format(
                    'DELETE FROM heart360tk_reporting.%I WHERE org_unit_id = ANY ($1)',
                    v_table_name
                ) USING v_shared_org_unit_ids;
                GET DIAGNOSTICS v_deleted = ROW_COUNT;
                v_shared_rows_deleted := v_shared_rows_deleted + v_deleted;
            END LOOP;

            IF v_shared_rows_deleted > 0 THEN
                UPDATE heart360tk_reporting.import_source_control
                SET loaded_signature = NULL
                WHERE source_key IN (
                    SELECT leaf_node_key
                    FROM heart360tk_reporting.import_facility_mapping
                    WHERE central_org_unit_id = ANY (v_shared_org_unit_ids)
                      AND leaf_node_key <> ALL(v_valid_leaf_nodes)
                );
            END IF;
        END IF;

        -- 3. Bulk Hierarchy Deletion
        IF p_delete_hierarchy THEN
            WITH RECURSIVE selected_hierarchy AS (
                SELECT id, parent_id
                FROM heart360tk_schema.org_units
                WHERE id = ANY(v_central_org_unit_ids)
                
                UNION
                
                SELECT parent_ou.id, parent_ou.parent_id
                FROM heart360tk_schema.org_units parent_ou
                JOIN selected_hierarchy h ON parent_ou.id = h.parent_id
            ),
            other_hierarchy AS (
                SELECT ou.id, ou.parent_id
                FROM heart360tk_reporting.import_facility_mapping other_ifm
                JOIN heart360tk_schema.org_units ou ON ou.id = other_ifm.central_org_unit_id
                WHERE other_ifm.leaf_node_key <> ALL(v_valid_leaf_nodes)
                
                UNION
                
                SELECT parent_ou.id, parent_ou.parent_id
                FROM heart360tk_schema.org_units parent_ou
                JOIN other_hierarchy h ON parent_ou.id = h.parent_id
            )
            SELECT ARRAY_AGG(h.id)
            INTO v_hierarchy_org_unit_ids
            FROM selected_hierarchy h
            WHERE NOT EXISTS (SELECT 1 FROM other_hierarchy oh WHERE oh.id = h.id);

            -- Remove leaf mappings first
            DELETE FROM heart360tk_reporting.import_facility_mapping WHERE leaf_node_key = ANY(v_valid_leaf_nodes);

            -- Delete unshared hierarchy nodes bottom-up to safely resolve FK constraints
            IF v_hierarchy_org_unit_ids IS NOT NULL THEN
                FOR v_org_unit_id IN
                    SELECT ou.id
                    FROM heart360tk_schema.org_units ou
                    WHERE ou.id = ANY(v_hierarchy_org_unit_ids)
                    ORDER BY ou.level DESC, ou.id DESC
                LOOP
                    DELETE FROM heart360tk_schema.org_units WHERE id = v_org_unit_id;
                END LOOP;
            END IF;
        ELSE
            -- Data-only purge
            DELETE FROM heart360tk_reporting.import_facility_mapping WHERE leaf_node_key = ANY(v_valid_leaf_nodes);
        END IF;

        -- 4. Bulk update import_source_control
        UPDATE heart360tk_reporting.import_source_control
        SET data_status = 'no_data', last_purged_at = NOW(), loaded_signature = NULL
        WHERE source_key = ANY(v_valid_leaf_nodes);

        DELETE FROM heart360tk_reporting.import_source_indicator
        WHERE source_key = ANY(v_valid_leaf_nodes);

    EXCEPTION WHEN OTHERS THEN
        -- If the bulk transaction fails (e.g. FK error), rollback everything and mark all valid nodes as failed
        v_error_message := SQLERRM;
        SELECT ARRAY_AGG(k || ': ' || v_error_message) INTO v_valid_leaf_nodes FROM unnest(v_valid_leaf_nodes) k;
        v_failed_leaf_nodes := array_cat(v_failed_leaf_nodes, v_valid_leaf_nodes);
        v_valid_leaf_nodes := ARRAY[]::text[];
    END;

    -- 5. Return JSON summary matching the previous output style
    RETURN jsonb_build_object(
        'success', cardinality(v_failed_leaf_nodes) = 0,
        'message',
            CASE
                WHEN cardinality(v_failed_leaf_nodes) = 0 AND p_delete_hierarchy THEN
                    'Data and hierarchy deleted successfully for leaf node: ' || array_to_string(v_valid_leaf_nodes, ', ')
                WHEN cardinality(v_failed_leaf_nodes) = 0 THEN
                    'Data deleted successfully for leaf nodes: ' || array_to_string(v_valid_leaf_nodes, ', ')
                WHEN cardinality(v_valid_leaf_nodes) = 0 THEN
                    'Data deletion failed for leaf nodes: ' || array_to_string(v_failed_leaf_nodes, ', ')
                ELSE
                    'Data deletion completed. Successful: ' || array_to_string(v_valid_leaf_nodes, ', ') || '. Failed: ' || array_to_string(v_failed_leaf_nodes, ', ')
            END,
        'failed_count', cardinality(v_failed_leaf_nodes)
    );
END;
$$;

GRANT EXECUTE ON FUNCTION heart360tk_reporting.delete_leaf_node_data(
    text[],
    boolean,
    boolean
) TO heart360tk;

COMMIT;
