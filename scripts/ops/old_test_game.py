"""OLD Test game rollout: exact forward-only transition, no migration authority from filenames alone."""
import json
from pathlib import Path

import old_test_host as host
import old_test_simple as simple
from old_test_simple_source import PLATFORM, SITE, require

BASE = "1001f12aa338f4a612fdcae4dcfdd35bb7da17c5"
SOURCE = "230946d84af5849efccff0503a4d0d8d5b050857"
FRONT = "17971bdd498c2d4ed8ddd363e47d14ac20bb54ec"
CONTRACT = "sha256:3e4e3a97c0df39d7f74267eec6d6bf509c0a7d057f272b21749b3e0c6c912ec5"
ROUTE = "apps/api/routes/api.php"
ROUTES = {BASE: "3edb4b7f9d778285b73853f2b342c281fd82cbc7", SOURCE: "11cd0a6e93ea7a69b8008748372bdb8d832cd779"}
COMPOSER = "b573128c4244c8a3b5654db37d7064f67f01cdb7"
INPUT_NAMES = "sha256:6578e46c08f59ce0f3b8932e59039fdbd3e8a258d60fae6e05f3c27fbd8e42b0"
MIGRATIONS = {
    "2026_12_18_000126_add_game_gachas.php": ("aae09b25ae576bc198e4e1615db31c3f689ad8d5", "constraint-extension"),
    "2026_12_19_000127_add_game_rounds.php": ("dd55daad4d87947f3e03b1cb5023fd2770bf3ff0", "game-backfill"),
    "2026_12_19_000128_add_game_catalog.php": ("8dad07a0b218e5b4b53182b6e15965aa10d7d631", "trigger-rollup"),
}
WRITERS = ["prize-exchange", "scheduled-publish", "univapay-receipts"]

# PostgreSQL 17, public schema only. Includes the replaced non-game functions, not application rows.
STAGES = (
    "66de517a1f47e04d4c26aeaac5703eb58efb26b811af220ae18357b2ef14c8c5",
    "ef37b87460fcf0f81808ef246339720842071f7927a7ddfd8431632d234c96ed",
    "cdc8f7dcda4a72487931240ed86d5d4a84a12b1f243bc3dd503e8346d8adc6fd",
    "a947be15a5277f87c7566e5a359ac94ba45dcb76f6bb41e073cead5ffdf0fafc",
)
SHARED_FUNCTIONS = """
      'v2_catalog_guard_canonical_draw_revision',
      'v2_catalog_guard_canonical_prize_scope',
      'v2_catalog_guard_canonical_version_prize_scope',
      'v2_catalog_guard_pinned_rank',
      'v2_catalog_guard_typed_version',
      'v2_catalog_validate_gacha_inventory_capacity',
      'v2_catalog_validate_probability_publish',
      'v2_draw_guard_gacha_type',
      'v2_login_guard_mutation',
      'v2_login_guard_ownership',
      'v2_probability_entry_precision_guard'"""
SCHEMA = f"""BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL statement_timeout='6s';
SET LOCAL lock_timeout='500ms';
WITH objects AS (
 SELECT 'T:'||tablename AS item FROM pg_tables WHERE schemaname='public'
 UNION ALL SELECT concat_ws(':','C',table_name,column_name,udt_name,is_nullable,column_default)
 FROM information_schema.columns WHERE table_schema='public'
 AND (table_name ~ '^game_' OR column_name IN ('game_parent_id','game_rank','game_csv_row','game_reference'))
 UNION ALL SELECT 'K:'||conrelid::regclass||':'||conname||':'||pg_get_constraintdef(oid)||':'||convalidated
 FROM pg_constraint WHERE connamespace='public'::regnamespace AND
 (conrelid::regclass::text ~ '^game_' OR conname IN ('catalog_gacha_type_check','draw_result_values_check')
 OR pg_get_constraintdef(oid) ~ 'game_')
 UNION ALL SELECT 'F:'||pg_get_functiondef(oid) FROM pg_proc WHERE pronamespace='public'::regnamespace
 AND (proname ~ '^game_' OR proname IN ({SHARED_FUNCTIONS}))
 UNION ALL SELECT 'R:'||pg_get_triggerdef(t.oid)||':'||t.tgenabled::text FROM pg_trigger t
 JOIN pg_class c ON c.oid=t.tgrelid JOIN pg_proc p ON p.oid=t.tgfoid
 WHERE c.relnamespace='public'::regnamespace AND NOT t.tgisinternal
 AND (c.relname ~ '^game_' OR p.proname ~ '^game_' OR p.proname IN ({SHARED_FUNCTIONS}))
 UNION ALL SELECT 'I:'||indexdef FROM pg_indexes WHERE schemaname='public' AND tablename ~ '^game_'
)
SELECT json_build_object('database',current_database(),
 'ledger',(SELECT json_agg(migration ORDER BY migration COLLATE "C") FROM public.migrations),
 'signature',(SELECT encode(sha256(convert_to(string_agg(item,chr(10) ORDER BY item COLLATE "C"),'UTF8')),'hex') FROM objects),
 'access',has_schema_privilege('public','CREATE') AND has_language_privilege('plpgsql','USAGE')
 AND (SELECT bool_and(pg_has_role(relowner,'USAGE')) FROM pg_class WHERE relnamespace='public'::regnamespace AND relkind='r')
 AND (SELECT bool_and(pg_has_role(proowner,'USAGE')) FROM pg_proc WHERE pronamespace='public'::regnamespace AND proname IN ({SHARED_FUNCTIONS})),
 'valid',NOT EXISTS (SELECT FROM pg_index WHERE indrelid::regclass::text ~ '^game_' AND NOT indisvalid));
ROLLBACK;"""

