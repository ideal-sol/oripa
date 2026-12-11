import contextlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/ops"))
import old_test_admin_measure as admin
import old_test_simple as simple
import old_test_simple_build as build
import old_test_worker_host as workers


class HostBindingsTest(unittest.TestCase):
    def test_scheduled_window_tracks_api_incarnation_and_pin_replacement(self):
        from tests.ops.test_old_test_simple import Fixture, image, NEW, SHA
        names = simple.PIN_ACCEPTANCE
        plan = Fixture(["api"], active=names).plan
        api = {"Image": NEW, "Id": "c"*64, "State": {"Running": True, "StartedAt": "one"},
               "Config": {"Labels": {"org.opencontainers.image.revision": SHA}}}
        with tempfile.TemporaryDirectory() as directory, contextlib.ExitStack() as stack:
            pin = Path(directory) / "pin"
            pin.touch()
            settings = {"worker_specs": {w: {"file": str(pin)} for w in names}}
            for obj, name, val in [(workers.host, "approved", (pin.parent, {"expires": 100})),
                                   (workers.host, "config", settings), (workers.host, "container", api),
                                   (workers.host, "cached", image("api")), (simple, "trusted", None)]:
                stack.enter_context(patch.object(obj, name, return_value=val))
            def generation():
                return workers.scheduled_runtime(plan, names, lambda: None)
            first = generation()
            self.assertEqual(first, generation())
            other = pin.with_name("replacement")
            other.touch()
            other.replace(pin)
            replaced = generation()
            self.assertNotEqual(first, replaced)
            api["State"]["StartedAt"] = "two"
            self.assertNotEqual(replaced, generation())
            api["Config"]["Labels"]["org.opencontainers.image.revision"] = "f"*40
            with self.assertRaisesRegex(simple.Hold, "selected_api_image"):
                generation()

    def test_monitor_reconciliation_requires_missing_previous_container_and_accepted_api(self):
        from tests.ops.test_old_test_simple import Fixture, OLD, NEW, SHA, image
        host = workers.host
        plan = Fixture(["api"], active=["univapay-monitor"]).plan
        plan["ordinary_policy"] = OLD
        previous = ("b" * 64, OLD, "a" * 40)
        journal = {"completed": {"switch/api": "PASS"}, "results": {"api": "PASS"}, "assets": {"api": image("api")}}
        files = {"journal.json": journal, "previous-pins.json": {"univapay-monitor": previous, "d4": previous[0]}}
        unit = dict(ActiveState="failed", SubState="failed", Result="exit-code", ExecMainCode="1", ExecMainStatus="1",
                    ExecMainExitTimestampMonotonic="100")
        reader = {"monitor_state": Mock(return_value=unit), "monitor_empty": Mock(return_value=True),
                  "monitor_program": Mock(), "idle_oneshots": Mock(side_effect=simple.Hold("utc_monitor_no_structured_result"))}
        settings = {"ordinary_timers": {"reader": "reader"}, "routes": "route",
                    "worker_specs": {"univapay-monitor": {"kind": "identity"}}}
        api = {"Id": "c"*64, "Image": NEW, "State": {"Running": True, "StartedAt": "2025-01-01T00:00:00.000000000Z"},
               "Config": {"Labels": {"org.opencontainers.image.revision": SHA}}}
        records = [{"MESSAGE": "UNIVAPAY_MONITOR=READ_ONLY_CHECK_FAILED", "__REALTIME_TIMESTAMP": "1760000000000000"}]
        with contextlib.ExitStack() as stack:
            def stub(obj, name, **kwargs):
                return stack.enter_context(patch.object(obj, name, **kwargs))
            stub(host, "pinned", side_effect=lambda key: reader if key == "reader" else {"route": Mock()})
            stub(host, "approved", return_value=(Path("/synthetic"), {}))
            stub(host, "checked_file", side_effect=lambda path, private: json.dumps(files[path.name]).encode())
            stub(host, "container", return_value=api)
            stub(workers, "read_pin", return_value=(b"", previous))
            run = stub(host, "run", side_effect=lambda args: previous[2].encode() if "image" in args else b"")
            stub(workers, "invocation_records", return_value=records)
            stub(workers.time, "monotonic_ns", return_value=110000)
            stub(simple, "http_health", return_value={})
            health = stub(simple, "health", return_value=True)
            def verify():
                workers.monitor_preflight(plan, settings, lambda: None)
            verify()
            health.return_value = False
            with self.assertRaisesRegex(simple.Hold, "api_not_ready"):
                verify()
            health.return_value = True
            reader["monitor_empty"].return_value = False
            with self.assertRaisesRegex(simple.Hold, "not_idle"):
                verify()
            reader["monitor_empty"].return_value = True
            records[0]["MESSAGE"] = "unknown"
            with self.assertRaisesRegex(simple.Hold, "result_unknown"):
                verify()
            run.side_effect = lambda args: previous[2].encode() if "image" in args else previous[0].encode()
            with self.assertRaisesRegex(simple.Hold, "old_container_present"):
                verify()
            journal["results"]["api"] = "FAIL"
            with self.assertRaisesRegex(simple.Hold, "requires_accepted_api"):
                verify()

    def test_scheduled_acceptance_requires_post_switch_invocation_and_real_result(self):
        from tests.ops.test_old_test_simple import Fixture, image
        plan = Fixture(["api"], active=simple.PIN_ACCEPTANCE).plan
        fields = dict(Id="test.service", InvocationID="1"*32, ExecMainPID="12", ExecMainCode="1",
                      ExecMainStatus="0", Result="success", ActiveState="inactive",
                      ExecMainStartTimestampMonotonic="100", ExecMainExitTimestampMonotonic="102")
        settings = {"ordinary_timers": {"reader": "reader"}}
        spec = {"service": "test.service", "file": "/runner.py"}
        reader = {"monitor_program": Mock(), "monitor_state": Mock(return_value=fields),
                  "monitor_empty": Mock(return_value=True), "known_report": Mock(), "unique_keys": dict}
        with (patch.object(workers, "scope", return_value=(settings, spec)),
              patch.object(workers.host, "cached", return_value=image("api")),
              patch.object(workers, "observe", return_value="done"),
              patch.object(workers.host, "pinned", return_value=reader),
              patch.object(workers.host, "run", side_effect=lambda _: "\n".join(
                  k + "=" + v for k, v in fields.items()).encode()),
              patch.object(workers, "prop") as prop, patch.object(workers, "invocation_records") as records):
            def check(role, messages, since=99):
                records.return_value = [{"MESSAGE": m, "_BOOT_ID": "boot"} for m in messages]
                return workers.scheduled_result(plan, role, since, lambda: None)
            for role, mode in (("f2b-worker", "WORKER"), ("f2b-purge", "PURGE")):
                prop.side_effect = lambda _, key: {"Type": "oneshot", "User": "root", "ExecStart":
                    "{ path=/usr/bin/python3 ; argv[]=/usr/bin/python3 /runner.py " + mode.lower()
                    + " ; ignore_errors=no ;"}[key]
                good = ["F2B_AUTO=START_" + mode, "F2B_AUTO=PASS_" + mode]
                self.assertTrue(check(role, good))
                self.assertFalse(check(role, good, since=101))
                self.assertFalse(check(role, ["F2B_AUTO=BUSY_SKIPPED"]))
                with self.assertRaisesRegex(simple.Hold, "result_unknown"):
                    check(role, ["F2B_AUTO=TARGET_HOLD"])
            healthy = dict(pending=0, processing=0, checked_at="timestamp", stale_over_120s=0,
                           retries_ge3=0, failed=0, unresolved_new_payments_over_5m=0, settled_grant_invariant=True,
                           healthy=True, timer_active=True, service_failed=False, heartbeat_fresh=True)
            self.assertTrue(check("univapay-monitor", ["UNIVAPAY_MONITOR=" + json.dumps(healthy)]))
            with self.assertRaisesRegex(simple.Hold, "monitor_result_failed"):
                check("univapay-monitor", ["UNIVAPAY_MONITOR=READ_ONLY_CHECK_FAILED"])
            fields.update(Result="exit-code", ExecMainStatus="1")
            self.assertTrue(check("univapay-monitor", ["structured known warning"]))
            reader["known_report"].assert_called_once()
            reader["known_report"].side_effect = simple.Hold("unexpected_warning")
            with self.assertRaisesRegex(simple.Hold, "unexpected_warning"):
                check("univapay-monitor", ["unknown warning"])

    def test_enrolled_static_timer_pins_detect_drift_only_for_active_consumers(self):
        import old_test_bindings as bindings
        name = "prize-exchange"
        settings = {"ordinary_timers": {"reader": {}, "pins": {name: "static"}},
                    "worker_specs": {name: {}}, "containers": {"api": {"name": "test-api"}}}
        reader = Mock(return_value="static")
        with patch.object(bindings.host, "pinned", return_value={"exec_timer_pin": reader}):
            self.assertEqual(bindings.static_timer_pins(settings, {name: "active"}), {name: "static"})
            reader.return_value = "different"
            self.assertEqual(bindings.static_timer_pins(settings, {name: "inactive"}), {})
            with self.assertRaisesRegex(simple.Hold, "timer_definition_changed"):
                bindings.static_timer_pins(settings, {name: "active"})

    def test_independent_authority_reads_policy_and_bound_request_deadline(self):
        import old_test_host as host
        from tests.ops.test_old_test_simple import Fixture, OLD
        plan = Fixture(["admin"]).plan
        plan["ordinary_policy"] = OLD
        journal = dict(plan=simple.digest(plan), request_deadline=105)
        def read(path, private):
            self.assertIn(path.name, ("plan.json", "journal.json"))
            return json.dumps(plan if path.name == "plan.json" else journal).encode()
        with patch.object(host, "checked_file", side_effect=read), patch.object(host, "config"), \
                patch.object(simple, "ordinary_policy") as policy, patch.object(host.time, "time", return_value=100):
            _, window = host.approved(plan, lambda: None)
            self.assertEqual(window["expires"], 105)
            policy.assert_called_once_with(["admin"], OLD)
            journal["terminal"] = "Technical PASS"
            with self.assertRaisesRegex(simple.Hold, "ordinary_session_closed"):
                host.approved(plan, lambda: None)

    def test_cached_security_checks_nested_files(self):
        import hashlib
        import tempfile
        import old_test_php_authority as php

        with tempfile.TemporaryDirectory() as folder, patch.object(simple, "trusted"):
            root = Path(folder)
            file = root / "evidence"
            file.write_bytes(b"original")
            expected = hashlib.sha256(file.read_bytes()).hexdigest()
            ref = {"path": str(file), "sha256": expected}
            recipe = root / "recipe"
            recipe.write_text(json.dumps({"files": [ref]}))
            material = dict(artifact=dict(id=1, digest="verified", authority={"source_sha": "merged"},
                                          directory=folder, files={"evidence": expected}),
                            recipe=php.ref(recipe), gate=ref, policy=ref, evidence=[ref])
            item = dict(artifact_id=1, artifact_digest="verified", source="merged")
            php.verify_cached_material(material, item, lambda: None)
            file.write_bytes(b"different")
            with self.assertRaisesRegex(simple.Hold, "cached_security_file_changed"):
                php.verify_cached_material(material, item, lambda: None)
            file.unlink()
            with self.assertRaisesRegex(simple.Hold, "restore_missing_pinned"):
                php.verify_cached_material(material, item, lambda: None)

    def test_utc_sender_preserves_container_path_and_php_metadata(self):
        import tempfile
        import old_test_worker_lifecycle as lifecycle
        original = {"PATH": "/container/bin", "PHP_VERSION": "retained", "DB_TIMEZONE": "UTC"}
        old = {"Config": {"Env": [k + "=" + v for k, v in original.items()]}}
        image = {"Config": {"Env": ["PATH=/image/bin", "PHP_VERSION=from-image"]}}
        helper = {"PHP_METADATA": {"PHP_VERSION"}, "prepare_compose": Mock(return_value=["docker", "compose"])}
        settings = {"line_helper": {}, "database": {"source_repository": "/fixture"}}
        plan = {"sources": {"ideal-sol/oripa": {"sha": "a"*40}}}
        def decoded(cmd, environment=None):
            if cmd[1:3] == ["image", "inspect"]:
                return [image]
            overlay = json.loads(Path(cmd[cmd.index("-f")+1]).read_text())
            env = {"DB_TIMEZONE": "UTC"}
            for key, expression in overlay["services"]["line-delivery-worker"]["environment"].items():
                env[key] = environment[expression[2:].split("?")[0]]
            self.assertNotEqual(environment["PATH"], original["PATH"])
            return {"services": {"line-delivery-worker": {"environment": env}}}
        with tempfile.TemporaryDirectory() as directory, (
            patch.object(lifecycle.host, "pinned", return_value=helper)
        ), patch.object(lifecycle.host.canonical, "source_bytes", return_value=b"fixture"), (
            patch.object(lifecycle.host.canonical, "decoded", side_effect=decoded)
        ):
            command, _, _ = lifecycle.line_config(plan, settings, old, "pinned", Path(directory))
            self.assertEqual(Path(command[-1]).name, "line-launch.json")

    def test_scope_only_dispatch_input(self):
        plan = {
            "sources": {build.PLATFORM: {"pr": 21, "sha": "a" * 40}},
            "session": "TEST-COLD",
            "targets": ["admin"],
        }
        with patch.object(simple, "shape", return_value=(["admin"], ["admin"])):
            payload = build.build_inputs(plan, "admin")
            self.assertEqual(payload["ref"], "main")
            self.assertEqual(payload["inputs"]["simple_mode"], "admin-only")
            self.assertIn(simple.digest(plan), build.title(payload))
            with self.assertRaises(simple.Hold):
                build.build_inputs(plan, "api+admin")

    def test_run_and_artifact_reconciliation(self):
        payload = {
            "inputs": {
                "simple_plan": "sha256:" + "a" * 64,
                "simple_mode": "admin-only",
                "task_id": "TEST-COLD",
                "source_sha": "b" * 40,
            }
        }
        run = {
            "id": 44,
            "display_title": build.title(payload),
            "event": "workflow_dispatch",
            "path": simple.WORKFLOW,
            "head_branch": "main",
            "repository": {"full_name": build.PLATFORM},
            "run_attempt": 1,
            "actor": {"id": 7},
        }
        with patch.object(build, "read", return_value={"workflow_runs": [run]}):
            self.assertEqual(build.matching_run({}, 7, payload, lambda: None)["id"], 44)
        with patch.object(build, "read", side_effect=[{"workflow_runs": []}, {"artifacts": []}]):
            self.assertIsNone(build.matching_run({}, 7, payload, lambda: None))
        for key, value in [
            ("head_branch", "release"),
            ("event", "push"),
            ("run_attempt", 2),
            ("actor", {"id": 8}),
        ]:
            self.assertFalse(build.scoped_run(dict(run, **{key: value}), 7))
        with patch.object(build, "read", return_value={"workflow_runs": [run, run]}):
            with self.assertRaisesRegex(simple.Hold, "duplicate"):
                build.matching_run({}, 7, payload, lambda: None)

    def test_ambiguous_dispatch_is_never_repeated(self):
        payload = {"ref": "main", "inputs": {"simple_mode": "admin-only"}}
        data = dict(payload, workflow=simple.WORKFLOW)
        with (
            patch.object(build, "context", return_value=({}, {}, payload, None, {"attempted": True}, None)),
            patch.object(build.host, "pinned") as broker,
        ):
            build.ensure({}, "admin", data, lambda: None)
            broker.assert_not_called()
            self.assertEqual(build.status({}, "admin", lambda: None), "in-progress")

    def test_only_confirmed_dispatch_rejection_can_resume_once(self):
        rejected = {"rejected": "github_http_403", "attempts": 1}
        with patch.object(build, "context", return_value=({}, {}, {}, None, rejected, None)):
            self.assertEqual(build.status({}, "admin", lambda: None), "resumable")
            rejected["attempts"] = 2
            with self.assertRaisesRegex(simple.Hold, "still_rejected"):
                build.status({}, "admin", lambda: None)

    def test_rejected_dispatch_resumes_with_canonical_wire_inputs(self):
        plan = {
            "session": "TEST-COLD",
            "targets": ["admin"],
            "sources": {build.PLATFORM: {"pr": 21, "sha": "a" * 40}},
            "recipes": {"admin": "approved-recipe"},
        }
        with patch.object(simple, "shape", return_value=(["admin"], ["admin"])):
            payload = build.build_inputs(plan, "admin")
        record = {"payload": payload, "rejected": "github_http_422", "attempts": 1}
        post = Mock(return_value=(204, None))
        with (
            patch.object(build, "context", return_value=({}, {"dispatcher": {}}, payload, "marker", record, None)),
            patch.object(build.host, "cached", return_value=None),
            patch.object(build, "merged_source"),
            patch.object(build, "current_recipes", return_value=plan["recipes"]),
            patch.object(build.host, "pinned", return_value={"request": post}),
            patch.object(build.host, "approved"),
            patch.object(simple, "persist") as persist,
        ):
            build.ensure(plan, "admin", dict(payload, workflow=simple.WORKFLOW), lambda: None)
        persist.assert_called_once_with("marker", {"payload": payload, "attempted": True, "attempts": 2})
        self.assertIs(type(payload["inputs"]["pr_number"]), int)
        wire = dict(payload, inputs=dict(payload["inputs"], pr_number="21"))
        post.assert_called_once_with("POST", build.FLOW + "/dispatches", wire)

    def test_admin_recipe_requires_the_enrolled_base_in_both_stages(self):
        new = b"node:22.24.0-alpine3.24@sha256:c61d3350ca158f233d0089b94230c2225bbad04cf25d7c7b9f7dd1a113ff8a75"
        old = b"node:22.23.5-alpine@sha256:1314fb30ec37592d5845e5a160d522c0e680972aa534549940b8d73bde88481a"
        recipe = (Path(__file__).resolve().parents[2] / "apps/admin/Dockerfile").read_bytes()
        self.assertEqual(recipe.count(new), 2)
        admin.validate_recipe(recipe, "v22.24.0")
        admin.validate_recipe(recipe.replace(new, old), "v22.23.5")
        for wrong in (
            recipe.replace(new, old, 1),
            recipe.replace(new + b" AS production", old + b" AS production"),
            recipe.replace(b"alpine3.24@", b"alpine@"),
            recipe.replace(b"c61d3350", b"c61d3351"),
            recipe + b"\n  from scratch AS extra\n",
            recipe.replace(b"USER node", b"USER root"),
        ):
            with self.subTest(recipe=wrong), self.assertRaisesRegex(simple.Hold, "admin_recipe_baseline_changed"):
                admin.validate_recipe(wrong, "v22.24.0")
        for version in ("v22.23.5", "v22.24.1"):
            with self.assertRaisesRegex(simple.Hold, "admin_recipe_baseline_changed"):
                admin.validate_recipe(recipe, version)

    def test_admin_node_binding_uses_the_admitted_pair_and_canonical_env_check(self):
        from tests.ops.test_old_test_simple import Fixture, image, OLD, NEW, SHA
        host = admin.host
        item = image("admin")
        plan = Fixture(["admin"]).plan
        gate = {"node": "v22.24.0", "node_22_24_transition": {"source": SHA, "previous_image": OLD}}
        settings = {"admin_gate": gate, "containers": {"admin": {"compose": "registered"}}}
        live = {"State": {"Running": True}, "Id": "container", "Image": OLD,
                "Config": {"Env": ["NODE_VERSION=22.23.5", "KEEP=yes"]}}
        def binding():
            return host.service_switch(plan, "admin", item["identity"], lambda: None)
        with patch.object(host, "approved"), patch.object(host, "config", return_value=settings), \
                patch.object(host, "cached", return_value=item), patch.object(host, "cached_source", return_value=dict(item)) as admission, \
                patch.object(host, "container", return_value=live), patch.object(host, "compose_binding", return_value="compose"):
            spec = binding()
            deployment = host.canonical.Deployment(spec["admin_node_candidate"], Path("/unused"))
            env = {"NODE_VERSION": "22.24.0", "KEEP": "yes"}
            deployment.check_image_environment("admin", NEW, env, live)
            with self.assertRaisesRegex(host.canonical.Hold, "new_image_environment_changed"):
                deployment.check_image_environment("admin", NEW, dict(env, KEEP="drift"), live)
            for targets, files in ((["admin", "api"], []), (["admin"], ["migration"])):
                with patch.dict(plan, targets=targets, migration={"files": files}):
                    self.assertNotIn("admin_node_candidate", binding())
            with patch.dict(gate, node="v22.23.5"), self.assertRaisesRegex(simple.Hold, "destination_changed"):
                binding()
            with patch.dict(item, source="b"*40, revision="b"*40, identity=OLD, verified_local_identity=OLD), \
                    patch.dict(plan, previous={"admin": NEW}, sources={host.PLATFORM: {"sha": "b"*40}}), \
                    patch.dict(live, Image=NEW, Config={"Env": ["NODE_VERSION=22.24.0", "KEEP=yes"]}), \
                    patch.dict(gate, node="v22.23.5"):
                recovered = host.canonical.Deployment(binding()["admin_node_candidate"], Path("/unused"))
                recovered.check_image_environment("admin", OLD, dict(env, NODE_VERSION="22.23.5"), live)
            admission.return_value = None
            self.assertNotIn("admin_node_candidate", binding())
            admission.return_value = dict(item, verified_local_identity=OLD)
            with self.assertRaisesRegex(simple.Hold, "admin_node_admission_changed"):
                binding()

    def test_admin_successor_preserves_every_other_enrolled_setting(self):
        from tests.ops.test_old_test_simple import image, OLD, NEW, SHA
        host = admin.host
        cfg = {"Env": ["NODE_VERSION=22.23.5", "KEEP=yes"], "Labels": {"org.opencontainers.image.revision": SHA}}
        cur = {"Name": "/admin", "Image": OLD, "Config": cfg, "HostConfig": {}, "Mounts": [],
               "NetworkSettings": {"Networks": {}}}
        settings = {"admin_gate": {"node_22_24_transition": {"source": SHA, "previous_image": OLD}},
                    "containers": {"admin": {"name": "admin", "configuration": host.stable_container(cur)}}}
        with patch.object(host, "cached_source", return_value=image("admin")), patch.object(host.canonical, "inspect", return_value=cur):
            self.assertIs(host.container(settings, "admin"), cur)
            cur["Image"] = NEW
            cfg["Env"][0] = "NODE_VERSION=22.24.0"
            self.assertIs(host.container(settings, "admin"), cur)
            self.assertEqual(cfg["Env"][0], "NODE_VERSION=22.24.0")
            with patch.dict(cur, Image="sha256:" + "d"*64), self.assertRaisesRegex(simple.Hold, "configuration_changed"):
                host.container(settings, "admin")
            cfg["Env"][1] = "KEEP=drift"
            with self.assertRaisesRegex(simple.Hold, "configuration_changed"):
                host.container(settings, "admin")

    def test_scan_and_sbom(self):
        identity = "sha256:" + "a" * 64
        sha = "b" * 40
        scan = {
            "SchemaVersion": 2,
            "Metadata": {"ImageID": identity, "OS": {"Family": "alpine"}},
            "Results": [{}],
        }
        sbom = {
            "bomFormat": "CycloneDX",
            "components": [{}],
            "metadata": {
                "component": {
                    "properties": [
                        {"name": "aquasecurity:trivy:ImageID", "value": identity},
                        {"name": "aquasecurity:trivy:Labels:org.opencontainers.image.revision", "value": sha},
                    ]
                }
            },
        }
        admin.validate_reports(scan, sbom, identity, sha)
        with self.assertRaisesRegex(simple.Hold, "findings"):
            admin.validate_reports(
                dict(scan, Results=[{"Vulnerabilities": [{"Severity": "HIGH"}]}]), sbom, identity, sha
            )
        with self.assertRaisesRegex(simple.Hold, "identity"):
            admin.validate_reports(scan, sbom, identity, "d" * 40)

    def test_pins_retain_all_other_unit_bytes_and_monitor_settings(self):
        old = "a" * 64
        new = "b" * 64
        raw = ("ExecStart=example " + old + " read-only\n").encode()
        self.assertEqual(
            workers.projection("unit", raw)[0],
            workers.projection("unit", raw.replace(old.encode(), new.encode()))[0],
        )
        with self.assertRaisesRegex(simple.Hold, "ambiguous"):
            workers.projection("unit", raw + raw)
        image = "sha256:" + old
        data = dict(id=old, image=image, source="c" * 40, health="healthy", mount="registered")
        static, pin = workers.projection("identity", json.dumps(data).encode())
        self.assertEqual(pin, (old, image, data["source"]))
        self.assertEqual(json.loads(static), {"health": "healthy", "mount": "registered"})

    def test_prepare_inputs_only_for_selected_missing_images(self):
        import old_test_bindings as bindings

        with (
            patch.object(bindings.host, "config", return_value={"contracts": ["contract"]}),
            patch.object(build, "remote_recipes", return_value={}),
            patch.object(bindings.host, "cached", side_effect=lambda p, r: {} if r == "api" else None),
            patch.object(build, "current_recipes", return_value={"admin": "recipe"}) as recipes,
        ):
            plan = {"targets": ["api", "admin"], "contract": "contract"}
            guard = lambda: None
            self.assertEqual(bindings.prepare_inputs(plan, "", {}, guard), {"admin": "recipe"})
            recipes.assert_called_once_with(plan, ["admin"], guard)
