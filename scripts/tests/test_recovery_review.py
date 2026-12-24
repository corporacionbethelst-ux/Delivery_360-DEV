import copy
import unittest
from scripts import recovery_review as tool

def fixture():
    return dict(version=1,mode='isolated_container',errors=[],production_readiness=False,
                no_source_writes=True,no_seed_or_migration=True,frontend_verified=True,containers_stopped=True,volumes_retained=True,
                run_id='a'*12,backup_id='b'*12,api_image_id='sha256:'+'a'*64,web_image_id='sha256:'+'b'*64,
                backup_sha256={'database.dump':'c'*64,'uploads.tar.gz':'d'*64},tables=53,rows=182,documents=4,
                checks=sorted(tool.CHECKS),frontend_checks=sorted(tool.FRONTEND),
                rehearsal_timing=dict(schema=1,scope='local_isolated_restore',elapsed_seconds=80,phases_seconds=dict(preflight=1,restore_and_verification=77,shutdown=2),started_at_utc='2026-12-24T00:00:00Z',completed_at_utc='2026-12-24T00:01:20Z',objective_seconds=None,objective_met=None,production_rto_verified=False,production_rpo_verified=False,changes_readiness=False))

class RecoveryReviewTests(unittest.TestCase):
    def result(self,data=None,goal=100):
        d=data or fixture();return tool.review(d,'sha256:'+'a'*64,'sha256:'+'b'*64,{'database.dump':'c'*64,'uploads.tar.gz':'d'*64},goal)
    def test_complete_evidence_preserves_external_acceptance(self):
        r=self.result();self.assertTrue(r['local_objective_met'])
        for key in ['authenticity_verified','production_rto_verified','production_rpo_verified','changes_readiness']:self.assertIs(r[key],False)
    def test_missing_or_duplicate_checks_are_rejected(self):
        for key in ['checks','frontend_checks']:
            for duplicate in [False,True]:
                d=fixture();d[key]=d[key]+[d[key][0]] if duplicate else d[key][1:]
                with self.assertRaises(ValueError):self.result(d)
    def test_images_and_backup_hashes_must_match_independent_values(self):
        for key in ['api_image_id','web_image_id','backup_sha256']:
            d=fixture();d[key]='bad'
            with self.assertRaises(ValueError):self.result(d)
    def test_lost_cleanup_or_source_protection_is_rejected(self):
        for key in ['no_source_writes','no_seed_or_migration','frontend_verified','containers_stopped','volumes_retained']:
            d=fixture();d[key]=1
            with self.assertRaises(ValueError):self.result(d)
    def test_inconsistent_phase_duration_is_rejected(self):
        d=fixture();d['rehearsal_timing']['phases_seconds']['shutdown']=3
        with self.assertRaises(ValueError):self.result(d)
    def test_nonfinite_and_reversed_utc_times_are_rejected(self):
        d=fixture();d['rehearsal_timing']['completed_at_utc']='2026-12-23T00:00:00Z'
        with self.assertRaises(ValueError):self.result(d)
        d=fixture();d['rehearsal_timing']['elapsed_seconds']=float('nan')
        with self.assertRaises(ValueError):self.result(d)
    def test_exact_rounded_goal_is_explicitly_uncertain(self):
        r=self.result(goal=80);self.assertFalse(r['local_objective_met']);self.assertTrue(r['rounding_boundary'])
    def test_failed_goal_is_reported_without_modifying_evidence(self):
        d=fixture();before=copy.deepcopy(d);self.assertFalse(self.result(d,goal=79)['local_objective_met']);self.assertEqual(d,before)
