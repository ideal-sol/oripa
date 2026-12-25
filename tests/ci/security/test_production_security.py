"""Synthetic step-3 replay. No production evidence, accounts or network."""

from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts.ci import production_security as gate
from scripts.release.readiness.records import RecordError, digest
from tests.ci.security import test_delta_security


def review():
    return dict(execution_path="offline fixture export", reachability="BOUNDED",
                external_input="CONSTRAINED", exploitation="NO_KNOWN_EXPLOITATION",
                impacts={key: "NONE" for key in gate.IMPACTS}, defect="SEV-2",
                evidence="fixture:review", rationale="fixed input list", mitigation="restrict input",
                owner="fixture-team", tracking="fixture:task")


class CandidateFixture(unittest.TestCase):
    dependency_change = False

    def setUp(self):
        self.fixture = test_delta_security.DeltaSecurityTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.git = self.fixture.source
        self.git.write(gate.BASELINE, json.dumps(self.fixture.baseline))
        base = self.git.commit()
        if self.dependency_change:
            self.git.write("package.json", '{"name":"synthetic-change"}')
        else:
            self.git.write("apps/api/app/Example.php", "<?php // fixture")
        head = self.git.commit()
        self.git.base = head
        self.git.authority()
        workflow = self.git.commit()
        self.git.write("scripts/ci/control.py", "# later controller")
        control = self.git.commit()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.source = root / "runtime"
        subprocess.run(["git", "clone", "-q", "--no-local", str(self.git.repository), str(self.source)], check=True)
        gate.git(self.source, "checkout", "--detach", head)
        self.archive = root / "candidate"
        self.archive.write_bytes(b"synthetic verified artifact")
        change = gate.classify(self.source, base, head)
        target = dict(repository="ideal-sol/oripa", site="sample", release="sample", use_scope="api",
                      source_sha=head, tree_sha=change["tree_sha"], workflow_sha=workflow,
                      run_id=1, attempt=1, artifact_id=2, artifact_digest=gate.file_digest(self.archive))
        self.obs = dict(issuer="old-platform-step3", observed_at="2025-01-01T00:00:00Z",
                        control_sha=control, target=target, reviews={}, audits=self.fixture.audits,
                        statuses=self.fixture.statuses, dependency_fingerprint=change["head_components"]["dependency"])
        self.register = dict(issuer="release-management", checked_at="2025-01-03T00:00:00Z", decisions=[])
        self.folder = root / "management/sample"
        self.observation = root / "observations/sample/current.json"
        self.index = self.folder / "current.json"
        self.event = root / "human-events/one.json"
        # Replace only the host trust boundary. Exercise the same CLI and Git/audit code.
        for change in (patch.object(gate, "CONTROL", self.git.repository),
                       patch.object(gate, "EVIDENCE", root), patch.object(gate, "protected", gate.load),
                       patch.object(gate.os, "access", return_value=False)):
            change.start()
            self.addCleanup(change.stop)

    def write(self, path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value))

    def run_gate(self, refresh=True):
        self.write(self.observation, self.obs)
        if refresh:
            self.register["observation_digest"] = digest(self.obs, None)
            self.write(self.index, self.register)
        output = io.StringIO()
        with patch.object(sys, "argv", ["gate", "sample", str(self.source), str(self.archive)]), redirect_stdout(output):
            status = gate.main()
        result = json.loads(output.getvalue())
        self.assertEqual(status, int(result["production_dependency_result"] == "HOLD"))
        self.assertFalse(result["production_go"])
        return result

    def hold(self, refresh=True):
        result = self.run_gate(refresh)
        self.assertEqual(result["production_dependency_result"], "HOLD")
        return result

    def composer(self, level="medium"):
        self.obs["audits"]["composer"]["advisories"] = {
            "league/flysystem": [{"advisoryId": "PKSA-synthetic", "severity": level,
                                  "affectedVersions": "<3.1", "cve": None}]}
        self.obs["statuses"]["composer"] = 1

    def prepare(self):
        row = self.hold()["dispositions"][0]
        self.key = row["finding_key"]
        self.obs["reviews"][self.key] = review()
        self.subject = self.hold()["dispositions"][0]["subject"]

    def approve(self, expiry="2099-01-01T00:00:00Z"):
        self.prepare()
        self.register["decisions"] = [dict(subject=self.subject, event_id="one", actor="fixture",
                                            decided_at="2025-01-02T00:00:00Z", expires_at=expiry, state="ACTIVE")]
        self.write(self.event, dict(type="user_message", event_id="one", actor="fixture",
                                    timestamp="2025-01-02T00:00:00Z", reference="fixture:event",
                                    message=f"ACCEPT PLATFORM DEPENDENCY sample {self.subject} UNTIL {expiry}"))


