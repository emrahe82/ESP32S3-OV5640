import csv, hashlib, json, statistics
from pathlib import Path
root = Path(__file__).resolve().parent
digest, name = (root/'SHA256SUMS').read_text().split()
assert hashlib.sha256((root/name).read_bytes()).hexdigest() == digest
reports = sorted((root/'results').glob('*/report.json'))
assert reports
for path in reports:
    r = json.loads(path.read_text())
    if r['frames']:
        with (path.parent/'frames.csv').open() as f:
            rows = list(csv.DictReader(f))
        assert len(rows) == r['frames'], path
    print(path.parent.name, r['frames'], r.get('error',r.get('terminal')))
    if r['profile'] == 'h1920':
        assert len(rows) == 150 and r['shutdown_confirmed']
        assert not any(r[k] for k in ('crc_errors','decode_errors','missing_seq'))
        gaps = [float(x['device_gap_ms']) for x in rows[1:]]
        assert round(statistics.median(gaps),3) == 33.279
assert any('h1920' in str(p) for p in reports)
print('OK',len(reports))
