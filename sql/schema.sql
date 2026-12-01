CREATE TABLE events_clean(event_id BIGINT, source_file VARCHAR, uid UINTEGER, "timestamp" UINTEGER, item_id UINTEGER, is_organic UTINYINT, played_ratio_pct USMALLINT, track_length_seconds UINTEGER, event_type VARCHAR, t_seconds BIGINT, is_qualified BOOLEAN);
CREATE TABLE events_quarantine(event_id BIGINT, source_file VARCHAR, uid UINTEGER, "timestamp" UINTEGER, item_id UINTEGER, is_organic UTINYINT, played_ratio_pct USMALLINT, track_length_seconds UINTEGER, event_type VARCHAR);
CREATE TABLE events_raw(event_id BIGINT, source_file VARCHAR, uid UINTEGER, "timestamp" UINTEGER, item_id UINTEGER, is_organic UTINYINT, played_ratio_pct USMALLINT, track_length_seconds UINTEGER, event_type VARCHAR);
CREATE TABLE items(item_id UINTEGER, PRIMARY KEY(item_id));
CREATE TABLE run_manifest(run_id VARCHAR PRIMARY KEY, dataset_revision VARCHAR, source_sha256 VARCHAR, source_path VARCHAR, source_rows BIGINT, loaded_at_utc VARCHAR);
CREATE TABLE users(uid UINTEGER, PRIMARY KEY(uid));