class ProductionSecurity(CandidateFixture):
    def test_same_candidate_distinct_results_and_time_only_refresh(self):
        clean = self.run_gate()
        self.assertEqual(clean["production_dependency_result"], "PASS")
        self.assertEqual(clean["original"]["current_findings"], 0)
        self.composer()
        missing = self.hold()
        self.approve()
        for observed in ("2025-01-01T00:00:00Z", "2025-01-02T12:00:00Z"):
            self.obs["observed_at"] = observed
            result = self.run_gate()
            self.assertEqual(result["target"], missing["target"])
            self.assertEqual(result["production_dependency_result"], "PASS_WITH_TRACKING")
            self.assertEqual((result["accepted_unfixed"], result["remaining_holds"]), (1, 0))
            self.assertEqual(result["dispositions"][0]["state"], "ACCEPTED_UNFIXED_TRACKED")
            original = result["original"]
            self.assertEqual(original["current_security_posture"], "HOLD_UNAPPROVED_FINDING")
            self.assertEqual(original["development_security_result"], "PASS_NO_PR_INTRODUCED_DEPENDENCY_REGRESSION")
            self.assertEqual(original["unapproved_findings"], 1)
            self.assertTrue(original["security_maintenance_required"])
        self.obs["audits"]["composer"]["advisories"] = []
        self.obs["statuses"]["composer"] = 0
        self.assertEqual(self.run_gate()["accepted_unfixed"], 0)

    def test_moderate_prod_path_reclassification_and_addition(self):
        self.fixture.finding(advisory="GHSA-1234-5678-abcd")
        for kind in ("workspace-pnpm", "workspace-prod"):
            audit = self.obs["audits"][kind]
            audit["advisories"]["1"]["severity"] = "moderate"
            audit["metadata"]["vulnerabilities"].update(high=0, moderate=1)
        self.approve()
        self.assertEqual(self.run_gate()["accepted_unfixed"], 1)
        with patch.object(gate.os, "access", return_value=True):
            self.assertEqual(self.hold()["decision_evidence"], "WRITABLE_APPROVAL_SOURCE")
        self.composer("low")
        mixed = self.hold()
        self.assertEqual((mixed["original"]["current_findings"], mixed["accepted_unfixed"],
                          mixed["remaining_holds"]), (2, 1, 1))
        for kind in ("workspace-pnpm", "workspace-prod"):
            self.obs["audits"][kind]["advisories"]["1"]["findings"][0]["paths"] = ["other>sharp"]
        self.assertEqual(self.hold()["accepted_unfixed"], 0)

    def test_no_self_attestation_and_revocation(self):
        self.composer("low")
        self.approve()
        self.assertEqual(self.run_gate()["accepted_unfixed"], 1)
        event = gate.load(self.event)
        for field, value in (("type", "assistant_message"), ("message", "approved"), ("actor", "other")):
            self.write(self.event, {**event, field: value})
            self.hold()
        self.event.unlink()
        self.hold()
        self.write(self.event, event)
        with patch.dict(self.obs["reviews"][self.key], {"approved": True}):
            self.assertEqual(self.hold()["remaining_holds"], 1)
        self.register["decisions"][0]["state"] = "REVOKED"
        self.hold()
        self.register["decisions"][0]["state"] = "ACTIVE"
        self.register["decisions"].append(deepcopy(self.register["decisions"][0]))
        self.hold()
        self.register["decisions"] = []
        self.obs["approved"] = True
        self.hold()

    def test_current_decision_conflict_is_subject_specific_and_order_independent(self):
        self.composer()
        self.approve()
        active = self.register["decisions"][0]
        self.assertEqual(self.run_gate()["production_dependency_result"], "PASS_WITH_TRACKING")
        revoked = {**active, "event_id": "withdrawn", "state": "REVOKED"}
        for when in ("2025-01-01T12:00:00Z", "2025-01-02T01:00:00Z"):
            revoked["decided_at"] = when
            for entries in ([active, revoked], [revoked, active]):
                with self.subTest(when=when, first=entries[0]["state"]):
                    self.register["decisions"] = entries
                    result = self.hold()
                    self.assertEqual((result["accepted_unfixed"], result["remaining_holds"]), (0, 1))
                    self.assertEqual(result["dispositions"][0]["reason"], "DECISION_STATE_CONFLICT")
                    self.assertEqual(result["original"]["unapproved_findings"], 1)
        self.register["decisions"] = [active, {**revoked, "subject": "sha256:" + "b" * 64}]
        self.assertEqual(self.run_gate()["production_dependency_result"], "PASS_WITH_TRACKING")
        self.register["decisions"] = [active, {**active, "event_id": "two"}]
        self.assertEqual(self.hold()["decision_evidence"], "DECISION_AMBIGUOUS")

    def test_conflict_appearing_during_final_inventory_check_blocks_return(self):
        self.composer()
        self.approve()
        active = self.register["decisions"][0]
        self.assertEqual(self.run_gate()["accepted_unfixed"], 1)
        changed = deepcopy(self.register)
        changed["decisions"].append({**active, "event_id": "withdrawn", "state": "REVOKED"})
        reads = iter([self.register, changed])

        def read_current(path):
            return next(reads) if path == self.index else gate.load(path)

        with patch.object(gate, "independent", side_effect=read_current):
            self.assertEqual(self.hold()["reason"], "DECISIONS_MOVED")

    def test_expiry_and_stale_inventory(self):
        self.composer()
        self.approve("2025-01-02T05:00:00Z")
        self.assertEqual(self.hold()["dispositions"][0]["reason"], "EXPIRED")
        self.approve()
        self.run_gate()
        self.obs["observed_at"] = "2025-01-02T01:00:00Z"
        self.hold(refresh=False)

    def test_identity_fingerprint_and_impact_drift(self):
        self.composer()
        self.approve()
        assessment = self.obs["reviews"][self.key]
        finding = self.obs["audits"]["composer"]["advisories"]["league/flysystem"][0]
        with patch.dict(finding, {"severity": "high"}):
            self.assertEqual(self.hold()["unmatched_subjects"], [self.subject])
        for record, key, value in (
            (self.obs["target"], "artifact_id", 9), (self.obs["target"], "attempt", 2),
            (self.obs["target"], "site", "other"), (self.obs["target"], "source_sha", "a"*40),
            (self.obs["target"], "tree_sha", "e"*40), (self.obs["target"], "use_scope", "worker"),
            (self.obs, "dependency_fingerprint", "sha256:" + "0"*64),
            (finding, "advisoryId", "other"), (finding, "affectedVersions", "<4"),
            (assessment, "execution_path", "changed"), (assessment, "tracking", "other"),
            (assessment, "mitigation", ""), (assessment, "evidence", "UNKNOWN"),
        ):
            with self.subTest(key=key), patch.dict(record, {key: value}):
                self.hold()
        self.archive.write_bytes(b"different")
        self.hold()

    def test_invalid_audits_and_dependency_bytes(self):
        for name in self.obs["statuses"]:
            with self.subTest(name=name), patch.dict(self.obs["statuses"], {name: 1}):
                self.hold()
            with patch.dict(self.obs["audits"]):
                del self.obs["audits"][name]
                self.hold()
        (self.source / "pnpm-lock.yaml").write_text("other")
        self.hold()

    def test_severity_and_unbounded_inputs_never_eligible(self):
        for severity in ("critical", "high", "unknown", "info"):
            self.composer(severity)
            result = self.hold()
            self.assertNotIn("subject", result["dispositions"][0])
        for key, value in (("external_input", "UNKNOWN"), ("defect", "SEV-0"), ("defect", "SEV-1"),
                           ("reachability", "UNBOUNDED"), ("exploitation", "KNOWN")):
            self.assertFalse(gate.bounded({**review(), key: value}))
        for key in gate.IMPACTS:
            assessment = review()
            assessment["impacts"][key] = "SIGNIFICANT"
            self.assertFalse(gate.bounded(assessment))


class DependencyChange(CandidateFixture):
    dependency_change = True

    def test_development_block_survives_limited_acceptance(self):
        self.composer()
        self.approve()
        result = self.run_gate()
        self.assertEqual(result["production_dependency_result"], "PASS_WITH_TRACKING")
        self.assertEqual(result["original"]["dependency_delta"], "PRESENT")
        self.assertEqual(result["original"]["development_security_result"],
                         "BLOCK_PR_INTRODUCED_SECURITY_FINDING")
        self.assertEqual(result["original"]["current_security_posture"], "HOLD_UNAPPROVED_FINDING")


class PublisherBoundary(unittest.TestCase):
    def test_untrusted_manual_and_linked_receipts(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "approval.json"
            path.write_text('{"approved":true}')
            link = path.with_suffix(".link")
            link.symlink_to(path)
            for receipt in (link, path):
                with self.assertRaises(RecordError):
                    gate.protected(receipt)
