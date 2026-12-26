import base64
import copy
import json
import hashlib
import io
import os
import shutil
import subprocess
from pathlib import Path
import tempfile
import unittest
import runpy
from unittest import mock
import zipfile

from tests.ops.test_preview_image_pipeline import (
    ROOT, TASK, PR, HEAD, artifact, wrapper, create_artifact, create_docker_archive,
)
from tests.ops.test_old_test_pr666_payload import Pr666PayloadTest  # existing CI entrypoint


PAYLOAD = "c4eaca6cc2a851a7da937bf0b499bd3bfb6af5e7"
CONTROL = "c" * 40
REVIEWED = "d" * 40
TREE = "e" * 40
TASK_ID = "PRIZECSV-20261007"


class OldTestBuildSelectionTest(unittest.TestCase):
    def test_workflow_executes_only_selected_builds_without_docker(self):
        workflow = (ROOT / ".github/workflows/old-test-main-artifact.yml").read_text()
        script = workflow.split("        run: |\n", 1)[1].split("\n      - name: Upload", 1)[0]
        script = "\n".join(line[10:] for line in script.splitlines())
        stub = '''#!/usr/bin/python3
import json,os,pathlib,subprocess,sys
name=pathlib.Path(sys.argv[0]).name
args=sys.argv[1:]
if name=='python3' and args[0]=='-c':
    sys.exit(subprocess.call(['/usr/bin/python3',*args]))
with open(os.environ['CALLS'],'a') as log: log.write(json.dumps([name,*args])+'\\n')
if name=='git': print(os.environ['INPUT_SOURCE_SHA'] if args[0]=='rev-parse' else '2026-11-12T00:00:00Z')
if name=='python3' and 'package' in args:
    pathlib.Path(os.environ['RUNNER_TEMP'],'old-test-images').mkdir()
'''
        for mode, expected in (("admin-only", ["apps/admin/Dockerfile"]),
                               ("api-only", ["approved-api.Dockerfile"]),
                               ("normal", ["approved-api.Dockerfile", "apps/admin/Dockerfile"])):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as temporary:
                directory = Path(temporary)
                bin_dir = directory / "bin"; bin_dir.mkdir()
                for name in ("python3", "docker", "git", "zstd"):
                    path = bin_dir / name; path.write_text(stub); path.chmod(0o755)
                (directory / "source-authority.json").write_text(json.dumps({"image_mode": mode}))
                env = os.environ | {"PATH": str(bin_dir) + ":/usr/bin:/bin", "CALLS": str(directory / "calls"),
                    "GITHUB_WORKSPACE": temporary, "RUNNER_TEMP": temporary,
                    "INPUT_SOURCE_SHA": HEAD, "INPUT_TASK_ID": TASK, "INPUT_PR_NUMBER": str(PR)}
                result = subprocess.run(["bash", "-euo", "pipefail", "-c", script], env=env,
                                        cwd=directory, capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                calls = [json.loads(line) for line in (directory / "calls").read_text().splitlines()]
                builds = [call for call in calls if call[0] == "docker"]
                self.assertEqual([call[call.index("--file") + 1].replace(temporary + "/", "") for call in builds], expected)
                self.assertTrue(all(call[1:4] == ["build", "--platform", "linux/amd64"] for call in builds))
                package = next(call for call in calls if "package" in call)
                self.assertEqual("--api-image" in package, mode != "admin-only")
                self.assertEqual("--admin-image" in package, mode != "api-only")
                self.assertEqual(any("--prepare-recipe" in call for call in calls), mode != "admin-only")


class Alpha50ApprovalInventoryTest(unittest.TestCase):
    def test_exact_payload_adds_only_migration105_106_and_requires_coordinated_contract(self):
        approval = json.loads(subprocess.check_output(["git", "show", "0ecc2d208240aa8a3401d186a57a52fa7734d636:manifests/platform-old-test-approved-source.json"], cwd=ROOT, text=True))
        self.assertEqual(approval["task_id"], "OLDTEST-ALPHA50-20261105")
        self.assertEqual(approval["source_pr"], 659)
        self.assertEqual(approval["source_sha"], "14f7819c72c5908aa6e5778303b87dc4b1202493")
        self.assertEqual(approval["image_mode"], "normal")
        self.assertIs(approval["activation_authorized"], False)
        baseline = "58c79bca49353268f4ee1b2e2047f39afc51fe94"
        target = approval["source_sha"]
        def inventory(ref, directory):
            output = subprocess.check_output(["git", "ls-tree", "-r", ref, "--", directory], cwd=ROOT, text=True)
            return {line.split("\t", 1)[1]: line.split()[2] for line in output.splitlines()}
        before = inventory(baseline, "apps/api/database/migrations-v2")
        self.assertEqual(sum(path.endswith(".php") for path in before), 104)
        after = inventory(target, "apps/api/database/migrations-v2")
        added = {'apps/api/database/migrations-v2/2026_11_04_000105_add_v2_exchange_only_prizes.php', 'apps/api/database/migrations-v2/2026_11_04_000106_add_v2_banner_model_numbers.php'}
        self.assertEqual(set(after) - set(before), added)
        self.assertEqual({p: after[p] for p in before if p.endswith(".php")},
                         {p: value for p, value in before.items() if p.endswith(".php")})
        self.assertIn("forward-only Migration000105", approval["authority"])
        self.assertIn("Storefront PR221", approval["authority"])
        self.assertIn("Client/Testkit alpha.50", approval["authority"])
        self.assertIn("v2:member-rank:promote", approval["authority"])
        self.assertEqual(subprocess.check_output(
            ["git", "rev-parse", target + "^{tree}"], cwd=ROOT, text=True).strip(),
            "1a2a4cf3fa30c39c6903d11472c7e8c63a69168c")


class PaidyApprovalInventoryTest(unittest.TestCase):
    SOURCE = "c130546656a7c1925030775b1da91843e57cda5f"
    REVIEWED = "0f38dbcfc4e4908f40a26407556edbe7e0802ce0"
    TREE = "69f8969bc6c1f704ffd7caafb12bd537730bee83"

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()

    def test_exact_repaired_source_and_no_migration_or_line_change(self):
        approval = json.loads(self.git("show", "7c3119ad918e3cf23209126480a2f4c4494e2bab:" + wrapper.OLD_AUTHORITY_PATH))
        self.assertEqual((approval["task_id"], approval["source_pr"], approval["source_sha"],
                          approval["platform"], approval["image_mode"]),
                         ("PDYRT-20261108", 672, self.SOURCE, "linux/amd64", "api-only"))
        self.assertIs(approval["activation_authorized"], False)
        # The reviewed branch is removed after squash. Pin the observed common
        # tree here; the Canonical wrapper rechecks both trees through GitHub.
        self.assertEqual(self.git("rev-parse", self.SOURCE + "^{tree}"), self.TREE)
        self.assertEqual(self.git("rev-parse", self.SOURCE + "^"),
                         "0ecc2d208240aa8a3401d186a57a52fa7734d636")
        recovery_spec = json.loads((ROOT / wrapper.PR666_MANIFEST).read_text())
        recovery = recovery_spec["base_sha"]
        self.assertEqual(recovery_spec["source_sha"],
                         "cad8be03cbab8b7fba18825a4a9b2a276f402010")
        for path in ("apps/api/database/migrations-v2", "apps/api/app/Domain/Identity",
                     "apps/api/routes"):
            self.assertFalse(any(item.startswith(path) for item in recovery_spec["files"]))
            self.assertEqual(self.git("ls-tree", "-r", recovery, "--", path),
                             self.git("ls-tree", "-r", self.SOURCE, "--", path))
        migrations = self.git("ls-tree", "-r", "--name-only", self.SOURCE, "--",
                              "apps/api/database/migrations-v2").splitlines()
        self.assertEqual(sum(path.endswith(".php") for path in migrations), 106)
        self.assertFalse(any("000107" in path for path in migrations))

    def test_formal_contract_and_storefront_binding_are_distinct_from_runtime_source(self):
        approval = json.loads(self.git("show", "7c3119ad918e3cf23209126480a2f4c4494e2bab:" + wrapper.OLD_AUTHORITY_PATH))
        authority = approval["authority"]
        ledger = json.loads((ROOT / "manifests/storefront-contract-releases.json").read_text())
        # This historical Paidy approval binds immutable51, independently of
        # later formal LINE releases. Keep its exact artifact/source assertions.
        contract = next(row for row in ledger["immutable_history"]
                        if row["bundle_version"] == "2.0.0-alpha.51")
        self.assertEqual(contract["bundle_version"], "2.0.0-alpha.51")
        self.assertEqual(contract["publication"]["artifact_id"], 13566710138)
        self.assertEqual(contract["publication"]["workflow_run_id"], 42352571854)
        outer = "ac2c528b8c434cd147322e327a86882120639e71a70cdc596b40a86b61375326"
        self.assertEqual(contract["publication"]["github_digest"], "sha256:" + outer)
        self.assertIn(outer, authority)
        self.assertNotEqual(contract["source_commit"], self.SOURCE)
        self.assertEqual(self.git("diff", "--name-only", contract["source_commit"], self.SOURCE,
                                 "--", "openapi", "packages"), "")
        for text in ("Storefront PR229 3d62c5ce85beddc9623393912e9e4906a4f96357",
                     "Tree a62aaffb34fc18c3a6765e849f85d88cc7f2e2a7", "GTM OFF at Build and Runtime",
                     "Client/Testkit alpha.51", "Public/Admin/Webhook alpha.47", "Site Schema alpha.23",
                     "Artifact13566710138 Run42352571854", self.REVIEWED, self.TREE):
            self.assertIn(text, authority)

    def test_env_recovery_and_operational_approval_boundaries_are_retained(self):
        authority = json.loads(self.git("show", "7c3119ad918e3cf23209126480a2f4c4494e2bab:" + wrapper.OLD_AUTHORITY_PATH))["authority"]
        for text in ("All Paidy ENV keys currently UNSET", "V2_PAIDY_MODE=test",
                     "V2_PAIDY_PUBLIC_KEY", "V2_PAIDY_SECRET_KEY", "V2_PAIDY_STORE_NAME",
                     "V2_PAIDY_WEBHOOK_PATH_TOKEN", "V2_PAIDY_API_BASE_URL=https://api.paidy.com",
                     "V2_PAIDY_API_VERSION=2018-04-10", "V2_PAIDY_DELIVERY_LOCN_TYPE optional",
                     "V2_PAIDY_ORDER_ITEM_CATEGORIES=コイン", "V2_PAIDY_AUTHORIZATION_GRACE_MINUTES=30",
                     "V2_PAIDY_WORKER_ENABLED=false", "preserves every existing method and adds paidy only",
                     "UnivaPay TEST/Worker ON", "NetRideCash hidden", "five existing Timers",
                     "Ledger106 unchanged; no Migration", "preserve existing Admin Runtime",
                     "PR666 API Source cad8be03cbab8b7fba18825a4a9b2a276f402010",
                     "sha256:7fd12db1d4442ec7706625fd1d5ea1b3752a0e137abc39d1b1608ac2123df2f9",
                     "Storefront PR226 8e9df3501e5451523a56e57aa1149e6290b92aee",
                     "Build ID qWZ_RxG9EPDxWDkL34a5J", "F2-B image and UnivaPay receipt container identity",
                     "Separate Human GO is required", "Worker ON remains a separate decision",
                     "fresh Receipt", "no gate exception or bypass", "NEW Production and LB excluded"):
            self.assertIn(text, authority)


class PaidyFinancialFixApprovalTest(unittest.TestCase):
    def test_exact_financial_fix_only_and_retained_boundaries(self):
        approval = json.loads(subprocess.check_output(["git", "show", "58061839e513804252b723fef1cf6c2ea71ba4f9:" + wrapper.OLD_AUTHORITY_PATH], cwd=ROOT, text=True))
        source = "4a03489c2e5cdde97c75b6330e5fd65167230833"
        self.assertEqual((approval["task_id"], approval["source_pr"], approval["source_sha"], approval["platform"], approval["image_mode"]),
                         ("PDYOT-20261109", 674, source, "linux/amd64", "api-only"))
        self.assertIs(approval["activation_authorized"], False)
        def git(*args):
            return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()
        self.assertEqual(git("rev-parse", source + "^{tree}"), "3bbe04f7fc80ac0368004912401702872e03c54c")
        changed = git("diff", "--name-only", "c130546656a7c1925030775b1da91843e57cda5f", source, "--", "apps/api/app", "apps/api/config", "apps/api/routes", "apps/api/database", "apps/api/composer.lock", "openapi", "packages", "apps/admin").splitlines()
        self.assertEqual(changed, ["apps/api/app/Domain/Payment/V2/Services/V2PaidyPaymentService.php", "apps/api/app/Domain/Payment/V2/Services/V2PaidyReconciliationService.php"])
        for text in ("72ea9dd66e680523c1f8837a6f927faee59e60ae", "V2_PAIDY_WORKER_ENABLED=false", "Build ID d2xGalO1yuu26GyywPPSu", "Artifact13566710138 Run42352571854", "Client/Testkit alpha.51", "Public/Admin/Webhook alpha.47", "Site Schema alpha.23", "Ledger106 unchanged", "all five existing Timers", "Runtime switch remains NOT authorized", "TTL300 Receipt", "no gate exception or bypass", "NEW Production and LB excluded"):
            self.assertIn(text, approval["authority"])


class LineAlpha52IntegratedApprovalTest(unittest.TestCase):
    def test_exact_integrated_source_and_forward_only_preparation(self):
        approval = json.loads(subprocess.check_output(["git", "show", "1c96916a9320e258548a59612fba83963b0876d6:" + wrapper.OLD_AUTHORITY_PATH], cwd=ROOT, text=True))
        source = "5bc7a904a04522334d2a28b413bb84ac6f0332cf"
        self.assertEqual((approval["task_id"], approval["source_pr"], approval["source_sha"], approval["platform"], approval["image_mode"]),
                         ("OLDTEST-LINE-ALPHA52", 677, source, "linux/amd64", "normal"))
        self.assertIs(approval["activation_authorized"], False)
        def git(*args):
            return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()
        self.assertEqual(git("rev-parse", source + "^{tree}"), "7d9108e3ed2a67ab9d6e9c6c038f9d58afdea695")
        self.assertNotEqual(source, "8d56c5e1d450e4bc9ee07c1c97886aad054c02ee")
        before = "4a03489c2e5cdde97c75b6330e5fd65167230833"
        changed = git("diff", "--name-only", before, source, "--", "apps/api/database/migrations-v2").splitlines()
        self.assertEqual([p for p in changed if p.endswith(".php")], ["apps/api/database/migrations-v2/2026_11_05_000107_add_v2_line_subject_vault.php"])
        for path in ("apps/api/composer.lock", "apps/api/app/Domain/Payment/V2/Services/V2PaidyPaymentService.php", "apps/api/app/Domain/Payment/V2/Services/V2PaidyReconciliationService.php"):
            self.assertEqual(git("diff", before, source, "--", path), "")
        for text in ("Storefront PR233 Source 48a6db137645500b4f1f06033e41ee29eba56b0e", "Artifact13742019147 Run42772928571", "Client/Testkit alpha.52", "Public alpha.48", "Admin/Webhook alpha.47", "Site Schema alpha.23", "GTM OFF", "forward-only", "Ledger106 to107", "separate Human Exact Runtime GO", "TTL300 receipt", "NEW Production and LB excluded"):
            self.assertIn(text, approval["authority"])


class LineAlpha52Pr679ApprovalTest(unittest.TestCase):
    def test_exact_pr679_source_retains_contract_and_limits_product_change(self):
        approval = json.loads(subprocess.check_output(["git", "show", "b120b8c7bd3f2a7e538546e17da37bded5b11e0f:" + wrapper.OLD_AUTHORITY_PATH], cwd=ROOT, text=True))
        source = "64fbfaf5746ae9c677c52129882509a8f130e94c"
        self.assertEqual((approval["task_id"], approval["source_pr"], approval["source_sha"], approval["platform"], approval["image_mode"]),
                         ("OLDTEST-LINE-ALPHA52", 679, source, "linux/amd64", "normal"))
        self.assertIs(approval["activation_authorized"], False)
        def git(*args):
            return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()
        self.assertEqual(git("rev-parse", source + "^{tree}"), "319955fbf9d1a8fbf343060af115f49467182a7e")
        product = git("diff", "--name-only", "5bc7a904a04522334d2a28b413bb84ac6f0332cf", source,
                      "--", "apps/api/app", "apps/api/config", "apps/api/routes", "apps/api/database", "apps/api/composer.lock", "apps/admin", "openapi", "packages").splitlines()
        self.assertEqual(product, ["apps/api/app/Domain/Line/Services/V2LineFriendService.php",
                                   "apps/api/app/Domain/Point/Services/V2PointService.php"])
        for text in ("enabled500coins/60days/revision5", "common180days", "existing Lots unchanged", "Client/Testkit alpha.52",
                     "Artifact13742019147 Run42772928571", "Build ejuSzqh83dbcvVX29f4FK", "No alpha.53",
                     "Ledger106 to107", "forward-only", "Fresh full verified backup", "TTL300 Receipt",
                     "EmailScope OFF/FriendshipCheck ON/BotPrompt normal", "POST-only", "separate Human Exact Runtime GO",
                     "Runtime switch, live Nginx change and real Migration remain NOT authorized", "NEW Production and LB excluded"):
            self.assertIn(text, approval["authority"])



class LineTrustedProxyApprovalTest(unittest.TestCase):
    def test_api_only_source_preserves_runtime_boundaries(self):
        approval = json.loads(subprocess.check_output(["git", "show", "cc371b08c4c01f7327ab8560fe24724ea262f427:" + wrapper.OLD_AUTHORITY_PATH], cwd=ROOT, text=True))
        source = "b66e9a817d53dc77c2b327c3ccdd19790e204d57"
        self.assertEqual(
            (approval["task_id"], approval["source_pr"], approval["source_sha"],
             approval["image_mode"], approval["platform"]),
            ("TRUSTPROXYRT-20261111", 682, source, "api-only", "linux/amd64"),
        )
        self.assertIs(approval["activation_authorized"], False)

        def git(*args):
            return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()

        self.assertEqual(git("rev-parse", source + "^{tree}"), "0ef56df581778c3a00eeb0caf382db874f1d7965")
        product = git("diff", "--name-only", "64fbfaf5746ae9c677c52129882509a8f130e94c", source,
                      "--", "apps/api/app", "apps/api/bootstrap", "apps/api/config", "apps/api/routes",
                      "apps/api/database", "apps/api/composer.lock", "apps/admin", "openapi", "packages")
        self.assertEqual(product.splitlines(), ["apps/api/bootstrap/app.php", "apps/api/config/trustedproxy.php"])
        for expected in ("Ledger107 with no Migration", "Client/Testkit alpha.52 Artifact13742019147",
                         "TTL300 Receipt", "separate Human Exact Runtime GO"):
            self.assertIn(expected, approval["authority"])


class OldTestBuildRecipeTest(unittest.TestCase):
    def setUp(self):
        self.recipe = json.loads((ROOT / "manifests/old-test-build-recipe.json").read_text())
        self.source = self.recipe["source_sha"]
        self.original = b"FROM pinned\nRUN install linux-libc-dev=6.1.187-1\n"
        self.updated = self.original.replace(b"6.1.187-1", b"6.1.190-1")
        self.recipe["source_sha256"] = hashlib.sha256(self.original).hexdigest()
        self.recipe["recipe_sha256"] = hashlib.sha256(self.updated).hexdigest()
        self.pull = {
            "state": "closed", "merged": True, "merge_commit_sha": self.recipe["recipe_sha"],
            "base": {"ref": "main", "repo": {"full_name": wrapper.REPOSITORY}},
            "head": {"sha": REVIEWED, "repo": {"full_name": wrapper.REPOSITORY}},
        }
        self.tree = TREE
        self.ancestor = True

    def get(self, path):
        if "/contents/manifests/" in path:
            return {"encoding": "base64", "content": base64.b64encode(json.dumps(self.recipe).encode()).decode()}
        if "/contents/infra/" in path:
            body = self.original if path.endswith(self.source) else self.updated
            return {"type": "file", "encoding": "base64", "content": base64.encodebytes(body).decode()}
        if "/compare/" in path:
            return {"status": "ahead" if self.ancestor else "diverged", "merge_base_commit": {"sha": self.recipe["recipe_sha"]}, "base_commit": {"sha": self.recipe["recipe_sha"]}}
        if path.endswith("/pulls/583"):
            return self.pull
        if "/git/commits/" in path:
            commit = path.rsplit("/", 1)[1]
            return {"sha": commit, "tree": {"sha": self.tree if commit == REVIEWED else TREE}}
        raise AssertionError(path)

    def authorize(self):
        return wrapper.authorize_old_test_recipe(self.source, CONTROL, self.get)

    def test_recipe_binding_and_checks(self):
        with mock.patch.object(wrapper, "validate_required_checks") as checks:
            result = self.authorize()["build_recipe"]
        checks.assert_called_once_with(REVIEWED, self.get)
        self.assertEqual(result["source_sha"], self.source)
        self.assertEqual(result["recipe_sha256"], hashlib.sha256(self.updated).hexdigest())

    def test_legacy_payload_does_not_enable_recipe(self):
        transport = mock.Mock()
        self.assertEqual(wrapper.authorize_old_test_recipe(PAYLOAD, CONTROL, transport), {})
        transport.assert_not_called()

    def test_invalid_manifest_fields_fail_closed(self):
        original = copy.deepcopy(self.recipe)
        for field, value in (("source_sha", PAYLOAD), ("recipe_sha", CONTROL), ("recipe_pr", 584), ("path", "apps/api/file.php"), ("schema_version", "2.0"), ("unexpected", True)):
            with self.subTest(field=field), self.assertRaises(wrapper.WrapperError):
                self.recipe = {**original, field: value}
                self.authorize()

    def test_unmerged_foreign_recipe_or_tree_rejected(self):
        for failure in ("unmerged", "foreign", "tree", "ancestor"):
            self.setUp()
            if failure == "unmerged":
                self.pull["merged"] = False
            elif failure == "foreign":
                self.pull["head"]["repo"]["full_name"] = "other/repo"
            elif failure == "tree":
                self.tree = "f" * 40
            else:
                self.ancestor = False
            with self.subTest(failure=failure), self.assertRaises(wrapper.WrapperError):
                self.authorize()

    def test_recipe_failed_required_checks_rejected(self):
        with mock.patch.object(wrapper, "validate_required_checks", side_effect=wrapper.WrapperError("checks failed")), self.assertRaises(wrapper.WrapperError):
            self.authorize()

    def test_digest_and_non_pin_changes_rejected(self):
        for valid_digest in (False, True):
            self.setUp()
            self.updated += b"RUN unwanted-command\n"
            if valid_digest:
                self.recipe["recipe_sha256"] = hashlib.sha256(self.updated).hexdigest()
            with mock.patch.object(wrapper, "validate_required_checks"), self.assertRaises(wrapper.WrapperError):
                self.authorize()

    def test_materialization_preserves_payload_and_is_exclusive(self):
        prepare = runpy.run_path(str(ROOT / "scripts/ops/old_test_source_authority.py"))["prepare_recipe"]
        with tempfile.TemporaryDirectory() as temporary:
            payload = Path(temporary)
            dockerfile = payload / "infra/docker/backend/Dockerfile"
            dockerfile.parent.mkdir(parents=True)
            dockerfile.write_bytes(self.original)
            destination = payload / "external.Dockerfile"
            authority = {"source_sha": self.source, "build_recipe": self.recipe}
            with mock.patch("subprocess.check_output", side_effect=[self.source + "\n", self.updated]):
                prepare(authority, payload, payload, destination)
            self.assertEqual(destination.read_bytes(), self.updated)
            self.assertEqual(dockerfile.read_bytes(), self.original)
            with mock.patch("subprocess.check_output", side_effect=[self.source + "\n", self.updated]), self.assertRaises(FileExistsError):
                prepare(authority, payload, payload, destination)
            with mock.patch("subprocess.check_output", return_value=self.source + "\n"), self.assertRaisesRegex(ValueError, "authority required"):
                prepare({"source_sha": self.source}, payload, payload, payload / "missing")

    def test_workflow_builds_only_payload_context_with_authorized_recipe(self):
        workflow = (ROOT / ".github/workflows/old-test-main-artifact.yml").read_text()
        self.assertIn("working-directory: payload", workflow)
        self.assertIn("--prepare-recipe", workflow)
        self.assertIn('--file "$RUNNER_TEMP/approved-api.Dockerfile" --tag "$api_image" .', workflow)
        self.assertIn('OCI_REVISION=${INPUT_SOURCE_SHA}', workflow)
        self.assertIn('source-authority.json', workflow)


class Line698BuildRecipeTest(unittest.TestCase):
    def setUp(self):
        self.original = subprocess.check_output([
            "git", "show", wrapper.LINE698_SOURCE + ":infra/docker/backend/Dockerfile",
        ], cwd=ROOT)
        self.updated = (ROOT / wrapper.LINE698_RECIPE_PATH).read_bytes()
        self.main = {"protected": True, "commit": {"sha": CONTROL}}
        self.merged = {"sha": CONTROL, "tree": {"sha": TREE},
                       "parents": [{"sha": wrapper.LINE698_CONTROL_BASE}]}
        self.reviewed = {"sha": REVIEWED, "tree": {"sha": TREE}}
        self.pulls = [{"number": 700}]
        self.pull = {"state": "closed", "merged": True, "merge_commit_sha": CONTROL,
                     "base": {"ref": "main", "repo": {"full_name": wrapper.REPOSITORY}},
                     "head": {"sha": REVIEWED, "ref": wrapper.LINE698_RECIPE_BRANCH,
                              "repo": {"full_name": wrapper.REPOSITORY}}}

    def get(self, path):
        if path.endswith("/branches/main"):
            return self.main
        if path.endswith("/git/commits/" + CONTROL):
            return self.merged
        if path.endswith("/git/commits/" + REVIEWED):
            return self.reviewed
        if path.endswith("/commits/" + CONTROL + "/pulls?per_page=100"):
            return self.pulls
        if path.endswith("/pulls/700"):
            return self.pull
        if path.endswith("/contents/infra/docker/backend/Dockerfile?ref=" + wrapper.LINE698_SOURCE):
            body = self.original
        elif path.endswith("/contents/" + wrapper.LINE698_RECIPE_PATH + "?ref=" + CONTROL):
            body = self.updated
        else:
            raise AssertionError(path)
        return {"type": "file", "encoding": "base64", "content": base64.b64encode(body).decode()}

    def authorize(self):
        return wrapper.authorize_old_test_recipe(wrapper.LINE698_SOURCE, CONTROL, self.get)

    def test_exact_source_recipe_and_merged_control_bound_without_second_pr(self):
        with mock.patch.object(wrapper, "validate_required_checks") as checks, \
                mock.patch.object(wrapper, "installation_token") as credentials:
            recipe = self.authorize()["build_recipe"]
        self.assertEqual(checks.call_args_list, [mock.call(REVIEWED, self.get), mock.call(CONTROL, self.get)])
        credentials.assert_not_called()
        self.assertEqual(recipe["recipe_sha"], CONTROL)
        self.assertEqual(recipe["source_sha"], wrapper.LINE698_SOURCE)
        self.assertEqual(recipe["recipe_sha256"], hashlib.sha256(self.updated).hexdigest())
        self.assertNotEqual(recipe["source_sha"], recipe["recipe_sha"])

    def test_no_unmerged_foreign_ambiguous_or_moved_control_authority(self):
        cases = ("unprotected", "moved", "parent", "multi_parent", "merge_sha", "merged_tree",
                 "unmerged", "open", "foreign", "foreign_base", "base_ref", "branch",
                 "review_sha", "review_tree", "no_pull", "many_pulls", "invalid_number")
        for case in cases:
            self.setUp()
            if case == "unprotected": self.main["protected"] = False
            elif case == "moved": self.main["commit"]["sha"] = REVIEWED
            elif case == "parent": self.merged["parents"] = [{"sha": wrapper.LINE698_SOURCE}]
            elif case == "multi_parent": self.merged["parents"].append({"sha": REVIEWED})
            elif case == "merge_sha": self.pull["merge_commit_sha"] = REVIEWED
            elif case == "merged_tree": self.merged["tree"]["sha"] = "invalid"
            elif case == "unmerged": self.pull["merged"] = False
            elif case == "open": self.pull["state"] = "open"
            elif case == "foreign": self.pull["head"]["repo"]["full_name"] = "other/repo"
            elif case == "foreign_base": self.pull["base"]["repo"]["full_name"] = "other/repo"
            elif case == "base_ref": self.pull["base"]["ref"] = "other"
            elif case == "branch": self.pull["head"]["ref"] += "-other"
            elif case == "review_sha": self.reviewed["sha"] = CONTROL
            elif case == "review_tree": self.reviewed["tree"]["sha"] = "f" * 40
            elif case == "no_pull": self.pulls = []
            elif case == "many_pulls": self.pulls *= 2
            elif case == "invalid_number": self.pulls = [{"number": True}]
            with self.subTest(case=case), mock.patch.object(wrapper, "validate_required_checks"), \
                    self.assertRaises(wrapper.WrapperError):
                self.authorize()

    def test_each_recipe_and_control_check_is_required(self):
        for failed in (REVIEWED, CONTROL):
            def checks(sha, get):
                if sha == failed:
                    raise wrapper.WrapperError("required_checks_not_successful")
            with self.subTest(sha=failed), mock.patch.object(wrapper, "validate_required_checks", side_effect=checks), \
                    self.assertRaises(wrapper.WrapperError):
                self.authorize()

    def test_changed_source_or_recipe_cannot_supply_a_replacement_digest(self):
        for target in ("original", "updated"):
            self.setUp()
            setattr(self, target, getattr(self, target) + b"RUN arbitrary-command\n")
            with self.subTest(target=target), mock.patch.object(wrapper, "validate_required_checks"), \
                    self.assertRaisesRegex(wrapper.WrapperError, "recipe_bytes_invalid"):
                self.authorize()

    def test_recipe_is_only_four_package_families_and_preserves_media_production(self):
        old = b"RUN apt-get update \\\n    && apt-get install -y --no-install-recommends \\\n"
        new = b"RUN apt-get -o Acquire::Retries=0 update \\\n    && apt-get -o Acquire::Retries=0 install -y --no-install-recommends \\\n        apt=2.6.2 libapt-pkg6.0=2.6.2 \\\n    && apt-get install -y --no-install-recommends \\\n"
        before, preview = self.original.split(b" AS preview\n")
        build, production = before.split(b"\nFROM php:8.4-apache-bookworm@", 1)
        self.assertEqual(build.count(old), 1)
        self.assertEqual(preview.count(old), 1)
        expected = (build.replace(old, new) + b"\nFROM php:8.4-apache-bookworm@" + production
                    + b" AS preview\n" + preview.replace(old, new).replace(
                        b"linux-libc-dev=6.1.190-1",
                        b"linux-libc-dev=6.1.192-2 \\\n        libbrotli1=1.0.9-2+deb12u1 \\\n        libssl3=3.0.22-1~deb12u2 \\\n        openssl=3.0.22-1~deb12u2"))
        self.assertEqual(self.updated, expected)
        # This immutable recipe belongs to its original control/source pair;
        # subsequent PHP security updates must not rewrite its authority bytes.
        historical_control = subprocess.check_output([
            "git", "show", wrapper.LINE698_CONTROL_BASE + ":infra/docker/backend/Dockerfile",
        ], cwd=ROOT)
        self.assertEqual(historical_control, self.original)
        for line in (b"COPY --from=build /usr/bin/ffprobe /usr/bin/ffprobe",
                     b"docker-php-ext-configure gd --with-jpeg", b"test ! -e /usr/bin/ffmpeg",
                     b"test ! -e /usr/bin/ffplay", b"libavformat59", b"libpng16-16"):
            self.assertEqual(self.updated.count(line), self.original.count(line))

    def test_materialization_fixed_control_bytes_and_unchanged_payload(self):
        prepare = runpy.run_path(str(ROOT / "scripts/ops/old_test_source_authority.py"))["prepare_recipe"]
        with mock.patch.object(wrapper, "validate_required_checks"):
            recipe = self.authorize()["build_recipe"]
        with tempfile.TemporaryDirectory() as temporary:
            payload = Path(temporary)
            dockerfile = payload / "infra/docker/backend/Dockerfile"
            dockerfile.parent.mkdir(parents=True)
            dockerfile.write_bytes(self.original)
            authority = {"source_sha": wrapper.LINE698_SOURCE, "control_sha": CONTROL, "build_recipe": recipe}
            path = payload / "approved.Dockerfile"
            with mock.patch("subprocess.check_output", side_effect=[wrapper.LINE698_SOURCE + "\n", CONTROL + "\n", self.updated]):
                prepare(authority, payload, payload, path)
            self.assertEqual(path.read_bytes(), self.updated)
            self.assertEqual(dockerfile.read_bytes(), self.original)
            with mock.patch("subprocess.check_output", side_effect=[wrapper.LINE698_SOURCE + "\n", CONTROL + "\n", self.updated]), \
                    self.assertRaises(FileExistsError):
                prepare(authority, payload, payload, path)
            for field, value in (("recipe_sha", REVIEWED), ("path", "infra/docker/backend/Dockerfile"),
                                 ("source_sha", CONTROL), ("source_sha256", "a" * 64),
                                 ("recipe_sha256", "b" * 64), ("kind", "other")):
                bad = copy.deepcopy(authority)
                bad["build_recipe"][field] = value
                with self.subTest(field=field), mock.patch("subprocess.check_output", side_effect=[wrapper.LINE698_SOURCE + "\n", CONTROL + "\n"]), \
                        self.assertRaisesRegex(ValueError, "identity mismatch"):
                    prepare(bad, payload, payload, payload / "rejected")
            with mock.patch("subprocess.check_output", return_value=wrapper.LINE698_SOURCE + "\n"), \
                    self.assertRaisesRegex(ValueError, "authority required"):
                prepare({"source_sha": wrapper.LINE698_SOURCE}, payload, payload, payload / "missing")


class Line701BuildRecipeTest(unittest.TestCase):
    def setUp(self):
        self.original = subprocess.check_output(["git", "show", wrapper.LINE701_SOURCE + ":infra/docker/backend/Dockerfile"], cwd=ROOT)
        self.updated = (ROOT / wrapper.LINE698_RECIPE_PATH).read_bytes()
        self.main = {"protected": True, "commit": {"sha": CONTROL}}
        self.source = {"sha": wrapper.LINE701_SOURCE, "tree": {"sha": wrapper.LINE701_TREE}, "parents": [{"sha": wrapper.LINE701_RECIPE_COMMIT}]}
        self.merged = {"sha": wrapper.LINE701_RECIPE_COMMIT, "tree": {"sha": wrapper.LINE701_RECIPE_TREE}, "parents": [{"sha": wrapper.LINE698_CONTROL_BASE}]}
        self.reviewed = {"sha": wrapper.LINE701_RECIPE_REVIEWED, "tree": {"sha": wrapper.LINE701_RECIPE_TREE}}
        self.pull = {"state": "closed", "merged": True, "merge_commit_sha": wrapper.LINE701_RECIPE_COMMIT,
                     "base": {"ref": "main", "repo": {"full_name": wrapper.REPOSITORY}},
                     "head": {"sha": wrapper.LINE701_RECIPE_REVIEWED, "ref": wrapper.LINE698_RECIPE_BRANCH, "repo": {"full_name": wrapper.REPOSITORY}}}
        self.ancestor = True

    def get(self, path):
        if path.endswith("/branches/main"): return self.main
        if "/compare/" in path:
            revision = path.split("/compare/")[1].split("...")[0]
            return {"status": "ahead" if self.ancestor else "diverged", "merge_base_commit": {"sha": revision}, "base_commit": {"sha": revision}}
        if path.endswith("/pulls/700"): return self.pull
        for value in (self.source, self.merged, self.reviewed):
            if path.endswith("/git/commits/" + value["sha"]): return value
        if path.endswith("/contents/infra/docker/backend/Dockerfile?ref=" + wrapper.LINE701_SOURCE): body = self.original
        elif path.endswith("/contents/" + wrapper.LINE698_RECIPE_PATH + "?ref=" + wrapper.LINE701_RECIPE_COMMIT): body = self.updated
        else: raise AssertionError(path)
        return {"type": "file", "encoding": "base64", "content": base64.b64encode(body).decode()}

    def authorize(self):
        return wrapper.authorize_old_test_recipe(wrapper.LINE701_SOURCE, CONTROL, self.get)["build_recipe"]

    def test_native_default_getter_uses_structured_compare_transport(self):
        calls = []
        def response(path, **kwargs):
            calls.append(path)
            return io.BytesIO(json.dumps(self.get(path)).encode())
        with mock.patch.object(wrapper, "_github_get_response", side_effect=response), mock.patch.object(wrapper, "validate_required_checks") as checks:
            recipe = wrapper.authorize_line701_recipe(CONTROL)["build_recipe"]
        self.assertEqual(recipe["recipe_sha256"], wrapper.LINE698_RECIPE_SHA256)
        self.assertEqual(len([path for path in calls if "/compare/" in path]), 2)
        self.assertEqual(checks.call_count, 2)

    def test_generic_compare_transport_remains_denied(self):
        with mock.patch.object(wrapper, "_github_get_response") as http, self.assertRaises(wrapper.WrapperError):
            wrapper.api_get("/repos/ideal-sol/oripa/compare/" + "a" * 40 + "..." + "b" * 40 + "?per_page=1")
        http.assert_not_called()

    def test_new_source_reuses_exact_historical_recipe_with_all_checks(self):
        with mock.patch.object(wrapper, "validate_required_checks") as checks:
            recipe = self.authorize()
        self.assertEqual(recipe["recipe_sha"], wrapper.LINE701_RECIPE_COMMIT)
        self.assertEqual(recipe["source_sha"], wrapper.LINE701_SOURCE)
        self.assertEqual(recipe["recipe_sha256"], hashlib.sha256(self.updated).hexdigest())
        self.assertEqual(checks.call_args_list, [mock.call(wrapper.LINE701_RECIPE_COMMIT, self.get), mock.call(wrapper.LINE701_RECIPE_REVIEWED, self.get)])

    def test_invalid_control_source_recipe_provenance_fails_closed(self):
        for case in ("main", "protected", "ancestor", "source_tree", "source_parent", "unmerged", "foreign", "foreign_base", "branch", "base", "head", "merge", "recipe_tree", "review_tree", "recipe_parent", "source_blob", "recipe_blob"):
            self.setUp()
            if case == "main": self.main["commit"]["sha"] = REVIEWED
            elif case == "protected": self.main["protected"] = False
            elif case == "ancestor": self.ancestor = False
            elif case == "source_tree": self.source["tree"]["sha"] = TREE
            elif case == "source_parent": self.source["parents"] = []
            elif case == "unmerged": self.pull["merged"] = False
            elif case == "foreign": self.pull["head"]["repo"]["full_name"] = "other/repo"
            elif case == "foreign_base": self.pull["base"]["repo"]["full_name"] = "other/repo"
            elif case == "branch": self.pull["head"]["ref"] = "other"
            elif case == "base": self.pull["base"]["ref"] = "other"
            elif case == "head": self.pull["head"]["sha"] = REVIEWED
            elif case == "merge": self.pull["merge_commit_sha"] = CONTROL
            elif case == "recipe_tree": self.merged["tree"]["sha"] = TREE
            elif case == "review_tree": self.reviewed["tree"]["sha"] = TREE
            elif case == "recipe_parent": self.merged["parents"] = []
            elif case == "source_blob": self.original += b"RUN arbitrary\n"
            elif case == "recipe_blob": self.updated += b"RUN arbitrary\n"
            with self.subTest(case=case), mock.patch.object(wrapper, "validate_required_checks"), self.assertRaises(wrapper.WrapperError): self.authorize()

    def test_failed_recipe_checks_block_authority(self):
        with mock.patch.object(wrapper, "validate_required_checks", side_effect=wrapper.WrapperError("checks")), self.assertRaises(wrapper.WrapperError): self.authorize()

    def test_unknown_source_cannot_receive_line_recipe(self):
        self.assertEqual(wrapper.authorize_old_test_recipe("a" * 40, CONTROL, self.get), {})

    def test_exact_materialization_and_missing_or_changed_recipe_rejected(self):
        prepare = runpy.run_path(str(ROOT / "scripts/ops/old_test_source_authority.py"))["prepare_recipe"]
        with mock.patch.object(wrapper, "validate_required_checks"): recipe = self.authorize()
        with tempfile.TemporaryDirectory() as temporary:
            payload = Path(temporary); dockerfile = payload / "infra/docker/backend/Dockerfile"
            dockerfile.parent.mkdir(parents=True); dockerfile.write_bytes(self.original)
            authority = {"source_sha": wrapper.LINE701_SOURCE, "control_sha": CONTROL, "build_recipe": recipe}
            output = payload / "approved.Dockerfile"
            with mock.patch("subprocess.check_output", side_effect=[wrapper.LINE701_SOURCE + "\n", CONTROL + "\n", self.updated]), mock.patch("subprocess.run") as ancestry:
                prepare(authority, payload, payload, output)
            self.assertEqual(ancestry.call_count, 2)
            self.assertEqual(output.read_bytes(), self.updated)
            self.assertEqual(dockerfile.read_bytes(), self.original)
            for field in recipe:
                bad = copy.deepcopy(authority); bad["build_recipe"][field] = "invalid"
                with self.subTest(field=field), mock.patch("subprocess.check_output", side_effect=[wrapper.LINE701_SOURCE + "\n", CONTROL + "\n"]), self.assertRaisesRegex(ValueError, "identity mismatch"):
                    prepare(bad, payload, payload, payload / "rejected")
            with mock.patch("subprocess.check_output", return_value=wrapper.LINE701_SOURCE + "\n"), self.assertRaisesRegex(ValueError, "authority required"):
                prepare({"source_sha": wrapper.LINE701_SOURCE}, payload, payload, payload / "missing")
            with mock.patch("subprocess.check_output", side_effect=[wrapper.LINE701_SOURCE + "\n", CONTROL + "\n"]), mock.patch("subprocess.run", side_effect=subprocess.CalledProcessError(1, "git")), self.assertRaises(subprocess.CalledProcessError):
                prepare(authority, payload, payload, payload / "not-ancestor")


class Line706BuildRecipeTest(unittest.TestCase):
    def setUp(self):
        self.history = Line701BuildRecipeTest(); self.history.setUp()
        self.source = {"sha": wrapper.LINE706_SOURCE, "tree": {"sha": wrapper.LINE706_TREE}, "parents": [{"sha": wrapper.LINE706_PARENT}]}
        self.reviewed = {"sha": wrapper.LINE706_REVIEWED, "tree": {"sha": wrapper.LINE706_TREE}}
        self.pull = {"state": "closed", "merged": True, "merge_commit_sha": wrapper.LINE706_SOURCE,
                     "base": {"ref": "main", "repo": {"full_name": wrapper.REPOSITORY}},
                     "head": {"sha": wrapper.LINE706_REVIEWED, "repo": {"full_name": wrapper.REPOSITORY}}}
        self.blobs = {}
        for sha in (wrapper.LINE701_SOURCE, wrapper.LINE706_SOURCE):
            for path in ("infra/docker/backend/Dockerfile", "apps/admin/Dockerfile"):
                self.blobs[(sha, path)] = subprocess.check_output(["git", "show", sha + ":" + path], cwd=ROOT)

    def get(self, path):
        if path.endswith("/pulls/706"): return self.pull
        for value in (self.source, self.reviewed):
            if path.endswith("/git/commits/" + value["sha"]): return value
        for (sha, name), body in self.blobs.items():
            if path.endswith("/contents/" + name + "?ref=" + sha):
                return {"type": "file", "encoding": "base64", "content": base64.b64encode(body).decode()}
        return self.history.get(path)

    def recipe(self, native=False):
        return wrapper.authorize_old_test_recipe(wrapper.LINE706_SOURCE, CONTROL, None if native else self.get)["build_recipe"]

    def test_native_and_injected_exact_recipe(self):
        with mock.patch.object(wrapper, "validate_required_checks"):
            expected = self.recipe()
            with mock.patch.object(wrapper, "_github_get_response", side_effect=lambda path, **kw: io.BytesIO(json.dumps(self.get(path)).encode())) as transport:
                self.assertEqual(self.recipe(native=True), expected)
            self.assertEqual(len([c for c in transport.call_args_list if "/compare/" in c.args[0]]), 3)
        self.assertEqual(expected["source_sha"], wrapper.LINE706_SOURCE)
        self.assertEqual(expected["recipe_sha"], wrapper.LINE701_RECIPE_COMMIT)
        self.assertEqual(expected["recipe_sha256"], wrapper.LINE698_RECIPE_SHA256)

    def test_wrong_source_provenance_and_dockerfiles_rejected(self):
        for case in ("merge", "head", "base", "tree", "reviewed_tree", "parent", "api", "admin", "ancestor", "unmerged"):
            self.setUp()
            if case == "merge": self.pull["merge_commit_sha"] = CONTROL
            elif case == "head": self.pull["head"]["sha"] = CONTROL
            elif case == "base": self.pull["base"]["ref"] = "other"
            elif case == "tree": self.source["tree"]["sha"] = TREE
            elif case == "reviewed_tree": self.reviewed["tree"]["sha"] = TREE
            elif case == "parent": self.source["parents"] = []
            elif case == "api": self.blobs[(wrapper.LINE706_SOURCE, "infra/docker/backend/Dockerfile")] += b"RUN arbitrary\n"
            elif case == "admin": self.blobs[(wrapper.LINE706_SOURCE, "apps/admin/Dockerfile")] += b"RUN arbitrary\n"
            elif case == "ancestor": self.history.ancestor = False
            elif case == "unmerged": self.pull["merged"] = False
            with self.subTest(case=case), mock.patch.object(wrapper, "validate_required_checks"), self.assertRaises(wrapper.WrapperError): self.recipe()

    def test_recipe_checks_and_arbitrary_source_denied(self):
        with mock.patch.object(wrapper, "validate_required_checks", side_effect=wrapper.WrapperError("checks")), self.assertRaises(wrapper.WrapperError): self.recipe()
        self.assertEqual(wrapper.authorize_old_test_recipe("f" * 40, CONTROL, self.get), {})

    def test_native_recipe_materialization_and_archive_bytes(self):
        prepare = runpy.run_path(str(ROOT / "scripts/ops/old_test_source_authority.py"))["prepare_recipe"]
        with mock.patch.object(wrapper, "validate_required_checks"), mock.patch.object(wrapper, "_github_get_response", side_effect=lambda path, **kw: io.BytesIO(json.dumps(self.get(path)).encode())):
            recipe = self.recipe(native=True)
        with tempfile.TemporaryDirectory() as temp:
            payload = Path(temp); file = payload / "infra/docker/backend/Dockerfile"; file.parent.mkdir(parents=True); file.write_bytes(self.blobs[(wrapper.LINE706_SOURCE, "infra/docker/backend/Dockerfile")])
            authority = {"source_sha": wrapper.LINE706_SOURCE, "control_sha": CONTROL, "build_recipe": recipe}
            with mock.patch("subprocess.check_output", side_effect=[wrapper.LINE706_SOURCE + "\n", CONTROL + "\n", self.history.updated]), mock.patch("subprocess.run"):
                prepare(authority, payload, payload, payload / "recipe")
            self.assertEqual((payload / "recipe").read_bytes(), self.history.updated)
            for field in recipe:
                bad = copy.deepcopy(authority); bad["build_recipe"][field] = "invalid"
                with self.subTest(field=field), mock.patch("subprocess.check_output", side_effect=[wrapper.LINE706_SOURCE + "\n", CONTROL + "\n"]), self.assertRaisesRegex(ValueError, "identity mismatch"):
                    prepare(bad, payload, payload, payload / "bad")
            with mock.patch("subprocess.check_output", return_value=wrapper.LINE706_SOURCE + "\n"), self.assertRaisesRegex(ValueError, "authority required"):
                prepare({"source_sha": wrapper.LINE706_SOURCE}, payload, payload, payload / "missing")
        raw = subprocess.check_output(["git", "archive", wrapper.LINE706_SOURCE, "infra/docker/backend/Dockerfile", "apps/admin/Dockerfile"], cwd=ROOT)
        import tarfile
        with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
            for name in ("infra/docker/backend/Dockerfile", "apps/admin/Dockerfile"):
                self.assertEqual(archive.extractfile(name).read(), self.blobs[(wrapper.LINE701_SOURCE, name)])


class Line713BuildRecipeTest(unittest.TestCase):
    def setUp(self):
        self.history = Line706BuildRecipeTest(); self.history.setUp()
        self.source = {"sha": wrapper.LINE713_SOURCE, "tree": {"sha": wrapper.LINE713_TREE}, "parents": [{"sha": wrapper.LINE713_PARENT}]}
        self.reviewed = {"sha": wrapper.LINE713_REVIEWED, "tree": {"sha": wrapper.LINE713_TREE}}
        self.pull = {"state": "closed", "merged": True, "merge_commit_sha": wrapper.LINE713_SOURCE,
                     "base": {"ref": "main", "repo": {"full_name": wrapper.REPOSITORY}},
                     "head": {"sha": wrapper.LINE713_REVIEWED, "repo": {"full_name": wrapper.REPOSITORY}}}
        self.blobs = {path: subprocess.check_output(["git", "show", wrapper.LINE713_SOURCE + ":" + path], cwd=ROOT)
                      for path in ("infra/docker/backend/Dockerfile", "apps/admin/Dockerfile")}

    def get(self, path):
        if path.endswith("/pulls/713"): return self.pull
        for value in (self.source, self.reviewed):
            if path.endswith("/git/commits/" + value["sha"]): return value
        for name, body in self.blobs.items():
            if path.endswith("/contents/" + name + "?ref=" + wrapper.LINE713_SOURCE):
                return {"type": "file", "encoding": "base64", "content": base64.b64encode(body).decode()}
        return self.history.get(path)

    def recipe(self, native=False):
        return wrapper.authorize_old_test_recipe(wrapper.LINE713_SOURCE, CONTROL, None if native else self.get)["build_recipe"]

    def test_native_and_injected_exact_recipe_and_existing_history(self):
        with mock.patch.object(wrapper, "validate_required_checks"):
            expected = self.recipe()
            with mock.patch.object(wrapper, "_github_get_response", side_effect=lambda path, **kw: io.BytesIO(json.dumps(self.get(path)).encode())) as transport:
                self.assertEqual(self.recipe(native=True), expected)
            self.assertEqual(len([c for c in transport.call_args_list if "/compare/" in c.args[0]]), 4)
        self.assertEqual(expected["kind"], "line713-os-security")
        self.assertEqual(expected["source_sha"], wrapper.LINE713_SOURCE)
        self.assertEqual(expected["recipe_sha"], wrapper.LINE701_RECIPE_COMMIT)
        self.assertEqual(expected["recipe_sha256"], wrapper.LINE698_RECIPE_SHA256)

    def test_wrong_source_provenance_dockerfiles_or_ancestry_rejected(self):
        for case in ("merge", "head", "base", "tree", "reviewed_tree", "parent", "api", "admin", "ancestor", "unmerged"):
            self.setUp()
            if case == "merge": self.pull["merge_commit_sha"] = CONTROL
            elif case == "head": self.pull["head"]["sha"] = CONTROL
            elif case == "base": self.pull["base"]["ref"] = "other"
            elif case == "tree": self.source["tree"]["sha"] = TREE
            elif case == "reviewed_tree": self.reviewed["tree"]["sha"] = TREE
            elif case == "parent": self.source["parents"] = []
            elif case == "api": self.blobs["infra/docker/backend/Dockerfile"] += b"RUN arbitrary\n"
            elif case == "admin": self.blobs["apps/admin/Dockerfile"] += b"RUN arbitrary\n"
            elif case == "ancestor": self.history.history.ancestor = False
            elif case == "unmerged": self.pull["merged"] = False
            with self.subTest(case=case), mock.patch.object(wrapper, "validate_required_checks"), self.assertRaises(wrapper.WrapperError): self.recipe()

    def test_required_checks_and_arbitrary_source_rejected(self):
        with mock.patch.object(wrapper, "validate_required_checks", side_effect=wrapper.WrapperError("checks")), self.assertRaises(wrapper.WrapperError): self.recipe()
        self.assertEqual(wrapper.authorize_old_test_recipe("f" * 40, CONTROL, self.get), {})

    def test_materialization_requires_exact_recipe_fields_and_control(self):
        prepare = runpy.run_path(str(ROOT / "scripts/ops/old_test_source_authority.py"))["prepare_recipe"]
        with mock.patch.object(wrapper, "validate_required_checks"):
            recipe = self.recipe()
        with tempfile.TemporaryDirectory() as temp:
            payload = Path(temp); file = payload / "infra/docker/backend/Dockerfile"; file.parent.mkdir(parents=True); file.write_bytes(self.blobs["infra/docker/backend/Dockerfile"])
            authority = {"source_sha": wrapper.LINE713_SOURCE, "control_sha": CONTROL, "build_recipe": recipe}
            with mock.patch("subprocess.check_output", side_effect=[wrapper.LINE713_SOURCE + "\n", CONTROL + "\n", self.history.history.updated]), mock.patch("subprocess.run"):
                prepare(authority, payload, payload, payload / "recipe")
            self.assertEqual((payload / "recipe").read_bytes(), self.history.history.updated)
            for field in recipe:
                bad = copy.deepcopy(authority); bad["build_recipe"][field] = "invalid"
                with self.subTest(field=field), mock.patch("subprocess.check_output", side_effect=[wrapper.LINE713_SOURCE + "\n", CONTROL + "\n"]), self.assertRaisesRegex(ValueError, "identity mismatch"):
                    prepare(bad, payload, payload, payload / "bad")
            bad = copy.deepcopy(authority); bad['control_sha'] = TREE
            with mock.patch("subprocess.check_output", side_effect=[wrapper.LINE713_SOURCE + "\n", CONTROL + "\n"]), self.assertRaisesRegex(ValueError, "identity mismatch"):
                prepare(bad, payload, payload, payload / "bad-control")
            with mock.patch("subprocess.check_output", return_value=wrapper.LINE713_SOURCE + "\n"), self.assertRaisesRegex(ValueError, "authority required"):
                prepare({"source_sha": wrapper.LINE713_SOURCE}, payload, payload, payload / "missing")

    def test_approval_source_migrations_and_recipe_blobs(self):
        approval = json.loads(subprocess.check_output(["git", "show", "97278dabff60352df0a3ab12024a4efe35e195a8:" + wrapper.OLD_AUTHORITY_PATH], cwd=ROOT, text=True))
        self.assertEqual((approval['source_pr'],approval['source_sha'],approval['image_mode'],approval['platform']),
                         (713,wrapper.LINE713_SOURCE,'normal','linux/amd64'))
        self.assertIs(approval['activation_authorized'],False)
        self.assertIn(wrapper.LINE713_TREE,approval['authority']);self.assertIn('migrations=[]',approval['authority'])
        unchanged = ['infra/docker/backend/Dockerfile','apps/admin/Dockerfile','apps/api/database/migrations-v2',
                     'apps/api/composer.json','apps/api/composer.lock','package.json','pnpm-lock.yaml']
        self.assertEqual(subprocess.check_output(['git','diff','--name-only',wrapper.LINE706_SOURCE,wrapper.LINE713_SOURCE,'--',*unchanged],cwd=ROOT),b'')
        migrations = subprocess.check_output(['git','ls-tree','-r','--name-only',wrapper.LINE713_SOURCE,'--','apps/api/database/migrations-v2'],cwd=ROOT,text=True).splitlines()
        self.assertEqual(sum(p.endswith('.php') for p in migrations),116)


class Line717SourceAuthorityTest(unittest.TestCase):
    SOURCE = "85627907ed67f95459fbd1c2c4c7f6c554836499"
    REVIEWED = "4d15712527d988ac508f73875cdc4577ceb990b4"
    TREE = "7013ddf9ca2271dc88391995c49b0d6a4dd4d72b"

    def setUp(self):
        self.fixture = OldTestSourceAuthorityTest(); self.fixture.setUp()
        self.fixture.approval = json.loads(subprocess.check_output(["git", "show", "91b0f4041c50879dfff95b9cbacf8f24628163bc:" + wrapper.OLD_AUTHORITY_PATH], cwd=ROOT, text=True))
        self.fixture.pull['merge_commit_sha'] = self.SOURCE
        self.fixture.pull['head']['sha'] = self.REVIEWED
        self.fixture.comparison.update(merge_base_commit={'sha': self.SOURCE}, base_commit={'sha': self.SOURCE})

    def get(self, path):
        if '/git/commits/' in path:
            return {'sha': path.rsplit('/', 1)[1], 'tree': {'sha': self.TREE}}
        return self.fixture.get(path.replace('/pulls/717', '/pulls/549'))

    def test_exact_native_and_injected_source_and_source_recipe(self):
        args = ('LINEUX-20261120', '717', self.SOURCE, CONTROL)
        result = wrapper.authorize_old_test_source(*args, get=self.get)
        with mock.patch.object(wrapper, '_github_get_response', side_effect=lambda path, **kw: io.BytesIO(json.dumps(self.get(path)).encode())) as transport:
            self.assertEqual(wrapper.authorize_old_test_source(*args), result)
        self.assertTrue(any('/compare/' in call.args[0] for call in transport.call_args_list))
        self.assertEqual(result['source_tree'], self.TREE)
        self.assertEqual(result['reviewed_sha'], self.REVIEWED)
        self.assertNotIn('build_recipe', result)
        prepare = runpy.run_path(str(ROOT / 'scripts/ops/old_test_source_authority.py'))['prepare_recipe']
        with tempfile.TemporaryDirectory() as temp:
            payload = Path(temp); recipe = payload / 'infra/docker/backend/Dockerfile'
            recipe.parent.mkdir(parents=True)
            original = subprocess.check_output(
                ['git', 'show', self.SOURCE + ':infra/docker/backend/Dockerfile'], cwd=ROOT
            )
            recipe.write_bytes(original)
            with mock.patch('subprocess.check_output', return_value=self.SOURCE+'\n'):
                prepare(result, payload, ROOT, payload/'approved')
            self.assertEqual((payload/'approved').read_bytes(), original)
            self.assertEqual(hashlib.sha256(original).hexdigest(), '21dbdf91513cf3deea0a2cc72a3ae5eaf2d7822f9b12b505e4b218710600906e')
            self.assertIn(b'PHP_VERSION_ID !== 80428', original)
            with mock.patch('subprocess.check_output', return_value=CONTROL+'\n'), self.assertRaisesRegex(ValueError, 'payload mismatch'):
                prepare(result, payload, ROOT, payload/'wrong')

    def test_invalid_source_tree_merge_and_scope_fail_closed(self):
        for field, invalid in [('source_sha', CONTROL), ('platform', 'linux/arm64'), ('activation_authorized', True), ('source_pr', 713)]:
            self.setUp(); self.fixture.approval[field] = invalid
            with self.subTest(field=field), self.assertRaises(wrapper.WrapperError):
                wrapper.authorize_old_test_source('LINEUX-20261120', '717', self.SOURCE, CONTROL, get=self.get)
        self.setUp(); self.fixture.pull['merged'] = False
        with self.assertRaises(wrapper.WrapperError):
            wrapper.authorize_old_test_source('LINEUX-20261120', '717', self.SOURCE, CONTROL, get=self.get)
        self.setUp()
        def wrong_tree(path):
            result = self.get(path)
            if path.endswith('/git/commits/'+self.REVIEWED): result['tree']['sha'] = TREE
            return result
        with self.assertRaisesRegex(wrapper.WrapperError, 'tree_mismatch'):
            wrapper.authorize_old_test_source('LINEUX-20261120', '717', self.SOURCE, CONTROL, get=wrong_tree)

    def test_inventory_preserves_history_and_requires_117_then_118(self):
        def git(*args): return subprocess.check_output(['git', *args], cwd=ROOT, text=True).strip()
        self.assertEqual(git('rev-parse', self.SOURCE+'^{tree}'), self.TREE)
        # Deleted task heads need not be fetched by CI; the authorizer checks
        # their tree through GitHub, while Git validates the immutable tree.
        self.assertEqual(git('diff', '--name-only', self.TREE, self.SOURCE), '')
        before = dict(line.split('\t') for line in git('ls-tree', '-r', wrapper.LINE713_SOURCE, '--', 'apps/api/database/migrations-v2').splitlines())
        after = dict(line.split('\t') for line in git('ls-tree', '-r', self.SOURCE, '--', 'apps/api/database/migrations-v2').splitlines())
        before = {v:k for k,v in before.items()}; after = {v:k for k,v in after.items()}
        self.assertEqual({p:after[p] for p in before}, before)
        self.assertEqual(sorted(set(after)-set(before)), ['apps/api/database/migrations-v2/2026_11_20_000117_add_v2_line_quota_system_actor.php', 'apps/api/database/migrations-v2/2026_11_20_000118_add_v2_line_quota_initial_origin.php'])
        approval = self.fixture.approval
        self.assertEqual((approval['source_pr'], approval['source_sha'], approval['image_mode'], approval['platform']), (717,self.SOURCE,'normal','linux/amd64'))
        for value in [self.REVIEWED,self.TREE,'Migration117 then118','HOLD_UNAPPROVED_FINDING','no unconditional old API/Worker fallback']:
            self.assertIn(value, approval['authority'])


class GithubReadTransportTest(unittest.TestCase):
    def test_structured_sha_comparison_reaches_canonical_get_transport(self):
        for source, control in ((PAYLOAD, CONTROL), (PAYLOAD.upper(), CONTROL.upper())):
            with self.subTest(source=source), \
                 mock.patch.object(wrapper, "installation_token", return_value="unit-test-credential"), \
                 mock.patch.object(wrapper.urllib.request, "urlopen", return_value=io.BytesIO(b'{"status":"ahead"}')) as opener:
                self.assertEqual(wrapper.api_compare(wrapper.REPOSITORY, source, control), {"status": "ahead"})
                request = opener.call_args.args[0]
                self.assertEqual(request.full_url, f"https://api.github.com/repos/ideal-sol/oripa/compare/{PAYLOAD}...{CONTROL}?per_page=1")
                self.assertEqual(request.get_method(), "GET")
                self.assertEqual(opener.call_args.kwargs, {"timeout": 60})

    def test_compare_rejects_non_sha_components_before_credentials_or_network(self):
        invalid = (
            "a" * 39, "a" * 41, "g" * 40, "main", "v1.0.0", "", None,
            PAYLOAD + "/extra", PAYLOAD + "?unexpected=value", PAYLOAD + "#fragment",
            PAYLOAD + "%2f", PAYLOAD + "\\extra", "../main", "%2e%2e",
            "%2E%2E", "%252e%252e", "..%2f", "%2e%2e%2f", "%255c..",
            PAYLOAD + "\n", PAYLOAD + "\r", PAYLOAD + "\x00",
        )
        with mock.patch.object(wrapper, "installation_token") as credential, \
             mock.patch.object(wrapper.urllib.request, "urlopen") as opener:
            for value in invalid:
                for source, control in ((value, CONTROL), (PAYLOAD, value)):
                    with self.subTest(source=source, control=control), self.assertRaisesRegex(wrapper.WrapperError, "github_compare_identity_invalid"):
                        wrapper.api_compare(wrapper.REPOSITORY, source, control)
            for repository in ("external/repository", "ideal-sol/other", "ideal-sol/oripa/..", "https://api.github.com/repos/ideal-sol/oripa", "ideal-sol%2foripa", None):
                with self.subTest(repository=repository), self.assertRaisesRegex(wrapper.WrapperError, "github_compare_identity_invalid"):
                    wrapper.api_compare(repository, PAYLOAD, CONTROL)
            credential.assert_not_called()
            opener.assert_not_called()

    def test_generic_paths_still_reject_traversal_and_raw_compare(self):
        invalid = (
            "../", "../../", "/foo/../bar", "/%2e%2e", "/%2E%2E",
            "/%252e%252e", "/..%2f", "/%2e%2e%2f", "/foo\\..\\bar",
            "/foo/%252e%2E%255cbar", "/%255c..", "/foo%0abar", "/foo#fragment",
            "https://api.github.com/repos/ideal-sol/oripa", "//external/host", None,
        )
        comparisons = (
            f"{PAYLOAD}...{CONTROL}", f"{'a' * 39}...{CONTROL}", f"{'a' * 41}...{CONTROL}",
            f"{PAYLOAD}..{CONTROL}", f"{PAYLOAD}....{CONTROL}",
            f"{PAYLOAD}/{CONTROL}", f"{PAYLOAD}%252f{CONTROL}",
            f"{PAYLOAD}...main", f"main...{CONTROL}", f"{PAYLOAD}...{CONTROL}/extra",
            f"{PAYLOAD}%2f...{CONTROL}", f"{PAYLOAD}...{CONTROL}?unexpected=value",
            f"{PAYLOAD}...{CONTROL}#fragment", "../...", "%2e%2e%2f...main",
        )
        with mock.patch.object(wrapper, "installation_token") as credential, \
             mock.patch.object(wrapper.urllib.request, "urlopen") as opener:
            for path in invalid + tuple("/repos/ideal-sol/oripa/compare/" + value for value in comparisons):
                with self.subTest(path=path), self.assertRaisesRegex(wrapper.WrapperError, "github_path_invalid"):
                    wrapper.api_get(path)
            credential.assert_not_called()
            opener.assert_not_called()

    def test_compare_operation_does_not_accept_a_combined_path_or_extra_options(self):
        with mock.patch.object(wrapper, "installation_token") as credential, \
             mock.patch.object(wrapper.urllib.request, "urlopen") as opener:
            for source in (f"{PAYLOAD}/{CONTROL}", f"{PAYLOAD}...{CONTROL}"):
                with self.subTest(source=source), self.assertRaises(wrapper.WrapperError):
                    wrapper.api_compare(wrapper.REPOSITORY, source, CONTROL)
            with self.assertRaises(TypeError):
                wrapper.api_compare(wrapper.REPOSITORY, PAYLOAD, CONTROL, query="unexpected=value")
            credential.assert_not_called()
            opener.assert_not_called()

    def test_existing_generic_read_paths_reach_transport_unchanged(self):
        paths = (
            "/repos/ideal-sol/oripa/branches/main",
            "/repos/ideal-sol/oripa/branches/archive%2Fv1-current",
            "/repos/ideal-sol/oripa/actions/runs?per_page=100&page=2",
        )
        for path in paths:
            with self.subTest(path=path), \
                 mock.patch.object(wrapper, "installation_token", return_value="unit-test-credential"), \
                 mock.patch.object(wrapper.urllib.request, "urlopen", return_value=io.BytesIO(b"{}")) as opener:
                self.assertEqual(wrapper.api_get(path), {})
                self.assertEqual(opener.call_args.args[0].full_url, wrapper.API_ROOT + path)

    def test_compare_transport_errors_remain_sanitized(self):
        failures = (
            (wrapper.urllib.error.HTTPError("https://api.github.com", 404, "private response", {}, io.BytesIO(b"private body")), "github_api_http_404"),
            (wrapper.urllib.error.URLError("private connection detail"), "github_api_connection_failed"),
        )
        for error, expected in failures:
            with self.subTest(expected=expected), \
                 mock.patch.object(wrapper, "installation_token", return_value="unit-test-credential"), \
                 mock.patch.object(wrapper.urllib.request, "urlopen", side_effect=error), \
                 self.assertRaisesRegex(wrapper.WrapperError, "^" + expected + "$"):
                wrapper.api_compare(wrapper.REPOSITORY, PAYLOAD, CONTROL)


class OldTestSourceAuthorityTest(unittest.TestCase):
    def setUp(self):
        self.approval = {
            "schema_version": "1.0",
            "repository": wrapper.REPOSITORY,
            "task_id": TASK_ID,
            "source_pr": 549,
            "source_sha": PAYLOAD,
            "target": "old-test",
            "platform": "linux/amd64",
            "image_mode": "normal",
            "authority": "Human-approved exact OLD Test payload: synthetic unit test",
            "activation_authorized": False,
        }
        self.main = {"protected": True, "commit": {"sha": CONTROL}}
        self.pull = {
            "state": "closed", "merged": True, "merge_commit_sha": PAYLOAD,
            "base": {"ref": "main", "repo": {"full_name": wrapper.REPOSITORY}},
            "head": {"sha": REVIEWED, "repo": {"full_name": wrapper.REPOSITORY}},
        }
        self.comparison = {
            "status": "ahead", "merge_base_commit": {"sha": PAYLOAD},
            "base_commit": {"sha": PAYLOAD},
        }
        self.check_conclusion = "success"
        self.check_app = "github-actions"

    def get(self, path):
        if path.endswith("/branches/main"):
            return copy.deepcopy(self.main)
        if "/contents/" in path:
            return {"encoding": "base64", "content": base64.b64encode(json.dumps(self.approval).encode()).decode()}
        if "/compare/" in path:
            return self.comparison
        if path.endswith("/pulls/549"):
            return self.pull
        if "/git/commits/" in path:
            return {"sha": path.rsplit("/", 1)[1], "tree": {"sha": TREE}}
        if "/check-runs?" in path:
            sha = path.split("/commits/")[1].split("/")[0]
            return {"total_count": 5, "check_runs": [
                {"id": index, "name": name, "head_sha": sha,
                 "status": "completed", "conclusion": self.check_conclusion,
                 "started_at": "2026-09-29T00:00:00Z",
                 "app": {"id": 15368, "slug": self.check_app, "owner": {"login": "github"}}}
                for index, name in enumerate(sorted(wrapper.REQUIRED_CHECKS), start=1)
            ]}
        raise AssertionError(path)

    def authorize(self, source=PAYLOAD, control=CONTROL):
        return wrapper.authorize_old_test_source(TASK_ID, "549", source, control, get=self.get)

    def test_configured_approval_preserves_distinct_payload_and_control(self):
        self.approval = json.loads(subprocess.check_output(["git", "show", wrapper.LINE701_RECIPE_COMMIT + ":" + wrapper.OLD_AUTHORITY_PATH], cwd=ROOT, text=True))
        source = self.approval["source_sha"]
        source_pr = str(self.approval["source_pr"])
        task = self.approval["task_id"]
        self.pull["merge_commit_sha"] = source
        self.comparison = {
            "status": "ahead", "merge_base_commit": {"sha": source},
            "base_commit": {"sha": source},
        }

        def transport(path):
            if path.endswith("/branches/main"):
                return self.main
            if ("/contents/infra/" in path or "/git/commits/" in path
                    or path.endswith("/pulls/700") or "/pulls?per_page=100" in path):
                return recipe_fixture.get(path)
            return self.get(path.replace(f"/pulls/{source_pr}", "/pulls/549"))

        recipe_fixture = Line698BuildRecipeTest()
        recipe_fixture.setUp()
        source_get = transport
        def transport(path):
            if path.endswith("/git/commits/" + source) or path.endswith("/git/commits/" + self.pull['head']['sha']):
                return self.get(path)
            return source_get(path)

        with mock.patch.object(wrapper, "installation_token") as credential:
            result = wrapper.authorize_old_test_source(task, source_pr, source, CONTROL, get=transport)
            self.assertEqual(result["source_sha"], source)
            self.assertEqual(result["control_sha"], CONTROL)
            self.assertNotEqual(result["source_sha"], result["control_sha"])
            self.assertEqual(result["image_mode"], "normal")
            self.assertIs(self.approval["activation_authorized"], False)
            for field, invalid in (("source_sha", CONTROL), ("activation_authorized", True)):
                original = self.approval[field]
                self.approval[field] = invalid
                with self.subTest(field=field), self.assertRaises(wrapper.WrapperError):
                    wrapper.authorize_old_test_source(task, source_pr, source, CONTROL, get=transport)
                self.approval[field] = original
            credential.assert_not_called()

    def test_ci_injected_read_transport_does_not_use_host_credentials(self):
        transport = mock.Mock(side_effect=self.get)
        with mock.patch.object(wrapper, "installation_token") as credential, \
             mock.patch.object(wrapper.urllib.request, "urlopen") as opener:
            result = wrapper.authorize_old_test_source(TASK_ID, "549", PAYLOAD, CONTROL, get=transport)
        self.assertEqual(result["source_sha"], PAYLOAD)
        transport.assert_any_call(f"/repos/{wrapper.REPOSITORY}/compare/{PAYLOAD}...{CONTROL}?per_page=1")
        credential.assert_not_called()
        opener.assert_not_called()

    def test_full_authority_uses_real_path_guards_and_http_transport(self):
        requests = []
        def respond(request, **options):
            path = request.full_url.removeprefix(wrapper.API_ROOT)
            requests.append(path)
            return io.BytesIO(json.dumps(self.get(path)).encode())
        with mock.patch.object(wrapper, "installation_token", return_value="unit-test-credential"), \
             mock.patch.object(wrapper.urllib.request, "urlopen", side_effect=respond):
            result = wrapper.authorize_old_test_source(TASK_ID, "549", PAYLOAD, CONTROL)
        self.assertEqual(result["source_sha"], PAYLOAD)
        self.assertEqual(requests.count(f"/repos/{wrapper.REPOSITORY}/compare/{PAYLOAD}...{CONTROL}?per_page=1"), 1)

    def recipe_response(self, path):
        if path.endswith("/branches/main") or "/check-runs?" in path:
            return self.get(path)
        if "/contents/" + wrapper.OLD_AUTHORITY_PATH in path:
            approval = {**self.approval, "source_sha": self.build_recipe.source}
            return {"encoding": "base64", "content": base64.b64encode(json.dumps(approval).encode()).decode()}
        if path.endswith("/pulls/549"):
            return {**self.pull, "merge_commit_sha": self.build_recipe.source}
        if f"/compare/{self.build_recipe.source}..." in path:
            return {"status": "ahead", "base_commit": {"sha": self.build_recipe.source},
                    "merge_base_commit": {"sha": self.build_recipe.source}}
        return self.build_recipe.get(path)

    def test_recipe_dispatch_uses_real_default_transport_and_path_guards(self):
        self.build_recipe = OldTestBuildRecipeTest()
        self.build_recipe.setUp()
        requests = []
        def respond(request, **options):
            path = request.full_url.removeprefix(wrapper.API_ROOT)
            requests.append(path)
            return io.BytesIO(json.dumps(self.recipe_response(path)).encode())
        dispatch = mock.Mock(return_value=(204, None))
        with mock.patch.object(wrapper, "installation_token", return_value="unit-test-credential"), \
             mock.patch.object(wrapper.urllib.request, "urlopen", side_effect=respond), \
             mock.patch.object(wrapper, "secure_policy", return_value={"lane": "Strict Change", "activation": "deferred"}), \
             mock.patch.object(wrapper.runpy, "run_path", return_value={"request": dispatch}), \
             mock.patch.object(wrapper, "api_get", wraps=wrapper.api_get) as generic:
            result = wrapper.dispatch_old_test_artifact(TASK_ID, "549", self.build_recipe.source)
        self.assertEqual(result["status"], "dispatched")
        self.assertEqual(result["build_recipe"]["recipe_sha"], self.build_recipe.recipe["recipe_sha"])
        for source in (self.build_recipe.source, self.build_recipe.recipe["recipe_sha"]):
            self.assertEqual(requests.count(f"/repos/{wrapper.REPOSITORY}/compare/{source}...{CONTROL}?per_page=1"), 1)
        self.assertFalse(any("/compare/" in call.args[0] for call in generic.call_args_list))
        dispatch.assert_called_once_with("POST", "/repos/ideal-sol/oripa/actions/workflows/old-test-main-artifact.yml/dispatches",
                                         {"ref": "main", "inputs": {"task_id": TASK_ID, "pr_number": "549", "source_sha": self.build_recipe.source}})

    def test_recipe_authority_injected_transport_remains_offline(self):
        self.build_recipe = OldTestBuildRecipeTest()
        self.build_recipe.setUp()
        with mock.patch.object(wrapper, "installation_token") as credential, \
             mock.patch.object(wrapper.urllib.request, "urlopen") as opener:
            result = wrapper.authorize_old_test_source(TASK_ID, "549", self.build_recipe.source, CONTROL, get=self.recipe_response)
        self.assertEqual(result["build_recipe"]["recipe_sha"], self.build_recipe.recipe["recipe_sha"])
        credential.assert_not_called()
        opener.assert_not_called()

    def test_approved_payload_is_allowed_as_protected_main_ancestor(self):
        result = self.authorize()
        self.assertEqual(result["source_sha"], PAYLOAD)
        self.assertEqual(result["control_sha"], CONTROL)
        self.assertNotEqual(result["source_sha"], result["control_sha"])
        self.assertEqual(result["source_tree"], TREE)

    def test_approved_current_main_is_allowed(self):
        self.main["commit"]["sha"] = PAYLOAD
        self.comparison["status"] = "identical"
        self.assertEqual(self.authorize(control=PAYLOAD)["source_sha"], PAYLOAD)

    def test_only_explicitly_approved_api_or_api_admin_inventory_is_authority(self):
        for mode in ("api-only", "normal", "admin-only"):
            self.approval["image_mode"] = mode
            with self.subTest(mode=mode):
                result = self.authorize()
                self.assertEqual(result["image_mode"], mode)
                self.assertEqual(result["source_sha"], PAYLOAD)
        for source in (REVIEWED, CONTROL, "0ce41ab473fd5a4fb44773041ae097ffb40b14ce"):
            with self.subTest(source=source), self.assertRaisesRegex(wrapper.WrapperError, "approval_mismatch"):
                self.authorize(source=source)

    def test_malformed_unknown_and_unapproved_sha_rejected_before_build(self):
        for source in ("main", "", "abc123", "f" * 40, "../main"):
            with self.subTest(source=source), self.assertRaises(wrapper.WrapperError):
                self.authorize(source=source)

    def test_pr_only_commit_and_diverged_history_rejected_even_if_manifest_names_it(self):
        for status in ("behind", "diverged"):
            self.comparison["status"] = status
            with self.subTest(status=status), self.assertRaisesRegex(wrapper.WrapperError, "not_main_ancestor"):
                self.authorize()
        self.comparison["status"] = "ahead"
        self.comparison["merge_base_commit"]["sha"] = REVIEWED
        with self.assertRaisesRegex(wrapper.WrapperError, "not_main_ancestor"):
            self.authorize()

    def test_unprotected_main_and_wrong_control_rejected(self):
        self.main["protected"] = False
        with self.assertRaises(wrapper.WrapperError):
            self.authorize()
        self.main["protected"] = True
        with self.assertRaises(wrapper.WrapperError):
            self.authorize(control="a" * 40)

    def test_target_architecture_identity_and_activation_scope_fail_closed(self):
        for field, value in (("target", "production"), ("target", "new-server"),
                             ("platform", "linux/arm64"), ("image_mode", "agency"),
                             ("image_mode", "admin-agency"), ("image_mode", ""),
                             ("task_id", "OTHER-123"), ("source_pr", 514),
                             ("activation_authorized", True), ("authority", "arbitrary")):
            original = self.approval[field]
            self.approval[field] = value
            with self.subTest(field=field, value=value), self.assertRaisesRegex(wrapper.WrapperError, "approval_mismatch"):
                self.authorize()
            self.approval[field] = original

    def test_merged_internal_source_pr_is_required(self):
        for field, value in (("merged", False), ("state", "open"), ("merge_commit_sha", REVIEWED)):
            original = self.pull[field]
            self.pull[field] = value
            with self.subTest(field=field), self.assertRaisesRegex(wrapper.WrapperError, "source_pr_mismatch"):
                self.authorize()
            self.pull[field] = original
        self.pull["head"]["repo"]["full_name"] = "external/fork"
        with self.assertRaises(wrapper.WrapperError):
            self.authorize()

    def test_tree_mismatch_and_main_race_are_rejected(self):
        original = self.get
        def changed(path):
            result = original(path)
            if path.endswith("/git/commits/" + REVIEWED):
                result["tree"]["sha"] = "f" * 40
            return result
        with self.assertRaisesRegex(wrapper.WrapperError, "tree_mismatch"):
            wrapper.authorize_old_test_source(TASK_ID, "549", PAYLOAD, CONTROL, get=changed)
        calls = []
        def moved(path):
            result = original(path)
            if path.endswith("/branches/main"):
                calls.append(path)
                if len(calls) > 1:
                    result["commit"]["sha"] = "f" * 40
            return result
        with self.assertRaisesRegex(wrapper.WrapperError, "control_moved"):
            wrapper.authorize_old_test_source(TASK_ID, "549", PAYLOAD, CONTROL, get=moved)

    def test_failed_or_untrusted_required_checks_are_rejected(self):
        self.check_conclusion = "failure"
        with self.assertRaisesRegex(wrapper.WrapperError, "required_checks"):
            self.authorize()
        self.check_conclusion = "success"
        self.check_app = "untrusted"
        with self.assertRaisesRegex(wrapper.WrapperError, "required_checks"):
            self.authorize()

    def test_dispatch_uses_only_validated_main_and_existing_authenticated_transport(self):
        transport = mock.Mock(return_value=(204, None))
        with mock.patch.object(wrapper, "secure_policy", return_value={"lane": "Strict Change", "activation": "deferred"}), \
             mock.patch.object(wrapper, "api_get", side_effect=self.get), \
             mock.patch.object(wrapper, "api_compare", return_value=self.comparison), \
             mock.patch.object(wrapper.runpy, "run_path", return_value={"request": transport}):
            result = wrapper.dispatch_old_test_artifact(TASK_ID, "549", PAYLOAD)
        self.assertEqual(result["status"], "dispatched")
        transport.assert_called_once_with("POST", "/repos/ideal-sol/oripa/actions/workflows/old-test-main-artifact.yml/dispatches",
                                          {"ref": "main", "inputs": {"task_id": TASK_ID, "pr_number": "549", "source_sha": PAYLOAD}})
        self.assertNotIn("token", json.dumps(result).lower())

    def test_dispatch_never_writes_when_approval_or_policy_fails(self):
        with mock.patch.object(wrapper, "secure_policy", return_value={"lane": "Lite Maintenance", "activation": "none"}), \
             mock.patch.object(wrapper.runpy, "run_path") as transport:
            with self.assertRaises(wrapper.WrapperError):
                wrapper.dispatch_old_test_artifact(TASK_ID, "549", PAYLOAD)
            transport.assert_not_called()


class OldTestArtifactBoundaryTest(unittest.TestCase):
    def test_builder_packages_api_admin_and_rejects_agency_before_docker(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            fixtures = {name: create_docker_archive(directory, name, artifact_kind="old-test")
                        for name in ("api", "admin")}
            arguments = artifact.parser().parse_args([
                "package", "--output", str(directory / "output"), "--task-id", TASK,
                "--pr-number", str(PR), "--source-sha", HEAD,
                "--created-at", "2026-08-12T00:00:00Z", "--artifact-kind", "old-test",
                "--image-mode", "normal", "--api-image", fixtures["api"]["reference"],
                "--admin-image", fixtures["admin"]["reference"],
            ])
            def inspect(reference):
                metadata = next(item for item in fixtures.values() if item["reference"] == reference)
                return {"Architecture": "amd64", "Os": "linux", "Id": metadata["image_id"],
                        "Config": {"Labels": metadata["labels"]}}
            def run(command, **options):
                if command[:3] == ["docker", "image", "save"]:
                    metadata = next(item for item in fixtures.values() if item["reference"] == command[-1])
                    with Path(command[command.index("--output") + 1]).open("wb") as output:
                        subprocess.run(["zstd", "--decompress", "--stdout", str(directory / metadata["archive"])], stdout=output, check=True)
                else:
                    self.assertEqual(command[0], "zstd")
                    subprocess.run(command, check=True)
                return ""
            with mock.patch.object(artifact, "docker_inspect", side_effect=inspect), \
                 mock.patch.object(artifact, "run", side_effect=run):
                artifact.package_images(arguments)
            result = artifact.verify_artifact(arguments.output, task_id=TASK, pr_number=PR,
                                              source_sha=HEAD, artifact_kind="old-test")
            self.assertEqual([item["name"] for item in result["images"]], ["api", "admin"])
            arguments.output = directory / "rejected"
            arguments.image_mode = "agency"
            with mock.patch.object(artifact, "docker_inspect") as docker, \
                 self.assertRaisesRegex(artifact.ArtifactError, "old_test_image_inventory_invalid"):
                artifact.package_images(arguments)
            docker.assert_not_called()

    def test_download_binds_outer_digest_provenance_control_and_inner_verifier(self):
        authority = {"task_id": TASK_ID, "source_sha": PAYLOAD, "source_pr": 549,
                     "control_sha": CONTROL, "target": "old-test", "platform": "linux/amd64"}
        run = {"event": "workflow_dispatch", "status": "completed", "conclusion": "success",
               "path": wrapper.OLD_WORKFLOW_PATH, "head_branch": "main", "head_sha": CONTROL,
               "run_attempt": 1}
        for image_mode, mutation in ((mode, change) for mode in ("api-only", "normal", "admin-only")
                                     for change in ("none", "source", "control", "attempt", "outer", "inventory", "mode")):
            authority["image_mode"] = image_mode
            with self.subTest(mode=image_mode, mutation=mutation), tempfile.TemporaryDirectory() as temporary:
                directory = Path(temporary)
                archive = directory / "test.zip"
                provenance = {**authority, "run_id": 123, "run_attempt": 1}
                if mutation in {"source", "control"}:
                    provenance[mutation + "_sha"] = "f" * 40
                if mutation == "attempt":
                    provenance["run_attempt"] = 2
                if mutation == "mode":
                    provenance["image_mode"] = "normal" if image_mode == "api-only" else "api-only"
                image_names = {"normal": ["api", "admin"], "api-only": ["api"], "admin-only": ["admin"]}[image_mode]
                manifest_names = image_names if mutation != "inventory" else list(reversed(image_names)) + ["agency"]
                with zipfile.ZipFile(archive, "w") as bundle:
                    for name in ["SHA256SUMS"] + [f"oripa-v2-{image}-linux-amd64.docker.tar.zst" for image in image_names]:
                        bundle.writestr(name, "fixture")
                    bundle.writestr("manifest.json", json.dumps({"images": [{"name": name} for name in manifest_names]}))
                    bundle.writestr("source-authority.json", json.dumps(provenance))
                digest = hashlib.sha256(archive.read_bytes()).hexdigest()
                metadata = {"name": wrapper.artifact_name(TASK_ID, PAYLOAD, True), "expired": False,
                            "workflow_run": {"id": 123}, "digest": "sha256:" + digest}
                def get(path):
                    if path.endswith("/branches/main"):
                        return {"commit": {"sha": CONTROL}}
                    if path.endswith("/artifacts/456"):
                        return metadata
                    if path.endswith("/runs/123"):
                        return run
                    raise AssertionError(path)
                def download(path, target):
                    shutil.copyfile(archive, target)
                    return "0" * 64 if mutation == "outer" else digest
                destination = directory / "result"
                with mock.patch.object(wrapper, "old_test_policy"), \
                     mock.patch.object(wrapper, "authorize_old_test_source", return_value=authority), \
                     mock.patch.object(wrapper, "api_get", side_effect=get), \
                     mock.patch.object(wrapper, "validate_destination", return_value=destination), \
                     mock.patch.object(wrapper, "download_to", side_effect=download), \
                     mock.patch.object(wrapper.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, b"control helper")) as runner:
                    if mutation == "none":
                        result = wrapper.download_preview_artifact(TASK_ID, "549", PAYLOAD, "456", str(destination), old_test=True)
                        self.assertEqual(result["status"], "verified")
                        self.assertEqual(result["control_sha"], CONTROL)
                        self.assertIn(f"{CONTROL}:scripts/ops/preview_image_artifact.py", runner.call_args_list[0].args[0])
                        self.assertEqual(runner.call_args_list[1].args[0][-4:], ["--artifact-kind", "old-test", "--architecture", "amd64"])
                    else:
                        with self.assertRaises(wrapper.WrapperError):
                            wrapper.download_preview_artifact(TASK_ID, "549", PAYLOAD, "456", str(destination), old_test=True)
                        runner.assert_not_called()
                        self.assertFalse(destination.exists())

    def test_old_test_api_archive_verifies_without_accepting_preview_or_production(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            create_artifact(directory, ("api",), artifact_kind="old-test")
            result = artifact.verify_artifact(directory, task_id=TASK, pr_number=PR,
                                              source_sha=HEAD, artifact_kind="old-test")
            self.assertEqual(result["artifact_kind"], "old-test")
            for kind in ("preview", "production-candidate"):
                with self.subTest(kind=kind), self.assertRaises(artifact.ArtifactError):
                    artifact.verify_artifact(directory, task_id=TASK, pr_number=PR,
                                             source_sha=HEAD, artifact_kind=kind)

    def test_old_test_api_admin_archive_verifies_but_not_as_preview_or_production(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            create_artifact(directory, ("api", "admin"), artifact_kind="old-test")
            result = artifact.verify_artifact(directory, task_id=TASK, pr_number=PR,
                                              source_sha=HEAD, artifact_kind="old-test")
            self.assertEqual([item["name"] for item in result["images"]], ["api", "admin"])
            for kind in ("preview", "production-candidate"):
                with self.subTest(kind=kind), self.assertRaises(artifact.ArtifactError):
                    artifact.verify_artifact(directory, task_id=TASK, pr_number=PR,
                                             source_sha=HEAD, artifact_kind=kind)

    def test_old_test_admin_only_archive_verifies(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            create_artifact(directory, ("admin",), artifact_kind="old-test")
            result = artifact.verify_artifact(directory, task_id=TASK, pr_number=PR,
                                              source_sha=HEAD, artifact_kind="old-test")
            self.assertEqual([item["name"] for item in result["images"]], ["admin"])
            for kind in ("preview", "production-candidate"):
                with self.subTest(kind=kind), self.assertRaises(artifact.ArtifactError):
                    artifact.verify_artifact(directory, task_id=TASK, pr_number=PR,
                                             source_sha=HEAD, artifact_kind=kind)

    def test_old_test_rejects_arm64_agency_and_reordered_inventory(self):
        with self.assertRaisesRegex(artifact.ArtifactError, "architecture_invalid"):
            artifact.validate_target("old-test", "arm64")
        for names in (("api", "admin", "agency"), ("admin", "api")):
            with self.subTest(names=names), tempfile.TemporaryDirectory() as temporary:
                directory = Path(temporary)
                create_artifact(directory, names, artifact_kind="old-test")
                with self.assertRaises(artifact.ArtifactError):
                    artifact.verify_artifact(directory, task_id=TASK, pr_number=PR,
                                             source_sha=HEAD, artifact_kind="old-test")

    def test_old_test_api_admin_zip_preserves_exact_inventory_and_provenance(self):
        for extra in (None, "oripa-v2-agency-linux-amd64.docker.tar.zst", "unexpected"):
            with self.subTest(extra=extra), tempfile.TemporaryDirectory() as temporary:
                directory = Path(temporary)
                archive = directory / "test.zip"
                names = {"manifest.json", "SHA256SUMS", "source-authority.json",
                         "oripa-v2-api-linux-amd64.docker.tar.zst", "oripa-v2-admin-linux-amd64.docker.tar.zst"}
                if extra:
                    names.add(extra)
                with zipfile.ZipFile(archive, "w") as bundle:
                    for name in names:
                        bundle.writestr(name, "fixture")
                if extra:
                    with self.assertRaises(wrapper.WrapperError):
                        wrapper.safe_extract(archive, directory, True)
                else:
                    wrapper.safe_extract(archive, directory, True)

    def test_preview_run_cannot_supply_old_test_artifact_and_vice_versa(self):
        run = {"event": "workflow_dispatch", "status": "completed", "conclusion": "success",
               "path": ".github/workflows/preview-image-build.yml", "head_branch": "main"}
        with mock.patch.object(wrapper, "api_get", return_value=run):
            wrapper.validated_run(123)
            with self.assertRaises(wrapper.WrapperError):
                wrapper.validated_run(123, True)
            run["path"] = wrapper.OLD_WORKFLOW_PATH
            wrapper.validated_run(123, True)
            with self.assertRaises(wrapper.WrapperError):
                wrapper.validated_run(123)
            run["head_branch"] = "task-branch"
            with self.assertRaises(wrapper.WrapperError):
                wrapper.validated_run(123, True)

    def test_old_test_zip_requires_provenance_and_forbids_extra_members(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            archive = directory / "test.zip"
            names = {"manifest.json", "SHA256SUMS", "oripa-v2-api-linux-amd64.docker.tar.zst"}
            with zipfile.ZipFile(archive, "w") as bundle:
                for name in names:
                    bundle.writestr(name, "fixture")
            with self.assertRaises(wrapper.WrapperError):
                wrapper.safe_extract(archive, directory, True)
            with zipfile.ZipFile(archive, "a") as bundle:
                bundle.writestr("source-authority.json", "{}")
            wrapper.safe_extract(archive, directory, True)
            with self.assertRaises(wrapper.WrapperError):
                wrapper.safe_extract(archive, directory)
            with zipfile.ZipFile(archive, "a") as bundle:
                bundle.writestr("../escape", "fixture")
            with self.assertRaises(wrapper.WrapperError):
                wrapper.safe_extract(archive, directory, True)

    def test_workflow_separates_control_and_payload_and_has_no_runtime_authority(self):
        workflow = (ROOT / wrapper.OLD_WORKFLOW_PATH).read_text()
        for required in ("runs-on: ubuntu-24.04", "path: control", "path: payload",
                         "ref: ${{ github.sha }}", "ref: ${{ steps.authority.outputs.checkout_sha }}",
                         "control/scripts/ops/old_test_source_authority.py",
                         "--platform linux/amd64 --target preview", "--artifact-kind old-test",
                         'OCI_REVISION=${INPUT_SOURCE_SHA}', "persist-credentials: false",
                         "source-authority.json", 'if [[ "$image_mode" == normal || "$image_mode" == admin-only ]]; then',
                         '--file apps/admin/Dockerfile', '--admin-image "$admin_image"',
                         '--image-mode "$image_mode"', 'test "$image_mode" = api-only || test "$image_mode" = normal'):
            self.assertIn(required, workflow)
        for forbidden in ("continue-on-error", "secrets.", "docker run", "docker compose",
                          "--platform linux/arm64", "environment: production", "actions: write",
                          "apps/agency/Dockerfile", "--agency-image"):
            self.assertNotIn(forbidden, workflow)
        preview = (ROOT / ".github/workflows/preview-image-build.yml").read_text()
        self.assertIn('if head.get("sha") != head_sha:', preview)
        self.assertIn('raise SystemExit("pull request head mismatch")', preview)
        self.assertIn("tests.ops.test_old_test_source_authority", (ROOT / ".github/workflows/platform-ci.yml").read_text())


if __name__ == "__main__":
    unittest.main()


class NodeAdminApprovalTest(unittest.TestCase):
    def test_readiness_classifier_keeps_old_test_scope_and_activation_boundary(self):
        from scripts.release.readiness import change, records
        approval = json.loads((ROOT / wrapper.OLD_AUTHORITY_PATH).read_text())
        def git(_repository, *args):
            if args[0] == "show":
                return json.dumps(approval).encode()
            if args[0] == "rev-parse":
                return (TREE + "\n").encode()
            self.assertEqual(args[:2], ("merge-base", "--is-ancestor"))
            return b""
        with mock.patch.object(change, "git", side_effect=git):
            result = change.validate_authority(ROOT, HEAD, wrapper.OLD_AUTHORITY_PATH, CONTROL)
            self.assertEqual(result["source_sha"], approval["source_sha"])
            for key, invalid in (("target", "production"), ("platform", "linux/arm64"),
                                 ("image_mode", "agency"), ("activation_authorized", True)):
                original = approval[key]
                approval[key] = invalid
                with self.subTest(key=key), self.assertRaises(records.RecordError):
                    change.validate_authority(ROOT, HEAD, wrapper.OLD_AUTHORITY_PATH, CONTROL)
                approval[key] = original

    def test_exact_admin_only_source_and_retained_api(self):
        approval = json.loads(subprocess.check_output([
            "git", "show", "510e678c4e2135871b5b68f8933a934600715385:" + wrapper.OLD_AUTHORITY_PATH,
        ], cwd=ROOT, text=True))
        self.assertEqual((approval["task_id"], approval["source_pr"], approval["source_sha"], approval["image_mode"], approval["platform"]),
                         ("NODEADM-20261112", 685, "d76f0442c5eeb122ffd946f8d265edc000e7d97b", "admin-only", "linux/amd64"))
        self.assertIs(approval["activation_authorized"], False)
        def git(*args):
            return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()
        self.assertEqual(git("rev-parse", approval["source_sha"] + "^{tree}"), "e0ef92bd08ce9d89f096c61fc8b85e377f672a0c")
        self.assertEqual(git("diff", "--name-only", "81c8147095d4b79bc2d47bf58938b01809db4b58", approval["source_sha"], "--", "apps/api", "apps/agency", "pnpm-lock.yaml", "openapi", "packages"), "")
        for text in ("No API or Agency Build or restart", "Ledger107/no Migration", "TTL300 Receipt", "separate Human Exact Runtime GO", "Production Authority/Artifacts/Stage unchanged"):
            self.assertIn(text, approval["authority"])


class IntegratedLineApprovalTest(unittest.TestCase):
    def test_exact_integrated_source_and_separate_activation_boundaries(self):
        approval = json.loads(subprocess.check_output(["git", "show", wrapper.LINE701_RECIPE_COMMIT + ":" + wrapper.OLD_AUTHORITY_PATH], cwd=ROOT, text=True))
        self.assertEqual((approval["task_id"], approval["source_pr"], approval["source_sha"], approval["image_mode"], approval["platform"]),
                         ("OLDTEST-LINE-D1-D7-20261117", 698, "510e678c4e2135871b5b68f8933a934600715385", "normal", "linux/amd64"))
        self.assertIs(approval["activation_authorized"], False)
        for boundary in ("separate Human Exact Source Merge GO", "separate Human Exact Migration GO",
                         "separate Human Exact Runtime GO", "PR695 remains on hold", "D6 writable persistent private storage",
                         "Security Gate", "New LINE send Worker and D4 automation OFF", "Production Authority/Artifacts/Stage unchanged"):
            self.assertIn(boundary, approval["authority"])
        source = approval["source_sha"]
        tree = subprocess.check_output(["git", "rev-parse", source + "^{tree}"], cwd=ROOT, text=True).strip()
        self.assertEqual(tree, "746ecea34b598f1080eb36b0ac9eca72eda73062")
        for fix in ("9235350523accdb2c3d41dca869d7d44f0863ba5", "4f9f9a60cdb3bbe754a1931c8db72615e66c85a9"):
            subprocess.run(["git", "merge-base", "--is-ancestor", fix, source], cwd=ROOT, check=True)

    def test_current_source_keeps_line_product_migrations_and_contracts(self):
        # Historical PR706 assertions remain bound to its exact approved Control.
        approval = json.loads(subprocess.check_output(["git", "show", "4e958f82606c61b961f8c2b04d5f2ba7c7cd8ef3:" + wrapper.OLD_AUTHORITY_PATH], cwd=ROOT, text=True))
        self.assertEqual(approval["source_sha"], wrapper.LINE706_SOURCE)
        self.assertEqual(approval["source_pr"], 706)
        self.assertEqual(approval["task_id"], "OLDTEST-LINE-D1-D7-20261117")
        self.assertEqual(approval["image_mode"], "normal")
        self.assertEqual(approval["platform"], "linux/amd64")
        self.assertIs(approval["activation_authorized"], False)
        self.assertEqual(subprocess.check_output(["git", "diff", "--name-only", wrapper.LINE698_SOURCE, wrapper.LINE701_SOURCE, "--", "apps/api", "openapi", "packages"], cwd=ROOT), b"")
        self.assertEqual(subprocess.check_output(["git", "rev-parse", wrapper.LINE701_SOURCE + "^{tree}"], cwd=ROOT, text=True).strip(), wrapper.LINE701_TREE)


class Security719SourceAuthorityTest(unittest.TestCase):
    SOURCE = "ffa2ee9cf3359c261653f17da7f41032af1b5e6a"
    REVIEWED = "ec55cb3307191572a3fef2b1516871012873c3ed"
    TREE = "c40f1e2e1e71743c3e48734c5490a5a539b08a90"

    def setUp(self):
        self.fixture = OldTestSourceAuthorityTest(); self.fixture.setUp()
        self.fixture.approval = json.loads(subprocess.check_output(
            ["git", "show", "40df44435628e972b4ff724916a12121a7a7abec:" + wrapper.OLD_AUTHORITY_PATH],
            cwd=ROOT, text=True,
        ))
        self.fixture.pull["merge_commit_sha"] = self.SOURCE
        self.fixture.pull["head"]["sha"] = self.REVIEWED
        self.fixture.comparison.update(merge_base_commit={"sha": self.SOURCE}, base_commit={"sha": self.SOURCE})

    def get(self, path):
        if "/git/commits/" in path:
            return {"sha": path.rsplit("/", 1)[1], "tree": {"sha": self.TREE}}
        return self.fixture.get(path.replace("/pulls/719", "/pulls/549"))

    def authorize(self):
        return wrapper.authorize_old_test_source("OT-20261123", "719", self.SOURCE, CONTROL, get=self.get)

    def test_exact_source_native_transport_and_unmodified_recipe(self):
        expected = self.authorize()
        with mock.patch.object(wrapper, "_github_get_response", side_effect=lambda path, **kw: io.BytesIO(json.dumps(self.get(path)).encode())):
            self.assertEqual(wrapper.authorize_old_test_source("OT-20261123", "719", self.SOURCE, CONTROL), expected)
        self.assertEqual(expected["source_tree"], self.TREE)
        self.assertEqual(expected["reviewed_sha"], self.REVIEWED)
        self.assertNotIn("build_recipe", expected)
        prepare = runpy.run_path(str(ROOT / "scripts/ops/old_test_source_authority.py"))["prepare_recipe"]
        with tempfile.TemporaryDirectory() as temp:
            payload = Path(temp); original = ROOT / "infra/docker/backend/Dockerfile"
            destination = payload / "infra/docker/backend/Dockerfile"; destination.parent.mkdir(parents=True)
            destination.write_bytes(original.read_bytes())
            with mock.patch("subprocess.check_output", return_value=self.SOURCE+"\n"):
                prepare(expected, payload, ROOT, payload/"approved")
            self.assertEqual((payload/"approved").read_bytes(), original.read_bytes())

    def test_wrong_identity_activation_and_failed_checks_rejected(self):
        for field, invalid in [("source_sha", CONTROL), ("source_pr", 717), ("platform", "linux/arm64"), ("activation_authorized", True)]:
            self.setUp(); self.fixture.approval[field] = invalid
            with self.subTest(field=field), self.assertRaises(wrapper.WrapperError): self.authorize()
        self.setUp(); self.fixture.pull["merged"] = False
        with self.assertRaises(wrapper.WrapperError): self.authorize()
        self.setUp(); self.fixture.check_conclusion = "failure"
        with self.assertRaises(wrapper.WrapperError): self.authorize()

    def test_no_migration_business_or_contract_delta_from_running717(self):
        def git(*args): return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()
        self.assertEqual(git("rev-parse", self.SOURCE+"^{tree}"), self.TREE)
        self.assertEqual(git("diff", "--name-only", Line717SourceAuthorityTest.SOURCE, self.SOURCE, "--", "apps/api/database", "apps/api/app", "apps/api/routes", "openapi", "packages"), "")
        inventory = git("ls-tree", "-r", "--name-only", self.SOURCE, "--", "apps/api/database/migrations-v2").splitlines()
        self.assertEqual(sum(name.endswith(".php") for name in inventory), 118)
        approval = self.fixture.approval
        self.assertEqual((approval["source_pr"], approval["source_sha"], approval["image_mode"], approval["platform"], approval["activation_authorized"]), (719, self.SOURCE, "normal", "linux/amd64", False))
        for value in (self.REVIEWED, self.TREE, "migrations=[]", "SIGINT", "no137", "NEW Production policy unchanged"):
            self.assertIn(value, approval["authority"])


class Paidy721SourceAuthorityTest(unittest.TestCase):
    SOURCE = "35a3d916659056e4a989b79e8cf9381ac784603c"
    REVIEWED = "04ff910d3cf38b43951721c7fdcd1f9c5a040019"
    TREE = "e0117f65f8f399af58f4124a39901422b97d0550"

    def test_exact_api_only_authority_keeps_running_schema_118(self):
        fixture = OldTestSourceAuthorityTest()
        fixture.setUp()
        fixture.approval = json.loads(subprocess.check_output([
            "git", "show", "20d54dfdbc76fe41331c392236c286cbb5c2d5c2:" + wrapper.OLD_AUTHORITY_PATH,
        ], cwd=ROOT, text=True))
        fixture.pull["merge_commit_sha"] = self.SOURCE
        fixture.pull["head"]["sha"] = self.REVIEWED
        fixture.comparison.update(merge_base_commit={"sha": self.SOURCE}, base_commit={"sha": self.SOURCE})

        def get(path):
            if "/git/commits/" in path:
                return {"sha": path.rsplit("/", 1)[1], "tree": {"sha": self.TREE}}
            return fixture.get(path.replace("/pulls/721", "/pulls/549"))

        approval = wrapper.authorize_old_test_source("OT-20261124", "721", self.SOURCE, CONTROL, get=get)
        self.assertEqual((approval["image_mode"], approval["source_tree"]), ("api-only", self.TREE))
        self.assertFalse(fixture.approval["activation_authorized"])
        def git(*args):
            return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()
        self.assertEqual(git("rev-parse", self.SOURCE+"^{tree}"), self.TREE)
        self.assertEqual(git("diff", "--name-only", Security719SourceAuthorityTest.SOURCE, self.SOURCE, "--",
                             "apps/api/database", "apps/admin", "apps/agency", "infra"), "")
        self.assertEqual(sum(p.endswith(".php") for p in git(
            "ls-tree", "-r", "--name-only", self.SOURCE, "--", "apps/api/database/migrations-v2"
        ).splitlines()), 118)


class LineCvScheduled724SourceAuthorityTest(unittest.TestCase):
    SOURCE = "3de56a1f145aab4b29641960cc1886c212750cee"
    REVIEWED = "8895fb49e6f8cbbc734dbd4003e6c781c53f734f"
    TREE = "21f07d708f5421f7baa573c73a38426c12a07725"
    MIGRATION = "apps/api/database/migrations-v2/2026_11_24_000119_create_v2_user_conversion_events.php"

    def test_exact_normal_authority_preserves_separate_runtime_approval(self):
        fixture = OldTestSourceAuthorityTest()
        fixture.setUp()
        fixture.approval = json.loads(subprocess.check_output([
            "git", "show", "403c6ade147a321c279ab4ab168a5ed78c97bf68:" + wrapper.OLD_AUTHORITY_PATH,
        ], cwd=ROOT, text=True))
        fixture.pull["merge_commit_sha"] = self.SOURCE
        fixture.pull["head"]["sha"] = self.REVIEWED
        fixture.comparison.update(merge_base_commit={"sha": self.SOURCE}, base_commit={"sha": self.SOURCE})
        def get(path):
            if "/git/commits/" in path:
                return {"sha": path.rsplit("/", 1)[1], "tree": {"sha": self.TREE}}
            return fixture.get(path.replace("/pulls/724", "/pulls/549"))
        authority = wrapper.authorize_old_test_source("OLDTEST-20261125", "724", self.SOURCE, CONTROL, get=get)
        self.assertEqual((authority["image_mode"], authority["source_tree"]), ("normal", self.TREE))
        self.assertFalse(fixture.approval["activation_authorized"])
        self.assertIn(self.REVIEWED, fixture.approval["authority"])
        def mismatched_review(path):
            result = get(path)
            if path.endswith("/git/commits/" + self.REVIEWED):
                return {"sha": self.REVIEWED, "tree": {"sha": "f" * 40}}
            return result
        with self.assertRaises(wrapper.WrapperError):
            wrapper.authorize_old_test_source("OLDTEST-20261125", "724", self.SOURCE, CONTROL, get=mismatched_review)
        for boundary in ("Separate Control Merge", "Ledger118 to119", "forward-only", "Basic authentication",
                         "GTM OFF", "Paidy TEST/periodic Worker OFF", "fresh receipts", "No NEW Production"):
            self.assertIn(boundary, fixture.approval["authority"])

    def test_only119_added_and_source_contract_identity_is_distinct(self):
        def git(*args):
            return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()
        self.assertEqual(git("rev-parse", self.SOURCE + "^{tree}"), self.TREE)
        # Squashed PR heads need not exist in a fresh main checkout. The live
        # Authority gate verifies their GitHub trees; exercise mismatch above.
        def inventory(ref):
            return {line.split("\t")[1]: line.split()[2] for line in git(
                "ls-tree", "-r", ref, "--", "apps/api/database/migrations-v2").splitlines()
                if line.endswith(".php")}
        before, after = inventory(Paidy721SourceAuthorityTest.SOURCE), inventory(self.SOURCE)
        self.assertEqual((len(before), len(after)), (118, 119))
        self.assertEqual(set(after) - set(before), {self.MIGRATION})
        self.assertEqual({p: after[p] for p in before}, before)
        contract = "457ca5edd918441368717e4974f588dcf0079bba"
        self.assertNotEqual(contract, self.SOURCE)
        git("merge-base", "--is-ancestor", contract, self.SOURCE)
        self.assertEqual(git("diff", contract, self.SOURCE, "--", "openapi", "packages"), "")


class Predis821SourceAuthorityTest(unittest.TestCase):
    TASK = "OLDTEST-20261226"
    SOURCE = "deeea7237e3c4a5668753297c9992d37d4af3970"
    REVIEWED = "c8324b38e7da848eb3abab248301c97542f1a6de"
    TREE = "299f605004aee0a10692d4239489be2448cab609"

    def setUp(self):
        self.fixture = OldTestSourceAuthorityTest()
        self.fixture.setUp()
        self.fixture.approval = json.loads((ROOT / wrapper.OLD_AUTHORITY_PATH).read_text())
        self.fixture.pull["merge_commit_sha"] = self.SOURCE
        self.fixture.pull["head"]["sha"] = self.REVIEWED
        self.fixture.comparison.update(merge_base_commit={"sha": self.SOURCE}, base_commit={"sha": self.SOURCE})
        self.reviewed_tree = self.TREE

    def get(self, path):
        if path.endswith("/pulls/821"):
            return self.fixture.pull
        if "/git/commits/" in path:
            sha = path.rsplit("/", 1)[1]
            tree = {self.SOURCE: self.TREE, self.REVIEWED: self.reviewed_tree}[sha]
            return {"sha": sha, "tree": {"sha": tree}}
        return self.fixture.get(path)

    def authorize(self):
        return wrapper.authorize_old_test_source(self.TASK, "821", self.SOURCE, CONTROL, get=self.get)

    def test_exact_normal_test_images_without_activation(self):
        authority = self.authorize()
        self.assertEqual(authority["reviewed_sha"], self.REVIEWED)
        self.assertEqual(authority["source_tree"], self.TREE)
        self.assertEqual(authority["image_mode"], "normal")
        self.assertNotIn("build_recipe", authority)
        tree = subprocess.check_output(["git", "rev-parse", self.SOURCE + "^{tree}"], cwd=ROOT, text=True)
        self.assertEqual(tree.strip(), self.TREE)
        approval = self.fixture.approval
        self.assertIs(type(approval["source_pr"]), int)
        self.assertIs(approval["activation_authorized"], False)
        for value in (self.REVIEWED, self.TREE, "API+Admin", "Agency excluded", "No runtime activation"):
            self.assertIn(value, approval["authority"])

    def test_rejects_different_approval_or_reviewed_tree(self):
        for key, value in (("task_id", "OLDTEST-20261125"), ("source_pr", 724),
                           ("source_sha", self.REVIEWED), ("activation_authorized", True)):
            with self.subTest(key=key), mock.patch.dict(self.fixture.approval, {key: value}):
                with self.assertRaisesRegex(wrapper.WrapperError, "old_test_approval_mismatch"):
                    self.authorize()
        self.reviewed_tree = "f" * 40
        with self.assertRaisesRegex(wrapper.WrapperError, "old_test_reviewed_tree_mismatch"):
            self.authorize()
