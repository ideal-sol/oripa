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


class DrawCompatibilityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        repo = module.ROOT
        cls.history = json.loads((repo / module.LEDGER).read_bytes())["immutable_history"]
        cls.old = module.released(cls.history, module.BUNDLE_60)
        cls.new = module.released(cls.history, module.BUNDLE_62)
        cls.provider = module.blob(repo, cls.new["source_commit"], module.artifact.PUBLIC_OPENAPI_PATH)

    def test_published_pair_and_reviewed_consumer(self):
        for source in (None, module.RETRY_STOREFRONT, module.GRADE_STOREFRONT):
            with self.subTest(source=source), self.assertRaisesRegex(ValueError, "incompatible_public_contract"):
                module.compatible(self.provider, self.old, module.ROOT, self.history, draw_consumer=source)
        module.compatible(self.provider, self.old, module.ROOT, self.history, draw_consumer=module.PRE_GRADE_STOREFRONT)
        module.compatible(self.provider, self.new, module.ROOT, self.history)
        with self.assertRaisesRegex(ValueError, "draw_publication_mismatch"):
            module.compatible(self.provider, dict(self.old, manifest_sha256="0" * 64), module.ROOT,
                              self.history, draw_consumer=module.PRE_GRADE_STOREFRONT)

    def test_projection_rejects_changes_to_wire_and_schema(self):
        original = json.loads(module.blob(module.ROOT, self.old["source_commit"], module.artifact.PUBLIC_OPENAPI_PATH))
        for kind in ("endpoint", "security", "required", "type", "constraint", "extension"):
            changed = json.loads(self.provider)
            prize = changed["components"]["schemas"]["DrawPrizeReference"]
            if kind == "endpoint":
                changed["paths"].pop(next(iter(changed["paths"])))
            elif kind == "security":
                changed["security"] = [{"unapproved": []}]
            elif kind == "required":
                prize["required"].append("grade_label")
            elif kind == "type":
                prize["properties"]["name"]["type"] = "integer"
            elif kind == "constraint":
                prize["properties"]["name"]["minLength"] = 999
            else:
                changed["x-oripa-draw-prize-display"]["grade_label"] = "current"
            with self.subTest(kind=kind), self.assertRaisesRegex(ValueError, "unreviewed_draw"):
                module.verify_draw_projection(original, changed)
        changed = json.loads(self.provider)
        changed["components"]["schemas"]["DrawPrizeReference"]["properties"]["grade_label"]["maxLength"] = 99
        raw = json.dumps(changed).encode()
        history = [*self.history, {"handoff_status": "released", "public_openapi": {"sha256": module.sha(raw)}}]
        with self.assertRaisesRegex(ValueError, "incompatible_public_contract"):
            module.compatible(raw, self.old, module.ROOT, history, draw_consumer=module.PRE_GRADE_STOREFRONT)


class DeniedAdd5Test(unittest.TestCase):
    def test_charge_denial_is_bound_to_all_three_assets_and_pre_effect_journal(self):
        plan = dict(environment="old-test", session=module.DENIED_CHARGE,
                    targets=list(module.simple.SERVICES), recipes={"api": "recipe"},
                    sources={module.simple.PLATFORM: {"sha": module.fence.CHARGE_API}})
        api = dict(artifact_id=1, run_id=2, artifact_digest="verified")
        journal = dict(plan=module.simple.digest(plan), sources={}, progress_at=1, holds=1,
                       completed={"prepare-build/api+admin": "PASS", "prepare-build/storefront": "PASS"},
                       assets={"api": api, "admin": api.copy(), "storefront": {}}, results={"api": "FAIL"},
                       error=dict(target="api", step="prepare-evidence", reason="fixable_high_critical_findings"))
        decision = dict(result="FAIL", exit_status=42, policy=["CRITICAL", "HIGH"],
                        selection=dict(image="api", source=module.fence.CHARGE_API, recipe="recipe"))
        records = {"plan.json": plan, "journal.json": journal, "api-scan-decision.json": decision}
        with patch.object(module.host, "checked_file", side_effect=lambda p, private: json.dumps(records[p.name]).encode()), patch.object(
                module.simple, "asset", side_effect=lambda plan, role, item: role), patch.object(
                module, "DENIED_CHARGE_PLAN", journal["plan"]):
            receipt = module.denied_evidence(module.DENIED_CHARGE)
            self.assertEqual(receipt["session"], module.DENIED_CHARGE)
            self.assertEqual(receipt["state"], "retired-security-fail")
            for obj, change in ((plan, {"targets": ["api"]}), (journal, {"writer_fence": {}}),
                                (journal, {"completed": {**journal["completed"], "switch/admin": "STARTED"}}),
                                (journal["assets"]["admin"], {"run_id": 3}), (decision, {"exit_status": 0}),
                                (decision["selection"], {"recipe": "different"})):
                with patch.dict(obj, change), self.assertRaises(module.simple.Hold):
                    module.denied_evidence(module.DENIED_CHARGE)
            with self.assertRaises(module.simple.Hold):
                module.denied_evidence("OTHER")

    def test_only_completed_builds_and_matching_failed_image_can_retire(self):
        plan = dict(environment="old-test", session=module.DENIED_ADD5, targets=["api", "storefront"],
                    contract="sha256:" + module.BUNDLE_62, sources={
                        module.simple.PLATFORM: dict(pr=786, sha=module.GRADE_PLATFORM),
                        module.storefront.SITE: dict(pr=308, sha=module.GRADE_STOREFRONT)})
        journal = dict(plan=module.simple.digest(plan), sources={}, progress_at=1, holds=1,
                       completed={"prepare-build/api": "PASS", "prepare-build/storefront": "PASS"},
                       assets={"api": {}, "storefront": {}}, results={"api": "FAIL"},
                       error=dict(target="api", step="prepare-evidence", reason="fixable_high_critical_findings"))
        decision = dict(result="FAIL", exit_status=42, policy=["CRITICAL", "HIGH"],
                        selection=dict(image="api", source=module.GRADE_PLATFORM))
        records = {"plan.json": plan, "journal.json": journal, "api-scan-decision.json": decision}
        with patch.object(module.host, "checked_file", side_effect=lambda p, private: json.dumps(records[p.name]).encode()), patch.object(
                module.simple, "asset", side_effect=lambda plan, role, item: role):
            self.assertEqual(module.denied_add5_evidence()["state"], "retired-security-fail")
            for change in ({"writer_fence": {}}, {"terminal": "PASS"},
                           {"completed": {**journal["completed"], "migrate/example": "STARTED"}}):
                with patch.dict(journal, change), self.assertRaisesRegex(ValueError, "retirement_effect_unknown"):
                    module.denied_add5_evidence()
            with patch.dict(decision["selection"], image="other"), self.assertRaisesRegex(ValueError, "retirement_scan_changed"):
                module.denied_add5_evidence()


class ChargeCompatibilityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.history = json.loads((module.ROOT / module.LEDGER).read_bytes())["immutable_history"]
        cls.consumer = module.released(cls.history, module.BUNDLE_62)
        cls.target = module.released(cls.history, module.fence.CHARGE_CONTRACT)
        cls.provider = module.blob(module.ROOT, cls.target["source_commit"], module.artifact.PUBLIC_OPENAPI_PATH)
        cls.pair = (module.fence.PRE_CHARGE_API, module.PRE_CHARGE_SITE, module.fence.CHARGE_API,
                    module.fence.CHARGE_SITE, module.CHARGE_LEDGER)

    def test_published_pair_only_for_exact_intermediate(self):
        module.compatible(self.provider, self.consumer, module.ROOT, self.history, charge_pair=self.pair)
        module.compatible(self.provider, self.target, module.ROOT, self.history)
        for i in range(len(self.pair)):
            other = self.pair[:i] + ("0" * 40,) + self.pair[i + 1:]
            with self.subTest(i=i), self.assertRaisesRegex(ValueError, "schema_change_requires"):
                module.compatible(self.provider, self.consumer, module.ROOT, self.history, charge_pair=other)
        with self.assertRaisesRegex(ValueError, "charge_publication_mismatch"):
            module.compatible(self.provider, dict(self.consumer, manifest_sha256="0" * 64),
                              module.ROOT, self.history, charge_pair=self.pair)
        with self.assertRaisesRegex(ValueError, "provider_public_proof_missing"):
            module.compatible(self.provider + b" ", self.consumer, module.ROOT, self.history, charge_pair=self.pair)

    def test_only_the_reviewed_schema_delta(self):
        old = json.loads(module.blob(module.ROOT, self.consumer["source_commit"], module.artifact.PUBLIC_OPENAPI_PATH))
        for field in ("DrawProblemCode", "GachaPresentationReason", "GachaDetail", "GachaPresentationState"):
            changed = json.loads(self.provider)
            schema = changed["components"]["schemas"][field]
            if "enum" in schema:
                schema["enum"].append("unexpected")
            else:
                schema["required"].append("purchase_right")
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "unreviewed_charge"):
                module.verify_charge_projection(old, changed)

    def test_receipt_names_require_verified_unambiguous_identity(self):
        receipt = dict(merged=True, method="squash", merge_sha=module.CHARGE_LEDGER, number=801)
        files = {}

        def check(path):
            if path.name not in files:
                raise FileNotFoundError
            return json.dumps(files[path.name]).encode()

        with patch.object(module.host, "checked_file", side_effect=check):
            with self.assertRaisesRegex(ValueError, "missing_or_conflicting"):
                module.merge_receipt(64)
            for name in ("merge.json", "ledger-merge.json"):
                files.clear()
                files[name] = receipt
                self.assertEqual(module.merge_receipt(64), receipt)
            files["merge.json"] = receipt
            self.assertEqual(module.merge_receipt(64), receipt)
            for delta in (dict(merge_sha="a"*40), dict(number=802), dict(method="merge"), dict(merged=False)):
                files["ledger-merge.json"] = dict(receipt, **delta)
                with self.subTest(delta=delta), self.assertRaises(ValueError):
                    module.merge_receipt(64)


