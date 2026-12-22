import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/ops"))
import old_test_fenced_release as fence
import old_test_game as game
import old_test_game_runtime as runtime
import old_test_game_timer as timer
import old_test_migration_host as db
import old_test_simple as simple
from old_test_simple_source import Hold, PLATFORM, SITE


class GameDeployment(unittest.TestCase):
    def setUp(self):
        self.plan = dict(environment="old-test", targets=list(simple.SERVICES), ordinary_policy="registered",
                         sources={PLATFORM: dict(pr=810, sha=game.SOURCE), SITE: dict(pr=344, sha=game.FRONT)},
                         contract=game.CONTRACT, migration=dict(files=list(game.MIGRATIONS),
                                                               writers=list(game.WRITERS), backup=False))
        self.baseline = {str(i).zfill(6) + ".php": str(i) for i in range(125)}
        self.entries = {**self.baseline, **{k: v[0] for k, v in game.MIGRATIONS.items()}}
        self.names = sorted(self.entries)

    def test_game_http_continuation_scope(self):
        import old_test_game_http as http

        plan = dict(self.plan, session=http.SESSION)
        binding = simple.digest(plan)
        done = {"prepare-build/api+admin": "PASS", "prepare-build/storefront": "PASS",
                "switch/admin": "PASS", "switch/api": "STARTED"}
        done.update({"drain/" + name: "PASS" for name in game.WRITERS})
        done.update({"migrate/" + name: "PASS" for name in game.MIGRATIONS})
        journal = dict(plan=binding, completed=done, writer_fence=dict(plan=binding),
                       results=dict(admin="PASS", api="FAIL"))
        http.scope(plan, journal)
        for mutation in (dict(terminal="Technical PASS"), dict(plan="drift"),
                         dict(writer_fence=dict(plan=binding, release_started_ns=1)),
                         dict(completed=dict(done, **{"switch/api": "PASS"})),
                         dict(completed=dict(done, **{"switch/storefront": "STARTED"})),
                         dict(completed=dict(done, **{"migrate/" + next(iter(game.MIGRATIONS)): "STARTED"}))):
            with self.assertRaises(Hold):
                http.scope(plan, dict(journal, **mutation))
        with self.assertRaises(Hold):
            http.scope(dict(plan, session="other"), journal)

    def test_http_projection_never_changes_measured_networks_or_other_commands(self):
        import old_test_game_http as http

        private = {"private": {"NetworkID": "a"}}
        current = dict(Config=dict(Cmd=http.FIXED), NetworkSettings=dict(Networks=private))
        self.assertEqual(http.measured(current)["NetworkSettings"]["Networks"], private)
        token = http.PRIVATE.set(("private", "egress", "b"))
        try:
            before = http.measured(current)
            self.assertEqual(before["Config"]["Cmd"], http.ORIGINAL)
            self.assertEqual(before["NetworkSettings"]["Networks"]["egress"]["NetworkID"], "b")
            self.assertEqual(current["Config"]["Cmd"][-1], "--no-reload")
            self.assertEqual(list(private), ["private"])
            with self.assertRaises(Hold):
                http.measured(dict(current, Config=dict(Cmd=http.FIXED + ["--env=other"])))
            with self.assertRaises(Hold):
                http.measured(dict(current, NetworkSettings=dict(Networks={"other": {}})))
            changed = dict(current, NetworkSettings=dict(Networks=dict(private, egress={"NetworkID": "x"})))
            self.assertNotEqual(http.measured(changed), before)
        finally:
            http.PRIVATE.reset(token)

    def test_http_repair_requires_owned_fence_before_any_switch(self):
        import old_test_game_http as http

        entry = {"identity": "asset"}
        settings = dict(database=dict(private_network="test_v2_private"),
                        containers={"api": {"game_mount": {}}})
        with (patch.object(http, "scope"), patch.object(http.host, "config", return_value=settings),
              patch.object(simple, "asset", return_value="asset"), patch.object(http.host, "cached", return_value=entry),
              patch.object(http.host.canonical, "decoded", return_value=[dict(Name="test_v2_api_egress", Id="id")]),
              patch.object(fence, "select") as select, patch.object(http.host.canonical, "run") as run):
            select.return_value.owned.side_effect = Hold("lost")
            with self.assertRaisesRegex(Hold, "lost"):
                http.repair({}, {"assets": {"api": entry}}, None, None, None, None)
            run.assert_not_called()
            self.assertIsNone(http.PRIVATE.get())

    def test_exact_enrollment(self):
        records = {}
        settings = {"database": {"reviewed_additions": records}}
        for name, (blob, kind) in game.MIGRATIONS.items():
            with self.assertRaisesRegex(Hold, "registration_required"):
                db.classification(settings, game.SOURCE, name, blob)
            records[blob] = game.registration(name, blob, game.SOURCE)
            self.assertEqual(db.classification(settings, game.SOURCE, name, blob)["kind"], kind)
            for source, oid in [(game.BASE, blob), (game.SOURCE, "0" * 40)]:
                with self.assertRaises(Hold):
                    db.classification(settings, source, name, oid)
            for attr, value in [("writers", []), ("ingress", "online"), ("kind", "additive")]:
                with patch.dict(records[blob], {attr: value}), self.assertRaises(Hold):
                    db.classification(settings, game.SOURCE, name, blob)
        with patch.object(db.host.canonical, "source_bytes", return_value=b"<?php DB::unprepared();"):
            settings["database"]["source_repository"] = "."
            with self.assertRaisesRegex(Hold, "requires_classification"):
                db.classification(settings, game.SOURCE, "another.php", "0" * 40)

    def test_combined_only(self):
        names = list(game.MIGRATIONS)
        self.assertTrue(game.selected(self.plan, names))
        for files in [names[1:], names[::-1], names + ["other.php"]]:
            with self.assertRaises(Hold):
                game.selected(self.plan, files)
        for change in [dict(sources={}), dict(targets=["api"]), dict(contract="wrong"), dict(environment="other")]:
            with self.assertRaises(Hold):
                game.selected(dict(self.plan, **change), names)
        game.prefix(self.entries, self.baseline)
        for patchset in [{self.names[0]: "tampered"}, {names[0]: "bad"}, {"extra.php": "other"}]:
            with self.assertRaises(Hold):
                game.prefix({**self.entries, **patchset}, self.baseline)

    def test_restart_proof(self):
        completed = {}
        for n, signature in enumerate(game.STAGES):
            reading = dict(ledger=[v[:-4] for v in self.names[:125+n]], access=True, valid=True, signature=signature)
            self.assertEqual(game.stage(reading, self.names), n)
            for bad in [dict(signature="unknown"), dict(valid=False), dict(access=False), dict(ledger=[])]:
                with self.assertRaises(Hold):
                    game.stage(dict(reading, **bad), self.names)
            game.reconcile(n, completed)
            if n:
                with self.assertRaises(Hold):
                    game.reconcile(n, {})
            if n < 3:
                name = self.names[125+n]
                completed["migrate/" + name] = "STARTED"
                with self.assertRaises(Hold):
                    game.reconcile(n, completed)
                game.reconcile(n, completed, name)
                game.reconcile(n + 1, completed)
                completed["migrate/" + name] = "PASS"
                with self.assertRaises(Hold):
                    game.reconcile(n, completed)

    def test_fence_pair(self):
        pins = {game.ROUTE: game.ROUTES.copy(), "apps/api/composer.lock": game.COMPOSER, "shared": "1"*40}
        site = {"database": {"writer_fence": {"unfenced_writer_inputs": pins}, "source_repository": "."}}

        def tree(cmd):
            src = cmd[cmd.index("--") - 1]
            return "".join(f"100644 blob {oid}\t{name}\n"
                           for name, oid in {**pins, game.ROUTE: game.ROUTES[src]}.items()).encode()

        with patch.object(game, "INPUT_NAMES", simple.digest(sorted(pins))), patch.object(game.host, "run", tree):
            for source in (game.BASE, game.SOURCE):
                game.transition(site, source)
            with self.assertRaises(Hold):
                game.transition(site, "0"*40)
            for change in [{"new": "0"*40}, {game.ROUTE: game.ROUTES[game.BASE]},
                           {"apps/api/composer.lock": "0"*40}]:
                with patch.dict(pins, change), self.assertRaises(Hold):
                    game.transition(site, game.SOURCE)
            with patch.object(game.host, "run", lambda cmd: tree(cmd).replace(b"1"*40, b"2"*40)), self.assertRaises(Hold):
                game.transition(site, game.SOURCE)

    def test_private_mount_and_conflict(self):
        env = {}
        model = {"services": {"test-api": {"environment": env, "volumes": []}}}
        with patch.dict(env, V2_GAME_PLAYER_KEY="conflict"), self.assertRaises(Hold):
            runtime.project_mount(model)
        runtime.project_mount(model)
        self.assertEqual(env, {})
        self.assertTrue(model["services"]["test-api"]["volumes"][0]["read_only"])
        with self.assertRaises(Hold):
            runtime.project_mount(model)
        with tempfile.TemporaryDirectory() as d, patch.object(runtime, "KEY_FILE", Path(d)/"input"):
            with patch.object(simple, "trusted"):
                with self.assertRaises(FileNotFoundError):
                    runtime.secret()
                runtime.KEY_FILE.write_bytes(b"V2_GAME_PLAYER_KEY=short\n")
                with self.assertRaises(Hold):
                    runtime.secret()
                runtime.KEY_FILE.write_bytes(b"V2_GAME_PLAYER_KEY="+os.urandom(48).hex().encode()+b"\n")
                with patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 1)) as run:
                    with self.assertRaisesRegex(Hold, "effective_setting"):
                        runtime.probe(["php"])
                    self.assertIs(run.call_args.kwargs["stdout"], subprocess.DEVNULL)
                    self.assertNotIn(runtime.secret().decode(), str(run.call_args.args))

    def test_timer_rejects_wrong_generation_or_missing_mount(self):
        cfg = {"Labels": {"org.opencontainers.image.revision": game.SOURCE}}
        mount = dict(Type="bind", Source=str(runtime.KEY_FILE), Destination=runtime.DEST, RW=False)
        api = dict(Config=dict(cfg, Env=[]), Image="new", Mounts=[mount])
        asset = dict(source=game.SOURCE, revision=game.SOURCE, repository=PLATFORM, target="old-test",
                     role="api", identity="new", verified_local_identity="new")
        with patch.object(runtime.host, "cached_source", return_value=asset):
            runtime.admitted(api, game.SOURCE)
            for change in [dict(Image="old"), dict(Mounts=[]), dict(Mounts=[dict(mount, RW=True)])]:
                with self.assertRaises(Hold):
                    runtime.admitted(dict(api, **change), game.SOURCE)

    def test_timer_refuses_unowned_or_duplicate_dispatch(self):
        with self.assertRaises(Hold):
            timer.run("rebuild-returns")
        with tempfile.TemporaryDirectory() as d, patch.object(simple, "SESSIONS", Path(d)):
            (Path(d)/".game-running.json").touch()
            with patch.object(simple, "installed_entry"), patch.object(simple, "runtime_lock",
                    return_value=contextlib.nullcontext()), patch.object(subprocess, "run") as execute:
                with self.assertRaisesRegex(Hold, "reconciliation"):
                    timer.run("publish")
                execute.assert_not_called()

    def test_game_fence_and_partial_journal(self):
        self.plan["session"] = "GAME-TEST-20261222"
        journal = dict(plan=simple.digest(self.plan), assets={"api": {}}, completed={})
        with tempfile.TemporaryDirectory() as folder, contextlib.ExitStack() as stack:
            root = Path(folder)
            for name in ("deploy-open", "human-open"):
                (root/name).touch()
            spec = {"permit_directory": folder}
            site = {"database": {"writer_fence": spec}}
            stack.enter_context(patch.object(simple, "trusted"))
            stack.enter_context(patch.object(fence, "prepared_image_evidence",
                                side_effect=lambda *_: contextlib.nullcontext(lambda: None)))
            stack.enter_context(patch.object(fence.host, "checked_file", side_effect=lambda *_: json.dumps(journal)))
            stack.enter_context(patch.object(db, "files", return_value=self.baseline))
            read = stack.enter_context(patch.object(db, "read_database"))
            gate = fence.WriterFence(self.plan, spec, journal, lambda _: None, lambda: None)
            gate.verify = lambda *args: True
            with patch.object(runtime, "candidate", side_effect=Hold("probe")), self.assertRaises(Hold):
                gate.enter()
            self.assertNotIn("writer_fence", journal)
            timer.permits(site)
            with patch.object(runtime, "candidate"):
                gate.enter()
            with self.assertRaises((Hold, OSError)):
                timer.permits(site)
            journal["completed"].update({"drain/" + w: "PASS" for w in game.WRITERS})
            for n, name in enumerate(game.MIGRATIONS):
                read.return_value = dict(ledger=[v[:-4] for v in self.names[:125+n]], access=True,
                                         valid=True, signature=game.STAGES[n])
                game.inspect(site, self.entries, self.plan)
                journal["completed"]["migrate/" + name] = "STARTED"
                game.inspect(site, self.entries, self.plan, name)
                with self.assertRaises(Hold):
                    game.inspect(site, self.entries, self.plan)
                read.return_value.update(signature=game.STAGES[n+1], ok=True)
                read.return_value["ledger"].append(name[:-4])
                game.inspect(site, self.entries, self.plan)
                journal["completed"]["migrate/" + name] = "PASS"
            read.return_value.update(ok=False)
            with self.assertRaisesRegex(Hold, "totals"):
                game.inspect(site, self.entries, self.plan)
            gate.release()
            timer.permits(site)

    def test_timer_requires_confirmed_exit_and_persists_unknown(self):
        with tempfile.TemporaryDirectory() as folder, contextlib.ExitStack() as stack:
            root = Path(folder)
            bindings = root / "bindings"
            site = dict(machine=hashlib.sha256(b"mock").hexdigest(), game_timers=["publish", "purge"])
            registry = json.dumps(dict(site=site, environment="old-test")).encode()
            adoption = dict(registry_sha256="sha256:" + hashlib.sha256(registry).hexdigest())
            stack.enter_context(patch.multiple(simple, SESSIONS=root, BINDINGS=bindings))
            stack.enter_context(patch.object(simple, "installed_entry"))
            stack.enter_context(patch.object(simple, "runtime_lock", side_effect=lambda: contextlib.nullcontext(lambda: None)))
            stack.enter_context(patch.object(Path, "read_bytes", return_value=b"mock"))
            stack.enter_context(patch.object(timer, "permits"))
            stack.enter_context(patch.object(timer, "active", return_value=game.SOURCE))
            stack.enter_context(patch.object(timer.host, "container", return_value=dict(Id="api", Image="live")))
            stack.enter_context(patch.object(timer.host, "checked_file", side_effect=lambda p, _:
                                registry if p == bindings else json.dumps(dict(current_adoption=adoption))))
            execute = stack.enter_context(patch.object(subprocess, "run"))
            with patch.object(simple, "canonical_idle"), contextlib.redirect_stdout(io.StringIO()):
                for job, code in (("publish", 0), ("purge", 0), ("publish", 1)):
                    execute.return_value = subprocess.CompletedProcess([], code)
                    with self.assertRaises(Hold) if code else contextlib.nullcontext():
                        timer.run(job)
                    self.assertIn("v2:game-gachas:" + job, execute.call_args.args[0])
                    self.assertEqual((root / ".game-running.json").exists(), bool(code))
            with self.assertRaisesRegex(Hold, "reconciliation"):
                timer.run("purge")
            self.assertEqual(execute.call_count, 3)
