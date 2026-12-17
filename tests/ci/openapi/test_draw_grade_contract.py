import json
from pathlib import Path
import subprocess
import unittest


ROOT = Path(__file__).resolve().parents[3]


class DrawGradeContractTest(unittest.TestCase):
    def test_alpha56_changes_only_the_approved_draw_presentation_semantics(self):
        path = "openapi/bundled/public.openapi.json"
        def at(sha):
            return json.loads(subprocess.check_output(["git", "show", f"{sha}:{path}"], cwd=ROOT))

        before = at("19e5f282521944cd7d2ca6ad2bc02db4b286b65c")
        history = json.loads((ROOT / "manifests/storefront-contract-releases.json").read_text())["immutable_history"]
        released = next((r for r in history if r["bundle_version"] == "2.0.0-alpha.62"), None)
        current = at(released["source_commit"]) if released else json.loads((ROOT / path).read_text())
        self.assertEqual(current["info"]["version"], "2.0.0-alpha.56")
        self.assertEqual(current.pop("x-oripa-draw-prize-display"), {
            "change_id": "GRADEATDRAW-20261214", "grade_label": "draw_time", "name": "currently_corrected",
        })
        current["info"]["version"] = before["info"]["version"]
        for schema, field in [("GachaLineupPrize", "grade_label"), ("DrawPrizeReference", "grade_label"),
                              ("DrawPrizeReference", "name")]:
            self.assertTrue(current["components"]["schemas"][schema]["properties"][field].pop("description"))
        snapshot = current["components"]["schemas"]["DrawResponse"]["properties"]["results"]
        self.assertIn("recorded grade", snapshot["description"])
        snapshot["description"] = before["components"]["schemas"]["DrawResponse"]["properties"]["results"]["description"]
        self.assertEqual(current, before)

    def test_all_draw_result_views_share_the_recorded_grade_contract(self):
        public = json.loads((ROOT / "openapi/bundled/public.openapi.json").read_text())
        schemas = public["components"]["schemas"]
        draw_reference = {"$ref": "#/components/schemas/DrawResponse"}
        for path, method in [("/gachas/{gacha_id}/draws", "post"), ("/draw-requests/{draw_request_id}", "get")]:
            operation = public["paths"][path][method]
            self.assertEqual(operation["responses"]["200"]["content"]["application/json"]["schema"], draw_reference)

        draw = schemas["DrawResponse"]["properties"]
        for field in ["results", "high_rank_results"]:
            self.assertEqual(draw[field]["items"]["$ref"], "#/components/schemas/DrawResult")
        self.assertEqual(draw["prize_counts"]["items"]["$ref"], "#/components/schemas/DrawPrizeCount")
        prize = {"$ref": "#/components/schemas/DrawPrizeReference"}
        self.assertIn(prize, schemas["DrawResult"]["properties"]["prize"]["oneOf"])
        self.assertEqual(schemas["DrawPrizeCount"]["properties"]["prize"], prize)

        result = schemas["DrawPrizeReference"]["properties"]
        lineup = schemas["GachaLineupPrize"]["properties"]
        for view in [result, lineup]:
            self.assertEqual(view["grade_label"]["type"], ["string", "null"])
            self.assertEqual(view["grade_label"]["maxLength"], 16)
        self.assertIn("抽選確定時", result["grade_label"]["description"])
        self.assertIn("現在の訂正後", result["name"]["description"])
        self.assertIn("現在設定", lineup["grade_label"]["description"])
