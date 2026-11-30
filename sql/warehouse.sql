CREATE TABLE IF NOT EXISTS raw_stage (
    batch_id VARCHAR(80), line_no INTEGER, payload VARCHAR(16000),
    PRIMARY KEY (batch_id, line_no)
);
CREATE TABLE IF NOT EXISTS sale_history (
    batch_id VARCHAR(80), version_no INTEGER, sale_key VARCHAR(80),
    store_id VARCHAR(16), sale_date VARCHAR(10), sku VARCHAR(32),
    movement VARCHAR(8), units INTEGER, net_pence BIGINT,
    channel VARCHAR(16), operation VARCHAR(8),
    PRIMARY KEY (version_no, sale_key)
);
CREATE TABLE IF NOT EXISTS batch_audit (
    batch_id VARCHAR(80) PRIMARY KEY, version_no INTEGER, mode VARCHAR(8),
    source_sha256 VARCHAR(64), mapping_sha256 VARCHAR(64), source_rows INTEGER,
    accepted_rows INTEGER, reject_detail VARCHAR(16777216), outcome VARCHAR(16), recorded_at VARCHAR(40)
);
CREATE TABLE IF NOT EXISTS control_event (
    event_no INTEGER PRIMARY KEY, active_version INTEGER, action VARCHAR(16),
    actor VARCHAR(100), report_sha256 VARCHAR(64), recorded_at VARCHAR(40)
);
CREATE VIEW IF NOT EXISTS serving_sales AS
WITH ranked AS (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY sale_key ORDER BY version_no DESC) AS row_rank
    FROM sale_history
    WHERE version_no <= COALESCE((SELECT active_version FROM control_event
        WHERE event_no = (SELECT MAX(event_no) FROM control_event)), 0)
)
SELECT sale_key, store_id, sale_date, sku, movement, units, net_pence, channel
FROM ranked WHERE row_rank = 1 AND operation = 'UPSERT';
