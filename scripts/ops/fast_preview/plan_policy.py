"""PostgreSQL plan policy. Parse only an operator-inspected, digest-bound plan."""

import json
import re

IDENTIFIER = re.compile(r"[a-z][a-z0-9_]{0,62}", re.ASCII)
PROTECTED = {"content_banner_import_jobs", "content_banner_import_rows", "content_banner_asset_operations",
             "migrations", "outbox_messages", "admin_sessions", "user_sessions",
             "user_remember_devices", "password_reset_tokens", "idempotency_records",
             "sms_verification_challenges", "user_email_verifications", "admin_invitations",
             "user_email_change_requests"}
ALLOWED = {"CreateStmt", "AlterTableStmt", "IndexStmt", "UpdateStmt",
           "CreateFunctionStmt", "CreateTrigStmt", "InsertStmt"}
# PostgreSQL's parser identifies nested commands too, including writable CTEs.
BLOCK = {"DeleteStmt", "TruncateStmt", "DropStmt", "TransactionStmt", "CopyStmt",
         "CallStmt", "DoStmt", "VariableSetStmt", "IntoClause", "LockStmt"}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def walk(value):
    if isinstance(value, dict):
        for tag, node in value.items():
            yield tag, node
            yield from walk(node)
    elif isinstance(value, list):
        for item in value:
            yield from walk(item)


def relation(node):
    name = node["relname"]
    require(IDENTIFIER.fullmatch(name) and name not in PROTECTED
            and node.get("schemaname", "public") == "public"
            and "catalogname" not in node and node.get("relpersistence", "p") == "p",
            "C: protected or non-public relation")
    return name


def inspect_tree(stmt, node=None):
    for tag, detail in walk(stmt):
        require(tag not in BLOCK, "C: forbidden command " + tag)
        if tag == "RangeVar":
            relation(detail)
        if tag in ("UpdateStmt", "InsertStmt"):
            require(detail is node, "C: nested mutation")
        if tag == "FuncCall":
            func = [n["String"]["sval"] for n in detail["funcname"]]
            require(len(func) == 1 and func[0] in {
                "coalesce", "now", "lower", "upper", "length", "concat", "round",
                "btrim", "replace", "abs", "gen_random_uuid", "jsonb_build_object",
                "count", "max", "min", "sum", "nullif"}, "C: unreviewable call")


def check_function(raw, node):
    from pglast import parse_plpgsql
    from pglast.parser import scan
    names = [item["String"]["sval"] for item in node["funcname"]]
    require(len(names) == 1 or (len(names) == 2 and names[0] == "public"),
            "C: non-public function")
    require(IDENTIFIER.fullmatch(names[-1]) and not node.get("is_procedure"),
            "C: ordinary functions only")
    options = {item["DefElem"]["defname"]: item["DefElem"].get("arg") for item in node["options"]}
    require(set(options) <= {"language", "as", "volatility", "strict"}
            and options["language"]["String"]["sval"] == "plpgsql",
            "C: only invoker PL/pgSQL functions")
    # Never parse PL/pgSQL by splitting at semicolons. Reject dynamic SQL and
    # DML inside functions. Inspect nested SQL with the PostgreSQL parser.
    for tag, item in walk(parse_plpgsql(raw)):
        if tag.startswith("PLpgSQL_stmt_"):
            require(tag in {"PLpgSQL_stmt_block", "PLpgSQL_stmt_if", "PLpgSQL_stmt_case",
                            "PLpgSQL_stmt_return", "PLpgSQL_stmt_assign", "PLpgSQL_stmt_execsql",
                            "PLpgSQL_stmt_raise", "PLpgSQL_stmt_return_query"}
                    and not item.get("dynquery"), "C: dynamic or side-effecting function")
        if tag == "PLpgSQL_expr":
            query, mode = item["query"], item.get("parseMode", 0)
            if mode in (3, 4, 5):  # PostgreSQL assignment parse modes
                tokens = scan(query)
                end = mode * 2 - 5
                require(len(tokens) > end and tokens[end].name in ("COLON_EQUALS", "ASCII_61")
                        and all(t.name == "ASCII_46" for t in tokens[1:end:2]),
                        "C: simple assignment required")
                query = query[tokens[end].end + 1:]
            require(mode in (0, 2, 3, 4, 5), "C: unsupported function expression")
            stmt, = statements(("SELECT " if mode else "") + query)
            require(set(stmt) == {"SelectStmt"}, "C: function must not mutate other rows")
            inspect_tree(stmt)
    return names[-1]


def statements(sql):
    from pglast.parser import parse_sql_json
    return [item["stmt"] for item in json.loads(parse_sql_json(sql))["stmts"]]


def analyze(queries):
    from pglast import split
    conditional = False
    created, functions, touched, replacements = set(), set(), set(), set()
    for sql in queries:
        require("\0" not in sql, "invalid SQL input")
        for raw in split(sql):
            stmt, = statements(raw)
            kind, node = next(iter(stmt.items()))
            require(kind in ALLOWED, "C: unsupported or destructive statement " + kind)
            inspect_tree(stmt, node)
            if kind == "CreateFunctionStmt":
                name = check_function(raw, node)
                functions.add(name)
                if node.get("replace"):
                    replacements.add(name)
                continue
            target = relation(node["relation"])
            touched.add(target)
            if kind == "CreateStmt":
                require(not node.get("if_not_exists") and not node.get("inhRelations")
                        and not node.get("partbound"), "C: require an independent new table")
                created.add(target)
            elif kind == "AlterTableStmt":
                for change in node["cmds"]:
                    command = change["AlterTableCmd"]
                    op = command["subtype"]
                    require(op in {"AT_AddColumn", "AT_AddConstraint", "AT_ColumnDefault",
                                   "AT_ValidateConstraint", "AT_SetNotNull", "AT_AlterConstraint"},
                            "C: incompatible ALTER operation " + op)
                    if op == "AT_ColumnDefault":
                        require("def" in command, "C: removing defaults needs individual review")
                    if op == "AT_AddColumn":
                        col = command["def"]["ColumnDef"]
                        constraints = {d["contype"] for k, d in walk(col) if k == "Constraint"}
                        require(target in created or "CONSTR_NOTNULL" not in constraints
                                or "CONSTR_DEFAULT" in constraints, "C: missing default for old inserts")
                        conditional |= target not in created and bool(constraints)
                    else:
                        conditional |= target not in created
            elif kind == "IndexStmt":
                require(not node.get("concurrent") and not node.get("if_not_exists"),
                        "C: transactional index required")
                conditional |= target not in created
            elif kind == "CreateTrigStmt":
                fn = [x["String"]["sval"] for x in node["funcname"]]
                require(len(fn) == 1 and fn[0] in functions, "C: include the trigger function")
                conditional |= target not in created or bool(node.get("replace"))
            else:
                # UPDATE and INSERT...SELECT must be bounded and explicitly reviewed.
                require(kind != "UpdateStmt" or node.get("whereClause"), "C: unbounded update")
                conditional = True
    require(touched or functions, "empty migration")
    return dict(tier="B" if conditional else "A", created=sorted(created),
                touched=sorted(touched), replacements=sorted(replacements))
