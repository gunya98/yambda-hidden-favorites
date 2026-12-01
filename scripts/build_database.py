import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import pyarrow.parquet as parquet

root = Path(__file__).resolve().parents[1]
source = root / 'data/raw/multi_event.parquet'
manifest = json.loads((root / 'data/manifest.json').read_text())
if not manifest['complete']:
    raise ValueError('Download is incomplete')
with source.open('rb') as stream:
    if hashlib.file_digest(stream, 'sha256').hexdigest() != manifest['sha256']:
        raise ValueError('Source digest mismatch')
database = root / 'data/yambda.duckdb'
if database.exists():
    raise FileExistsError('Database already exists; preserve it or choose a new output')
reports = root / 'reports'
reports.mkdir(exist_ok=True)
metadata = parquet.ParquetFile(source)
schema = {field.name: str(field.type) for field in metadata.schema_arrow}
expected = {'uid', 'item_id', 'timestamp', 'is_organic', 'event_type', 'played_ratio_pct', 'track_length_seconds'}
if set(schema) != expected:
    raise ValueError(f'Unexpected schema: {schema}')
connection = duckdb.connect(str(database))
connection.execute("SET memory_limit='2GB'")
connection.execute('SET threads=2')
connection.execute('SET temp_directory=?', [str(root / 'data/tmp')])
run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
quality = {'run_id': run_id, 'revision': manifest['revision'], 'schema_arrow': schema, 'parquet_rows': metadata.metadata.num_rows, 'row_groups': metadata.num_row_groups, 'duckdb_version': duckdb.__version__}

def records(query):
    result = connection.execute(query)
    columns = [field[0] for field in result.description]
    return [dict(zip(columns, row)) for row in result.fetchall()]

print('Loading raw events', flush=True)
connection.execute("CREATE TABLE events_raw AS SELECT file_row_number::BIGINT AS event_id, 'flat/50m/multi_event.parquet' AS source_file, * EXCLUDE(file_row_number) FROM read_parquet(?, file_row_number=true)", [str(source)])
condition = """uid IS NULL OR item_id IS NULL OR timestamp IS NULL
 OR is_organic IS NULL OR is_organic NOT IN (0,1)
 OR event_type IS NULL OR event_type NOT IN ('listen','like','unlike','dislike','undislike')
 OR (event_type='listen' AND (played_ratio_pct IS NULL OR track_length_seconds IS NULL OR track_length_seconds=0))
 OR (event_type!='listen' AND (played_ratio_pct IS NOT NULL OR track_length_seconds IS NOT NULL))"""
