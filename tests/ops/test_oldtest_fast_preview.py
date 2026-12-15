import fcntl
import importlib.machinery
import importlib.util
import json
import os
import runpy
from pathlib import Path
import sys
import subprocess
import tempfile
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[2] / "scripts/ops/fast_preview/oldtest-fast-deploy"
loader = importlib.machinery.SourceFileLoader("fast_preview", str(SCRIPT))
preview = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(preview)


class FastPreviewTest(unittest.TestCase):
    def setUp(self):
        original_umask = os.umask(0o027)
        self.addCleanup(os.umask, original_umask)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.state = Path(temp.name)
        for name, value in (("STATE", self.state), ("config", lambda: {})):
            self.enter_patch(patch.object(preview, name, value))
        self.enter_patch(patch.object(preview, "browser_probe"))
        self.discarded = self.enter_patch(patch.object(preview, "discard"))

    def enter_patch(self, obj):
        self.addCleanup(obj.stop)
        return obj.start()

    def deploy(self, *targets):
        with patch.object(sys, "argv", ["oldtest-fast-deploy", *targets]):
            preview.main()

    def current(self):
        return json.loads((self.state / "active/state.json").read_text())["current"]

    def test_failed_second_service_keeps_previous_routing(self):
        baseline = {"api": {"id": "1" * 20}}
        preview.publish(baseline, {})
        before = (self.state / "active").resolve()
        def start(cfg, service, args, ident):
            (self.state / ident).mkdir()
            if service == "admin":
                raise ValueError("build failed")
            return {"id": ident}
        with patch.object(preview, "candidate", start), self.assertRaises(ValueError):
            self.deploy("api", "admin")
        self.assertEqual((self.state / "active").resolve(), before)
        self.assertEqual(self.current(), baseline)
        self.assertEqual(self.discarded.call_count, 2)

    def test_ingress_failure_restores_previous_pair(self):
        baseline = {"admin": {"id": "1" * 20}}
        preview.publish(baseline, {})
        preview.browser_probe.side_effect = ValueError("HTTPS failed")
        with patch.object(preview, "candidate", return_value={"id": "2" * 20}), self.assertRaises(ValueError):
            self.deploy("admin")
        self.assertEqual(self.current(), baseline)

    def test_success_retains_other_services_and_rollback(self):
        baseline = {"api": {"id": "1" * 20}, "admin": {"id": "2" * 20}}
        preview.publish(baseline, {})
        with patch.object(preview, "candidate", return_value={"id": "3" * 20}):
            self.deploy("admin")
        self.assertEqual(self.current()["api"], baseline["api"])
        self.assertNotEqual(self.current()["admin"], baseline["admin"])
        self.deploy("rollback")
        self.assertEqual(self.current(), baseline)

    def test_interrupted_public_probe_restores_known_good_routing(self):
        baseline = {"api": {"id": "1" * 20}}
        preview.publish(baseline, {})
        (self.state / "before-probe").symlink_to((self.state / "active").resolve())
        preview.publish({"api": {"id": "2" * 20}}, baseline)
        self.deploy("status")
        self.assertEqual(self.current(), baseline)

    def test_simultaneous_deploy_is_rejected_before_build(self):
        with (self.state / "lock").open("w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            with patch.object(preview, "candidate") as start, self.assertRaises(BlockingIOError):
                self.deploy("api")
            start.assert_not_called()

    def test_worktree_branch_and_option_cannot_select_snapshot(self):
        for source in ["HEAD", "--all", "abc"]:
            with self.assertRaises(ValueError):
                preview.snapshot("git", source, (), "candidate", "/tmp")

    def test_only_unchanged_contract_inputs_can_reuse_vendored_packages(self):
        repo = self.state / "repo"
        subprocess.run(["git", "init", "--quiet", repo], check=True)
        git = ["git", "-C", str(repo), "-c", "user.name=Fixture", "-c", "user.email=test@example.invalid",
               "-c", "commit.gpgsign=false"]
        def commit(path, content):
            (repo / path).write_text(content)
            subprocess.run([*git, "add", path], check=True)
            subprocess.run([*git, "commit", "--quiet", "-m", "fixture"], check=True)
            return preview.output([*git, "rev-parse", "HEAD"])
        published = commit("contract", "published")
        css = commit("style.css", ".card { color: blue }")
        unpublished = commit("contract", "new operation")
        self.assertTrue(preview.same_inputs(str(repo / ".git"), published, css, ["contract"]))
        self.assertFalse(preview.same_inputs(str(repo / ".git"), published, unpublished, ["contract"]))

    def test_rejects_non_https_ready(self):
        preview.publish({"storefront": {"id": "1" * 20}}, {})
        with patch.object(preview, "output", side_effect=["401", "403"]), self.assertRaises(ValueError):
            browser_probe = self._original_probe
            browser_probe(["storefront"])

    def test_stale_public_generation_fails_health(self):
        preview.publish({"api": {"id": "1" * 20}}, {})
        with patch.object(preview, "output", side_effect=["401", "200", "{}"]), self.assertRaisesRegex(ValueError, "revision mismatch"):
            self._original_probe(["api"])

    _original_probe = staticmethod(preview.browser_probe)

    def test_formal_arm64_verifier_rejects_preview_receipt(self):
        verifier = runpy.run_path(str(SCRIPT.parents[1] / "preview_image_artifact.py"))
        preview.publish({"api": {"id": "1" * 20}}, {})
        route = self.state / "active"
        (route / "manifest.json").write_bytes((route / "state.json").read_bytes())
        with self.assertRaisesRegex(verifier["ArtifactError"], "manifest_schema_invalid"):
            verifier["verify_artifact"](route, task_id="OLDFAST-20261215", pr_number=790,
                                        source_sha="1" * 40, artifact_kind="production-candidate",
                                        architecture="arm64")


if __name__ == "__main__":
    unittest.main()
