import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from scripts.report_io import read_report, write_report, LIMIT


class ReportIOTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name); self.file = self.root / 'evidence.json'
    def test_hashes_exact_bytes_and_never_changes_input(self):
        raw=b'{"value": 1}\n';self.file.write_bytes(raw)
        digest='sha256:'+hashlib.sha256(raw).hexdigest()
        self.assertEqual(read_report(self.file,expected_digest=digest),({'value':1},digest))
        self.assertEqual(self.file.read_bytes(),raw)
    def test_mismatching_or_invalid_digest_is_rejected(self):
        self.file.write_text('{}')
        for digest in ['bad','sha256:'+'a'*64]:
            with self.assertRaises(ValueError):read_report(self.file,expected_digest=digest)
    def test_duplicate_nested_keys_are_rejected(self):
        self.file.write_text('{"a":{"b":1,"b":2}}')
        with self.assertRaises(ValueError):read_report(self.file)
    def test_nonfinite_and_overflowed_json_numbers_are_rejected(self):
        for value in ['NaN','Infinity','-Infinity','1e999']:
            self.file.write_text('{"value":'+value+'}')
            with self.assertRaises(ValueError):read_report(self.file)
    def test_invalid_utf8_is_rejected(self):
        self.file.write_bytes(b'\xff')
        with self.assertRaises(ValueError):read_report(self.file)
    def test_oversized_file_is_rejected(self):
        self.file.write_bytes(b' '*(LIMIT+1))
        with self.assertRaises(ValueError):read_report(self.file)
    def test_symlinks_are_not_followed_for_reads_or_writes(self):
        self.file.write_text('{}');link=self.root/'link';link.symlink_to(self.file)
        for operation in [lambda:read_report(link),lambda:write_report(link,{})]:
            with self.assertRaises(OSError):operation()
        self.assertEqual(self.file.read_text(),'{}')
    def test_fifo_and_directory_are_rejected_without_waiting(self):
        fifo=self.root/'fifo';os.mkfifo(fifo)
        for path in [fifo,self.root]:
            with self.assertRaises((OSError,ValueError)):read_report(path)
    def test_private_new_output_cannot_overwrite_previous_result(self):
        write_report(self.file,{'result':False});self.assertEqual(self.file.stat().st_mode&0o777,0o600)
        with self.assertRaises(FileExistsError):write_report(self.file,{'result':True})
        self.assertEqual(json.loads(self.file.read_text()),{'result':False})
    def test_output_serialization_error_does_not_create_a_file(self):
        with self.assertRaises(ValueError):write_report(self.file,{'bad':float('inf')})
        self.assertFalse(self.file.exists())
