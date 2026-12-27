"""Public capacity aggregates cannot include identities or relabel a failed SLO."""
import copy
import json
from pathlib import Path
import unittest
from scripts.business_worker_capacity import public_summary

FIXTURE = Path(__file__).resolve().parents[2] / 'frontend/e2e/capacity-summary.fixture.json'

def reviewed():
    summary = json.loads(FIXTURE.read_text())
    observed, latency, resource = (summary[k] for k in ('observed', 'latency', 'resources'))
    names = dict(riders='observed_riders', duration_seconds='observed_duration_seconds', rounds='observed_rounds', requests='observed_requests',
        gps_owned_requests='gps_and_owned_requests', order_cycles='order_cycles_verified', business_requests='business_api_requests_verified',
        sla_tasks='worker_tasks_verified', alerts='persisted_alerts', deduplicated_tasks='repeated_tasks_without_duplicate_alerts',
        worker_concurrency='worker_concurrency', protected_tables='protected_table_count')
    result = {target: observed[key] for key, target in names.items()}
    result.update(source_revision=summary['source_revision'], scope=summary['scope'], percentile_basis=latency['basis'],
        endpoint_p95_ms=latency['endpoint_p95_ms'], worst_round_p95_ms=latency['worst_round_p95_ms'], reference_met=True)
    result.update({key: True for key in ['functional_checks_verified', 'agreed_business_mix_verified', 'access_token_lifetime_unchanged',
        'original_database_unchanged', 'original_uploads_unchanged', 'fixtures_removed', 'business_fixtures_removed', 'worker_stopped', 'worker_uses_broker']})
    result.update({key: False for key in ['production_capacity_verified', 'authenticity_verified', 'changes_readiness', 'eager_execution']})
    result['resources'] = dict(source_revision=summary['source_revision'], samples=resource['samples'], observed_seconds=resource['seconds'],
        affinity_cpus=resource['affinity_cpus'], maximum_database_connections=resource['maximum_database_connections'],
        container_peaks={'api': {'cpu_percent': resource['api_cpu_peak_percent'], 'memory_bytes': resource['api_memory_peak_bytes']}},
        production_capacity_verified=False, changes_readiness=False, sampling_window_includes_setup_and_cleanup=False, includes_profiler_overhead=True)
    return result

class CapacitySummaryTests(unittest.TestCase):
    def test_shared_browser_contract_and_projection_have_no_private_fields(self):
        original = reviewed(); original.update(otp_code='PRIVATE_OTP', user_id='PRIVATE_ACCOUNT', token='PRIVATE_TOKEN')
        before = copy.deepcopy(original)
        result = public_summary(original)
        self.assertEqual(result, json.loads(FIXTURE.read_text()))
        self.assertEqual(original, before)
        self.assertNotIn('PRIVATE', json.dumps(result))
        self.assertEqual(result['latency']['worst_round_p95_ms']['heartbeat'], 1500)
        self.assertGreater(result['resources']['api_cpu_peak_percent'], 100)

    def test_valid_failed_reference_is_retained_without_turning_green(self):
        original = reviewed(); original['endpoint_p95_ms']['heartbeat'] = 1001; original['reference_met'] = False
        result = public_summary(original)
        self.assertFalse(result['latency']['within_reference'])
        self.assertFalse(result['changes_readiness'])
        original['reference_met'] = True
        with self.assertRaises(ValueError): public_summary(original)

    def test_slow_session_maintenance_cannot_be_hidden_behind_fast_primary_reads(self):
        original = reviewed(); original['endpoint_p95_ms']['session_refresh'] = 1001; original['reference_met'] = False
        result = public_summary(original)
        self.assertFalse(result['latency']['within_reference'])
        self.assertEqual(result['latency']['endpoint_p95_ms']['session_refresh'], 1001)
        original['reference_met'] = True
        with self.assertRaises(ValueError): public_summary(original)

    def test_partial_boolean_nonfinite_and_production_claims_are_rejected(self):
        mutations = [lambda r:r.update(observed_riders=49), lambda r:r.update(worker_concurrency=True),
            lambda r:r.update(agreed_business_mix_verified=False), lambda r:r.update(original_database_unchanged=False),
            lambda r:r.update(production_capacity_verified=True), lambda r:r.update(source_revision='private'),
            lambda r:r['endpoint_p95_ms'].update(heartbeat=float('nan')), lambda r:r['worst_round_p95_ms'].update(profile=True),
            lambda r:r['resources'].update(source_revision='b'*40), lambda r:r['resources'].update(samples=1),
            lambda r:r['resources'].update(affinity_cpus=False), lambda r:r['resources'].update(observed_seconds=899),
            lambda r:r['resources'].update(sampling_window_includes_setup_and_cleanup=True),
            lambda r:r['resources']['container_peaks']['api'].update(memory_bytes=0)]
        for mutate in mutations:
            with self.subTest(mutation=mutations.index(mutate)), self.assertRaises(ValueError):
                value=reviewed(); mutate(value); public_summary(value)

if __name__ == '__main__': unittest.main()
