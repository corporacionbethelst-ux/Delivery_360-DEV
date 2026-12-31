"""Offline review of operator declarations; never grants production approval."""
import argparse
from collections import Counter
from datetime import datetime
import json
import os
from pathlib import Path
import re
try:
    from scripts.report_io import read_report
except ModuleNotFoundError:
    from report_io import read_report

CATALOG = Path(__file__).resolve().parents[1] / 'frontend/src/data/production-acceptance.json'
STATUSES = ('not_run', 'passed', 'failed', 'blocked')
MAX_BYTES = 65536
REPORT_BASELINES = {1: {'verified': 22, 'total': 35}, 2: {'verified': 23, 'total': 35}}

def require(ok):
    if not ok:
        raise ValueError('Invalid acceptance metadata; private payload omitted')

def pairs(items):
    result = {}
    for key, value in items:
        require(key not in result)
        result[key] = value
    return result

def read_json(path):
    try:
        return read_report(path, limit=MAX_BYTES)[0]
    except OSError as exc:
        raise ValueError('Invalid acceptance file; private payload omitted') from exc

def catalog():
    data = read_json(CATALOG)
    require(type(data) is dict and type(data['schema']) is int and data['schema'] == 2)
    fronts, pending, cases = data['fronts'], data['pending'], data['cases']
    require(len(fronts) == 9 and len({f['id'] for f in fronts}) == len(fronts))
    require(all(type(f['verified']) is int and type(f['total']) is int and 0 <= f['verified'] <= f['total'] for f in fronts))
    require(sum(f['verified'] for f in fronts) == 23 and sum(f['total'] for f in fronts) == 35)
    require(len(pending) == 12 and len({p['id'] for p in pending}) == 12)
    require('capacity.business-load' not in {p['id'] for p in pending})
    counts = Counter(p['front'] for p in pending)
    require(set(counts) <= {f['id'] for f in fronts})
    require(all(counts[f['id']] == f['total'] - f['verified'] for f in fronts))
    require(all(p['owner'] and p['required_evidence'] for p in pending))
    require(len(cases) == 15 and len({c['id'] for c in cases}) == 15)
    require(Counter(c['criterion'] for c in cases) == dict.fromkeys(('operations.acceptance', 'frontend.devices', 'finance.acceptance'), 5))
    require(all((c['route'] in ('/manager', '/operator/shifts') or c['route'].startswith('/manager/')) and c['action'] and c['expected'] for c in cases))
    return data

def baseline():
    guide = catalog()
    verified = sum(f['verified'] for f in guide['fronts'])
    total = sum(f['total'] for f in guide['fronts'])
    return {'verified': verified, 'total': total, 'percent': round(verified / total * 100)}

def revision(value):
    require(isinstance(value, str) and re.fullmatch('[a-f0-9]{40}', value) is not None)

