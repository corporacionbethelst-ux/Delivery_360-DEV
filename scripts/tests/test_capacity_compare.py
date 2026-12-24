import copy
import unittest
from scripts.capacity_compare import compare
from scripts.tests import test_capacity_review as fixture

class CapacityCompareTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixture.CapacityReviewTests.setUpClass();cls.report=fixture.CapacityReviewTests.report
    def result(self,candidate=None,limit=10):return compare(self.report,candidate or self.report,'sha256:'+'a'*64,'sha256:'+'a'*64,30,60000,limit)
    def test_identical_rehearsals_do_not_claim_production_acceptance(self):
        r=self.result();self.assertTrue(r['local_objectives_met'])
        for key in ['authenticity_verified','business_slo_verified','production_capacity_verified','changes_readiness']:self.assertIs(r[key],False)
    def test_regression_in_a_single_round_cannot_be_hidden(self):
        d=copy.deepcopy(self.report)
        for sample in d['rounds'][0]['samples']:sample['milliseconds']+=100
        self.assertFalse(self.result(d)['local_objectives_met'])
    def test_zero_baseline_has_explicit_undefined_percentage(self):
        old=copy.deepcopy(self.report);new=copy.deepcopy(old)
        for report,value in [(old,0),(new,1)]:
            for row in report['rounds']:
                for sample in row['samples']:sample['milliseconds']=value
        r=compare(old,new,'sha256:'+'a'*64,'sha256:'+'a'*64,30,60000,10)
        self.assertFalse(r['local_objectives_met']);self.assertTrue(all(row['change_percent'] is None for row in r['endpoints']))
    def test_mismatching_cadence_is_rejected(self):
        d=copy.deepcopy(self.report);d['workload']['interval_seconds']=30
        with self.assertRaises(ValueError):self.result(d)
    def test_invalid_objective_and_image_are_rejected(self):
        with self.assertRaises(ValueError):self.result(limit=True)
        with self.assertRaises(ValueError):compare(self.report,self.report,'bad','bad',30,1000,10)
    def test_reports_remain_unchanged(self):
        before=copy.deepcopy(self.report);self.result();self.assertEqual(self.report,before)

    def test_round_regression_cannot_hide_behind_an_unchanged_worst_round(self):
        old=copy.deepcopy(self.report)
        for index,row in enumerate(old['rounds']):
            for sample in row['samples']:sample['milliseconds']=200 if index==0 else 10
        new=copy.deepcopy(old)
        for sample in new['rounds'][1]['samples']:sample['milliseconds']=20
        r=compare(old,new,'sha256:'+'a'*64,'sha256:'+'a'*64,30,60000,10)
        self.assertTrue(all(row['within_local_regression_limit'] for row in r['endpoints']))
        self.assertFalse(r['local_objectives_met']);self.assertEqual(len(r['rounds']),3)
        self.assertTrue(all(not row['within_local_regression_limit'] for row in r['rounds'][1]['endpoints']))
