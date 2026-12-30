"""Observed rollout identity, replicas and controlled settings must match review."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from scripts import deployment_status as gate
from scripts import release
from scripts.tests.test_deployment_review import fixture, REPOSITORY, REVISION


def observation(plan):
    rows = deepcopy([r for r in plan["items"] if r["kind"] == "Deployment"])
    for row in rows:
        row["metadata"]["generation"] = 7
        n = row["spec"]["replicas"]
        row["status"] = {"observedGeneration":7, "replicas":n, "updatedReplicas":n,
                         "readyReplicas":n, "availableReplicas":n}
    return {"apiVersion":"apps/v1", "kind":"DeploymentList", "items":rows}


class DeploymentStatusTests(unittest.TestCase):
    def test_both_environments_report_only_safe_digest_and_rollout_metadata(self):
        for environment in ("production", "staging"):
            _, plan, _ = fixture(environment)
            observed = observation(plan); before = deepcopy(observed)
            result = gate.compare(plan, observed, REPOSITORY, REVISION, environment)
            self.assertEqual(set(result["deployments"]), {"backend","frontend"})
            self.assertFalse(result["production_accepted"])
            self.assertEqual(observed, before)
            self.assertNotIn("SECRET_KEY", json.dumps(result))

    def test_stale_or_partial_rollouts_and_boolean_counters_are_rejected(self):
        for field in ("observedGeneration","replicas","updatedReplicas","readyReplicas","availableReplicas","unavailableReplicas"):
            _, plan, _ = fixture()
            for value in (0, 1, True, "2", None):
                actual = observation(plan)
                actual["items"][0]["status"][field] = value
                if field == "unavailableReplicas" and value == 0 and type(value) is int: continue
                with self.subTest(field=field,value=value), self.assertRaises(ValueError):
                    gate.compare(plan,actual,REPOSITORY,REVISION,"production")

    def test_wrong_images_revisions_namespace_privileges_and_secrets_fail(self):
        for kind in ("image","revision","pod_revision","namespace","escalation","token","secret","inactive","generation","spec_bool"):
            _, plan, _ = fixture("staging")
            actual = observation(plan); row=actual["items"][0]; pod=row["spec"]["template"]["spec"]
            if kind=="image": pod["containers"][0]["image"]="PRIVATE-MARKER:latest"
            elif kind=="revision": row["metadata"]["annotations"]["delivery360.com/revision"]="d"*40
            elif kind=="pod_revision": row["spec"]["template"]["metadata"]["annotations"]["delivery360.com/revision"]="d"*40
            elif kind=="namespace": row["metadata"]["namespace"]="delivery360"
            elif kind=="escalation": pod["containers"][0]["securityContext"]["allowPrivilegeEscalation"]=True
            elif kind=="token": pod["automountServiceAccountToken"]=True
            elif kind=="secret": pod["containers"][0]["envFrom"]=[{"secretRef":{"name":"PRIVATE-MARKER"}}]
            elif kind=="inactive": pod["securityContext"]["runAsNonRoot"]=False
            elif kind=="generation": row["metadata"]["generation"]=True
            else: row["spec"]["replicas"]=True
            with self.subTest(kind=kind), self.assertRaises(ValueError) as raised:
                gate.compare(plan,actual,REPOSITORY,REVISION,"staging")
            self.assertNotIn("PRIVATE-MARKER", str(raised.exception))

    def test_duplicate_missing_foreign_and_malformed_resources_fail(self):
        _, plan, _=fixture()
        normal=observation(plan)
        for actual in (None, [], {}, {"items":None}, {"items":[]},
                       {"items":[normal["items"][0]]},
                       {"items":[normal["items"][0],normal["items"][0]]},
                       {"items":[None,{}]}):
            with self.subTest(type=type(actual).__name__), self.assertRaises(ValueError):
                gate.compare(plan,actual,REPOSITORY,REVISION,"production")

    def test_cli_binds_raw_plan_hash_and_redacts_bad_observations(self):
        _, plan, raw=fixture()
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            (root/"plan.json").write_bytes(raw)
            (root/"observed.json").write_text(json.dumps(observation(plan)))
            output=root/"safe.json"
            command=[sys.executable,"-I","-B",str(release.ROOT/"scripts/deployment_status.py"),
                     "--plan",str(root/"plan.json"),"--observed",str(root/"observed.json"),
                     "--repository",REPOSITORY,"--revision",REVISION,
                     "--environment","production","--plan-sha256",hashlib.sha256(raw).hexdigest(),
                     "--output",str(output)]
            result=subprocess.run(command,cwd=root,capture_output=True,text=True,timeout=20)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertFalse(json.loads(output.read_text())["production_accepted"])
            output.unlink()
            (root/"plan.json").write_bytes(raw+b" ")
            result=subprocess.run(command,cwd=root,capture_output=True,text=True,timeout=20)
            self.assertEqual(result.returncode,1)
            self.assertFalse(output.exists())
            (root/"plan.json").write_bytes(raw)
            (root/"observed.json").write_text('{"PRIVATE-MARKER":true}')
            result=subprocess.run(command,cwd=root,capture_output=True,text=True,timeout=20)
            self.assertEqual(result.returncode,1)
            self.assertNotIn("PRIVATE-MARKER", result.stderr+result.stdout)
            self.assertNotIn("Traceback",result.stderr)


if __name__=="__main__": unittest.main()
