"""Cross-language declarations remain separate from actual business acceptance."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from scripts import local_acceptance as acceptance

ROOT = Path(__file__).resolve().parents[2]
SHA = 'a' * 40
def fixture():
    return dict(schema=1, format='delivery360.local-acceptance', catalog_schema=1,
        evidence_kind='operator_declaration', acceptance_verified=False, changes_readiness=False,
        context=dict(revision=SHA, device='Android', browser='Chrome', operator_id='11111111-1111-4111-8111-111111111111', operator_role='GERENTE', started_at='2026-12-23T00:00:00.000Z'),
        exported_at='2026-12-23T00:01:00.000Z', results=[dict(id=c['id'], status='not_run', note='') for c in acceptance.catalog()['cases']],
        counts=dict(not_run=15, passed=0, failed=0, blocked=0), ready_for_review=False, baseline=dict(verified=22, total=35))

class LocalAcceptanceTests(unittest.TestCase):
    def test_catalog_deficits_match_baseline(self):
        guide = acceptance.catalog()
        self.assertEqual(len(guide['pending']), 12)
        for p in guide['pending']:
            self.assertTrue(p['owner'] and p['required_evidence'])

    def test_partial_report_is_not_certified(self):
        result = acceptance.review(fixture(), SHA)
        self.assertFalse(result['ready_for_review'])
        self.assertFalse(result['acceptance_verified'])
        self.assertFalse(result['authenticity_verified'])
        self.assertFalse(result['changes_readiness'])

    def test_historical_and_current_baselines_are_validated_without_raising_approval(self):
        old = fixture()
        before = json.dumps(old, sort_keys=True)
        result = acceptance.review(old, SHA)
        self.assertEqual(result['declared_baseline'], dict(verified=22, total=35))
        self.assertEqual(json.dumps(old, sort_keys=True), before)
        current = {**old, 'catalog_schema': 2, 'baseline': dict(verified=23, total=35)}
        self.assertEqual(acceptance.review(current, SHA)['declared_baseline'], current['baseline'])
        for data in [{**old, 'baseline': current['baseline']}, {**current, 'baseline': old['baseline']}, {**current, 'catalog_schema': 3}]:
            with self.subTest(data=data), self.assertRaises(ValueError): acceptance.review(data, SHA)

    def test_guided_routes_exist_in_the_application(self):
        for case in acceptance.catalog()['cases']:
            self.assertTrue((ROOT / 'frontend/src/app/(dashboard)' / case['route'].lstrip('/') / 'page.tsx').is_file(), case['id'])

    def test_every_case_passed_still_needs_responsible_review(self):
        data = fixture()
        for r in data['results']: r['status'] = 'passed'
        data.update(counts=dict(not_run=0, passed=15, failed=0, blocked=0), ready_for_review=True)
        result = acceptance.review(data, SHA)
        self.assertTrue(result['ready_for_review']); self.assertFalse(result['acceptance_verified'])
        self.assertEqual(result['baseline'], dict(verified=23, total=35, percent=66))

    def test_external_revision_is_required(self):
        for revision in ('b' * 40, 'short', SHA + '\n', None):
            with self.subTest(revision=revision), self.assertRaises(ValueError): acceptance.review(fixture(), revision)

    def test_context_fields_are_validated(self):
        for key, value in [('device', ''), ('device', 'x' * 121), ('browser', '\x00private'), ('operator_id', 'not-uuid'), ('operator_role', 'AUDITOR'), ('started_at', '2026-02-31T00:00:00.000Z'), ('started_at', '2026-12-23'), ('revision', 'A' * 40)]:
            data = fixture(); data['context'][key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ValueError): acceptance.review(data, SHA)

    def test_forged_approval_and_counts_are_rejected(self):
        for key, value in [('acceptance_verified', True), ('changes_readiness', True), ('evidence_kind', 'certified'), ('counts', dict(not_run=0, passed=15, failed=0, blocked=0)), ('ready_for_review', True), ('baseline', dict(verified=35, total=35)), ('schema', True), ('catalog_schema', True)]:
            data = fixture(); data[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError): acceptance.review(data, SHA)

    def test_rows_cannot_be_added_omitted_duplicated_or_renamed(self):
        for mode in ('extra', 'missing', 'duplicate', 'unknown', 'status', 'long', 'control', 'failed-empty', 'blocked-empty'):
            data = fixture(); rows = data['results']
            if mode == 'extra': rows.append(copy.deepcopy(rows[0]))
            if mode == 'missing': rows.pop()
            if mode == 'duplicate': rows[1]['id'] = rows[0]['id']
            if mode == 'unknown': rows[0]['id'] = 'unknown'
            if mode == 'status': rows[0]['status'] = 'approved'
            if mode == 'long': rows[0]['note'] = 'x' * 501
            if mode == 'control': rows[0]['note'] = '\x00'
            if mode.endswith('-empty'): rows[0]['status'] = mode.split('-')[0]
            with self.subTest(mode=mode), self.assertRaises(ValueError): acceptance.review(data, SHA)

    def test_failed_and_blocked_notes_are_accepted_without_becoming_passes(self):
        for status in ('failed', 'blocked'):
            data = fixture(); data['results'][0].update(status=status, note='Revisar acción'); data['counts'].update(not_run=14); data['counts'][status] = 1
            result = acceptance.review(data, SHA); self.assertFalse(result['ready_for_review']); self.assertEqual(result['counts'][status], 1)

    def test_unknown_fields_and_reversed_dates_are_rejected(self):
        for scope in ('root', 'context', 'result', 'date', 'bool-count', 'bool-baseline'):
            data = fixture()
            if scope == 'root': data['extra'] = 'private'
            if scope == 'context': data['context']['token'] = 'private'
            if scope == 'result': data['results'][0]['extra'] = 'private'
            if scope == 'date': data['exported_at'] = '2026-12-22T00:00:00.000Z'
            if scope == 'bool-count': data['counts']['passed'] = False
            if scope == 'bool-baseline': data['baseline']['verified'] = True
            with self.subTest(scope=scope), self.assertRaises(ValueError): acceptance.review(data, SHA)

    def test_parser_rejects_duplicates_nonfinite_large_and_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'private.json'
            for text in ('{"a":1,"a":2}', '{"a":NaN}', 'x' * 65537):
                p.write_text(text)
                with self.assertRaises(ValueError): acceptance.read_json(p)
            link = Path(tmp) / 'link'; link.symlink_to(p)
            with self.assertRaises(ValueError): acceptance.read_json(link)

    def test_cli_preserves_report_and_outputs_private_readonly_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); source = root / 'report.json'; source.write_text(json.dumps(fixture())); before = source.read_bytes(); target = root / 'review'
            command = [sys.executable, str(ROOT / 'scripts/local_acceptance.py'), str(source), '--expected-revision', SHA, '--output-dir', str(target)]
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr); self.assertEqual(source.read_bytes(), before)
            self.assertEqual((target / 'review.json').stat().st_mode & 0o777, 0o600)
            self.assertEqual(target.stat().st_mode & 0o777, 0o700)
            self.assertFalse(json.loads((target / 'review.json').read_text())['acceptance_verified'])
            old = (target / 'review.json').read_bytes(); again = subprocess.run(command, capture_output=True, text=True)
            self.assertNotEqual(again.returncode, 0); self.assertEqual((target / 'review.json').read_bytes(), old)

    def test_cli_does_not_echo_private_payload(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); source = root / 'bad.json'; source.write_text('private-token-212')
            result = subprocess.run([sys.executable, str(ROOT / 'scripts/local_acceptance.py'), str(source), '--expected-revision', SHA, '--output-dir', str(root / 'output')], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0); self.assertNotIn('private-token-212', result.stdout + result.stderr); self.assertFalse((root / 'output').exists())

if __name__ == '__main__': unittest.main()
