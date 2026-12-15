import runpy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

OPS = Path(__file__).resolve().parents[2] / "scripts/ops"
sys.path.insert(0, str(OPS))
import old_test_migration_host as formal

migrate = runpy.run_path(str(OPS / "fast_preview/oldtest-migrate"))
import migration_plan as planner

FIRST = "2099_01_01_999997_before.php"
NEXT = "2099_01_01_999998_example.php"


class SharedDatabaseTest(unittest.TestCase):
    def test_only_explicit_allocated_files_with_prerequisites(self):
        a, b = "a" * 40, "b" * 40
        base, entries = {FIRST: a}, {FIRST: a, NEXT: b}
        planner.scope(entries, base, base, [NEXT], {NEXT: b})
        self.assertEqual(planner.pending(entries, base, [NEXT], [FIRST], {}), [NEXT])
        with self.assertRaises(ValueError):
            planner.scope(entries, base, base, [NEXT], {NEXT: a})
        with self.assertRaises(ValueError):
            planner.pending(entries, base, [FIRST], [FIRST], {})
        with self.assertRaises(ValueError):
            planner.scope(entries, base, base, [NEXT], {NEXT.replace("example", "other"): b})
        with self.assertRaises(ValueError):
            planner.pending(entries, base, [NEXT], [FIRST, NEXT], {NEXT: a})
        with self.assertRaises(ValueError):
            planner.pending(entries, base, [NEXT], [FIRST, NEXT], {})

    def test_review_refuses_changed_output_before_execution(self):
        with self.assertRaises(ValueError):
            planner.check_review({"queries": ["TRUNCATE users"], "sql_sha256": "0" * 64})

    def test_receipts_bridge_only_proven_gaps(self):
        later = "2099_01_01_999999_later.php"
        proof = dict(prior=[FIRST], verified=[later])
        suffix = formal.simple.migration_suffix
        self.assertEqual(suffix([FIRST, NEXT], [FIRST, later], [NEXT], proof), [NEXT])
        self.assertEqual(suffix([FIRST, NEXT, later], [FIRST, later], [NEXT, later], proof), [NEXT])
        self.assertEqual(suffix([FIRST, NEXT, later], [FIRST, NEXT, later], [NEXT, later], proof), [])
        # A later allocation has already shipped. An earlier one now merges.
        prior = dict(prior=[FIRST, later], verified=[NEXT])
        self.assertEqual(suffix([FIRST, NEXT, later], [FIRST, NEXT, later], [NEXT], prior), [])
        with self.assertRaises(formal.simple.Hold):
            suffix([FIRST, NEXT], [FIRST, later], [NEXT])
        for rows in ([later], [FIRST], [FIRST, later, later],
                     [FIRST, NEXT.replace("example", "collision"), later]):
            with self.assertRaises(formal.simple.Hold):
                suffix([FIRST, NEXT], rows, [NEXT], proof)

    def test_retired_number_remains_bound_after_close(self):
        receipts = {NEXT: "a" * 40}
        prior = {FIRST: "b" * 40}
        later = "2099_01_01_999999_other.php"
        source = {**prior, later: "c" * 40}
        self.assertEqual(planner.pending(source, prior, [later], [FIRST, NEXT], receipts), [later])
        with self.assertRaises(ValueError):
            planner.pending({**prior, NEXT.replace("example", "reuse"): "a" * 40},
                            prior, [], [FIRST, NEXT], receipts)

    def test_formal_reconciles_an_absent_preview_and_an_earlier_pending_change(self):
        later = "2099_01_01_999999_postponed.php"
        prior = {FIRST: "a" * 40}
        entries = {**prior, NEXT: "b" * 40}
        plan = {"targets": ["api"], "migration": {"files": [NEXT]},
                "sources": {formal.PLATFORM: {"sha": "c" * 40}}}
        rows = {"ledger": [FIRST[:-4], later[:-4]], "preview": True}
        proof = {"applied": {later[:-4]: "d" * 40}}
        with patch.object(formal.host, "approved"), patch.object(formal.host, "config", return_value={}), \
                patch.object(formal, "files", return_value=entries), patch.object(formal, "classification"), \
                patch.object(formal, "deployed_files", return_value=prior), \
                patch.object(formal, "read_database", side_effect=[rows, proof]):
            result = formal.inventory(plan, "api", None, None)
        self.assertEqual(formal.simple.migration_suffix(result["inventory"], result["ledger"], [NEXT],
                                                      result["preview"]), [NEXT])

    def test_formal_skip_requires_matching_blob(self):
        entries = {FIRST: "f" * 40, NEXT: "a" * 40}
        current = [FIRST, NEXT]
        with patch.object(formal, "read_database", return_value={"applied": {NEXT[:-4]: entries[NEXT]}}):
            formal.verify_preview({}, entries, current)
            self.assertEqual(formal.simple.migration_suffix(sorted(entries), current, [NEXT]), [])
            with self.assertRaises(formal.simple.Hold):
                formal.verify_preview({}, {NEXT: "b" * 40}, current)

    def test_application_start_never_bootstraps_or_migrates_shared_database(self):
        start = (OPS / "fast_preview/start.sh").read_text()
        for operation in ["artisan migrate", "db:seed", "pg_restore", "INSERT INTO"]:
            self.assertNotIn(operation, start)
        self.assertIn("oldfast,public", start)
