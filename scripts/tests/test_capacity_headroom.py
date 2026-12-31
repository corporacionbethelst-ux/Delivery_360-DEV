"""Supplemental resources never forecast production or conceal incomplete evidence."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from scripts import capacity_headroom as headroom
from scripts import report_io
from scripts.tests.test_capacity_resources import report, REVISION, IMAGE

ROOT=Path(__file__).resolve().parents[2]


class CapacityHeadroomTests(unittest.TestCase):
    def review(self,data,**options):
        return headroom.review(data,REVISION,IMAGE,
            window="driver_startup_through_cleanup",**options)

    def test_complete_report_preserves_inputs_and_does_not_approve_hardware(self):
        data=report(); original=deepcopy(data)
        result=self.review(data)
        self.assertEqual(data,original)
        self.assertEqual(result["samples"],33)
        self.assertEqual(result["observed_span_seconds"],960)
        self.assertEqual(result["containers"]["api"]["memory_peak_bytes"],132)
        self.assertEqual(result["containers"]["api"]["memory_last_minus_first_bytes"],32)
        self.assertEqual(result["containers"]["api"]["memory_state"],"below_advisory_threshold")
        for key in ("production_capacity_verified","changes_readiness",
                    "database_capacity_verified","memory_growth_proves_leak"):
            self.assertIs(result[key],False)
        self.assertFalse(result["containers"]["api"]["cpu_headroom_verified"])

    def test_threshold_is_advisory_and_compared_with_exact_byte_integers(self):
        data=report()
        for row in data["samples"]:
            row["containers"]["api"].update(memory_bytes=8000,memory_limit_bytes=10000)
        result=self.review(data)
        self.assertEqual(result["containers"]["api"]["memory_state"],"review_threshold_exceeded")
        self.assertEqual(result["memory_reference_percent"],80)
        self.assertFalse(result["production_capacity_verified"])
        self.assertEqual(result["threshold_basis"],"engineering_advisory_not_business_approval")

    def test_unknown_and_changing_limits_do_not_become_healthy_margin(self):
        for changed in (False,True):
            data=report()
            if changed: data["samples"][0]["containers"]["api"]["memory_limit_bytes"]=10001
            else:
                for row in data["samples"]:
                    row["containers"]["api"].update(memory_limit_bytes=0,memory_bytes=0)
            result=self.review(data)
            self.assertEqual(result["containers"]["api"]["memory_state"],"unknown")
            self.assertFalse(result["containers"]["api"]["cpu_headroom_verified"])

    def test_an_intermediate_database_counter_reset_cannot_be_hidden_by_later_growth(self):
        data=report()
        data["samples"][4]["database"]["xact_commit"]=0
        with self.assertRaises(ValueError): self.review(data)

    def test_intermediate_driver_reset_and_fractional_byte_counts_are_rejected(self):
        for change in (
            lambda d:d["samples"][4]["driver"].update(cpu_seconds=0),
            lambda d:d["samples"][4]["containers"]["api"].update(memory_bytes=12.5),
            lambda d:d["samples"][4]["database"].update(numbackends=2.5),
        ):
            data=report(); change(data)
            with self.assertRaises(ValueError): self.review(data)

    def test_unknown_revision_bad_image_gaps_and_wrong_window_are_rejected(self):
        for field,value in (("source_revision","b"*40),("api_image_id","latest"),
                            ("window","production"),("production_capacity_verified",True)):
            data=report(); data[field]=value
            with self.subTest(field=field),self.assertRaises(ValueError): self.review(data)
        for value in (True,0,100,80.5):
            with self.subTest(value=value),self.assertRaises(ValueError):
                self.review(report(),memory_reference_percent=value)

    def test_cli_binds_original_bytes_and_never_overwrites_or_echoes_private_input(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); source=root/"source.json"; output=root/"review.json"
            source.write_text(json.dumps(report()))
            _,digest=report_io.read_report(source)
            command=[sys.executable,"-I","-B",str(ROOT/"scripts/capacity_headroom.py"),
                     str(source),"--expected-revision",REVISION,"--expected-image",IMAGE,
                     "--window","driver_startup_through_cleanup",
                     "--expected-report-sha256",digest,"--output",str(output)]
            result=subprocess.run(command,cwd=root,capture_output=True,text=True,timeout=20)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(output.stat().st_mode&0o777,0o600)
            data=json.loads(output.read_text()); self.assertEqual(data["source_sha256"],digest)
            original=output.read_bytes()
            result=subprocess.run(command,cwd=root,capture_output=True,text=True,timeout=20)
            self.assertEqual(result.returncode,1)
            self.assertEqual(output.read_bytes(),original)
            output.unlink()
            source.write_text('{"PRIVATE-MARKER":true}')
            result=subprocess.run(command,cwd=root,capture_output=True,text=True,timeout=20)
            self.assertEqual(result.returncode,1)
            self.assertNotIn("PRIVATE-MARKER",result.stdout+result.stderr)
            self.assertNotIn("Traceback",result.stderr)
            self.assertFalse(output.exists())


if __name__=="__main__": unittest.main()