connection.execute(f'CREATE TABLE events_quarantine AS SELECT * FROM events_raw WHERE {condition}')
connection.execute(f"CREATE TABLE events_clean AS SELECT *, timestamp::BIGINT AS t_seconds, (event_type='listen' AND played_ratio_pct>50) AS is_qualified FROM events_raw WHERE NOT ({condition})")
connection.execute('CREATE TABLE users AS SELECT DISTINCT uid FROM events_clean')
connection.execute('ALTER TABLE users ADD PRIMARY KEY(uid)')
connection.execute('CREATE TABLE items AS SELECT DISTINCT item_id FROM events_clean')
connection.execute('ALTER TABLE items ADD PRIMARY KEY(item_id)')
quality['counts'] = records('SELECT (SELECT count(*) FROM events_raw) AS raw, (SELECT count(*) FROM events_clean) AS clean, (SELECT count(*) FROM events_quarantine) AS quarantine, (SELECT count(*) FROM users) AS users, (SELECT count(*) FROM items) AS items')[0]
quality['events'] = records('SELECT event_type, count(*) AS rows, min(timestamp) AS min_timestamp, max(timestamp) AS max_timestamp FROM events_raw GROUP BY event_type ORDER BY event_type')
quality['ranges'] = records("SELECT min(timestamp) AS min_timestamp, max(timestamp) AS max_timestamp, count(*) FILTER(WHERE timestamp%5!=0) AS not_multiple_of_five, min(played_ratio_pct) AS min_ratio, max(played_ratio_pct) AS max_ratio, count(*) FILTER(WHERE played_ratio_pct>100) AS ratio_above_100, count(*) FILTER(WHERE event_type='listen' AND played_ratio_pct=50) AS ratio_exactly_50, count(*) FILTER(WHERE track_length_seconds=0) AS zero_duration FROM events_raw")[0]
quality['nulls'] = records('SELECT ' + ', '.join(f'count(*) FILTER(WHERE {column} IS NULL) AS {column}' for column in sorted(expected)) + ' FROM events_raw')[0]
quality['organic'] = records('SELECT is_organic, event_type, count(*) AS rows FROM events_raw GROUP BY ALL ORDER BY event_type,is_organic')
quality['quarantine_reasons'] = records("SELECT count(*) FILTER(WHERE uid IS NULL OR item_id IS NULL OR timestamp IS NULL OR is_organic IS NULL OR event_type IS NULL) AS missing_required, count(*) FILTER(WHERE is_organic NOT IN (0,1)) AS invalid_organic, count(*) FILTER(WHERE event_type NOT IN ('listen','like','unlike','dislike','undislike')) AS invalid_event_type, count(*) FILTER(WHERE event_type='listen' AND (played_ratio_pct IS NULL OR track_length_seconds IS NULL OR track_length_seconds=0)) AS invalid_listen_parameters, count(*) FILTER(WHERE event_type!='listen' AND (played_ratio_pct IS NOT NULL OR track_length_seconds IS NOT NULL)) AS reaction_with_listen_parameters FROM events_raw")[0]
print('Checking duplicates and reaction ties', flush=True)
quality['duplicates'] = records('SELECT count(*) AS duplicate_groups, coalesce(sum(multiplicity-1),0)::BIGINT AS extra_rows FROM (SELECT count(*) AS multiplicity FROM events_raw GROUP BY uid,item_id,timestamp,is_organic,event_type,played_ratio_pct,track_length_seconds HAVING count(*)>1)')[0]
quality['ambiguous_reactions'] = records("SELECT count(*) AS pair_time_groups FROM (SELECT uid,item_id,timestamp FROM events_clean WHERE event_type!='listen' GROUP BY ALL HAVING (bool_or(event_type='like') AND bool_or(event_type='unlike')) OR (bool_or(event_type='dislike') AND bool_or(event_type='undislike')))")[0]
quality['daily'] = records('SELECT floor((t_seconds-(SELECT min(t_seconds) FROM events_clean))/86400)::INTEGER AS day_index, count(*) AS rows, count(DISTINCT uid) AS users FROM events_clean GROUP BY day_index ORDER BY day_index')
quality['referential_integrity'] = records('SELECT count(*) AS orphan_events FROM events_clean e LEFT JOIN users u USING(uid) LEFT JOIN items i USING(item_id) WHERE u.uid IS NULL OR i.item_id IS NULL')[0]
connection.execute('CREATE TABLE run_manifest(run_id VARCHAR PRIMARY KEY, dataset_revision VARCHAR, source_sha256 VARCHAR, source_path VARCHAR, source_rows BIGINT, loaded_at_utc VARCHAR)')
connection.execute('INSERT INTO run_manifest VALUES (?,?,?,?,?,?)', [run_id,manifest['revision'],manifest['sha256'],manifest['path'],quality['counts']['raw'],datetime.now(timezone.utc).isoformat()])
assert quality['counts']['raw'] == quality['parquet_rows']
assert quality['counts']['raw'] == quality['counts']['clean'] + quality['counts']['quarantine']
assert quality['referential_integrity']['orphan_events'] == 0
(reports / 'data_quality.json').write_text(json.dumps(quality, indent=2, ensure_ascii=False))
ddl = records("SELECT sql FROM duckdb_tables() WHERE NOT internal ORDER BY table_name")
(root / 'sql').mkdir(exist_ok=True)
(root / 'sql/schema.sql').write_text('\n'.join(row['sql'] for row in ddl))
connection.execute('CHECKPOINT')
connection.close()
print(json.dumps({key: value for key, value in quality.items() if key != 'daily'}, ensure_ascii=False, indent=2), flush=True)
