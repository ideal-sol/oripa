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
from types import SimpleNamespace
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
        for name, value in (("STATE", self.state), ("config", lambda **kwargs: {})):
            self.enter_patch(patch.object(preview, name, value))
        self.enter_patch(patch.object(preview, "browser_probe"))
        (self.state / preview.MODE).touch()
        self.enter_patch(patch.object(preview, "FORMAL_LOCK", self.state / "formal"))
        preview.FORMAL_LOCK.touch()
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

    def test_switch_both_directions_and_failed_switch_preserves_routes(self):
        active = {name: {"id": str(i) * 20} for i, name in enumerate(preview.SERVICES)}
        preview.publish(active, {})
        self.enter_patch(patch.object(preview, "check_local"))
        with patch.object(preview, "verify_formal") as formal, patch.object(preview, "candidate") as build:
            self.deploy("formal")
            self.assertEqual(preview.mode(), "formal")
            with self.assertRaisesRegex(ValueError, "formal mode"):
                self.deploy("api")
            preview.browser_probe.side_effect = ValueError("unhealthy")
            with self.assertRaises(ValueError):
                self.deploy("fast")
            self.assertEqual(preview.mode(), "formal")
            preview.browser_probe.side_effect = None
            self.deploy("fast")
            formal.side_effect = ValueError("unhealthy")
            with self.assertRaises(ValueError):
                self.deploy("formal")
            self.assertEqual(preview.mode(), "fast")
            self.assertEqual(self.current(), active)
            build.assert_not_called()

    def test_formal_health_does_not_accept_anonymous_storefront_or_admin_basic(self):
        restricted = '401|formal|Basic realm="Restricted"'
        with patch.object(preview, "output", side_effect=[restricted, "200|formal|", restricted, "200", "200"]):
            preview.verify_formal()
        for responses in (["200|formal|"], [restricted, restricted]):
            with patch.object(preview, "output", side_effect=responses), self.assertRaises(ValueError):
                preview.verify_formal()

    def test_formal_switch_requires_storefront_before_and_after_basic_challenge(self):
        storefront = "http://127.0.0.1:3241/"
        api = "http://127.0.0.1:8621/api/health"
        restricted = '401|formal|Basic realm="Restricted"'
        for failure in ("before", "after", None):
            calls = []

            def probe(command):
                url = command[-1].split("?")[0]
                calls.append((preview.mode(), url))
                if url == storefront:
                    if failure == "before" and preview.mode() == "fast":
                        raise subprocess.CalledProcessError(7, command)
                    if failure == "after" and preview.mode() == "formal":
                        return "503"
                    return "200"
                if url == api:
                    return "200"
                if url == preview.ADMIN + "/login":
                    return "200|formal|"
                return restricted

            with self.subTest(failure=failure), patch.object(preview, "output", side_effect=probe):
                if failure == "before":
                    with self.assertRaises(subprocess.CalledProcessError):
                        self.deploy("formal")
                    self.assertEqual(calls, [("fast", api), ("fast", storefront)])
                elif failure == "after":
                    with self.assertRaisesRegex(ValueError, "formal Storefront unavailable"):
                        self.deploy("formal")
                else:
                    self.deploy("formal")
                if failure != "before":
                    self.assertEqual(calls, [("fast", api), ("fast", storefront),
                                             ("formal", preview.PUBLIC + "/api/v2/gachas"),
                                             ("formal", preview.ADMIN + "/login"),
                                             ("formal", preview.PUBLIC + "/"),
                                             ("formal", api), ("formal", storefront)])
                self.assertEqual(preview.mode(), "fast" if failure else "formal")
                self.assertFalse((self.state / "before-mode").exists())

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

    def test_pair_check_for_both_deploy_directions_and_rollback(self):
        repo = self.state / "repo"
        subprocess.run(["git", "init", "--quiet", repo], check=True)
        git = ["git", "-C", str(repo), "-c", "user.name=Fixture", "-c", "user.email=test@example.invalid",
               "-c", "commit.gpgsign=false"]
        def commit(path, content):
            file = repo / path
            file.parent.mkdir(exist_ok=True, parents=True)
            file.write_text(content)
            subprocess.run([*git, "add", path], check=True)
            subprocess.run([*git, "commit", "--quiet", "-m", "fixture"], check=True)
            return preview.output([*git, "rev-parse", "HEAD"])
        old = commit("openapi/public/openapi.yaml", "first")
        css = commit("apps/admin/src/style.css", "body {}")
        changed = commit("openapi/public/openapi.yaml", "second")
        cfg = {"platform_git": str(repo / ".git")}
        self.enter_patch(patch.object(preview, "config", return_value=cfg))
        baseline = {name: {"id": str(i) * 20, "platform": old}
                    for i, name in enumerate(("api", "storefront"), 1)}
        for target in ("api", "storefront"):
            with self.subTest(target=target):
                preview.publish(baseline, {})
                with patch.object(preview, "candidate") as build:
                    with self.assertRaisesRegex(ValueError, "deploy api storefront together"):
                        self.deploy("admin", target, "--platform", changed)
                    build.assert_not_called()
                    self.assertEqual(self.current(), baseline)
                    build.return_value = {"id": "3" * 20, "platform": css}
                    self.deploy(target, "--platform", css)
                    self.assertEqual(self.current()[target]["platform"], css)
        broken = dict(baseline, api=dict(baseline["api"], platform=changed))
        preview.publish(baseline, broken)
        with self.assertRaisesRegex(ValueError, "deploy api storefront together"):
            self.deploy("rollback")
        self.assertEqual(self.current(), baseline)
        with patch.object(preview, "candidate", side_effect=lambda cfg, service, args, ident:
                          {"id": ident, "platform": args.platform}), patch.object(preview.subprocess, "run") as git_run:
            self.deploy("api", "storefront", "--platform", changed, "--storefront", css)
            self.deploy("storefront", "--platform", changed, "--storefront", css)
            git_run.assert_not_called()
        self.assertEqual({item["platform"] for item in self.current().values()}, {changed})

    def test_missing_peer_revision_requires_paired_update(self):
        with self.assertRaisesRegex(ValueError, "deploy api storefront together"):
            preview.check_contract_pair({}, {"storefront": None, "api": "a" * 40})

    def test_hot_css_uses_only_parked_service_and_recovers_interruption(self):
        repo = self.state / "repo"
        subprocess.run(["git", "init", "--quiet", repo], check=True)
        git = ["git", "-C", str(repo), "-c", "user.name=Fixture", "-c", "user.email=test@example.invalid",
               "-c", "commit.gpgsign=false"]
        css = repo / "src/style.css"
        css.parent.mkdir()
        def commit(color):
            css.write_text("body {color:" + color + "}")
            subprocess.run([*git, "add", "src/style.css"], check=True)
            subprocess.run([*git, "commit", "--quiet", "-m", "style"], check=True)
            return preview.output([*git, "rev-parse", "HEAD"])
        old, new = commit("red"), commit("blue")
        cfg = {"storefront_git": str(repo / ".git")}
        args = SimpleNamespace(mode="dev", platform="a" * 40, storefront=new, storefront_page="/")
        parked = {"storefront": {"id": "1" * 20, "platform": args.platform, "storefront": old, "mode": "dev"}}
        serving = {"storefront": dict(parked["storefront"], id="2" * 20)}
        preview.publish(serving, parked)
        with patch.object(preview, "stylesheet_digest", side_effect=["red", "blue", "red"]), patch.object(preview, "replace_style") as write:
            self.assertIsNone(preview.warm_style(cfg, "storefront", args, serving, serving))
            result = preview.warm_style(cfg, "storefront", args, serving, parked)
            self.assertEqual(result["storefront"], new)
            self.assertEqual(result["update"], "hot-css")
            self.assertEqual(self.current(), serving)
            preview.recover_style(cfg)
            self.assertEqual([call.args[1] for call in write.call_args_list], [new, old])
            self.assertTrue(all(call.args[3] == parked["storefront"]["id"] for call in write.call_args_list))

    def test_rejects_non_https_ready(self):
        preview.publish({"storefront": {"id": "1" * 20}}, {})
        with patch.object(preview, "output", side_effect=['401|fast|Basic realm="Restricted"', "403"]), self.assertRaises(ValueError):
            browser_probe = self._original_probe
            browser_probe(["storefront"])

    def test_stale_public_generation_fails_health(self):
        preview.publish({"api": {"id": "1" * 20}}, {})
        challenge = '401|fast|Basic realm="Restricted"'
        with patch.object(preview, "output", side_effect=[challenge, "200 fast", challenge, "{}"]), self.assertRaisesRegex(ValueError, "revision mismatch"):
            self._original_probe(["api"])

    def test_authenticated_cache_leak_restores_previous_generation(self):
        preview.publish({"api": {"id": "1" * 20}}, {})
        with patch.object(preview, "output", side_effect=['401|fast|Basic realm="Restricted"', "200 fast", "200"]), self.assertRaisesRegex(ValueError, "cache"):
            self._original_probe(["api"])

    def test_admin_checks_login_without_basic_and_protected_revision(self):
        current = {"admin": {"id": "1" * 20}}
        preview.publish(current, {})
        with patch.object(preview, "output", side_effect=["200|fast|", json.dumps(current)]) as output:
            self._original_probe(["admin"])
        login, revision = [call.args[0] for call in output.call_args_list]
        self.assertTrue(login[-1].startswith(preview.ADMIN + "/login?"))
        self.assertNotIn("--netrc-file", login)
        self.assertTrue(revision[-1].startswith(preview.PUBLIC + "/_oldfast/revision?"))
        self.assertIn("--netrc-file", revision)
        self.assertIn("X-Oldfast-Probe: 1", revision)
        for response in ("401|fast|Basic", "200|formal|", "200|fast|Basic", "503|fast|"):
            with patch.object(preview, "output", return_value=response), self.assertRaisesRegex(ValueError, "admin"):
                self._original_probe(["admin"])
        with patch.object(preview, "output", side_effect=["200|fast|", "{}"]), self.assertRaisesRegex(ValueError, "revision mismatch"):
            self._original_probe(["admin"])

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
