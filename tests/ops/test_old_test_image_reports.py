import contextlib
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/ops"))
import old_test_image_reports as reports
import old_test_php_authority as php
import old_test_timing as timing


ORIGINAL_ARCHIVE = reports.archive


class ImageEvidenceTest(unittest.TestCase):
    def setUp(self):
        stack = self.stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        root = self.root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.folder = root / "TEST-CACHE"
        self.folder.mkdir()
        (root / "security").mkdir()
        self.plan = {"session": self.folder.name}
        self.item = {"role": "api", "identity": "sha256:"+"a"*64, "source": "b"*40, "recipe": "fixed"}
        self.policy = {"scanner": "aquasec/trivy:0.66.0@sha256:"+"c"*64, "scanner_cache": str(root)}
        self.db = {"version": 2, "updated": "initial"}
        self.findings = []
        self.error = False
        self.missing = False
        self.commands = []
        self.saved = stack.enter_context(patch.object(reports, "archive", return_value=root/"verified.tar"))
        stack.enter_context(patch.object(reports.simple, "SESSIONS", root))
        stack.enter_context(patch.object(reports.simple, "trusted"))
        stack.enter_context(patch.object(reports.shutil, "disk_usage", return_value=Mock(free=10*1024**3)))
        stack.enter_context(patch.object(reports, "database", side_effect=lambda _: dict(self.db) if self.db is not None else None))
        stack.enter_context(patch.object(subprocess, "run", side_effect=self.scan))
        stack.enter_context(timing.session(self.folder))

    def scan(self, args, **kwargs):
        kind = "sbom" if "cyclonedx" in args else "scan"
        self.commands.append(kind)
        file = Path(next(s[:-9] for s in args if s.endswith(":/reports"))) / "report.json"
        meta = {"ImageID": self.item["identity"], "OS": {"Family":"debian"}, "ImageConfig":
                {"config":{"Labels":{"org.opencontainers.image.revision":self.item["source"]}}}}
        props = [{"name":"aquasecurity:trivy:ImageID","value":self.item["identity"]},
                 {"name":"aquasecurity:trivy:Labels:org.opencontainers.image.revision","value":self.item["source"]}]
        result = ({"SchemaVersion":2,"Metadata":meta,"Results":[{"Class":"os-pkgs","Type":"debian","Target":"fixture","Vulnerabilities":self.findings}]}
                  if kind=="scan" else {"bomFormat":"CycloneDX","components":[{}],
                                        "metadata":{"component":{"properties":props}}})
        if not self.missing:
            file.write_text(json.dumps(result))
        return Mock(returncode=1 if self.error else (42 if kind=="scan" and self.findings else 0))

    def run_reports(self):
        return reports.reports(self.plan,self.item,self.policy,lambda:None)

    def test_generation_and_generator_invalidation(self):
        first = self.run_reports()
        self.assertEqual(first,self.run_reports())
        self.db["updated"]="next"
        second=self.run_reports()
        self.assertNotEqual(first[0],second[0])
        self.assertEqual(first[1],second[1])
        self.policy["scanner"]=self.policy["scanner"].replace("c"*64,"d"*64)
        self.run_reports()
        self.assertEqual(self.commands,["scan","sbom","scan","scan","sbom"])
        self.assertEqual(self.saved.call_count,3)

    def test_failed_findings_are_replayed_and_tampering_holds(self):
        for severity in ("HIGH","CRITICAL"):
            self.db["updated"]=severity
            self.findings=[{"Severity":severity,"PkgName":"example","VulnerabilityID":"example"}]
            for _ in range(2):
                with self.assertRaisesRegex(reports.simple.Hold,"fixable_high_critical"):
                    self.run_reports()
        self.assertEqual(self.commands,["scan","scan"])
        decision=json.loads((self.folder/"api-scan-decision.json").read_bytes())
        self.assertEqual(decision["result"],"FAIL")
        path=Path(decision["scan"]["path"])
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),decision["scan"]["sha256"])
        path.write_bytes(b"{}")
        with self.assertRaisesRegex(reports.simple.Hold,"digest_changed"):
            self.run_reports()

    def test_scanner_error_and_missing_output_do_not_cache(self):
        for error,missing,reason in [(True,False,"scanner_execution_failed"),(False,True,"scan_report_missing")]:
            self.error,self.missing=error,missing
            with self.assertRaisesRegex(reports.simple.Hold,reason):
                self.run_reports()
            self.assertEqual(json.loads((self.folder/"api-scan-error.json").read_bytes())["reason"],reason)
        self.missing=False
        self.assertEqual(len(self.run_reports()),2)

    def test_staged_activation_never_rebuilds_evidence(self):
        self.run_reports()
        with timing.session(self.folder,require_cache=True):
            self.run_reports()
            self.db["updated"]="new"
            with self.assertRaisesRegex(reports.simple.Hold,"restage_scan_required"):
                self.run_reports()
        self.assertEqual(self.commands,["scan","sbom"])

    def test_generation_change_before_fence_restages_only_stale_scan(self):
        import old_test_fenced_release as release
        self.plan["targets"] = ["api", "admin"]
        assets = {"api": self.item, "admin": dict(self.item, role="admin", identity="sha256:" + "d"*64)}
        permit = self.root / "deploy-open"
        permit.touch(mode=0o600)
        (self.root / "human-open").touch(mode=0o600)
        journal = {"assets": assets, "completed": {}, "results": {}}
        fence = release.WriterFence(self.plan, {"permit_directory": str(self.root)}, journal, Mock(), lambda: None)
        fence.verify = Mock(return_value=True)
        def prepare(role):
            self.item = assets[role]
            self.run_reports()
        with patch.object(reports.host, "config", return_value={"admin_gate": self.policy}):
            for epoch, stale in enumerate(({"api", "admin"}, {"admin"}, {"api"})):
                with self.subTest(stale=stale):
                    self.db["updated"] = str(epoch) + "-prepared"
                    for role in assets:
                        prepare(role)
                    self.db["updated"] = str(epoch) + "-at-lock"
                    for role in assets.keys() - stale:
                        prepare(role)
                    before = list(self.commands)
                    with self.assertRaisesRegex(reports.simple.Hold, "restage_scan_required"):
                        fence.enter()
                    self.assertTrue(permit.exists())
                    self.assertFalse(fence.held.exists())
                    self.assertNotIn("writer_fence", journal)
                    self.assertEqual(journal["completed"], {})
                    self.assertEqual(self.commands, before)
                    for role in assets:
                        prepare(role)
                    self.assertEqual(self.commands, before + ["scan"] * len(stale))
                    fence.enter()
                    self.assertFalse(permit.exists())
                    fence.cancel_if_untouched()
                    self.assertTrue(permit.exists())
                    self.assertEqual(self.commands, before + ["scan"] * len(stale))

    def test_expiry_at_rename_and_after_a_live_intent(self):
        import old_test_fenced_release as release
        self.plan["targets"] = ["api"]
        self.run_reports()
        journal = {"assets": {"api": self.item}, "completed": {}}
        permit = self.root / "deploy-open"
        permit.touch(mode=0o600)
        (self.root / "human-open").touch(mode=0o600)
        def expire_after_intent(saved):
            self.db["updated"] = "at-rename"
        fence = release.WriterFence(self.plan, {"permit_directory": str(self.root)}, journal,
                                    expire_after_intent, lambda: None)
        fence.verify = Mock(return_value=True)
        with patch.object(reports.host, "config", return_value={"admin_gate": self.policy}):
            with self.assertRaisesRegex(reports.simple.Hold, "restage_scan_required"):
                fence.enter()
            self.assertTrue(permit.is_file())
            self.assertEqual(self.commands, ["scan", "sbom"])
            self.run_reports()
            rename = release.os.rename
            def publish(source, destination):
                with self.assertRaisesRegex(reports.simple.Hold, "session_lock_busy"):
                    with reports.simple.runtime_lock(self.root, session_directory=True):
                        self.fail("concurrent DB update acquired the scanner lock")
                rename(source, destination)
            with patch.object(release.os, "rename", side_effect=publish):
                fence.enter()
            journal["completed"]["migrate/example"] = "STARTED"
            self.db["updated"] = "after-migration-intent"
            with timing.session(self.folder, require_cache=True):
                with self.assertRaisesRegex(reports.simple.Hold, "restage_scan_required"):
                    self.run_reports()
            fence.cancel_if_untouched()
            self.assertFalse(permit.exists())
            self.assertEqual(self.commands, ["scan", "sbom", "scan"])
            self.run_reports()
            fence.enter()
            fence.release()
            self.assertTrue(permit.is_file())
            self.assertEqual(self.commands, ["scan", "sbom", "scan", "scan"])

    def test_db_error_and_policy_coverage(self):
        self.run_reports()
        with patch.object(reports, "BLOCK", reports.BLOCK|{"MEDIUM"}):
            with self.assertRaisesRegex(reports.simple.Hold,"coverage_insufficient"):
                self.run_reports()
        self.assertEqual(self.commands,["scan","sbom"])
        self.db=None
        with patch.object(reports.host,"run",side_effect=subprocess.TimeoutExpired("scanner",1)):
            with self.assertRaisesRegex(reports.simple.Hold,"database_update_failed"):
                self.run_reports()

    def test_admitted_archive_from_previous_session_is_hash_bound(self):
        import old_test_image_reports
        original = ORIGINAL_ARCHIVE
        previous = self.root / "PREVIOUS-SESSION"
        previous.mkdir()
        item = dict(self.item, artifact_id=23)
        raw = b"fixture-compressed-image"
        member = "api.tar.zst"
        with zipfile.ZipFile(previous / "artifact-23.zip", "w") as bundle:
            bundle.writestr(member, raw)
        row = dict(name="api", image_id=item["identity"], archive=member, archive_bytes=len(raw),
                   archive_sha256=hashlib.sha256(raw).hexdigest(), archive_uncompressed_bytes=24)
        proof = previous / "api-admitted.json"
        reports.simple.persist(proof, dict(item=item, manifest={"images": [row]}))
        with patch.object(old_test_image_reports, "decompress_archive") as unpack:
            for tamper in (False, True):
                with tempfile.TemporaryDirectory(dir=self.root) as directory:
                    if tamper:
                        row["archive_sha256"] = "0" * 64
                        reports.simple.persist(proof, dict(item=item, manifest={"images": [row]}))
                        with self.assertRaisesRegex(reports.simple.Hold, "artifact_tar_digest_changed"):
                            original(self.folder, item, Path(directory), lambda: None)
                    else:
                        self.assertEqual(original(self.folder, item, Path(directory), lambda: None),
                                         Path(directory) / "image.tar")
            self.assertEqual(unpack.call_count, 1)

    def test_upper_cache_must_refresh(self):
        original={"artifact":{}}
        file=self.root/"security"/("api-"+self.item["source"]+".json")
        reports.simple.persist(file,original)
        with patch.object(php.host,"approved",return_value=(self.folder,{})), patch.object(
            php,"refresh",side_effect=reports.simple.Hold("restage_scan_required")) as refresh:
            with self.assertRaisesRegex(reports.simple.Hold,"restage_scan_required"):
                php.prepare(self.plan,self.item,lambda:None)
        self.assertEqual(refresh.call_args.args[2],original)