class RetirementEvidenceTest(unittest.TestCase):
    def setUp(self):
        key = module.storefront.SITE
        source = module.PRE_GRADE_STOREFRONT
        self.plan = {"session": module.FAILED_SF296, "targets": ["storefront"], "environment": "old-test",
                     "sources": {key: {"pr": 296, "sha": source}}, "workers": {},
                     "migration": {"files": [], "writers": [], "backup": False},
                     "contract": "sha256:" + module.BUNDLE_60, "previous": {"storefront": "sha256:before"}}
        self.next_plan = dict(self.plan, session=module.ACCEPTED_SF296)
        old, new = map(module.simple.digest, (self.plan, self.next_plan))
        self.failed = {"plan": old, "sources": {key: {"source_sha": source, "source_tree": "a"*40}},
                       "results": {"storefront": "FAIL"}, "completed": {"prepare-build/storefront": "STARTED"},
                       "assets": {}, "holds": 1, "progress_at": 10,
                       "error": {"reason": "systemd_run_exit_1", "step": "prepare-build", "target": "storefront"}}
        progress = {"plan": old, "source": source, "dependencies": True, "building": True}
        self.passed = {"plan": new, "terminal": "Technical PASS", "sources": copy.deepcopy(self.failed["sources"]),
                       "completed": {"prepare-build/storefront": "PASS", "switch/storefront": "PASS"},
                       "results": {"storefront": "PASS"}, "assets": {"storefront": {
                           "identity": "successor", "source": source, "contract": self.plan["contract"]}}}
        status = {"result": "HOLD", "session": module.FAILED_SF296, "original_plan": old,
                  "journal": copy.deepcopy(self.failed), "progress": progress, "built": False,
                  "release_registered": False, "switches": 0, "runtime_activation": 0,
                  "current": {"manifest": "before"}, "unit_state": "MainPID=0\nActiveState=inactive\nSubState=dead\n"}
        first = module.simple.SESSIONS / module.FAILED_SF296
        second = module.simple.SESSIONS / module.ACCEPTED_SF296
        rows = {first/"plan.json": self.plan, first/"journal.json": self.failed,
                first/"storefront-build-progress.json": progress, second/"plan.json": self.next_plan,
                second/"journal.json": self.passed, second/"storefront-health.json": {
                    "result": "PASS", "binding": {"plan": new, "identity": "successor"}},
                module.EVIDENCE/module.FAILED_SF296/"resume-final-status.json": status}
        def checked(path, private=False):
            if path.name == "build-unit-result.txt":
                return b"run-u1.service: Service reached runtime time limit. Stopping.\nrun-u1.service: Failed with result 'timeout'.\n"
            return json.dumps(rows[path]).encode()
        self.enter = patch.object(module.host, "checked_file", side_effect=checked)
        self.enter.start()
        self.addCleanup(self.enter.stop)

    def test_matching_history(self):
        self.assertEqual(module.retirement_evidence()["state"], "retired-failed-build")

    def test_effects_changed_scope_or_unconfirmed_successor(self):
        for state, key, value in ((self.failed, "writer_fence", {}), (self.failed, "assets", {"storefront": {}}),
                                  (self.failed, "completed", {"switch/storefront": "STARTED"}),
                                  (self.next_plan, "contract", "other"), (self.passed, "terminal", "HOLD"),
                                  (self.passed, "sources", {})):
            with self.subTest(key=key), patch.dict(state, {key: value}), self.assertRaises(ValueError):
                module.retirement_evidence()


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

    def test_retirement_marker_does_not_exempt_other_plans_or_changed_receipts(self):
        folder = self.sessions / module.FAILED_SF296
        folder.mkdir()
        plan = {"site_policy": "sha256:" + module.sha(self.bindings.read_bytes())}
        self.write(folder / "plan.json", plan)
        self.write(folder / "journal.json", {"plan": module.simple.digest(plan), "results": {"storefront": "FAIL"}})
        proof = {"state": "retired-failed-build", "journal": "original"}
        with patch.object(module, "retirement_evidence", return_value=proof):
            with self.assertRaisesRegex(ValueError, "existing_plan"):
                module.idle(plan["site_policy"])
            self.write(folder / "retired-build.json", dict(proof, journal="modified"))
            with self.assertRaisesRegex(ValueError, "retirement_record_changed"):
                module.idle(plan["site_policy"])
            self.write(folder / "retired-build.json", proof)
            module.idle(plan["site_policy"])
            folder.rename(self.sessions / "OTHER-FAILED")
            with self.assertRaisesRegex(ValueError, "existing_plan"):
                module.idle(plan["site_policy"])

    def test_retired_session_denies_prepare_and_execution(self):
        folder = self.sessions / module.FAILED_SF296
        folder.mkdir()
        self.write(folder / "retired-build.json", {"state": "retired-failed-build"})
        with patch.object(module.simple, "installed_entry"), patch.object(module.simple, "trusted"):
            for flags in ([], ["--prepare"]):
                with self.subTest(flags=flags), self.assertRaisesRegex(ValueError, "session_retired"):
                    module.simple.main(["storefront", "--session", folder.name, *flags])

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
