import copy
from contextlib import ExitStack, nullcontext
import importlib
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

# The installed standalone entry imports its sibling modules by name.
with patch.object(sys, "path", [str(Path(__file__).resolve().parents[2] / "scripts/ops"), *sys.path]):
    stripe = importlib.import_module("old_test_stripe_env")


class StripeExceptionTests(unittest.TestCase):
    def setUp(self):
        self.before = {stripe.PROVIDER: "univapay", "OTHER_SETTING": "original"}
        self.initial = {**self.before, stripe.MODE: "test", stripe.WORKER: "false",
                        stripe.SECRET: "rk_" + "test_demo", stripe.PUBLIC: "pk_" + "test_demo",
                        stripe.WEBHOOK: "whsec_" + "demo"}

    def test_all_phases_and_bounded_stop(self):
        workers = dict(self.initial, **{stripe.WORKER: "true"})
        active = dict(workers, **{stripe.PROVIDER: "stripe"})
        transitions = [("initial", self.before, self.initial), ("workers", self.initial, workers),
                       ("provider", workers, active), ("stop-new", active, workers)]
        for phase, old, new in transitions:
            with self.subTest(phase=phase):
                stripe.validate(phase, old, new)
                with self.assertRaises(stripe.simple.Hold):
                    stripe.validate(phase, old, dict(new, OTHER_SETTING="changed"))
        with self.assertRaises(stripe.simple.Hold):
            stripe.validate("provider", self.initial, active)
        with self.assertRaises(stripe.simple.Hold):
            stripe.validate("initial", self.initial, self.initial)
        with self.assertRaises(stripe.simple.Hold):
            stripe.validate("workers", self.initial, dict(workers, **{stripe.SECRET: "rk_" + "test_rotated"}))

    def test_test_mode_and_file_references_only(self):
        for key, value in [(stripe.MODE, "live"), (stripe.SECRET, "sk_" + "test_test"),
                           (stripe.PUBLIC, "pk_" + "live_test"), (stripe.WEBHOOK, "")]:
            with self.subTest(key=key), self.assertRaises(stripe.simple.Hold):
                stripe.validate("initial", self.before, dict(self.initial, **{key: value}))
        for phase in stripe.PHASES:
            env = stripe.override(phase)["services"]["test-api"]["environment"]
            self.assertEqual(set(env), stripe.KEYS)
            self.assertTrue(all(env[key] == "${" + key + ":?required}" for key in stripe.KEYS))

    def test_switch_file_preserves_other_bytes_and_rejects_duplicate_or_unknown_values(self):
        old = b"# comment\nOTHER=abc\nV2_STRIPE_WORKER_ENABLED=false\nV2_PAYMENT_CREDIT_CARD_PROVIDER=univapay\n"
        enabled = stripe.switch_values(old, "workers")
        self.assertEqual(enabled, old.replace(b"=false", b"=true"))
        self.assertEqual(stripe.switch_values(enabled, "workers"), enabled)
        for invalid in (old + b"V2_STRIPE_WORKER_ENABLED=false\n", old.replace(b"=false", b"=unexpected")):
            with self.assertRaises(stripe.simple.Hold):
                stripe.switch_values(invalid, "workers")

    def test_projection_checks_the_entire_compose_model_and_image_environment(self):
        container = {"Name": "/" + stripe.canonical.API, "Image": "example", "Config": {
            "Env": [k + "=" + v for k, v in self.before.items()],
            "Labels": {"com.docker.compose.service": "test-api",
                       "com.docker.compose.project.environment_file": "/private/old-test.env"}}}
        old_model = {"services": {"test-api": {"image": "example", "environment": self.before}}}
        new_model = copy.deepcopy(old_model)
        new_model["services"]["test-api"]["environment"] = self.initial
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            for drift in (False, True):
                model = copy.deepcopy(new_model)
                if drift:
                    model["services"]["test-api"]["privileged"] = True
                settings = b"V2_STRIPE_WORKER_ENABLED=false\nV2_PAYMENT_CREDIT_CARD_PROVIDER=univapay\n"
                with patch.object(stripe, "read", return_value=stripe.override("initial")), \
                        patch.object(stripe.host, "checked_file", return_value=settings), \
                        patch.object(stripe.host, "stable_container", return_value="configuration"), \
                        patch.object(stripe.canonical, "compose", return_value=(["compose"], {stripe.SECRET: "stale"})), \
                        patch.object(stripe.canonical, "decoded", side_effect=[
                            old_model, model, [{"Config": {"Env": []}}]]):
                    if drift:
                        with self.assertRaisesRegex(stripe.simple.Hold, "compose_scope"):
                            stripe.project(container, "initial", folder)
                    else:
                        _, env, after = stripe.project(container, "initial", folder)
                        self.assertEqual(env[stripe.SECRET], self.initial[stripe.SECRET])
                        self.assertTrue(after["compose"].startswith("sha256:"))

    def test_unenrolled_or_wrong_site_cannot_prepare(self):
        profile = {"environment": "old-test", "site": {"machine": "wrong"}}
        with patch.object(Path, "read_bytes", return_value=b"machine"):
            with self.assertRaisesRegex(stripe.simple.Hold, "wrong_site"):
                stripe.enroll_context(profile, "EXAMPLE")
            profile["site"]["machine"] = stripe.hashlib.sha256(b"machine").hexdigest()
            with self.assertRaisesRegex(stripe.simple.Hold, "not_enrolled"):
                stripe.enroll_context(profile, "EXAMPLE")

    def test_unknown_pin_stops_before_effect(self):
        settings = {"ordinary_timers": {"reader": {}}, "worker_specs": {"d4": {"kind": "unit"}}}
        with patch.object(stripe.host, "pinned", return_value={}), \
                patch.object(stripe.worker, "read_pin", return_value=(b"unit", "unknown")), \
                patch.object(stripe.worker, "replace_pin") as effect:
            with self.assertRaisesRegex(stripe.simple.Hold, "reference_unknown"):
                stripe.rebind(settings, {"sources": {stripe.simple.PLATFORM: {"sha": "src"}}, "old_id": "old"},
                              {"Id": "new", "Image": "same"}, Mock())
            effect.assert_not_called()

    def test_exception_entry_reconciles_publication_without_repeating_the_switch(self):
        with tempfile.TemporaryDirectory() as temp, ExitStack() as stack:
            root = Path(temp)
            session = "EXAMPLE-1"
            folder = root / session
            folder.mkdir()
            after = {"configuration": "after", "compose": "new-compose"}
            reg = {"site": {"containers": {"api": {"name": "api", "configuration": "before"}},
                            "ordinary_timers": {"reader": {}}, "routes": {}}}
            registry = root / "registry.json"
            adoption = root / "adoption.json"
            stripe.simple.persist(registry, reg)
            stripe.simple.persist(adoption, {"current_adoption": {
                "registry_sha256": stripe.fingerprint(registry.read_bytes())}})
            source = "a" * 40
            release = {"sources": {stripe.simple.PLATFORM: {"sha": source}}, "contract": "contract", "workers": {}}
            asset = {"source": source, "artifact_id": 1, "identity": "image", "artifact_digest": "artifact"}
            api = {"Name": "/api", "Id": "old", "Image": "image", "State": {"Running": True},
                   "Config": {"Labels": {"org.opencontainers.image.revision": source}}}
            probe = Mock(return_value=True)
            def stub(obj, attr, **values):
                return stack.enter_context(patch.object(obj, attr, **values))
            stack.enter_context(patch.object(stripe.simple, "BINDINGS", registry))
            stack.enter_context(patch.object(stripe.simple, "SESSIONS", root))
            stub(stripe.simple, "runtime_lock", side_effect=lambda *a, **k: nullcontext(lambda: None))
            stub(stripe.simple, "canonical_idle")
            stub(stripe.host, "checked_file", side_effect=lambda path, private=False: path.read_bytes())
            stub(stripe, "enroll_context", return_value=("initial", release, asset, {"ready": probe}))
            stub(stripe.canonical, "inspect", return_value=api)
            stub(stripe.host, "container", return_value=api)
            stub(stripe.host, "stable_container", return_value="before")
            stub(stripe.host, "compose_binding", return_value="compose")
            stub(stripe, "project", return_value=([], {}, after))
            stub(stripe, "check_pins")
            stub(stripe, "rebind")
            stub(stripe, "publish_switches")
            stub(stripe.host, "pinned", return_value={"idle_oneshots": Mock(), "route": Mock()})
            stub(stripe.simple, "Site")
            stub(stripe.simple, "health", return_value=True)
            stub(stripe.simple, "http_health")
            gate = stub(stripe.simple, "php_measurement", side_effect=RuntimeError("gate denied"))
            switch = stub(stripe.simple, "switch_service", side_effect=lambda *a, **k: api.update(Id="new"))
            args = SimpleNamespace(session=session, prepare=True)
            stripe.entry(args, folder)
            args.prepare = False
            with self.assertRaisesRegex(RuntimeError, "gate denied"):
                stripe.entry(args, folder)
            switch.assert_not_called()
            gate.side_effect = lambda p, s, *a: dict(result="PASS", binding=s, measured=0,
                                                      expires=s["deadline"], receipt_digest="receipt")
            persist = stripe.simple.persist
            def crash(path, value):
                if path == adoption:
                    raise OSError("interrupted")
                persist(path, value)
            with patch.object(stripe.simple, "persist", side_effect=crash), self.assertRaises(OSError):
                stripe.entry(args, folder)
            stripe.entry(args, folder)
            stripe.entry(args, folder)
            self.assertEqual(switch.call_count, 1)
            self.assertEqual(json.loads((folder / "journal.json").read_bytes())["terminal"], "PASS")
            self.assertEqual(json.loads(adoption.read_bytes())["current_adoption"]["registry_sha256"],
                             stripe.fingerprint(registry.read_bytes()))
