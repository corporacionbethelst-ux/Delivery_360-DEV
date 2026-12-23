import subprocess
import unittest
from scripts import ci_browser_dependencies as subject

class BrowserDependenciesTests(unittest.TestCase):
    def test_success_has_only_fixed_install_commands_and_no_tests(self):
        calls=[]
        r=subject.prepare(runner=lambda c,t:(calls.append((c,t)) or (0,'')),clock=lambda:0,wait=lambda _:self.fail('retry'))
        self.assertEqual([c for c,t in calls],[c for n,c in subject.STAGES]);self.assertFalse(r['tests_retried']);self.assertEqual(len(r['stages']),3)
        self.assertTrue(all(t==180 for c,t in calls))
    def test_network_timeout_retries_only_failed_stage(self):
        values=iter([(1,'connection reset'),(0,''),(0,''),(0,'')]);calls=[];waits=[]
        r=subject.prepare(runner=lambda c,t:(calls.append(c) or next(values)),clock=lambda:0,wait=waits.append)
        self.assertEqual(waits,[1]);self.assertEqual(r['stages'][0]['attempts'],2);self.assertEqual(calls[0],calls[1]);self.assertEqual(len(calls),4)
    def test_process_timeout_can_retry(self):
        calls=[]
        def run(c,t):
            calls.append(c)
            if len(calls)==1:raise subprocess.TimeoutExpired(c,t)
            return 0,''
        self.assertEqual(subject.prepare(runner=run,clock=lambda:0,wait=lambda _:None)['stages'][0]['attempts'],2)
    def test_exhausted_retry_stops_before_other_stages(self):
        calls=[]
        with self.assertRaises(ValueError):subject.prepare(runner=lambda c,t:(calls.append(c) or (1,'timed out')),clock=lambda:0,wait=lambda _:None)
        self.assertEqual(len(calls),2)
    def test_terminal_and_unknown_errors_are_not_retried(self):
        for message in list(subject.TERMINAL)+['private unknown detail']:
            with self.subTest(message=message),self.assertRaises(ValueError):
                subject.prepare(runner=lambda c,t:(1,message+' timeout'),clock=lambda:0,wait=lambda _:self.fail('retry')) if message!='private unknown detail' else subject.prepare(runner=lambda c,t:(1,message),clock=lambda:0,wait=lambda _:self.fail('retry'))
    def test_global_budget_prevents_install(self):
        values=iter([0,601])
        with self.assertRaises(ValueError):subject.prepare(runner=lambda c,t:self.fail('install'),clock=lambda:next(values))
    def test_remaining_budget_caps_timeout(self):
        values=iter([0,590,590,590,590]);timeouts=[]
        subject.prepare(runner=lambda c,t:(timeouts.append(t) or (0,'')),clock=lambda:next(values))
        self.assertEqual(timeouts,[10,10,10])
    def test_invalid_exit_code_cannot_be_success(self):
        for code in [False,True,-1,None]:
            with self.subTest(code=code),self.assertRaises(ValueError):subject.prepare(runner=lambda c,t:(code,''),clock=lambda:0)
    def test_private_output_is_not_in_report_or_error(self):
        r=subject.prepare(runner=lambda c,t:(0,'private-secret'),clock=lambda:0)
        self.assertNotIn('private-secret',str(r))
        with self.assertRaises(ValueError) as error:subject.prepare(runner=lambda c,t:(1,'private-secret'),clock=lambda:0)
        self.assertNotIn('private-secret',str(error.exception))