TOTALS = """BEGIN READ ONLY; SET LOCAL statement_timeout='6s';
WITH expected AS (
 SELECT parent_id,business_day,bet,count(*) AS rounds,sum(score) AS points
 FROM game_rounds g WHERE NOT EXISTS (SELECT FROM game_fixed_wins WHERE round_id=g.id)
 GROUP BY parent_id,business_day,bet
), actual AS (
 SELECT parent_id,business_day,bet,rounds,points FROM game_daily_returns WHERE rounds<>0 OR points<>0
)
SELECT json_build_object('database',current_database(),'ok',NOT EXISTS (
 (TABLE expected EXCEPT TABLE actual) UNION ALL (TABLE actual EXCEPT TABLE expected)));
ROLLBACK;"""


def registration(name, blob, source):
    expected, kind = MIGRATIONS[name]
    require(source == SOURCE and blob == expected, "game_migration_source_changed")
    return dict(file=name, kind=kind, ingress="fence", writers=list(WRITERS))


def selected(plan, names):
    sources = plan.get("sources", {})
    if not set(names).intersection(MIGRATIONS):
        return False
    require(plan.get("environment") == "old-test" and "ordinary_policy" in plan
            and plan["targets"] == list(simple.SERVICES)
            and sources == {PLATFORM: dict(pr=810, sha=SOURCE), SITE: dict(pr=344, sha=FRONT)}
            and plan["contract"] == CONTRACT and names == list(MIGRATIONS), "game_release_scope_changed")
    return True


def transition(settings, revision):
    pins = settings["database"]["writer_fence"]["unfenced_writer_inputs"]
    require(revision in ROUTES and simple.digest(sorted(pins)) == INPUT_NAMES
            and pins[ROUTE] == ROUTES and pins["apps/api/composer.lock"] == COMPOSER,
            "game_writer_transition_unknown")
    repo = settings["database"]["source_repository"]
    for ref in ROUTES:
        raw = host.run(["/usr/bin/git", "--no-replace-objects", "-C", repo, "ls-tree", ref, "--", *sorted(pins)])
        actual = {}
        for line in raw.decode().splitlines():
            item, path = line.split("\t")
            mode, kind, oid = item.split()
            expected = ("040000", "tree") if path == "apps/api/app/Http/Middleware" else ("100644", "blob")
            require((mode, kind) == expected, "game_writer_type_changed")
            actual[path] = oid
        require(actual == dict(pins, **{ROUTE: ROUTES[ref]}), "game_writer_inputs_changed")


def prefix(entries, baseline):
    require(len(baseline) == 125 and entries == {**baseline, **{k: v[0] for k, v in MIGRATIONS.items()}}
            and sorted(entries)[125:] == list(MIGRATIONS), "game_inventory_changed")


def stage(reading, inventory):
    done = len(reading["ledger"]) - 125
    require(0 <= done <= 3 and reading["ledger"] == [n[:-4] for n in inventory[:125+done]]
            and reading["valid"] is True and reading["access"] is True
            and reading["signature"] == STAGES[done], "game_schema_or_ledger_changed")
    return done


def reconcile(done, completed, executing=None):
    # An intent is evidence of a committed operation only alongside its exact ledger and schema.
    for i, name in enumerate(MIGRATIONS):
        state = completed.get("migrate/" + name)
        if i < done:
            require(state == "PASS" or (i == done - 1 and state == "STARTED"), "game_missing_migration_intent")
        elif name == executing and i == done:
            require(state == "STARTED", "game_intent_required")
        else:
            require(state is None, "game_unresolved_migration")


def inspect(settings, entries, plan=None, executing=None):
    import old_test_migration_host as db

    prefix(entries, db.files(settings, BASE))
    reading = db.read_database(settings, SCHEMA)
    done = stage(reading, sorted(entries))
    if plan is None:
        require(done == 0, "game_prior_effect_requires_reconciliation")
    else:
        journal = json.loads(host.checked_file(simple.SESSIONS / plan["session"] / "journal.json", True))
        require(journal["plan"] == simple.digest(plan), "game_journal_changed")
        completed = journal.get("completed", {})
        reconcile(done, completed, executing)
        if done or executing:
            require("writer_fence" in journal and all(completed.get("drain/" + w) == "PASS"
                    for w in WRITERS), "game_unfenced_effect")
        if executing:
            marker = journal["writer_fence"]
            root = Path(settings["database"]["writer_fence"]["permit_directory"])
            held = root / ("held-" + plan["session"])
            simple.trusted(held, private=True)
            st = held.stat()
            require(marker["plan"] == journal["plan"] and "release_started_ns" not in marker
                    and marker["permit"] == [st.st_dev, st.st_ino] and not (root / "deploy-open").exists()
                    and not any("resume/" + w in completed for w in WRITERS), "game_fence_lost")
        if done == 3:
            require(db.read_database(settings, TOTALS)["ok"] is True, "game_totals_changed")
    return reading["ledger"]


def mounted(current):
    return [m for m in current["Mounts"] if m["Destination"] == "/var/www/backend/.env"]
