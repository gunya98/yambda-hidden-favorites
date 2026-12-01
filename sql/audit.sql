SELECT
    count(*) FILTER (WHERE played_ratio_pct = 0 AND event_type = 'listen') AS zero_ratio_listens,
    count(*) FILTER (WHERE is_qualified) AS qualified_listens,
    min(track_length_seconds) FILTER (WHERE event_type = 'listen') AS min_track_seconds,
    max(track_length_seconds) FILTER (WHERE event_type = 'listen') AS max_track_seconds
FROM events_clean;

SELECT count(*) AS ordering_violations
FROM (
    SELECT uid, timestamp,
        lag(uid) OVER (ORDER BY event_id) AS previous_uid,
        lag(timestamp) OVER (ORDER BY event_id) AS previous_timestamp
    FROM events_raw
)
WHERE uid < previous_uid OR (uid = previous_uid AND timestamp < previous_timestamp);

SELECT min(event_id) AS first_row, max(event_id) AS last_row, count(*) AS rows
FROM events_raw;
