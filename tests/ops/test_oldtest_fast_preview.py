import fcntl
import importlib.machinery
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[2] / "scripts/ops/fast_preview/oldtest-fast-deploy"
loader = importlib.machinery.SourceFileLoader("fast_preview", str(SCRIPT))
preview = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(preview)


class FastPreviewTest(unittest.TestCase):
    def setUp(self):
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

    def test_rejects_non_https_ready(self):
        with patch.object(preview, "output", side_effect=["401", "403"]), self.assertRaises(ValueError):
            browser_probe = self._original_probe
            browser_probe(["storefront"])

    _original_probe = staticmethod(preview.browser_probe)


if __name__ == "__main__":
    unittest.main()
