import unittest
from unittest.mock import Mock
from scripts.recovery_timing import RehearsalTimer,objective_seconds
from scripts.recovery import Recovery

class RecoveryTimingTests(unittest.TestCase):
    def timer(self,values,goal=None):return RehearsalTimer(goal,clock=iter(values).__next__)
    def test_monotonic_phases_include_preflight_verification_and_shutdown(self):
        t=self.timer([10,12,18,20]);t.mark('preflight');t.mark('restore_and_verification');r=t.finish()
        self.assertEqual(r['elapsed_seconds'],10);self.assertEqual(r['phases_seconds'],{'preflight':2,'restore_and_verification':6,'shutdown':2});self.assertIsNone(r['objective_met'])
        for key in ['production_rto_verified','production_rpo_verified','changes_readiness']:self.assertIs(r[key],False)
    def test_objective_equality_passes_without_rounding_away_failure(self):
        for end,expected in [(20,True),(20.0000001,False)]:
            t=self.timer([10,12,18,end],10);t.mark('preflight');t.mark('restore_and_verification');self.assertIs(t.finish()['objective_met'],expected)
    def test_phase_order_and_repeated_finish_are_rejected(self):
        t=self.timer([1,2,3,4,5]);
        with self.assertRaises(ValueError):t.mark('shutdown')
        t.mark('preflight');t.mark('restore_and_verification');t.finish()
        with self.assertRaises(ValueError):t.finish()
    def test_reversed_monotonic_clock_is_rejected(self):
        t=self.timer([10,9])
        with self.assertRaises(ValueError):t.mark('preflight')
    def test_nonfinite_clock_is_rejected(self):
        for value in [float('nan'),float('inf'),True,None]:
            with self.assertRaises(ValueError):self.timer([value])
    def test_objectives_validate_before_recovery_mutations(self):
        for value in [False,0,-1,86401,1.5,'60']:
            tool=object.__new__(Recovery);tool.run=Mock()
            with self.assertRaises(ValueError):tool.restore('a'*12,api_image='local',max_elapsed_seconds=value)
            tool.run.assert_not_called()
    def test_objective_boundaries(self):self.assertEqual(objective_seconds(1),1);self.assertEqual(objective_seconds(86400),86400)
