"""Run only on an isolated PostgreSQL 17 socket, never via an application DSN."""
import os
from pathlib import Path
import sys
import time
import unittest

FAST = Path(__file__).resolve().parents[2] / "scripts/ops/fast_preview"
sys.path.insert(0, str(FAST))
import migration_plan as migrations
import plan_policy as policy


def step(name, blob, queries, grant=None, rows=10):
    return dict(file=name, blob=blob, queries=queries, sql_sha256=migrations.digest(queries),
                review=dict(tier="B", old_writes="prior insert and update", rehearsal="scratch",
                            worker_provider_effects="no dispatch", recovery="forward fix",
                            max_rows=rows, grant=grant or {}))


@unittest.skipUnless(os.getenv("OLDFAST_TEST_SOCKET"), "needs dedicated disposable PostgreSQL")
class Database(unittest.TestCase):
    def test_transaction(self):
        import psycopg2
        from psycopg2 import sql
        import secrets
        path = Path(os.environ["OLDFAST_TEST_SOCKET"])
        self.assertTrue(path.is_absolute() and (path / ".s.PGSQL.5432").is_socket())

        def connect():
            conn = psycopg2.connect(host=str(path), user="postgres", dbname="oldfast_fixture")
            with conn, conn.cursor() as cur:
                cur.execute("SELECT inet_server_addr() IS NULL AND current_database()='oldfast_fixture'")
                self.assertEqual(cur.fetchone(), (True,))
            return conn

        conn = connect()
        self.addCleanup(conn.close)
        cur = conn.cursor()
        cur.execute("SELECT to_regnamespace('oldfast') IS NULL")
        if cur.fetchone()[0]:
            cur.execute("SELECT NOT EXISTS (SELECT FROM pg_tables WHERE schemaname='public') "
                        "AND NOT EXISTS (SELECT FROM pg_roles WHERE rolname IN ('oldfast_ddl','oldfast_app'))")
            self.assertEqual(cur.fetchone(), (True,))
            cur.execute("""
                CREATE ROLE oldfast_ddl NOLOGIN;
                CREATE TABLE migrations(id serial primary key,migration text unique,batch int);
                INSERT INTO migrations(migration,batch) VALUES ('2099_01_01_900000_base',1);
                CREATE TABLE catalog_gachas(id bigint primary key);
                CREATE TABLE user_sessions(id bigserial primary key);
                CREATE TABLE admin_sessions(id bigserial primary key);
                CREATE TABLE user_remember_devices(id bigserial primary key);
                CREATE TABLE outbox_messages(id bigserial primary key);
                CREATE TABLE content_banner_import_jobs(id bigint);
                CREATE TABLE content_banner_import_rows(id bigint);
                CREATE TABLE content_banner_asset_operations(id bigint);
            """)
            conn.commit()
            for script in ("database.sql", "execution.sql"):
                cur.execute((FAST / script).read_text())
            cur.execute("ALTER TABLE migrations OWNER TO oldfast_ddl; "
                        "ALTER TABLE catalog_gachas OWNER TO oldfast_ddl; "
                        "GRANT USAGE,CREATE ON SCHEMA public TO oldfast_ddl")
            conn.commit()
        cur.execute("SELECT migration || '.php',blob FROM oldfast.applied")
        receipts = dict(cur.fetchall())
        cur.execute("SELECT migration || '.php' FROM public.migrations")
        prior = {row[0]: "a" * 40 for row in cur.fetchall() if row[0] not in receipts}
        base = max(int(n[11:17]) for n in [*prior, *receipts]) + 1
        table = "notes_" + secrets.token_hex(4)
        name = f"2099_01_01_{base:06d}_notes.php"
        after = f"2099_01_01_{base+1:06d}_extra.php"
        entries = {**prior, name: "b" * 40, after: "c" * 40}
        first = step(name, entries[name], [
            f"CREATE TABLE {table} (id bigserial primary key, title text default 'untitled', "
            "gacha_id bigint references catalog_gachas(id), score integer CHECK (score >= 0))",
            f"CREATE INDEX ON {table}(score)", f"ALTER TABLE {table} ADD UNIQUE(title)",
            f"INSERT INTO {table}(title, score) VALUES ('a',1)",
        ], {table: "write"})
        second = step(after, entries[after], [
            f"ALTER TABLE {table} ADD COLUMN copied integer",
            f"UPDATE {table} SET copied = score WHERE copied IS NULL",
            f"UPDATE {table} SET score = -1 WHERE title = 'a'",
        ])
        plan = dict(source="d" * 40, steps=[first, second])
        cur.execute("SET ROLE oldfast_ddl")
        conn.commit()
        with self.assertRaises(psycopg2.errors.CheckViolation):
            migrations.apply(conn, plan, entries, prior)
        cur.execute("SELECT to_regclass(%s)", (table,))
        self.assertEqual(cur.fetchone(), (None,))
        cur.execute("SELECT count(*) FROM oldfast.applied WHERE migration=%s", (name[:-4],))
        self.assertEqual(cur.fetchone(), (0,))
        conn.commit()
        blocker = connect()
        with blocker.cursor() as other:
            other.execute("SELECT pg_advisory_xact_lock(741285061)")
            with self.assertRaisesRegex(ValueError, "another OLD"):
                migrations.apply(conn, plan, entries, prior)
            other.execute(sql.SQL("CREATE TABLE {}(n int)").format(sql.Identifier(table)))
        pid = blocker.get_backend_pid()
        blocker.close()  # disconnect mid-transaction
        deadline = time.monotonic() + 10
        while True:
            cur.execute("SELECT count(*) FROM pg_stat_activity WHERE pid=%s", (pid,))
            active = cur.fetchone()[0]
            conn.commit()
            if not active:
                break
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.05)
        second["queries"].pop()
        second["queries"].append(f"""
            CREATE OR REPLACE FUNCTION fill_{table}() RETURNS trigger LANGUAGE plpgsql AS $body$
            BEGIN
                IF NEW.copied IS NULL THEN NEW.copied := 42; END IF;
                RETURN NEW;
            END;
            $body$;
            CREATE TRIGGER fill_{table} BEFORE INSERT ON {table}
                FOR EACH ROW EXECUTE FUNCTION fill_{table}();
        """)
        second["sql_sha256"] = migrations.digest(second["queries"])
        second["review"]["max_rows"] = 0
        with self.assertRaisesRegex(ValueError, "row budget exceeded"):
            migrations.apply(conn, plan, entries, prior)
        cur.execute("SELECT to_regclass(%s), count(*) FROM oldfast.execution WHERE migration=%s",
                    (table, name[:-4]))
        self.assertEqual(cur.fetchone(), (None, 0))
        conn.commit()
        second["review"]["max_rows"] = 1
        start = time.monotonic()
        self.assertEqual(migrations.apply(conn, plan, entries, prior), [name, after])
        print("isolated ordered application seconds", round(time.monotonic() - start, 3))
        self.assertEqual(migrations.apply(conn, plan, entries, prior), [])
        with self.assertRaisesRegex(ValueError, "applied blob changed"):
            migrations.apply(conn, plan, {**entries, name: "f" * 40}, prior)
        cur.execute("RESET ROLE; SET ROLE oldfast_app")
        cur.execute(sql.SQL("SELECT copied FROM {}").format(sql.Identifier(table)))
        self.assertEqual(cur.fetchone(), (1,))
        cur.execute(sql.SQL("INSERT INTO {} DEFAULT VALUES RETURNING title,copied").format(sql.Identifier(table)))
        self.assertEqual(cur.fetchone(), ("untitled", 42))
        conn.rollback()

    def test_individual_decision(self):
        for query in [
            "ALTER TABLE users DROP COLUMN x", "TRUNCATE users", "DELETE FROM users",
            "ALTER TABLE users ADD COLUMN x integer NOT NULL", "UPDATE users SET id=2",
            "ALTER TABLE users ADD COLUMN note text; DROP TABLE users",
            "WITH d AS (DELETE FROM users RETURNING *) INSERT INTO archived SELECT * FROM d",
            "CREATE TABLE oldfast.bypass(id int)", "COMMIT", "ALTER TABLE migrations ADD note int",
            "CREATE FUNCTION f() RETURNS void LANGUAGE plpgsql AS $$ BEGIN DELETE FROM users; END; $$",
            "CREATE FUNCTION f() RETURNS int LANGUAGE plpgsql AS $$ BEGIN RETURN pg_backend_pid(); END; $$",
            "CREATE FUNCTION f() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN NEW.id := pg_backend_pid(); RETURN NEW; END; $$",
            "CREATE FUNCTION f() RETURNS void LANGUAGE plpgsql AS $$ BEGIN EXECUTE 'DROP TABLE users'; END; $$",
            "INSERT INTO content_banner_import_jobs(id) VALUES (1)",
        ]:
            with self.subTest(query=query), self.assertRaises(ValueError):
                policy.analyze([query])
        self.assertEqual(policy.analyze(["ALTER TABLE users ADD COLUMN note text"])["tier"], "A")
        self.assertEqual(policy.analyze(["ALTER TABLE users ADD COLUMN count int DEFAULT 0"])["tier"], "B")


if __name__ == "__main__":
    unittest.main()
