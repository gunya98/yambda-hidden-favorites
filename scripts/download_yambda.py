import hashlib
import json
import subprocess
from pathlib import Path

root = Path(__file__).resolve().parents[1]
destination = root / 'data/raw'
destination.mkdir(parents=True, exist_ok=True)
manifest_path = root / 'data/manifest.json'
base = 'https://huggingface.co'

def get_json(url):
    result = subprocess.run(['curl', '-sSL', '--fail', '--retry', '2', '--max-time', '60', url], check=True, capture_output=True)
    return json.loads(result.stdout)

if manifest_path.exists():
    manifest = json.loads(manifest_path.read_text())
else:
    revision = get_json(base + '/api/datasets/yandex/yambda/revision/main')['sha']
    files = get_json(base + f'/api/datasets/yandex/yambda/tree/{revision}/flat/50m')
    entry = next(entry for entry in files if entry['path'] == 'flat/50m/multi_event.parquet')
    manifest = {'dataset': 'yandex/yambda', 'revision': revision, 'path': entry['path'], 'bytes': entry['size'], 'expected_sha256': entry['lfs']['oid'], 'complete': False}
    manifest_path.write_text(json.dumps(manifest, indent=2))
target = destination / 'multi_event.parquet'
if not target.exists():
    partial = target.with_suffix('.partial')
    url = base + '/datasets/yandex/yambda/resolve/' + manifest['revision'] + '/' + manifest['path']
    subprocess.run(['curl', '-L', '--fail', '--retry', '2', '--max-time', '600', '-o', str(partial), url], check=True)
    if partial.stat().st_size != manifest['bytes']:
        raise ValueError('Downloaded size does not match manifest')
    partial.rename(target)
digest = hashlib.file_digest(target.open('rb'), 'sha256').hexdigest()
if digest != manifest['expected_sha256']:
    raise ValueError('SHA256 mismatch')
manifest.update(sha256=digest, complete=True)
manifest_path.write_text(json.dumps(manifest, indent=2))
print('Verified', manifest['revision'], digest, flush=True)
