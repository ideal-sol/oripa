import json
import unittest
from pathlib import Path


class GameAdminContract(unittest.TestCase):
    def test_admin_only(self):
        root = Path(__file__).resolve().parents[3] / "openapi/bundled"
        for surface in ("public", "webhook", "admin"):
            spec = json.loads((root / f"{surface}.openapi.json").read_text())
            ops = [op for path, methods in spec["paths"].items()
                   if path.startswith(("/catalog/game-gachas", "/catalog/game-registry")) for op in methods.values()]
            if surface != "admin":
                self.assertFalse(ops)
                continue
            self.assertEqual(len(ops), 24)
            self.assertEqual(sum(op['operationId'] == 'gameReference' for op in ops), 1)
            for op in ops:
                self.assertEqual(op["security"], [{"adminSession": []}])
                self.assertEqual(op["x-cache-policy"], "no-store")
                if op["x-idempotency"] == "required":
                    self.assertIn({"$ref": "#/components/parameters/IdempotencyKey"}, op["parameters"])
            schemas = spec["components"]["schemas"]
            for name in ("GameBuildInput", "GameBuild"):
                versions = schemas[name]["properties"]["interface_versions"]
                self.assertEqual(versions["items"]["type"], "integer")
                self.assertEqual(versions["items"]["minimum"], 1)
            self.assertFalse(schemas["GameTierConditions"]["additionalProperties"])
            self.assertFalse(any(k.startswith("purchase_right_") for k in schemas["GameTierConditions"]["properties"]))
            self.assertFalse(schemas["GameTierInput"]["additionalProperties"])
            self.assertNotIn("purchase_right_unit_amount", schemas["GameTierInput"]["properties"])
