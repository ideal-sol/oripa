import copy
from contextlib import ExitStack
import importlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import uuid

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[2] / "scripts/ops"), *sys.path]):
    settings = importlib.import_module("old_test_api_env")

LINK = "V2_STRIPE_LINK_ENABLED"


def change(before, after, key=LINK):
    return settings.approval({"service": "api", "classification": "ordinary-application-setting",
                              "changes": {key: {"before": before, "after": after}}})


class ApplicationSettingsTests(unittest.TestCase):
    def test_add_update_restore_and_unrelated_bytes(self):
        raw = b"# retained\r\nOTHER=keep\r\n"
        original = raw
        for before, after in [(None, "true"), ("true", "false"), ("false", "true"), ("true", None)]:
            raw = settings.edited(raw, change(before, after))
            self.assertTrue(raw.startswith(original))
        self.assertEqual(raw, original)
        self.assertIn(b"FEATURE_CARD_DENSITY=2", settings.edited(raw, change(None, "2", "FEATURE_CARD_DENSITY")))

    def test_unenrolled_or_privileged_input_is_refused(self):
        for key in ("LD_PRELOAD", "DB_HOST", "FEATURE_AUTH_DISABLED", "V2_PAYMENT_CREDIT_CARD_PROVIDER",
                    "V2_STRIPE_MODE", "V2_CALLBACK_URL", "V2_STRIPE_SECRET_KEY", "V2_SECURITY_GATE"):
            with self.subTest(key=key), self.assertRaises(settings.simple.Hold):
                change(None, "true", key)
        for record in (None, {"service": "admin"}, {"service": "api", "changes": {}}):
            with self.assertRaises(settings.simple.Hold):
                settings.approval(record)
        for value in ("a\nOTHER=yes", "\u0024{PATH}", "https://example.invalid"):
            with self.assertRaises(settings.simple.Hold):
                change(None, value)
        with self.assertRaises(settings.simple.Hold):
            settings.edited(b"FEATURE_A=true\nFEATURE_A=true\n", change("true", None, "FEATURE_A"))
        with self.assertRaises(settings.simple.Hold):
            settings.edited(b"OTHER='multiline\nFEATURE_A=true\n", change("true", None, "FEATURE_A"))

    def test_network_recovery_requires_exact_configuration(self):
        api = {"Id": "old", "NetworkSettings": {"Networks": {"fixture_v2_private": {"NetworkID": "p"}}}}
        plan = {"old_id": "old", "before": "before", "after": {"configuration": "after"},
                "egress": ["fixture_v2_api_egress", "e"]}
        with patch.object(settings.host, "stable_container", return_value="before"):
            virtual = settings.complete_network(api, plan)
            self.assertEqual(virtual["NetworkSettings"]["Networks"]["fixture_v2_api_egress"]["NetworkID"], "e")
            with self.assertRaises(settings.simple.Hold):
                settings.complete_network(dict(api, Id="unknown"), plan)

    def test_projection_rejects_other_compose_or_effective_env_changes(self):
        selection = change(None, "true")
        old = {"services": {"test-api": {"image": "fixture", "environment": {"OTHER": "keep"}}}}
        current = {"Image": "fixture", "Config": {"Env": ["OTHER=keep"]}}
        for drift in ("compose", "image"):
            model = copy.deepcopy(old)
            model["services"]["test-api"]["environment"][LINK] = "true"
            if drift == "compose":
                model["services"]["other"] = {"image": "unapproved"}
            with tempfile.TemporaryDirectory() as tmp, ExitStack() as mocks:
                folder = Path(tmp)
                mocks.enter_context(patch.object(settings.canonical, "compose", return_value=([], {})))
                mocks.enter_context(patch.object(settings.host, "checked_file", return_value=settings.overlay({}, selection)))
                mocks.enter_context(patch.object(settings.canonical, "decoded", side_effect=[
                    old, model, [{"Config": {"Env": ["FEATURE_OTHER=unexpected"]}}]]))
                with self.assertRaisesRegex(settings.simple.Hold, "scope_changed"):
                    settings.project(current, selection, folder)

    def test_changed_base_digest_stops_before_overlay_or_write(self):
        original = b"FEATURE_OTHER=keep\n"
        selection = change(None, "true")
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as mocks:
            folder = Path(tmp)
            path = folder / "fixture.env"
            path.write_bytes(original)
            current = {"Config": {"Labels": {"com.docker.compose.project.environment_file": str(path)}}}
            mocks.enter_context(patch.object(settings.canonical, "compose", return_value=([], {})))
            mocks.enter_context(patch.object(settings.canonical, "decoded", return_value={}))
            mocks.enter_context(patch.object(settings.host, "checked_file", side_effect=lambda p, *a: p.read_bytes()))
            preview = mocks.enter_context(patch.object(settings, "preview_config", return_value=b"changed"))
            desired = settings.edited(original, selection)
            plan = {"env_after": settings.fingerprint(desired), "compose": settings.fingerprint(b"original")}
            with self.assertRaisesRegex(settings.simple.Hold, "api_env_write_changes_base_compose"):
                settings.project(current, selection, folder, prewrite=plan)
            preview.assert_called_once_with([], {}, path, desired)
            self.assertEqual(path.read_bytes(), original)

    @unittest.skipUnless(os.environ.get("OLD_TEST_ISOLATED_IMAGE"), "requires a local admitted API fixture image")
    def test_unset_existing_compose_input_is_refused_before_publication(self):
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as checks:
            folder = Path(tmp)
            env_file = folder / "fixture.env"
            original = b"FEATURE_OTHER=keep\n"
            env_file.write_bytes(original)
            base = folder / "base.json"
            api = {"Config": {"Env": [], "Labels": {"com.docker.compose.project": "env-preview-fixture",
                   "com.docker.compose.project.config_files": str(base),
                   "com.docker.compose.project.environment_file": str(env_file)}}}
            checks.enter_context(patch.object(settings.host, "checked_file", side_effect=lambda p, *args: p.read_bytes()))
            publication = checks.enter_context(patch.object(settings, "replace_private"))
            changes = change(None, "true")
            new = settings.edited(original, changes)
            for fields in ({"environment": [LINK]}, {"env_file": [str(env_file)]}):
                with self.subTest(fields=fields):
                    base.write_text(json.dumps({"services": {"test-api": {"image": "fixture", **fields}}}))
                    command, env = settings.canonical.compose(api)
                    before = settings.canonical.run(command + ["config", "--format", "json"], environment=env)
                    binding = {"compose": settings.fingerprint(before), "env_after": settings.fingerprint(new)}
                    with self.assertRaisesRegex(settings.simple.Hold, "api_env_write_changes_base_compose"):
                        settings.project(api, changes, folder, prewrite=binding)
                    self.assertEqual(env_file.read_bytes(), original)
                    self.assertEqual(settings.canonical.run(command + ["config", "--format", "json"], environment=env),
                                     before)
                    publication.assert_not_called()

    @unittest.skipUnless(os.environ.get("OLD_TEST_ISOLATED_IMAGE"), "requires a local admitted API fixture image")
    def test_isolated_compose_and_laravel_round_trip(self):
        image = os.environ["OLD_TEST_ISOLATED_IMAGE"]
        self.assertRegex(image, r"^sha256:[a-f0-9]{64}$")
        project = "settings-fixture-" + uuid.uuid4().hex[:12]

        def docker(argv, env=None):
            result = subprocess.run(argv, env=env, capture_output=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))
            return result.stdout

        with tempfile.TemporaryDirectory() as tmp, ExitStack() as cleanup:
            folder = Path(tmp)
            cleanup.enter_context(patch.object(settings.simple, "SESSIONS", folder))
            base = folder / "base.json"
            env_file = folder / "fixture.env"
            original = b"FEATURE_OTHER=keep\n"
            env_file.write_bytes(original)
            base.write_text(json.dumps({"services": {"test-api": {"image": image,
                "entrypoint": ["sleep", "600"], "stop_grace_period": "1s", "environment": {"FEATURE_OTHER": "keep"},
                "healthcheck": {"disable": True}}}, "networks": {"default": {"internal": True,
                "ipam": {"config": [{"subnet": "198.18.%d.0/28" % int(project[-2:], 16)}]}}}}))
            cmd = ["docker", "compose", "-p", project, "--env-file", str(env_file), "-f", str(base)]
            cleanup.callback(docker, cmd + ["down", "--timeout", "1"])
            # Private fixture network with no host ports, site credentials or host mounts.
            docker(cmd + ["up", "-d", "--no-deps", "--no-build", "--pull", "never", "test-api"])
            cleanup.enter_context(patch.object(settings.host, "checked_file", side_effect=lambda p, *a: p.read_bytes()))

            def live():
                identifier = docker(cmd + ["ps", "-q", "test-api"]).decode().strip()
                current, = json.loads(docker(["docker", "inspect", identifier]))
                self.assertEqual(current["Config"]["Labels"]["com.docker.compose.project"], project)
                return current

            transitions = [(None, "true"), ("true", "false"), ("false", "true"), ("true", None)]
            for index, (before, after) in enumerate(transitions):
                prior = live()
                selection = change(before, after)
                session = folder / ("FIXTURE-" + str(index + 1))
                session.mkdir()
                (session / settings.OVERLAY).write_bytes(settings.overlay(settings.layers(prior)[2], selection))
                raw = env_file.read_bytes()
                new = settings.edited(raw, selection)
                base_cmd, base_env = settings.canonical.compose(prior)
                config = base_cmd + ["config", "--format", "json"]
                baseline = settings.canonical.run(config, environment=base_env)
                plan = {"env_before": settings.fingerprint(raw), "env_after": settings.fingerprint(new),
                        "phase": selection, "compose": settings.fingerprint(baseline)}
                command, env, bound = settings.project(prior, selection, session, prewrite=plan)
                settings.publish(prior, plan, lambda: None)
                self.assertEqual(settings.canonical.run(config, environment=base_env), baseline)
                self.assertEqual(settings.project(prior, selection, session, prewrite=plan)[2], bound)
                settings.publish(prior, plan, lambda: None)  # Interrupted after file publication.
                docker(command + ["up", "-d", "--no-build", "--no-deps", "--pull", "never", "test-api"], env)
                current = live()
                self.assertNotEqual(prior["Id"], current["Id"])
                self.assertEqual(current["Image"], image)
                self.assertEqual(settings.host.stable_container(current), bound["configuration"])
                # Same normalized Compose and ENV checks used by an ordinary image release.
                with patch.object(settings.simple, "trusted"):
                    settings.host.compose_binding(current, bound)
                current_env = dict(item.split("=", 1) for item in current["Config"]["Env"])
                observed = copy.copy(current_env)
                self.assertEqual(observed.pop(LINK, None), after)
                old_env = dict(item.split("=", 1) for item in prior["Config"]["Env"])
                old_env.pop(LINK, None)
                self.assertEqual(observed, old_env)
                settings.canonical.Deployment({}, session).check_image_environment("api", image, current_env, current)
                php = ('require "vendor/autoload.php"; $app=require "bootstrap/app.php"; '
                       '$app->make(Illuminate\\Contracts\\Console\\Kernel::class)->bootstrap(); '
                       'echo json_encode(config("v2_stripe.link_enabled"));')
                self.assertEqual(json.loads(docker(["docker", "exec", current["Id"], "php", "-r", php])),
                                 after == "true")
            self.assertEqual(env_file.read_bytes(), original)
