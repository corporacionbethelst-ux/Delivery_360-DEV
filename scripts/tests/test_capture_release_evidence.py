"""Capture must remain complete, bounded, private and compatible with offline review."""

from contextlib import redirect_stdout
from copy import deepcopy
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts import capture_release_evidence as capture
from scripts.release import render
from scripts.rollback_plan import load_json
from scripts.rollback_release_review import review
from scripts.tests.test_release_evidence import REPO, SHA, package
from scripts.tests.test_rollback_release_review import fixture, images


class Reader:
    def __init__(self, value):
        self.value = value
        self.calls = []
        self.pages = {}
        self.final_run = None
        self.run_reads = 0

    def __call__(self, endpoint):
        self.calls.append(endpoint)
        root = "repos/" + REPO + "/actions/"
        run = root + "runs/" + str(self.value["run"]["id"])
        if endpoint in self.pages:
            result = self.pages[endpoint]
        elif endpoint == run:
            self.run_reads += 1
            result = (
                self.final_run
                if self.run_reads > 1 and self.final_run is not None
                else self.value["run"]
            )
        elif endpoint == run + "/jobs?filter=all&per_page=100&page=1":
            result = self.value["jobs"]
        elif endpoint == run + "/artifacts?name=release-images&per_page=100&page=1":
            result = dict(total_count=1, artifacts=[self.value["artifact"]])
        elif (
            endpoint == root + "artifacts/" + str(self.value["artifact"]["id"]) + "/zip"
        ):
            return Path(self.value["archive"]).read_bytes()
        else:
            raise AssertionError("Unexpected endpoint")
        return result if isinstance(result, bytes) else json.dumps(result).encode()


class PublicationCaptureTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.value = package(self.root)
        self.reader = Reader(self.value)
        self.output = self.root / "captured"

    def capture(self, **changes):
        kwargs = dict(
            repository=REPO,
            revision=SHA,
            run_id=100,
            environment="production",
            output=self.output,
            reader=self.reader,
        )
        kwargs.update(changes)
        return capture.capture(**kwargs)

    def arguments(self):
        return [
            "--repository",
            REPO,
            "--revision",
            SHA,
            "--run-id",
            "100",
            "--environment",
            "production",
            "--output",
            str(self.output),
        ]

    def rejected(self):
        with self.assertRaises(Exception):
            self.capture()
        self.assertFalse(self.output.exists())
        self.assertEqual(list(self.root.glob(".delivery360-capture-*")), [])

    def test_complete_capture_binds_four_files_and_conservative_flags(self):
        result = self.capture()
        self.assertEqual(
            {p.name for p in self.output.iterdir()},
            {"run.json", "jobs.json", "artifact.json", "archive.zip", "capture.json"},
        )
        self.assertEqual(result["latest_jobs"], 17)
        self.assertEqual(result["transport"], "injected-test-reader")
        self.assertFalse(result["network_capture"])
        for key in [
            "saved_files_authenticity_certified",
            "live_registry_verified",
            "cache_exports_verified",
            "application_deployed",
            "database_reverted",
        ]:
            self.assertIs(result[key], False)
        for name, digest in result["files"].items():
            self.assertEqual(
                hashlib.sha256((self.output / name).read_bytes()).hexdigest(), digest
            )
        self.assertEqual(load_json(self.output / "capture.json"), result)
        self.assertEqual(self.output.stat().st_mode & 0o777, 0o700)

    def test_captured_pair_integrates_with_real_git_offline_review(self):
        repo, current, target = fixture(self.root)
        packets = []
        for label, value in [("current", current), ("target", target)]:
            directory = self.root / label
            capture.capture(
                repository=REPO,
                revision=images(value)["revision"],
                run_id=value["run"]["id"],
                environment="staging",
                output=directory,
                reader=Reader(value),
            )
            packets.append(
                {
                    **{
                        name: load_json(directory / (name + ".json"))
                        for name in ["run", "jobs", "artifact"]
                    },
                    "archive": directory / "archive.zip",
                }
            )
        current_images = images(current)
        result = review(
            *packets,
            render(
                current_images,
                REPO,
                current_images["revision"],
                "staging",
                "staging.example.invalid",
            ),
            repository=REPO,
            current_revision=current_images["revision"],
            target_revision=images(target)["revision"],
            environment="staging",
            host="staging.example.invalid",
            git_directory=repo
        )
        self.assertTrue(result["local_history"]["target_is_ancestor"])
        self.assertFalse(result["publication_verified"])
        self.assertFalse(result["application_deployed"])

    def test_default_transport_is_explicit_and_uses_only_fixed_endpoints(self):
        with patch.object(capture, "github", side_effect=self.reader):
            result = self.capture(reader=None)
        self.assertEqual(result["transport"], "gh-api")
        self.assertTrue(result["network_capture"])
        self.assertFalse(result["saved_files_authenticity_certified"])
        self.assertEqual(len(self.reader.calls), 5)
        self.assertTrue(
            all(e.startswith("repos/" + REPO + "/actions/") for e in self.reader.calls)
        )

    def test_github_command_pins_host_get_and_does_not_use_shell(self):
        with patch.object(capture, "command_bytes", return_value=b"ok") as command:
            self.assertEqual(capture.github("repos/a/b/actions/runs/1"), b"ok")
        command.assert_called_once_with(
            [
                "gh",
                "api",
                "--hostname",
                "github.com",
                "--method",
                "GET",
                "repos/a/b/actions/runs/1",
            ]
        )

    def test_invalid_request_identity_never_calls_reader(self):
        for change in [
            dict(repository="../private"),
            dict(revision="--exec"),
            dict(run_id=True),
            dict(run_id=0),
            dict(run_id="100"),
            dict(environment="unknown"),
        ]:
            with self.subTest(change=change), self.assertRaises(Exception):
                self.capture(**change)
        self.assertEqual(self.reader.calls, [])
        self.assertFalse(self.output.exists())

    def test_bad_run_is_rejected_before_job_or_artifact_download(self):
        original = deepcopy(self.value["run"])
        for change in [
            dict(id=True),
            dict(run_attempt=True),
            dict(head_sha="b" * 40),
            dict(event="pull_request"),
            dict(path="other.yml"),
            dict(status="in_progress"),
            dict(conclusion="failure"),
            dict(head_branch="develop"),
            dict(head_repository=dict(full_name="other/repo")),
        ]:
            self.value["run"] = {**original, **change}
            reader = Reader(self.value)
            with self.subTest(change=change), self.assertRaises(Exception):
                self.capture(reader=reader)
            self.assertLessEqual(len(reader.calls), 1)
        self.assertFalse(self.output.exists())

    def test_existing_directory_is_preserved_before_any_api_call(self):
        self.output.mkdir()
        (self.output / "keep").write_text("original")
        with self.assertRaises(Exception):
            self.capture()
        self.assertEqual((self.output / "keep").read_text(), "original")
        self.assertEqual(self.reader.calls, [])

    def test_existing_file_is_never_overwritten(self):
        self.output.write_text("original")
        with self.assertRaises(Exception):
            self.capture()
        self.assertEqual(self.output.read_text(), "original")

    def test_symlink_and_dangling_output_are_rejected(self):
        for target in [self.root, self.root / "missing"]:
            self.output.symlink_to(target)
            with self.assertRaises(Exception):
                self.capture()
            self.assertTrue(self.output.is_symlink())
            self.output.unlink()
        self.assertEqual(self.reader.calls, [])

    def test_missing_output_parent_does_not_create_directories_or_call_api(self):
        with self.assertRaises(Exception):
            self.capture(output=self.root / "missing" / "out")
        self.assertFalse((self.root / "missing").exists())
        self.assertEqual(self.reader.calls, [])

    def test_all_job_pages_are_flattened_without_changing_rows(self):
        endpoint = (
            "repos/" + REPO + "/actions/runs/100/jobs?filter=all&per_page=100&page="
        )
        rows = self.value["jobs"]["jobs"]
        self.reader.pages[endpoint + "1"] = dict(total_count=17, jobs=rows[:8])
        self.reader.pages[endpoint + "2"] = dict(total_count=17, jobs=rows[8:])
        self.capture()
        self.assertEqual(load_json(self.output / "jobs.json"), self.value["jobs"])
        self.assertIn(endpoint + "2", self.reader.calls)

    def test_changed_total_between_pages_is_rejected(self):
        endpoint = (
            "repos/" + REPO + "/actions/runs/100/jobs?filter=all&per_page=100&page="
        )
        self.reader.pages[endpoint + "1"] = dict(
            total_count=17, jobs=self.value["jobs"]["jobs"][:8]
        )
        self.reader.pages[endpoint + "2"] = dict(
            total_count=18, jobs=self.value["jobs"]["jobs"][8:]
        )
        self.rejected()

    def test_empty_page_before_total_is_rejected(self):
        endpoint = (
            "repos/" + REPO + "/actions/runs/100/jobs?filter=all&per_page=100&page=1"
        )
        self.reader.pages[endpoint] = dict(total_count=17, jobs=[])
        self.rejected()

    def test_invalid_page_counts_types_and_page_width_are_rejected(self):
        endpoint = (
            "repos/" + REPO + "/actions/runs/100/jobs?filter=all&per_page=100&page=1"
        )
        for data in [
            [],
            dict(total_count=True, jobs=[]),
            dict(total_count=-1, jobs=[]),
            dict(total_count=501, jobs=[]),
            dict(total_count=17, jobs={}),
            dict(total_count=101, jobs=[{}] * 101),
        ]:
            self.reader.pages[endpoint] = data
            self.rejected()

    def test_page_limit_is_bounded(self):
        endpoint = (
            "repos/" + REPO + "/actions/runs/100/jobs?filter=all&per_page=100&page="
        )
        for number in range(1, 3):
            self.reader.pages[endpoint + str(number)] = dict(
                total_count=17, jobs=[self.value["jobs"]["jobs"][number]]
            )
        with patch.object(capture, "MAX_PAGES", 2):
            self.rejected()
        self.assertEqual(sum("/jobs?" in e for e in self.reader.calls), 2)

    def test_duplicate_job_identity_cannot_create_a_packet(self):
        self.value["jobs"]["jobs"][1]["id"] = self.value["jobs"]["jobs"][0]["id"]
        self.rejected()

    def test_failed_latest_attempt_is_not_hidden_by_old_success(self):
        self.value["run"]["run_attempt"] = 2
        new = deepcopy(self.value["jobs"]["jobs"][0])
        new.update(id=90000, run_attempt=2, conclusion="failure")
        self.value["jobs"]["jobs"].append(new)
        self.value["jobs"]["total_count"] = 18
        self.rejected()

    def test_missing_ambiguous_or_expired_artifacts_are_rejected(self):
        endpoint = (
            "repos/"
            + REPO
            + "/actions/runs/100/artifacts?name=release-images&per_page=100&page=1"
        )
        for rows in [
            [],
            [self.value["artifact"], self.value["artifact"]],
            [{**self.value["artifact"], "expired": True}],
        ]:
            self.reader.pages[endpoint] = dict(total_count=len(rows), artifacts=rows)
            self.rejected()

    def test_artifact_name_id_run_commit_and_digest_are_bound(self):
        original = deepcopy(self.value["artifact"])
        for change in [
            dict(name="other"),
            dict(id=True),
            dict(workflow_run=dict(id=99, head_sha=SHA)),
            dict(workflow_run=dict(id=100, head_sha="b" * 40)),
            dict(digest="sha256:" + "0" * 64),
        ]:
            self.value["artifact"] = {**original, **change}
            self.rejected()

    def test_tampered_or_non_zip_bytes_are_rejected(self):
        self.value["archive"].write_bytes(b"private invalid archive")
        self.rejected()
        self.value["artifact"]["digest"] = (
            "sha256:" + hashlib.sha256(self.value["archive"].read_bytes()).hexdigest()
        )
        self.rejected()

    def test_run_change_during_capture_is_rejected(self):
        for change in [
            dict(run_attempt=2),
            dict(run_attempt=True),
            dict(run_attempt=1.0),
            dict(id=100.0),
            dict(conclusion="failure"),
            dict(status="in_progress"),
            dict(head_sha="b" * 40),
        ]:
            reader = Reader(self.value)
            reader.final_run = {**self.value["run"], **change}
            with self.assertRaises(Exception):
                self.capture(reader=reader)
            self.assertFalse(self.output.exists())

    def test_invalid_api_bytes_json_utf8_duplicates_and_constants_are_rejected(self):
        for raw in [
            "not bytes",
            b"x" * (capture.MAX_BYTES + 1),
            b"\xff",
            b"[]",
            b'{"id":100,"id":100}',
            b'{"private":NaN}',
            b'{"private":Infinity}',
        ]:
            with self.subTest(kind=type(raw).__name__), self.assertRaises(Exception):
                self.capture(reader=lambda endpoint: raw)
            self.assertFalse(self.output.exists())

    def test_combined_jobs_limit_applies_across_individually_bounded_pages(self):
        rows = deepcopy(self.value["jobs"]["jobs"])
        for row in rows:
            row["note"] = "x" * 70000
        endpoint = (
            "repos/" + REPO + "/actions/runs/100/jobs?filter=all&per_page=100&page="
        )
        self.reader.pages[endpoint + "1"] = dict(total_count=17, jobs=rows[:8])
        self.reader.pages[endpoint + "2"] = dict(total_count=17, jobs=rows[8:])
        self.rejected()

    def test_input_objects_and_archive_remain_unchanged(self):
        original = deepcopy(self.value)
        raw = self.value["archive"].read_bytes()
        self.capture()
        self.assertEqual(self.value, original)
        self.assertEqual(self.value["archive"].read_bytes(), raw)

    def test_private_fields_are_preserved_only_in_raw_export_not_summary(self):
        self.value["run"]["private_note"] = "private-token-and-path"
        result = self.capture()
        self.assertNotIn("private-token-and-path", json.dumps(result))
        self.assertEqual(
            load_json(self.output / "run.json")["private_note"],
            "private-token-and-path",
        )

    def test_cli_success_reports_no_private_details(self):
        stdout = io.StringIO()
        with patch.object(capture, "github", side_effect=self.reader), redirect_stdout(
            stdout
        ):
            capture.main(self.arguments())
        self.assertIn("Publication evidence captured", stdout.getvalue())
        self.assertNotIn(str(self.root), stdout.getvalue())
        self.assertTrue(load_json(self.output / "capture.json")["network_capture"])

    def test_cli_api_failure_is_private_and_creates_no_output(self):
        stdout = io.StringIO()
        with patch.object(
            capture, "github", side_effect=RuntimeError("private-token-and-path")
        ), redirect_stdout(stdout):
            with self.assertRaises(SystemExit) as error:
                capture.main(self.arguments())
        self.assertEqual(str(error.exception), "Publication evidence capture failed")
        self.assertEqual(stdout.getvalue(), "")
        self.assertFalse(self.output.exists())

    def test_cli_preserves_existing_output_without_contacting_github(self):
        self.output.mkdir()
        (self.output / "keep").write_text("original")
        with patch.object(capture, "github") as api, self.assertRaises(SystemExit):
            capture.main(self.arguments())
        api.assert_not_called()
        self.assertEqual((self.output / "keep").read_text(), "original")

    def test_command_drains_both_large_pipes_and_pins_noninteractive_host(self):
        script = "import os,sys;sys.stdout.buffer.write((os.environ['GH_HOST']+os.environ['GH_PROMPT_DISABLED']).encode()+b'\\0'+b'x'*900000);sys.stdout.flush();sys.stderr.buffer.write(b'y'*16000)"
        with patch.dict(os.environ, {"GH_HOST": "untrusted.invalid"}):
            result = capture.command_bytes([sys.executable, "-c", script])
        self.assertEqual(result, b"github.com1\0" + b"x" * 900000)

    def test_command_stdout_limit_terminates_oversized_process(self):
        with self.assertRaises(ValueError):
            capture.command_bytes(
                [
                    sys.executable,
                    "-c",
                    "import sys;sys.stdout.buffer.write(b'x'*1000000)",
                ],
                limit=1000,
            )

    def test_command_stderr_limit_is_also_enforced(self):
        with self.assertRaises(ValueError):
            capture.command_bytes(
                [sys.executable, "-c", "import sys;sys.stderr.buffer.write(b'x'*20000)"]
            )

    def test_command_timeout_reaps_only_its_process_and_never_retries(self):
        start = subprocess.Popen
        processes = []

        def launch(*args, **kwargs):
            process = start(*args, **kwargs)
            processes.append(process)
            return process

        with patch.object(
            capture.subprocess, "Popen", side_effect=launch
        ), self.assertRaises(ValueError):
            capture.command_bytes(
                [sys.executable, "-c", "import time;time.sleep(10)"], timeout=0.05
            )
        self.assertEqual(len(processes), 1)
        self.assertIsNotNone(processes[0].poll())

    def test_failed_command_does_not_expose_stderr(self):
        with self.assertRaises(ValueError) as error:
            capture.command_bytes(
                [
                    sys.executable,
                    "-c",
                    "import sys;sys.stderr.write('private-token-and-path');sys.exit(7)",
                ]
            )
        self.assertNotIn("private-token-and-path", str(error.exception))

    def test_disk_failure_has_no_success_or_completion_marker(self):
        original = Path.open

        def opened(path, *args, **kwargs):
            if path == self.output / "capture.json":
                raise OSError("private-token-and-path")
            return original(path, *args, **kwargs)

        stdout = io.StringIO()
        with patch.object(capture, "github", side_effect=self.reader), patch.object(
            Path, "open", opened
        ), redirect_stdout(stdout):
            with self.assertRaises(SystemExit) as error:
                capture.main(self.arguments())
        self.assertEqual(str(error.exception), "Publication evidence capture failed")
        self.assertEqual(stdout.getvalue(), "")
        self.assertFalse((self.output / "capture.json").exists())

    def test_archive_bytes_limit_rejects_before_run_recheck_or_output(self):
        self.value["archive"].write_bytes(b"x" * (capture.MAX_BYTES + 1))
        self.rejected()
        self.assertEqual(self.reader.run_reads, 1)

    def test_explicit_archive_skips_binary_endpoint_and_records_transport(self):
        original = self.value["archive"].read_bytes()
        with patch.object(capture, "github", side_effect=self.reader):
            result = self.capture(reader=None, archive=self.value["archive"])
        self.assertEqual(len(self.reader.calls), 4)
        self.assertFalse(any(e.endswith("/zip") for e in self.reader.calls))
        self.assertEqual(result["archive_source"], "supplied-file")
        self.assertTrue(result["network_metadata_capture"])
        self.assertFalse(result["network_archive_capture"])
        self.assertFalse(result["network_capture"])
        self.assertFalse(result["saved_files_authenticity_certified"])
        self.assertEqual(self.value["archive"].read_bytes(), original)
        self.assertEqual((self.output / "archive.zip").read_bytes(), original)

    def test_supplied_archive_must_be_bounded_regular_and_not_symlink(self):
        link = self.root / "link.zip"
        link.symlink_to(self.value["archive"])
        large = self.root / "large.zip"
        large.write_bytes(b"x" * (capture.MAX_BYTES + 1))
        for path in [self.root, self.root / "missing.zip", link, large]:
            with self.subTest(path=path.name), self.assertRaises(ValueError):
                self.capture(archive=path)
        self.assertEqual(self.reader.calls, [])
        self.assertFalse(self.output.exists())

    def test_cli_explicit_archive_keeps_digest_check_and_does_not_retry_zip(self):
        with patch.object(capture, "github", side_effect=self.reader), redirect_stdout(
            io.StringIO()
        ):
            capture.main(self.arguments() + ["--archive", str(self.value["archive"])])
        result = load_json(self.output / "capture.json")
        self.assertEqual(result["artifact_digest"], self.value["artifact"]["digest"])
        self.assertFalse(result["network_archive_capture"])
        self.assertFalse(any(e.endswith("/zip") for e in self.reader.calls))
        tampered = self.root / "tampered.zip"
        tampered.write_bytes(self.value["archive"].read_bytes() + b"tamper")
        with self.assertRaises(ValueError):
            self.capture(archive=tampered, output=self.root / "rejected")
        self.assertFalse((self.root / "rejected").exists())


if __name__ == "__main__":
    unittest.main()
