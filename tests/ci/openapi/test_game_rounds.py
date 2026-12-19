import json
import unittest
from pathlib import Path


class GameRounds(unittest.TestCase):
    def test_game_list_cursor_recovery_is_scoped_to_this_operation(self):
        root = Path(__file__).resolve().parents[3]
        public = json.loads((root / "openapi/bundled/public.openapi.json").read_text())
        listing = public["paths"]["/game-gachas"]["get"]
        self.assertIn("422", listing["responses"])
        for term in ("nextCursor", "null", "旧UUID", "カテゴリ条件", "並び順", "先頭から再取得",
                     "422 GAME_CURSOR_EXPIRED", "422 INVALID_GAME_INPUT"):
            self.assertIn(term, listing["description"])
        self.assertNotIn("GAME_CURSOR_EXPIRED", public["paths"]["/me/game-draws"]["get"]["description"])

    def test_operations(self):
        root = Path(__file__).resolve().parents[3]
        public = json.loads((root / "openapi/bundled/public.openapi.json").read_text())
        operations = {op["operationId"]: op for path, methods in public["paths"].items()
                      if path.startswith("/game-gachas") for op in methods.values()}
        for path, name in [("/game-gachas", "listGameGachas"), ("/game-gachas/{id}", "getGameGacha"),
                           ("/game-gachas/{id}/lineups", "getGameLineup"), ("/me/game-draws", "listGameDraws")]:
            self.assertEqual(set(public["paths"][path]), {"get"})
            op = public["paths"][path]["get"]
            self.assertEqual(op["operationId"], name)
            history = name == "listGameDraws"
            if not history:
                self.assertEqual(operations.pop(name), op)
            self.assertEqual(op["security"], [{"userSession": []}] if history else [])
            self.assertEqual(op["x-cache-policy"], "no-store")
            self.assertEqual(op["x-idempotency"], "safe")
            self.assertEqual(op["x-rate-limit"], "none")
            self.assertTrue({"200", "default"} <= set(op["responses"]))
        schemas = public["components"]["schemas"]
        self.assertIn("409", public["paths"]["/game-gachas/{id}/lineups"]["get"]["responses"])
        self.assertEqual(set(schemas["GameLineup"]["oneOf"][0]["properties"]), {"visible"})
        self.assertEqual(set(schemas["GameEndedDetail"]["properties"]),
                         {"title", "thumbnail", "publicationRevisionId", "publicState", "stateVersion"})
        for name in ("GameCatalogCard", "GameLiveDetail", "GameCatalogBet", "GameLineupPrize", "GameHistoryItem"):
            self.assertFalse(schemas[name]["additionalProperties"])
            self.assertTrue({"playerKey", "seed", "balanceCoin", "probability", "remaining", "cost_price",
                             "return_percent", "external_id"}.isdisjoint(schemas[name]["properties"]))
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
