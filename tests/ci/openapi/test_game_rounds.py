import json
import unittest
from pathlib import Path


class GameRounds(unittest.TestCase):
    def test_operations(self):
        root = Path(__file__).resolve().parents[3]
        public = json.loads((root / "openapi/bundled/public.openapi.json").read_text())
        operations = {op["operationId"]: op for path, methods in public["paths"].items()
                      if path.startswith("/game-gachas/") for op in methods.values()}
        self.assertEqual(set(operations), {"gameSession", "gameBalance", "gameSpin",
                                           "gameRoundStatus", "gameRoundEnd", "gameCardAction"})
        for name, op in operations.items():
            self.assertEqual(op["security"], [{"userSession": []}])
            self.assertEqual(op["x-cache-policy"], "no-store")
            self.assertEqual(op["x-idempotency"] == "required", name in {"gameSpin", "gameCardAction"})
            self.assertIn("200", op["responses"])
            self.assertIn("default", op["responses"])
            self.assertEqual(op["x-rate-limit"], "user-20-per-minute" if name == "gameSpin" else "none")
        spin = operations["gameSpin"]
        self.assertEqual(spin["x-rate-limit"], public["paths"]["/gachas/{gacha_id}/draws"]["post"]["x-rate-limit"])
        self.assertIn("429", spin["responses"])
        for term in ("通常抽選", "60秒20回", "再送", "RATE_LIMITED", "Retry-After", "retry_after_seconds", "spinRequestId"):
            self.assertIn(term, spin["description"])
        schemas = public["components"]["schemas"]
        self.assertEqual(schemas["GameRanks"]["minItems"], 6)
        self.assertEqual(schemas["GameRanks"]["maxItems"], 6)
        self.assertEqual(schemas["GameEndInput"]["properties"]["winCoin"]["type"], "integer")
        self.assertEqual(schemas["GameSpinInput"]["properties"]["spinRequestId"]["pattern"], "^[A-Za-z0-9-]{8,64}$")
        for name in ["GameSession", "GameSpinResult", "GameBalance"]:
            self.assertTrue({"balanceCoin", "balanceSeq"} <= set(schemas[name]["required"]))
        self.assertEqual(set(schemas["GamePending"]["properties"]),
                         {"code", "message", "outcome", "spinRequestId", "roundId"})
        for name in ["GameCardAck", "GameRoundError"]:
            self.assertEqual(schemas[name]["dependentRequired"],
                             {"balanceCoin": ["balanceSeq"], "balanceSeq": ["balanceCoin"]})
        self.assertFalse(any(name.startswith("GameProbe") for name in schemas))
