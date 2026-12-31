"""Consolidate bounded operator declarations without authenticating or approving them."""
import argparse
from collections import Counter
import json
from pathlib import Path
try:
    from scripts.local_acceptance import baseline, catalog, read_json, require, review, trim_text, write_new
except ModuleNotFoundError:
    from local_acceptance import baseline, catalog, read_json, require, review, trim_text, write_new

MAX_REPORTS = 20
STATES = ('not_run', 'passed', 'failed', 'blocked')

def matrix(reports, expected_revision):
    require(type(reports) is list and 1 <= len(reports) <= MAX_REPORTS)
    guide = catalog(); identities = set(); origins = []
    for index, data in enumerate(reports, 1):
        review(data, expected_revision)
        c = data['context']
        identity = (c['operator_id'].lower(), c['operator_role'], c['revision'], trim_text(c['device']), trim_text(c['browser']), c['started_at'])
        require(identity not in identities); identities.add(identity)
        origins.append({'source_index': index, 'context': dict(c), 'exported_at': data['exported_at']})
    cases = []
    for case in guide['cases']:
        counts = dict.fromkeys(STATES, 0)
        for data in reports:
            row = next(r for r in data['results'] if r['id'] == case['id'])
            counts[row['status']] += 1
        state = ('failed' if counts['failed'] else 'blocked' if counts['blocked'] else
                 'not_run' if counts['not_run'] == len(reports) else 'partial' if counts['not_run'] else 'declared_conformant')
        cases.append({'id': case['id'], 'criterion': case['criterion'], 'title': case['title'], 'counts': counts,
                      'state': state, 'conflicting_declarations': bool(counts['passed'] and (counts['failed'] or counts['blocked']))})
    criteria = []
    for pending in guide['pending']:
        selected = [c for c in cases if c['criterion'] == pending['id']]
        if not selected: continue
        criteria.append({**pending, 'case_count': len(selected),
                         'states': dict(Counter(c['state'] for c in selected)),
                         'ready_for_responsible_review': all(c['state'] == 'declared_conformant' for c in selected)})
    return {'schema': 1, 'format': 'delivery360.acceptance-matrix', 'declared_revision': expected_revision,
            'evidence_kind': 'operator_declarations', 'authenticity_verified': False,
            'acceptance_verified': False, 'changes_readiness': False,
            'baseline': baseline(),
            'report_count': len(reports), 'declared_operator_count': len({x['context']['operator_id'].lower() for x in origins}),
            'origins': origins, 'criteria': criteria, 'cases': cases,
            'pending': guide['pending']}

def write_matrix(data, directory):
    directory.mkdir(mode=0o700, parents=False, exist_ok=False)
    write_new(directory / 'matrix.json', json.dumps(data, ensure_ascii=True, indent=2) + '\n')
    labels = {'failed': 'Fallo declarado', 'blocked': 'Bloqueo declarado', 'not_run': 'Sin ejecutar',
              'partial': 'Cobertura declarada parcial', 'declared_conformant': 'Conforme declarado en todos los informes'}
    lines = ['# Matriz de declaraciones de aceptación', '',
             f"Autenticidad y aceptación NO verificadas. Avance conservado: {data['baseline']['verified']}/{data['baseline']['total']} ({data['baseline']['percent']}%).",
             f"Revisión declarada: {data['declared_revision']}",
             f"Informes: {data['report_count']}. Cuentas declaradas: {data['declared_operator_count']}.",
             'Los índices de origen siguen el orden de los argumentos; las notas privadas se omiten.', '',
             '| Caso | Estado conjunto | Declaraciones contradictorias |', '| --- | --- | --- |']
    lines.extend(f"| {c['title']} | {labels[c['state']]} | {'Sí' if c['conflicting_declarations'] else 'No'} |" for c in data['cases'])
    lines.extend(['', '## Criterios a revisar', '', '| Criterio | Responsable | Cinco casos conformes en todos los informes |', '| --- | --- | --- |'])
    lines.extend(f"| {c['title']} | {c['owner']} | {'Sí, pendiente de revisión' if c['ready_for_responsible_review'] else 'Pendiente'} |" for c in data['criteria'])
    write_new(directory / 'matrix.md', '\n'.join(lines) + '\n')

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reports', nargs='+', type=Path)
    parser.add_argument('--expected-revision', required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    args = parser.parse_args()
    try:
        require(len(args.reports) <= MAX_REPORTS)
        result = matrix([read_json(p) for p in args.reports], args.expected_revision)
        write_matrix(result, args.output_dir)
    except (OSError, ValueError, KeyError, TypeError, OverflowError):
        raise SystemExit('Matrix rejected; private payload omitted. Check declarations, unique rounds, revision and a new output directory.') from None
    print('Declaration matrix prepared; production acceptance remains unverified.')

if __name__ == '__main__': main()
