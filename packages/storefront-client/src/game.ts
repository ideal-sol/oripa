import type {
  PublicComponents, PublicOperations, StorefrontResponse, StorefrontTransport,
} from "./types.js";

type Schemas = PublicComponents["schemas"];
type Outcome<K extends "gameSession" | "gameBalance" | "gameSpin" | "gameRoundStatus" |
  "gameRoundEnd" | "gameCardAction"> =
    PublicOperations[K]["responses"][200]["content"]["application/json"];
type Reply<K extends ParametersForGame> = Promise<StorefrontResponse<Outcome<K>>>;
type ParametersForGame = Extract<keyof PublicOperations, `game${string}`>;

export interface BrowserGameClient {
  session(id: string, signal?: AbortSignal): Reply<"gameSession">;
  balance(id: string, playerKey: string, signal?: AbortSignal): Reply<"gameBalance">;
  spin(id: string, input: Schemas["GameSpinInput"], signal?: AbortSignal): Reply<"gameSpin">;
  status(id: string, input: Schemas["GameStatusInput"], signal?: AbortSignal): Reply<"gameRoundStatus">;
  end(id: string, roundId: string, input: Schemas["GameEndInput"], signal?: AbortSignal): Reply<"gameRoundEnd">;
  cardAction(id: string, roundId: string, input: Schemas["GameActionInput"], signal?: AbortSignal): Reply<"gameCardAction">;
}

function uuid(value: string): string {
  if (!/^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/i.test(value)) {
    throw new TypeError("Expected a UUID");
  }
  return value;
}

export function gameClient(transport: StorefrontTransport): BrowserGameClient {
  const parent = (id: string) => "/game-gachas/" + uuid(id);
  const round = (id: string, key: string) => parent(id) + "/rounds/" + uuid(key);
  const post = <T>(path: string, body: unknown, signal?: AbortSignal, idempotency_key?: string) =>
    transport.request<T>({ path, method: "POST", csrf: "required", body, idempotency_key, signal, retry: false });

  return {
    session: (id, signal) => transport.request({ path: parent(id) + "/session", signal, retry: false }),
    balance: (id, playerKey, signal) => transport.request({
      path: parent(id) + "/balance", headers: { "X-Game-Player-Key": playerKey }, signal, retry: false,
    }),
    spin: (id, input, signal) => post(parent(id) + "/spins", input, signal, "game-spin:" + input.spinRequestId),
    status: (id, input, signal) => post(parent(id) + "/rounds/status", input, signal),
    end: (id, key, input, signal) => post(round(id, key) + "/end", input, signal),
    cardAction: (id, key, input, signal) =>
      post(round(id, key) + "/card-action", input, signal, "game-action:" + input.requestId),
  };
}
