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
        manifest.write_text(json.dumps(dict(target="old-test", source_sha="a"*40, gtm_enabled=False, gtm_id=None,
                                            contract=plan["contract"], recipe=plan["recipes"]["storefront"],
                                            build_id="fixture", compiled_sha256=storefront.built_files(self.release))))
        identity = storefront.ref(manifest)
        item = dict(target="old-test", role="storefront", repository=storefront.SITE, source="a" * 40,
                    recipe=plan["recipes"]["storefront"], contract=plan["contract"], identity=identity,
                    verified_local_identity=identity, runtime="next start", dependencies_verified=True,
                    vendored_contract_verified=True)
        node = self.root / "node"
        node.write_bytes(b"fixture")
        spec = dict(repository=str(self.root), node=str(node), node_digest=storefront.ref(node),
                    node_version="v22.fixture", build_root=str(self.root / "removed-scratch"))
        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.object(simple, "SESSIONS", self.root))
            stack.enter_context(patch.object(simple, "trusted"))
            stack.enter_context(patch.object(storefront, "paths", return_value=(spec, self.release, "unit")))
            stack.enter_context(patch.object(storefront.host, "approved", return_value=(session, {})))
            stack.enter_context(patch.object(storefront.host, "config", return_value={"storefront": spec}))
            current_recipe = stack.enter_context(patch.object(storefront, "recipe", return_value=item["recipe"]))
            run = stack.enter_context(patch.object(storefront.host, "run", return_value=b"v22.fixture"))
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
            run.assert_called_once_with([str(node), "--version"])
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
            if args[-1] == "disabled":
                raise InterruptedError("stopped before publication")
            return b""

        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.object(storefront.host, "run", side_effect=run))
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
