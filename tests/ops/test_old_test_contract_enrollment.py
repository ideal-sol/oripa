"""Isolated tests of the administrator's first-enrollment boundary."""
import contextlib
import copy
import fcntl
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts.ops import old_test_contract_enrollment as module


class CallbackCompatibilityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        repo = module.ROOT
        cls.history = json.loads((repo / module.LEDGER).read_bytes())["immutable_history"]
        cls.consumer = module.released(cls.history, module.BUNDLE_59)
        cls.new = module.released(cls.history, module.BUNDLE_60)
        cls.provider = module.blob(repo, cls.new["source_commit"], module.artifact.PUBLIC_OPENAPI_PATH)

    def test_exact_published_pair_requires_intermediate_proof(self):
        self.assertEqual(self.new["public_openapi"]["sha256"], module.sha(self.provider))
        with self.assertRaisesRegex(ValueError, "incompatible_public"):
            module.compatible(self.provider, self.consumer, module.ROOT, self.history)
        with patch.object(module, "verify_retry_page") as proof:
            module.compatible(self.provider, self.consumer, module.ROOT, self.history, verify_intermediate=proof)
            proof.assert_called_once_with()
        wrong = dict(self.consumer, manifest_sha256="0" * 64)
        with self.assertRaisesRegex(ValueError, "callback_publication_mismatch"):
            module.compatible(self.provider, wrong, module.ROOT, self.history, verify_intermediate=lambda: None)

    def test_unapproved_wire_changes_rejected_even_with_a_released_provider(self):
        for mutation in ("extra", "removed", "security", "request", "response"):
            with self.subTest(mutation=mutation):
                doc = json.loads(self.provider)
                op = doc["paths"]["/auth/external/line/callback"]["get"]
                locations = op["responses"]["303"]["headers"]["Location"]["schema"]["enum"]
                if mutation == "extra":
                    locations.append("/other")
                elif mutation == "removed":
                    locations.remove("/mypage/line")
                elif mutation == "security":
                    op["security"] = [{"different": []}]
                elif mutation == "request":
                    op["parameters"] = []
                else:
                    del op["responses"]["200"]
                raw = json.dumps(doc).encode()
                history = [*self.history, {"handoff_status": "released", "public_openapi": {"sha256": module.sha(raw)}}]
                with self.assertRaisesRegex(ValueError, "incompatible_public"):
                    module.compatible(raw, self.consumer, module.ROOT, history, verify_intermediate=lambda: None)

    def test_running_release_listener_page_and_journal(self):
        live = {"source_sha": module.RETRY_STOREFRONT, "contract": "sha256:" + module.BUNDLE_59}
        with self.assertRaisesRegex(ValueError, "retry_storefront_identity"):
            module.verify_retry_page({}, dict(live, source_sha="e7750613e43dff05931e03761c15fba12d47de8a"))
        page = "LINE連携を完了できませんでした このブラウザでログインし、もう一度LINE連携をお試しください。".encode()
        with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as stack:
            root = Path(tmp)
            session = root / "SITE-284"
            session.mkdir()
            plan = {"sources": {module.storefront.SITE: {"pr": 284, "sha": module.RETRY_STOREFRONT}},
                    "targets": ["storefront"], "contract": live["contract"]}
            (session / "plan.json").write_text(json.dumps(plan))
            stack.enter_context(patch.object(module.simple, "SESSIONS", root))
            stack.enter_context(patch.object(module.host, "checked_file", side_effect=lambda path, private: path.read_bytes()))
            route = {"proxy_route": True, "listener_owned": True}
            stack.enter_context(patch.object(module.host, "pinned", return_value={"route": lambda *args: route}))
            http = stack.enter_context(patch.object(module.host, "run"))
            with self.assertRaisesRegex(ValueError, "accepted_retry_storefront"):
                module.verify_retry_page({"routes": {}}, live)
            (session / "journal.json").write_text(json.dumps({"terminal": "Technical PASS", "plan": module.simple.digest(plan),
                                                              "results": {"storefront": "PASS"}}))
            for body in (page + b"\n404 text/html", b"unrelated page\n200 text/html", page + b"\n200 text/plain"):
                http.return_value = body
                with self.assertRaisesRegex(ValueError, "retry_guidance_unavailable"):
                    module.verify_retry_page({"routes": {}}, live)
            http.return_value = page + b"\n200 text/html; charset=utf-8"
            module.verify_retry_page({"routes": {}}, live)
            route["listener_owned"] = False
            with self.assertRaisesRegex(ValueError, "listener_mismatch"):
                module.verify_retry_page({"routes": {}}, live)


