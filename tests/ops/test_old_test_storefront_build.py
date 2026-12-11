import contextlib
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tarfile
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/ops"))
import old_test_storefront_host as storefront


class StorefrontBuildTest(unittest.TestCase):
    def test_registration_and_release_specific_node(self):
        current = dict(node_version="v22.24.0", node="/opt/oripa-old-test/node/v22.24.0/bin/node",
                       node_digest="sha256:" + "1"*64)
        old = dict(node_version="v22.23.5", node="/opt/oripa-old-test/node/v22.23.5/bin/node",
                   node_digest="sha256:" + "2"*64)
        spec = dict(current, retained_nodes={"previous": old})
        manifest = dict(node=old["node"], node_version=old["node_version"], node_sha256="2"*64)
        with patch.object(storefront.simple, "trusted"), patch.object(storefront, "ref", return_value=old["node_digest"]), \
                patch.object(storefront.host, "run", return_value=b"v22.23.5"):
            self.assertEqual(storefront.release_node(spec, "previous", manifest), Path(old["node"]))
            with self.assertRaisesRegex(ValueError, "node_update"):
                storefront.release_node(spec, "new", manifest)
            with self.assertRaisesRegex(ValueError, "manifest_node"):
                storefront.release_node(spec, "previous", dict(manifest, node_sha256="1"*64))
            with self.assertRaisesRegex(ValueError, "node_path"):
                storefront.enrolled_node(dict(current, node="/usr/bin/node"))
        def unit(node, directory):
            return (f'ExecStart="{node}" "{directory}/node_modules/next/dist/bin/next" "start" '
                    '"--hostname" "127.0.0.1" "--port" "3241"\n').encode()
        template = storefront.unit_template(unit(old["node"], "/release/old"), "/release/old", old["node"])
        self.assertEqual(template.replace(b"BOUND_NODE", current["node"].encode())
                         .replace(b"BOUND_RELEASE", b"/release/new"), unit(current["node"], "/release/new"))
        with self.assertRaisesRegex(ValueError, "unit_command"):
            storefront.unit_template(unit(old["node"], "/release/new"), "/release/new", current["node"])

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.release = self.root / "release"
        self.release.mkdir(mode=0o700)

    def unpack(self, entries):
        stream = io.BytesIO()
        with tarfile.open(fileobj=stream, mode="w") as archive:
            for name, kind, value in entries:
                info = tarfile.TarInfo(name)
                info.type = kind
                info.mode = 0o6777
                info.mtime = 42
                if kind == tarfile.REGTYPE:
                    info.size = len(value)
                    archive.addfile(info, io.BytesIO(value))
                else:
                    info.linkname = value
                    archive.addfile(info)
        stream.seek(0)
        storefront.unpack_release(stream, self.release)

    def test_private_staging_and_forward_dependency_link(self):
        self.unpack([(".", tarfile.DIRTYPE, ""), ("./node_modules", tarfile.DIRTYPE, ""),
                     ("./node_modules/next", tarfile.SYMTYPE, "pkg"),
                     ("./node_modules/pkg", tarfile.DIRTYPE, ""),
                     ("./node_modules/pkg/cli", tarfile.REGTYPE, b"runtime")])
        cli = self.release / "node_modules/next/cli"
        self.assertEqual(cli.read_bytes(), b"runtime")
        self.assertEqual(stat.S_IMODE(cli.stat().st_mode), 0o755)
        self.assertEqual(cli.stat().st_mtime, 42)
        self.assertEqual(stat.S_IMODE(self.release.stat().st_mode), 0o700)

    def test_staged_http_requires_node_in_the_exact_unit_and_a_private_namespace(self):
        proc = self.root / "fixture-process"
        (proc / "ns").mkdir(parents=True)
        node = self.root / "node"
        node.touch()
        (proc / "exe").symlink_to(node)
        unit = "oldtest-simple-stage-a.service"
        group = proc / "cgroup"
        group.write_text("0::/system.slice/" + unit + "\n")
        namespace = proc / "ns/net"
        namespace.symlink_to("/proc/self/ns/net")
        def probe(args, *, pass_fds, **kwargs):
            fd, = pass_fds
            self.assertIn("--net=/proc/self/fd/" + str(fd), args)
            self.assertTrue(os.path.samestat(os.fstat(fd), namespace.stat()))
            return SimpleNamespace(returncode=0, stdout=b"200")
        with patch.object(subprocess, "run", side_effect=probe) as curl:
            with self.assertRaisesRegex(ValueError, "not_isolated"):
                storefront.staged_http(proc, unit, node)
            namespace.unlink()
            namespace.touch()  # namespace-fd transport fixture
            group.write_text("0::/system.slice/" + unit + "-other\n")
            with self.assertRaisesRegex(ValueError, "not_isolated"):
                storefront.staged_http(proc, unit, node)
            group.write_text("0::/system.slice/" + unit + "\n")
            with self.assertRaisesRegex(ValueError, "not_isolated"):
                storefront.staged_http(proc, unit, group)
            curl.assert_not_called()
            self.assertTrue(storefront.staged_http(proc, unit, node))

    def test_staged_service_waits_for_exec_and_stops_on_isolation_failure(self):
        commands = []
        def run(argv):
            commands.append(argv)
            if argv[-2:] == ["MainPID", "--value"]:
                return b"12"
            if argv[-2:] == ["Transient", "--value"]:
                return b"yes"
            return b""
        with patch.object(storefront.host, "run", side_effect=run), \
                patch.object(storefront, "staged_http", side_effect=storefront.simple.Hold("staged_listener_not_isolated")):
            with self.assertRaisesRegex(ValueError, "not_isolated"):
                storefront.staged_listener({}, self.release, {"node": "/node", "user": "fixture"}, lambda: None)
        self.assertIn("--service-type=exec", commands[0])
        self.assertIn("--property=PrivateNetwork=yes", commands[0])
        self.assertEqual(commands[-1][1], "stop")
        self.assertIn("--unit=" + commands[-1][2], commands[0])

    def test_proof_of_untouched_serving_unit_rejects_partial_or_ambiguous_state(self):
        s = storefront.simple
        plan = dict(targets=["storefront"], workers={}, ordinary_policy="policy", configuration="config",
                    migration=dict(files=[], writers=[], backup=False), contract="contract", previous={"storefront": "old"})
        item = dict(identity="new", source="source")
        receipt = dict(result="PASS", measured=20, expires=100, binding=storefront.security_scope(plan, item, 100))
        receipt["receipt_digest"] = s.digest([receipt["binding"], 20])
        journal = dict(plan=s.digest(plan), completed={"prepare-build/storefront":"PASS", "switch/storefront":"STARTED"},
                       assets={"storefront":item}, results={"storefront":"FAIL"}, security={"switch/storefront":dict(
                           binding=s.digest(receipt["binding"]), measured=20, expires=100, receipt_digest=receipt["receipt_digest"])})
        for name, value in (("plan", plan), ("journal", journal), ("storefront-health", receipt),
                            ("storefront-build-progress", dict(plan=s.digest(plan), source="source", built=True, publication=item))):
            (self.root / (name + ".json")).write_text(json.dumps(value))
        old = "old.service"
        new = "next.service"
        state = dict(ExecMainStartTimestamp="@1", ActiveEnterTimestamp="@1", NRestarts="0", MainPID="12", ExecMainPID="12")
        target = dict(LoadState="not-found", ActiveState="inactive", SubState="dead", MainPID="0", FragmentPath="")
        transient = [b""]
        def run(argv):
            if "list-units" in argv:
                return transient[0]
            if "list-jobs" in argv:
                return b""
            unit = state if old in argv else target
            return "\n".join(k + "=" + v for k, v in unit.items()).encode()
        def prove():
            return storefront.confirm_pre_handover(plan, self.root, "new", lambda: None)
        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.object(s, "trusted"))
            stack.enter_context(patch.object(storefront.host, "config", return_value={"routes":{}}))
            stack.enter_context(patch.object(storefront, "local_asset", return_value=item))
            stack.enter_context(patch.object(storefront, "paths", return_value=({},self.root,new)))
            stack.enter_context(patch.object(storefront, "live", return_value=(old,self.release,b"unit")))
            manifest = stack.enter_context(patch.object(storefront, "ref", return_value="old"))
            stack.enter_context(patch.object(storefront.host, "run", side_effect=run))
            stack.enter_context(patch.object(storefront, "serving_plan", return_value={}))
            stack.enter_context(patch.object(storefront.host, "pinned", return_value={"route":lambda *args: {}}))
            http = stack.enter_context(patch.object(s, "http_health", return_value=dict(
                internal=200, external=401, tls=True, proxy_route=True, challenge='Basic realm="Restricted"')))
            self.assertEqual(prove(), "untouched")  # expired receipt proves provenance only
            for fields, key, wrong in ((state, "NRestarts", "1"), (state, "ActiveEnterTimestamp", "@9999999999"),
                                        (target, "LoadState", "loaded"), (target, "MainPID", "123")):
                with self.subTest(key=key), patch.dict(fields, {key: wrong}), self.assertRaises(ValueError):
                    prove()
            marker = self.root / "storefront-fallback.json"
            marker.touch()
            with self.assertRaisesRegex(ValueError, "handover_may_have_started"):
                prove()
            marker.unlink()
            transient[0] = b"oldtest-simple-stage-live.service"
            with self.assertRaisesRegex(ValueError, "staging_busy"):
                prove()
            transient[0] = b""
            manifest.return_value = "new"
            with self.assertRaisesRegex(ValueError, "handover_may_have_started"):
                prove()
            manifest.return_value = "old"
            http.return_value["internal"] = 503
            with self.assertRaisesRegex(ValueError, "http_health_failed"):
                prove()
            receipt["binding"]["source"] = "other"
            (self.root / "storefront-health.json").write_text(json.dumps(receipt))
            with self.assertRaisesRegex(ValueError, "receipt_changed"):
                prove()

    def test_invalid_members_do_not_publish(self):
        cases = [
            [("../invalid", tarfile.REGTYPE, b"x")],
            [("missing/file", tarfile.REGTYPE, b"x")],
            [("special", tarfile.FIFOTYPE, "")],
            [("bad-link", tarfile.SYMTYPE, "../invalid")],
            [("dangling-link", tarfile.SYMTYPE, "missing")],
            [("alias", tarfile.SYMTYPE, "missing"), ("alias/file", tarfile.REGTYPE, b"x")],
            [("collision", tarfile.REGTYPE, b"one"), ("collision", tarfile.REGTYPE, b"two")],
        ]
        for i, case in enumerate(cases):
            with self.subTest(case=case):
                self.release = self.root / str(i)
                self.release.mkdir(mode=0o700)
                with self.assertRaises((storefront.simple.Hold, OSError, tarfile.TarError)):
                    self.unpack(case)
        self.assertFalse((self.root / "invalid").exists())

    def test_resume_publication_verifies_sealed_release_before_registration(self):
        simple = storefront.simple
        plan = {
            "session": "SF-TEST",
            "targets": ["storefront"],
            "contract": "sha256:" + "d" * 64,
            "sources": {storefront.SITE: {"pr": 1, "sha": "a" * 40}},
            "recipes": {"storefront": "sha256:" + "e" * 64},
        }
        session = self.root / plan["session"]
        session.mkdir()
        asset_dir = self.root / "assets/storefront"
        asset_dir.mkdir(parents=True)
        for directory in [".next/server", ".next/static", "node_modules/next/dist/bin"]:
            (self.release / directory).mkdir(parents=True)
        for name in [".next/BUILD_ID", ".next/required-server-files.json", "pnpm-lock.yaml",
                     ".next/server/page", "node_modules/next/dist/bin/next"]:
            (self.release / name).write_text("fixture")
        manifest = self.release / "artifact-manifest.json"
        node = self.root / "node"
        node.write_bytes(b"fixture")
        manifest.write_text(json.dumps(dict(target="old-test", source_sha="a"*40, gtm_enabled=False, gtm_id=None,
                                            node=str(node), node_sha256=storefront.ref(node)[7:], node_version="v22.fixture",
                                            contract=plan["contract"], recipe=plan["recipes"]["storefront"],
                                            build_id="fixture", compiled_sha256=storefront.built_files(self.release))))
        identity = storefront.ref(manifest)
        item = dict(target="old-test", role="storefront", repository=storefront.SITE, source="a" * 40,
                    recipe=plan["recipes"]["storefront"], contract=plan["contract"], identity=identity,
                    verified_local_identity=identity, runtime="next start", dependencies_verified=True,
                    vendored_contract_verified=True)
        spec = dict(repository=str(self.root), node=str(node), node_digest=storefront.ref(node),
                    node_version="v22.fixture", build_root=str(self.root / "removed-scratch"))
        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.object(simple, "SESSIONS", self.root))
            stack.enter_context(patch.object(simple, "trusted"))
            stack.enter_context(patch.object(storefront, "paths", return_value=(spec, self.release, "unit")))
            stack.enter_context(patch.object(storefront.host, "approved", return_value=(session, {})))
            stack.enter_context(patch.object(storefront.host, "config", return_value={"storefront": spec}))
            current_recipe = stack.enter_context(patch.object(storefront, "recipe", return_value=item["recipe"]))
            stack.enter_context(patch.object(storefront, "enrolled_node", return_value=node))
            guard = lambda: None
            with self.assertRaisesRegex(simple.Hold, "requires_provenance"):
                storefront.local_asset(plan)
            record = session / "storefront-build-progress.json"
            simple.persist(record, {"plan":"other", "publication":item})
            with self.assertRaisesRegex(simple.Hold, "requires_provenance"):
                storefront.local_asset(plan)
            simple.persist(record, {"plan":simple.digest(plan), "publication":item})
            self.assertIsNone(storefront.local_asset(plan))
            page = self.release / ".next/server/page"
            page.write_text("changed")
            with self.assertRaisesRegex(simple.Hold, "compiled_files_changed"):
                storefront.publish_asset(plan, self.release, item, guard)
            self.assertFalse(list(asset_dir.iterdir()))
            page.write_text("fixture")
            self.assertEqual(storefront.observe(plan, "prepare-build", None, guard), "resumable")
            storefront.stage(plan, "storefront", ["storefront"], guard)
            self.assertEqual(storefront.local_asset(plan), item)
            self.assertEqual(storefront.observe(plan, "prepare-build", None, guard), "done")
            storefront.stage(plan, "storefront", ["storefront"], guard)
            self.assertEqual(len(list(asset_dir.iterdir())), 1)
            current_recipe.return_value = "sha256:" + "f" * 64
            with self.assertRaisesRegex(simple.Hold, "storefront_recipe_changed"):
                storefront.local_asset(plan)

    def test_timeout_holds_and_new_plan_resumes_after_successful_build(self):
        simple = storefront.simple
        source = "a" * 40
        plan = {"session": "SF-RESUME", "targets": ["storefront"], "sources": {storefront.SITE: {"sha": source}},
                "recipes": {"storefront": "fixture"}}
        session = self.root / "progress"
        session.mkdir()
        work = self.root / plan["session"]
        (work / "source").mkdir(parents=True)
        node = self.root / "node"
        node.write_bytes(b"node")
        spec = dict(repository=str(self.root), node=str(node), node_digest=storefront.ref(node), node_version="22",
                    build_root=str(self.root), dependency_store=str(self.root / "seed"),
                    public_environment={}, pnpm="pnpm", pnpm_version="10",
                    user=storefront.pwd.getpwuid(os.getuid()).pw_name)
        record = session / "storefront-build-progress.json"
        simple.persist(record, {"plan": simple.digest(plan), "source": source})
        builds = []

        def run(args, **kwargs):
            if args[0] == "/usr/bin/git":
                return source.encode()
            if args[0] == "/usr/bin/systemd-run":
                seconds = 1800 if args[-2:] == ["pnpm", "build"] else 600
                self.assertIn(f"--property=RuntimeMaxSec={seconds}", args)
                self.assertEqual(kwargs["timeout"], seconds + 30)
            if args[-1] == "--version":
                return b"10" if args[-2] == "pnpm" else b"22"
            if args[-1] == "build":
                builds.append(1)
                if len(builds) == 1:
                    raise subprocess.CalledProcessError(1, args)
            if "scripts/verify-old-test-node.mjs" in args:
                return b'{"node_version":"22","native_modules":"PASS","manifest_verified":false}'
            if args[-1] == "disabled":
                raise InterruptedError("stopped before publication")
            return b""

        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.object(storefront.host, "run", side_effect=run))
            stack.enter_context(patch.object(storefront, "enrolled_node", return_value=node))
            approved = stack.enter_context(patch.object(storefront.host, "approved", return_value=(session, {})))
            stack.enter_context(patch.object(storefront.host, "config", return_value={"storefront": spec}))
            stack.enter_context(patch.object(storefront, "recipe", return_value="fixture"))
            stack.enter_context(patch.object(storefront, "paths", return_value=(spec, self.root / "new", "unit")))
            stack.enter_context(patch.object(simple, "trusted"))
            stack.enter_context(patch.object(storefront.shutil, "disk_usage",
                                            return_value=SimpleNamespace(free=4 * 1024**3)))
            with self.assertRaises(subprocess.CalledProcessError):
                storefront.stage(plan, "storefront", ["storefront"], lambda: None)
            checkpoint = record.read_bytes()
            progress = json.loads(checkpoint)
            self.assertTrue(progress["building"])
            self.assertNotIn("built", progress)
            self.assertNotIn("publication", progress)
            self.assertFalse((self.root / "new").exists())
            with self.assertRaisesRegex(simple.Hold, "build_status_unknown"):
                storefront.stage(plan, "storefront", ["storefront"], lambda: None)
            self.assertEqual(len(builds), 1)

            retry = {**plan, "session": "SF-RETRY"}
            retry_session = self.root / "retry-progress"
            retry_session.mkdir()
            (self.root / retry["session"] / "source").mkdir(parents=True)
            simple.persist(retry_session / record.name, {"plan": simple.digest(retry), "source": source})
            approved.return_value = (retry_session, {})
            for _ in range(2):
                with self.assertRaises(InterruptedError):
                    storefront.stage(retry, "storefront", ["storefront"], lambda: None)
            self.assertEqual(len(builds), 2)
            self.assertEqual(record.read_bytes(), checkpoint)
