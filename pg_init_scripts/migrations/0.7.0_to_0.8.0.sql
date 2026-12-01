BEGIN;

SET ROLE heart360tk;
SET search_path TO heart360tk_schema;

-- Import version 3: dynamic indicators.
CREATE TABLE IF NOT EXISTS heart360tk_reporting.indicator_metrics (
    org_unit_id INTEGER NOT NULL,
    indicator_key TEXT NOT NULL,
    ref_month DATE NOT NULL,
    value NUMERIC
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_indicator_metrics_key_month_org
    ON heart360tk_reporting.indicator_metrics (indicator_key, ref_month, org_unit_id);

-- Content hash + applied mapping of each loaded version 3 zip, so the importer
-- can skip reimporting when neither changed.
ALTER TABLE heart360tk_reporting.import_source_control
    ADD COLUMN IF NOT EXISTS loaded_signature TEXT;

COMMIT;
