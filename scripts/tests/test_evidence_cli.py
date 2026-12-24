import contextlib
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from scripts import capacity_compare, recovery_review, recovery_compare
from scripts.tests import test_capacity_review as capacity
from scripts.tests.test_recovery_review import fixture

class EvidenceCLITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):capacity.CapacityReviewTests.setUpClass();cls.capacity=capacity.CapacityReviewTests.report
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name);self.output=self.root/'result.json'
    def input(self,name,data):
        path=self.root/name;raw=json.dumps(data).encode();path.write_bytes(raw);return str(path),'sha256:'+hashlib.sha256(raw).hexdigest()
    def capacity_args(self,minimum='30'):
        args=['capacity']
        for name in ['baseline','candidate']:
            path,digest=self.input(name+'.json',self.capacity);args+=['--'+name,path,'--'+name+'-sha256',digest,'--'+name+'-image','sha256:'+'a'*64]
        return args+['--minimum-duration-seconds',minimum,'--maximum-p95-ms','60000','--maximum-regression-percent','10','--output',str(self.output)]
    def recovery_args(self,goal='100'):
        path,digest=self.input('restore.json',fixture())
        return ['review',path,'--expected-report-sha256',digest,'--expected-api-image','sha256:'+'a'*64,'--expected-web-image','sha256:'+'b'*64,'--database-sha256','c'*64,'--uploads-sha256','d'*64,'--maximum-elapsed-seconds',goal,'--output',str(self.output)]
    def test_capacity_cli_binds_inputs_and_writes_private_summary(self):
        with patch('sys.argv',self.capacity_args()),contextlib.redirect_stdout(io.StringIO()):capacity_compare.main()
        result=json.loads(self.output.read_text());self.assertEqual(set(result['input_sha256']),{'baseline','candidate'});self.assertEqual(self.output.stat().st_mode&0o777,0o600)
    def test_capacity_cli_preserves_negative_goal_before_exit(self):
        with patch('sys.argv',self.capacity_args('60')),self.assertRaises(SystemExit):capacity_compare.main()
        self.assertFalse(json.loads(self.output.read_text())['local_objectives_met'])
    def test_recovery_cli_preserves_negative_goal_before_exit(self):
        with patch('sys.argv',self.recovery_args('79')),self.assertRaises(SystemExit):recovery_review.main()
        self.assertFalse(json.loads(self.output.read_text())['local_objective_met'])
    def test_hash_failure_is_private_and_creates_no_result(self):
        args=self.recovery_args();args[args.index('--expected-report-sha256')+1]='sha256:'+'e'*64
        with patch('sys.argv',args),self.assertRaises(SystemExit) as error:recovery_review.main()
        self.assertFalse(self.output.exists());self.assertNotIn(str(self.root),str(error.exception))
    def test_recovery_comparison_cli_uses_same_archives_and_cannot_overwrite(self):
        args=['compare']
        for name in ['baseline','candidate']:
            path,digest=self.input(name+'.json',fixture());args+=['--'+name,path,'--'+name+'-sha256',digest,'--'+name+'-api-image','sha256:'+'a'*64,'--'+name+'-web-image','sha256:'+'b'*64]
        args+=['--database-sha256','c'*64,'--uploads-sha256','d'*64,'--maximum-elapsed-seconds','100','--maximum-regression-percent','10','--output',str(self.output)]
        with patch('sys.argv',args),contextlib.redirect_stdout(io.StringIO()):recovery_compare.main()
        original=self.output.read_bytes()
        with patch('sys.argv',args),self.assertRaises(SystemExit):recovery_compare.main()
        self.assertEqual(self.output.read_bytes(),original)
