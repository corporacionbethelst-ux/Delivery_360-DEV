"""Deployment ordering, explicit target binding and actual private credential lifecycle."""
import base64
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import yaml
from scripts import release


class DeploymentWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow=yaml.load((release.ROOT/".github/workflows/deploy.yml").read_text(),Loader=yaml.BaseLoader)
        cls.plan=cls.workflow["jobs"]["plan"]
        cls.apply=cls.workflow["jobs"]["apply"]

    def step(self,phrase):
        return next(s for s in self.apply["steps"] if phrase in s.get("name",""))

    def script(self,phrase):
        run=self.step(phrase)["run"]
        return run.split("python - <<'PY'\n",1)[1].rsplit("\nPY",1)[0]

    def execute(self,script,root,**changes):
        env={**os.environ,"RUNNER_TEMP":str(root),"GITHUB_ENV":str(root/"environment"),
             "KUBECONFIG_B64":"","KUBECONFIG":"",**changes}
        if len(env["KUBECONFIG_B64"]) > 100000:
            size=len(env.pop("KUBECONFIG_B64"))
            script="import os\nos.environ['KUBECONFIG_B64']='A'*"+str(size)+"\n"+script
        return subprocess.run([sys.executable,"-I","-B","-c",script],env=env,cwd=root,
                              capture_output=True,text=True,timeout=10)

    def test_plan_and_apply_pin_the_control_revision_and_do_not_persist_git_credentials(self):
        for job in (self.plan,self.apply):
            checkout=next(s for s in job["steps"] if s.get("uses","").startswith("actions/checkout@"))
            self.assertEqual(checkout["with"],{"ref":"${{ github.sha }}","persist-credentials":"false"})
        self.assertEqual(self.apply["needs"],"plan")
        self.assertEqual(self.workflow["on"]["workflow_dispatch"]["inputs"]["apply"]["default"],"false")

    def test_workflow_has_no_duplicate_keys_or_plan_dependency_on_itself(self):
        root=yaml.compose((release.ROOT/".github/workflows/deploy.yml").read_text(),Loader=yaml.BaseLoader)
        def visit(node):
            if isinstance(node,yaml.MappingNode):
                keys=[key.value for key,value in node.value]
                self.assertEqual(len(keys),len(set(keys)))
                for key,value in node.value: visit(value)
            elif isinstance(node,yaml.SequenceNode):
                for item in node.value: visit(item)
        visit(root)
        self.assertFalse(any("needs.plan." in value for value in self.plan["env"].values()))
        self.assertIn("TARGET_NAMESPACE",self.apply["env"])
        self.assertEqual(self.apply["env"]["REVISION"],"${{ inputs.commit }}")

    def test_exact_plan_review_precedes_credentials_and_all_cluster_commands(self):
        steps=self.apply["steps"]
        review=self.step("Reverify exact plan"); loader=self.step("Load environment kubeconfig")
        preflight=self.step("Verify context,")
        self.assertLess(steps.index(review),steps.index(loader))
        self.assertLess(steps.index(loader),steps.index(preflight))
        self.assertIn('--expected-plan-sha256 "$EXPECTED_PLAN_SHA256"',review["run"])
        self.assertEqual(self.apply["env"]["EXPECTED_PLAN_SHA256"],"${{ needs.plan.outputs.plan_sha256 }}")
        self.assertEqual(self.apply["env"]["PUBLICATION_RUN_ID"],"${{ needs.plan.outputs.publication_run }}")
        self.assertNotIn("KUBECONFIG_B64",self.apply["env"])
        self.assertEqual(loader["env"]["KUBECONFIG_B64"],"${{ secrets.KUBECONFIG }}")
        self.assertFalse(any("continue-on-error" in s for s in steps))

    def test_every_cluster_operation_after_preflight_pins_context_and_namespace(self):
        commands=[]
        for step in self.apply["steps"]:
            for line in step.get("run","").splitlines():
                if line.strip().startswith("kubectl "): commands.append(line)
        self.assertEqual(len(commands),5)
        for command in commands:
            self.assertIn('--context "$EXPECTED_CONTEXT"',command)
            self.assertTrue('--namespace "' in command or '-n "' in command)
        run=self.step("Verify context,")["run"]
        self.assertLess(run.index("scripts/release.py preflight"),run.index("kubectl apply --dry-run=server"))
        self.assertLess(run.index("kubectl apply --dry-run=server"),run.index("kubectl apply -f"))
        self.assertIn("scripts/deployment_status.py",self.step("Compare observed")["run"])

    def test_safe_observation_artifact_cannot_upload_raw_cluster_or_credential_files(self):
        step=self.step("Preserve only safe")
        self.assertEqual(set(step["with"]["path"].split()),{"deployment-status.json","public-deployment-probe.json"})
        self.assertNotIn("deployment-observed",step["with"]["path"])
        self.assertEqual(self.step("Remove the temporary kubeconfig")["if"],"always()")
        public=self.step("Verify public login")["run"]
        self.assertIn("scripts/public_deployment_probe.py",public)
        self.assertNotIn("curl",public)

    def test_real_loader_creates_unique_0600_files_and_cleanup_preserves_other_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); original=root/"delivery360-kubeconfig-original"
            original.write_bytes(b"existing-work")
            data=b"synthetic-local-credential"
            result=self.execute(self.script("Load environment kubeconfig"),root,KUBECONFIG_B64=base64.b64encode(data).decode())
            self.assertEqual(result.returncode,0,result.stderr)
            line=(root/"environment").read_text().strip()
            self.assertTrue(line.startswith("KUBECONFIG="))
            path=Path(line.split("=",1)[1])
            self.assertNotEqual(path,original)
            self.assertEqual(path.read_bytes(),data)
            self.assertEqual(path.stat().st_mode & 0o777,0o600)
            self.assertNotIn(data.decode(),result.stdout+result.stderr+line)
            result=self.execute(self.script("Remove the temporary kubeconfig"),root,KUBECONFIG=str(path))
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertFalse(path.exists())
            self.assertEqual(original.read_bytes(),b"existing-work")

    def test_invalid_or_oversized_base64_never_creates_or_echoes_credentials(self):
        for encoded in ("", "PRIVATE-MARKER", "A"*(4*((1024*1024+2)//3)+1)):
            with self.subTest(size=len(encoded)),tempfile.TemporaryDirectory() as directory:
                root=Path(directory)
                result=self.execute(self.script("Load environment kubeconfig"),root,KUBECONFIG_B64=encoded)
                self.assertEqual(result.returncode,1)
                self.assertNotIn("PRIVATE-MARKER",result.stdout+result.stderr)
                self.assertNotIn("Traceback",result.stderr)
                self.assertEqual(list(root.glob("delivery360-kubeconfig-*")),[])

    def test_cleanup_refuses_an_unrelated_path_and_missing_binding_is_safe(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); unrelated=root/"keep.txt"
            unrelated.write_text("existing")
            for value in ("",str(unrelated)):
                result=self.execute(self.script("Remove the temporary kubeconfig"),root,KUBECONFIG=value)
                self.assertEqual(result.returncode,0,result.stderr)
                self.assertEqual(unrelated.read_text(),"existing")


if __name__=="__main__": unittest.main()