class EnrollmentTest(unittest.TestCase):
    def setUp(self):
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        root = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        # Use existing immutable public records as data, independent of future latest versions.
        full = json.loads((module.ROOT / module.LEDGER).read_bytes())
        end = next(i for i, row in enumerate(full["immutable_history"]) if row["bundle_version"] == "2.0.0-alpha.59")
        self.target = dict(full, immutable_history=full["immutable_history"][:end+1],
                           latest_immutable=full["immutable_history"][end], candidate=None)
        old = dict(self.target, immutable_history=full["immutable_history"][:end],
                   latest_immutable=full["immutable_history"][end-1])
        self.ledger = root / module.LEDGER
        self.ledger.parent.mkdir()
        self.bindings = root / "bindings.json"
        self.sessions = root / "sessions"
        self.sessions.mkdir()
        self.adoption = self.sessions / "adoption.json"
        self.intent = self.sessions / ".contract-enrollment.json"
        self.contract = "sha256:" + self.target["latest_immutable"]["manifest_sha256"]
        self.selection = ("a"*40, "b"*40, "c"*40, self.contract, "platform-first")
        self.write(self.ledger, old)
        self.write(self.bindings, {"environment": "old-test", "site": {
            "machine": module.sha(Path("/etc/machine-id").read_bytes()),
            "contracts": ["sha256:" + old["latest_immutable"]["manifest_sha256"]],
            "database": {"source_repository": str(root)}}})
        self.write(self.adoption, {"current_adoption": {"registry_sha256": "sha256:" + module.sha(self.bindings.read_bytes()),
                   "contract_enrollment": {"ledger_sha256": module.sha(self.ledger.read_bytes())}},
                   "ordinary_adoption_history": []})
        self.paths = [self.ledger, self.adoption, self.bindings]
        self.before = [p.read_bytes() for p in self.paths]
        for key, value in (("ROOT", root), ("SESSIONS", self.sessions), ("BINDINGS", self.bindings)):
            self.stack.enter_context(patch.object(module.simple, key, value))
        self.stack.enter_context(patch.object(module.simple, "trusted"))  # unprivileged CI fixture
        self.stack.enter_context(patch.object(module.simple, "canonical_idle"))
        lock = root / "deployment.lock"
        lock.touch()
        acquire = module.simple.runtime_lock
        self.stack.enter_context(patch.object(module.simple, "runtime_lock", side_effect=lambda path=lock, **kw: acquire(path, **kw)))
        self.stack.enter_context(patch.object(module, "merged"))
        self.stack.enter_context(patch.object(module, "blob", side_effect=lambda *args: json.dumps(self.target).encode()))
        self.verify = self.stack.enter_context(patch.object(module, "verify_selection", return_value=123))

    def write(self, path, data):
        path.write_text(json.dumps(data))
        path.chmod(0o600)

    def complete(self):
        self.assertEqual(self.target, json.loads(self.ledger.read_bytes()))
        registry = json.loads(self.bindings.read_bytes())
        self.assertEqual(json.loads(self.before[-1])["site"]["contracts"] + [self.contract], registry["site"]["contracts"])
        ad = json.loads(self.adoption.read_bytes())
        self.assertEqual(ad["ordinary_adoption_history"], [json.loads(self.before[1])["current_adoption"]])
        registration = ad["current_adoption"]
        self.assertEqual("sha256:" + module.sha(self.bindings.read_bytes()), registration["registry_sha256"])
        self.assertEqual(module.sha(self.ledger.read_bytes()), registration["contract_enrollment"]["ledger_sha256"])
        module.simple.verify_registry({"site_policy": registration["registry_sha256"]}, self.bindings.read_bytes())
        self.assertFalse(self.intent.exists())

    def test_first_enrollment_and_noop(self):
        self.assertEqual("registered", module.enroll(self.selection))
        self.complete()
        times = [p.stat().st_mtime_ns for p in self.paths]
        self.assertEqual("already registered", module.enroll(self.selection))
        self.assertEqual(times, [p.stat().st_mtime_ns for p in self.paths])
        self.verify.assert_called_once()

    def test_invalid_inputs_and_tampered_registration(self):
        for idx in (0, 1, 2, 3, 4):
            modified = list(self.selection)
            modified[idx] = "../../alternate"
            with self.assertRaises(module.simple.Hold):
                module.enroll(modified)
        for p, raw in zip(self.paths, self.before):
            p.write_bytes(raw.replace(b'"registry_sha256"', b'"other"') if p == self.adoption else raw+b" ")
            with self.assertRaises((KeyError, module.simple.Hold)):
                module.enroll(self.selection)
            p.write_bytes(raw)
        self.verify.assert_not_called()

    def test_missing_retired_or_modified_history(self):
        row = self.target["latest_immutable"]
        row["handoff_status"] = "retired"
        with self.assertRaises(module.artifact.ArtifactError):
            module.enroll(self.selection)
        row["handoff_status"] = "released"
        with self.assertRaisesRegex(ValueError, "not_released"):
            module.enroll((*self.selection[:3], "sha256:"+"0"*64, self.selection[4]))
        self.target["immutable_history"].pop(0)
        with self.assertRaisesRegex(ValueError, "immutable_history_changed"):
            module.enroll(self.selection)
        self.assertEqual(self.before, [p.read_bytes() for p in self.paths])

    def test_open_plan_and_concurrent_locks(self):
        folder = self.sessions / "OTHER-RELEASE"
        folder.mkdir()
        plan = {"site_policy": "sha256:"+module.sha(self.bindings.read_bytes())}
        self.write(folder/"plan.json", plan)
        with self.assertRaisesRegex(ValueError, "existing_plan"):
            module.enroll(self.selection)
        self.write(folder/"journal.json", {"plan": module.simple.digest(plan), "terminal": "Technical PASS"})
        for directory in (folder, self.sessions):
            fd = os.open(directory, os.O_DIRECTORY)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX)
                with self.assertRaisesRegex(ValueError, "busy|active_enrollment"):
                    module.enroll(self.selection)
            finally:
                os.close(fd)
        self.assertEqual("registered", module.enroll(self.selection))

    def test_interruption_at_each_publication_boundary(self):
        replace = module.replace
        for boundary in range(4):
            for p, raw in zip(self.paths, self.before):
                p.write_bytes(raw)
            writes = []
            def interrupt(path, raw):
                if len(writes) == boundary:
                    raise InterruptedError()
                replace(path, raw)
                writes.append(path)
            with contextlib.ExitStack() as stack:
                stack.enter_context(patch.object(module, "replace", side_effect=interrupt))
                if boundary == 3:
                    stack.enter_context(patch.object(Path, "unlink", autospec=True, side_effect=self.stop_at_close))
                with self.assertRaises(InterruptedError):
                    module.enroll(self.selection)
            self.assertTrue(self.intent.is_file())
            if boundary < 3:
                self.assertFalse(self.bindings.exists())
                with self.assertRaises(FileNotFoundError):
                    module.host.config({"environment": "old-test", "session": "OLD-PLAN"})
            with self.assertRaisesRegex(ValueError, "resume_original"):
                module.enroll(("d"*40, *self.selection[1:]))
            module.enroll(self.selection)
            self.complete()

    def stop_at_close(self, path, **kwargs):
        if path == self.intent:
            raise InterruptedError()
        try:
            os.unlink(path)
        except FileNotFoundError:
            if not kwargs.get("missing_ok"):
                raise

    def test_unrelated_changes_during_recovery_are_preserved(self):
        with patch.object(module, "replace", side_effect=InterruptedError):
            with self.assertRaises(InterruptedError):
                module.enroll(self.selection)
        self.adoption.write_bytes(b"independent change")
        with self.assertRaisesRegex(ValueError, "unexpected_recovery_state"):
            module.enroll(self.selection)
        self.assertEqual(self.adoption.read_bytes(), b"independent change")
        self.assertFalse(self.bindings.exists())

    def test_incompatible_surface_and_unverified_provider(self):
        self.stack.close()  # use the real source comparator
        old = {"paths": {"/visible": {"get": {"operationId": "old"}}}, "components": {"schemas": {}}}
        new = copy.deepcopy(old)
        del new["paths"]["/visible"]
        consumer = {"source_commit": "a"*40, "public_openapi": {"sha256": module.sha(json.dumps(old).encode())}}
        raw = json.dumps(new).encode()
        with self.assertRaisesRegex(ValueError, "provider_public_proof_missing"):
            module.compatible(raw, consumer, Path("."), [])
        with patch.object(module, "blob", return_value=json.dumps(old).encode()):
            with self.assertRaisesRegex(ValueError, "incompatible_public"):
                module.compatible(raw, consumer, Path("."), [{"handoff_status": "released",
                                  "public_openapi": {"sha256": hashlib.sha256(raw).hexdigest()}}])

    def test_existing_field_constraint_needs_specific_compatibility_proof(self):
        old = {"paths": {}, "components": {"schemas": {"Result": {"type": "string", "maxLength": 50}}}}
        new = copy.deepcopy(old)
        new["components"]["schemas"]["Result"]["maxLength"] = 5
        earlier, actual = (json.dumps(doc).encode() for doc in (old, new))
        consumer = {"source_commit": "a"*40, "public_openapi": {"sha256": module.sha(earlier)}}
        history = [{"handoff_status": "released", "public_openapi": {"sha256": module.sha(actual)}}]
        with patch.object(module, "blob", return_value=earlier):
            with self.assertRaisesRegex(ValueError, "schema_change_requires"):
                module.compatible(actual, consumer, Path("."), history)
