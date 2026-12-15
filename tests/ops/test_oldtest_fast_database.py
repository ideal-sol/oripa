from contextlib import closing
import json
import os
import runpy
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

OPS = Path(__file__).resolve().parents[2] / "scripts/ops"
sys.path.insert(0, str(OPS))
import old_test_migration_host as formal

migrate = runpy.run_path(str(OPS / "fast_preview/oldtest-migrate"))
import migration_plan as planner

FIRST = "2099_01_01_999997_before.php"
NEXT = "2099_01_01_999998_example.php"


class SharedDatabaseTest(unittest.TestCase):
    def test_ddl_requires_exact_server_identity(self):
        connect = migrate["connect"]
        policy = dict(database="oldfast_probe", address="10.0.0.8", cluster="1234")
        driver = MagicMock()
        driver.extensions.parse_dsn.return_value = dict(
            hostaddr=policy["address"], port="5432", dbname=policy["database"],
            user="oldfast_ddl", password="fixture")
        conn = driver.connect.return_value
        cur = conn.cursor.return_value.__enter__.return_value
        private = MagicMock()
        (private / "ddl.dsn").lstat.return_value.st_mode = 0o600
        expected = (policy["database"], policy["address"], "oldfast_ddl", False, policy["cluster"])
        with patch.dict(sys.modules, {"psycopg2": driver, "psycopg2.extensions": driver.extensions}), \
                patch.dict(connect.__globals__, PRIVATE=private, trusted=lambda path: b"fixture"):
            cur.fetchone.return_value = expected
            self.assertIs(connect(policy), conn)
            self.assertIn("host(inet_server_addr())", cur.execute.call_args.args[0])
            for field, wrong in [(0, "other"), (1, "10.0.0.80"), (1, None), (1, "10.0.0.8/32"),
                                 (2, "other"), (3, True), (4, "1235")]:
                cur.fetchone.return_value = expected[:field] + (wrong,) + expected[field + 1:]
                with self.subTest(field=field, wrong=wrong), self.assertRaises(ValueError):
                    connect(policy)

    @unittest.skipUnless(os.getenv("OLDFAST_TEST_TCP"), "requires isolated oldfast_probe over TCP")
    def test_ddl_tcp_address_without_netmask(self):
        # Root-private fixture directory contains fixture.json and the disposable ddl.dsn.
        directory = Path(os.environ["OLDFAST_TEST_TCP"])
        policy = json.loads(migrate["trusted"](directory / "fixture.json"))
        self.assertEqual(policy["database"], "oldfast_probe")
        connect = migrate["connect"]
        with patch.dict(connect.__globals__, PRIVATE=directory), closing(connect(policy)) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT inet_server_addr()::text, host(inet_server_addr())")
                self.assertEqual(cur.fetchone(), (policy["address"] + "/32", policy["address"]))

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
