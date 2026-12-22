import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts/ci/policy_gate.py"
FIXTURES = Path(__file__).parent / "fixtures"
SPEC = importlib.util.spec_from_file_location("policy_gate", SCRIPT)
policy_gate = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(policy_gate)


def fixture(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class PolicyGateTest(unittest.TestCase):
    def test_line_os_recipe_task_id_is_exact(self):
        data = fixture("positive.json")
        task = "OLDTEST-LINE-OS-20261117"
        policy_gate.validate_pr_body(data["pr_body"].replace("GOV-008", task), task,
                                    data["changed_paths"], data["base_sha"])
        for invalid in (task + "A", task + "0", "OLDTEST-LINE-OS-20261118"):
            with self.subTest(task_id=invalid), self.assertRaises(policy_gate.PolicyFailure):
                policy_gate.validate_pr_body(data["pr_body"].replace("GOV-008", invalid), invalid,
                                            data["changed_paths"], data["base_sha"])

    def test_integrated_old_test_task_id_is_exact(self):
        data = fixture("positive.json")
        task = "OLDTEST-LINE-D1-D7-20261117"
        policy_gate.validate_pr_body(data["pr_body"].replace("GOV-008", task), task,
                                    data["changed_paths"], data["base_sha"])
        for invalid in (task + "A", task + "0", "OLDTEST-LINE-D1-D8-20261117"):
            with self.subTest(task_id=invalid), self.assertRaises(policy_gate.PolicyFailure):
                policy_gate.validate_pr_body(data["pr_body"].replace("GOV-008", invalid), invalid,
                                            data["changed_paths"], data["base_sha"])

    def test_line_delivery_d6_migration_inventory_is_exact(self):
        relative = "apps/api/database/migrations-v2/2026_11_17_000115_add_v2_line_chat_and_templates.php"
        self.assertIn(relative, policy_gate.V2_IDENTITY_REQUIRED_FILES)
        for change in ("missing", "duplicate_number", "unregistered_number"):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                paths = self.copy_v2_identity_boundary(root)
                policy_gate.validate_v2_identity_boundary(root, paths)
                migration = root / relative
                if change == "missing":
                    migration.unlink()
                else:
                    number = "000115" if change == "duplicate_number" else "000116"
                    shutil.copy2(migration, migration.with_name(f"2026_11_17_{number}_unregistered.php"))
                with self.assertRaisesRegex(policy_gate.PolicyFailure, "migration set is not exact"):
                    policy_gate.validate_v2_identity_boundary(root, paths)

    def test_line_csp_task_id_is_exact(self):
        self.assertIsNotNone(policy_gate.TASK_ID.fullmatch("LINE-CSP-20261117"))
        for task in ("LINE-CSP-20261117-X", "LINE-CSP-20261118", "X-LINE-CSP-20261117"):
            self.assertIsNone(policy_gate.TASK_ID.fullmatch(task))

    def test_line_admin_ux_inventory_is_exact_and_unknown_paths_remain_denied(self):
        paths = policy_gate.tracked_paths(ROOT)
        expected = {
            "apps/admin/e2e/admin-line-ux.spec.ts",
            "apps/admin/playwright.line-ux.config.ts",
            "apps/admin/playwright.line-csp.config.ts",
            "apps/admin/src/app/line-chat/[conversationId]/page.tsx",
            "apps/admin/src/components/line/line-admin-page.tsx",
            "apps/admin/src/components/line/line-admin.module.css",
            "apps/admin/src/components/line/line-chat-reply-provider.tsx",
            "apps/admin/test/line-chat-csp.test.ts",
        }
        self.assertEqual(expected, policy_gate.LINE_ADMIN_UX_FILES)
        self._validate_admin_with_published_release(paths)
        for unknown in ("apps/admin/src/app/line-chat/unsafe/page.tsx", "apps/admin/src/components/line/unregistered.tsx"):
            with self.subTest(path=unknown), self.assertRaises(policy_gate.PolicyFailure):
                self._validate_admin_with_published_release(paths + [unknown])
        for missing in expected:
            with self.subTest(path=missing), self.assertRaises(policy_gate.PolicyFailure):
                self._validate_admin_with_published_release([p for p in paths if p != missing])

    def test_line_delivery_d6_admin_paths_are_exact(self):
        paths = policy_gate.tracked_paths(ROOT)
        expected = {
            "apps/admin/src/app/line-chat/page.tsx",
            "apps/admin/src/app/line-templates/page.tsx",
            "apps/admin/src/components/line/line-chat-workspace.tsx",
            "apps/admin/src/components/line/line-template-picker.tsx",
            "apps/admin/src/components/line/line-template-workspace.tsx",
            "apps/admin/test/line-chat-workspace.test.tsx",
        }
        self.assertTrue(expected <= policy_gate.ADMIN_SKELETON_FILES)
        self._validate_admin_with_published_release(paths)
        with self.assertRaises(policy_gate.PolicyFailure):
            self._validate_admin_with_published_release(paths + ["apps/admin/src/app/line-chat/unsafe.tsx"])
        with self.assertRaises(policy_gate.PolicyFailure):
            self._validate_admin_with_published_release([p for p in paths if p != "apps/admin/src/app/line-chat/page.tsx"])

    def test_line_delivery_d7_task_id_is_exact(self):
        data = fixture("positive.json")
        task = "LINE-DELIVERY-20261109-D7"
        policy_gate.validate_pr_body(data["pr_body"].replace("GOV-008", task), task,
                                    data["changed_paths"], data["base_sha"])
        for invalid in (task + "A", task + "0", "LINE-DELIVERY-20261109-D8"):
            with self.subTest(task_id=invalid), self.assertRaises(policy_gate.PolicyFailure):
                policy_gate.validate_pr_body(data["pr_body"].replace("GOV-008", invalid), invalid,
                                            data["changed_paths"], data["base_sha"])

    def test_line_delivery_d6_task_id_is_exact(self):
        data = fixture("positive.json")
        task = "LINE-DELIVERY-20261109-D6"
        policy_gate.validate_pr_body(data["pr_body"].replace("GOV-008", task), task,
                                    data["changed_paths"], data["base_sha"])
        for invalid in (task + "A", task + "0", "LINE-DELIVERY-20261109-D8"):
            with self.subTest(task_id=invalid), self.assertRaises(policy_gate.PolicyFailure):
                policy_gate.validate_pr_body(data["pr_body"].replace("GOV-008", invalid), invalid,
                                            data["changed_paths"], data["base_sha"])

    def test_line_delivery_d5_task_id_is_exact(self):
        data = fixture("positive.json")
        task = "LINE-DELIVERY-20261109-D5"
        policy_gate.validate_pr_body(data["pr_body"].replace("GOV-008", task), task,
                                    data["changed_paths"], data["base_sha"])
        for invalid in (task + "A", task + "0", "LINE-DELIVERY-20261109-D8"):
            with self.subTest(task_id=invalid), self.assertRaises(policy_gate.PolicyFailure):
                policy_gate.validate_pr_body(data["pr_body"].replace("GOV-008", invalid), invalid,
                                            data["changed_paths"], data["base_sha"])

    def test_line_delivery_d4_task_id_is_exact(self):
        data = fixture("positive.json")
        task = "LINE-DELIVERY-20261109-D4"
        policy_gate.validate_pr_body(data["pr_body"].replace("GOV-008", task), task,
                                    data["changed_paths"], data["base_sha"])
        for invalid in (task + "A", task + "0", "LINE-DELIVERY-20261109-D8"):
            with self.subTest(task_id=invalid), self.assertRaises(policy_gate.PolicyFailure):
                policy_gate.validate_pr_body(data["pr_body"].replace("GOV-008", invalid), invalid,
                                            data["changed_paths"], data["base_sha"])

    def test_pr692_authority_task_id_is_exact(self):
        data = fixture("positive.json")
        task = "NEWPROD-PR692-AUTHORITY"
        policy_gate.validate_pr_body(data["pr_body"].replace("GOV-008", task), task,
                                    data["changed_paths"], data["base_sha"])
        for invalid in (task + "A", "NEWPROD-PR693-AUTHORITY", "NEWPROD-*-AUTHORITY"):
            with self.subTest(task_id=invalid), self.assertRaises(policy_gate.PolicyFailure):
                policy_gate.validate_pr_body(data["pr_body"].replace("GOV-008", invalid), invalid,
                                            data["changed_paths"], data["base_sha"])


    def test_line_delivery_d3_task_id_is_exact(self):
        data = fixture("positive.json")
        task = "LINE-DELIVERY-20261109-D3"
        policy_gate.validate_pr_body(data["pr_body"].replace("GOV-008", task), task,
                                    data["changed_paths"], data["base_sha"])
        for invalid in (task + "A", task + "0", "LINE-DELIVERY-20261109-D8"):
            with self.subTest(task_id=invalid), self.assertRaises(policy_gate.PolicyFailure):
                policy_gate.validate_pr_body(data["pr_body"].replace("GOV-008", invalid), invalid,
                                            data["changed_paths"], data["base_sha"])

    def test_line_delivery_d1_task_id_is_exact(self):
        data = fixture("positive.json")
        task = "LINE-DELIVERY-20261109-D1"
        policy_gate.validate_pr_body(data["pr_body"].replace("GOV-008", task), task,
                                    data["changed_paths"], data["base_sha"])
        for invalid in (task + "A", "LINE-DELIVERY-20261109-D8", "LINE-DELIVERY-*"):
            with self.subTest(task_id=invalid), self.assertRaises(policy_gate.PolicyFailure):
                policy_gate.validate_pr_body(data["pr_body"].replace("GOV-008", invalid), invalid,
                                            data["changed_paths"], data["base_sha"])

    def test_line_delivery_d2_task_id_is_exact(self):
        data = fixture("positive.json")
        task = "LINE-DELIVERY-20261109-D2"
        policy_gate.validate_pr_body(data["pr_body"].replace("GOV-008", task), task,
                                    data["changed_paths"], data["base_sha"])
        for invalid in (task + "A", task + "0", "LINE-DELIVERY-20261109-D8"):
            with self.subTest(task_id=invalid), self.assertRaises(policy_gate.PolicyFailure):
                policy_gate.validate_pr_body(data["pr_body"].replace("GOV-008", invalid), invalid,
                                            data["changed_paths"], data["base_sha"])

    def _validate_admin_with_published_release(self, paths):
        # Admin inventory tests need published authority, independently of the
        # LINE preparation HOLD. Keep the real validators and every assertion.
        load_json = policy_gate.load_json

        def published_json(repository, relative):
            value = load_json(repository, relative)
            if repository == ROOT and relative == 'manifests/storefront-contract-releases.json':
                value['candidate'] = None
            return value

        with mock.patch.object(policy_gate, 'load_json', side_effect=published_json):
            policy_gate.validate_admin_skeleton(ROOT, paths)

    def test_line_callback_redirect_task_id_is_exact(self):
        data = fixture("positive.json")
        task = "LINE-CALLBACK-REDIRECT-20261113"
        policy_gate.validate_pr_body(data["pr_body"].replace("GOV-008", task), task,
                                    data["changed_paths"], data["base_sha"])
        for invalid in (task + "A", "LINE-CALLBACK-REDIRECT-20261114", "LINE-CALLBACK-REDIRECT-*"):
            with self.subTest(task_id=invalid), self.assertRaises(policy_gate.PolicyFailure):
                policy_gate.validate_pr_body(data["pr_body"].replace("GOV-008", invalid), invalid,
                                            data["changed_paths"], data["base_sha"])

    def test_line_link_friend_task_id_is_exact(self):
        data = fixture("positive.json")
        task = "LINE-LINK-FRIEND-20261105"
        policy_gate.validate_pr_body(data["pr_body"].replace("GOV-008", task), task,
                                    data["changed_paths"], data["base_sha"])
        for invalid in (task + "A", "LINE-LINK-FRIEND-20261106", "LINE-LINK-FRIEND-*"):
            with self.subTest(task_id=invalid), self.assertRaises(policy_gate.PolicyFailure):
                policy_gate.validate_pr_body(data["pr_body"].replace("GOV-008", invalid), invalid,
                                            data["changed_paths"], data["base_sha"])

    def test_b2_postal_human_task_id_is_accepted_exactly(self):
        data = fixture("positive.json")
        task = 'SHIP-B2POSTAL-20261101'
        policy_gate.validate_pr_body(data['pr_body'].replace('GOV-008', task), task,
                                    data['changed_paths'], data['base_sha'])
        for invalid in ('SHIP-B2POSTAL-20261102', task + '-extra', task.lower()):
            with self.subTest(task_id=invalid):
                self.assertIsNone(policy_gate.TASK_ID.fullmatch(invalid))
                with self.assertRaisesRegex(policy_gate.PolicyFailure, 'Task ID'):
                    policy_gate.validate_pr_body(data['pr_body'].replace('GOV-008', invalid), invalid,
                                                data['changed_paths'], data['base_sha'])

    def test_account_closure_human_task_id_exception_is_exact(self):
        self.assertIsNotNone(policy_gate.TASK_ID.fullmatch('ACCOUNT-CLOSURE-20261028'))
        for value in ('ACCOUNT-CLOSURE-20261029', 'ACCOUNT-CLOSURE-20261028-extra', 'account-closure-20261028'):
            self.assertIsNone(policy_gate.TASK_ID.fullmatch(value))

    def test_shipping_minimum_admin_inventory_is_exact(self):
        expected = {
            "apps/admin/e2e/admin-shipping-minimum-points.spec.ts",
            "apps/admin/src/app/settings/shipping-minimum-points/page.tsx",
            "apps/admin/src/components/settings/shipping-minimum-point-settings.tsx",
            "apps/admin/test/shipping-minimum-point-settings.test.tsx",
        }
        self.assertEqual(expected, policy_gate.SHIPPINGMIN_ADMIN_FILES)
        paths = set(policy_gate.tracked_paths(ROOT))
        self._validate_admin_with_published_release(paths)
        for relative in expected:
            with self.subTest(missing=relative), self.assertRaises(policy_gate.PolicyFailure):
                self._validate_admin_with_published_release(paths - {relative})
        with self.assertRaises(policy_gate.PolicyFailure):
            self._validate_admin_with_published_release(paths | {"apps/admin/src/components/settings/shipping-unreviewed.tsx"})

    def test_gacha_g1_admin_inventory_is_exact(self):
        expected = {"apps/admin/src/components/catalog/purchase-condition.tsx",
                    "apps/admin/test/gacha-purchase-condition.test.tsx"}
        self.assertEqual(expected, policy_gate.GACHA_G1_ADMIN_FILES)
        paths = set(policy_gate.tracked_paths(ROOT))
        self._validate_admin_with_published_release(paths)
        for relative in expected:
            with self.subTest(missing=relative), self.assertRaises(policy_gate.PolicyFailure):
                self._validate_admin_with_published_release(paths - {relative})
        with self.assertRaises(policy_gate.PolicyFailure):
            self._validate_admin_with_published_release(paths | {"apps/admin/test/gacha-unreviewed.test.tsx"})

    def test_gacha_g1_task_id_is_exact(self):
        data = fixture("positive.json")
        task_id = "GACHA-ELIGIBILITY-G1-20261022"
        policy_gate.validate_pr_body(data["pr_body"].replace("GOV-008", task_id), task_id,
                                    data["changed_paths"], data["base_sha"])
        policy_gate.validate_pr_body(data["pr_body"].replace("GOV-008", "GACHA-ELIGIBILITY-G2-20261022"),
                                    "GACHA-ELIGIBILITY-G2-20261022", data["changed_paths"], data["base_sha"])
        for invalid in (task_id + "A", "GACHA-ELIGIBILITY-G3-20261022", "GACHA-ELIGIBILITY-G2-20261022A", "GACHA-ELIGIBILITY-*"):
            with self.subTest(invalid=invalid), self.assertRaises(policy_gate.PolicyFailure):
                policy_gate.validate_pr_body(data["pr_body"].replace("GOV-008", invalid), invalid,
                                            data["changed_paths"], data["base_sha"])

    def test_member_rank_m8_task_id_is_exact(self):
        data = fixture("positive.json")
        task_id = "MEMBERRANK-M8-20261020"
        policy_gate.validate_pr_body(
            data["pr_body"].replace("GOV-008", task_id), task_id,
            data["changed_paths"], data["base_sha"],
        )
        for invalid in (task_id + "A", "MEMBERRANK-M8-20261021", "MEMBERRANK-M8-*"):
            with self.subTest(invalid=invalid), self.assertRaises(policy_gate.PolicyFailure):
                policy_gate.validate_pr_body(
                    data["pr_body"].replace("GOV-008", invalid), invalid,
                    data["changed_paths"], data["base_sha"],
                )

    def test_shipping_asset_cdn_task_id_is_exact(self):
        data = fixture("positive.json")
        task_id = "SHIPPING-ASSET-CDN-20261105"
        policy_gate.validate_pr_body(data["pr_body"].replace("GOV-008", task_id), task_id,
                                     data["changed_paths"], data["base_sha"])
        for invalid in (task_id + "A", "SHIPPING-ASSET-CDN-20261106", "SHIPPING-ASSET-CDN-*"):
            with self.subTest(invalid=invalid), self.assertRaises(policy_gate.PolicyFailure):
                policy_gate.validate_pr_body(data["pr_body"].replace("GOV-008", invalid), invalid,
                                             data["changed_paths"], data["base_sha"])

    def test_oldtest_pr666_cdn_task_id_is_exact(self):
        data = fixture("positive.json")
        task_id = "OLDTEST-PR666-20261105"
        policy_gate.validate_pr_body(data["pr_body"].replace("GOV-008", task_id), task_id,
                                     data["changed_paths"], data["base_sha"])
        for invalid in (task_id + "A", "OLDTEST-PR666-20261106", "OLDTEST-PR666-*"):
            with self.subTest(invalid=invalid), self.assertRaises(policy_gate.PolicyFailure):
                policy_gate.validate_pr_body(data["pr_body"].replace("GOV-008", invalid), invalid,
                                             data["changed_paths"], data["base_sha"])

    def test_banner_model_task_id_is_exact(self):
        self._validate_admin_with_published_release(policy_gate.tracked_paths(ROOT))
        self.assertIn("apps/admin/e2e/admin-shipping-model.spec.ts", policy_gate.ADMIN_SKELETON_FILES)
        data = fixture("positive.json")
        task_id = "BANNER-MODEL-20261104"
        policy_gate.validate_pr_body(data["pr_body"].replace("GOV-008", task_id), task_id,
                                     data["changed_paths"], data["base_sha"])
        for invalid in (task_id + "A", "BANNER-MODEL-20261105", "BANNER-MODEL-*"):
            with self.subTest(invalid=invalid), self.assertRaises(policy_gate.PolicyFailure):
                policy_gate.validate_pr_body(data["pr_body"].replace("GOV-008", invalid), invalid,
                                             data["changed_paths"], data["base_sha"])

    def test_exchange_only_migration_inventory_remains_exact(self):
        relative = "apps/api/database/migrations-v2/2026_11_04_000105_add_v2_exchange_only_prizes.php"
        self.assertIn(relative, policy_gate.V2_IDENTITY_REQUIRED_FILES)
        for change in ("missing", "duplicate_number", "unregistered_number"):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                paths = self.copy_v2_identity_boundary(root)
                policy_gate.validate_v2_identity_boundary(root, paths)
                migration = root / relative
                if change == "missing":
                    migration.unlink()
                else:
                    number = "000105" if change == "duplicate_number" else "000106"
                    shutil.copy2(migration, migration.with_name(f"2026_11_04_{number}_unregistered.php"))
                with self.assertRaisesRegex(policy_gate.PolicyFailure, "migration set is not exact"):
                    policy_gate.validate_v2_identity_boundary(root, paths)

    def test_shipping_minimum_migration_inventory_remains_exact(self):
        relative = "apps/api/database/migrations-v2/2026_10_23_000098_add_v2_shipping_minimum_points.php"
        self.assertIn(relative, policy_gate.V2_IDENTITY_REQUIRED_FILES)
        for change in ("missing", "duplicate_number", "unregistered_number"):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                paths = self.copy_v2_identity_boundary(root)
                policy_gate.validate_v2_identity_boundary(root, paths)
                migration = root / relative
                if change == "missing":
                    migration.unlink()
                else:
                    number = "000098" if change == "duplicate_number" else "000099"
                    shutil.copy2(migration, migration.with_name(f"2026_10_23_{number}_unregistered.php"))
                with self.assertRaisesRegex(policy_gate.PolicyFailure, "migration set is not exact"):
                    policy_gate.validate_v2_identity_boundary(root, paths)

    def test_member_rank_m8_migration_inventory_remains_exact(self):
        relative = "apps/api/database/migrations-v2/2026_10_20_000094_add_v2_member_rank_payment_adjustments.php"
        self.assertIn(relative, policy_gate.V2_IDENTITY_REQUIRED_FILES)
        for change in ("missing", "duplicate_number", "unregistered_number"):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                paths = self.copy_v2_identity_boundary(root)
                policy_gate.validate_v2_identity_boundary(root, paths)
                migration = root / relative
                if change == "missing":
                    migration.unlink()
                else:
                    number = "000094" if change == "duplicate_number" else "000095"
                    shutil.copy2(migration, migration.with_name(f"2026_10_20_{number}_unregistered.php"))
                with self.assertRaisesRegex(policy_gate.PolicyFailure, "migration set is not exact"):
                    policy_gate.validate_v2_identity_boundary(root, paths)

    def test_member_rank_m8_test_inventory_is_exact_and_fail_closed(self):
        expected = {
            "apps/admin/e2e/member-rank-payment-adjustment.spec.ts",
            "apps/admin/test/member-rank-summary.test.tsx",
        }
        self.assertEqual(expected, policy_gate.MEMBER_RANK_M8_ADMIN_FILES)
        paths = set(policy_gate.tracked_paths(ROOT))
        self._validate_admin_with_published_release(paths)
        for relative in expected:
            with self.subTest(missing=relative), self.assertRaises(policy_gate.PolicyFailure):
                self._validate_admin_with_published_release(paths - {relative})
        for relative in ["apps/admin/e2e/member-rank-unreviewed.spec.ts", "apps/admin/test/member-rank-*.tsx"]:
            with self.subTest(unexpected=relative), self.assertRaises(policy_gate.PolicyFailure):
                self._validate_admin_with_published_release(paths | {relative})

    def test_member_rank_m9_admin_paths_are_exact_and_fail_closed(self):
        expected = {
            "apps/admin/e2e/admin-payment-adjustment-real.spec.ts",
            "apps/admin/e2e/admin-payment-adjustment.spec.ts",
            "apps/admin/src/app/payments/[paymentId]/page.tsx",
            "apps/admin/src/components/payments/admin-payment-detail.tsx",
            "apps/admin/test/admin-payment-client.test.ts",
            "apps/admin/test/admin-payment-detail.test.tsx",
            "apps/admin/test/payment-adjustment-fixture.ts",
        }
        self.assertEqual(expected, policy_gate.MEMBER_RANK_M9_ADMIN_FILES)
        paths = set(policy_gate.tracked_paths(ROOT))
        self._validate_admin_with_published_release(paths)
        for relative in expected:
            with self.subTest(missing=relative), self.assertRaises(policy_gate.PolicyFailure):
                self._validate_admin_with_published_release(paths - {relative})
        with self.assertRaises(policy_gate.PolicyFailure):
            self._validate_admin_with_published_release(paths | {"apps/admin/src/components/payments/unreviewed.tsx"})

    def test_member_rank_m7_admin_paths_are_exact_and_fail_closed(self):
        expected = {
            "apps/admin/e2e/admin-member-rank-management.spec.ts",
            "apps/admin/src/app/users/member-ranks/page.tsx",
            "apps/admin/src/components/member-ranks/member-rank-detail.tsx",
            "apps/admin/src/components/member-ranks/member-rank-discrepancies.tsx",
            "apps/admin/src/components/member-ranks/member-rank-history.tsx",
            "apps/admin/src/components/member-ranks/member-rank-labels.ts",
            "apps/admin/src/components/member-ranks/member-rank-summary.tsx",
            "apps/admin/src/components/member-ranks/member-rank-transfer.tsx",
            "apps/admin/src/components/member-ranks/member-ranks.module.css",
            "apps/admin/test/member-rank-management.test.tsx",
            "apps/admin/test/member-rank-discrepancies.test.tsx",
        }
        self.assertEqual(expected, policy_gate.MEMBER_RANK_M7_ADMIN_FILES)
        paths = set(policy_gate.tracked_paths(ROOT))
        self._validate_admin_with_published_release(paths)
        for relative in expected:
            with self.subTest(missing=relative), self.assertRaises(policy_gate.PolicyFailure):
                self._validate_admin_with_published_release(paths - {relative})
        with self.assertRaises(policy_gate.PolicyFailure):
            self._validate_admin_with_published_release(paths | {"apps/admin/src/components/member-ranks/unreviewed.tsx"})

    def test_member_rank_admin_paths_are_exact_and_unknown_paths_fail_closed(self):
        expected = {
            "apps/admin/e2e/admin-member-rank-settings.spec.ts",
            "apps/admin/src/app/settings/member-ranks/page.tsx",
            "apps/admin/src/components/settings/member-rank-settings.module.css",
            "apps/admin/src/components/settings/member-rank-settings.tsx",
            "apps/admin/test/member-rank-fixture.ts",
            "apps/admin/test/member-rank-settings.test.tsx",
        }
        self.assertEqual(expected, policy_gate.MEMBER_RANK_M1_ADMIN_FILES)
        paths = set(policy_gate.tracked_paths(ROOT))
        self._validate_admin_with_published_release(paths)
        for relative in expected:
            with self.subTest(missing=relative), self.assertRaises(policy_gate.PolicyFailure):
                self._validate_admin_with_published_release(paths - {relative})
        with self.assertRaises(policy_gate.PolicyFailure):
            self._validate_admin_with_published_release(paths | {"apps/admin/src/components/settings/member-rank-unreviewed.tsx"})

    def test_pre_registration_admin_paths_are_exact_and_unknown_paths_fail_closed(self):
        expected = {
            "apps/admin/e2e/admin-pre-registration.spec.ts",
            "apps/admin/src/app/settings/pre-registration/page.tsx",
            "apps/admin/src/components/settings/pre-registration-settings.tsx",
            "apps/admin/src/components/users/admin-user-pre-registration.tsx",
            "apps/admin/test/pre-registration-settings.test.tsx",
        }
        self.assertEqual(expected, policy_gate.PREREG_V14_ADMIN_FILES)
        paths = set(policy_gate.tracked_paths(ROOT))
        self._validate_admin_with_published_release(paths)
        for relative in expected:
            with self.subTest(missing=relative), self.assertRaises(policy_gate.PolicyFailure):
                self._validate_admin_with_published_release(paths - {relative})
        with self.assertRaises(policy_gate.PolicyFailure):
            self._validate_admin_with_published_release(paths | {"apps/admin/src/components/settings/unreviewed-pre-registration.tsx"})

    def test_inventory_admin_registration_is_exact_and_unknown_paths_fail_closed(self):
        expected = {
            "apps/admin/e2e/card-inventory.spec.ts",
            "apps/admin/src/app/inventory/cards/page.tsx",
            "apps/admin/src/components/inventory/card-inventory-workspace.tsx",
            "apps/admin/src/components/inventory/card-inventory.module.css",
            "apps/admin/test/card-inventory.test.tsx",
        }
        self.assertEqual(policy_gate.INVENTORY_20261014_ADMIN_FILES, expected)
        paths = set(policy_gate.tracked_paths(ROOT))
        self._validate_admin_with_published_release(paths)
        for relative in ("apps/admin/src/app/inventory/export/page.tsx", "apps/admin/src/components/inventory/*"):
            with self.subTest(path=relative):
                with self.assertRaisesRegex(policy_gate.PolicyFailure, "unapproved application files"):
                    self._validate_admin_with_published_release(paths | {relative})
        for relative in expected:
            with self.subTest(missing=relative):
                with self.assertRaisesRegex(policy_gate.PolicyFailure, "files missing"):
                    self._validate_admin_with_published_release(paths - {relative})

    def test_s3_phase1_admin_registration_is_exact_and_unknown_paths_fail_closed(self):
        expected = {
            "apps/admin/src/components/catalog/asset-delivery-provider.tsx",
            "apps/admin/src/lib/asset-delivery.ts",
            "apps/admin/test/asset-delivery.test.tsx",
        }
        self.assertEqual(policy_gate.S3_PHASE1_ADMIN_FILES, expected)
        paths = set(policy_gate.tracked_paths(ROOT))
        self._validate_admin_with_published_release(paths)
        for relative in ("apps/admin/src/lib/asset-delivery-other.ts", "apps/admin/src/lib/**"):
            with self.subTest(path=relative):
                with self.assertRaisesRegex(policy_gate.PolicyFailure, "unapproved application files"):
                    self._validate_admin_with_published_release(paths | {relative})
        for relative in expected:
            with self.subTest(missing=relative):
                with self.assertRaisesRegex(policy_gate.PolicyFailure, "files missing"):
                    self._validate_admin_with_published_release(paths - {relative})

    def test_s3_phase1_task_id_is_accepted_exactly(self):
        task_id = "S3-OLD-PLATFORM-ADMIN-PHASE1-20261009"
        data = fixture("positive.json")
        policy_gate.validate_pr_body(
            data["pr_body"].replace("GOV-008", task_id), f"[{task_id}] Asset delivery",
            data["changed_paths"], data["base_sha"],
        )
        for invalid in (task_id + "A", "S3-OLD-PLATFORM-ADMIN-PHASE1-20261010", "S3-OLD-PLATFORM-ADMIN-*"):
            self.assertIsNone(policy_gate.TASK_ID.fullmatch(invalid))

    def test_contract46_preparation_task_id_is_accepted_exactly(self):
        data = fixture("positive.json")
        task_id = "CONTRACT46-20261024"
        policy_gate.validate_pr_body(
            data["pr_body"].replace("GOV-008", task_id),
            f"[{task_id}] Prepare Contract publication authority",
            data["changed_paths"], data["base_sha"],
        )
        for invalid in ("CONTRACT46-20261025", task_id + "A", "CONTRACT46-*", "CONTRACT47-20261024"):
            with self.subTest(task_id=invalid):
                self.assertIsNone(policy_gate.TASK_ID.fullmatch(invalid))
                with self.assertRaisesRegex(policy_gate.PolicyFailure, "Task ID"):
                    policy_gate.validate_pr_body(
                        data["pr_body"].replace("GOV-008", invalid),
                        f"[{invalid}] Prepare Contract publication authority",
                        data["changed_paths"], data["base_sha"],
                    )

    def test_oldtest_alpha46_task_id_is_accepted_exactly(self):
        data = fixture("positive.json")
        task_id = "OLDTEST-ALPHA46-20261025"
        policy_gate.validate_pr_body(
            data["pr_body"].replace("GOV-008", task_id), f"[{task_id}] OLD Source Authority",
            data["changed_paths"], data["base_sha"],
        )
        for invalid in (task_id + "A", "OLDTEST-ALPHA46-20261026", "OLDTEST-ALPHA47-20261025", "OLDTEST-ALPHA46-*"):
            with self.subTest(task_id=invalid):
                self.assertIsNone(policy_gate.TASK_ID.fullmatch(invalid))
                with self.assertRaisesRegex(policy_gate.PolicyFailure, "Task ID"):
                    policy_gate.validate_pr_body(
                        data["pr_body"].replace("GOV-008", invalid), f"[{invalid}] OLD Source Authority",
                        data["changed_paths"], data["base_sha"],
                    )

    def test_login_gacha_ui_task_id_is_accepted_exactly(self):
        data = fixture("positive.json")
        policy_gate.validate_pr_body(
            data["pr_body"].replace("GOV-008", "LOGIN-GACHA-UI-20261002"),
            "[LOGIN-GACHA-UI-20261002] Admin layout and thumbnail",
            data["changed_paths"],
            data["base_sha"],
        )
        for task_id in ("LOGIN-GACHA-UI-20261003", "LOGIN-GACHA-UI-*", "LOGIN-GACHA-UI-20261002A", "LOGIN-GACHA-UI-20261002-EXTRA"):
            with self.subTest(task_id=task_id):
                self.assertIsNone(policy_gate.TASK_ID.fullmatch(task_id))
                with self.assertRaisesRegex(policy_gate.PolicyFailure, "Task ID"):
                    policy_gate.validate_pr_body(
                        data["pr_body"].replace("GOV-008", task_id),
                        f"[{task_id}] Admin layout",
                        data["changed_paths"], data["base_sha"],
                    )

    def test_member_rank_m5_task_id_is_accepted_exactly(self):
        data = fixture("positive.json")
        task_id = "MEMBERRANK-M5-20261018"
        policy_gate.validate_pr_body(
            data["pr_body"].replace("GOV-008", task_id), f"[{task_id}] Member rank Gacha",
            data["changed_paths"], data["base_sha"],
        )
        for invalid in (task_id + "A", "MEMBERRANK-M5-20261019", "MEMBERRANK-M5-*"):
            with self.subTest(task_id=invalid), self.assertRaisesRegex(policy_gate.PolicyFailure, "Task ID"):
                policy_gate.validate_pr_body(
                    data["pr_body"].replace("GOV-008", invalid), f"[{invalid}] Member rank Gacha",
                    data["changed_paths"], data["base_sha"],
                )

    def test_member_rank_m6_task_id_is_accepted_exactly(self):
        data = fixture("positive.json")
        task_id = "MEMBERRANK-M6-20261020"
        policy_gate.validate_pr_body(
            data["pr_body"].replace("GOV-008", task_id), f"[{task_id}] Member rank Public API",
            data["changed_paths"], data["base_sha"],
        )
        for invalid in (task_id + "A", "MEMBERRANK-M6-20261021", "MEMBERRANK-M6-*"):
            with self.subTest(task_id=invalid), self.assertRaisesRegex(policy_gate.PolicyFailure, "Task ID"):
                policy_gate.validate_pr_body(
                    data["pr_body"].replace("GOV-008", invalid), f"[{invalid}] Member rank Public API",
                    data["changed_paths"], data["base_sha"],
                )

    def test_member_rank_m9_task_id_is_accepted_exactly(self):
        data = fixture("positive.json")
        task_id = "MEMBERRANK-M9-20261020"
        policy_gate.validate_pr_body(
            data["pr_body"].replace("GOV-008", task_id), f"[{task_id}] Admin payment adjustments",
            data["changed_paths"], data["base_sha"],
        )
        for invalid in (task_id + "A", "MEMBERRANK-M9-20261021", "MEMBERRANK-M9-*"):
            with self.subTest(task_id=invalid), self.assertRaisesRegex(policy_gate.PolicyFailure, "Task ID"):
                policy_gate.validate_pr_body(
                    data["pr_body"].replace("GOV-008", invalid), f"[{invalid}] Admin payment adjustments",
                    data["changed_paths"], data["base_sha"],
                )

    def test_member_rank_m5_admin_paths_are_exact(self):
        self.assertEqual(policy_gate.MEMBER_RANK_M5_ADMIN_FILES, {
            "apps/admin/e2e/admin-member-rank-gacha.spec.ts",
            "apps/admin/src/components/catalog/member-rank-condition.tsx",
            "apps/admin/test/member-rank-gacha.test.tsx",
        })
        for path in ("apps/admin/src/components/catalog/member-rank-other.tsx", "apps/admin/src/components/catalog/*"):
            with self.subTest(path=path), self.assertRaisesRegex(policy_gate.PolicyFailure, "unapproved application files"):
                self._validate_admin_with_published_release(set(policy_gate.tracked_paths(ROOT)) | {path})

    def test_login_gacha_admin_paths_are_registered_exactly(self):
        expected = {
            "apps/admin/e2e/admin-login-gacha.spec.ts",
            "apps/admin/src/app/catalog/gachas/new/login/page.tsx",
            "apps/admin/src/app/catalog/gachas/new/signup/page.tsx",
            "apps/admin/src/app/catalog/gachas/new/standard/page.tsx",
            "apps/admin/src/components/catalog/login-gacha-workspace.tsx",
            "apps/admin/src/lib/catalog/login-gacha.ts",
            "apps/admin/test/login-gacha.test.tsx",
        }
        self.assertEqual(policy_gate.LOGIN_GACHA_20261001_ADMIN_SKELETON_FILES, expected)
        self.assertTrue(expected.issubset(policy_gate.ADMIN_SKELETON_FILES))
        self.assertFalse(any("*" in path for path in expected))

    def test_login_gacha_admin_registration_rejects_unregistered_and_wildcard_paths(self):
        paths = set(policy_gate.tracked_paths(ROOT))
        for relative in (
            "apps/admin/src/components/catalog/login-gacha-unregistered.tsx",
            "apps/admin/src/arbitrary.tsx",
            "apps/admin/**",
            "apps/admin/src/app/catalog/gachas/new/*/page.tsx",
        ):
            with self.subTest(path=relative):
                with self.assertRaisesRegex(policy_gate.PolicyFailure, "unapproved application files"):
                    self._validate_admin_with_published_release(paths | {relative})

    def test_login_gacha_task_id_is_accepted_exactly(self):
        data = fixture("positive.json")
        policy_gate.validate_pr_body(
            data["pr_body"].replace("GOV-008", "LOGIN-GACHA-20261001"),
            "[LOGIN-GACHA-20261001] Login Gacha",
            data["changed_paths"],
            data["base_sha"],
        )
        for task_id in (
            "LOGIN-GACHA-20261002",
            "LOGIN-GACHA-123",
            "LOGIN-OTHER-20261001",
            "LOGIN-GACHA-*",
            "LOGIN-GACHA-20261001A",
            "LOGIN-GACHA-20261001-EXTRA",
        ):
            with self.subTest(task_id=task_id):
                self.assertIsNone(policy_gate.TASK_ID.fullmatch(task_id))
                with self.assertRaisesRegex(policy_gate.PolicyFailure, "Task ID"):
                    policy_gate.validate_pr_body(
                        data["pr_body"].replace("GOV-008", task_id),
                        f"[{task_id}] Login Gacha",
                        data["changed_paths"],
                        data["base_sha"],
                    )

    def test_login_gacha_cost_registration_remains_exactly_scoped(self):
        for relative in (
            "apps/admin/src/components/catalog/login-gacha-workspace.tsx",
            "apps/admin/src/lib/catalog/login-gacha.ts",
            "apps/admin/src/components/catalog/catalog-prize-import.tsx",
        ):
            with self.subTest(path=relative), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                paths = self.make_workspace(root)
                source = root / relative
                source.write_text(
                    source.read_text(encoding="utf-8") + '\nconst prohibited = "cost_price";\n',
                    encoding="utf-8",
                )
                with self.assertRaisesRegex(policy_gate.PolicyFailure, "cost must remain exactly scoped|prohibited cost_price"):
                    policy_gate.validate_admin_skeleton(root, paths)

    def test_login_gacha_task_keeps_exact_changed_files_and_dangerous_path_checks(self):
        data = fixture("positive.json")
        with self.assertRaisesRegex(policy_gate.PolicyFailure, "Changed files"):
            policy_gate.validate_pr_body(
                data["pr_body"].replace("GOV-008", "LOGIN-GACHA-20261001"),
                "[LOGIN-GACHA-20261001] Login Gacha",
                [*data["changed_paths"], "apps/admin/test/login-gacha.test.tsx"],
                data["base_sha"],
            )
        secret = fixture("negative_secret_path.json")
        with self.assertRaisesRegex(policy_gate.PolicyFailure, "dangerous tracked"):
            policy_gate.validate_dangerous_paths(
                [*secret["tracked_paths"], "apps/admin/test/login-gacha.test.tsx"]
            )

    def test_login_gacha_migration_inventory_remains_exact(self):
        relative = "apps/api/database/migrations-v2/2026_10_04_000078_add_v2_login_gachas.php"
        self.assertIn(relative, policy_gate.V2_IDENTITY_REQUIRED_FILES)
        for change in ("missing", "duplicate_number", "unregistered_number"):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                paths = self.copy_v2_identity_boundary(root)
                policy_gate.validate_v2_identity_boundary(root, paths)
                migration = root / relative
                if change == "missing":
                    migration.unlink()
                else:
                    number = "000078" if change == "duplicate_number" else "000080"
                    unexpected = migration.with_name(f"2026_10_04_{number}_unregistered.php")
                    shutil.copy2(migration, unexpected)
                with self.assertRaisesRegex(policy_gate.PolicyFailure, "migration set is not exact"):
                    policy_gate.validate_v2_identity_boundary(root, paths)

    def test_rank_video_migration_inventory_remains_exact(self):
        relative = "apps/api/database/migrations-v2/2026_10_05_000079_add_v2_rank_video_default.php"
        self.assertIn(relative, policy_gate.V2_IDENTITY_REQUIRED_FILES)
        for change in ("missing", "duplicate_number", "unregistered_number"):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                paths = self.copy_v2_identity_boundary(root)
                policy_gate.validate_v2_identity_boundary(root, paths)
                migration = root / relative
                if change == "missing":
                    migration.unlink()
                else:
                    number = "000079" if change == "duplicate_number" else "000080"
                    unexpected = migration.with_name(f"2026_10_05_{number}_unregistered.php")
                    shutil.copy2(migration, unexpected)
                with self.assertRaisesRegex(policy_gate.PolicyFailure, "migration set is not exact"):
                    policy_gate.validate_v2_identity_boundary(root, paths)

    def test_rank_video_set_migration_inventory_remains_exact(self):
        relative = "apps/api/database/migrations-v2/2026_10_15_000086_add_v2_rank_video_sets.php"
        self.assertIn(relative, policy_gate.V2_IDENTITY_REQUIRED_FILES)
        for change in ("missing", "duplicate_number", "unregistered_number"):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                paths = self.copy_v2_identity_boundary(root)
                policy_gate.validate_v2_identity_boundary(root, paths)
                migration = root / relative
                if change == "missing":
                    migration.unlink()
                else:
                    number = "000086" if change == "duplicate_number" else "000087"
                    unexpected = migration.with_name(f"2026_10_15_{number}_unregistered.php")
                    shutil.copy2(migration, unexpected)
                with self.assertRaisesRegex(policy_gate.PolicyFailure, "migration set is not exact"):
                    policy_gate.validate_v2_identity_boundary(root, paths)

    def test_banner_asset_operation_migration_registration_is_exact(self):
        relative = "apps/api/database/migrations-v2/2026_10_13_000084_create_v2_banner_asset_operations.php"
        self.assertIn(relative, policy_gate.V2_IDENTITY_REQUIRED_FILES)
        for change in ("missing", "duplicate_number", "unregistered_number"):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                paths = self.copy_v2_identity_boundary(root)
                policy_gate.validate_v2_identity_boundary(root, paths)
                migration = root / relative
                if change == "missing":
                    migration.unlink()
                else:
                    number = "000084" if change == "duplicate_number" else "000085"
                    shutil.copy2(migration, migration.with_name(f"2026_10_13_{number}_unregistered.php"))
                with self.assertRaisesRegex(policy_gate.PolicyFailure, "migration set is not exact"):
                    policy_gate.validate_v2_identity_boundary(root, paths)

    def test_banner_import_task_scope_is_exact(self):
        data = fixture("positive.json")
        policy_gate.validate_pr_body(data["pr_body"].replace("GOV-008", "BANNERCSV-F2A-20261011"),
            "[BANNERCSV-F2A-20261011] Banner import", data["changed_paths"], data["base_sha"])
        for task in ("BANNERCSV-F2A-20261012", "BANNERCSV-F2A-*", "BANNERCSV-F2A-20261011-EXTRA"):
            with self.subTest(task=task), self.assertRaises(policy_gate.PolicyFailure):
                policy_gate.validate_pr_body(data["pr_body"].replace("GOV-008", task),
                    f"[{task}] Banner import", data["changed_paths"], data["base_sha"])
        for path in ("apps/admin/src/components/banners/banner-import-workspace.tsx",
                     "apps/admin/src/components/banners/banner-import.module.css",
                     "apps/admin/test/banner-import.test.tsx", "apps/admin/e2e/admin-banner-import.spec.ts"):
            self.assertIn(path, policy_gate.ADMIN_SKELETON_FILES)

    def test_signup_sms_task_scope_and_migration_inventory_are_exact(self):
        data = fixture("positive.json")
        task = "SIGNUP-SMS-GATE-20261012"
        policy_gate.validate_pr_body(data["pr_body"].replace("GOV-008", task),
            f"[{task}] Signup SMS gate", data["changed_paths"], data["base_sha"])
        for invalid in ("SIGNUP-SMS-GATE-20261013", "SIGNUP-SMS-GATE-*", task + "-EXTRA"):
            with self.subTest(task=invalid), self.assertRaises(policy_gate.PolicyFailure):
                policy_gate.validate_pr_body(data["pr_body"].replace("GOV-008", invalid),
                    f"[{invalid}] Signup SMS gate", data["changed_paths"], data["base_sha"])
        self.assertIn("apps/api/database/migrations-v2/2026_10_12_000083_add_v2_signup_sms_gate.php", policy_gate.V2_IDENTITY_REQUIRED_FILES)

    def test_rank_video_multi_task_identifier_is_exact(self):
        data = fixture("positive.json")
        task = "RANKVIDEO-MULTI-20261015"
        policy_gate.validate_pr_body(data["pr_body"].replace("GOV-008", task),
            f"[{task}] Weighted videos", data["changed_paths"], data["base_sha"])
        for invalid in ("RANKVIDEO-MULTI-20261016", "RANKVIDEO-MULTI-*", task + "-EXTRA"):
            with self.subTest(task=invalid), self.assertRaises(policy_gate.PolicyFailure):
                policy_gate.validate_pr_body(data["pr_body"].replace("GOV-008", invalid),
                    f"[{invalid}] Weighted videos", data["changed_paths"], data["base_sha"])
        paths = set(policy_gate.tracked_paths(ROOT))
        self._validate_admin_with_published_release(paths)
        for unexpected in ("apps/admin/src/components/catalog/rank-video-other.tsx",
                           "apps/admin/src/components/catalog/rank-video-editor/extra.tsx",
                           "apps/admin/test/rank-video-other.test.tsx"):
            with self.subTest(path=unexpected), self.assertRaisesRegex(policy_gate.PolicyFailure, "unapproved application files"):
                self._validate_admin_with_published_release(paths | {unexpected})

    def test_external_id_admin_registration_is_exact(self):
        relative = "apps/admin/src/components/catalog/external-id-field.tsx"
        self.assertEqual({path for path in policy_gate.ADMIN_SKELETON_FILES if "external-id" in path}, {relative})
        paths = set(policy_gate.tracked_paths(ROOT))
        self._validate_admin_with_published_release(paths)
        for unexpected in (
            "apps/admin/src/components/catalog/external-id-other.tsx",
            "apps/admin/src/components/catalog/external-id-field/extra.tsx",
            "apps/admin/src/components/catalog/*",
            "apps/admin/src/components/catalog/",
        ):
            with self.subTest(path=unexpected):
                with self.assertRaisesRegex(policy_gate.PolicyFailure, "unapproved application files"):
                    self._validate_admin_with_published_release(paths | {unexpected})
        self.assertIsNotNone(policy_gate.TASK_ID.fullmatch("PRIZECSV-20261006"))
        for invalid in ("PRIZECSV-F1-20261006", "PRIZECSV-*", "PRIZECSV-20261006-EXTRA"):
            self.assertIsNone(policy_gate.TASK_ID.fullmatch(invalid))

    def test_external_id_migration_inventory_remains_exact(self):
        relative = "apps/api/database/migrations-v2/2026_10_06_000081_add_v2_prize_banner_external_ids.php"
        self.assertIn(relative, policy_gate.V2_IDENTITY_REQUIRED_FILES)
        for change in ("missing", "duplicate_number", "unregistered_number"):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                paths = self.copy_v2_identity_boundary(root)
                policy_gate.validate_v2_identity_boundary(root, paths)
                migration = root / relative
                if change == "missing":
                    migration.unlink()
                else:
                    number = "000081" if change == "duplicate_number" else "000082"
                    shutil.copy2(migration, migration.with_name(f"2026_10_06_{number}_unregistered.php"))
                with self.assertRaisesRegex(policy_gate.PolicyFailure, "migration set is not exact"):
                    policy_gate.validate_v2_identity_boundary(root, paths)

    def test_gacha_notice_defaults_migration_inventory_remains_exact(self):
        relative = "apps/api/database/migrations-v2/2026_10_05_000080_create_v2_gacha_notice_defaults.php"
        self.assertIn(relative, policy_gate.V2_IDENTITY_REQUIRED_FILES)
        for change in ("missing", "duplicate_number", "unregistered_number"):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                paths = self.copy_v2_identity_boundary(root)
                policy_gate.validate_v2_identity_boundary(root, paths)
                migration = root / relative
                if change == "missing":
                    migration.unlink()
                else:
                    number = "000080" if change == "duplicate_number" else "000081"
                    unexpected = migration.with_name(f"2026_10_05_{number}_unregistered.php")
                    shutil.copy2(migration, unexpected)
                with self.assertRaisesRegex(policy_gate.PolicyFailure, "migration set is not exact"):
                    policy_gate.validate_v2_identity_boundary(root, paths)

    def test_gacha_notice_admin_exact_paths_and_current_tree_pass(self):
        expected = {
            "apps/admin/e2e/admin-gacha-notices.spec.ts",
            "apps/admin/src/app/settings/gacha-notices/page.tsx",
            "apps/admin/src/components/settings/gacha-notice-settings.tsx",
            "apps/admin/test/gacha-notice-settings.test.tsx",
        }
        self.assertEqual({path for path in policy_gate.ADMIN_SKELETON_FILES if "gacha-notice" in path}, expected)
        self._validate_admin_with_published_release(policy_gate.tracked_paths(ROOT))

    def test_gacha_notice_admin_registration_keeps_unregistered_paths_rejected(self):
        paths = set(policy_gate.tracked_paths(ROOT))
        for relative in (
            "apps/admin/src/components/settings/gacha-notice-unregistered.tsx",
            "apps/admin/src/app/settings/gacha-notices/extra/page.tsx",
            "apps/admin/src/components/settings/*",
        ):
            with self.subTest(path=relative):
                with self.assertRaisesRegex(policy_gate.PolicyFailure, "unapproved application files"):
                    self._validate_admin_with_published_release(paths | {relative})

    def test_login_gacha_catalog_registration_requires_each_new_operation(self):
        operations = (
            ("admin", "/catalog/gacha-compositions", "post"),
            ("admin", "/catalog/gachas/{gacha_id}/composition", "get"),
            ("admin", "/catalog/gachas/{gacha_id}/composition", "put"),
            ("admin", "/catalog/gachas/{gacha_id}/copy", "get"),
            ("admin", "/catalog/gachas/{gacha_id}/login-inventory/{prize_id}", "put"),
            ("public", "/login-gachas", "get"),
            ("public", "/login-gachas/{gacha_id}", "get"),
        )
        for surface, route, method in operations:
            with self.subTest(route=route, method=method), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                paths = self.copy_v2_catalog_boundary(root)
                bundle = root / f"openapi/bundled/{surface}.openapi.json"
                document = json.loads(bundle.read_text(encoding="utf-8"))
                document["paths"][route][method]["operationId"] = "unregisteredLoginOperation"
                bundle.write_text(json.dumps(document), encoding="utf-8")
                with self.assertRaisesRegex(policy_gate.PolicyFailure, "operation set is incomplete|Public Catalog contract missing"):
                    policy_gate.validate_v2_catalog_boundary(root, paths)

    def test_login_gacha_catalog_registration_rejects_unregistered_mutations_and_paths(self):
        for route, method in (
            ("/catalog/gachas/{gacha_id}/copy", "post"),
            ("/catalog/gachas/{gacha_id}/login-inventory/{prize_id}", "delete"),
            ("/catalog/arbitrary", "post"),
            ("/catalog/**", "post"),
        ):
            with self.subTest(route=route, method=method), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                paths = self.copy_v2_catalog_boundary(root)
                bundle = root / "openapi/bundled/admin.openapi.json"
                document = json.loads(bundle.read_text(encoding="utf-8"))
                document["paths"].setdefault(route, {})[method] = {"operationId": "unregisteredLoginOperation"}
                bundle.write_text(json.dumps(document), encoding="utf-8")
                with self.assertRaisesRegex(policy_gate.PolicyFailure, "prohibited mutation"):
                    policy_gate.validate_v2_catalog_boundary(root, paths)

    def test_login_gacha_public_registration_keeps_existing_leak_checks(self):
        for field in ("individual_ppm", "storage_identifier", "secret", "credential", "internal_id"):
            with self.subTest(field=field), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                paths = self.copy_v2_catalog_boundary(root)
                bundle = root / "openapi/bundled/public.openapi.json"
                document = json.loads(bundle.read_text(encoding="utf-8"))
                document["components"]["schemas"]["LoginGachaPrize"]["properties"][field] = {"type": "string"}
                bundle.write_text(json.dumps(document), encoding="utf-8")
                with self.assertRaisesRegex(policy_gate.PolicyFailure, field):
                    policy_gate.validate_v2_catalog_boundary(root, paths)

    def test_admin_phase1_removes_only_mutation_limiters_and_explicit_password_contracts(self):
        for path in (ROOT / "apps/api/app").rglob("*.php"):
            source = path.read_text(encoding="utf-8")
            self.assertNotRegex(source, r"authorizePermission\([^)]*\b(?:action|freshMfa)\s*:", str(path))
            for removed in ("critical_admin_mutation", "financial_export", "V2CatalogMutationRateLimiter"):
                self.assertNotIn(removed, source, str(path))

        config = (ROOT / "apps/api/config/v2_identity.php").read_text(encoding="utf-8")
        for removed in ("critical_admin_mutation", "financial_export"):
            self.assertNotIn(removed, config)
        for retained in ("'admin_login_failure' => [5, 900]", "'mfa_verify' => [5, 300]", "'minutes' => 5"):
            self.assertIn(retained, config)

        authorizer = (ROOT / "apps/api/app/Domain/Identity/Services/V2AdminFreshMfaAuthorizer.php").read_text(encoding="utf-8")
        for retained in ("sessionAndAdmin", "ExportFinancialReporting", "isFresh", "permissions->allows"):
            self.assertIn(retained, authorizer)
        self.assertNotIn("FRESH_AUTHENTICATION_REQUIRED", authorizer)
        self.assertNotIn("$this->isFresh(", authorizer)
        for path in (ROOT / "apps/admin/src/components").rglob("*.tsx"):
            source = path.read_text(encoding="utf-8")
            self.assertNotIn("FreshMfaDialog", source, str(path))
            self.assertNotIn("requiresFreshMfa", source, str(path))
            self.assertNotIn("freshPassword", source, str(path))
        reauthentication = (ROOT / "apps/api/app/Domain/Identity/Services/V2AdminReauthenticationService.php").read_text(encoding="utf-8")
        self.assertNotIn("$password", reauthentication)
        self.assertNotIn("'password' =>", reauthentication)
        for retained in ("assertSubject('mfa_verify'", "verifyReauthenticationAssertion", "rotateLockedAdminSession"):
            self.assertIn(retained, reauthentication)
        contract = json.loads((ROOT / "openapi/bundled/admin.openapi.json").read_text(encoding="utf-8"))
        legacy = contract["components"]["schemas"]["AdminReauthenticationRequest"]
        self.assertTrue(legacy["properties"]["password"]["deprecated"])
        self.assertTrue(legacy["properties"]["password"]["writeOnly"])
        self.assertIn("password", legacy["properties"]["method"]["enum"])
        for operations in contract["paths"].values():
            for operation in operations.values():
                if isinstance(operation, dict):
                    self.assertNotIn("x-fresh-mfa", operation)
                    self.assertNotIn(operation.get("x-rate-limit"), (
                        "catalog-mutation", "critical-admin-mutation",
                        "critical-admin-mutation-10-per-10-minutes",
                        "owner-mutation-10-per-10-minutes", "admin-5-per-hour",
                    ))
        for name in ("AdminPointAdjustmentRequest", "AdminAuthenticationPolicyUpdate"):
            schema = contract["components"]["schemas"][name]
            self.assertTrue(schema["properties"]["current_password"]["deprecated"])
            self.assertTrue(schema["properties"]["current_password"]["writeOnly"])
            self.assertNotIn("current_password", schema["required"])
            self.assertFalse(schema["additionalProperties"])

    def test_agency_003_admin_paths_are_registered_exactly(self):
        expected = {
            "apps/admin/src/app/agencies/aggregates/users/page.tsx",
            "apps/admin/src/app/agencies/aggregates/sales/page.tsx",
            "apps/admin/src/components/agencies/agency-aggregate-table.tsx",
            "apps/admin/src/components/agencies/agency-aggregate-workspace.tsx",
            "apps/admin/src/lib/format/jpy.ts",
            "apps/admin/test/agency-aggregation.test.tsx",
            "apps/admin/e2e/agency-aggregation.spec.ts",
        }
        self.assertTrue(expected <= policy_gate.ADMIN_SKELETON_FILES)
        self.assertNotIn("apps/admin/src/app/agencies/aggregates/export/page.tsx", policy_gate.ADMIN_SKELETON_FILES)

    def test_agency_001_admin_paths_are_registered_exactly(self):
        expected = {
            "apps/admin/e2e/agency-management.spec.ts",
            "apps/admin/src/app/agencies/[agencyPublicId]/edit/page.tsx",
            "apps/admin/src/app/agencies/[agencyPublicId]/page.tsx",
            "apps/admin/src/app/agencies/new/page.tsx",
            "apps/admin/src/app/agencies/page.tsx",
            "apps/admin/src/components/agencies/agency-workspace.tsx",
            "apps/admin/test/agency-management.test.tsx",
        }
        self.assertEqual(policy_gate.AGENCY_001_ADMIN_SKELETON_FILES, expected)
        self.assertTrue(expected.issubset(policy_gate.ADMIN_SKELETON_FILES))
        self.assertFalse(any("*" in path for path in expected))

    def test_ship_001_admin_shipping_paths_are_registered_exactly(self):
        expected = {
            "apps/admin/src/app/shipping/[shippingRequestId]/page.tsx",
            "apps/admin/src/components/shipping/admin-shipping-management.tsx",
            "apps/admin/test/admin-shipping-management.test.tsx",
        }
        self.assertEqual(policy_gate.SHIP_001_ADMIN_SKELETON_FILES, expected)
        self.assertTrue(expected.issubset(policy_gate.ADMIN_SKELETON_FILES))
        self.assertFalse(any("*" in path for path in expected))

    def test_mig_073_closed_email_reregistration_migration_is_registered_exactly(self):
        expected = {
            "apps/api/database/migrations-v2/2026_09_17_000063_allow_v2_closed_user_email_reregistration.php",
        }
        self.assertEqual(policy_gate.MIG_073_V2_IDENTITY_FILES, expected)
        self.assertTrue(expected.issubset(policy_gate.V2_IDENTITY_REQUIRED_FILES))
        migration = (ROOT / next(iter(expected))).read_text(encoding="utf-8")
        self.assertIn("state <> 'closed'", migration)
        self.assertIn("HAVING COUNT(*) > 1", migration)
        self.assertIn("Cannot restore verified email uniqueness", migration)
        self.assertNotIn("DELETE FROM users", migration)
        self.assertNotIn("UPDATE users", migration)
        self.assertNotIn("DISABLE TRIGGER", migration)

    def test_mig_062n_admin_user_prize_paths_are_registered_exactly(self):
        expected_backend = {
            "apps/api/app/Domain/PrizeShipping/Services/V2AdminUserPrizeReadService.php",
            "apps/api/app/Http/Controllers/V2/V2AdminUserPrizeController.php",
            "apps/api/tests/V2/AdminUserPrizeReadTest.php",
        }
        expected_admin = {
            "apps/admin/e2e/admin-user-prize-management.spec.ts",
            "apps/admin/src/app/user-prizes/[userPrizeId]/page.tsx",
            "apps/admin/src/app/user-prizes/page.tsx",
            "apps/admin/src/components/user-prizes/admin-user-prize-detail.tsx",
            "apps/admin/src/components/user-prizes/admin-user-prize-list.tsx",
            "apps/admin/test/admin-user-prize-management.test.tsx",
        }
        self.assertEqual(policy_gate.MIG_062N_V2_PRIZE_SHIPPING_FILES, expected_backend)
        self.assertTrue(expected_backend.issubset(policy_gate.V2_PRIZE_SHIPPING_REQUIRED_FILES))
        self.assertEqual(policy_gate.MIG_062N_ADMIN_SKELETON_FILES, expected_admin)
        self.assertTrue(expected_admin.issubset(policy_gate.ADMIN_SKELETON_FILES))
        self.assertFalse(any("*" in path for path in expected_backend | expected_admin))

    def test_mig_062m_qa_integration_paths_are_registered_exactly(self):
        expected_backend = {
            "apps/api/app/Models/V2/QaGachaGuaranteeAssignment.php",
            "apps/api/database/migrations-v2/2026_09_04_000049_integrate_v2_qa_test_user_guarantees.php",
            "apps/api/tests/V2/QaTestUserGuaranteeIntegrationTest.php",
            "apps/api/tests/V2/ZQaTestUserGuaranteeConcurrencyTest.php",
        }
        expected_admin = {
            "apps/admin/src/components/catalog/catalog-gacha-qa-guarantee-manager.tsx",
            "apps/admin/src/components/users/admin-user-qa-test-mode.tsx",
            "apps/admin/test/admin-user-qa-test-mode.test.tsx",
            "apps/admin/test/catalog-gacha-qa-guarantee.test.tsx",
        }
        self.assertEqual(policy_gate.MIG_062M_V2_QA_DRAW_FILES, expected_backend)
        self.assertTrue(expected_backend.issubset(policy_gate.V2_QA_DRAW_REQUIRED_FILES))
        self.assertEqual(policy_gate.MIG_062M_ADMIN_SKELETON_FILES, expected_admin)
        self.assertTrue(expected_admin.issubset(policy_gate.ADMIN_SKELETON_FILES))
        self.assertFalse(any("*" in path for path in expected_backend | expected_admin))

        migration = (ROOT / "apps/api/database/migrations-v2/2026_09_04_000049_integrate_v2_qa_test_user_guarantees.php").read_text(encoding="utf-8")
        self.assertIn("qa_gacha_guarantee_assignments", migration)
        self.assertIn("Cross-Gacha QA Prize assignment is not allowed", migration)
        self.assertIn("ALTER COLUMN ends_at DROP NOT NULL", migration)

    def test_mig_062l_gacha_prize_ownership_paths_are_registered_exactly(self):
        expected = {
            "apps/api/database/migrations-v2/2026_09_03_000048_add_v2_gacha_prize_ownership_snapshots.php",
            "apps/api/tests/V2/AdminGachaPrizeOwnershipTest.php",
        }
        self.assertEqual(policy_gate.MIG_062L_V2_CATALOG_FILES, expected)
        self.assertTrue(expected.issubset(policy_gate.V2_CATALOG_REQUIRED_FILES))
        self.assertFalse(any("*" in path for path in expected))

        migration = (ROOT / next(
            path for path in expected if path.endswith(".php") and "migrations-v2" in path
        )).read_text(encoding="utf-8")
        self.assertIn("gacha_id", migration)
        self.assertIn("Cross-Gacha Prize association is not allowed", migration)
        self.assertIn("display_name", migration)
        self.assertIn("rank_display_name", migration)

        policy_source = (ROOT / "scripts/ci/policy_gate.py").read_text(
            encoding="utf-8"
        )
        self.assertIn(
            '"2026_09_03_000048_add_v2_gacha_prize_ownership_snapshots.php"',
            policy_source,
        )

    def test_mig_062k_user_state_paths_are_registered_exactly(self):
        expected_identity = {
            "apps/api/app/Domain/Identity/Exceptions/V2AdminUserStateException.php",
            "apps/api/app/Domain/Identity/Services/V2AdminUserStateService.php",
            "apps/api/app/Http/Controllers/V2/V2AdminUserStateController.php",
            "apps/api/database/migrations-v2/2026_09_02_000047_add_v2_user_state_revision.php",
            "apps/api/tests/V2/AdminUserStateManagementTest.php",
        }
        expected_admin = {
            "apps/admin/src/components/users/admin-user-state-management.tsx",
            "apps/admin/test/admin-user-state-management.test.tsx",
        }
        self.assertEqual(policy_gate.MIG_062K_V2_IDENTITY_FILES, expected_identity)
        self.assertTrue(expected_identity.issubset(policy_gate.V2_IDENTITY_REQUIRED_FILES))
        self.assertEqual(policy_gate.MIG_062K_ADMIN_SKELETON_FILES, expected_admin)
        self.assertTrue(expected_admin.issubset(policy_gate.ADMIN_SKELETON_FILES))
        self.assertFalse(any("*" in path for path in expected_identity | expected_admin))

        migration = (ROOT / "apps/api/database/migrations-v2/2026_09_02_000047_add_v2_user_state_revision.php").read_text(encoding="utf-8")
        self.assertIn("users_state_revision_check", migration)
        self.assertIn("state_revision >= 1", migration)

    def test_mig_062j_partial_draw_migration_is_registered_exactly(self):
        expected = {
            "apps/api/database/migrations-v2/2026_09_01_000046_allow_v2_partial_remaining_draw_execution.php",
        }
        self.assertEqual(policy_gate.MIG_062J_V2_DRAW_FILES, expected)
        self.assertTrue(expected.issubset(policy_gate.V2_DRAW_REQUIRED_FILES))
        self.assertFalse(any("*" in path for path in expected))

        migration = (ROOT / next(iter(expected))).read_text(encoding="utf-8")
        self.assertIn("executed_count > 0 AND executed_count <= requested_count", migration)
        self.assertIn("executed_count = requested_count", migration)

        policy_source = (ROOT / "scripts/ci/policy_gate.py").read_text(encoding="utf-8")
        self.assertIn(
            '"2026_09_01_000046_allow_v2_partial_remaining_draw_execution.php"',
            policy_source,
        )

    def test_mig_062i_gacha_draw_count_migration_is_registered_exactly(self):
        expected = {
            "apps/api/database/migrations-v2/2026_08_31_000045_add_v2_gacha_allowed_draw_counts.php",
        }
        self.assertEqual(policy_gate.MIG_062I_V2_CATALOG_FILES, expected)
        self.assertTrue(expected.issubset(policy_gate.V2_CATALOG_REQUIRED_FILES))
        self.assertFalse(any("*" in path for path in expected))

        migration = (ROOT / next(iter(expected))).read_text(encoding="utf-8")
        self.assertIn("DEFAULT '[1,5,10]'::jsonb", migration)
        self.assertIn("catalog_gacha_versions_allowed_draw_counts_check", migration)
        self.assertIn("'[1,5,10,100,1000]'::jsonb", migration)

    def test_mig_062h_gacha_eligibility_migration_is_registered_exactly(self):
        expected = {
            "apps/api/database/migrations-v2/2026_08_30_000044_add_v2_gacha_registration_eligibility_and_management_state.php",
        }
        self.assertEqual(policy_gate.MIG_062H_V2_CATALOG_FILES, expected)
        self.assertTrue(expected.issubset(policy_gate.V2_CATALOG_REQUIRED_FILES))
        self.assertFalse(any("*" in path for path in expected))

    def test_mig_062d_point_purchase_target_tag_migration_is_registered_exactly(self):
        expected = {
            "apps/api/database/migrations-v2/2026_08_29_000043_add_v2_point_purchase_plan_target_tag.php",
        }
        self.assertEqual(policy_gate.MIG_062D_V2_PAYMENT_FILES, expected)
        self.assertTrue(expected.issubset(policy_gate.V2_PAYMENT_REQUIRED_FILES))
        self.assertFalse(any("*" in path for path in expected))

    def test_mig_063a_limited_bonus_paths_are_registered_exactly(self):
        expected = {
            "apps/api/app/Domain/Payment/V2/Services/V2LimitedBonusCampaignService.php",
            "apps/api/database/migrations-v2/2026_09_10_000055_add_v2_limited_bonus_domain_core.php",
            "apps/api/tests/V2/LimitedBonusDomainCoreTest.php",
        }
        self.assertEqual(policy_gate.MIG_063A_V2_PAYMENT_FILES, expected)
        self.assertTrue(expected.issubset(policy_gate.V2_PAYMENT_REQUIRED_FILES))
        self.assertFalse(any("*" in path for path in expected))

    def test_mig_098_card_registration_paths_are_registered_exactly(self):
        expected = {
            "apps/api/app/Domain/Payment/V2/Services/V2FincodeReconciliationService.php",
            "apps/api/app/Domain/Payment/V2/Services/V2FincodeReturnUrl.php",
            "apps/api/app/Http/Controllers/V2/V2FincodeCardRegistrationReturnController.php",
            "apps/api/database/migrations-v2/2026_09_23_000067_add_fincode_card_registration_3ds_authority.php",
            "apps/api/tests/V2/ZFincodePaymentConcurrencyTest.php",
        }
        self.assertEqual(policy_gate.MIG_098_V2_PAYMENT_FILES, expected)
        self.assertTrue(expected.issubset(policy_gate.V2_PAYMENT_REQUIRED_FILES))
        self.assertFalse(any("*" in path for path in expected))

    def test_acct_001_account_security_paths_are_registered_exactly(self):
        expected = {
            "apps/api/app/Console/Commands/V2/RunV2IdentityMailOutboxWorker.php",
            "apps/api/app/Domain/Identity/Services/V2EmailChangeService.php",
            "apps/api/app/Domain/Identity/Services/V2PasswordChangeService.php",
            "apps/api/app/Domain/Mail/Services/V2IdentityMailOutboxWorker.php",
            "apps/api/app/Domain/Mail/Services/V2IdentityMailUrlBuilder.php",
            "apps/api/app/Models/V2/UserEmailChangeRequest.php",
            "apps/api/database/migrations-v2/2026_09_24_000068_add_v2_account_security.php",
            "apps/api/tests/V2/AccountSecurityTest.php",
        }
        self.assertEqual(policy_gate.ACCT_001_V2_IDENTITY_FILES, expected)
        self.assertTrue(expected.issubset(policy_gate.V2_IDENTITY_REQUIRED_FILES))
        self.assertFalse(any("*" in path for path in expected))

    def test_mig_063d_category_tag_presentation_migration_is_registered_exactly(self):
        expected = {
            "apps/api/database/migrations-v2/2026_09_11_000056_allow_v2_published_category_tag_presentation_edits.php",
        }
        self.assertEqual(policy_gate.MIG_063D_V2_CATALOG_FILES, expected)
        self.assertTrue(expected.issubset(policy_gate.V2_CATALOG_REQUIRED_FILES))
        self.assertFalse(any("*" in path for path in expected))

    def test_mig_063e_gacha_rank_scope_migration_is_registered_exactly(self):
        expected = {
            "apps/api/database/migrations-v2/2026_09_12_000057_scope_v2_gacha_rank_codes.php",
        }
        self.assertEqual(policy_gate.MIG_063E_V2_CATALOG_FILES, expected)
        self.assertTrue(expected.issubset(policy_gate.V2_CATALOG_REQUIRED_FILES))
        self.assertFalse(any("*" in path for path in expected))

        migration = (ROOT / next(iter(expected))).read_text(encoding="utf-8")
        self.assertIn("UNIQUE (gacha_id, code)", migration)
        self.assertIn("catalog_ranks_gacha_id_code_unique", migration)
        self.assertIn("catalog_ranks_unowned_code_unique", migration)
        self.assertIn("Cannot restore global Catalog Rank code uniqueness", migration)
        self.assertNotIn("DISABLE TRIGGER", migration)
        self.assertNotIn("DELETE FROM catalog_ranks", migration)

    def test_mig_067_gacha_lifecycle_inventory_migration_is_registered_exactly(self):
        expected = {
            "apps/api/database/migrations-v2/2026_09_13_000058_canonicalize_v2_gacha_lifecycle_inventory_capacity.php",
        }
        self.assertEqual(policy_gate.MIG_067_V2_CATALOG_FILES, expected)
        self.assertTrue(expected.issubset(policy_gate.V2_CATALOG_REQUIRED_FILES))
        self.assertFalse(any("*" in path for path in expected))

        migration = (ROOT / next(iter(expected))).read_text(encoding="utf-8")
        self.assertIn("Scheduled Gacha must remain unpublished before start", migration)
        self.assertIn("Aggregate Gacha Prize inventory cannot exceed total count", migration)
        self.assertIn("DEFERRABLE INITIALLY DEFERRED", migration)
        self.assertNotIn("DISABLE TRIGGER", migration)

    def test_ops_019_preview_capacity_reconciliation_is_registered_exactly(self):
        expected = {
            "apps/api/database/migrations-v2/2026_09_12_000060_reconcile_preview_gacha_capacity.php",
            "apps/api/tests/V2/GachaCapacityForwardReconciliationTest.php",
        }
        self.assertEqual(policy_gate.OPS_019_V2_CATALOG_FILES, expected)
        self.assertTrue(expected.issubset(policy_gate.V2_CATALOG_REQUIRED_FILES))

        migration_path = next(
            path for path in expected if "migrations-v2" in path
        )
        migration = (ROOT / migration_path).read_text(encoding="utf-8")
        for required in (
            "(id, gacha_id) IN ((8, 10), (9, 10), (10, 10), (11, 11), (12, 12))",
            "OLD.total_count = 9",
            "NEW.total_count = 18",
            "to_jsonb(NEW) - 'total_count'",
            "pg_get_functiondef",
            "Catalog guards were not restored exactly",
        ):
            self.assertIn(required, migration)
        for prohibited in (
            "DISABLE TRIGGER",
            "ENABLE TRIGGER",
            "SET session_replication_role",
            "DELETE FROM",
        ):
            self.assertNotIn(prohibited, migration)

    def test_mig_068_canonical_probability_publish_migration_is_registered_exactly(self):
        expected = {
            "apps/api/database/migrations-v2/2026_09_14_000059_internalize_v2_canonical_probability_publish.php",
        }
        self.assertEqual(policy_gate.MIG_068_V2_CATALOG_FILES, expected)
        self.assertTrue(expected.issubset(policy_gate.V2_CATALOG_REQUIRED_FILES))
        self.assertFalse(any("*" in path for path in expected))

        migration = (ROOT / next(iter(expected))).read_text(encoding="utf-8")
        self.assertIn("__canonical_inventory_v1", migration)
        self.assertIn("status::text NOT IN ('draft'::text, 'published'::text)", migration)
        self.assertIn("active_schedule.probability_version_id", migration)
        self.assertIn(
            "version.published_probability_version_id ",
            migration,
        )
        self.assertIn(
            "IS DISTINCT FROM schedule.probability_version_id",
            migration,
        )
        self.assertIn("Cannot roll back MIG-068", migration)
        self.assertNotIn("DISABLE TRIGGER", migration)
        self.assertNotRegex(migration, r"\b(?:UPDATE|DELETE FROM)\s+catalog_")

    def test_mig_072_unpublished_draft_restore_is_registered_exactly(self):
        expected = {
            "apps/api/database/migrations-v2/2026_09_15_000061_allow_v2_gacha_unpublished_draft_restore.php",
            "apps/api/database/migrations-v2/2026_09_16_000062_allow_v2_direct_terminal_gacha_deactivation.php",
        }
        self.assertEqual(policy_gate.MIG_072_V2_CATALOG_FILES, expected)
        self.assertTrue(expected.issubset(policy_gate.V2_CATALOG_REQUIRED_FILES))
        restore_migration = (
            ROOT
            / "apps/api/database/migrations-v2/2026_09_15_000061_allow_v2_gacha_unpublished_draft_restore.php"
        ).read_text(encoding="utf-8")
        self.assertIn("NOT IN ('unpublished', 'draft')", restore_migration)
        self.assertIn("First publication history is immutable", restore_migration)
        self.assertIn("Cannot roll back MIG-072", restore_migration)
        direct_deactivation = (
            ROOT
            / "apps/api/database/migrations-v2/2026_09_16_000062_allow_v2_direct_terminal_gacha_deactivation.php"
        ).read_text(encoding="utf-8")
        self.assertIn("NEW.sales_paused IS DISTINCT FROM OLD.sales_paused", direct_deactivation)
        self.assertIn("NEW.sold_count IS DISTINCT FROM OLD.sold_count", direct_deactivation)
        self.assertNotIn("UPDATE catalog_gachas", direct_deactivation)
        self.assertNotIn("DISABLE TRIGGER", restore_migration + direct_deactivation)

    def test_mig_062b_user_tag_paths_are_registered_exactly(self):
        expected_identity = {
            "apps/api/app/Domain/Identity/Exceptions/V2UserTagException.php",
            "apps/api/app/Domain/Identity/Services/V2UserTagService.php",
            "apps/api/app/Http/Controllers/V2/V2AdminUserTagController.php",
            "apps/api/database/migrations-v2/2026_08_28_000041_create_v2_user_tag_management.php",
            "apps/api/database/migrations-v2/2026_08_28_000042_normalize_v2_user_tag_check_constraint.php",
            "apps/api/tests/V2/AdminUserTagManagementTest.php",
        }
        expected_admin = {
            "apps/admin/e2e/admin-user-tag-management.spec.ts",
            "apps/admin/src/app/users/tags/page.tsx",
            "apps/admin/src/components/users/admin-user-tag-management.tsx",
            "apps/admin/test/admin-user-tag-management.test.tsx",
        }
        self.assertEqual(policy_gate.MIG_062B_V2_IDENTITY_FILES, expected_identity)
        self.assertTrue(expected_identity.issubset(policy_gate.V2_IDENTITY_REQUIRED_FILES))
        self.assertEqual(policy_gate.MIG_062B_ADMIN_SKELETON_FILES, expected_admin)
        self.assertTrue(expected_admin.issubset(policy_gate.ADMIN_SKELETON_FILES))
        self.assertFalse(any("*" in path for path in expected_identity | expected_admin))

    def test_mig_061x_session_timeout_migration_is_registered_exactly(self):
        expected = {
            "apps/api/database/migrations-v2/2026_08_27_000040_update_v2_session_timeout_constraints.php",
        }
        self.assertEqual(policy_gate.MIG_061X_V2_IDENTITY_FILES, expected)
        self.assertTrue(expected.issubset(policy_gate.V2_IDENTITY_REQUIRED_FILES))
        self.assertFalse(any("*" in path for path in expected))

    def test_mig_061w_line_settings_migration_is_registered_exactly(self):
        expected = {
            "apps/api/database/migrations-v2/2026_08_26_000039_add_v2_line_settings_management.php",
        }
        self.assertEqual(policy_gate.MIG_061W_V2_IDENTITY_FILES, expected)
        self.assertTrue(expected.issubset(policy_gate.V2_IDENTITY_REQUIRED_FILES))
        self.assertFalse(any("*" in path for path in expected))

    def test_mig_061v_point_purchase_paths_are_registered_exactly(self):
        expected_payment = {
            "apps/api/app/Domain/Payment/V2/Exceptions/V2PointPurchasePlanException.php",
            "apps/api/app/Domain/Payment/V2/Services/V2PointPurchaseEligibilityService.php",
            "apps/api/app/Domain/Payment/V2/Services/V2PointPurchasePlanService.php",
            "apps/api/app/Http/Controllers/V2/V2AdminPointPurchasePlanController.php",
            "apps/api/database/migrations-v2/2026_08_25_000038_add_v2_point_purchase_management.php",
            "apps/api/tests/V2/AdminPointPurchasePlanManagementTest.php",
        }
        expected_admin = {
            "apps/admin/e2e/admin-point-purchase-management.spec.ts",
            "apps/admin/src/app/purchase-plans/[planPublicId]/page.tsx",
            "apps/admin/src/components/point-purchases/point-purchase-management-workspace.tsx",
            "apps/admin/test/admin-point-purchase-management.test.tsx",
        }
        self.assertEqual(policy_gate.MIG_061V_V2_PAYMENT_FILES, expected_payment)
        self.assertTrue(expected_payment.issubset(policy_gate.V2_PAYMENT_REQUIRED_FILES))
        self.assertEqual(policy_gate.MIG_061V_ADMIN_SKELETON_FILES, expected_admin)
        self.assertTrue(expected_admin.issubset(policy_gate.ADMIN_SKELETON_FILES))
        self.assertFalse(any("*" in path for path in expected_payment | expected_admin))

    def test_mig_061t_referral_point_paths_are_registered_exactly(self):
        expected_point = {
            "apps/api/app/Domain/Referral/Exceptions/V2ReferralException.php",
            "apps/api/app/Domain/Referral/Services/V2ReferralPointSettingService.php",
            "apps/api/app/Domain/Referral/Services/V2ReferralRewardService.php",
            "apps/api/app/Http/Controllers/V2/V2AdminReferralPointSettingController.php",
            "apps/api/app/Models/V2/ReferralPointSetting.php",
            "apps/api/app/Models/V2/UserReferral.php",
            "apps/api/database/migrations-v2/2026_08_24_000037_create_v2_referral_point_settings.php",
            "apps/api/tests/V2/ReferralPointSettingsTest.php",
        }
        expected_admin = {
            "apps/admin/e2e/admin-referral-point-settings.spec.ts",
            "apps/admin/src/components/settings/referral-point-settings.tsx",
            "apps/admin/test/referral-point-settings.test.tsx",
        }
        self.assertEqual(policy_gate.MIG_061T_V2_POINT_FILES, expected_point)
        self.assertTrue(expected_point.issubset(policy_gate.V2_POINT_REQUIRED_FILES))
        self.assertEqual(policy_gate.MIG_061T_ADMIN_SKELETON_FILES, expected_admin)
        self.assertTrue(expected_admin.issubset(policy_gate.ADMIN_SKELETON_FILES))
        self.assertFalse(any("*" in path for path in expected_point | expected_admin))

    def test_mig_061s_rank_effect_paths_are_registered_exactly(self):
        expected_catalog = {
            "apps/api/tests/V2/AdminRankEffectSettingsTest.php",
        }
        expected_admin = {
            "apps/admin/e2e/admin-rank-effect-settings.spec.ts",
            "apps/admin/src/components/catalog/rank-effect-settings-workspace.tsx",
            "apps/admin/test/rank-effect-settings.test.tsx",
        }
        self.assertEqual(policy_gate.MIG_061S_V2_CATALOG_FILES, expected_catalog)
        self.assertTrue(expected_catalog.issubset(policy_gate.V2_CATALOG_REQUIRED_FILES))
        self.assertEqual(policy_gate.MIG_061S_ADMIN_SKELETON_FILES, expected_admin)
        self.assertTrue(expected_admin.issubset(policy_gate.ADMIN_SKELETON_FILES))
        self.assertFalse(any("*" in path for path in expected_catalog | expected_admin))

    def test_mig_099_rank_master_workspace_is_registered_exactly(self):
        expected_admin = {
            "apps/admin/src/components/catalog/rank-master-workspace.tsx",
        }

        self.assertEqual(policy_gate.MIG_099_ADMIN_SKELETON_FILES, expected_admin)
        self.assertTrue(expected_admin.issubset(policy_gate.ADMIN_SKELETON_FILES))
        self.assertFalse(any("*" in path for path in expected_admin))

    def test_mig_099_rank_master_status_constraint_migration_is_safe(self):
        migration = (
            ROOT
            / "apps/api/database/migrations-v2/"
            "2026_09_26_000070_normalize_v2_rank_master_status_check.php"
        ).read_text(encoding="utf-8")

        self.assertIn("catalog_rank_masters_status_check", migration)
        self.assertIn("status::text = ANY", migration)
        self.assertNotIn("DISABLE TRIGGER", migration)
        self.assertNotIn("DELETE FROM", migration)

    def test_mig_061r_gacha_master_edit_path_registration_is_exact(self):
        expected_catalog = {
            "apps/api/app/Domain/Catalog/Services/V2GachaPublicCodeGenerator.php",
            "apps/api/database/migrations-v2/2026_08_23_000036_add_v2_gacha_external_public_code.php",
            "apps/api/tests/V2/AdminGachaMasterEditTest.php",
        }
        expected_admin = {
            "apps/admin/e2e/admin-gacha-master-edit.spec.ts",
            "apps/admin/src/app/gachas/[gachaPublicCode]/edit/page.tsx",
        }
        self.assertEqual(policy_gate.MIG_061R_V2_CATALOG_FILES, expected_catalog)
        self.assertTrue(expected_catalog.issubset(policy_gate.V2_CATALOG_REQUIRED_FILES))
        self.assertEqual(policy_gate.MIG_061R_ADMIN_SKELETON_FILES, expected_admin)
        self.assertTrue(expected_admin.issubset(policy_gate.ADMIN_SKELETON_FILES))
        self.assertFalse(any("*" in path for path in expected_catalog | expected_admin))

    def test_mig_061q_page_path_registration_is_exact(self):
        expected_content = {
            "apps/api/database/migrations-v2/2026_08_22_000035_add_v2_page_management.php",
            "apps/api/tests/V2/AdminPageManagementTest.php",
        }
        expected_admin = {
            "apps/admin/e2e/admin-page-management.spec.ts",
            "apps/admin/src/app/settings/pages/[pagePublicId]/page.tsx",
            "apps/admin/src/app/settings/pages/new/page.tsx",
            "apps/admin/src/components/pages/page-management-workspace.tsx",
            "apps/admin/test/admin-page-management.test.tsx",
        }
        self.assertEqual(policy_gate.MIG_061Q_V2_CONTENT_FILES, expected_content)
        self.assertTrue(expected_content.issubset(policy_gate.V2_CONTENT_CONTACT_REQUIRED_FILES))
        self.assertEqual(policy_gate.MIG_061Q_ADMIN_SKELETON_FILES, expected_admin)
        self.assertTrue(expected_admin.issubset(policy_gate.ADMIN_SKELETON_FILES))
        self.assertFalse(any("*" in path for path in expected_content | expected_admin))

    def test_mig_061p_banner_path_registration_is_exact(self):
        expected_content = {
            "apps/api/database/migrations-v2/2026_08_21_000034_add_v2_banner_management.php",
            "apps/api/tests/V2/AdminBannerManagementTest.php",
        }
        expected_admin = {
            "apps/admin/e2e/admin-banner-management.spec.ts",
            "apps/admin/src/components/banners/banner-management-workspace.tsx",
            "apps/admin/test/admin-banner-management.test.tsx",
        }

        self.assertEqual(policy_gate.MIG_061P_V2_CONTENT_FILES, expected_content)
        self.assertTrue(expected_content.issubset(policy_gate.V2_CONTENT_CONTACT_REQUIRED_FILES))
        self.assertEqual(policy_gate.MIG_061P_ADMIN_SKELETON_FILES, expected_admin)
        self.assertTrue(expected_admin.issubset(policy_gate.ADMIN_SKELETON_FILES))
        self.assertFalse(any("*" in path for path in expected_content | expected_admin))

    def test_mig_061o_contact_path_registration_is_exact(self):
        expected_content = {
            "apps/api/tests/V2/AdminContactManagementTest.php",
        }
        expected_admin = {
            "apps/admin/e2e/admin-contact-management.spec.ts",
            "apps/admin/src/app/contacts/[contactPublicId]/page.tsx",
            "apps/admin/src/components/contacts/contact-management-workspace.tsx",
            "apps/admin/test/admin-contact-management.test.tsx",
        }

        self.assertTrue(
            expected_content.issubset(policy_gate.V2_CONTENT_CONTACT_REQUIRED_FILES)
        )
        self.assertEqual(policy_gate.MIG_061O_ADMIN_SKELETON_FILES, expected_admin)
        self.assertTrue(expected_admin.issubset(policy_gate.ADMIN_SKELETON_FILES))
        self.assertFalse(any("*" in path for path in expected_content | expected_admin))
        api_dockerfile = (ROOT / "infra/docker/backend/Dockerfile").read_text(
            encoding="utf-8"
        )
        self.assertIn("linux-libc-dev=6.1.195-1", api_dockerfile)
        self.assertNotIn("linux-libc-dev=6.1.194-1", api_dockerfile)
        self.assertNotIn("linux-libc-dev=6.1.187-1", api_dockerfile)
        self.assertNotIn("linux-libc-dev=6.1.180-1", api_dockerfile)
        self.assertNotIn("linux-libc-dev=6.1.177-1", api_dockerfile)

    def test_mig_061n_announcement_path_registration_is_exact(self):
        expected_content = {
            "apps/api/tests/V2/AdminAnnouncementManagementTest.php",
        }
        expected_admin = {
            "apps/admin/e2e/admin-announcement-management.spec.ts",
            "apps/admin/src/app/announcements/[announcementPublicId]/page.tsx",
            "apps/admin/src/components/announcements/announcement-management-workspace.tsx",
            "apps/admin/test/admin-announcement-management.test.tsx",
        }

        self.assertTrue(
            expected_content.issubset(policy_gate.V2_CONTENT_CONTACT_REQUIRED_FILES)
        )
        self.assertEqual(policy_gate.MIG_061N_ADMIN_SKELETON_FILES, expected_admin)
        self.assertTrue(expected_admin.issubset(policy_gate.ADMIN_SKELETON_FILES))
        self.assertFalse(any("*" in path for path in expected_content | expected_admin))

    def test_mig_061m_profit_simulation_path_registration_is_exact(self):
        expected_admin = {
            "apps/admin/e2e/admin-gacha-profit-simulation.spec.ts",
            "apps/admin/src/components/catalog/catalog-gacha-profit-simulation.tsx",
            "apps/admin/src/lib/catalog/gacha-profit-simulation.ts",
            "apps/admin/test/catalog-gacha-profit-simulation.test.tsx",
        }

        self.assertEqual(policy_gate.MIG_061M_ADMIN_SKELETON_FILES, expected_admin)
        self.assertTrue(expected_admin.issubset(policy_gate.ADMIN_SKELETON_FILES))
        self.assertFalse(any("*" in path for path in expected_admin))
        self._validate_admin_with_published_release(policy_gate.ADMIN_SKELETON_FILES)
        source = (
            ROOT / "apps/admin/src/components/catalog/catalog-gacha-profit-simulation.tsx"
        ).read_text(encoding="utf-8")
        self.assertEqual(source.count("cost_price"), 1)
        self.assertIn("入力内容と結果は保存されません", source)

    def test_mig_061l_usage_history_path_registration_is_exact(self):
        expected_catalog = {
            "apps/api/tests/V2/AdminGachaUsageHistoryTest.php",
        }
        expected_admin = {
            "apps/admin/e2e/admin-gacha-usage-history.spec.ts",
            "apps/admin/src/components/catalog/catalog-gacha-usage-history.tsx",
            "apps/admin/test/catalog-gacha-usage-history.test.tsx",
        }

        self.assertEqual(policy_gate.MIG_061L_V2_CATALOG_FILES, expected_catalog)
        self.assertTrue(expected_catalog.issubset(policy_gate.V2_CATALOG_REQUIRED_FILES))
        self.assertEqual(policy_gate.MIG_061L_ADMIN_SKELETON_FILES, expected_admin)
        self.assertTrue(expected_admin.issubset(policy_gate.ADMIN_SKELETON_FILES))
        self.assertFalse(any("*" in path for path in expected_catalog | expected_admin))
        source = (ROOT / "scripts/ci/policy_gate.py").read_text(encoding="utf-8")
        self.assertIn('"/catalog/gachas/{gacha_id}/history": {"get"}', source)
        self.assertIn(
            '"/catalog/gachas/{gacha_id}/history/{draw_request_id}": {"get"}',
            source,
        )
        self.assertNotIn('"/catalog/gachas/{gacha_id}/history": {"post"}', source)

    def test_mig_061k_rank_prize_path_registration_is_exact(self):
        expected_catalog = {
            "apps/api/database/migrations-v2/2026_08_20_000033_add_v2_gacha_rank_prize_management.php",
            "apps/api/tests/V2/AdminGachaRankPrizeManagementTest.php",
        }
        expected_admin = {
            "apps/admin/src/components/catalog/catalog-gacha-rank-prize-manager.tsx",
            "apps/admin/test/catalog-gacha-rank-prize.test.tsx",
        }

        self.assertEqual(policy_gate.MIG_061K_V2_CATALOG_FILES, expected_catalog)
        self.assertTrue(expected_catalog.issubset(policy_gate.V2_CATALOG_REQUIRED_FILES))
        self.assertEqual(policy_gate.MIG_061K_ADMIN_SKELETON_FILES, expected_admin)
        self.assertTrue(expected_admin.issubset(policy_gate.ADMIN_SKELETON_FILES))
        self.assertFalse(any("*" in path for path in expected_catalog | expected_admin))

    def test_mig_061k_cost_price_is_limited_to_draft_gacha_prizes(self):
        self._validate_admin_with_published_release(policy_gate.ADMIN_SKELETON_FILES)
        policy_gate.validate_v2_catalog_boundary(
            ROOT, policy_gate.V2_CATALOG_REQUIRED_FILES
        )

        generic_prize = json.loads(
            (ROOT / "openapi/bundled/admin.openapi.json").read_text(
                encoding="utf-8"
            )
        )["components"]["schemas"]["AdminCatalogPrize"]
        self.assertNotIn("cost_price", generic_prize["properties"])

    def test_mig_061i_catalog_path_registration_is_exact(self):
        expected_catalog = {
            "apps/api/database/migrations-v2/2026_08_19_000032_add_v2_gacha_core_management_fields.php",
        }

        self.assertEqual(policy_gate.MIG_061I_V2_CATALOG_FILES, expected_catalog)
        self.assertTrue(expected_catalog.issubset(policy_gate.V2_CATALOG_REQUIRED_FILES))
        self.assertFalse(any("*" in path for path in expected_catalog))

    def test_mig_061h_path_registration_is_exact(self):
        expected_point = {
            "apps/api/app/Domain/Point/Exceptions/V2AdminPointAdjustmentException.php",
            "apps/api/app/Domain/Point/Services/V2AdminPointAdjustmentService.php",
            "apps/api/app/Http/Controllers/V2/V2AdminUserPointAdjustmentController.php",
            "apps/api/tests/Unit/V2AdminPointAdjustmentServiceTest.php",
            "apps/api/tests/V2/AdminUserPointAdjustmentApiTest.php",
            "apps/api/tests/V2/ZAdminUserPointAdjustmentConcurrencyTest.php",
        }
        expected_admin = {
            "apps/admin/e2e/admin-user-point-adjustment.spec.ts",
            "apps/admin/src/components/users/admin-user-point-adjustment-modal.tsx",
            "apps/admin/test/admin-user-point-adjustment.test.tsx",
        }

        self.assertEqual(policy_gate.MIG_061H_V2_POINT_FILES, expected_point)
        self.assertTrue(expected_point.issubset(policy_gate.V2_POINT_REQUIRED_FILES))
        self.assertEqual(policy_gate.MIG_061H_ADMIN_SKELETON_FILES, expected_admin)
        self.assertTrue(expected_admin.issubset(policy_gate.ADMIN_SKELETON_FILES))
        self.assertFalse(any("*" in path for path in expected_point | expected_admin))

    def test_mig_061g_path_registration_is_exact(self):
        expected_identity = {
            "apps/api/app/Domain/Identity/Exceptions/V2AdminUserReadException.php",
            "apps/api/app/Domain/Identity/Services/V2AdminUserReadService.php",
            "apps/api/app/Http/Controllers/V2/V2AdminUserController.php",
            "apps/api/database/migrations-v2/2026_08_18_000031_add_display_name_to_v2_users.php",
            "apps/api/tests/Unit/V2AdminUserReadServiceTest.php",
            "apps/api/tests/V2/AdminUserReadModelApiTest.php",
            "apps/api/tests/V2/ZAdminUserReadModelPerformanceTest.php",
        }
        expected_admin = {
            "apps/admin/e2e/admin-user-read-model.spec.ts",
            "apps/admin/src/app/users/[userPublicId]/gacha-history/page.tsx",
            "apps/admin/src/app/users/[userPublicId]/page.tsx",
            "apps/admin/src/components/users/admin-user-read-workspace.tsx",
            "apps/admin/src/components/users/use-admin-user-read-model.ts",
            "apps/admin/test/admin-user-read-model.test.tsx",
        }

        self.assertEqual(policy_gate.MIG_061G_V2_IDENTITY_FILES, expected_identity)
        self.assertTrue(expected_identity.issubset(policy_gate.V2_IDENTITY_REQUIRED_FILES))
        self.assertEqual(policy_gate.MIG_061G_ADMIN_SKELETON_FILES, expected_admin)
        self.assertTrue(expected_admin.issubset(policy_gate.ADMIN_SKELETON_FILES))
        self.assertFalse(any("*" in path for path in expected_identity | expected_admin))

    def test_mig_061f_path_registration_is_exact(self):
        expected_reporting = {
            "apps/api/tests/Unit/V2ReportingServiceDashboardAggregationTest.php",
            "apps/api/tests/V2/DashboardSalesAggregationApiTest.php",
            "apps/api/tests/V2/ZDashboardSalesAggregationPerformanceTest.php",
        }
        expected_admin = {
            "apps/admin/src/components/shell/use-dashboard-sales-data.ts",
        }

        self.assertTrue(expected_reporting.issubset(policy_gate.V2_REPORTING_REQUIRED_FILES))
        self.assertEqual(policy_gate.MIG_061F_ADMIN_SKELETON_FILES, expected_admin)
        self.assertTrue(expected_admin.issubset(policy_gate.ADMIN_SKELETON_FILES))
        self.assertFalse(any("*" in path for path in expected_reporting | expected_admin))

    def test_mig_061e_admin_skeleton_registration_is_exact(self):
        expected = {
            "apps/admin/e2e/dashboard-sales-layout.spec.ts",
            "apps/admin/src/components/shell/dashboard-sales-layout.tsx",
            "apps/admin/test/dashboard-sales-layout.test.tsx",
        }

        self.assertEqual(policy_gate.MIG_061E_ADMIN_SKELETON_FILES, expected)
        self.assertTrue(expected.issubset(policy_gate.ADMIN_SKELETON_FILES))
        self.assertFalse(any("*" in path for path in expected))

    def test_mig_084_admin_skeleton_registration_is_exact(self):
        expected = {
            "apps/admin/e2e/admin-payment-history.spec.ts",
            "apps/admin/src/app/payments/page.tsx",
            "apps/admin/src/components/payments/admin-payment-history.tsx",
            "apps/admin/test/admin-payment-history.test.tsx",
        }

        self.assertEqual(policy_gate.MIG_084_ADMIN_SKELETON_FILES, expected)
        self.assertTrue(expected.issubset(policy_gate.ADMIN_SKELETON_FILES))
        self.assertFalse(any("*" in path for path in expected))

    def test_mig_061d_admin_skeleton_registration_is_exact(self):
        expected = {
            "apps/admin/e2e/admin-navigation-hierarchy.spec.ts",
            "apps/admin/src/app/announcements/new/page.tsx",
            "apps/admin/src/app/announcements/page.tsx",
            "apps/admin/src/app/banners/new/page.tsx",
            "apps/admin/src/app/banners/page.tsx",
            "apps/admin/src/app/catalog/gachas/history/page.tsx",
            "apps/admin/src/app/catalog/gachas/new/page.tsx",
            "apps/admin/src/app/catalog/gachas/simulation/page.tsx",
            "apps/admin/src/app/purchase-plans/new/page.tsx",
            "apps/admin/src/app/purchase-plans/page.tsx",
            "apps/admin/src/app/settings/pages/page.tsx",
            "apps/admin/src/app/settings/referral/page.tsx",
            "apps/admin/src/app/users/history/page.tsx",
            "apps/admin/src/app/users/page.tsx",
            "apps/admin/test/admin-navigation-hierarchy.test.tsx",
        }

        self.assertEqual(policy_gate.MIG_061D_ADMIN_SKELETON_FILES, expected)
        self.assertTrue(expected.issubset(policy_gate.ADMIN_SKELETON_FILES))
        self.assertFalse(any("*" in path for path in expected))

    def make_release_foundation(self, root):
        required = set(policy_gate.RELEASE_ARTIFACT_REQUIRED_FILES)
        required.add("package.json")
        for relative in required:
            source = ROOT / relative
            destination = root / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
        return required

    def test_release_artifact_foundation_passes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_release_foundation(root)
            policy_gate.validate_release_artifact_foundation(root, paths)

    def test_storefront_release_governance_rejects_latest_manifest_tamper(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            target = root / "manifests/storefront-contract-releases.json"
            target.parent.mkdir(parents=True)
            value = json.loads(
                (ROOT / "manifests/storefront-contract-releases.json").read_text()
            )
            value["latest_immutable"]["manifest_sha256"] = "0" * 64
            value['candidate'] = None  # Isolate published-history tampering.
            target.write_text(json.dumps(value), encoding="utf-8")
            with self.assertRaisesRegex(
                policy_gate.PolicyFailure, "release governance is invalid"
            ):
                policy_gate.storefront_release_governance(root)

    def test_storefront_release_governance_rejects_latest_package_tamper(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            target = root / "manifests/storefront-contract-releases.json"
            target.parent.mkdir(parents=True)
            value = json.loads(
                (ROOT / "manifests/storefront-contract-releases.json").read_text()
            )
            value["latest_immutable"]["packages"]["@oripa/site-schema"]["sha256"] = "0" * 64
            value['candidate'] = None  # Isolate published-history tampering.
            target.write_text(json.dumps(value), encoding="utf-8")
            with self.assertRaisesRegex(
                policy_gate.PolicyFailure, "release governance is invalid"
            ):
                policy_gate.storefront_release_governance(root)

    def test_storefront_release_governance_accepts_alpha_40_preserving_alpha_34_history(self):
        value = copy.deepcopy(policy_gate.storefront_release_governance(ROOT))
        value['immutable_history'] = [row for row in value['immutable_history']
                                      if int(row['bundle_version'].rsplit('.', 1)[1]) <= 52]
        value['latest_immutable'] = copy.deepcopy(value['immutable_history'][-1])
        value['candidate'] = None  # Exercise historical snapshots independently of a pending release.
        self.assertEqual(value['latest_immutable']['bundle_version'], '2.0.0-alpha.52')
        self.assertFalse(value['latest_immutable']['breaking_change'])
        value['immutable_history'].pop()
        value['latest_immutable'] = copy.deepcopy(value['immutable_history'][-1])
        self.assertEqual(value['latest_immutable']['bundle_version'], '2.0.0-alpha.51')
        self.assertTrue(value['latest_immutable']['breaking_change'])
        self.assertEqual(value['latest_immutable'], value['immutable_history'][-1])
        value['immutable_history'].pop()
        value['latest_immutable'] = copy.deepcopy(value['immutable_history'][-1])
        self.assertEqual(len(value['immutable_history']), 30)
        self.assertEqual(value['latest_immutable']['bundle_version'], '2.0.0-alpha.50')
        self.assertEqual(value['latest_immutable']['source_commit'], '14f7819c72c5908aa6e5778303b87dc4b1202493')
        self.assertEqual(value['latest_immutable']['manifest_sha256'], 'bbf4284afc47d912a13b039b7a3168fc09ae58ace682c005ef46d852e0b9c44a')
        self.assertEqual(value['latest_immutable']['publication']['artifact_id'], 13324454382)
        self.assertFalse(value['latest_immutable']['breaking_change'])
        self.assertEqual(hashlib.sha256(json.dumps(value['immutable_history'][:-1], sort_keys=True, separators=(',', ':')).encode()).hexdigest(), '539cd7ed17b11503408bd4353eda221327aeb3047eefdd7b51a9645183763cb7')
        value['immutable_history'].pop()
        value['latest_immutable'] = copy.deepcopy(value['immutable_history'][-1])
        self.assertIsNone(value['candidate'])
        self.assertEqual(len(value['immutable_history']), 29)
        self.assertEqual(value['latest_immutable']['bundle_version'], '2.0.0-alpha.49')
        self.assertEqual(value['latest_immutable']['source_commit'], '58c79bca49353268f4ee1b2e2047f39afc51fe94')
        self.assertEqual(value['latest_immutable']['manifest_sha256'], '3a893845663a9de6cc07254632f2148c5cac21a58271f3f74c8d09a0d90eb66e')
        self.assertEqual(value['latest_immutable']['publication']['artifact_id'], 13295779119)
        self.assertTrue(value['latest_immutable']['breaking_change'])
        self.assertEqual(hashlib.sha256(json.dumps(value['immutable_history'][:-1], sort_keys=True, separators=(',', ':')).encode()).hexdigest(), 'aa847be369567a4d7ea521e1aa58a3715ed62879e45cc057ab1fa06b74707a44')
        value['immutable_history'].pop()
        value['latest_immutable'] = copy.deepcopy(value['immutable_history'][-1])
        self.assertEqual(len(value['immutable_history']), 28)
        self.assertEqual(value['latest_immutable']['bundle_version'], '2.0.0-alpha.48')
        self.assertEqual(value['latest_immutable']['source_commit'], '6e945df343d3d42ffa844b3b369ca0c171a6bbbe')
        self.assertEqual(value['latest_immutable']['manifest_sha256'], '9affb95def4858a748a5343614dcdf4d8e0ca20705d5d227cc48e976f01df60f')
        self.assertEqual(value['latest_immutable']['publication']['artifact_id'], 12819254428)
        self.assertEqual(hashlib.sha256(json.dumps(value['immutable_history'][:-1], sort_keys=True, separators=(',', ':')).encode()).hexdigest(), '074b827e4a288f06c67091aa737b1c11f648fb2f6929de47b0edb91e384a078c')
        value['immutable_history'].pop()
        value['latest_immutable'] = copy.deepcopy(value['immutable_history'][-1])
        self.assertEqual(len(value['immutable_history']), 27)
        released47 = value['latest_immutable']
        self.assertEqual(released47, value['immutable_history'][-1])
        self.assertEqual(released47['bundle_version'], '2.0.0-alpha.47')
        self.assertEqual(released47['source_commit'], 'c15eea6887c9fd16f3096cfb27ed78b599262c7e')
        self.assertEqual(released47['manifest_sha256'], 'e1d576f61611bfeea4011122736f443cbfd4320e198cb01a73aa5d714a947c5d')
        self.assertEqual(released47['publication']['artifact_id'], 12788389958)
        self.assertEqual(released47['public_openapi']['operation_count'], 90)
        self.assertEqual(released47['handoff_status'], 'released')
        self.assertFalse(released47['breaking_change'])
        history_digest = hashlib.sha256(json.dumps(
            value['immutable_history'][:-1], sort_keys=True, separators=(',', ':'),
        ).encode()).hexdigest()
        self.assertEqual(history_digest, 'da212052ce5b3692bc0de1ad77b2f37c7b75e42797e02029a3d4ffca34e0a0c7')
        value['immutable_history'].pop()
        value['latest_immutable'] = copy.deepcopy(value['immutable_history'][-1])
        self.assertEqual(len(value['immutable_history']), 26)
        released46 = value['latest_immutable']
        self.assertEqual(released46, value['immutable_history'][-1])
        self.assertEqual(released46['bundle_version'], '2.0.0-alpha.46')
        self.assertEqual(released46['source_commit'], '1d2b0d8ff8193d55173f5bf6978a41f3dfebf7ac')
        self.assertEqual(released46['manifest_sha256'], 'a55f578a94af700e68f0cd0d8eed0e18fb3867ec3be5e0ac0c8639a173cf2b26')
        self.assertEqual(released46['publication']['artifact_id'], 12586773046)
        self.assertEqual(released46['handoff_status'], 'released')
        self.assertEqual(released46['release_mode'], 'contract-additive')
        self.assertFalse(released46['breaking_change'])
        self.assertEqual(released46['public_openapi']['version'], '2.0.0-alpha.42')
        self.assertEqual(released46['public_openapi']['operation_count'], 84)
        history_digest = hashlib.sha256(json.dumps(
            value['immutable_history'][:-1], sort_keys=True, separators=(',', ':'),
        ).encode()).hexdigest()
        self.assertEqual(history_digest, 'd77ebee99ed87d04063c38562a6ce9e90be653ab0e871cf743d2cd0c2e0577cb')
        value['immutable_history'].pop()
        value['latest_immutable'] = copy.deepcopy(value['immutable_history'][-1])
        self.assertEqual(len(value['immutable_history']), 25)
        self.assertEqual(value['latest_immutable'], value['immutable_history'][-1])
        released = value['latest_immutable']
        self.assertEqual(released['bundle_version'], '2.0.0-alpha.45')
        self.assertEqual(released['source_commit'], 'c4efbee32a7846bc94f7375d0d5f71779aa0ac77')
        self.assertEqual(released['manifest_sha256'], '0fd03ceb42cf316fc01de0c9757ee20be3bc1242b25cd52bc20870c50c2ce3a5')
        self.assertEqual(released['publication']['artifact_id'], 12031381227)
        self.assertEqual(released['handoff_status'], 'released')
        self.assertEqual(released['release_mode'], 'contract-additive')
        self.assertFalse(released['breaking_change'])
        self.assertEqual(released['public_openapi']['operation_count'], 81)
        value['immutable_history'].pop()
        value['latest_immutable'] = copy.deepcopy(value['immutable_history'][-1])
        released = value['immutable_history'][-1]
        self.assertEqual(released, value['latest_immutable'])
        self.assertEqual(released['bundle_version'], '2.0.0-alpha.44')
        self.assertEqual(released['source_commit'], '8f4c79d2964186f704f14f4ddc2af228bf1047c9')
        self.assertEqual(released['manifest_sha256'], '1b12edfd6ddf54fca221a45cd3be4181861f5b49b3b8eba2f5c5aba45b42c692')
        self.assertEqual(released['publication']['artifact_id'], 11745799489)
        self.assertEqual(released['release_mode'], 'contract-breaking')
        self.assertTrue(released['breaking_change'])
        value['immutable_history'].pop()
        value['latest_immutable'] = copy.deepcopy(value['immutable_history'][-1])
        released = value['latest_immutable']
        self.assertEqual(released['bundle_version'], '2.0.0-alpha.43')
        self.assertEqual(released['handoff_status'], 'released')
        self.assertEqual(released['release_mode'], 'contract-additive')
        self.assertFalse(released['breaking_change'])
        self.assertEqual(released['contract_versions']['public'], '2.0.0-alpha.39')
        self.assertEqual(released['public_openapi']['operation_count'], 78)
        self.assertEqual(released['source_commit'], '0ce41ab473fd5a4fb44773041ae097ffb40b14ce')
        self.assertEqual(released['manifest_sha256'], '1951edf44ef275e3c9bf85ac0ce1417a27bc64e982a607d0a72e49186eb09e74')
        self.assertEqual(released['publication']['artifact_id'], 11349442812)
        self.assertEqual(released['packages']['@oripa/storefront-client']['version'], '2.0.0-alpha.43')
        self.assertEqual(released['packages']['@oripa/storefront-testkit']['version'], '2.0.0-alpha.43')
        value['immutable_history'].pop()
        value['latest_immutable'] = copy.deepcopy(value['immutable_history'][-1])
        self.assertIsNone(value['candidate'])
        released = value['immutable_history'][-1]
        self.assertEqual(released, value['latest_immutable'])
        self.assertEqual(released['bundle_version'], '2.0.0-alpha.42')
        self.assertEqual(released['public_openapi']['operation_count'], 78)
        self.assertEqual(released['source_commit'], '2918db8d960380084fa02009a9de15891e1a9d04')
        self.assertEqual(released['manifest_sha256'], 'dc3ebabd16a52f21b226d55cafeba6ed548f5d15b9f0e9e67557cc341b76b346')
        self.assertEqual(released['publication']['artifact_id'], 11210051800)
        # Exercise the existing predecessor assertions against their historical ledger state.
        value['immutable_history'].pop()
        value['latest_immutable'] = copy.deepcopy(value['immutable_history'][-1])
        value['latest_immutable'] = value['immutable_history'][-2]
        self.assertEqual(value['latest_immutable']['bundle_version'], '2.0.0-alpha.40')
        self.assertEqual(value['latest_immutable']['source_commit'], 'dadf79f3b0b2409a57e41b10a83c7b6570ea3507')
        self.assertEqual(value['latest_immutable']['manifest_sha256'], '5fba7399e21cff0226e9ae43a9a3fa73dc7c61a0716ce00787b0f4b931778a59')
        self.assertEqual(value['latest_immutable']['release_mode'], 'contract-additive')
        self.assertFalse(value['latest_immutable']['breaking_change'])
        self.assertIsNone(value['candidate'])
        self.assertEqual(value['immutable_history'][-1]['bundle_version'], '2.0.0-alpha.41')
        self.assertEqual(value['immutable_history'][-1]['source_commit'], 'e2b30805704ed5b9c3fd54492fb86f8b8549bde5')
        self.assertEqual(value['immutable_history'][-1]['manifest_sha256'], 'b3c7d2a28c0c8332eeea90ac43876245baf4a1e4ce6b7d4f646124212d99f7ee')
        value['immutable_history'].pop()
        self.assertEqual(value['immutable_history'][-2]['bundle_version'], '2.0.0-alpha.39')
        self.assertEqual(value['immutable_history'][-2]['source_commit'], 'be1a8f3f822d23f3251d32e616fb0b2fe422714e')
        self.assertEqual(value['immutable_history'][-2]['manifest_sha256'], '888f90b53caa20e5920f23705f69510fe73b689223c8915503915aaa83432668')
        self.assertEqual(value['immutable_history'][-3]['bundle_version'], '2.0.0-alpha.38')
        self.assertEqual(value['immutable_history'][-3]['source_commit'], 'e16f65504dc5286de2fcd70988b770d1a16d1eaf')
        self.assertEqual(value['immutable_history'][-3]['manifest_sha256'], '585cb98b83f7396b2f1a214c24c039dfadedc6f29667b471aa5902951045ddd1')
        value = copy.deepcopy(value)
        while value['immutable_history'][-1]['bundle_version'] != '2.0.0-alpha.36':
            value['immutable_history'].pop()
        value['latest_immutable'] = value['immutable_history'][-1]
        self.assertEqual(value['latest_immutable']['bundle_version'], '2.0.0-alpha.36')
        self.assertEqual(value['latest_immutable']['source_commit'], 'aa5049f7efa63e9cff67b10d93e768b4006b0c09')
        self.assertEqual(value['latest_immutable']['manifest_sha256'], '101ec49daf4e30bcd2fecd10e3314d96604bd86ea0f6029de4b5fc2bf0a39292')
        self.assertEqual(value['latest_immutable']['release_mode'], 'contract-additive')
        self.assertFalse(value['latest_immutable']['breaking_change'])
        self.assertEqual(value['immutable_history'][-2]['bundle_version'], '2.0.0-alpha.35')
        self.assertEqual(value['immutable_history'][-2]['source_commit'], '7942268281450257dcb76f38c8be8743b1c66be6')
        value = copy.deepcopy(value)
        value['immutable_history'].pop()
        value['immutable_history'].pop()
        value['latest_immutable'] = value['immutable_history'][-1]
        self.assertEqual(value["latest_immutable"]["bundle_version"], "2.0.0-alpha.34")
        self.assertEqual(value["latest_immutable"]["handoff_status"], "released")
        self.assertEqual(value["latest_immutable"]["release_mode"], "contract-breaking")
        self.assertTrue(value["latest_immutable"]["breaking_change"])
        self.assertEqual(value["immutable_history"][-1], value["latest_immutable"])
        self.assertEqual(value["immutable_history"][-3]["bundle_version"], "2.0.0-alpha.32")
        self.assertEqual(value["immutable_history"][-3]["handoff_status"], "retired")
        self.assertEqual(value["latest_immutable"]["source_commit"], "576c35137946e5effcda63d6bf750d5ecc41150f")
        self.assertEqual(value["latest_immutable"]["manifest_sha256"], "42f4bee68b787dac16d07accee1c6154c7cea392c521c41b14461d6b56221464")
        self.assertEqual(value["latest_immutable"]["public_openapi"]["operation_count"], 75)
        self.assertEqual(
            value["latest_immutable"]["publication"],
            {
                "workflow_run_id": 33395772059,
                "workflow_run_attempt": 1,
                "artifact_id": 9759273312,
                "artifact_name": "oripa-storefront-contract-2.0.0-alpha.34",
                "github_digest": "sha256:c6927b367f9d1ad1a5602792873da481405dc8c3d9c1ba12bbca1954c4e4c8fb",
                "sha256sums_sha256": "555ae3637e71a57bff447aa084d21e649b598c878f64766b9f044d1e59f75355",
            },
        )
        self.assertEqual(
            value["latest_immutable"]["contract_versions"],
            {
                "public": "2.0.0-alpha.30",
                "admin": "2.0.0-alpha.30",
                "webhook": "2.0.0-alpha.30",
            },
        )

    def test_storefront_release_governance_rejects_released_public_digest_tamper(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            target = root / "manifests/storefront-contract-releases.json"
            target.parent.mkdir(parents=True)
            value = json.loads(
                (ROOT / "manifests/storefront-contract-releases.json").read_text()
            )
            value["latest_immutable"]["public_openapi"]["sha256"] = "0"
            value['candidate'] = None  # Isolate published-history tampering.
            target.write_text(json.dumps(value), encoding="utf-8")
            with self.assertRaisesRegex(
                policy_gate.PolicyFailure, "release governance is invalid"
            ):
                policy_gate.storefront_release_governance(root)

    def test_release_artifact_floating_base_image_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_release_foundation(root)
            dockerfile = root / "apps/admin/Dockerfile"
            dockerfile.write_text(
                dockerfile.read_text(encoding="utf-8").replace(
                    "node:22.24.0-alpine3.24@sha256:"
                    "c61d3350ca158f233d0089b94230c2225bbad04cf25d7c7b9f7dd1a113ff8a75",
                    "node:latest",
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "digest"):
                policy_gate.validate_release_artifact_foundation(root, paths)

    def test_runtime_os_fixes_are_pinned_per_architecture(self):
        backend = (ROOT / "infra/docker/backend/Dockerfile").read_text(encoding="utf-8")
        self.assertEqual(backend.count("linux-libc-dev=6.1.195-1"), 2)
        for app in ("admin", "agency"):
            dockerfile = (ROOT / "apps" / app / "Dockerfile").read_text(encoding="utf-8")
            with self.subTest(app=app):
                self.assertIn('case "$(apk --print-arch)" in', dockerfile)
                self.assertIn("x86_64) busybox_version=1.37.0-r35 ;;", dockerfile)
                self.assertIn("aarch64) busybox_version=1.37.0-r35 ;;", dockerfile)
                self.assertIn("*) exit 1 ;;", dockerfile)
                for package in ("busybox", "busybox-binsh", "ssl_client"):
                    self.assertIn(f'{package}="$busybox_version"', dockerfile.split())

    def test_release_artifact_unapproved_preview_libc_pin_fails(self):
        for package in (
            "linux-libc-dev=6.1.194-1",
            "linux-libc-dev=6.1.192-3",
            "linux-libc-dev=6.1.192-2",
            "linux-libc-dev=6.1.190-1",
            "linux-libc-dev=6.1.187-1",
            "linux-libc-dev=6.1.180-1",
            "linux-libc-dev=6.1.177-1",
            "linux-libc-dev",
            "",
        ):
            with self.subTest(package=package), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                paths = self.make_release_foundation(root)
                dockerfile = root / "infra/docker/backend/Dockerfile"
                earlier_stages, separator, preview = dockerfile.read_text(encoding="utf-8").partition(" AS preview\n")
                dockerfile.write_text(
                    earlier_stages + separator + preview.replace("linux-libc-dev=6.1.195-1", package),
                    encoding="utf-8",
                )
                with self.assertRaisesRegex(
                    policy_gate.PolicyFailure, "patched multi-stage runtime"
                ):
                    policy_gate.validate_release_artifact_foundation(root, paths)

    def test_php_fastpath_task_id_is_exact(self):
        data = fixture("positive.json")
        task_id = "PHP-STANDARD-FASTPATH-B"
        policy_gate.validate_pr_body(data["pr_body"].replace("GOV-008", task_id), task_id,
                                    data["changed_paths"], data["base_sha"])
        for invalid in (task_id + "A", "PHP-STANDARD-FASTPATH-C", "PHP-STANDARD-FASTPATH-*"):
            with self.subTest(task_id=invalid):
                self.assertIsNone(policy_gate.TASK_ID.fullmatch(invalid))

    def test_php_release_stages_accept_current_recipe(self):
        policy_gate.validate_php_release_stages((ROOT / "infra/docker/backend/Dockerfile").read_text())

    def test_php_release_each_stage_rejects_old_or_unapproved_digest(self):
        original = (ROOT / "infra/docker/backend/Dockerfile").read_text()
        old_digests = {
            "cli": "138a210978c7767ef2a26f499c413fe6de1c13233c9a5068139565c81191b1ac",
            "apache": "25d70665acee86d7231af7bc5464794abd14585f80210f85f22dfb0713ac8ec7",
        }
        for stage, image in policy_gate.PHP_RELEASE_BASES.items():
            kind = "cli" if stage in {"build", "preview"} else "apache"
            for digest in (old_digests[kind], "0" * 64):
                with self.subTest(stage=stage, digest=digest):
                    changed = original.replace(f"FROM {image} AS {stage}\n",
                                               f"FROM php:8.4-{kind}-bookworm@sha256:{digest} AS {stage}\n")
                    self.assertNotEqual(changed, original)
                    with self.assertRaisesRegex(policy_gate.PolicyFailure, "approved digests"):
                        policy_gate.validate_php_release_stages(changed)

    def test_php_release_stage_inventory_cannot_be_removed_renamed_or_extended(self):
        original = (ROOT / "infra/docker/backend/Dockerfile").read_text()
        for stage, image in policy_gate.PHP_RELEASE_BASES.items():
            header = f"FROM {image} AS {stage}\n"
            for changed in (original.replace(header, ""), original.replace(header, header.replace(stage, "unexpected")),
                            original + header):
                with self.subTest(stage=stage), self.assertRaisesRegex(policy_gate.PolicyFailure, "approved digests"):
                    policy_gate.validate_php_release_stages(changed)

    def test_php_release_each_stage_requires_initial_real_version_check(self):
        original = (ROOT / "infra/docker/backend/Dockerfile").read_text()
        check = f"RUN php -r '{policy_gate.PHP_VERSION_CHECK}'"
        for stage, image in policy_gate.PHP_RELEASE_BASES.items():
            prefix = f"FROM {image} AS {stage}\n\n"
            for replacement in ("", "# " + check, check.replace("80428", "80427")):
                changed = original.replace(prefix + check, prefix + replacement)
                with self.subTest(stage=stage, replacement=replacement), self.assertRaisesRegex(
                    policy_gate.PolicyFailure, "initial real-version check"
                ):
                    policy_gate.validate_php_release_stages(changed)

    def test_php_release_composer_checks_cannot_be_skipped(self):
        original = (ROOT / "infra/docker/backend/Dockerfile").read_text()
        guard = policy_gate.PHP_VERSION_CHECK
        artifact = f"php -r '{guard} require \"vendor/autoload.php\";'"
        for stage in ("build", "production-build"):
            start = original.index(f"FROM {policy_gate.PHP_RELEASE_BASES[stage]} AS {stage}\n")
            end = original.index("\nFROM ", start)
            body = original[start:end]
            mutations = (
                body.replace("COPY --from=composer:2@", "COPY --from=php:8.4-cli-bookworm@"),
                body.replace(f"RUN php -r '{guard}' \\\n    && composer install", "RUN composer install"),
                body.replace(artifact, "true"),
                body.replace("composer check-platform-reqs", "composer --version"),
                body.replace("composer install", "composer install --ignore-platform-reqs"),
            )
            for changed_body in mutations:
                self.assertNotEqual(changed_body, body)
                with self.subTest(stage=stage), self.assertRaisesRegex(policy_gate.PolicyFailure, "Composer PHAR"):
                    policy_gate.validate_php_release_stages(original[:start] + changed_body + original[end:])

    def test_php_release_runtime_requires_copied_autoload_check(self):
        original = (ROOT / "infra/docker/backend/Dockerfile").read_text()
        artifact = f"php -r '{policy_gate.PHP_VERSION_CHECK} require \"vendor/autoload.php\";'"
        for stage in ("preview", "production"):
            start = original.index(f"FROM {policy_gate.PHP_RELEASE_BASES[stage]} AS {stage}\n")
            end = original.find("\nFROM ", start)
            end = len(original) if end == -1 else end
            changed = original[:start] + original[start:end].replace(artifact, "true") + original[end:]
            with self.subTest(stage=stage), self.assertRaisesRegex(policy_gate.PolicyFailure, "runtime artifact check"):
                policy_gate.validate_php_release_stages(changed)

    def test_php_release_apache_requires_actual_http_sapi_version_and_cleanup(self):
        original = (ROOT / "infra/docker/backend/Dockerfile").read_text()
        mutations = (
            original.replace('PHP_SAPI !== "apache2handler"', 'false'),
            original.replace('PHP_SAPI !== "apache2handler" || preg_match', 'PHP_SAPI !== "apache2handler" || false && preg_match'),
            original.replace('curl --fail', 'curl'),
            original.replace('test "$response" =', 'test -n'),
            original.replace('rm -f public/.php-runtime-check.php', 'true'),
        )
        for changed in mutations:
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "Apache HTTP"):
                policy_gate.validate_php_release_stages(changed)

    def test_release_artifact_non_standalone_admin_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_release_foundation(root)
            config = root / "apps/admin/next.config.ts"
            config.write_text(
                config.read_text(encoding="utf-8").replace(
                    '  output: "standalone",\n',
                    "",
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "standalone"):
                policy_gate.validate_release_artifact_foundation(root, paths)

    def test_positive_pull_request_fixture_passes(self):
        data = fixture("positive.json")
        policy_gate.validate_pr_body(
            data["pr_body"],
            data["title"],
            data["changed_paths"],
            data["base_sha"],
        )
        policy_gate.validate_workflow_text("fixture.yml", data["workflow"])
        policy_gate.validate_dangerous_paths(data["tracked_paths"])

    def test_ci_preview_libc_task_id_is_exact(self):
        data = fixture("positive.json")
        for task_id, accepted in (
            ("CI-PREVIEW-LIBC-20261018", True),
            ("CI-PREVIEW-LIBC-20261019", False),
            ("CI-PREVIEW-LIBC-20261018-EXTRA", False),
        ):
            with self.subTest(task_id=task_id):
                arguments = (
                    data["pr_body"].replace("GOV-008", task_id),
                    data["title"].replace("GOV-008", task_id),
                    data["changed_paths"],
                    data["base_sha"],
                )
                if accepted:
                    policy_gate.validate_pr_body(*arguments)
                else:
                    with self.assertRaisesRegex(policy_gate.PolicyFailure, "Task ID"):
                        policy_gate.validate_pr_body(*arguments)

    def test_git_lite_pull_request_can_omit_exact_allowed_paths(self):
        data = fixture("positive.json")
        body = data["pr_body"].replace(
            "### Allowed paths\n\n- `scripts/ci/policy_gate.py`\n\n",
            "",
        )
        policy_gate.validate_pr_body(
            body,
            data["title"],
            data["changed_paths"],
            data["base_sha"],
        )

    def test_git_lite_pull_request_can_leave_optional_allowed_paths_empty(self):
        data = fixture("positive.json")
        body = data["pr_body"].replace(
            "- `scripts/ci/policy_gate.py`\n\n### Changed files",
            "<!-- Optional exact scope control. -->\n\n### Changed files",
            1,
        )
        policy_gate.validate_pr_body(
            body,
            data["title"],
            data["changed_paths"],
            data["base_sha"],
        )

    def test_git_lite_selected_exact_allowed_paths_remain_enforced(self):
        data = fixture("positive.json")
        body = data["pr_body"].replace(
            "- `scripts/ci/policy_gate.py`\n\n### Changed files",
            "- `docs/**`\n\n### Changed files",
            1,
        )
        with self.assertRaisesRegex(
            policy_gate.PolicyFailure,
            "outside declared Allowed paths",
        ):
            policy_gate.validate_pr_body(
                body,
                data["title"],
                data["changed_paths"],
                data["base_sha"],
            )

    def test_git_lite_governance_is_current_and_legacy_rules_are_historical(self):
        architecture = ROOT / "docs/architecture"
        governance = (architecture / policy_gate.CURRENT_GOVERNANCE).read_text(
            encoding="utf-8"
        )
        release_gates = (architecture / policy_gate.CURRENT_RELEASE_GATES).read_text(
            encoding="utf-8"
        )
        autonomy = (architecture / policy_gate.CURRENT_GITHUB_AUTONOMY).read_text(
            encoding="utf-8"
        )
        self.assertIn("1 Change = 1 Branch = 1 PR", governance)
        self.assertIn("Migration Allocation Lock", governance)
        self.assertIn("Head tree == Merge tree", governance)
        self.assertIn("content diff 0", governance)
        for conditional_control in (
            "Issue,",
            "dedicated Worktree",
            "Task Policy",
            "Source Lock",
        ):
            self.assertIn(conditional_control, release_gates)
        self.assertIn("conditional controls under", release_gates)
        self.assertIn("Engineering Safety Strict / Git Lite", autonomy)

        current_sources = (
            ROOT / "AGENTS.md",
            ROOT / ".github/pull_request_template.md",
            ROOT / ".github/ISSUE_TEMPLATE/task.yml",
            ROOT / "docs/operations/codex-access/README.md",
            ROOT / "docs/operations/codex-access/repository-access-matrix.md",
            ROOT / "docs/operations/github-rulesets/GOV-005-BASELINE.md",
            ROOT / "docs/operations/deployment/preview-image-build.md",
            architecture / policy_gate.CURRENT_GOVERNANCE,
            architecture / policy_gate.CURRENT_RELEASE_GATES,
            architecture / policy_gate.CURRENT_GITHUB_AUTONOMY,
        )
        legacy_mandates = (
            "Use exactly one Issue, one task branch, one dedicated worktree",
            "One Issue, one Branch, one Worktree and one PR",
            "Changes use one Issue, branch, worktree, PR",
            "Work only in the dedicated task worktree",
            "Task ID, Issue, task branch, worktree, and PR are present",
            "Bind every operation to a root-owned task policy",
        )
        for source in current_sources:
            text = source.read_text(encoding="utf-8")
            for legacy_mandate in legacy_mandates:
                with self.subTest(source=source, legacy_mandate=legacy_mandate):
                    self.assertNotIn(legacy_mandate, text)

        for historical in (
            "V2_CODEX_GIT_CI_GOVERNANCE_FINAL_REV2_2026-07-23.md",
            "V2_RELEASE_GATES_FINAL_REV1_2026-07-23.md",
            "V2_AUTONOMOUS_GITHUB_OPERATIONS_ADR_FINAL_2026-07-23.md",
        ):
            with self.subTest(historical=historical):
                text = (architecture / historical).read_text(encoding="utf-8")
                self.assertIn("SUPERSEDED / HISTORICAL", text)

    def test_contract_lane_task_id_with_multiple_segments_passes(self):
        data = fixture("positive.json")
        body = data["pr_body"].replace("GOV-008", "STORE-SITE-034")
        policy_gate.validate_pr_body(
            body,
            "[STORE-SITE-034] Browser-safe Contact Client Contract",
            data["changed_paths"],
            data["base_sha"],
        )

    def test_existing_task_id_pattern_remains_accepted(self):
        self.assertIsNotNone(policy_gate.TASK_ID.fullmatch("GOV-008"))
        self.assertIsNotNone(policy_gate.TASK_ID.fullmatch("MIG-063B"))

    def test_pre_registration_delivery_alias_is_exact_and_still_bound_to_title(self):
        data = fixture("positive.json")
        task_id = "PREREG-V14-20261016"
        body = data["pr_body"].replace("GOV-008", task_id)
        policy_gate.validate_pr_body(body, "[" + task_id + "] Platform", data["changed_paths"], data["base_sha"])
        for invalid in ["PREREG-V14-20261017", "PREREG-V14", "PREREG-V15-20261016"]:
            with self.subTest(invalid=invalid), self.assertRaises(policy_gate.PolicyFailure):
                policy_gate.validate_pr_body(body.replace(task_id, invalid), invalid, data["changed_paths"], data["base_sha"])
        with self.assertRaises(policy_gate.PolicyFailure):
            policy_gate.validate_pr_body(body, "unrelated title", data["changed_paths"], data["base_sha"])

    def test_malformed_store_site_task_ids_are_rejected(self):
        for task_id in (
            "STORE-SITE",
            "STORE-SITE-",
            "STORE-SITE-ABC",
            "STORE-SITE-034A",
            "STORE-SITE--034",
        ):
            with self.subTest(task_id=task_id):
                self.assertIsNone(policy_gate.TASK_ID.fullmatch(task_id))

    def test_unrelated_store_task_ids_are_rejected(self):
        for task_id in ("STORE-CONTACT-034", "STORE-OTHER-034", "STORE-034-EXTRA"):
            with self.subTest(task_id=task_id):
                self.assertIsNone(policy_gate.TASK_ID.fullmatch(task_id))

    def test_pull_request_scope_sections_stop_at_the_next_heading(self):
        data = fixture("positive.json")
        body = (
            data["pr_body"]
            + "\n## Verification performed\n"
            + "\n- `php artisan test` PASS\n"
        )
        policy_gate.validate_pr_body(
            body,
            data["title"],
            data["changed_paths"],
            data["base_sha"],
        )

    def test_missing_metadata_fixture_fails(self):
        data = fixture("negative_missing_metadata.json")
        with self.assertRaisesRegex(policy_gate.PolicyFailure, "Risk"):
            policy_gate.validate_pr_body(
                data["pr_body"],
                data["title"],
                data["changed_paths"],
                data["base_sha"],
            )

    def test_floating_action_fixture_fails(self):
        data = fixture("negative_floating_action.json")
        with self.assertRaisesRegex(policy_gate.PolicyFailure, "full SHA"):
            policy_gate.validate_workflow_text("fixture.yml", data["workflow"])

    def test_secret_path_fixture_fails(self):
        data = fixture("negative_secret_path.json")
        with self.assertRaisesRegex(policy_gate.PolicyFailure, "dangerous tracked"):
            policy_gate.validate_dangerous_paths(data["tracked_paths"])

    def test_declared_directory_prefix_allows_nested_path(self):
        self.assertTrue(
            policy_gate.declared_path_allowed(
                "apps/api/app/Models/User.php",
                ["apps/api/**"],
            )
        )
        self.assertFalse(
            policy_gate.declared_path_allowed(
                "legacy/v1-frontend/src/app/page.tsx",
                ["apps/api/**"],
            )
        )

    def test_codeql_job_can_upload_security_events(self):
        workflow = """\
permissions:
  contents: read
concurrency:
  group: codeql
jobs:
  analyze:
    timeout-minutes: 30
    permissions:
      contents: read
      security-events: write
    steps:
      - uses: github/codeql-action/analyze@e4fba868fa4b1b91e1fdab776edc8cfbe6e9fb81 # v4
"""
        policy_gate.validate_workflow_text(".github/workflows/codeql.yml", workflow)

    def test_non_codeql_security_events_write_fails(self):
        workflow = """\
permissions:
  contents: read
concurrency:
  group: unsafe
jobs:
  analyze:
    timeout-minutes: 30
    permissions:
      contents: read
      security-events: write
    steps:
      - uses: actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683 # v4.2.2
"""
        with self.assertRaisesRegex(policy_gate.PolicyFailure, "write workflow permission"):
            policy_gate.validate_workflow_text(".github/workflows/unsafe.yml", workflow)

    def test_preview_image_pipeline_uses_pinned_amd64_artifacts_and_host_guards(self):
        policy_gate.validate_preview_image_pipeline(
            ROOT,
            set(policy_gate.tracked_paths(ROOT))
            | policy_gate.PREVIEW_IMAGE_PIPELINE_REQUIRED_FILES,
        )

    def test_storefront_contract_publication_has_exact_main_and_readback_guards(self):
        policy_gate.validate_storefront_contract_publication(
            ROOT,
            set(policy_gate.tracked_paths(ROOT))
            | policy_gate.STOREFRONT_CONTRACT_PUBLICATION_REQUIRED_FILES,
        )

    def test_storefront_contract_publication_rejects_non_main_authority(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for relative in policy_gate.STOREFRONT_CONTRACT_PUBLICATION_REQUIRED_FILES:
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(
                    (ROOT / relative).read_text(encoding="utf-8"), encoding="utf-8"
                )
            workflow = (
                root / ".github/workflows/storefront-contract-artifact-publish.yml"
            )
            workflow.write_text(
                workflow.read_text(encoding="utf-8").replace(
                    'test "$WORKFLOW_REF" = "refs/heads/main"',
                    'test "$WORKFLOW_REF" = "refs/heads/feature"',
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(
                policy_gate.PolicyFailure,
                "publication workflow boundary missing",
            ):
                policy_gate.validate_storefront_contract_publication(
                    root,
                    policy_gate.STOREFRONT_CONTRACT_PUBLICATION_REQUIRED_FILES,
                )

    def test_storefront_contract_publication_rejects_image_build_scope(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for relative in policy_gate.STOREFRONT_CONTRACT_PUBLICATION_REQUIRED_FILES:
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(
                    (ROOT / relative).read_text(encoding="utf-8"), encoding="utf-8"
                )
            workflow = (
                root / ".github/workflows/storefront-contract-artifact-publish.yml"
            )
            workflow.write_text(
                workflow.read_text(encoding="utf-8") + "\n# docker build\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(
                policy_gate.PolicyFailure,
                "publication responsibility is too broad",
            ):
                policy_gate.validate_storefront_contract_publication(
                    root,
                    policy_gate.STOREFRONT_CONTRACT_PUBLICATION_REQUIRED_FILES,
                )

    def test_preview_workflow_cannot_regain_contract_publication(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for relative in policy_gate.STOREFRONT_CONTRACT_PUBLICATION_REQUIRED_FILES:
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(
                    (ROOT / relative).read_text(encoding="utf-8"), encoding="utf-8"
                )
            preview = root / ".github/workflows/preview-image-build.yml"
            preview.write_text(
                preview.read_text(encoding="utf-8")
                + "\n# storefront_contract_artifact.py build\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(
                policy_gate.PolicyFailure,
                "must not publish Storefront contract artifacts",
            ):
                policy_gate.validate_storefront_contract_publication(
                    root,
                    policy_gate.STOREFRONT_CONTRACT_PUBLICATION_REQUIRED_FILES,
                )

    def test_storefront_publication_requires_duplicate_version_guard(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for relative in policy_gate.STOREFRONT_CONTRACT_PUBLICATION_REQUIRED_FILES:
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(
                    (ROOT / relative).read_text(encoding="utf-8"), encoding="utf-8"
                )
            helper = root / "scripts/release/storefront_contract_publication.py"
            helper.write_text(
                helper.read_text(encoding="utf-8").replace(
                    "immutable_artifact_version_already_exists",
                    "immutable_version_check_removed",
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(
                policy_gate.PolicyFailure,
                "publication authority missing",
            ):
                policy_gate.validate_storefront_contract_publication(
                    root,
                    policy_gate.STOREFRONT_CONTRACT_PUBLICATION_REQUIRED_FILES,
                )

    def test_preview_image_pipeline_rejects_production_host_build_helper(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for relative in policy_gate.PREVIEW_IMAGE_PIPELINE_REQUIRED_FILES:
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(
                    (ROOT / relative).read_text(encoding="utf-8"), encoding="utf-8"
                )
            helper = root / "scripts/ops/preview_image_artifact.py"
            helper.write_text(helper.read_text() + "\n# docker build\n")
            with self.assertRaisesRegex(
                policy_gate.PolicyFailure, "may only load verified images"
            ):
                policy_gate.validate_preview_image_pipeline(
                    root, policy_gate.PREVIEW_IMAGE_PIPELINE_REQUIRED_FILES
                )

    def test_preview_image_pipeline_rejects_arm64_runner_regression(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for relative in policy_gate.PREVIEW_IMAGE_PIPELINE_REQUIRED_FILES:
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(
                    (ROOT / relative).read_text(encoding="utf-8"), encoding="utf-8"
                )
            workflow = root / ".github/workflows/preview-image-build.yml"
            workflow.write_text(
                workflow.read_text().replace(
                    "runs-on: ubuntu-24.04", "runs-on: ubuntu-24.04-arm"
                )
            )
            with self.assertRaisesRegex(
                policy_gate.PolicyFailure, "GitHub-hosted x64 runner"
            ):
                policy_gate.validate_preview_image_pipeline(
                    root, policy_gate.PREVIEW_IMAGE_PIPELINE_REQUIRED_FILES
                )

    def test_preview_image_pipeline_requires_api_only_input_guard(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for relative in policy_gate.PREVIEW_IMAGE_PIPELINE_REQUIRED_FILES:
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(
                    (ROOT / relative).read_text(encoding="utf-8"), encoding="utf-8"
                )
            workflow = root / ".github/workflows/preview-image-build.yml"
            workflow.write_text(
                workflow.read_text().replace(
                    'image_mode not in {"normal", "api-only", "agency"}', "False"
                )
            )
            with self.assertRaisesRegex(
                policy_gate.PolicyFailure, "Preview image workflow boundary missing"
            ):
                policy_gate.validate_preview_image_pipeline(
                    root, policy_gate.PREVIEW_IMAGE_PIPELINE_REQUIRED_FILES
                )

    def test_preview_image_pipeline_requires_admin_build_inside_normal_guard(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for relative in policy_gate.PREVIEW_IMAGE_PIPELINE_REQUIRED_FILES:
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(
                    (ROOT / relative).read_text(encoding="utf-8"), encoding="utf-8"
                )
            workflow = root / ".github/workflows/preview-image-build.yml"
            workflow.write_text(
                workflow.read_text().replace(
                    'if [[ "$INPUT_IMAGE_MODE" == "normal" || "$INPUT_IMAGE_MODE" == "agency" ]]; then',
                    'if [[ "$INPUT_IMAGE_MODE" == "api-only" ]]; then',
                )
            )
            with self.assertRaisesRegex(
                policy_gate.PolicyFailure,
                "Preview image workflow boundary missing|normal-mode only",
            ):
                policy_gate.validate_preview_image_pipeline(
                    root, policy_gate.PREVIEW_IMAGE_PIPELINE_REQUIRED_FILES
                )

    def test_preview_image_pipeline_rejects_container_specific_api_upstream(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for relative in policy_gate.PREVIEW_IMAGE_PIPELINE_REQUIRED_FILES:
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(
                    (ROOT / relative).read_text(encoding="utf-8"), encoding="utf-8"
                )
            canonicalizer = root / "scripts/ops/preview_fincode_nginx.py"
            canonicalizer.write_text(
                canonicalizer.read_text(encoding="utf-8").replace(
                    'STABLE_API_UPSTREAM = "http://127.0.0.1:8611"',
                    'STABLE_API_UPSTREAM = "http://192.168.61.2:8000"',
                ),
                encoding="utf-8",
            )

            with self.assertRaisesRegex(
                policy_gate.PolicyFailure,
                "stable upstream boundary missing|"
                "container-specific upstream prohibited",
            ):
                policy_gate.validate_preview_image_pipeline(
                    root, policy_gate.PREVIEW_IMAGE_PIPELINE_REQUIRED_FILES
                )

    def test_preview_image_pipeline_requires_live_storefront_server_profile(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for relative in policy_gate.PREVIEW_IMAGE_PIPELINE_REQUIRED_FILES:
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(
                    (ROOT / relative).read_text(encoding="utf-8"), encoding="utf-8"
                )
            canonicalizer = root / "scripts/ops/preview_fincode_nginx.py"
            canonicalizer.write_text(
                canonicalizer.read_text(encoding="utf-8").replace(
                    'LIVE_SERVER_NAME = "luxe-pack.biz"',
                    'LIVE_SERVER_NAME = "support.luxe-pack.biz"',
                ),
                encoding="utf-8",
            )

            with self.assertRaisesRegex(
                policy_gate.PolicyFailure,
                "Preview API stable upstream boundary missing",
            ):
                policy_gate.validate_preview_image_pipeline(
                    root, policy_gate.PREVIEW_IMAGE_PIPELINE_REQUIRED_FILES
                )

    def test_preview_image_pipeline_rejects_live_runbook_container_upstream(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for relative in policy_gate.PREVIEW_IMAGE_PIPELINE_REQUIRED_FILES:
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(
                    (ROOT / relative).read_text(encoding="utf-8"), encoding="utf-8"
                )
            runbook = (
                root
                / "docs/operations/deployment/luxe-pack-storefront-api-upstream.md"
            )
            runbook.write_text(
                runbook.read_text(encoding="utf-8").replace(
                    "http://127.0.0.1:8611", "http://192.168.61.2:8000"
                ),
                encoding="utf-8",
            )

            with self.assertRaisesRegex(
                policy_gate.PolicyFailure,
                "stable activation boundary missing|container-specific upstream prohibited",
            ):
                policy_gate.validate_preview_image_pipeline(
                    root, policy_gate.PREVIEW_IMAGE_PIPELINE_REQUIRED_FILES
                )

    def test_preview_image_pipeline_requires_same_origin_api_acceptance(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for relative in policy_gate.PREVIEW_IMAGE_PIPELINE_REQUIRED_FILES:
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(
                    (ROOT / relative).read_text(encoding="utf-8"), encoding="utf-8"
                )
            runbook = root / "docs/operations/deployment/preview-image-build.md"
            runbook.write_text(
                runbook.read_text(encoding="utf-8").replace(
                    "https://test.luxe-pack.biz/api/v2/point-products", ""
                ),
                encoding="utf-8",
            )

            with self.assertRaisesRegex(
                policy_gate.PolicyFailure,
                "Preview API-only same-origin acceptance missing",
            ):
                policy_gate.validate_preview_image_pipeline(
                    root, policy_gate.PREVIEW_IMAGE_PIPELINE_REQUIRED_FILES
                )

    def test_preview_image_pipeline_requires_live_same_origin_api_acceptance(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for relative in policy_gate.PREVIEW_IMAGE_PIPELINE_REQUIRED_FILES:
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(
                    (ROOT / relative).read_text(encoding="utf-8"), encoding="utf-8"
                )
            runbook = root / "docs/operations/deployment/preview-image-build.md"
            runbook.write_text(
                runbook.read_text(encoding="utf-8").replace(
                    "https://luxe-pack.biz/api/v2/point-products", ""
                ),
                encoding="utf-8",
            )

            with self.assertRaisesRegex(
                policy_gate.PolicyFailure,
                "Preview API-only same-origin acceptance missing",
            ):
                policy_gate.validate_preview_image_pipeline(
                    root, policy_gate.PREVIEW_IMAGE_PIPELINE_REQUIRED_FILES
                )

    def test_dependency_review_allowlist_matches_exact_security_baseline(self):
        policy_gate.validate_dependency_review_allowlist(ROOT)

    def test_event_driven_dependency_schema_and_allowlist_stay_fail_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            baseline_path = root / ".ci/baselines/dependency-advisories.json"
            baseline_path.parent.mkdir(parents=True)
            workflow = root / ".github/workflows/dependency-review.yml"
            workflow.parent.mkdir(parents=True)
            workflow.write_text("allow-ghsas: GHSA-1234-5678-9abc\n", encoding="utf-8")
            baseline = json.loads((ROOT / ".ci/baselines/dependency-advisories.json").read_text())
            baseline_path.write_text(json.dumps(baseline), encoding="utf-8")
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "must exactly match"):
                policy_gate.validate_dependency_review_allowlist(root)
            baseline["pnpm"] = [{"advisory_id": "GHSA-1234-5678-9abc", "severity": "high"}]
            baseline_path.write_text(json.dumps(baseline), encoding="utf-8")
            policy_gate.validate_dependency_review_allowlist(root)
            for key, value in (("schema_version", "1.0"), ("management", None), ("pnpm", None)):
                with self.subTest(key=key), self.assertRaises(policy_gate.PolicyFailure):
                    baseline_path.write_text(json.dumps({**baseline, key: value}), encoding="utf-8")
                    policy_gate.validate_dependency_review_allowlist(root)

    def make_v2_database_boundary(self, root):
        migration = root / "apps/api/database/migrations/2026_01_01_000000_v1.php"
        migration.parent.mkdir(parents=True, exist_ok=True)
        migration.write_text("<?php return 'v1';\n", encoding="utf-8")
        v2_root = root / "apps/api/database/migrations-v2"
        v2_root.mkdir(parents=True)
        (v2_root / "README.md").write_text(
            "scripts/db/v2_database.py uses apps/api/database/migrations-v2 "
            "instead of apps/api/database/migrations in non-Production.\n",
            encoding="utf-8",
        )
        count, checksum = policy_gate.migration_content_set(
            root, "apps/api/database/migrations"
        )
        baseline = root / ".ci/baselines/v1-migrations.json"
        baseline.parent.mkdir(parents=True)
        baseline.write_text(
            json.dumps(
                {
                    "schema_version": "1.0",
                    "path": "apps/api/database/migrations",
                    "file_count": count,
                    "content_sha256_set": checksum,
                }
            ),
            encoding="utf-8",
        )
        compose = root / "docker-compose.v2.yml"
        compose.write_text(
            """# This is never a Production deployment.
services:
  api:
    environment:
      DB_DATABASE: ${V2_DB_DATABASE:?required}
      DB_USERNAME: ${V2_DB_USERNAME:?required}
      DB_PASSWORD: ${V2_DB_PASSWORD:?required}
      REDIS_PASSWORD: ${V2_REDIS_PASSWORD:?required}
      V2_AUDIT_HMAC_KEY: ${V2_AUDIT_HMAC_KEY:?required}
      V2_PII_CORRELATION_KEY: ${V2_PII_CORRELATION_KEY:?required}
      MAIL_MAILER: ${MAIL_MAILER:-array}
    networks:
      - v2_private
  identity-mail-worker:
    build:
      context: .
      dockerfile: infra/docker/backend/Dockerfile
    profiles:
      - identity-mail
    command: php artisan v2:identity:work-mail-outbox
    networks:
      - v2_private
      - v2_api_egress
  admin:
    image: admin
    networks:
      - v2_private
  postgres:
    image: postgres:17-alpine
    volumes:
      - v2_postgres:/var/lib/postgresql/data
    networks:
      - v2_private
  redis:
    image: redis:7-alpine
    volumes:
      - v2_redis:/data
    networks:
      - v2_private
networks:
  v2_private:
    internal: true
  v2_api_egress:
    driver: bridge
    ipam:
      config:
        - subnet: ${V2_API_EGRESS_SUBNET:-192.168.62.0/28}
volumes:
  v2_postgres:
  v2_redis:
""",
            encoding="utf-8",
        )
        runner = root / "scripts/db/v2_database.py"
        runner.parent.mkdir(parents=True)
        runner.write_text(
            """
MIGRATION_PATH = "apps/api/database/migrations-v2"
V1_MIGRATION_PATH = "apps/api/database/migrations"
# Production or unexpected environment is prohibited
# V1 Compose Project is prohibited
# V1 Migration Path is prohibited
# Unexpected Database or Redis Host
# "V2_AUDIT_HMAC_KEY"
# V2 Audit HMAC key
# "V2_PII_CORRELATION_KEY"
# V2 PII correlation key
# Database and Redis Host Ports are prohibited
# Refusing to remove an unscoped Volume
""",
            encoding="utf-8",
        )
        for relative in (
            "docs/operations/database/README.md",
            "scripts/db/README.md",
            "tests/db/test_v2_database.py",
        ):
            path = root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("fixture\n", encoding="utf-8")
        workflow = root / ".github/workflows/platform-ci.yml"
        workflow.parent.mkdir(parents=True)
        workflow.write_text(
            """
php apps/api/artisan migrate --path=database/migrations
python3 -m unittest discover -s tests/db -p 'test_*.py'
python3 scripts/db/v2_database.py smoke \\
  --migration-path apps/api/database/migrations-v2
""",
            encoding="utf-8",
        )
        paths = set(policy_gate.V2_DATABASE_REQUIRED_FILES)
        paths.update(
            {
                "apps/api/database/migrations/2026_01_01_000000_v1.php",
                ".github/workflows/platform-ci.yml",
            }
        )
        return paths

    def test_v2_database_boundary_passes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_v2_database_boundary(root)
            policy_gate.validate_v2_database_boundary(root, paths)

    def test_v1_migration_change_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_v2_database_boundary(root)
            migration = next((root / "apps/api/database/migrations").glob("*.php"))
            migration.write_text("<?php return 'changed';\n", encoding="utf-8")
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "checksum"):
                policy_gate.validate_v2_database_boundary(root, paths)

    def test_v2_database_host_port_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_v2_database_boundary(root)
            compose = root / "docker-compose.v2.yml"
            compose.write_text(
                compose.read_text(encoding="utf-8").replace(
                    "    volumes:\n      - v2_postgres",
                    "    ports:\n      - 5432:5432\n    volumes:\n      - v2_postgres",
                    1,
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "Host Port"):
                policy_gate.validate_v2_database_boundary(root, paths)

    def test_v2_database_api_egress_is_required(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_v2_database_boundary(root)
            compose = root / "docker-compose.v2.yml"
            compose.write_text(
                compose.read_text(encoding="utf-8").replace(
                    "  v2_api_egress:\n"
                    "    driver: bridge\n"
                    "    ipam:\n"
                    "      config:\n"
                    "        - subnet: ${V2_API_EGRESS_SUBNET:-192.168.62.0/28}\n",
                    "",
                    1,
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "missing v2_api_egress"):
                policy_gate.validate_v2_database_boundary(root, paths)

    def test_v2_database_api_create_phase_egress_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_v2_database_boundary(root)
            compose = root / "docker-compose.v2.yml"
            compose.write_text(
                compose.read_text(encoding="utf-8").replace(
                    "  identity-mail-worker:\n",
                    "      - v2_api_egress\n  identity-mail-worker:\n",
                    1,
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "api.*prohibited"):
                policy_gate.validate_v2_database_boundary(root, paths)

    def test_v2_database_postgres_api_egress_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_v2_database_boundary(root)
            compose = root / "docker-compose.v2.yml"
            compose.write_text(
                compose.read_text(encoding="utf-8").replace(
                    "  redis:\n",
                    "      - v2_api_egress\n  redis:\n",
                    1,
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "postgres.*prohibited"):
                policy_gate.validate_v2_database_boundary(root, paths)

    def test_v2_identity_mail_worker_egress_is_required(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_v2_database_boundary(root)
            compose = root / "docker-compose.v2.yml"
            compose.write_text(
                compose.read_text(encoding="utf-8").replace(
                    "      - v2_private\n      - v2_api_egress\n  admin:\n",
                    "      - v2_private\n  admin:\n",
                    1,
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "worker.*missing"):
                policy_gate.validate_v2_database_boundary(root, paths)

    def test_v2_identity_mail_worker_profile_is_required(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_v2_database_boundary(root)
            compose = root / "docker-compose.v2.yml"
            compose.write_text(
                compose.read_text(encoding="utf-8").replace(
                    "    profiles:\n      - identity-mail\n",
                    "",
                    1,
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "worker.*missing"):
                policy_gate.validate_v2_database_boundary(root, paths)

    def test_v2_identity_mail_worker_host_port_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_v2_database_boundary(root)
            compose = root / "docker-compose.v2.yml"
            compose.write_text(
                compose.read_text(encoding="utf-8").replace(
                    "    networks:\n      - v2_private\n      - v2_api_egress\n  admin:\n",
                    "    ports:\n      - 127.0.0.1:9000:9000\n"
                    "    networks:\n      - v2_private\n      - v2_api_egress\n  admin:\n",
                    1,
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "Host Port"):
                policy_gate.validate_v2_database_boundary(root, paths)

    def test_v2_database_admin_api_egress_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_v2_database_boundary(root)
            compose = root / "docker-compose.v2.yml"
            compose.write_text(
                compose.read_text(encoding="utf-8").replace(
                    "  postgres:\n",
                    "      - v2_api_egress\n  postgres:\n",
                    1,
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "admin.*prohibited"):
                policy_gate.validate_v2_database_boundary(root, paths)

    def test_v2_database_private_network_must_remain_internal(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_v2_database_boundary(root)
            compose = root / "docker-compose.v2.yml"
            compose.write_text(
                compose.read_text(encoding="utf-8").replace(
                    "    internal: true", "    internal: false", 1
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "missing internal: true"):
                policy_gate.validate_v2_database_boundary(root, paths)

    def test_v2_database_api_egress_must_not_be_internal(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_v2_database_boundary(root)
            compose = root / "docker-compose.v2.yml"
            compose.write_text(
                compose.read_text(encoding="utf-8").replace(
                    "  v2_api_egress:\n    driver: bridge",
                    "  v2_api_egress:\n    driver: bridge\n    internal: true",
                    1,
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "egress.*invalid"):
                policy_gate.validate_v2_database_boundary(root, paths)

    def test_v2_database_shared_volume_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_v2_database_boundary(root)
            compose = root / "docker-compose.v2.yml"
            compose.write_text(
                compose.read_text(encoding="utf-8").replace(
                    "v2_postgres", "oripa_postgres_data"
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "missing|prohibited"):
                policy_gate.validate_v2_database_boundary(root, paths)

    def test_v2_database_tenant_id_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_v2_database_boundary(root)
            compose = root / "docker-compose.v2.yml"
            compose.write_text(
                compose.read_text(encoding="utf-8") + "\n# tenant_id\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "tenant_id"):
                policy_gate.validate_v2_database_boundary(root, paths)

    def copy_v2_identity_boundary(self, root):
        paths = set(policy_gate.V2_IDENTITY_REQUIRED_FILES)
        supporting = {
            "apps/api/config/auth.php",
            "apps/api/composer.json",
            "apps/api/composer.lock",
            ".github/workflows/platform-ci.yml",
            "openapi/bundled/public.openapi.json",
            "openapi/bundled/admin.openapi.json",
            "apps/api/routes/admin.php",
            "scripts/db/v2_database.py",
            "apps/api/database/migrations-v2/2026_07_24_000005_create_v2_audit_outbox_foundation.php",
            "apps/api/database/migrations-v2/2026_07_24_000006_create_v2_point_model_foundation.php",
            "apps/api/database/migrations-v2/2026_07_25_000007_create_v2_payment_model_foundation.php",
            "apps/api/database/migrations-v2/2026_07_28_000008_create_v2_catalog_probability_foundation.php",
            "apps/api/database/migrations-v2/2026_07_29_000009_create_v2_draw_vertical_slice.php",
            "apps/api/database/migrations-v2/2026_07_30_000010_create_v2_prize_shipping_vertical_slice.php",
            "apps/api/database/migrations-v2/2026_07_31_000011_create_v2_qa_draw_vertical_slice.php",
            "apps/api/database/migrations-v2/2026_08_01_000012_create_v2_reporting_export_foundation.php",
            "apps/api/database/migrations-v2/2026_08_02_000013_create_v2_content_contact_vertical_slice.php",
            "apps/api/database/migrations-v2/2026_08_03_000014_create_v2_password_reset_sms_verification.php",
            "apps/api/database/migrations-v2/2026_08_04_000015_create_v2_external_identity_google_oidc.php",
            "apps/api/database/migrations-v2/2026_08_05_000016_add_v2_catalog_master_mutation_foundation.php",
            "apps/api/database/migrations-v2/2026_08_06_000017_add_v2_catalog_prize_asset_mutation_foundation.php",
            "apps/api/database/migrations-v2/2026_08_07_000018_add_line_external_identity_provider.php",
            "apps/api/database/migrations-v2/2026_08_07_000019_create_line_messaging_follow_foundation.php",
            "apps/api/database/migrations-v2/2026_08_07_000020_add_line_friend_reward_enabled.php",
            "apps/api/database/migrations-v2/2026_08_08_000021_add_v2_gacha_draft_management.php",
            "apps/api/database/migrations-v2/2026_08_09_000022_add_v2_probability_draft_management.php",
            "apps/api/database/migrations-v2/2026_08_10_000023_protect_v2_published_probability_relations.php",
            "apps/api/database/migrations-v2/2026_08_11_000024_guard_v2_gacha_probability_selection.php",
            "apps/api/database/migrations-v2/2026_08_12_000025_add_v2_gacha_immediate_publish_activation.php",
            "apps/api/database/migrations-v2/2026_08_13_000026_create_v2_gacha_publish_schedules.php",
            "apps/api/database/migrations-v2/2026_08_14_000027_add_v2_gacha_sales_pause.php",
            "apps/api/database/migrations-v2/2026_08_15_000028_add_v2_gacha_public_deactivation.php",
            "apps/api/database/migrations-v2/2026_08_16_000029_add_v2_qa_plan_management.php",
            "apps/api/database/migrations-v2/2026_08_18_000031_add_display_name_to_v2_users.php",
            "apps/api/database/migrations-v2/2026_08_19_000032_add_v2_gacha_core_management_fields.php",
            "apps/api/database/migrations-v2/2026_08_20_000033_add_v2_gacha_rank_prize_management.php",
            "apps/api/database/migrations-v2/2026_08_21_000034_add_v2_banner_management.php",
            "apps/api/database/migrations-v2/2026_08_22_000035_add_v2_page_management.php",
            "apps/api/database/migrations-v2/2026_08_23_000036_add_v2_gacha_external_public_code.php",
            "apps/api/database/migrations-v2/2026_08_24_000037_create_v2_referral_point_settings.php",
            "apps/api/database/migrations-v2/2026_08_25_000038_add_v2_point_purchase_management.php",
            "apps/api/database/migrations-v2/2026_08_26_000039_add_v2_line_settings_management.php",
            "apps/api/database/migrations-v2/2026_08_27_000040_update_v2_session_timeout_constraints.php",
            "apps/api/database/migrations-v2/2026_08_28_000041_create_v2_user_tag_management.php",
            "apps/api/database/migrations-v2/2026_08_28_000042_normalize_v2_user_tag_check_constraint.php",
            "apps/api/database/migrations-v2/2026_08_29_000043_add_v2_point_purchase_plan_target_tag.php",
            "apps/api/database/migrations-v2/2026_08_30_000044_add_v2_gacha_registration_eligibility_and_management_state.php",
            "apps/api/database/migrations-v2/2026_08_31_000045_add_v2_gacha_allowed_draw_counts.php",
            "apps/api/database/migrations-v2/2026_09_01_000046_allow_v2_partial_remaining_draw_execution.php",
            "apps/api/database/migrations-v2/2026_09_02_000047_add_v2_user_state_revision.php",
            "apps/api/database/migrations-v2/2026_09_03_000048_add_v2_gacha_prize_ownership_snapshots.php",
            "apps/api/database/migrations-v2/2026_09_04_000049_integrate_v2_qa_test_user_guarantees.php",
            "apps/api/database/migrations-v2/2026_09_05_000050_add_v2_static_page_footer_visibility.php",
            "apps/api/database/migrations-v2/2026_09_06_000051_add_v2_banner_top_presentation.php",
            "apps/api/database/migrations-v2/2026_09_07_000052_add_v2_gacha_lifecycle_presentation.php",
            "apps/api/database/migrations-v2/2026_09_08_000053_operational_gacha_inventory.php",
            "apps/api/database/migrations-v2/2026_09_09_000054_add_v2_coin_expiry_core.php",
            "apps/api/database/migrations-v2/2026_09_10_000055_add_v2_limited_bonus_domain_core.php",
            "apps/api/database/migrations-v2/2026_09_11_000056_allow_v2_published_category_tag_presentation_edits.php",
            "apps/api/database/migrations-v2/2026_09_12_000057_scope_v2_gacha_rank_codes.php",
            "apps/api/database/migrations-v2/2026_09_12_000060_reconcile_preview_gacha_capacity.php",
            "apps/api/database/migrations-v2/2026_09_13_000058_canonicalize_v2_gacha_lifecycle_inventory_capacity.php",
            "apps/api/database/migrations-v2/2026_09_14_000059_internalize_v2_canonical_probability_publish.php",
            "apps/api/database/migrations-v2/2026_09_15_000061_allow_v2_gacha_unpublished_draft_restore.php",
            "apps/api/database/migrations-v2/2026_09_16_000062_allow_v2_direct_terminal_gacha_deactivation.php",
            "apps/api/database/migrations-v2/2026_09_18_000064_add_v2_mail_templates.php",
            "apps/api/database/migrations-v2/2026_09_21_000065_add_fincode_payment_backend_core.php",
            "apps/api/database/migrations-v2/2026_09_23_000067_add_fincode_card_registration_3ds_authority.php",
            "apps/api/database/migrations-v2/2026_09_24_000068_add_v2_account_security.php",
            "apps/api/database/migrations-v2/2026_09_25_000069_create_v2_canonical_rank_domain.php",
            "apps/api/database/migrations-v2/2026_09_26_000070_normalize_v2_rank_master_status_check.php",
            "apps/api/database/migrations-v2/2026_09_27_000071_add_v2_sms_delivery_lifecycle.php",
            "apps/api/database/migrations-v2/2026_09_28_000072_relax_v2_sms_otp_ttl_ceiling.php",
            "apps/api/database/migrations-v2/2026_09_29_000073_create_v2_agency_foundation.php",
        }
        for relative in paths | supporting:
            source = ROOT / relative
            destination = root / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
        return paths | supporting

    def test_v2_identity_boundary_passes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_identity_boundary(root)
            policy_gate.validate_v2_identity_boundary(root, paths)

    def test_v2_identity_oidc_jwt_resolved_version_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_identity_boundary(root)
            lock_path = root / "apps/api/composer.lock"
            lock = json.loads(lock_path.read_text(encoding="utf-8"))
            for package in lock["packages"]:
                if package.get("name") == "firebase/php-jwt":
                    package["version"] = "7.1.1"
            lock_path.write_text(json.dumps(lock), encoding="utf-8")
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "exactly v7.1.0"):
                policy_gate.validate_v2_identity_boundary(root, paths)

    def test_v2_identity_missing_admin_guard_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_identity_boundary(root)
            auth = root / "apps/api/config/auth.php"
            auth.write_text(
                auth.read_text(encoding="utf-8").replace("'v2_admin'", "'removed'"),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "Auth separation"):
                policy_gate.validate_v2_identity_boundary(root, paths)

    def test_v2_identity_tenant_id_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_identity_boundary(root)
            migration = (
                root
                / "apps/api/database/migrations-v2/"
                "2026_07_24_000001_create_v2_identity_accounts.php"
            )
            migration.write_text(
                migration.read_text(encoding="utf-8") + "\n// tenant_id\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "tenant_id"):
                policy_gate.validate_v2_identity_boundary(root, paths)

    def copy_v2_audit_outbox_boundary(self, root):
        paths = set(policy_gate.V2_AUDIT_OUTBOX_REQUIRED_FILES)
        supporting = {
            "apps/api/app/Providers/V2AuthorizationServiceProvider.php",
            "docker-compose.v2.yml",
            "scripts/db/v2_database.py",
        }
        for relative in paths | supporting:
            source = ROOT / relative
            destination = root / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
        return paths | supporting

    def test_v2_audit_outbox_boundary_passes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_audit_outbox_boundary(root)
            policy_gate.validate_v2_audit_outbox_boundary(root, paths)

    def test_v2_audit_outbox_boundary_rejects_outbox_email_binding(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_audit_outbox_boundary(root)
            provider = root / "apps/api/app/Providers/V2AuthorizationServiceProvider.php"
            provider.write_text(
                provider.read_text(encoding="utf-8").replace(
                    "V2MailEmailVerificationNotifier::class",
                    "V2OutboxEmailVerificationNotifier::class",
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "direct email"):
                policy_gate.validate_v2_audit_outbox_boundary(root, paths)

    def test_v2_audit_outbox_missing_hmac_boundary_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_audit_outbox_boundary(root)
            compose = root / "docker-compose.v2.yml"
            compose.write_text(
                compose.read_text(encoding="utf-8").replace(
                    "V2_AUDIT_HMAC_KEY", "REMOVED_AUDIT_KEY"
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "HMAC"):
                policy_gate.validate_v2_audit_outbox_boundary(root, paths)

    def test_v2_audit_outbox_mutation_guard_missing_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_audit_outbox_boundary(root)
            migration = (
                root
                / "apps/api/database/migrations-v2/"
                "2026_07_24_000005_create_v2_audit_outbox_foundation.php"
            )
            migration.write_text(
                migration.read_text(encoding="utf-8").replace(
                    "BEFORE TRUNCATE", "REMOVED TRUNCATE GUARD"
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "BEFORE TRUNCATE"):
                policy_gate.validate_v2_audit_outbox_boundary(root, paths)

    def copy_v2_point_boundary(self, root):
        paths = set(policy_gate.V2_POINT_REQUIRED_FILES)
        supporting = {
            "apps/api/app/Domain/Identity/Services/V2PermissionAuthorizer.php",
        }
        for relative in paths | supporting:
            source = ROOT / relative
            destination = root / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
        return paths | supporting

    def test_v2_point_boundary_passes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_point_boundary(root)
            policy_gate.validate_v2_point_boundary(root, paths)

    def test_v2_point_snapshot_requires_exclusive_offset_aware_cutoff(self):
        for replacement in (
            "where('occurred_at', '<=', V2DatabaseTimestamp::format($cutoff))",
            "where('occurred_at', '<', $cutoff)",
        ):
            with self.subTest(replacement=replacement), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                paths = self.copy_v2_point_boundary(root)
                snapshot = root / "apps/api/app/Domain/Point/Services/V2PointSnapshotService.php"
                snapshot.write_text(
                    snapshot.read_text(encoding="utf-8").replace(
                        "where('occurred_at', '<', V2DatabaseTimestamp::format($cutoff))",
                        replacement,
                    ),
                    encoding="utf-8",
                )
                with self.assertRaisesRegex(policy_gate.PolicyFailure, "snapshot boundary"):
                    policy_gate.validate_v2_point_boundary(root, paths)

    def test_v2_point_skip_locked_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_point_boundary(root)
            service = (
                root / "apps/api/app/Domain/Point/Services/V2PointService.php"
            )
            service.write_text(
                service.read_text(encoding="utf-8") + "\n// SKIP LOCKED\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "SKIP LOCKED"):
                policy_gate.validate_v2_point_boundary(root, paths)

    def test_v2_point_paid_grant_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_point_boundary(root)
            service = (
                root / "apps/api/app/Domain/Point/Services/V2PointService.php"
            )
            service.write_text(
                service.read_text(encoding="utf-8") + "\n// grantPaid\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "paid Point grant"):
                policy_gate.validate_v2_point_boundary(root, paths)

    def test_v2_coin_expiry_null_grant_guard_is_required(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_point_boundary(root)
            migration = (
                root
                / "apps/api/database/migrations-v2/"
                "2026_09_09_000054_add_v2_coin_expiry_core.php"
            )
            migration.write_text(
                migration.read_text(encoding="utf-8").replace(
                    "point_lots_new_expiry_guard",
                    "REMOVED_POINT_LOT_EXPIRY_GUARD",
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "expiry_guard"):
                policy_gate.validate_v2_point_boundary(root, paths)

    def test_v2_coin_expiry_fefo_nulls_last_is_required(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_point_boundary(root)
            service = root / "apps/api/app/Domain/Point/Services/V2PointService.php"
            service.write_text(
                service.read_text(encoding="utf-8").replace(
                    "orderByRaw('expire_at ASC NULLS LAST')",
                    "orderBy('expire_at')",
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "NULLS LAST"):
                policy_gate.validate_v2_point_boundary(root, paths)

    def copy_v2_payment_boundary(self, root):
        paths = set(policy_gate.V2_PAYMENT_REQUIRED_FILES)
        for relative in paths:
            source = ROOT / relative
            destination = root / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
        return paths

    def test_v2_payment_boundary_passes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_payment_boundary(root)
            policy_gate.validate_v2_payment_boundary(root, paths)

    def test_v2_payment_card_registration_authority_backfill_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_payment_boundary(root)
            migration = (
                root
                / "apps/api/database/migrations-v2/"
                "2026_09_23_000067_add_fincode_card_registration_3ds_authority.php"
            )
            migration.write_text(
                migration.read_text(encoding="utf-8")
                + "\n<?php DB::statement(\"UPDATE fincode_cards SET registration_assurance = 'three_d_secure_2'\");\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "must not backfill"):
                policy_gate.validate_v2_payment_boundary(root, paths)

    def test_v2_payment_fincode_canonical_classifier_is_required(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_payment_boundary(root)
            classifier = (
                root
                / "apps/api/app/Domain/Payment/V2/Services/"
                "V2FincodeCanonicalStatusClassifier.php"
            )
            classifier.write_text(
                classifier.read_text(encoding="utf-8").replace(
                    "EC0091310A3",
                    "REMOVED_TERMINAL_FAILURE_CODE",
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(
                policy_gate.PolicyFailure,
                "canonical classifier missing EC0091310A3",
            ):
                policy_gate.validate_v2_payment_boundary(root, paths)

    def test_v2_payment_fincode_webhook_must_use_canonical_classifier(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_payment_boundary(root)
            webhook = (
                root
                / "apps/api/app/Domain/Payment/V2/Services/"
                "V2FincodeWebhookService.php"
            )
            webhook.write_text(
                webhook.read_text(encoding="utf-8").replace(
                    "statusClassifier->classify",
                    "REMOVED_CANONICAL_CLASSIFICATION",
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(
                policy_gate.PolicyFailure,
                "Webhook service missing statusClassifier->classify",
            ):
                policy_gate.validate_v2_payment_boundary(root, paths)

    def test_v2_payment_tenant_id_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_payment_boundary(root)
            migration = (
                root
                / "apps/api/database/migrations-v2/"
                "2026_07_25_000007_create_v2_payment_model_foundation.php"
            )
            migration.write_text(
                migration.read_text(encoding="utf-8") + "\n// tenant_id\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "tenant_id"):
                policy_gate.validate_v2_payment_boundary(root, paths)

    def test_v2_payment_common_expiry_policy_is_required(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_payment_boundary(root)
            service = (
                root
                / "apps/api/app/Domain/Payment/V2/Services/V2PaymentService.php"
            )
            service.write_text(
                service.read_text(encoding="utf-8").replace(
                    "expiresAt($grantedAt)",
                    "REMOVED_COMMON_EXPIRY_POLICY",
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "expiresAt|missing"):
                policy_gate.validate_v2_payment_boundary(root, paths)

    def test_v2_payment_canonical_provider_time_is_required(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_payment_boundary(root)
            service = (
                root
                / "apps/api/app/Domain/Payment/V2/Services/V2PaymentService.php"
            )
            service.write_text(
                service.read_text(encoding="utf-8").replace(
                    "PROVIDER_OCCURRED_AT_REQUIRED",
                    "REMOVED_CANONICAL_PROVIDER_TIME",
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "provider|missing"):
                policy_gate.validate_v2_payment_boundary(root, paths)

    def copy_v2_catalog_boundary(self, root):
        paths = set(policy_gate.V2_CATALOG_REQUIRED_FILES)
        for relative in paths:
            source = ROOT / relative
            destination = root / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
        lifecycle_test = Path(
            "apps/api/tests/V2/GachaLifecyclePresentationTest.php"
        )
        lifecycle_destination = root / lifecycle_test
        lifecycle_destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / lifecycle_test, lifecycle_destination)
        workflow = root / ".github/workflows/platform-ci.yml"
        workflow.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / ".github/workflows/platform-ci.yml", workflow)
        paths.add(".github/workflows/platform-ci.yml")
        return paths

    def test_v2_catalog_boundary_passes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_catalog_boundary(root)
            policy_gate.validate_v2_catalog_boundary(root, paths)

    def test_f4_only_exact_draft_prize_delete_is_registered(self):
        approved = "/catalog/gachas/{gacha_id}/versions/{gacha_version_id}/prizes/{prize_id}"
        for target, method in [(approved, "post"), ("/catalog/prizes/{catalog_resource_id}", "delete"),
                               (approved + "/other", "delete")]:
            with self.subTest(target=target, method=method), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                paths = self.copy_v2_catalog_boundary(root)
                bundle = root / "openapi/bundled/admin.openapi.json"
                contract = json.loads(bundle.read_text())
                contract["paths"].setdefault(target, {})[method] = contract["paths"][approved]["delete"]
                bundle.write_text(json.dumps(contract))
                with self.assertRaisesRegex(policy_gate.PolicyFailure, "prohibited mutation"):
                    policy_gate.validate_v2_catalog_boundary(root, paths)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_catalog_boundary(root)
            bundle = root / "openapi/bundled/admin.openapi.json"
            contract = json.loads(bundle.read_text())
            contract["paths"][approved]["delete"]["description"] = "storage_identifier"
            bundle.write_text(json.dumps(contract))
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "storage_identifier"):
                policy_gate.validate_v2_catalog_boundary(root, paths)

    def test_rank_video_set_only_exact_put_is_registered(self):
        approved = "/catalog/gachas/{gacha_id}/ranks/{rank_id}/videos"
        for target, method in [(approved, "post"), (approved, "delete"), (approved + "/other", "put")]:
            with self.subTest(target=target, method=method), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                paths = self.copy_v2_catalog_boundary(root)
                policy_gate.validate_v2_catalog_boundary(root, paths)
                bundle = root / "openapi/bundled/admin.openapi.json"
                contract = json.loads(bundle.read_text())
                contract["paths"].setdefault(target, {})[method] = contract["paths"][approved]["put"]
                bundle.write_text(json.dumps(contract))
                with self.assertRaisesRegex(policy_gate.PolicyFailure, "prohibited mutation"):
                    policy_gate.validate_v2_catalog_boundary(root, paths)

    def test_prize_display_patch_rejects_accounting_fields(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_catalog_boundary(root)
            bundle = root / "openapi/bundled/admin.openapi.json"
            contract = json.loads(bundle.read_text())
            contract["components"]["schemas"]["AdminPrizeDisplayPatch"]["properties"]["exchange_points"] = {"type": "integer"}
            bundle.write_text(json.dumps(contract))
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "exceeds its approved scope"):
                policy_gate.validate_v2_catalog_boundary(root, paths)

    def test_v2_catalog_scheduled_worker_mutation_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_catalog_boundary(root)
            worker = (
                root
                / "apps/api/app/Domain/Catalog/Services/"
                "V2ScheduledGachaPublishWorker.php"
            )
            worker.write_text(
                worker.read_text(encoding="utf-8")
                + "\n<?php DB::table('catalog_gachas')->forceDelete();\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "prohibited forceDelete"):
                policy_gate.validate_v2_catalog_boundary(root, paths)

    def test_v2_catalog_tenant_id_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_catalog_boundary(root)
            migration = (
                root
                / "apps/api/database/migrations-v2/"
                "2026_07_28_000008_create_v2_catalog_probability_foundation.php"
            )
            migration.write_text(
                migration.read_text(encoding="utf-8") + "\n// tenant_id\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "tenant_id"):
                policy_gate.validate_v2_catalog_boundary(root, paths)

    def test_v2_catalog_no_prize_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_catalog_boundary(root)
            migration = (
                root
                / "apps/api/database/migrations-v2/"
                "2026_07_28_000008_create_v2_catalog_probability_foundation.php"
            )
            migration.write_text(
                migration.read_text(encoding="utf-8") + "\n// no_prize\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "no_prize"):
                policy_gate.validate_v2_catalog_boundary(root, paths)

    def test_v2_catalog_public_probability_leak_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_catalog_boundary(root)
            bundle = root / "openapi/bundled/public.openapi.json"
            document = json.loads(bundle.read_text(encoding="utf-8"))
            document["components"]["schemas"]["GachaDetail"]["properties"][
                "individual_ppm"
            ] = {"type": "integer"}
            bundle.write_text(json.dumps(document), encoding="utf-8")
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "individual_ppm"):
                policy_gate.validate_v2_catalog_boundary(root, paths)

    def test_v2_admin_catalog_physical_delete_contract_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_catalog_boundary(root)
            bundle = root / "openapi/bundled/admin.openapi.json"
            document = json.loads(bundle.read_text(encoding="utf-8"))
            document["paths"]["/catalog/prizes/{catalog_resource_id}"]["delete"] = {
                "operationId": "deleteAdminCatalogPrize"
            }
            bundle.write_text(json.dumps(document), encoding="utf-8")
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "prohibited"):
                policy_gate.validate_v2_catalog_boundary(root, paths)

    def test_v2_catalog_physical_asset_delete_fails_without_cross_statement_false_positive(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_catalog_boundary(root)
            service = (
                root
                / "apps/api/app/Domain/Catalog/Services/"
                "V2CatalogMasterMutationService.php"
            )
            service.write_text(
                service.read_text(encoding="utf-8")
                + "\n<?php DB::table('catalog_presentation_assets')"
                + "->where('id', 1)->delete();\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(
                policy_gate.PolicyFailure,
                "physically deletes catalog_presentation_assets",
            ):
                policy_gate.validate_v2_catalog_boundary(root, paths)

    def test_v2_admin_gacha_unpublish_contract_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_catalog_boundary(root)
            bundle = root / "openapi/bundled/admin.openapi.json"
            document = json.loads(bundle.read_text(encoding="utf-8"))
            document["paths"][
                "/catalog/gachas/{gacha_id}/versions/{gacha_version_id}/unpublish"
            ] = {
                "post": {
                    "operationId": "unpublishAdminGachaVersion",
                }
            }
            bundle.write_text(json.dumps(document), encoding="utf-8")
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "prohibited"):
                policy_gate.validate_v2_catalog_boundary(root, paths)

    def test_v2_admin_catalog_storage_identifier_leak_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_catalog_boundary(root)
            bundle = root / "openapi/bundled/admin.openapi.json"
            document = json.loads(bundle.read_text(encoding="utf-8"))
            document["components"]["schemas"]["AdminCatalogPresentationAsset"][
                "properties"
            ]["storage_identifier"] = {"type": "string"}
            bundle.write_text(json.dumps(document), encoding="utf-8")
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "storage_identifier"):
                policy_gate.validate_v2_catalog_boundary(root, paths)

    def copy_v2_draw_boundary(self, root):
        paths = set(policy_gate.V2_DRAW_REQUIRED_FILES)
        supporting = {
            ".github/workflows/platform-ci.yml",
        }
        for relative in paths | supporting:
            source = ROOT / relative
            destination = root / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
        return paths | supporting

    def test_v2_draw_boundary_passes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_draw_boundary(root)
            policy_gate.validate_v2_draw_boundary(root, paths)

    def test_v2_draw_tenant_id_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_draw_boundary(root)
            migration = (
                root
                / "apps/api/database/migrations-v2/"
                "2026_07_29_000009_create_v2_draw_vertical_slice.php"
            )
            migration.write_text(
                migration.read_text(encoding="utf-8") + "\n// tenant_id\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "tenant_id"):
                policy_gate.validate_v2_draw_boundary(root, paths)

    def test_v2_draw_public_internal_field_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_draw_boundary(root)
            bundle = root / "openapi/bundled/public.openapi.json"
            document = json.loads(bundle.read_text(encoding="utf-8"))
            document["components"]["schemas"]["DrawResponse"]["properties"][
                "random_value"
            ] = {"type": "integer"}
            bundle.write_text(json.dumps(document), encoding="utf-8")
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "random_value"):
                policy_gate.validate_v2_draw_boundary(root, paths)

    def test_v2_draw_legacy_probability_selection_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_draw_boundary(root)
            service = root / "apps/api/app/Domain/Draw/Services/V2DrawService.php"
            service.write_text(
                service.read_text(encoding="utf-8")
                + "\n// catalog_probability_entries\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "legacy selection"):
                policy_gate.validate_v2_draw_boundary(root, paths)

    def test_v2_draw_direct_point_back_selection_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_draw_boundary(root)
            service = root / "apps/api/app/Domain/Draw/Services/V2DrawService.php"
            service.write_text(
                service.read_text(encoding="utf-8")
                + "\n// grantDrawPointBackBatch(\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "legacy selection"):
                policy_gate.validate_v2_draw_boundary(root, paths)

    def test_v2_draw_fixed_ppm_random_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_draw_boundary(root)
            service = root / "apps/api/app/Domain/Draw/Services/V2DrawService.php"
            service.write_text(
                service.read_text(encoding="utf-8").replace(
                    "random->integer(1, $totalWeight)",
                    "random->integer(0, 999_999)",
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "integer"):
                policy_gate.validate_v2_draw_boundary(root, paths)

    def test_v2_draw_canonical_inventory_snapshot_fails_when_bypassed(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_draw_boundary(root)
            service = root / "apps/api/app/Domain/Draw/Services/V2DrawService.php"
            service.write_text(
                service.read_text(encoding="utf-8").replace(
                    "$remainingCount = $this->remainingInventory($inventories)",
                    "$remainingCount = 0",
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "remainingCount"):
                policy_gate.validate_v2_draw_boundary(root, paths)

    def test_v2_draw_transaction_idempotency_boundary_fails_when_removed(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_draw_boundary(root)
            service = root / "apps/api/app/Domain/Draw/Services/V2DrawService.php"
            service.write_text(
                service.read_text(encoding="utf-8").replace(
                    "$this->idempotency->complete",
                    "$this->idempotency->discard",
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "idempotency"):
                policy_gate.validate_v2_draw_boundary(root, paths)

    def copy_v2_prize_shipping_boundary(self, root):
        paths = set(policy_gate.V2_PRIZE_SHIPPING_REQUIRED_FILES)
        supporting = {
            ".github/workflows/platform-ci.yml",
        }
        for relative in paths | supporting:
            source = ROOT / relative
            destination = root / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
        return paths | supporting

    def test_v2_prize_shipping_boundary_passes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_prize_shipping_boundary(root)
            policy_gate.validate_v2_prize_shipping_boundary(root, paths)

    def test_v2_prize_shipping_plain_pii_column_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_prize_shipping_boundary(root)
            migration = (
                root
                / "apps/api/database/migrations-v2/"
                "2026_07_30_000010_create_v2_prize_shipping_vertical_slice.php"
            )
            migration.write_text(
                migration.read_text(encoding="utf-8")
                + "\n// $table->string('recipient_name');\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "recipient_name"):
                policy_gate.validate_v2_prize_shipping_boundary(root, paths)

    def test_v2_prize_shipping_public_ciphertext_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_prize_shipping_boundary(root)
            bundle = root / "openapi/bundled/public.openapi.json"
            document = json.loads(bundle.read_text(encoding="utf-8"))
            document["components"]["schemas"]["ShippingAddress"]["properties"] = {
                "recipient_name_ciphertext": {"type": "string"}
            }
            bundle.write_text(json.dumps(document), encoding="utf-8")
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "ciphertext"):
                policy_gate.validate_v2_prize_shipping_boundary(root, paths)

    def copy_v2_qa_draw_boundary(self, root):
        paths = set(policy_gate.V2_QA_DRAW_REQUIRED_FILES)
        supporting = {
            ".github/workflows/platform-ci.yml",
            "apps/api/app/Domain/Draw/Services/V2DrawService.php",
            "apps/api/app/Domain/Identity/Services/V2PermissionAuthorizer.php",
            "openapi/bundled/public.openapi.json",
            "scripts/db/v2_database.py",
        }
        for relative in paths | supporting:
            source = ROOT / relative
            destination = root / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
        return paths | supporting

    def test_v2_qa_draw_boundary_passes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_qa_draw_boundary(root)
            policy_gate.validate_v2_qa_draw_boundary(root, paths)

    def test_v2_qa_draw_inventory_first_lock_order_fails_when_reversed(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_qa_draw_boundary(root)
            draw = root / "apps/api/app/Domain/Draw/Services/V2DrawService.php"
            draw.write_text(
                draw.read_text(encoding="utf-8").replace(
                    "$inventories = $this->lockInventories($state);",
                    "$inventories = collect();",
                    1,
                )
                + "\n// $this->lockInventories($state);\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "lock order"):
                policy_gate.validate_v2_qa_draw_boundary(root, paths)

    def test_v2_qa_draw_session_permission_boundary_cannot_be_removed(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_qa_draw_boundary(root)
            authorizer = (
                root
                / "apps/api/app/Domain/Identity/Services/"
                "V2AdminFreshMfaAuthorizer.php"
            )
            authorizer.write_text(
                authorizer.read_text(encoding="utf-8").replace(
                    "permissions->allows",
                    "disabledPermissionCheck",
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(
                policy_gate.PolicyFailure,
                "Session/Permission Authorizer",
            ):
                policy_gate.validate_v2_qa_draw_boundary(root, paths)

    def test_v2_qa_draw_password_reauthentication_cannot_be_restored(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_qa_draw_boundary(root)
            service = (
                root
                / "apps/api/app/Domain/Identity/Services/"
                "V2AdminReauthenticationService.php"
            )
            service.write_text(
                service.read_text(encoding="utf-8").replace(
                    "default => false,",
                    "'password' => true, default => false,",
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(
                policy_gate.PolicyFailure,
                "Password Fresh fallback",
            ):
                policy_gate.validate_v2_qa_draw_boundary(root, paths)

    def test_v2_qa_draw_user_prize_boolean_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_qa_draw_boundary(root)
            migration = (
                root
                / "apps/api/database/migrations-v2/"
                "2026_07_31_000011_create_v2_qa_draw_vertical_slice.php"
            )
            migration.write_text(
                migration.read_text(encoding="utf-8")
                + "\n// Schema::table('user_prizes', fn () => null);\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "user_prizes"):
                policy_gate.validate_v2_qa_draw_boundary(root, paths)

    def test_v2_qa_draw_admin_permission_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_qa_draw_boundary(root)
            permission = (
                root
                / "apps/api/app/Domain/Identity/Services/"
                "V2PermissionAuthorizer.php"
            )
            text = permission.read_text(encoding="utf-8")
            text = text.replace(
                "'admin' => [",
                "'admin' => [\n            'qa.draw.manage',",
                1,
            )
            permission.write_text(text, encoding="utf-8")
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "Owner-only"):
                policy_gate.validate_v2_qa_draw_boundary(root, paths)

    def test_v2_qa_draw_public_contract_exposure_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_qa_draw_boundary(root)
            bundle = root / "openapi/bundled/public.openapi.json"
            document = json.loads(bundle.read_text(encoding="utf-8"))
            document.setdefault("components", {}).setdefault("schemas", {})[
                "QaPlan"
            ] = {"type": "object"}
            bundle.write_text(json.dumps(document), encoding="utf-8")
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "QA management"):
                policy_gate.validate_v2_qa_draw_boundary(root, paths)

    def copy_v2_reporting_boundary(self, root):
        paths = set(policy_gate.V2_REPORTING_REQUIRED_FILES)
        supporting = {
            ".github/workflows/platform-ci.yml",
            "apps/api/app/Domain/Identity/Services/V2AdminFreshMfaAuthorizer.php",
            "openapi/bundled/public.openapi.json",
            "scripts/db/v2_database.py",
        }
        for relative in paths | supporting:
            source = ROOT / relative
            destination = root / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
        return paths | supporting

    def test_v2_reporting_boundary_passes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_reporting_boundary(root)
            policy_gate.validate_v2_reporting_boundary(root, paths)

    def test_v2_reporting_tenant_id_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_reporting_boundary(root)
            migration = (
                root
                / "apps/api/database/migrations-v2/"
                "2026_08_01_000012_create_v2_reporting_export_foundation.php"
            )
            migration.write_text(
                migration.read_text(encoding="utf-8")
                + "\n// $table->unsignedBigInteger('tenant_id');\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "tenant_id"):
                policy_gate.validate_v2_reporting_boundary(root, paths)

    def test_v2_reporting_public_contract_exposure_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_reporting_boundary(root)
            bundle = root / "openapi/bundled/public.openapi.json"
            document = json.loads(bundle.read_text(encoding="utf-8"))
            document.setdefault("components", {}).setdefault("schemas", {})[
                "ExportJob"
            ] = {"type": "object"}
            bundle.write_text(json.dumps(document), encoding="utf-8")
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "Admin Reporting"):
                policy_gate.validate_v2_reporting_boundary(root, paths)

    def copy_v2_content_contact_boundary(self, root):
        paths = set(policy_gate.V2_CONTENT_CONTACT_REQUIRED_FILES)
        supporting = {"scripts/db/v2_database.py"}
        for relative in paths | supporting:
            source = ROOT / relative
            destination = root / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
        return paths | supporting

    def test_v2_content_contact_boundary_passes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_content_contact_boundary(root)
            policy_gate.validate_v2_content_contact_boundary(root, paths)

    def test_v2_content_contact_tenant_id_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_content_contact_boundary(root)
            migration = (
                root
                / "apps/api/database/migrations-v2/"
                "2026_08_02_000013_create_v2_content_contact_vertical_slice.php"
            )
            migration.write_text(
                migration.read_text(encoding="utf-8")
                + "\n// $table->unsignedBigInteger('tenant_id');\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "tenant_id"):
                policy_gate.validate_v2_content_contact_boundary(root, paths)

    def test_v2_content_contact_public_admin_exposure_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.copy_v2_content_contact_boundary(root)
            bundle = root / "openapi/bundled/public.openapi.json"
            document = json.loads(bundle.read_text(encoding="utf-8"))
            document.setdefault("components", {}).setdefault("schemas", {})[
                "ContactInternalNote"
            ] = {"type": "object"}
            bundle.write_text(json.dumps(document), encoding="utf-8")
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "Admin Content"):
                policy_gate.validate_v2_content_contact_boundary(root, paths)

    def make_workspace(self, root):
        # Keep the copied generated files and workspace metadata on the same release.
        fixture_governance = json.loads((ROOT / 'manifests/storefront-contract-releases.json').read_text())
        policy_gate.storefront_artifact.validate_governance(fixture_governance)
        fixture_release = policy_gate.storefront_artifact.release_source(fixture_governance)
        paths = set(policy_gate.WORKSPACE_REQUIRED_FILES)
        paths.add("manifests/storefront-contract-releases.json")
        for relative in paths:
            path = root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            if relative == "manifests/storefront-contract-releases.json":
                path.write_text(json.dumps(fixture_governance))
            elif relative.endswith("README.md"):
                path.write_text(
                    """# Fixture

## Responsibility

This fixture defines one clear repository responsibility.

## Ownership

Platform Codex follows the nearest AGENTS.md.

## Planned Components

Only a future V2 component belongs here.

## Allowed Scope

Documentation and approved V2 implementation are allowed.

## Forbidden Scope

V1 Code copying and Production use are forbidden.

## Status

This is a non-Production Skeleton and contains no application implementation.
""",
                    encoding="utf-8",
                )
            elif relative.endswith("AGENTS.md"):
                path.write_text("# Fixture AGENTS\n", encoding="utf-8")
            else:
                path.write_text("fixture\n", encoding="utf-8")

        (root / "package.json").write_text(
            json.dumps(
                {
                    "name": "@oripa/platform-workspace",
                    "version": "2.0.0-alpha.23",
                    "private": True,
                    "packageManager": "pnpm@10.12.1",
                    "engines": {"node": "22.24.0", "pnpm": "10.12.1"},
                    "pnpm": {
                        "overrides": {
                            "@tiptap/extension-bubble-menu": "3.30.5",
                            "@tiptap/extension-floating-menu": "3.30.5",
                            "brace-expansion": "5.0.12",
                            "fast-uri": "3.1.9",
                            "js-yaml": "4.3.2",
                            "minimatch": "11.0.10",
                            "nanoid": "3.3.18",
                            "postcss": "8.5.23",
                            "prosemirror-view": "1.42.3",
                            "semver@6": "6.3.2",
                            "semver@7": "7.8.6",
                            "sharp": "0.35.5",
                            "source-map-js": "1.2.2",
                        }
                    },
                    "devDependencies": policy_gate.ROOT_DEV_DEPENDENCY_VERSIONS,
                }
            ),
            encoding="utf-8",
        )
        (root / "pnpm-workspace.yaml").write_text(
            "packages:\n  - apps/admin\n  - apps/agency\n  - packages/*\n",
            encoding="utf-8",
        )
        (root / ".github/dependabot.yml").write_text(
            """version: 2
updates:
  - package-ecosystem: npm
    directory: /
  - package-ecosystem: npm
    directory: /legacy/v1-frontend
""",
            encoding="utf-8",
        )
        (root / "pnpm-lock.yaml").write_text(
            """lockfileVersion: '9.0'

importers:

  .: {}

  apps/admin: {}

  apps/agency: {}

  packages/platform: {}

  packages/site-schema: {}

  packages/storefront-client: {}

  packages/storefront-testkit: {}

packages:
""",
            encoding="utf-8",
        )
        for relative, name in policy_gate.PACKAGE_SKELETONS.items():
            (root / relative).write_text(
                json.dumps(
                    {
                        "name": name,
                        "version": "2.0.0-alpha.23",
                        "private": True,
                        "description": "Fixture Skeleton",
                        "license": "UNLICENSED",
                    }
                ),
                encoding="utf-8",
            )
        (root / "packages/site-schema/package.json").write_text(
            json.dumps(
                {
                    "name": "@oripa/site-schema",
                    "version": "2.0.0-alpha.23",
                    "private": True,
                    "description": "Fixture Alpha",
                    "license": "UNLICENSED",
                    "type": "module",
                    "sideEffects": False,
                    "packageManager": "pnpm@10.12.1",
                    "engines": {"node": "22.22.3", "pnpm": "10.12.1"},
                    "files": ["dist", "schema"],
                    "exports": {
                        ".": {
                            "types": "./dist/index.d.ts",
                            "import": "./dist/index.js",
                        },
                        "./schema": "./schema/site-manifest.schema.json",
                    },
                    "scripts": {
                        "build": "tsc",
                        "generate": "node generate --write",
                        "generate:check": "node generate --check",
                        "lint": "eslint",
                        "test": "node --test",
                        "typecheck": "tsc --noEmit",
                    },
                    "dependencies": policy_gate.SITE_SCHEMA_DEPENDENCY_VERSIONS,
                    "devDependencies": policy_gate.SITE_SCHEMA_DEV_DEPENDENCY_VERSIONS,
                    "oripaCompatibility": {
                        "family": 2,
                        "currentSchemaVersion": "2.0.0-alpha.1",
                        "testedSchemaVersions": ["2.0.0-alpha.1"],
                        "nMinusOneStatus": "pending-first-minor",
                    },
                }
            ),
            encoding="utf-8",
        )
        site_schema = {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "$id": "urn:oripa:site-manifest:2.0.0-alpha.1",
            "type": "object",
            "additionalProperties": False,
            "required": [
                "schema_version",
                "site_version",
                "compatibility",
                "public",
            ],
            "properties": {
                "schema_version": {
                    "type": "string",
                    "const": "2.0.0-alpha.1",
                },
                "site_version": {"$ref": "#/$defs/semantic_version"},
                "compatibility": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": [
                        "family",
                        "storefront_client_version",
                        "required_capabilities",
                    ],
                    "properties": {
                        "family": {"type": "integer", "const": 2},
                        "storefront_client_version": {
                            "$ref": "#/$defs/semantic_version"
                        },
                        "required_capabilities": {
                            "$ref": "#/$defs/capability_list"
                        },
                    },
                },
                "public": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["locale", "timezone", "features"],
                    "properties": {
                        "locale": {"type": "string"},
                        "timezone": {"type": "string"},
                        "features": {
                            "type": "object",
                            "additionalProperties": False,
                            "required": ["enabled"],
                            "properties": {
                                "enabled": {
                                    "$ref": "#/$defs/capability_list",
                                    "default": [],
                                }
                            },
                        },
                    },
                },
            },
            "$defs": {
                "semantic_version": {
                    "type": "string",
                    "pattern": policy_gate.SEMANTIC_VERSION.pattern,
                },
                "capability_name": {
                    "type": "string",
                    "pattern": "^[a-z]+\\.[a-z-]+\\.v[1-9][0-9]*$",
                },
                "capability_list": {
                    "type": "array",
                    "items": {"$ref": "#/$defs/capability_name"},
                    "uniqueItems": True,
                    "default": [],
                },
            },
        }
        (
            root / "packages/site-schema/schema/site-manifest.schema.json"
        ).write_text(json.dumps(site_schema), encoding="utf-8")
        (root / "packages/site-schema/.gitignore").write_text(
            "/dist/\n",
            encoding="utf-8",
        )
        (root / "packages/site-schema/src/generated/site-manifest.ts").write_text(
            """/**
 * This file is generated from schema/site-manifest.schema.json.
 */
export type SiteManifest = {
  readonly schema_version: "2.0.0-alpha.1";
  readonly compatibility: {
    readonly family: 2;
    readonly required_capabilities: ReadonlyArray<string>;
  };
};
""",
            encoding="utf-8",
        )
        site_schema_readme = root / "packages/site-schema/README.md"
        site_schema_readme.write_text(
            site_schema_readme.read_text(encoding="utf-8")
            + "\nThis package is an Alpha boundary.\n",
            encoding="utf-8",
        )
        (root / "packages/storefront-client/package.json").write_text(
            json.dumps(
                {
                    "name": "@oripa/storefront-client",
                    "version": fixture_release['packages']['@oripa/storefront-client']['version'],
                    "private": True,
                    "description": "Fixture Client",
                    "license": "UNLICENSED",
                    "type": "module",
                    "sideEffects": False,
                    "packageManager": "pnpm@10.12.1",
                    "engines": {"node": "22.22.3", "pnpm": "10.12.1"},
                    "files": ["dist"],
                    "exports": {
                        ".": {"types": "./dist/index.d.ts", "import": "./dist/index.js"},
                        "./browser": {
                            "types": "./dist/browser.d.ts",
                            "import": "./dist/browser.js",
                        },
                        "./server": {
                            "types": "./dist/server.d.ts",
                            "import": "./dist/server.js",
                        },
                        "./types": {
                            "types": "./dist/types.d.ts",
                            "import": "./dist/types.js",
                        },
                    },
                    "scripts": {
                        "build": "tsc -p tsconfig.build.json",
                        "generate": "openapi-typescript fixture",
                        "generate:check": "node scripts/check-generated.mjs",
                        "lint": "eslint src",
                        "test": "node --test",
                        "typecheck": "tsc --noEmit",
                    },
                    "devDependencies": (
                        policy_gate.STOREFRONT_CLIENT_DEV_DEPENDENCY_VERSIONS
                    ),
                    "oripaCompatibility": {
                        "family": 2,
                        "apiMajor": 2,
                        "minimumPublicApiContract": fixture_release['packages']['@oripa/storefront-client']['minimum_public_api_contract'],
                        "requiredCapabilities": [
                            "draw.browser-mutation.v2",
                            "gacha.catalog-display.v2",
                            "gacha.presentation.v2",
                            "gacha.rank-master.v2",
                            "identity.sms-phone-ownership.v2",
                            "payment.fincode.v2",
                            "prize.fulfillment-browser-mutation.v2",
                            "user-draw-history.read.v2",
                            "user-point.read.v2",
                            "user-prize.presentation.v2",
                        ],
                    },
                }
            ),
            encoding="utf-8",
        )
        (root / "packages/storefront-client/.gitignore").write_text(
            "/dist/\n",
            encoding="utf-8",
        )
        storefront_readme = root / "packages/storefront-client/README.md"
        storefront_readme.write_text(
            storefront_readme.read_text(encoding="utf-8")
            + "\nThis package is an Alpha boundary.\n",
            encoding="utf-8",
        )
        (root / "packages/storefront-client/src/generated/public.ts").write_text(
            """/**
 * This file was auto-generated by openapi-typescript.
 */
export interface paths { "/auth/register": unknown; }
export interface operations {
  registerUser: unknown;
  loginUser: unknown;
  logoutUser: unknown;
  resendUserEmailVerification: unknown;
  verifyUserEmail: unknown;
  getUserSession: unknown;
}
""",
            encoding="utf-8",
        )
        (root / "packages/storefront-client/src/index.ts").write_text(
            'export * from "./browser.js";\n',
            encoding="utf-8",
        )
        (root / "packages/storefront-client/src/types.ts").write_text(
            'export type { paths as PublicPaths } from "./generated/public.js";\n',
            encoding="utf-8",
        )
        (root / "packages/storefront-client/src/browser.ts").write_text(
            'export const browser = { credentials: "include" };\n',
            encoding="utf-8",
        )
        (root / "packages/storefront-client/src/server.ts").write_text(
            "export const server = true;\n",
            encoding="utf-8",
        )
        (root / "packages/storefront-client/src/constants.ts").write_text(
            """export const headers = [
  "X-Oripa-Client-Version",
  "X-Oripa-Site-Version",
  "Idempotency-Key",
];
""",
            encoding="utf-8",
        )
        (root / "packages/storefront-client/src/transport.ts").write_text(
            """const RETRYABLE_STATUS = new Set([502, 503, 504]);
const signal: AbortSignal | undefined = undefined;
const csrf_initializer = true;
const problem = "application/problem+json";
""",
            encoding="utf-8",
        )
        shutil.copytree(
            ROOT / "packages/storefront-testkit",
            root / "packages/storefront-testkit",
            dirs_exist_ok=True,
            ignore=shutil.ignore_patterns("dist", "node_modules"),
        )
        testkit_path = root / 'packages/storefront-testkit/package.json'
        testkit = json.loads(testkit_path.read_text())
        client_version = fixture_release['packages']['@oripa/storefront-client']['version']
        testkit['version'] = fixture_release['packages']['@oripa/storefront-testkit']['version']
        testkit['dependencies']['@oripa/storefront-client'] = 'workspace:' + client_version
        testkit['oripaCompatibility']['storefrontClientVersion'] = client_version
        testkit_path.write_text(json.dumps(testkit))
        shutil.copytree(
            ROOT / "apps/admin",
            root / "apps/admin",
            dirs_exist_ok=True,
            ignore=shutil.ignore_patterns(
                ".next",
                "node_modules",
                "tsconfig.tsbuildinfo",
            ),
        )
        workflow = root / ".github/workflows/platform-ci.yml"
        workflow.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / ".github/workflows/platform-ci.yml", workflow)
        (root / ".dockerignore").write_text(
            "legacy/v1-frontend\n",
            encoding="utf-8",
        )
        (root / "docker-compose.yml").write_text(
            """# V1 reference for non-production characterization only.
services:
  api:
    volumes:
      - ./apps/api:/app
  frontend:
    build: ./legacy/v1-frontend
  postgres:
    image: postgres:17-alpine
  redis:
    image: redis:7-alpine
""",
            encoding="utf-8",
        )
        (root / "docker-compose.v2.yml").write_text(
            """# This is never a Production deployment.
services:
  api:
    environment:
      V2_PUBLIC_ORIGIN: ${V2_PUBLIC_ORIGIN:-http://localhost:3000}
      FINCODE_API_BASE_URL: ${FINCODE_API_BASE_URL:-https://api.test.fincode.jp}
      FINCODE_PUBLIC_API_KEY: ${FINCODE_PUBLIC_API_KEY:-}
      FINCODE_SECRET_API_KEY: ${FINCODE_SECRET_API_KEY:-}
      FINCODE_WEBHOOK_SIGNATURE: ${FINCODE_WEBHOOK_SIGNATURE:-}
      FINCODE_PAYMENT_ENABLED: ${FINCODE_PAYMENT_ENABLED:-false}
      FINCODE_PLATFORM_ORIGIN: ${FINCODE_PLATFORM_ORIGIN:-${V2_PUBLIC_ORIGIN:-http://localhost:3000}}
      FINCODE_STOREFRONT_ORIGIN: ${FINCODE_STOREFRONT_ORIGIN:-${V2_PUBLIC_ORIGIN:-http://localhost:3000}}
    healthcheck:
      test: health
  admin:
    healthcheck:
      test: health
  postgres:
    image: postgres:17-alpine
  redis:
    image: redis:7-alpine
""",
            encoding="utf-8",
        )
        fincode = root / "apps/api/config/v2_fincode.php"
        fincode.parent.mkdir(parents=True, exist_ok=True)
        fincode.write_text(
            "<?php\nreturn [\n"
            "    'base_url' => env('FINCODE_API_BASE_URL', 'https://api.test.fincode.jp'),\n"
            "    'public_api_key' => env('FINCODE_PUBLIC_API_KEY'),\n"
            "    'secret_api_key' => env('FINCODE_SECRET_API_KEY'),\n"
            "    'webhook_signature' => env('FINCODE_WEBHOOK_SIGNATURE'),\n"
            "    'enabled' => (bool) env('FINCODE_PAYMENT_ENABLED', false),\n"
            "    'platform_origin' => env('FINCODE_PLATFORM_ORIGIN', ''),\n"
            "    'storefront_origin' => env('FINCODE_STOREFRONT_ORIGIN', ''),\n"
            "    'admin_origin' => env('V2_ADMIN_ORIGIN', ''),\n"
            "];\n",
            encoding="utf-8",
        )
        semantic_version = {
            "type": "string",
            "pattern": policy_gate.SEMANTIC_VERSION.pattern,
        }
        release_schema = root / "manifests/schemas/release-manifest.schema.json"
        release_schema.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(
            ROOT / "manifests/schemas/release-manifest.schema.json",
            release_schema,
        )
        deployment_properties = {
            field: {"type": "string"}
            for field in policy_gate.DEPLOYMENT_MANIFEST_REQUIRED
        }
        deployment_properties["schema_version"] = {"const": "1.0"}
        deployment_properties["platform_version"] = {
            "$ref": "#/$defs/semantic_version"
        }
        deployment_properties["package_versions"] = {
            "type": "object",
            "additionalProperties": {"$ref": "#/$defs/semantic_version"},
        }
        for relative, required, properties in (
            (
                "manifests/schemas/deployment-manifest.schema.json",
                policy_gate.DEPLOYMENT_MANIFEST_REQUIRED,
                deployment_properties,
            ),
        ):
            (root / relative).write_text(
                json.dumps(
                    {
                        "$schema": "https://json-schema.org/draft/2020-12/schema",
                        "type": "object",
                        "additionalProperties": False,
                        "required": sorted(required),
                        "properties": properties,
                        "$defs": {"semantic_version": semantic_version},
                    }
                ),
                encoding="utf-8",
            )
        release_example = root / "manifests/examples/release-manifest.example.json"
        release_example.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(
            ROOT / "manifests/examples/release-manifest.example.json",
            release_example,
        )
        (root / "manifests/examples/deployment-manifest.example.json").write_text(
            json.dumps(
                {
                    "schema_version": "1.0",
                    "site_id": "fixture-site",
                    "environment": "platform-staging",
                    "platform_version": "2.0.0-alpha.1",
                    "package_versions": {"@oripa/platform": "2.0.0-alpha.1"},
                    "image_digest": "sha256:" + "0" * 64,
                    "migration_revision": "fixture",
                    "deployed_at": "1970-01-01T00:00:00Z",
                    "approved_by": "fixture",
                    "source_release_manifest": "fixture",
                }
            ),
            encoding="utf-8",
        )
        return paths

    def test_workspace_skeleton_fixture_passes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_workspace(root)
            policy_gate.validate_workspace_skeleton(root, paths)

    def test_workspace_security_overrides_remain_exact(self):
        for package_name, invalid_version in [
            ("brace-expansion", "5.0.9"),
            ("fast-uri", "3.1.7"),
            ("fast-uri", "3.1.8"),
            ("brace-expansion", "^5.0.12"),
            ("fast-uri", "^3.1.9"),
            ("source-map-js", "1.2.1"),
            ("source-map-js", "^1.2.2"),
            ("semver@6", "6.3.1"),
            ("semver@6", "^6.3.2"),
            ("semver@7", "7.8.5"),
            ("semver@7", "^7.8.6"),
            ("prosemirror-view", "1.42.2"),
            ("prosemirror-view", "^1.42.3"),
        ]:
            with self.subTest(package=package_name, version=invalid_version):
                with tempfile.TemporaryDirectory() as temporary:
                    root = Path(temporary)
                    self.make_workspace(root)
                    manifest_path = root / "package.json"
                    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                    manifest["pnpm"]["overrides"][package_name] = invalid_version
                    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
                    with self.assertRaisesRegex(
                        policy_gate.PolicyFailure, "audited exact pnpm overrides"
                    ):
                        policy_gate.validate_workspace_configuration(root)

    def test_storefront_admin_type_export_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_workspace(root)
            (root / "packages/storefront-client/src/types.ts").write_text(
                "export type AdminSecret = string;\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(
                policy_gate.PolicyFailure, "Admin or Webhook type"
            ):
                policy_gate.validate_workspace_skeleton(root, paths)

    def test_storefront_required_auth_operation_missing_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_workspace(root)
            generated = root / "packages/storefront-client/src/generated/public.ts"
            generated.write_text(
                generated.read_text(encoding="utf-8").replace(
                    "registerUser: unknown;",
                    "fakeDraw: unknown;",
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(
                policy_gate.PolicyFailure, "generated Public API types"
            ):
                policy_gate.validate_workspace_skeleton(root, paths)

    def test_storefront_browser_credentials_omit_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_workspace(root)
            (root / "packages/storefront-client/src/browser.ts").write_text(
                'export const browser = { credentials: "omit" };\n',
                encoding="utf-8",
            )
            with self.assertRaisesRegex(
                policy_gate.PolicyFailure, "credentials must be include"
            ):
                policy_gate.validate_workspace_skeleton(root, paths)

    def test_site_schema_secret_field_definition_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_workspace(root)
            schema_path = (
                root / "packages/site-schema/schema/site-manifest.schema.json"
            )
            schema = json.loads(schema_path.read_text(encoding="utf-8"))
            schema["properties"]["api_token"] = {"type": "string"}
            schema_path.write_text(json.dumps(schema), encoding="utf-8")
            with self.assertRaisesRegex(
                policy_gate.PolicyFailure, "prohibited field"
            ):
                policy_gate.validate_workspace_skeleton(root, paths)

    def test_site_schema_unknown_top_level_field_policy_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_workspace(root)
            schema_path = (
                root / "packages/site-schema/schema/site-manifest.schema.json"
            )
            schema = json.loads(schema_path.read_text(encoding="utf-8"))
            schema["additionalProperties"] = True
            schema_path.write_text(json.dumps(schema), encoding="utf-8")
            with self.assertRaisesRegex(
                policy_gate.PolicyFailure, "reject unknown fields"
            ):
                policy_gate.validate_workspace_skeleton(root, paths)

    def test_storefront_testkit_dependency_range_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_workspace(root)
            package_path = root / "packages/storefront-testkit/package.json"
            package = json.loads(package_path.read_text(encoding="utf-8"))
            package["dependencies"]["@oripa/storefront-client"] = "workspace:*"
            package_path.write_text(json.dumps(package), encoding="utf-8")
            with self.assertRaisesRegex(
                policy_gate.PolicyFailure, "exact runtime dependencies"
            ):
                policy_gate.validate_workspace_skeleton(root, paths)

    def test_storefront_testkit_forbidden_export_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_workspace(root)
            package_path = root / "packages/storefront-testkit/package.json"
            package = json.loads(package_path.read_text(encoding="utf-8"))
            package["exports"]["./admin"] = "./dist/admin.js"
            package_path.write_text(json.dumps(package), encoding="utf-8")
            with self.assertRaisesRegex(
                policy_gate.PolicyFailure, "exports are invalid"
            ):
                policy_gate.validate_workspace_skeleton(root, paths)

    def test_storefront_testkit_fake_operation_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_workspace(root)
            generated = (
                root
                / "packages/storefront-testkit/src/generated/public-contract.ts"
            )
            count = policy_gate.storefront_release_source(root)["public_api_operation_count"]
            self.assertIn(f"operation_count: {count}", generated.read_text(encoding="utf-8"))
            generated.write_text(
                generated.read_text(encoding="utf-8").replace(
                    f"operation_count: {count}",
                    f"operation_count: {count - 1}",
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(
                policy_gate.PolicyFailure, "Public Contract Fixture"
            ):
                policy_gate.validate_workspace_skeleton(root, paths)

    def test_storefront_testkit_real_network_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_workspace(root)
            source = root / "packages/storefront-testkit/src/mock.ts"
            source.write_text(
                source.read_text(encoding="utf-8")
                + "\nexport const unsafe = () => globalThis.fetch('/');\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(
                policy_gate.PolicyFailure, "real network access"
            ):
                policy_gate.validate_workspace_skeleton(root, paths)

    def test_storefront_testkit_noop_test_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_workspace(root)
            test_path = root / "packages/storefront-testkit/test/testkit.test.mjs"
            test_path.write_text(
                'import test from "node:test";\ntest("noop", () => {});\n',
                encoding="utf-8",
            )
            with self.assertRaisesRegex(
                policy_gate.PolicyFailure, "substantive assertions"
            ):
                policy_gate.validate_workspace_skeleton(root, paths)

    def test_storefront_testkit_missing_mock_boundary_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_workspace(root)
            source = root / "packages/storefront-testkit/src/mock.ts"
            source.write_text(
                source.read_text(encoding="utf-8").replace(
                    "queue.shift()",
                    "queue.at(0)",
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(
                policy_gate.PolicyFailure, "Mock Transport missing"
            ):
                policy_gate.validate_workspace_skeleton(root, paths)

    def test_missing_root_lockfile_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_workspace(root)
            (root / "pnpm-lock.yaml").unlink()
            paths.remove("pnpm-lock.yaml")
            with self.assertRaisesRegex(
                policy_gate.PolicyFailure, "required workspace files missing"
            ):
                policy_gate.validate_workspace_skeleton(root, paths)

    def test_workspace_missing_readme_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_workspace(root)
            paths.remove("apps/admin/README.md")
            with self.assertRaisesRegex(
                policy_gate.PolicyFailure, "required workspace files missing"
            ):
                policy_gate.validate_workspace_skeleton(root, paths)

    def test_v1_frontend_workspace_member_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_workspace(root)
            (root / "pnpm-workspace.yaml").write_text(
                "packages:\n  - apps/admin\n  - packages/*\n  - legacy/v1-frontend\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "workspace members"):
                policy_gate.validate_workspace_skeleton(root, paths)

    def test_api_workspace_member_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_workspace(root)
            (root / "pnpm-workspace.yaml").write_text(
                "packages:\n  - apps/admin\n  - packages/*\n  - apps/api\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "workspace members"):
                policy_gate.validate_workspace_skeleton(root, paths)

    def test_dependency_range_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_workspace(root)
            package_path = root / "apps/admin/package.json"
            package = json.loads(package_path.read_text(encoding="utf-8"))
            package["dependencies"]["next"] = "^16.2.9"
            package_path.write_text(json.dumps(package), encoding="utf-8")
            with self.assertRaisesRegex(
                policy_gate.PolicyFailure, "exact runtime dependencies"
            ):
                policy_gate.validate_workspace_skeleton(root, paths)

    def test_pre_remediation_admin_dependency_pins_fail(self):
        for section, name, version in (
            ("dependencies", "next", "16.2.11"),
            ("dependencies", "next", "16.3.3"),
            ("dependencies", "next", "16.3.6"),
            ("dependencies", "next", "^16.3.8"),
            ("dependencies", "next", "16.3.8"),
            ("dependencies", "next", "16.4.1"),
            ("dependencies", "next", "16.4.2"),
            ("dependencies", "next", "16.4.4"),
            ("dependencies", "next", "^16.4.5"),
            ("dependencies", "next", "^16.4.2"),
            ("dependencies", "next", "latest"),
            ("dependencies", "@tiptap/react", "3.30.4"),
            ("devDependencies", "vitest", "4.1.10"),
            ("devDependencies", "vitest", "4.1.11"),
            ("devDependencies", "vitest", "^4.1.12"),
            ("devDependencies", "vite", "8.1.5"),
            ("devDependencies", "vite", "^8.1.6"),
            ("devDependencies", "vite", "8.1.6"),
            ("devDependencies", "vite", "^8.1.7"),
        ):
            with self.subTest(package=name, version=version):
                package = {
                    "dependencies": dict(policy_gate.ADMIN_DEPENDENCY_VERSIONS),
                    "devDependencies": dict(policy_gate.ADMIN_DEV_DEPENDENCY_VERSIONS),
                }
                package[section][name] = version
                with self.assertRaisesRegex(policy_gate.PolicyFailure, "exact .* dependencies"):
                    policy_gate.validate_exact_dependency_versions(
                        package,
                        policy_gate.ADMIN_DEPENDENCY_VERSIONS,
                        policy_gate.ADMIN_DEV_DEPENDENCY_VERSIONS,
                        "apps/admin/package.json",
                    )

    def test_tiptap_dependency_removal_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_workspace(root)
            package_path = root / "apps/admin/package.json"
            package = json.loads(package_path.read_text(encoding="utf-8"))
            del package["dependencies"]["@tiptap/react"]
            package_path.write_text(json.dumps(package), encoding="utf-8")
            with self.assertRaisesRegex(
                policy_gate.PolicyFailure, "exact runtime dependencies"
            ):
                policy_gate.validate_workspace_skeleton(root, paths)

    def test_unapproved_root_tool_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_workspace(root)
            package_path = root / "package.json"
            package = json.loads(package_path.read_text(encoding="utf-8"))
            package["devDependencies"]["unapproved-tool"] = "1.0.0"
            package_path.write_text(json.dumps(package), encoding="utf-8")
            with self.assertRaisesRegex(
                policy_gate.PolicyFailure,
                "only the pinned OpenAPI validation tool",
            ):
                policy_gate.validate_workspace_skeleton(root, paths)

    def test_admin_health_endpoint_missing_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_workspace(root)
            relative = "apps/admin/src/app/api/health/route.ts"
            (root / relative).unlink()
            paths.remove(relative)
            with self.assertRaisesRegex(
                policy_gate.PolicyFailure, "required workspace files missing"
            ):
                policy_gate.validate_workspace_skeleton(root, paths)

    def test_admin_business_logic_file_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_workspace(root)
            relative = "apps/admin/src/domain/point-ledger.ts"
            path = root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("export const calculatePoints = () => 1;\n", encoding="utf-8")
            paths.add(relative)
            with self.assertRaisesRegex(
                policy_gate.PolicyFailure, "unapproved application files"
            ):
                policy_gate.validate_workspace_skeleton(root, paths)

    def test_admin_browser_token_storage_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_workspace(root)
            client = root / "apps/admin/src/lib/admin-api/client.ts"
            client.write_text(
                client.read_text(encoding="utf-8")
                + '\nlocalStorage.setItem("admin_token", "forbidden");\n',
                encoding="utf-8",
            )
            with self.assertRaisesRegex(
                policy_gate.PolicyFailure, "prohibited implementation"
            ):
                policy_gate.validate_workspace_skeleton(root, paths)

    def test_admin_cookie_credentials_omission_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_workspace(root)
            client = root / "apps/admin/src/lib/admin-api/client.ts"
            client.write_text(
                client.read_text(encoding="utf-8").replace(
                    'credentials: "include"',
                    'credentials: "omit"',
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(
                policy_gate.PolicyFailure, "Admin API boundary"
            ):
                policy_gate.validate_workspace_skeleton(root, paths)

    def test_admin_security_header_removal_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_workspace(root)
            proxy = root / "apps/admin/src/proxy.ts"
            proxy.write_text(
                proxy.read_text(encoding="utf-8").replace(
                    "frame-ancestors 'none'",
                    "frame-ancestors *",
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(
                policy_gate.PolicyFailure, "security response boundary"
            ):
                policy_gate.validate_workspace_skeleton(root, paths)

    def test_admin_permission_registry_unknown_code_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_workspace(root)
            registry = root / "apps/admin/src/lib/permissions/admin-navigation.ts"
            registry.write_text(
                registry.read_text(encoding="utf-8").replace(
                    '"catalog.read"',
                    '"unknown.permission"',
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(
                policy_gate.PolicyFailure, "permission registry"
            ):
                policy_gate.validate_workspace_skeleton(root, paths)

    def test_admin_permission_provider_role_authorization_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_workspace(root)
            registry = root / "apps/admin/src/lib/permissions/admin-navigation.ts"
            registry.write_text(
                registry.read_text(encoding="utf-8")
                + '\nconst bypass = role === "owner";\n',
                encoding="utf-8",
            )
            with self.assertRaisesRegex(
                policy_gate.PolicyFailure, "must not authorize by role"
            ):
                policy_gate.validate_workspace_skeleton(root, paths)

    def test_v2_compose_with_legacy_frontend_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_workspace(root)
            compose = root / "docker-compose.v2.yml"
            compose.write_text(
                compose.read_text(encoding="utf-8")
                + "\n# COPY legacy/v1-frontend into V2\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "prohibited value"):
                policy_gate.validate_workspace_skeleton(root, paths)

    def test_v2_compose_without_public_origin_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_workspace(root)
            compose = root / "docker-compose.v2.yml"
            compose.write_text(
                compose.read_text(encoding="utf-8").replace(
                    "      V2_PUBLIC_ORIGIN: ${V2_PUBLIC_ORIGIN:-http://localhost:3000}\n",
                    "",
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "V2_PUBLIC_ORIGIN"):
                policy_gate.validate_workspace_skeleton(root, paths)

    def test_v2_compose_without_fincode_platform_origin_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_workspace(root)
            compose = root / "docker-compose.v2.yml"
            compose.write_text(
                compose.read_text(encoding="utf-8").replace(
                    "      FINCODE_PLATFORM_ORIGIN: ${FINCODE_PLATFORM_ORIGIN:-${V2_PUBLIC_ORIGIN:-http://localhost:3000}}\n",
                    "",
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "FINCODE_PLATFORM_ORIGIN"):
                policy_gate.validate_workspace_skeleton(root, paths)

    def test_v2_compose_requires_fincode_runtime_wiring_on_api(self):
        wiring = (
            "      FINCODE_API_BASE_URL: ${FINCODE_API_BASE_URL:-https://api.test.fincode.jp}\n",
            "      FINCODE_PUBLIC_API_KEY: ${FINCODE_PUBLIC_API_KEY:-}\n",
            "      FINCODE_SECRET_API_KEY: ${FINCODE_SECRET_API_KEY:-}\n",
            "      FINCODE_WEBHOOK_SIGNATURE: ${FINCODE_WEBHOOK_SIGNATURE:-}\n",
            "      FINCODE_PAYMENT_ENABLED: ${FINCODE_PAYMENT_ENABLED:-false}\n",
        )
        for line in wiring:
            with self.subTest(variable=line.split(":", 1)[0].strip()):
                with tempfile.TemporaryDirectory() as temporary:
                    root = Path(temporary)
                    paths = self.make_workspace(root)
                    compose = root / "docker-compose.v2.yml"
                    source = compose.read_text(encoding="utf-8")
                    compose.write_text(source.replace(line, ""), encoding="utf-8")
                    with self.assertRaisesRegex(
                        policy_gate.PolicyFailure,
                        "API fincode Runtime wiring missing",
                    ):
                        policy_gate.validate_workspace_skeleton(root, paths)

    def test_v2_compose_rejects_fincode_runtime_wiring_outside_api(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_workspace(root)
            compose = root / "docker-compose.v2.yml"
            source = compose.read_text(encoding="utf-8")
            line = "      FINCODE_SECRET_API_KEY: ${FINCODE_SECRET_API_KEY:-}\n"
            source = source.replace(line, "")
            source = source.replace(
                "  admin:\n",
                "  admin:\n    environment:\n" + line,
            )
            compose.write_text(source, encoding="utf-8")
            with self.assertRaisesRegex(
                policy_gate.PolicyFailure,
                "FINCODE_SECRET_API_KEY",
            ):
                policy_gate.validate_workspace_skeleton(root, paths)

    def test_fincode_config_requires_all_runtime_env_consumers(self):
        consumers = (
            "    'base_url' => env('FINCODE_API_BASE_URL', 'https://api.test.fincode.jp'),\n",
            "    'public_api_key' => env('FINCODE_PUBLIC_API_KEY'),\n",
            "    'secret_api_key' => env('FINCODE_SECRET_API_KEY'),\n",
            "    'webhook_signature' => env('FINCODE_WEBHOOK_SIGNATURE'),\n",
            "    'enabled' => (bool) env('FINCODE_PAYMENT_ENABLED', false),\n",
        )
        for line in consumers:
            with self.subTest(variable=line.split("FINCODE_", 1)[1].split("'", 1)[0]):
                with tempfile.TemporaryDirectory() as temporary:
                    root = Path(temporary)
                    paths = self.make_workspace(root)
                    fincode = root / "apps/api/config/v2_fincode.php"
                    source = fincode.read_text(encoding="utf-8")
                    fincode.write_text(source.replace(line, ""), encoding="utf-8")
                    with self.assertRaisesRegex(
                        policy_gate.PolicyFailure,
                        "v2_fincode.php: required value missing",
                    ):
                        policy_gate.validate_workspace_skeleton(root, paths)

    def test_v2_compose_fincode_origin_cannot_use_admin_origin(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_workspace(root)
            compose = root / "docker-compose.v2.yml"
            compose.write_text(
                compose.read_text(encoding="utf-8").replace(
                    "FINCODE_STOREFRONT_ORIGIN:-${V2_PUBLIC_ORIGIN",
                    "V2_ADMIN_ORIGIN:-${V2_PUBLIC_ORIGIN",
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "prohibited value"):
                policy_gate.validate_workspace_skeleton(root, paths)

    def test_fincode_config_cannot_use_generic_app_origin(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_workspace(root)
            fincode = root / "apps/api/config/v2_fincode.php"
            fincode.write_text(
                fincode.read_text(encoding="utf-8").replace(
                    "env('FINCODE_PLATFORM_ORIGIN', '')",
                    "env('APP_URL', '')",
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "FINCODE_PLATFORM_ORIGIN"):
                policy_gate.validate_workspace_skeleton(root, paths)

    def test_api_application_layout_passes(self):
        policy_gate.validate_api_application_layout(
            policy_gate.API_APPLICATION_REQUIRED_FILES
        )

    def test_legacy_backend_path_fails(self):
        paths = set(policy_gate.API_APPLICATION_REQUIRED_FILES)
        paths.add("backend/artisan")
        with self.assertRaisesRegex(
            policy_gate.PolicyFailure, "legacy backend path remains tracked"
        ):
            policy_gate.validate_api_application_layout(paths)

    def test_missing_api_application_file_fails(self):
        paths = set(policy_gate.API_APPLICATION_REQUIRED_FILES)
        paths.remove("apps/api/composer.lock")
        with self.assertRaisesRegex(
            policy_gate.PolicyFailure, "required API application files missing"
        ):
            policy_gate.validate_api_application_layout(paths)

    def test_manifest_required_field_removal_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_workspace(root)
            schema_path = root / "manifests/schemas/release-manifest.schema.json"
            schema = json.loads(schema_path.read_text(encoding="utf-8"))
            schema["required"].remove("platform")
            schema_path.write_text(json.dumps(schema), encoding="utf-8")
            with self.assertRaisesRegex(
                policy_gate.PolicyFailure, "required manifest fields"
            ):
                policy_gate.validate_workspace_skeleton(root, paths)

    def test_v1_content_copy_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = self.make_workspace(root)
            content = "const copiedV1Implementation = true;\n" * 4
            for relative in (
                "legacy/v1-frontend/source.ts",
                "apps/admin/source.ts",
            ):
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding="utf-8")
                paths.add(relative)
            with self.assertRaisesRegex(policy_gate.PolicyFailure, "V1 content copied"):
                policy_gate.validate_no_v1_copy(root, paths)

    def test_legacy_frontend_layout_passes(self):
        policy_gate.validate_legacy_frontend_layout(
            ROOT,
            set(policy_gate.LEGACY_FRONTEND_REQUIRED_FILES),
        )

    def test_tracked_frontend_path_fails(self):
        paths = set(policy_gate.LEGACY_FRONTEND_REQUIRED_FILES)
        paths.add("frontend/src/app/page.tsx")
        with self.assertRaisesRegex(
            policy_gate.PolicyFailure,
            "legacy frontend source path remains tracked",
        ):
            policy_gate.validate_legacy_frontend_layout(ROOT, paths)

    def test_nested_legacy_frontend_path_fails(self):
        paths = set(policy_gate.LEGACY_FRONTEND_REQUIRED_FILES)
        paths.add("legacy/v1-frontend/frontend/src/app/page.tsx")
        with self.assertRaisesRegex(
            policy_gate.PolicyFailure,
            "nested frontend directory",
        ):
            policy_gate.validate_legacy_frontend_layout(ROOT, paths)

    def test_v2_dockerfile_copying_legacy_frontend_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = set(policy_gate.LEGACY_FRONTEND_REQUIRED_FILES)
            for relative in paths:
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("fixture\n", encoding="utf-8")
            dockerfile = root / "apps/admin/Dockerfile"
            dockerfile.parent.mkdir(parents=True, exist_ok=True)
            dockerfile.write_text(
                "COPY legacy/v1-frontend /app\n",
                encoding="utf-8",
            )
            paths.add("apps/admin/Dockerfile")
            with self.assertRaisesRegex(
                policy_gate.PolicyFailure,
                "must not copy legacy frontend",
            ):
                policy_gate.validate_legacy_frontend_layout(root, paths)


class MemberRankActivationTaskIdTest(unittest.TestCase):
    def test_activation_task_id_is_exact(self):
        data = fixture("positive.json")
        task_id = "MEMBERRANK-ACTIVATION"
        policy_gate.validate_pr_body(
            data["pr_body"].replace("GOV-008", task_id), task_id,
            data["changed_paths"], data["base_sha"],
        )
        for invalid in (task_id + "A", task_id + "-20261022", "X-" + task_id, "MEMBERRANK-*"):
            with self.subTest(invalid=invalid), self.assertRaises(policy_gate.PolicyFailure):
                policy_gate.validate_pr_body(
                    data["pr_body"].replace("GOV-008", invalid), invalid,
                    data["changed_paths"], data["base_sha"],
                )

    def test_activation_task_id_requires_matching_title(self):
        data = fixture("positive.json")
        with self.assertRaisesRegex(policy_gate.PolicyFailure, "Task ID is invalid or absent"):
            policy_gate.validate_pr_body(
                data["pr_body"].replace("GOV-008", "MEMBERRANK-ACTIVATION"), "Unrelated change",
                data["changed_paths"], data["base_sha"],
            )


if __name__ == "__main__":
    unittest.main()
