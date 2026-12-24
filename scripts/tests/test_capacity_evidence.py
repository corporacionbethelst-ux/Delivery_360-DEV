import copy
import unittest
from scripts.capacity_review import review
from scripts.tests import test_capacity_review as fixture

class CapacityEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.CapacityReviewTests.setUpClass();cls.report=fixture.CapacityReviewTests.report
    def test_ambiguous_round_counts_are_rejected(self):
        for key in ['completed_rounds','expected_rounds']:
            data=copy.deepcopy(self.report);data[key]=float(data[key])
            with self.assertRaises(ValueError):review(data,'sha256:'+'a'*64,30,60000)
    def test_ambiguous_workload_counts_are_rejected(self):
        for key in ['expected_requests','expected_rounds']:
            data=copy.deepcopy(self.report);data['workload'][key]=float(data['workload'][key])
            with self.assertRaises(ValueError):review(data,'sha256:'+'a'*64,30,60000)
    def test_document_counts_are_exact_integers(self):
        for key in ['approved_documents','physical_files','eligible_riders']:
            data=copy.deepcopy(self.report);data['document_eligibility'][key]=float(data['document_eligibility'][key])
            with self.assertRaises(ValueError):review(data,'sha256:'+'a'*64,30,60000)
    def test_foreign_http_statuses_are_exact_integers(self):
        data=copy.deepcopy(self.report);data['foreign_order_checks']['statuses'][0]=403.0
        with self.assertRaises(ValueError):review(data,'sha256:'+'a'*64,30,60000)
