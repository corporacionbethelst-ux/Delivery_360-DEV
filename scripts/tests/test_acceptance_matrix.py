import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from scripts import acceptance_matrix as tool
from scripts.local_acceptance import catalog

ROOT = Path(__file__).resolve().parents[2]
SHA = 'a' * 40
def report(actor='11111111-1111-4111-8111-111111111111', state='not_run'):
    return dict(schema=1, format='delivery360.local-acceptance', catalog_schema=1,
        evidence_kind='operator_declaration', acceptance_verified=False, changes_readiness=False,
        context=dict(revision=SHA, device='Linux', browser='Chrome', operator_id=actor, operator_role='SUPERADMIN', started_at='2026-12-23T00:00:00.000Z'),
        exported_at='2026-12-23T00:01:00.000Z', results=[dict(id=c['id'], status=state, note='Observación privada' if state in ('failed','blocked') else '') for c in catalog()['cases']],
        counts={s: 15 if s == state else 0 for s in tool.STATES}, ready_for_review=state=='passed', baseline=dict(verified=22,total=35))
OTHER='22222222-2222-4222-8222-222222222222'

class AcceptanceMatrixTests(unittest.TestCase):
    def test_incomplete_declarations_keep_all_pending(self):
        result=tool.matrix([report()],SHA)
        self.assertEqual(len(result['cases']),15);self.assertEqual(len(result['criteria']),3);self.assertEqual(len(result['pending']),13)
        self.assertTrue(all(c['state']=='not_run' for c in result['cases']))
        self.assertTrue(all(not c['ready_for_responsible_review'] for c in result['criteria']))

    def test_all_passed_never_certifies_acceptance(self):
        result=tool.matrix([report(state='passed'),report(OTHER,'passed')],SHA)
        self.assertTrue(all(c['ready_for_responsible_review'] for c in result['criteria']))
        for key in ('authenticity_verified','acceptance_verified','changes_readiness'):self.assertFalse(result[key])
        self.assertEqual(result['baseline'],dict(verified=22,total=35,percent=63))

    def test_failure_or_block_is_not_hidden_by_a_pass(self):
        for status in ('failed','blocked'):
            with self.subTest(status=status):
                result=tool.matrix([report(state='passed'),report(OTHER,status)],SHA)
                self.assertTrue(all(c['state']==status and c['conflicting_declarations'] for c in result['cases']))
                self.assertTrue(all(not c['ready_for_responsible_review'] for c in result['criteria']))

    def test_failed_has_precedence_over_blocked(self):
        result=tool.matrix([report(state='blocked'),report(OTHER,'failed')],SHA)
        self.assertTrue(all(c['state']=='failed' and not c['conflicting_declarations'] for c in result['cases']))

    def test_unexecuted_device_is_partial_even_when_another_passed(self):
        result=tool.matrix([report(state='passed'),report(OTHER)],SHA)
        self.assertTrue(all(c['state']=='partial' for c in result['cases']))
        self.assertTrue(all(not c['ready_for_responsible_review'] for c in result['criteria']))

    def test_repeated_and_resumed_snapshots_of_same_round_are_rejected(self):
        for mode in ('same','later','changed-status','uuid-case'):
            one=report();two=copy.deepcopy(one)
            if mode=='later':two['exported_at']='2026-12-23T00:02:00.000Z'
            if mode=='changed-status':two=report(state='passed')
            if mode=='uuid-case':
                one['context']['operator_id']='abcdefab-cdef-4abc-8abc-abcdefabcdef';two['context']['operator_id']=one['context']['operator_id'].upper()
            with self.subTest(mode=mode),self.assertRaises(ValueError):tool.matrix([one,two],SHA)

    def test_distinct_rounds_of_same_actor_are_not_two_people(self):
        one=report();two=report();two['context']['started_at']='2026-12-23T00:00:01.000Z'
        result=tool.matrix([one,two],SHA);self.assertEqual(result['report_count'],2);self.assertEqual(result['declared_operator_count'],1)

    def test_revision_and_forged_approval_are_rejected(self):
        for mode in ('revision','approval','count','notes'):
            data=report()
            if mode=='revision':data['context']['revision']='b'*40
            if mode=='approval':data['acceptance_verified']=True
            if mode=='count':data['counts']['passed']=15
            if mode=='notes':data['results'][0]['note']='x'*501
            with self.subTest(mode=mode),self.assertRaises(ValueError):tool.matrix([data],SHA)

    def test_report_count_limits(self):
        for data in ([],[report()]*21,None):
            with self.assertRaises(ValueError):tool.matrix(data,SHA)

    def test_twenty_unique_rounds_are_supported(self):
        rows=[report() for _ in range(20)]
        for i,row in enumerate(rows):row['context']['device']=f'Device {i}'
        self.assertEqual(tool.matrix(rows,SHA)['report_count'],20)

    def test_original_data_is_not_mutated_and_notes_are_not_copied(self):
        data=report(state='failed');before=copy.deepcopy(data);result=tool.matrix([data],SHA)
        self.assertEqual(before,data);self.assertNotIn('Observación privada',json.dumps(result))

    def test_cli_private_outputs_preserve_sources_and_reject_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);one=root/'one.json';two=root/'two.json';one.write_text(json.dumps(report(state='passed')));two.write_text(json.dumps(report(OTHER,'failed')));before=[one.read_bytes(),two.read_bytes()];out=root/'matrix'
            command=[sys.executable,str(ROOT/'scripts/acceptance_matrix.py'),str(one),str(two),'--expected-revision',SHA,'--output-dir',str(out)]
            result=subprocess.run(command,capture_output=True,text=True);self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(before,[one.read_bytes(),two.read_bytes()]);self.assertEqual(out.stat().st_mode&0o777,0o700);self.assertEqual((out/'matrix.json').stat().st_mode&0o777,0o600)
            text=(out/'matrix.md').read_text();self.assertIn('Fallo declarado',text);self.assertNotIn('Observación privada',text)
            old=(out/'matrix.json').read_bytes();again=subprocess.run(command,capture_output=True,text=True);self.assertNotEqual(again.returncode,0);self.assertEqual(old,(out/'matrix.json').read_bytes())

    def test_bad_input_never_creates_output_or_echoes_private_payload(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'bad.json';source.write_text('private-secret-214');out=root/'out'
            result=subprocess.run([sys.executable,str(ROOT/'scripts/acceptance_matrix.py'),str(source),'--expected-revision',SHA,'--output-dir',str(out)],capture_output=True,text=True)
            self.assertNotEqual(result.returncode,0);self.assertNotIn('private-secret-214',result.stdout+result.stderr);self.assertFalse(out.exists())

if __name__=='__main__':unittest.main()
