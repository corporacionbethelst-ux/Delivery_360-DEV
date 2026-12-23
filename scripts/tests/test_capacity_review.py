import copy
import unittest
from scripts.capacity_review import review,pairs
from scripts.tests import test_local_rider_mixed as mixed_tests

class CapacityReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.report=mixed_tests.MixedTests().exercise()[0]
    def result(self,data=None,duration=30,p95=60000):return review(data or self.report,'sha256:'+'a'*64,duration,p95)
    def test_recomputes_all_samples_and_preserves_external_acceptance(self):
        r=self.result();self.assertTrue(r['local_objectives_met']);self.assertEqual(r['observed_requests'],450)
        for key in ['authenticity_verified','business_slo_verified','production_capacity_verified','changes_readiness']:self.assertIs(r[key],False)
    def test_insufficient_duration_is_explicit_violation(self):self.assertIn('duration_shorter_than_local_goal',self.result(duration=60)['violations'])
    def test_per_round_p95_cannot_be_hidden_by_summary(self):
        d=copy.deepcopy(self.report)
        for s in d['rounds'][0]['samples']:
            if s['endpoint']=='heartbeat':s['milliseconds']=200
        r=self.result(d,p95=199);self.assertIn('p95_exceeded:heartbeat',r['violations']);self.assertFalse(r['local_objectives_met'])
        self.assertTrue(self.result(d,p95=200)['local_objectives_met'])
    def test_duplicate_or_missing_rider_sample_is_rejected(self):
        d=copy.deepcopy(self.report);d['rounds'][0]['samples'][0]=d['rounds'][0]['samples'][1]
        with self.assertRaises(ValueError):self.result(d)
    def test_uncertain_write_or_http_failure_is_rejected(self):
        for value in [429,500,False]:
            d=copy.deepcopy(self.report);d['rounds'][0]['samples'][0]['status']=value
            with self.assertRaises(ValueError):self.result(d)
    def test_nonfinite_and_negative_latencies_are_rejected(self):
        for value in [float('nan'),float('inf'),-1,True]:
            d=copy.deepcopy(self.report);d['rounds'][0]['samples'][0]['milliseconds']=value
            with self.assertRaises(ValueError):self.result(d)
    def test_image_and_objectives_must_be_independent_and_valid(self):
        for image,duration,p95 in [('sha256:'+'b'*64,30,1000),('bad',30,1000),('sha256:'+'a'*64,True,1000),('sha256:'+'a'*64,30,0)]:
            with self.assertRaises(ValueError):review(self.report,image,duration,p95)
    def test_cleanup_and_protected_data_are_required(self):
        for key in ['documents_removed','fixtures_removed','original_data_unchanged','original_uploads_unchanged']:
            d=copy.deepcopy(self.report);d[key]=False
            with self.assertRaises(ValueError):self.result(d)
    def test_cadence_and_complete_duration_are_required(self):
        d=copy.deepcopy(self.report);d['rounds'][1]['started_offset_seconds']=0
        with self.assertRaises(ValueError):self.result(d)
        d=copy.deepcopy(self.report);d['measured_elapsed_seconds']=1
        with self.assertRaises(ValueError):self.result(d)
    def test_original_is_not_modified(self):
        original=copy.deepcopy(self.report);self.result();self.assertEqual(self.report,original)
    def test_duplicate_json_keys_rejected(self):
        with self.assertRaises(ValueError):pairs([('a',1),('a',2)])

    def test_ambiguous_schema_or_missing_preservation_evidence_is_rejected(self):
        for mode in ['version','snapshots','uploads','foreign']:
            d=copy.deepcopy(self.report)
            if mode=='version':d['version']=True
            if mode=='snapshots':d['protected_snapshots']={'before':None,'after':None}
            if mode=='uploads':d['uploads']={'before':None,'after':None}
            if mode=='foreign':d['foreign_order_checks']['all_denied']=1
            with self.assertRaises(ValueError):self.result(d)
