"""Bounded, private observations that never certify a business SLO."""

import copy
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from scripts import capacity_resources as resources

REVISION = "a" * 40
IMAGE = "sha256:" + "b" * 64


def report():
    return dict(
        schema=1,
        scope="local_capacity_resources",
        source_revision=REVISION,
        api_image_id=IMAGE,
        interval_seconds=30,
        window="driver_startup_through_cleanup",
        driver_succeeded=True,
        container_identity_stable=True,
        logical_cpus=4,
        affinity_cpus=2,
        includes_profiler_overhead=True,
        sampler_database_queries_included=True,
        production_capacity_verified=False,
        changes_readiness=False,
        samples=[
            dict(
                elapsed_seconds=i * 30,
                containers={
                    name: dict(
                        cpu_percent=20 + i,
                        memory_bytes=100 + i,
                        memory_limit_bytes=10000,
                        network_received_bytes=i,
                        network_sent_bytes=i,
                        block_read_bytes=i,
                        block_written_bytes=i,
                    )
                    for name in resources.SERVICES
                },
                database={k: i for k in (*resources.COUNTERS, "numbackends")},
                driver=dict(cpu_seconds=i, maximum_rss_bytes=100 + i),
                error=None,
            )
            for i in range(33)
        ],
    )


class CapacityResourceTests(unittest.TestCase):
    def test_sampling_keeps_monotonic_deadlines_independent_of_command_cost(self):
        clock = [0]
        times = []

        class Stop:
            def is_set(self):
                return len(times) >= 2

            def wait(self, delay):
                times.append(delay)
                clock[0] += delay
                return len(times) >= 2

        with patch.object(resources, "targets", return_value={}), patch.object(
            resources.time, "monotonic", side_effect=lambda: clock[0]
        ):
            sampler = resources.Sampler(Mock(), IMAGE, REVISION)
            sampler.stop = Stop()
            sampler.sample = lambda: clock.__setitem__(0, clock[0] + 2)
            sampler.loop()
        self.assertEqual(sampler.interval, 17)
        self.assertEqual(times, [15, 15])

    def test_complete_review_recomputes_peaks_and_deltas_without_production_approval(
        self,
    ):
        d = report()
        before = copy.deepcopy(d)
        r = resources.review(d, REVISION, IMAGE)
        self.assertEqual(d, before)
        self.assertEqual(r["samples"], 33)
        self.assertEqual(
            r["container_peaks"]["api"], dict(cpu_percent=52, memory_bytes=132)
        )
        self.assertEqual(r["database_delta"]["tup_updated"], 32)
        self.assertEqual(r["driver_cpu_seconds"], 32)
        for k in [
            "performance_gain_demonstrated",
            "production_capacity_verified",
            "changes_readiness",
        ]:
            self.assertIs(r[k], False)

    def test_wrong_revision_image_scope_and_flags_are_rejected(self):
        for k, v in [
            ("source_revision", "f" * 40),
            ("api_image_id", "sha256:" + "c" * 64),
            ("scope", "production"),
            ("driver_succeeded", False),
            ("container_identity_stable", False),
            ("includes_profiler_overhead", False),
            ("production_capacity_verified", True),
        ]:
            d = report()
            d[k] = v
            with self.subTest(k=k), self.assertRaises(ValueError):
                resources.review(d, REVISION, IMAGE)

    def test_incomplete_gapped_error_and_nonfinite_samples_are_rejected(self):
        for change in [
            lambda d: d.update(samples=d["samples"][:2]),
            lambda d: d["samples"][3].update(elapsed_seconds=500),
            lambda d: d["samples"][3].update(error="resource_sample_unavailable"),
            lambda d: d["samples"][0]["containers"]["api"].update(
                cpu_percent=float("nan")
            ),
            lambda d: d["samples"][0]["driver"].update(cpu_seconds=True),
        ]:
            d = report()
            change(d)
            with self.assertRaises(ValueError):
                resources.review(d, REVISION, IMAGE)

    def test_counter_reset_and_invalid_memory_are_not_reported_as_gains(self):
        d = report()
        d["samples"][0]["database"]["xact_commit"] = 100
        with self.assertRaises(ValueError):
            resources.review(d, REVISION, IMAGE)
        d = report()
        d["samples"][0]["containers"]["api"]["memory_bytes"] = 10001
        with self.assertRaises(ValueError):
            resources.review(d, REVISION, IMAGE)

    def test_quantity_units_are_numeric_bounded_and_not_executable(self):
        for text, n in [
            ("2KiB", 2048),
            ("1.5MB", 1500000),
            ("2 GiB", 2147483648),
            ("0B", 0),
        ]:
            self.assertEqual(resources.quantity(text), n)
        for v in ["NaNMB", "-1B", "1e100GB", "$(private)", "9PB", None, True]:
            with self.subTest(value=v), self.assertRaises(ValueError):
                resources.quantity(v)

    def rows(self):
        ids = {k: str(i + 1) * 64 for i, k in enumerate(resources.SERVICES)}
        rows = [
            dict(
                ID=v[:12],
                CPUPerc="125.5%",
                MemUsage="12MiB / 1GiB",
                NetIO="1kB / 2kB",
                BlockIO="0B / 2MiB",
                Name="PRIVATE-LAB-NAME",
            )
            for v in ids.values()
        ]
        return ids, rows

    def test_stats_include_only_expected_containers_and_numeric_fields(self):
        ids, rows = self.rows()
        r = resources.stats(("\n".join(json.dumps(v) for v in rows)).encode(), ids)
        self.assertEqual(r["api"]["cpu_percent"], 125.5)
        self.assertEqual(r["api"]["memory_bytes"], 12 * 1024**2)
        self.assertNotIn("PRIVATE", json.dumps(r))
        self.assertNotIn("Name", json.dumps(r))

    def test_unknown_duplicate_and_invalid_docker_stats_fail_closed(self):
        for change in [
            lambda r: r[0].update(ID="f" * 12),
            lambda r: r[1].update(ID=r[0]["ID"]),
            lambda r: r[0].update(CPUPerc="NaN%"),
            lambda r: r[0].update(MemUsage="2GiB / 1GiB"),
            lambda r: r.__setitem__(0, []),
            lambda r: r.pop(),
        ]:
            ids, rows = self.rows()
            change(rows)
            with self.assertRaises(ValueError):
                resources.stats(("\n".join(json.dumps(v) for v in rows)).encode(), ids)

    def test_commands_are_bounded_and_stderr_is_never_exported(self):
        tool = SimpleNamespace(docker=["docker", "--host", "unix:///safe.sock"], env={})
        with patch.object(
            resources.subprocess,
            "run",
            return_value=SimpleNamespace(returncode=1, stdout=b"PRIVATE"),
        ) as call:
            with self.assertRaises(ValueError):
                resources.command(tool, ["stats"])
            self.assertEqual(call.call_args.kwargs["timeout"], 8)
            self.assertEqual(
                call.call_args.kwargs["stderr"], resources.subprocess.DEVNULL
            )

    def test_targets_require_matching_marked_project_before_sampling(self):
        tool = SimpleNamespace(
            docker=["docker"],
            compose=["docker", "compose"],
            source=dict(instance="a" * 16),
        )
        with patch.object(
            resources,
            "command",
            side_effect=[
                b"1" * 64,
                json.dumps(
                    {
                        "com.docker.compose.project": "foreign",
                        "com.docker.compose.service": "api",
                    }
                ).encode(),
            ],
        ):
            with self.assertRaises(ValueError):
                resources.targets(tool)

    def test_sampler_failure_is_explicit_and_never_invents_zero_usage(self):
        tool = SimpleNamespace(docker=["docker"], compose=["docker", "compose"])
        with patch.object(
            resources,
            "targets",
            return_value={k: str(i + 1) * 64 for i, k in enumerate(resources.SERVICES)},
        ):
            s = resources.Sampler(tool, IMAGE, REVISION)
        with patch.object(resources, "command", side_effect=OSError("PRIVATE")):
            s.sample()
        self.assertEqual(s.samples[0]["error"], "resource_sample_unavailable")
        self.assertNotIn("PRIVATE", json.dumps(s.samples))
        self.assertNotIn("containers", s.samples[0])

    def exercise_cli(self, fail=False):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            out = root / "resources.json"
            sampler = Mock()
            data = report()
            data["driver_succeeded"] = not fail
            sampler.finish.return_value = data
            observed = []

            def delegate():
                observed.append(list(resources.sys.argv))
                if fail:
                    raise ValueError("PRIVATE")

            original = [
                "capacity_resources",
                "run",
                "--output-dir",
                str(root / "bundle"),
                "--resources-out",
                str(out),
                "--revision",
                REVISION,
                "--wait-request-window",
            ]
            with patch("sys.argv", original), patch.object(
                resources.business.mixed.cap.bench.recovery,
                "Recovery",
                return_value=Mock(),
            ), patch.object(
                resources.business.mixed.cap.bench, "verify_target", return_value=IMAGE
            ), patch.object(
                resources, "Sampler", return_value=sampler
            ), patch.object(
                resources.business,
                "main",
                side_effect=delegate,
            ):
                if fail:
                    with self.assertRaises(ValueError):
                        resources.main()
                else:
                    resources.main()
                self.assertIs(resources.sys.argv, original)
            self.assertEqual(
                observed,
                [
                    [
                        "business_capacity",
                        "run",
                        "--output-dir",
                        str(root / "bundle"),
                        "--revision",
                        REVISION,
                        "--wait-request-window",
                    ]
                ],
            )
            sampler.thread.start.assert_called_once()
            sampler.finish.assert_called_once_with(not fail)
            self.assertEqual(json.loads(out.read_text())["driver_succeeded"], not fail)

    def test_cli_restores_arguments_and_finishes_sampler_on_success(self):
        self.exercise_cli()

    def test_cli_preserves_failed_driver_evidence_and_always_stops_sampler(self):
        self.exercise_cli(True)

    def test_existing_resource_output_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "existing.json"
            p.write_text("retain")
            with patch(
                "sys.argv",
                [
                    "resources",
                    "run",
                    "--output-dir",
                    str(Path(d) / "bundle"),
                    "--resources-out",
                    str(p),
                    "--revision",
                    REVISION,
                ],
            ):
                with self.assertRaises(ValueError):
                    resources.main()
            self.assertEqual(p.read_text(), "retain")


if __name__ == "__main__":
    unittest.main()
