import runpy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

OPS = Path(__file__).resolve().parents[2] / "scripts/ops"
sys.path.insert(0, str(OPS))
import old_test_migration_host as formal

migrate = runpy.run_path(str(OPS / "fast_preview/oldtest-migrate"))
EXAMPLE = r"""<?php
use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;
return new class extends Migration {
    public function up(): void {
        Schema::table('users', function (Blueprint $table): void {
            $table->text('note')->nullable();
        });
    }
    public function down(): void {}
};"""
FIRST = "2099_01_01_999997_before.php"
NEXT = "2099_01_01_999998_example.php"


class SharedDatabaseTest(unittest.TestCase):
    def test_only_explicit_additive_suffix(self):
        def git(*args):
            if args[0] == "ls-tree":
                return "\n".join("100644 blob " + "a" * 40 + "\t" + name for name in (FIRST, NEXT))
            return EXAMPLE
        sql = migrate["changes"](git, "b" * 40, [NEXT], {NEXT: "a" * 40})
        self.assertIn('ALTER TABLE public."users" ADD COLUMN "note" text;', sql)
        self.assertIn("LOCK TABLE public.migrations", sql)
        self.assertIn("INSERT INTO oldfast.applied", sql)
        with self.assertRaises(ValueError):
            migrate["changes"](git, "b" * 40, [NEXT], {NEXT: "c" * 40})
        with self.assertRaises(ValueError):
            migrate["changes"](git, "b" * 40, [FIRST], {FIRST: "a" * 40})
        for field in ["dropColumn('note')", "text('note')", "text('note'); DB::statement('TRUNCATE users')"]:
            with self.assertRaises(ValueError):
                migrate["additive_sql"](EXAMPLE.replace("text('note')->nullable()", field))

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