def timestamp(value):
    require(isinstance(value, str) and re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z', value) is not None)
    datetime.strptime(value, '%Y-%m-%dT%H:%M:%S.%fZ')

# ECMAScript String.trim whitespace; shared round identity with the browser.
ECMA_TRIM = re.compile(r"^[\u0009-\u000d\u0020\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\ufeff]+|[\u0009-\u000d\u0020\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\ufeff]+$")

def trim_text(value):
    return ECMA_TRIM.sub("", value)

def bounded(value, limit, nonempty=True):
    return isinstance(value, str) and len(value) <= limit and len(value.encode('utf-16-le', errors='surrogatepass')) // 2 <= limit and (not nonempty or bool(trim_text(value))) and re.search(r'[\x00-\x08\x0b-\x1f\x7f]', value) is None

def review(data, expected_revision):
    guide = catalog()
    revision(expected_revision)
    require(type(data) is dict and set(data) == {'schema', 'format', 'catalog_schema', 'evidence_kind', 'acceptance_verified', 'changes_readiness', 'context', 'exported_at', 'results', 'counts', 'ready_for_review', 'baseline'})
    require(type(data['schema']) is int and data['schema'] == 1 and type(data['catalog_schema']) is int and data['catalog_schema'] in REPORT_BASELINES)
    require(data['format'] == 'delivery360.local-acceptance' and data['evidence_kind'] == 'operator_declaration')
    require(data['acceptance_verified'] is False and data['changes_readiness'] is False)
    c = data['context']
    require(type(c) is dict and set(c) == {'revision', 'device', 'browser', 'operator_id', 'operator_role', 'started_at'})
    revision(c['revision']); require(c['revision'] == expected_revision)
    require(bounded(c['device'], 120) and bounded(c['browser'], 120))
    require(isinstance(c['operator_id'], str) and re.fullmatch(r'[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}', c['operator_id']) is not None)
    require(c['operator_role'] in ('GERENTE', 'SUPERADMIN'))
    timestamp(c['started_at']); timestamp(data['exported_at']); require(c['started_at'] <= data['exported_at'])
    rows = data['results']
    require(type(rows) is list and len(rows) == len(guide['cases']))
    require(all(type(r) is dict and set(r) == {'id', 'status', 'note'} and isinstance(r['id'], str) and isinstance(r['status'], str) for r in rows))
    require({r['id'] for r in rows} == {c['id'] for c in guide['cases']})
    require(all(r['status'] in STATUSES and bounded(r['note'], 500, r['status'] in ('failed', 'blocked')) for r in rows))
    counts = {s: sum(r['status'] == s for r in rows) for s in STATUSES}
    require(type(data['counts']) is dict and set(data['counts']) == set(STATUSES) and all(type(data['counts'][s]) is int and data['counts'][s] == counts[s] for s in STATUSES))
    require(type(data['ready_for_review']) is bool and data['ready_for_review'] == (counts['passed'] == len(rows)))
    require(type(data['baseline']) is dict and set(data['baseline']) == {'verified', 'total'} and all(type(data['baseline'][k]) is int for k in ('verified', 'total')) and data['baseline'] == REPORT_BASELINES[data['catalog_schema']])
    return {
        'schema': 1, 'declared_revision': c['revision'], 'evidence_kind': 'operator_declaration',
        'authenticity_verified': False, 'acceptance_verified': False, 'changes_readiness': False,
        'ready_for_review': counts['passed'] == len(rows), 'counts': counts,
        'baseline': baseline(), 'declared_baseline': dict(data['baseline']), 'catalog_schema': data['catalog_schema'],
        'pending': guide['pending'],
    }

def write_new(path, text):
    raw = text.encode('utf-8')
    require(len(raw) <= 2 * 1024 * 1024)
    # Private from the first byte, independent of the process umask.
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, 'wb') as target:
        target.write(raw)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report', type=Path)
    parser.add_argument('--expected-revision', required=True)
    parser.add_argument('--output-dir', required=True, type=Path)
    args = parser.parse_args()
    try:
        result = review(read_json(args.report), args.expected_revision)
        # New private directory only; repeated review cannot overwrite old evidence.
        args.output_dir.mkdir(mode=0o700, parents=False, exist_ok=False)
        write_new(args.output_dir / 'review.json', json.dumps(result, ensure_ascii=False, indent=2) + '\n')
        lines = ['# Revisión local de estructura', '', 'Declaración del probador; autenticidad y aceptación NO verificadas.',
                 f"No modifica el avance: {result['baseline']['verified']}/{result['baseline']['total']} ({result['baseline']['percent']}%). Requiere revisión del responsable.",
                 f"Revisión declarada: {result['declared_revision']}", '',
                 f"Conformes declarados: {result['counts']['passed']}/15. Listo para revisión: {result['ready_for_review']}.", '',
                 '| Criterio pendiente | Responsable | Evidencia requerida |', '| --- | --- | --- |']
        lines.extend(f"| {p['title']} | {p['owner']} | {p['required_evidence']} |" for p in result['pending'])
        write_new(args.output_dir / 'review.md', '\n'.join(lines) + '\n')
    except (OSError, ValueError, KeyError, TypeError, OverflowError):
        raise SystemExit('Review rejected; private payload omitted. Use a valid report, expected revision and new output directory.') from None
    print('Declaration structure reviewed; production acceptance remains unverified.')

if __name__ == '__main__':
    main()
