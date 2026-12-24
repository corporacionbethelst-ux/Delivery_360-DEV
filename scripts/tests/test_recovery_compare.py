import copy
import unittest
from scripts.recovery_compare import compare
from scripts.tests.test_recovery_review import fixture

class RecoveryCompareTests(unittest.TestCase):
    def result(self,d=None,limit=10):
        return compare(fixture(),d or fixture(),('sha256:'+'a'*64,'sha256:'+'b'*64),('sha256:'+'a'*64,'sha256:'+'b'*64),{'database.dump':'c'*64,'uploads.tar.gz':'d'*64},200,limit)
    def test_identical_restores_preserve_external_acceptance(self):
        r=self.result();self.assertTrue(r['local_objectives_met']);self.assertEqual(r['elapsed_change_percent'],0)
        for key in ['authenticity_verified','production_rto_verified','production_rpo_verified','changes_readiness']:self.assertIs(r[key],False)
    def test_regression_is_a_preserved_negative_result(self):
        d=fixture();d['rehearsal_timing'].update(elapsed_seconds=100,completed_at_utc='2026-12-24T00:01:40Z');d['rehearsal_timing']['phases_seconds']['restore_and_verification']=97
        r=self.result(d);self.assertFalse(r['local_objectives_met']);self.assertEqual(r['phase_difference_seconds']['restore_and_verification'],20)
    def test_different_archives_cannot_be_compared(self):
        d=fixture();d['backup_sha256']['database.dump']='e'*64
        with self.assertRaises(ValueError):self.result(d)
    def test_different_dataset_counts_cannot_be_compared(self):
        d=fixture();d['rows']+=1
        with self.assertRaises(ValueError):self.result(d)
    def test_ambiguous_regression_limit_is_rejected(self):
        with self.assertRaises(ValueError):self.result(limit=True)
    def test_inputs_are_unchanged(self):
        d=fixture();before=copy.deepcopy(d);self.result(d);self.assertEqual(d,before)
