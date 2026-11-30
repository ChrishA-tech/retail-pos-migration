CREATE TABLE IF NOT EXISTS price_raw_stage (
    batch_id VARCHAR(12), observation_id INTEGER, payload VARCHAR(16000),
    PRIMARY KEY (batch_id, observation_id)
);
CREATE TABLE IF NOT EXISTS price_history (
    version_no INTEGER, observation_id INTEGER, location_id INTEGER,
    observed_on VARCHAR(10), item_key VARCHAR(120), price_pence INTEGER,
    price_basis VARCHAR(24), duplicate_of INTEGER,
    PRIMARY KEY (version_no, observation_id)
);
CREATE TABLE IF NOT EXISTS price_batch_audit (
    version_no INTEGER PRIMARY KEY, batch_id VARCHAR(12), capture_sha256 VARCHAR(64),
    low_id INTEGER, high_id INTEGER, row_count INTEGER, recorded_at VARCHAR(40)
);
CREATE TABLE IF NOT EXISTS price_release (
    event_no INTEGER PRIMARY KEY, active_version INTEGER, action VARCHAR(20),
    actor VARCHAR(100), report_sha256 VARCHAR(64), recorded_at VARCHAR(40)
);
CREATE VIEW IF NOT EXISTS serving_prices AS
SELECT observation_id, location_id, observed_on, item_key, price_pence, price_basis, duplicate_of
FROM price_history WHERE version_no <= COALESCE(
    (SELECT active_version FROM price_release WHERE event_no = (SELECT MAX(event_no) FROM price_release)), 0
);
