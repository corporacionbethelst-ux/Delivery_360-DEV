import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from scripts.local_acceptance import read_json, write_new
from scripts.report_io import read_report


class AcceptanceIOTests(unittest.TestCase):
    def test_fifo_is_rejected_without_waiting_for_a_writer(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'pipe'; os.mkfifo(path)
            command = [sys.executable, '-c', 'from scripts.local_acceptance import read_json; import sys; read_json(sys.argv[1])', str(path)]
            result = subprocess.run(command, capture_output=True, timeout=3)
            self.assertNotEqual(result.returncode, 0)

    def test_limits_and_invalid_bytes_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'file'
            for raw in [b' ' * 65537, b'"\xff"', b'{"a":1e999}', b'{"a":{"x":1,"x":2}}']:
                path.write_bytes(raw)
                with self.assertRaises(ValueError): read_json(path)

    def test_lower_limit_preserves_default_reader_contract(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'file'; path.write_text('{"a":1}')
            self.assertEqual(read_report(path)[0], {'a': 1})
            with self.assertRaises(ValueError): read_report(path, limit=2)
            for limit in [True, 0, -1, 2097153]:
                with self.assertRaises(ValueError): read_report(path, limit=limit)

    def test_output_is_private_even_with_permissive_umask(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'out'; previous = os.umask(0)
            try: write_new(path, 'private')
            finally: os.umask(previous)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            with self.assertRaises(FileExistsError): write_new(path, 'replacement')
            self.assertEqual(path.read_text(), 'private')

    def test_output_link_is_never_followed(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'original'; target.write_text('original')
            link = Path(tmp) / 'link'; link.symlink_to(target)
            with self.assertRaises(OSError): write_new(link, 'new')
            self.assertEqual(target.read_text(), 'original')
