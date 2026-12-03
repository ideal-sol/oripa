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
                              {}, {"Id": "new", "Image": "same"}, Mock())
            effect.assert_not_called()

    def test_same_image_monitor_rebind_requires_post_start_failure_and_healthy_successor(self):
        old, new, source = "b"*64, "c"*64, "a"*40
        image = "sha256:" + "d"*64
        monitor = "univapay-monitor"
        spec = {"kind": "identity"}
        settings = {"ordinary_timers": {"reader": "reader"}, "routes": "route", "worker_specs": {
            "d4": {"kind": "unit"}, "univapay-receipts": {"kind": "unit"}, monitor: spec}}
        release = {"targets": ["api"], "sources": {stripe.simple.PLATFORM: {"sha": source}}}
        plan = dict(old_id=old, image=image, sources=release["sources"])
        api = {"Id": new, "Image": image, "State": {"Running": True, "StartedAt": "2025-01-01T00:00:00Z"},
               "Config": {"Labels": {"org.opencontainers.image.revision": source}}}
        unit = dict(ActiveState="failed", SubState="failed", Result="exit-code", ExecMainCode="1", ExecMainStatus="1",
                    ExecMainExitTimestampMonotonic="100", InvocationID="first")
        later = dict(unit, InvocationID="next", ExecMainExitTimestampMonotonic="105")
        records = [{"MESSAGE": "UNIVAPAY_MONITOR=READ_ONLY_CHECK_FAILED", "__REALTIME_TIMESTAMP": "1760000000000000"}]
        reader = {"monitor_program": Mock(), "monitor_empty": Mock(return_value=True),
                  "monitor_state": Mock(return_value=unit),
                  "idle_oneshots": Mock(side_effect=stripe.simple.Hold("utc_monitor_no_structured_result"))}
        route = Mock()
        old_pin, new_pin = (old, image, source), (new, image, source)
        pins = {"d4": new, "univapay-receipts": new, monitor: old_pin}
        def replace(name, spec, expected, raw, prior, ready, guard):
            if prior != expected:
                ready()
                pins[name] = expected

        guard = Mock()
        with ExitStack() as stack:
            def stub(obj, attr, **kwargs):
                return stack.enter_context(patch.object(obj, attr, **kwargs))
            stub(stripe.host, "pinned", side_effect=lambda k: reader if k == "reader" else {"route": route})
            stub(stripe.worker, "replace_pin", side_effect=replace)
            stub(stripe.worker, "read_pin", side_effect=lambda s: (b"pin", pins[monitor] if s is spec else new))
            run = stub(stripe.host, "run", return_value=old.encode())
            evidence = stub(stripe.worker, "invocation_records", return_value=records)
            stub(stripe.worker.time, "monotonic_ns", return_value=110000)
            stub(stripe.simple, "http_health", return_value={})
            health = stub(stripe.simple, "health", return_value=True)
            def verify():
                stripe.rebind(settings, plan, release, api, guard)
            with self.assertRaisesRegex(stripe.simple.Hold, "old_container_present"):
                verify()
            run.return_value = b""
            health.return_value = False
            with self.assertRaisesRegex(stripe.simple.Hold, "api_not_ready"):
                verify()
            health.return_value = True
            with patch.dict(records[0], MESSAGE="unrelated"), self.assertRaisesRegex(stripe.simple.Hold, "result_unknown"):
                verify()
            self.assertEqual(pins[monitor], old_pin)
            # A read in the gap is insufficient. A subsequent timer invocation identifies the removed pin.
            early = [dict(records[0], __REALTIME_TIMESTAMP="1")]
            evidence.side_effect = [early, records]
            reader["monitor_state"].side_effect = [unit, later, later, later]
            verify()
            self.assertEqual(pins[monitor], new_pin)
            route.assert_called_with(release, "api", None, guard)
            verify()  # Already-rebound unit and identity pins are idempotent.

    def test_exception_entry_reconciles_publication_without_repeating_the_switch(self):
        self.reconcile("stripe-test-env")

    def test_application_entry_resumes_each_effect_once(self):
        self.reconcile("api-env")

    def reconcile(self, operation):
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
            stub(stripe.host, "stable_container", side_effect=lambda c: "before" if c["Id"] == "old" else "after")
            stub(stripe.host, "compose_binding", return_value="compose")
            stub(stripe, "project", return_value=([], {}, after))
            stub(stripe, "check_pins")
            rebind = stub(stripe, "rebind", side_effect=[OSError("pin interruption"), None])
            stub(stripe, "publish_switches")
            stub(stripe.host, "pinned", return_value={"idle_oneshots": Mock(), "route": Mock()})
            stub(stripe.simple, "Site")
            stub(stripe.simple, "health", return_value=True)
            stub(stripe.simple, "http_health")
            gate = stub(stripe.simple, "php_measurement", side_effect=RuntimeError("gate denied"))
            switch = stub(stripe.simple, "switch_service", side_effect=lambda *a, **k: api.update(Id="new"))
            if operation == "api-env":
                with patch.object(sys, "path", [str(Path(stripe.__file__).parent), *sys.path]):
                    app = importlib.import_module("old_test_api_env")
                changes = {"FEATURE_DENSITY": {"before": None, "after": "2"}}
                stripe.enroll_context.return_value = changes, release, asset, None
                env_file = root / "config.env"
                env_file.write_bytes(b"OTHER=keep\n")
                api["Config"]["Labels"].update({
                    "com.docker.compose.project": "fixture",
                    "com.docker.compose.project.environment_file": str(env_file),
                    "com.docker.compose.project.config_files": str(root / "base.json")})
                api["Config"]["Env"] = []
                def recreate(*args, **kwargs):
                    api["Id"] = "new"
                    api["Config"]["Labels"]["com.docker.compose.project.config_files"] = str(folder / app.OVERLAY)
                switch.side_effect = recreate
                api["NetworkSettings"] = {"Networks": {"fixture_v2_api_egress": {"NetworkID": "net"}}}
                stub(app, "worker_states", return_value={})
                stub(app, "project", return_value=([], {}, after))
            args = SimpleNamespace(session=session, prepare=True)
            stripe.entry(args, folder, operation)
            args.prepare = False
            with self.assertRaisesRegex(RuntimeError, "gate denied"):
                stripe.entry(args, folder, operation)
            switch.assert_not_called()
            gate.side_effect = lambda p, s, *a: dict(result="PASS", binding=s, measured=0,
                                                      expires=s["deadline"], receipt_digest="receipt")
            if operation == "api-env":
                with patch.object(stripe.simple, "switch_service", side_effect=OSError("after ENV write")):
                    with self.assertRaisesRegex(OSError, "after ENV write"):
                        stripe.entry(args, folder, operation)
                self.assertEqual(env_file.read_bytes(), b"OTHER=keep\nFEATURE_DENSITY=2\n")
                switch.assert_not_called()
            with self.assertRaisesRegex(OSError, "pin interruption"):
                stripe.entry(args, folder, operation)
            self.assertEqual(switch.call_count, 1)
            persist = stripe.simple.persist
            def crash(path, value):
                if path == adoption:
                    raise OSError("interrupted")
                persist(path, value)
            with patch.object(stripe.simple, "persist", side_effect=crash), self.assertRaises(OSError):
                stripe.entry(args, folder, operation)
            stripe.entry(args, folder, operation)
            stripe.entry(args, folder, operation)
            self.assertEqual(switch.call_count, 1)
            self.assertEqual(rebind.call_count, 2)
            self.assertEqual(json.loads((folder / "journal.json").read_bytes())["terminal"], "PASS")
            self.assertEqual(json.loads(adoption.read_bytes())["current_adoption"]["registry_sha256"],
                             stripe.fingerprint(registry.read_bytes()))
