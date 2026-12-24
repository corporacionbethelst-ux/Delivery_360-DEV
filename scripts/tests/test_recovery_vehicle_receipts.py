import unittest
from scripts.recovery_vehicle_receipts import verify_vehicle_receipts

class VehicleReceiptRecoveryTests(unittest.TestCase):
    def test_historical_backup_without_table_is_not_reconstructed(self):self.assertFalse(verify_vehicle_receipts({},{}))
    def test_all_original_bytes_and_count_must_match(self):
        value={'vehicle_creation_receipts':{'rows':2,'sha256':'a'*64}};self.assertTrue(verify_vehicle_receipts(value,value))
    def test_missing_or_added_table_is_rejected(self):
        value={'vehicle_creation_receipts':{'rows':2,'sha256':'a'*64}}
        for before,after in [(value,{}),({},value)]:
            with self.assertRaises(ValueError):verify_vehicle_receipts(before,after)
    def test_content_or_count_change_is_rejected(self):
        original={'vehicle_creation_receipts':{'rows':2,'sha256':'a'*64}}
        for value in [{'rows':1,'sha256':'a'*64},{'rows':2,'sha256':'b'*64}]:
            with self.assertRaises(ValueError):verify_vehicle_receipts(original,{'vehicle_creation_receipts':value})
    def test_malformed_fingerprint_is_rejected(self):
        for value in [{'rows':True,'sha256':'a'*64},{'rows':-1,'sha256':'a'*64},{'rows':0,'sha256':'bad'}]:
            data={'vehicle_creation_receipts':value}
            with self.assertRaises(ValueError):verify_vehicle_receipts(data,data)
