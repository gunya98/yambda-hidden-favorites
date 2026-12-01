import json
from pathlib import Path

import duckdb

root = Path(__file__).resolve().parents[1]
connection = duckdb.connect(str(root / 'data/yambda.duckdb'), read_only=True)
connection.execute("SET memory_limit='2GB'")
connection.execute('SET threads=2')
connection.execute('SET temp_directory=?', [str(root / 'data/tmp')])
results = []
for query in (root / 'sql/audit.sql').read_text().split(';'):
    if query.strip():
        cursor = connection.execute(query)
        columns = [field[0] for field in cursor.description]
        results.append([dict(zip(columns, row)) for row in cursor.fetchall()])
(root / 'reports/audit.json').write_text(json.dumps(results, indent=2))
connection.close()
print(json.dumps(results, indent=2))
