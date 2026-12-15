"""Trusted OLD Test operator code. No PHP process is given a database connection."""

import hashlib
import json
import re

from plan_policy import IDENTIFIER, analyze, require

SHA = re.compile(r"[0-9a-f]{40}")
NAME = re.compile(r"\d{4}_\d\d_\d\d_(\d{6})_[a-z0-9_]+\.php", re.ASCII)
DIRECTORY = "apps/api/database/migrations-v2"


def numbers(names):
    result = {}
    for name in names:
        match = NAME.fullmatch(name)
        require(match and result.setdefault(match[1], name) == name,
                "migration allocation conflict: " + name)
    return result


def inventory(git, sha):
    require(SHA.fullmatch(sha) and git("cat-file", "-t", sha) == "commit", "expected fixed commit")
    entries = {}
    for record in git("ls-tree", "-r", sha + ":" + DIRECTORY).splitlines():
        meta, name = record.split("\t")
        if name == "README.md":
            continue
        require(re.fullmatch("100644 blob [0-9a-f]{40}", meta) and name not in entries,
                "invalid migration path or mode")
        entries[name] = meta.split()[-1]
    numbers(entries)
    require(entries, "empty source inventory")
    return entries


def scope(candidate, formal, main, selected, allocated):
    numbers([*formal, *main, *candidate, *allocated])
    require(formal.items() <= main.items() <= candidate.items(), "sync main or correct migration drift")
    require(selected and selected == sorted(set(selected)), "select files once in Laravel order")
    for name in selected:
        require(name in candidate and allocated.get(name) == candidate[name],
                "match the allocated and reviewed Git blob: " + name)


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def pending(entries, formal, selected, ledger, receipts):
    require(ledger == sorted(set(ledger)), "duplicate or unordered ledger")
    numbers([*entries, *ledger, *receipts])
    require(set(formal) <= set(ledger) and set(ledger) == set(formal) | set(receipts),
            "unexplained migration ledger: reconcile with deployed Formal first")
    for name, blob in receipts.items():
        require(SHA.fullmatch(blob) and (name not in entries or entries[name] == blob),
                "applied blob changed: restore it and add a forward migration")
    missing = sorted(set(entries) - set(ledger))
    require(missing == [f for f in selected if f not in ledger], "include all missing prerequisites")
    return missing


def check_review(item):
    queries = item["queries"]
    require(isinstance(queries, list) and queries and all(isinstance(q, str) and q for q in queries)
            and item["sql_sha256"] == digest(queries), "SQL evidence changed")
    impact = analyze(queries)
    review = item["review"]
    require(review["tier"] in ("A", "B") and (impact["tier"] == "A" or review["tier"] == "B"),
            "B: rehearse this change and check old writers")
    require(all(isinstance(review.get(k), str) and review[k].strip()
                for k in ("old_writes", "worker_provider_effects", "recovery")),
            "record compatibility and forward recovery")
    if review["tier"] == "B":
        require(review.get("rehearsal") and type(review.get("max_rows")) is int
                and 0 <= review["max_rows"] <= 1000000, "B: missing rehearsal or bounded row count")
    require(isinstance(review["grant"], dict), "explicit reviewed grants required")
    require(set(review["grant"]) <= set(impact["created"])
            and all(v in ("read", "write") for v in review["grant"].values()),
            "grant only reviewed new tables")
    return impact


def execute(cursor, item):
    from pglast import split
    from psycopg2 import sql

    impact = check_review(item)
    review = item["review"]
    for name in impact["replacements"]:
        cursor.execute("SELECT EXISTS (SELECT FROM pg_proc WHERE pronamespace='public'::regnamespace "
                       "AND proname=%s)", (name,))
        if cursor.fetchone()[0]:
            require(review["tier"] == "B" and review.get("replacement_impact"),
                    "B: existing routine requires replacement review")
    total = 0
    for query in item["queries"]:
        for command in split(query):
            cursor.execute(command)
            if cursor.rowcount > 0:
                total += cursor.rowcount
                require(total <= review.get("max_rows", 0), "row budget exceeded")
    for name, access in review["grant"].items():
        require(IDENTIFIER.fullmatch(name), "invalid grant")
        table = sql.Identifier("public", name)
        cursor.execute(sql.SQL("GRANT SELECT ON {} TO oldfast_app").format(table))
        if access == "write":
            cursor.execute(sql.SQL("GRANT INSERT,UPDATE ON {} TO oldfast_app").format(table))
            cursor.execute("SELECT pg_get_serial_sequence(%s,attname) FROM pg_attribute "
                           "WHERE attrelid=%s::regclass AND attnum>0 AND NOT attisdropped",
                           ("public." + name, "public." + name))
            for seq, in cursor.fetchall():
                if seq:
                    cursor.execute("SELECT relname FROM pg_class WHERE oid=%s::regclass "
                                   "AND relnamespace='public'::regnamespace AND relkind='S'", (seq,))
                    ident, = cursor.fetchone()
                    cursor.execute(sql.SQL("GRANT USAGE ON SEQUENCE {} TO oldfast_app").format(
                        sql.Identifier("public", ident)))
    return total


def apply(connection, plan, entries, formal):
    """One commit for the ordered set, public ledger, Fast receipts and grants."""
    names = [item["file"] for item in plan["steps"]]
    require(not connection.autocommit, "transactional driver required")
    require(names and names == sorted(set(names)) and SHA.fullmatch(plan["source"]),
            "invalid order or source")
    with connection, connection.cursor() as cursor:
        cursor.execute("SET LOCAL search_path=public; SET LOCAL lock_timeout='2s'; "
                       "SET LOCAL statement_timeout='30s'; SET LOCAL idle_in_transaction_session_timeout='30s'")
        cursor.execute("SELECT pg_try_advisory_xact_lock(741285061)")
        require(cursor.fetchone()[0], "another OLD Test migration is running")
        cursor.execute("LOCK TABLE public.migrations IN SHARE ROW EXCLUSIVE MODE")
        cursor.execute('SELECT migration FROM public.migrations ORDER BY migration COLLATE "C"')
        ledger = [row[0] + ".php" for row in cursor.fetchall()]
        cursor.execute("SELECT migration,blob FROM oldfast.applied")
        receipts = {stem + ".php": blob for stem, blob in cursor.fetchall()}
        todo = pending(entries, formal, names, ledger, receipts)
        for item in plan["steps"]:
            file = item["file"]
            require(item["blob"] == entries[file] and SHA.fullmatch(item["blob"]), "wrong selected blob")
            if file not in todo:
                continue
            total = execute(cursor, item)
            stem = file[:-4]
            cursor.execute("INSERT INTO public.migrations(migration,batch) "
                           "SELECT %s,coalesce(max(batch),0)+1 FROM public.migrations", (stem,))
            cursor.execute("INSERT INTO oldfast.applied(migration,blob) VALUES (%s,%s)", (stem, item["blob"]))
            cursor.execute("INSERT INTO oldfast.execution(migration,source,sql_digest,review_digest,tier,affected) "
                           "VALUES (%s,%s,%s,%s,%s,%s)",
                           (stem, plan["source"], item["sql_sha256"], digest(item["review"]),
                            item["review"]["tier"], total))
    return todo
