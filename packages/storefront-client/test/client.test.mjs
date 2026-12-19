import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

import {
  ApiProblemError,
  CARD_REGISTRATION_INCOMPLETE_STATUSES,
  CARD_REGISTRATION_TERMINAL_STATUSES,
  StorefrontTransportError,
  createBrowserStorefrontClient,
  createBrowserStorefrontContentContactClient,
  createBrowserGameClient,
  createBrowserStorefrontDrawClient,
  createBrowserStorefrontPrizeShippingClient,
  createBrowserStorefrontPaymentClient,
  createIdempotencyKey,
  isAuthProblemError,
  isCardRegistrationProblemError,
  isDrawProblemError,
  isFulfillmentProblemError,
} from "../dist/browser.js";
import {
  createServerStorefrontClient,
} from "../dist/server.js";
import {
  createStorefrontCatalogClient,
  createCsrfManagedStorefrontPaymentClient,
  createStorefrontContentContactClient,
  createStorefrontDrawClient,
  createStorefrontIdentityClient,
  createStorefrontCurrentUserPointClient,
  createStorefrontMemberRankClient,
  createStorefrontPointProductClient,
  createStorefrontPaymentClient,
  createStorefrontPrizeShippingClient,
} from "../dist/index.js";
import {
  STOREFRONT_CLIENT_VERSION,
} from "../dist/constants.js";

const jsonResponse = (body, init = {}) =>
  new Response(JSON.stringify(body), {
    status: 200,
    headers: {
      "Content-Type": "application/json",
      ...init.headers,
    },
    ...init,
  });

test("prize listing preserves legacy cursor and transmits status group and limit", async () => {
  const calls = [];
  const client = createStorefrontPrizeShippingClient({ request: async input => { calls.push(input); return { data: {} }; } });
  await client.listPrizes();
  await client.listPrizes("MTIz");
  await client.listPrizes({ status_group: "stored", limit: 100 });
  await client.listPrizes({ status_group: "shipping", limit: 100, cursor: "scoped/cursor" });
  assert.deepEqual(calls.map(call => call.path), ["/me/prizes", "/me/prizes?cursor=MTIz", "/me/prizes?status_group=stored&limit=100", "/me/prizes?cursor=scoped%2Fcursor&status_group=shipping&limit=100"]);
});

test("account closure forwards explicit idempotency and CSRF with automatic retry disabled", async () => {
  const calls = [];
  const client = createStorefrontIdentityClient({ request: async input => { calls.push(input); return { data: {} }; } });
  await client.getAccountClosurePreview();
  await client.sendAccountClosureEmailCode({ csrf_token: "c".repeat(64) });
  const input = { confirmed: true, expected_point_balance: 12500, expected_unclaimed_prize_count: 3, password: "synthetic password" };
  await client.closeAccount(input, { csrf_token: "c".repeat(64), idempotency_key: "closure-synthetic-key" });
  assert.deepEqual(calls.map(call => call.path), ["/me/account-closure", "/me/account-closure/email-code", "/me/account-closure"]);
  assert.equal(calls[2].idempotency_key, "closure-synthetic-key");
  assert.equal(calls[2].headers["X-XSRF-TOKEN"], "c".repeat(64));
  assert.deepEqual(calls[2].body, input);
  assert.equal(calls[1].csrf, "required");
  assert.equal(calls[2].csrf, "required");
  assert.ok(calls.every(call => call.retry === false));
});

test("Paidy authorization uses CSRF, exact idempotency and no transport replay", async () => {
  const calls = [];
  const client = createStorefrontPaymentClient({request: async request => {calls.push(request); return {data: {status: "processing"}};}});
  const input = {paidy_payment_id: "pay_synthetic"};
  const result = await client.confirmPaidyAuthorization("synthetic-id", input, {csrf_token: "a".repeat(64), idempotency_key: "synthetic-key"});
  assert.equal(result.data.status, "processing");
  assert.deepEqual(calls[0].body, input);
  assert.equal(calls[0].path, "/payments/synthetic-id/paidy-authorizations");
  assert.equal(calls[0].method, "POST");
  assert.equal(calls[0].idempotency_key, "synthetic-key");
  assert.equal(calls[0].csrf, "required");
  assert.equal(calls[0].headers["X-XSRF-TOKEN"], "a".repeat(64));
  assert.equal(calls[0].retry, false);
});

test("Stripe sync, resume and cancellation preserve CSRF, cancellation trigger and idempotency", async () => {
  const calls = [];
  const transport = {request: async request => { calls.push(request); return {data: {status: "requires_action"}}; }};
  const csrfToken = "a".repeat(64);
  for (const [client, headers] of [
    [createStorefrontPaymentClient(transport), {csrf_token: csrfToken}],
    [createCsrfManagedStorefrontPaymentClient(transport), {}],
  ]) {
    const options = {...headers, timeout_ms: 5000};
    await client.syncStripePayment("opaque id", options);
    await client.resumeStripeCheckout("opaque id", {...options, idempotency_key: "resume-key"});
    await client.cancelStripeCheckout("opaque id", "user", {...options, idempotency_key: "cancel-key"});
    await client.cancelPayment("opaque id", {...options, idempotency_key: "notice-key"});
  }
  for (const offset of [0, 4]) {
    assert.deepEqual(calls.slice(offset, offset + 4).map(call => call.path), [
      "/payments/opaque%20id/stripe-sync", "/payments/opaque%20id/stripe-checkout-sessions",
      "/payments/opaque%20id/stripe-checkout-cancellations", "/payments/opaque%20id/cancellations",
    ]);
    assert.equal(calls[offset + 1].idempotency_key, "resume-key");
    assert.equal(calls[offset + 2].idempotency_key, "cancel-key");
    assert.equal(calls[offset + 3].body, undefined);
    assert.equal(calls[offset + 3].idempotency_key, "notice-key");
    assert.deepEqual(calls[offset + 2].body, {trigger: "user"});
  }
  assert.ok(calls.every(call => call.method === "POST" && call.csrf === "required" && call.retry === false && call.timeout_ms === 5000));
  assert.ok(calls.filter(call => call.path.endsWith("/cancellations")).every(call => call.body === undefined && call.headers["Content-Type"] === "application/json"));
  assert.ok(calls.slice(0, 4).every(call => call.headers["X-XSRF-TOKEN"] === csrfToken));
});

test("bodyless Stripe sync and resume reach fetch as authenticated JSON POSTs", async () => {
  const token = "b".repeat(64);
  const calls = [];
  const configuration = {
    ...browserConfig(async (url, init) => {
      if (url !== "/api/v2/auth/session") calls.push({ url, init });
      return jsonResponse({ id: "payment-id" });
    }),
    cookie_reader: () => token,
  };
  const explicit = createStorefrontPaymentClient(createBrowserStorefrontClient(configuration));
  const managed = createBrowserStorefrontPaymentClient(configuration);
  const resumeKey = "synthetic-stripe-resume-key";
  await explicit.syncStripePayment("payment-id", { csrf_token: token });
  await explicit.resumeStripeCheckout("payment-id", { csrf_token: token, idempotency_key: resumeKey });
  await managed.syncStripePayment("payment-id");
  await managed.resumeStripeCheckout("payment-id", { idempotency_key: resumeKey });
  const paths = ["stripe-sync", "stripe-checkout-sessions"];
  assert.deepEqual(calls.map(call => call.url), [...paths, ...paths].map(path => "/api/v2/payments/payment-id/" + path));
  for (const { url, init } of calls) {
    assert.equal(init.method, "POST");
    assert.equal(init.credentials, "include");
    assert.equal(init.body, undefined);
    assert.equal(init.headers.get("Content-Type"), "application/json");
    assert.equal(init.headers.get("X-XSRF-TOKEN"), token);
    assert.equal(init.headers.get("Idempotency-Key"), url.endsWith("/stripe-sync") ? null : resumeKey);
  }
});

test("Paidy checkout abandonment uses the same mutation boundary and returns the current payment", async () => {
  const calls = [];
  const transport = {request: async request => { calls.push(request); return { data: { status: "requires_action" } }; }};
  const input = {result: "closed"};
  const signal = new AbortController().signal;
  const options = {idempotency_key: "synthetic-key", signal, timeout_ms: 5000};
  const result = await createStorefrontPaymentClient(transport)
    .abandonPaidyCheckout("opaque id", input, {...options, csrf_token: "a".repeat(64)});
  await createCsrfManagedStorefrontPaymentClient(transport).abandonPaidyCheckout("opaque id", input, options);
  assert.equal(result.data.status, "requires_action");
  const request = {
    path: "/payments/opaque%20id/paidy-checkout-abandonments", method: "POST",
    body: input, ...options, csrf: "required", retry: false,
  };
  assert.deepEqual(calls, [{...request, headers: {"X-XSRF-TOKEN": "a".repeat(64)}}, request]);
});

test("payment method lookup and reference events preserve the transport boundary", async () => {
  const calls = [];
  const client = createStorefrontPaymentClient({request: async request => {calls.push(request); return {data: undefined};}});
  await client.listPaymentMethods("synthetic/product");
  assert.equal(calls[0].path, "/payment-methods?point_product_id=synthetic%2Fproduct");
  const body = {type: "redirect_started"};
  await client.recordPaymentClientEvent("0198a001-0000-7000-8000-000000000099", body, {csrf_token: "a".repeat(64)});
  assert.equal(calls[1].method, "POST");
  assert.equal(calls[1].csrf, "required");
  assert.equal(calls[1].retry, false);
  assert.deepEqual(calls[1].body, body);
  assert.equal(calls[1].headers["X-XSRF-TOKEN"], "a".repeat(64));
});

test("NetRideCash start returns the ordered opaque form action without interpreting provider fields", async () => {
  const action = {type: "form_post", url: "https://secure.tc-site.com/access", fields: [
    {name: "clientip", value: "0123456789"}, {name: "payment_code", value: "10055"},
    {name: "cookie", value: "0198a001000070008000000000000099"}, {name: "price", value: "3000"},
    {name: "sendid", value: "syntheticmember1"}, {name: "email", value: "synthetic@example.test"},
  ]};
  let request;
  const client = createStorefrontPaymentClient({request: async value => {request = value; return {data: {next_action: action}};}});
  const body = {point_product_id: "0198a001-0000-7000-8000-000000000099", payment_method: "netridecash"};
  const result = await client.startPayment(body, {csrf_token: "c".repeat(64), idempotency_key: "synthetic-payment-key"});
  assert.equal(request.path, "/payments");
  assert.deepEqual(request.body, body);
  assert.equal(request.csrf, "required");
  assert.equal(request.idempotency_key, "synthetic-payment-key");
  assert.deepEqual(result.data.next_action, action);
});

test("member rank facade uses thin browser and request-scoped server reads", async () => {
  const calls = [];
  const body = { data: { enabled: false, rank: null, period: null, rank_points: null,
    point_basis: null, transferred: null, promotion_bonus: null, breakdown: null,
    next_rank: null, maintain: null, demotion_protection: null, benefits: null, as_of: null } };
  const fetch = async (url, options) => {
    calls.push({ url: String(url), options });
    return jsonResponse(body, { headers: { "Cache-Control": "private, no-store", "Vary": "Cookie" } });
  };
  const browser = createStorefrontMemberRankClient(createBrowserStorefrontClient({
    base_url: "/api/v2", site_version: "1.0.0", default_timeout_ms: 1000, fetch,
  }));
  assert.deepEqual((await browser.getMyMemberRank()).data, body);
  await browser.listMemberRanks();
  assert.equal(calls[0].url, "/api/v2/me/member-rank");
  assert.equal(calls[1].url, "/api/v2/member-ranks");
  assert.equal(calls[0].options.credentials, "include");
  assert.equal(calls[0].options.method, "GET");
  assert.equal(calls[0].options.body, undefined);
  const server = createStorefrontMemberRankClient(createServerStorefrontClient({
    base_url: "https://api.example.test/api/v2", cookie_header: "synthetic=member-one",
    site_version: "1.0.0", default_timeout_ms: 1000, fetch,
  }));
  await server.getMyMemberRank();
  assert.equal(new Headers(calls[2].options.headers).get("Cookie"), "synthetic=member-one");
});

test("advertising validity and optional identity candidates preserve exact input", async () => {
  const calls = [];
  const transport = {
    request: async (options) => {
      calls.push(options);
      return { data: { valid: true } };
    },
  };
  const identity = createStorefrontIdentityClient(transport);
  await identity.validateAdvertisingCode("Ab12Cd34");
  assert.equal(calls[0].path, "/advertising-code-validation?advertising_code=Ab12Cd34");
  await identity.register({ full_name: "Synthetic Member", birth_date: "1990-01-01", email: "qa@example.test", password: "synthetic password", advertising_code: "Ab12Cd34" });
  assert.equal(calls[1].body.full_name, "Synthetic Member");
  assert.equal(calls[1].body.birth_date, "1990-01-01");
  await identity.startGoogleLogin({ advertising_code: "Ab12Cd34" }, {});
  await identity.startLineLogin({ advertising_code: "Ab12Cd34" }, {});
  for (const call of calls.slice(1)) {
    assert.equal(call.body.advertising_code, "Ab12Cd34");
    assert.equal(call.csrf, "required");
  }
  await identity.register({ full_name: "Synthetic Member", birth_date: "1990-01-01", email: "organic@example.test", password: "synthetic password" });
  assert.equal(Object.hasOwn(calls.at(-1).body, "advertising_code"), false);
});

test("game reads preserve paging, amount and publication without a player key", async () => {
  const paths = [];
  const transport = { request: async ({ path }) => paths.push(path) };
  const catalog = createStorefrontCatalogClient(transport);
  await catalog.listGameGachas({ limit: 2, cursor: "opaque-parent", category: "sample" });
  await catalog.getGameGacha("parent");
  await catalog.getGameLineup("parent", 10, "revision");
  await createStorefrontDrawClient(transport).listGameDraws({ cursor: "opaque-round" });
  assert.deepEqual(paths, ["/game-gachas?limit=2&cursor=opaque-parent&category=sample", "/game-gachas/parent",
    "/game-gachas/parent/lineups?betCoin=10&publicationRevisionId=revision", "/me/game-draws?cursor=opaque-round"]);
  assert.throws(() => catalog.getGameLineup("parent", 1.5, "revision"), TypeError);
  assert.throws(() => catalog.getGameGacha("../parent"), TypeError);
});

test("game transport never repeats a request or puts playerKey in a URL", async () => {
  const calls = [];
  const game = createBrowserGameClient({
    ...browserConfig(async (url, init) => {
      calls.push({ url, init });
      return new Response("", { status: 503 });
    }),
    csrf_initializer: async () => "a".repeat(64),
  });
  const id = "00000000-0000-4000-8000-000000000001";
  const body = { playerKey: "test-user-key", spinRequestId: "spin-001" };
  const requests = [
    () => game.session(id),
    () => game.balance(id, body.playerKey),
    () => game.spin(id, { ...body, betCoin: 1000 }),
    () => game.status(id, body),
    () => game.end(id, id, { ...body, winCoin: 100, multiplier: 0.1 }),
    () => game.cardAction(id, id, { ...body, action: "keep", requestId: "card-001" }),
  ];
  for (const request of requests) await assert.rejects(request());
  assert.equal(calls.length, 6);
  assert.ok(calls.every(({ url }) => !url.includes(body.playerKey)));
  assert.equal(calls[1].init.headers.get("X-Game-Player-Key"), body.playerKey);
  assert.equal(calls[2].init.headers.get("Idempotency-Key"), "game-spin:spin-001");
  assert.equal(calls[5].init.headers.get("Idempotency-Key"), "game-action:card-001");
});

const browserConfig = (fetch) => ({
  base_url: "/api/v2",
  site_version: "1.0.0",
  default_timeout_ms: 500,
  fetch,
});

test("pre-registration uses dedicated server authority and authenticated thin transport", async () => {
  const calls = [];
  const identity = createStorefrontIdentityClient({ request: async (input) => {
    calls.push(input);
    return { data: {}, metadata: {} };
  } });
  const input = { full_name: "Synthetic Member", birth_date: "1990-01-01", email: "prereg@example.test", password: "synthetic password" };
  await identity.preRegister(input);
  await identity.getPreRegistrationCampaign();
  await identity.getPreRegistrationBonus();
  assert.equal(calls[0].path, "/auth/pre-register");
  assert.equal(calls[0].method, "POST");
  assert.equal(calls[0].csrf, "required");
  assert.deepEqual(calls[0].body, input);
  assert.equal(calls[1].path, "/campaigns/pre-registration");
  assert.equal(calls[2].path, "/me/pre-registration-bonus");
});

test("SMS requirement is a recognizable non-retryable error on every member facade", async () => {
  let calls = 0;
  const client = createBrowserStorefrontClient(browserConfig(async () => {
    calls += 1;
    return jsonResponse({ type: "https://oripa.example/problems/sms-verification-required", title: "SMS required",
      status: 403, code: "SMS_VERIFICATION_REQUIRED", request_id: "sms-gate-fixture", retryable: false },
    { status: 403, headers: { "Content-Type": "application/problem+json" } });
  }));
  await assert.rejects(client.request({ path: "/me/wallet" }), (error) => {
    for (const guard of [isAuthProblemError, isDrawProblemError, isFulfillmentProblemError, isCardRegistrationProblemError]) {
      assert.equal(guard(error, "SMS_VERIFICATION_REQUIRED"), true);
    }
    return true;
  });
  assert.equal(calls, 1);
});

test("member rank filter stays optional, boolean and transport-only", async () => {
  const requests = [];
  const client = createStorefrontCatalogClient({ request: async (request) => {
    requests.push(request);
    return { data: { data: [], next_cursor: null }, metadata: {} };
  } });
  await client.listGachas();
  await client.listGachas({ member_rank_eligible_only: true, cursor: "opaque", limit: 2 });
  await client.listGachas({ member_rank_eligible_only: false });
  assert.equal(requests[0].path, "/gachas");
  assert.equal(requests[1].path, "/gachas?member_rank_eligible_only=true&limit=2&cursor=opaque");
  assert.equal(requests[2].path, "/gachas?member_rank_eligible_only=false");
  assert.throws(() => client.listGachas({ member_rank_eligible_only: "true" }), TypeError);
  assert.equal(requests.length, 3);
});

test("Login Catalog stays thin, separate from standard, and forwards authenticated transport", async () => {
  const requests = [];
  const client = createStorefrontCatalogClient({ request: async (request) => {
    requests.push(request);
    return { data: { items: [] }, metadata: {} };
  } });
  await client.listLoginGachas();
  await client.getLoginGacha("0198a001-0000-7000-8000-000000000011");
  assert.deepEqual(requests, [
    { path: "/login-gachas" },
    { path: "/login-gachas/0198a001-0000-7000-8000-000000000011" },
  ]);
  assert.throws(() => client.getLoginGacha("invalid/path"), TypeError);
  let request;
  const browser = createStorefrontCatalogClient(createBrowserStorefrontClient(browserConfig(async (url, init) => {
    request = { url, init };
    return jsonResponse({ data: { price_points: 0,
      conditions: { audience: "line_users", member_rank: null, purchase_count: { operator: "gte", value: 5 }, purchase_amount: null },
      eligibility: { eligible: false, used: false, reason: "purchase_count_not_eligible",
        purchase_progress: { purchase_count: 3, purchase_amount: 3000, purchase_count_remaining: 2, purchase_amount_remaining: null } } } });
  })));
  const result = await browser.getLoginGacha("0198a001-0000-7000-8000-000000000011");
  assert.equal(request.init.credentials, "include");
  assert.equal(result.data.data.price_points, 0);
  assert.equal(result.data.data.conditions.purchase_count.value, 5);
  assert.equal(result.data.data.eligibility.reason, "purchase_count_not_eligible");
  assert.equal(result.data.data.eligibility.purchase_progress.purchase_count_remaining, 2);
});

test("Package VersionとRuntime Versionを一致させる", async () => {
  const packageManifest = JSON.parse(
    await readFile(new URL("../package.json", import.meta.url), "utf8"),
  );
  assert.equal(packageManifest.version, STOREFRONT_CLIENT_VERSION);
});

test("Browser通信はCookie、Version Header、Response Metadataを固定する", async () => {
  let request;
  const client = createBrowserStorefrontClient(
    browserConfig(async (url, init) => {
      request = { url, init };
      return jsonResponse(
        { data: "ok" },
        {
          headers: {
            "X-Request-Id": "req_test",
            "X-Oripa-Api-Version": "2",
            "Idempotency-Replayed": "true",
          },
        },
      );
    }),
  );

  const result = await client.request({ path: "/transport-test" });
  assert.equal(request.url, "/api/v2/transport-test");
  assert.equal(request.init.credentials, "include");
  assert.equal(
    request.init.headers.get("X-Oripa-Client-Version"),
    STOREFRONT_CLIENT_VERSION,
  );
  assert.equal(request.init.headers.get("X-Oripa-Site-Version"), "1.0.0");
  assert.equal(result.metadata.request_id, "req_test");
  assert.equal(result.metadata.api_version, "2");
  assert.equal(result.metadata.idempotency_replayed, true);
});

test("Timeoutと外部AbortSignalを区別する", async () => {
  const abortAwareFetch = async (_url, init) =>
    await new Promise((_resolve, reject) => {
      init.signal.addEventListener(
        "abort",
        () => reject(init.signal.reason),
        { once: true },
      );
    });
  const timeoutClient = createBrowserStorefrontClient({
    ...browserConfig(abortAwareFetch),
    default_timeout_ms: 5,
  });
  await assert.rejects(
    timeoutClient.request({ path: "/timeout", retry: false }),
    (error) =>
      error instanceof StorefrontTransportError && error.code === "TIMEOUT",
  );

  const controller = new AbortController();
  const abortClient = createBrowserStorefrontClient(browserConfig(abortAwareFetch));
  const pending = abortClient.request({
    path: "/abort",
    signal: controller.signal,
  });
  controller.abort();
  await assert.rejects(
    pending,
    (error) =>
      error instanceof StorefrontTransportError && error.code === "ABORTED",
  );
});

test("Idempotency-Key付きMutationだけを同じKeyで最大1回再試行する", async () => {
  const calls = [];
  const key = createIdempotencyKey();
  const client = createBrowserStorefrontClient(
    browserConfig(async (_url, init) => {
      calls.push(init.headers.get("Idempotency-Key"));
      if (calls.length === 1) {
        return jsonResponse(
          { unavailable: true },
          { status: 503 },
        );
      }
      return jsonResponse({ data: "ok" });
    }),
  );
  await client.request({
    path: "/mutation",
    method: "POST",
    body: { value: "same" },
    idempotency_key: key,
  });
  assert.deepEqual(calls, [key, key]);

  let unsafeCalls = 0;
  const unsafe = createBrowserStorefrontClient(
    browserConfig(async () => {
      unsafeCalls += 1;
      return jsonResponse({ unavailable: true }, { status: 503 });
    }),
  );
  await assert.rejects(
    unsafe.request({ path: "/mutation", method: "POST" }),
    (error) =>
      error instanceof StorefrontTransportError &&
      error.code === "HTTP_ERROR" &&
      error.metadata.status === 503,
  );
  assert.equal(unsafeCalls, 1);
});

test("GETは502／503／504またはNetwork Errorだけを最大2回再試行する", async () => {
  let calls = 0;
  const client = createBrowserStorefrontClient(
    browserConfig(async () => {
      calls += 1;
      if (calls === 1) {
        throw new TypeError("synthetic fetch network failure");
      }
      if (calls === 2) {
        return jsonResponse({ unavailable: true }, { status: 502 });
      }
      return jsonResponse({ data: "ok" });
    }),
  );
  await client.request({ path: "/safe" });
  assert.equal(calls, 3);
});

test("409／422／429は自動再試行せずRetry-Afterを返す", async () => {
  for (const status of [409, 422, 429]) {
    let calls = 0;
    const client = createBrowserStorefrontClient(
      browserConfig(async () => {
        calls += 1;
        return jsonResponse(
          { rejected: true },
          { status, headers: { "Retry-After": "7" } },
        );
      }),
    );
    await assert.rejects(
      client.request({
        path: "/mutation",
        method: "POST",
        idempotency_key: createIdempotencyKey(),
      }),
      (error) =>
        error instanceof StorefrontTransportError &&
        error.metadata.status === status &&
        error.metadata.retry_after_seconds === 7,
    );
    assert.equal(calls, 1);
  }
});

test("RFC 9457 Problem DetailsをApiProblemErrorへ変換する", async () => {
  const client = createBrowserStorefrontClient(
    browserConfig(async () =>
      jsonResponse(
        {
          type: "urn:oripa:problem:validation-failed",
          title: "入力内容を確認してください",
          status: 422,
          code: "VALIDATION_FAILED",
          request_id: "req_problem",
          retryable: false,
          errors: { field: ["invalid"] },
        },
        {
          status: 422,
          headers: { "Content-Type": "application/problem+json" },
        },
      ),
    ),
  );
  await assert.rejects(
    client.request({ path: "/problem" }),
    (error) =>
      error instanceof ApiProblemError &&
      error.code === "VALIDATION_FAILED" &&
      error.request_id === "req_problem" &&
      error.errors.field[0] === "invalid",
  );
});

test("CSRFは設定可能なInitializerをMutation前に一度だけ呼ぶ", async () => {
  let csrfCalls = 0;
  const client = createBrowserStorefrontClient({
    ...browserConfig(async () => jsonResponse({ data: "ok" })),
    csrf_initializer: async ({ signal }) => {
      assert.equal(signal.aborted, false);
      csrfCalls += 1;
    },
  });
  await client.request({
    path: "/first",
    method: "POST",
    csrf: "required",
  });
  await client.request({
    path: "/second",
    method: "POST",
    csrf: "required",
  });
  assert.equal(csrfCalls, 1);
});

test("Browser認証ClientはSession EndpointでCSRFを初期化しCookieを追従する", async () => {
  const requests = [];
  let csrfCookie = "a".repeat(64);
  const transport = createBrowserStorefrontClient({
    ...browserConfig(async (url, init) => {
      requests.push({ url, init });
      if (url === "/api/v2/auth/session") {
        return jsonResponse({ authenticated: false, user: null });
      }
      if (url === "/api/v2/auth/login") {
        assert.equal(init.headers.get("X-XSRF-TOKEN"), "a".repeat(64));
        csrfCookie = "b".repeat(64);
        return jsonResponse({
          authenticated: true,
          user: {
            id: "0198a001-0000-7000-8000-000000000501",
            state: "active",
            email_verified: true,
          },
        });
      }
      assert.equal(url, "/api/v2/auth/logout");
      assert.equal(init.headers.get("X-XSRF-TOKEN"), "b".repeat(64));
      return new Response(null, { status: 204 });
    }),
    cookie_reader: () => csrfCookie,
  });
  const identity = createStorefrontIdentityClient(transport);

  const login = await identity.login({
    email: "fixture@example.test",
    password: "synthetic password",
  });
  assert.equal(login.data.authenticated, true);
  await identity.logout();

  assert.deepEqual(requests.map(({ url }) => url), [
    "/api/v2/auth/session",
    "/api/v2/auth/login",
    "/api/v2/auth/logout",
  ]);
  assert.equal(requests.every(({ init }) => init.credentials === "include"), true);
});

test("認証Facadeは6操作とEmail Verification PathをPublic Contractどおり構築する", async () => {
  const requests = [];
  const transport = createBrowserStorefrontClient({
    ...browserConfig(async (url, init) => {
      requests.push({ url, method: init.method });
      if (url.includes("/auth/email/verify/")) {
        return jsonResponse({ authenticated: true, user: null, redirect_path: "/" });
      }
      if (url.endsWith("/auth/register")) {
        return jsonResponse(
          {
            status: "pending_verification",
            user_id: "0198a001-0000-7000-8000-000000000502",
          },
          { status: 202 },
        );
      }
      if (url.endsWith("/verification-notification")) {
        return jsonResponse({ status: "accepted" }, { status: 202 });
      }
      return jsonResponse({ authenticated: false, user: null });
    }),
    csrf_initializer: async () => "c".repeat(64),
  });
  const identity = createStorefrontIdentityClient(transport);
  const userId = "0198a001-0000-7000-8000-000000000502";

  await identity.register({
    email: "fixture@example.test",
    password: "synthetic password",
  });
  await identity.getCurrentSession();
  await identity.resendEmailVerification({ user_id: userId });
  await identity.completeEmailVerification({
    user_id: userId,
    hash: "d".repeat(64),
  });

  assert.deepEqual(requests.map(({ url }) => url), [
    "/api/v2/auth/register",
    "/api/v2/auth/session",
    "/api/v2/auth/email/verification-notification",
    `/api/v2/auth/email/verify/${userId}/${"d".repeat(64)}`,
  ]);
});

test("LINE conversion uses credentialed read and CSRF-protected single-attempt mutations", async () => {
  const id = "0198a001-0000-7000-8000-000000000502";
  const token = "b".repeat(64);
  const seen = [];
  const transport = createBrowserStorefrontClient({
    ...browserConfig(async (url, init) => {
      assert.equal(init.credentials, "include");
      seen.push([url, init.method, new Headers(init.headers).get("X-XSRF-TOKEN"), init.body]);
      if (url.endsWith("/claim")) return jsonResponse({ data: { claim_token: token, expires_in_seconds: 120 } });
      if (url.endsWith("/delivered")) return new Response(null, { status: 204 });
      return jsonResponse({ data: [] });
    }),
    csrf_initializer: async () => "c".repeat(64),
  });
  const identity = createStorefrontIdentityClient(transport);
  await identity.getPendingConversionEvents();
  await identity.claimConversionEvent(id);
  await identity.deliverConversionEvent(id, { claim_token: token });
  assert.deepEqual(seen.map(([url, method, csrf]) => [url, method, csrf]), [
    ["/api/v2/me/conversion-events/pending", "GET", null],
    [`/api/v2/me/conversion-events/${id}/claim`, "POST", "c".repeat(64)],
    [`/api/v2/me/conversion-events/${id}/delivered`, "POST", "c".repeat(64)],
  ]);
  assert.deepEqual(JSON.parse(seen[2][3]), { claim_token: token });
  assert.throws(() => identity.claimConversionEvent("invalid-id"), TypeError);
});

test("認証Problem Codeを型付きGuardで判定する", () => {
  const error = new ApiProblemError({
    type: "https://oripa.example/problems/email-verification-required",
    title: "Email verification is required before login.",
    status: 403,
    code: "EMAIL_VERIFICATION_REQUIRED",
    request_id: "req_auth_problem",
    retryable: false,
  });

  assert.equal(isAuthProblemError(error), true);
  assert.equal(isAuthProblemError(error, "EMAIL_VERIFICATION_REQUIRED"), true);
  assert.equal(isAuthProblemError(error, "INVALID_CREDENTIALS"), false);

  const phoneUnavailable = new ApiProblemError({
    type: "https://oripa.example/problems/phone_number_unavailable",
    title: "This phone number is unavailable. Enter another phone number.",
    status: 409,
    code: "PHONE_NUMBER_UNAVAILABLE",
    request_id: "request-sms-phone-unavailable",
    retryable: false,
  });
  assert.equal(isAuthProblemError(phoneUnavailable, "PHONE_NUMBER_UNAVAILABLE"), true);
});

test("Draw Problem Codeは実在Codeだけを型付きGuardで判定する", () => {
  for (const code of [
    "INSUFFICIENT_POINTS",
    "GACHA_AUDIENCE_NOT_ELIGIBLE",
    "GACHA_MEMBER_RANK_NOT_ELIGIBLE",
    "GACHA_PURCHASE_COUNT_NOT_ELIGIBLE",
    "GACHA_PURCHASE_AMOUNT_NOT_ELIGIBLE",
    "DAILY_DRAW_LIMIT_EXCEEDED",
    "GACHA_NOT_DRAWABLE",
    "GACHA_SALES_PAUSED",
    "DRAW_COUNT_INSUFFICIENT",
    "INVALID_DRAW_REQUEST",
    "IDEMPOTENCY_KEY_REUSED",
    "IDEMPOTENCY_REQUEST_IN_PROGRESS",
  ]) {
    const error = new ApiProblemError({
      type: `https://oripa.example/problems/${code.toLowerCase()}`,
      title: "Draw request was rejected.",
      status: 409,
      code,
      request_id: `req_${code.toLowerCase()}`,
      retryable: false,
    });
    assert.equal(isDrawProblemError(error), true);
    assert.equal(isDrawProblemError(error, code), true);
  }

  const unknown = new ApiProblemError({
    type: "https://oripa.example/problems/unknown",
    title: "Unknown failure.",
    status: 500,
    code: "UNOBSERVED_DRAW_ERROR",
    request_id: "req_unknown_draw",
    retryable: false,
  });
  assert.equal(isDrawProblemError(unknown), false);
});

test("Server ClientはCookie転送とGET／HEADだけを許可する", async () => {
  let cookie;
  const client = createServerStorefrontClient({
    base_url: "https://api.example.test/api/v2",
    site_version: "1.0.0",
    default_timeout_ms: 500,
    cookie_header: "session=synthetic",
    fetch: async (_url, init) => {
      cookie = init.headers.get("Cookie");
      return jsonResponse({ data: "ok" });
    },
  });
  const head = await client.request({ path: "/me", method: "HEAD" });
  assert.equal(cookie, "session=synthetic");
  assert.equal(head.data, undefined);
  await assert.rejects(
    client.request({ path: "/mutation", method: "POST" }),
    /allows only GET and HEAD/,
  );
});

test("Package公開面はPublic ContractだけでAdmin／Webhook Exportがない", async () => {
  const packageJson = JSON.parse(
    await (await import("node:fs/promises")).readFile(
      new URL("../package.json", import.meta.url),
      "utf8",
    ),
  );
  assert.deepEqual(Object.keys(packageJson.exports).sort(), [
    ".",
    "./browser",
    "./server",
    "./types",
  ]);
  const types = await (await import("node:fs/promises")).readFile(
    new URL("../dist/types.d.ts", import.meta.url),
    "utf8",
  );
  assert.doesNotMatch(types, /admin|webhook/i);
  const generated = await (await import("node:fs/promises")).readFile(
    new URL("../src/generated/public.ts", import.meta.url),
    "utf8",
  );
  for (const operationId of [
    "listGachaCategories",
    "listGachaTags",
    "listGachas", "listGameGachas", "getGameGacha", "getGameLineup", "listGameDraws",
    "listPointProducts",
    "getGacha",
    "getGachaBySlug",
    "getGachaPresentation",
    "registerUser",
    "loginUser",
    "logoutUser",
    "resendUserEmailVerification",
    "verifyUserEmail",
    "getUserSession",
    "requestPasswordReset",
    "confirmPasswordReset",
    "createEmailChangeRequest",
    "completeEmailChange",
    "changeUserPassword",
    "getSmsVerificationStatus",
    "sendSmsVerification",
    "resendSmsVerification",
    "verifySmsCode",
    "startGoogleLogin",
    "completeGoogleOidc",
    "listExternalIdentities",
    "getLineFriendState",
    "startGoogleIdentityLink",
    "startGoogleReauthentication",
    "reauthenticateUserPassword",
    "unlinkGoogleIdentity",
    "listContentBanners",
    "listContentFooterPages",
    "listContentNotices",
    "getContentNotice",
    "getContentStaticPage",
    "createContactInquiry",
    "createDraw",
    "getDrawRequest",
  ]) {
    assert.match(generated, new RegExp(operationId));
  }
  assert.doesNotMatch(generated, /beginAdminLogin|verifyAdminMfa|Webhook/);
});

test("Identity FacadeはAccount SecurityとSMSをCSRF付き単一Requestで送る", async () => {
  const requests = [];
  const identity = createStorefrontIdentityClient({
    request: async (options) => {
      requests.push(options);
      return {
        data: { status: "accepted" },
        metadata: { status: 202, idempotency_replayed: false },
      };
    },
  });
  const options = { csrf_token: "d".repeat(64) };
  await identity.requestPasswordReset(
    { email: "fixture@example.test", redirect_path: "/" },
    options,
  );
  await identity.confirmPasswordReset(
    {
      user_id: "0198a001-0000-7000-8000-000000000301",
      token: "a".repeat(64),
      password: "valid fixture password",
    },
    options,
  );
  await identity.createEmailChangeRequest(
    { email: "changed@example.test", redirect_path: "/" },
    options,
  );
  await identity.completeEmailChange(
    {
      request_id: "0198a001-0000-7000-8000-000000000303",
      token: "b".repeat(64),
    },
    options,
  );
  await identity.changeUserPassword(
    {
      current_password: "valid fixture password",
      new_password: "new valid fixture password",
    },
    options,
  );
  await identity.getSmsVerificationStatus();
  await identity.sendSmsVerification({ phone: "090-1234-5678" }, options);
  await identity.resendSmsVerification(options);
  await identity.verifySmsCode(
    {
      challenge_id: "0198a001-0000-7000-8000-000000000302",
      code: "123456",
    },
    options,
  );

  assert.deepEqual(requests.map(({ path }) => path), [
    "/auth/password/forgot",
    "/auth/password/reset",
    "/me/email-change-requests",
    "/me/email-change-requests/0198a001-0000-7000-8000-000000000303/complete",
    "/me/password",
    "/me/sms-verification",
    "/me/sms-verification",
    "/me/sms-verification/resend",
    "/me/sms-verification/verify",
  ]);
  for (const request of requests.filter(({ method }) =>
    ["POST", "PUT"].includes(method))) {
    assert.equal(request.headers["X-XSRF-TOKEN"], "d".repeat(64));
    assert.equal(request.csrf, "required");
  }
});

test("Identity FacadeはGoogle／LINE Tokenを保持せずContractどおり送る", async () => {
  const requests = [];
  const identity = createStorefrontIdentityClient({
    request: async (options) => {
      requests.push(options);
      return {
        data: { status: "accepted" },
        metadata: { status: 200, idempotency_replayed: false },
      };
    },
  });
  const options = { csrf_token: "e".repeat(64) };
  await identity.startGoogleLogin({ return_path: "/" }, options);
  await identity.completeGoogleOidc({
    code: "authorization-code",
    state: "a".repeat(64),
    iss: "https://accounts.google.com",
  });
  await identity.listExternalIdentities();
  await identity.getLineFriendState();
  await identity.startGoogleIdentityLink({ return_path: "/" }, options);
  await identity.startGoogleReauthentication({ return_path: "/" }, options);
  await identity.reauthenticateUserPassword(
    { password: "valid fixture password" },
    options,
  );
  await identity.unlinkGoogleIdentity(options);
  await identity.startLineLogin({ return_path: "/" }, options);
  await identity.completeLineLogin({
    code: "line-authorization-code",
    state: "b".repeat(64),
  });
  await identity.startLineIdentityLink({ return_path: "/" }, options);
  await identity.startLineReauthentication({ return_path: "/" }, options);
  await identity.unlinkLineIdentity(options);

  assert.equal(requests[0].path, "/auth/external/google/start");
  assert.match(
    requests[1].path,
    /^\/auth\/external\/google\/callback\?code=authorization-code&state=a{64}&iss=/,
  );
  assert.equal(requests[2].path, "/me/external-identities");
  assert.equal(requests[3].path, "/me/line-friend-state");
  assert.equal(requests[4].path, "/me/external-identities/google/link");
  assert.equal(
    requests[5].path,
    "/me/external-identities/google/reauthenticate",
  );
  assert.equal(requests[6].path, "/me/password/reauthenticate");
  assert.equal(requests[7].path, "/me/external-identities/google");
  assert.equal(requests[7].method, "DELETE");
  assert.equal(requests[7].headers["X-XSRF-TOKEN"], "e".repeat(64));
  assert.equal(requests[8].path, "/auth/external/line/start");
  assert.match(
    requests[9].path,
    /^\/auth\/external\/line\/callback\?code=line-authorization-code&state=b{64}$/,
  );
  assert.equal(requests[10].path, "/me/external-identities/line/link");
  assert.equal(
    requests[11].path,
    "/me/external-identities/line/reauthenticate",
  );
  assert.equal(requests[12].path, "/me/external-identities/line");
  assert.equal(requests[12].method, "DELETE");
  assert.equal(requests[12].headers["X-XSRF-TOKEN"], "e".repeat(64));
  assert.throws(
    () =>
      identity.completeGoogleOidc({
        code: "",
        state: "invalid",
      }),
    /invalid/,
  );
  assert.throws(
    () =>
      identity.completeLineLogin({
        code: "",
        state: "invalid",
      }),
    /invalid/,
  );
});

test("Content／Contact Facadeは公開GETとCSRF付き問い合わせだけを送る", async () => {
  const requests = [];
  const client = createStorefrontContentContactClient({
    request: async (options) => {
      requests.push(options);
      return {
        data: { status: "accepted" },
        metadata: { status: 202, idempotency_replayed: false },
      };
    },
  });
  await client.listBanners();
  await client.listFooterPages();
  await client.listNotices({ limit: 20, cursor: "next" });
  await client.getNotice("0198a001-0000-7000-8000-000000000201");
  await client.getStaticPage("privacy");
  await client.submitContact(
    {
      name: "Fixture User",
      email: "fixture@example.test",
      phone: null,
      subject: "Fixture inquiry",
      body: "Public-safe fixture body.",
      website: "",
    },
    { csrf_token: "c".repeat(64), idempotency_key: "contact-submission-key" },
  );

  assert.equal(requests[0].path, "/content/banners");
  assert.equal(requests[1].path, "/content/footer-pages");
  assert.equal(requests[2].path, "/content/notices?limit=20&cursor=next");
  assert.equal(
    requests[3].path,
    "/content/notices/0198a001-0000-7000-8000-000000000201",
  );
  assert.equal(requests[4].path, "/content/pages/privacy");
  assert.equal(requests[5].path, "/contact-inquiries");
  assert.equal(requests[5].method, "POST");
  assert.equal(requests[5].headers["X-XSRF-TOKEN"], "c".repeat(64));
  assert.equal(requests[5].csrf, "required");
  assert.equal(requests[5].retry, false);
});

test("Browser Contact Clientは認証済み送信のCSRFと冪等性keyを保持する", async () => {
  const requests = [];
  const csrf = "c".repeat(64);
  const contact = createBrowserStorefrontContentContactClient({
    ...browserConfig(async (url, init) => {
      requests.push({ url, init });
      if (url === "/api/v2/auth/session") {
        return jsonResponse({ authenticated: true, user: { id: "0198a001-0000-7000-8000-000000000315" } });
      }
      assert.equal(url, "/api/v2/contact-inquiries");
      assert.equal(init.headers.get("X-XSRF-TOKEN"), csrf);
      assert.equal(init.headers.get("Idempotency-Key"), "contact-submission-key");
      return jsonResponse(
        {
          receipt_code: "CNT-0123456789ABCDEFGHIJ",
          status: "accepted",
          received_at: "2026-08-20T00:00:00Z",
          request_id: "request-contact-authenticated",
        },
        { status: 202 },
      );
    }),
    cookie_reader: () => csrf,
  });

  const result = await contact.submitContact({
    name: "Fixture User",
    email: "fixture@example.test",
    phone: null,
    subject: "Fixture inquiry",
    body: "Public-safe fixture body.",
    website: "",
  }, { idempotency_key: "contact-submission-key" });

  assert.equal(result.metadata.status, 202);
  assert.equal(result.data.status, "accepted");
  assert.deepEqual(requests.map(({ url }) => url), [
    "/api/v2/auth/session",
    "/api/v2/contact-inquiries",
  ]);
  assert.equal(requests.every(({ init }) => init.credentials === "include"), true);
});

test("Browser Contact Clientは認証済み送信とtyped errorを保持し自動再送しない", async () => {
  for (const problem of [
    {
      type: "https://oripa.example/problems/invalid-request",
      title: "The request is invalid.",
      status: 422,
      code: "INVALID_REQUEST",
      request_id: "request-contact-validation",
      retryable: false,
      errors: { email: ["The email field must be a valid email address."] },
    },
    {
      type: "https://oripa.example/problems/rate-limited",
      title: "Too many requests.",
      status: 429,
      code: "RATE_LIMITED",
      request_id: "request-contact-rate",
      retryable: true,
      retry_after_seconds: 3600,
    },
  ]) {
    let mutationCalls = 0;
    const contact = createBrowserStorefrontContentContactClient({
      ...browserConfig(async (url) => {
        if (url === "/api/v2/auth/session") {
          return jsonResponse({
            authenticated: true,
            user: {
              id: "0198a001-0000-7000-8000-000000000501",
              state: "active",
              email_verified: true,
            },
          });
        }
        mutationCalls += 1;
        return jsonResponse(problem, {
          status: problem.status,
          headers: { "Content-Type": "application/problem+json" },
        });
      }),
      cookie_reader: () => "d".repeat(64),
    });

    await assert.rejects(
      contact.submitContact({
        name: "Fixture User",
        email: "fixture@example.test",
        phone: null,
        subject: "Fixture inquiry",
        body: "Public-safe fixture body.",
        website: "",
      }, { idempotency_key: "contact-submission-key" }),
      (error) =>
        error instanceof ApiProblemError
        && error.code === problem.code
        && error.status === problem.status,
    );
    assert.equal(mutationCalls, 1);
  }

  const contact = createBrowserStorefrontContentContactClient({
    ...browserConfig(async (url) => {
      if (url === "/api/v2/auth/session") {
        return jsonResponse({ authenticated: true, user: null });
      }
      throw new TypeError("synthetic contact transport failure");
    }),
    cookie_reader: () => "e".repeat(64),
  });
  await assert.rejects(
    contact.submitContact({
      name: "Fixture User",
      email: "fixture@example.test",
      phone: null,
      subject: "Fixture inquiry",
      body: "Public-safe fixture body.",
      website: "",
    }, { idempotency_key: "contact-submission-key" }),
    (error) =>
      error instanceof StorefrontTransportError
      && error.code === "NETWORK_ERROR",
  );
});

test("Draw Facadeは単一Bulk Requestと同じIdempotency-KeyをTransportへ渡す", async () => {
  const requests = [];
  const draw = createStorefrontDrawClient({
    request: async (options) => {
      requests.push(options);
      return {
        data: { status: "completed" },
        metadata: { status: 200, idempotency_replayed: false },
      };
    },
  });
  const key = "0198a001-0000-7000-8000-000000000099";
  const csrf = "a".repeat(64);
  await draw.createDraw(
    "0198a001-0000-7000-8000-000000000011",
    1000,
    { idempotency_key: key, csrf_token: csrf, timeout_ms: 2000 },
  );
  await draw.getDrawRequest("0198a001-0000-7000-8000-000000000099");

  assert.equal(requests[0].method, "POST");
  assert.equal(
    requests[0].path,
    "/gachas/0198a001-0000-7000-8000-000000000011/draws",
  );
  assert.deepEqual(requests[0].body, { draw_count: 1000 });
  assert.equal(requests[0].idempotency_key, key);
  assert.equal(requests[0].headers["X-XSRF-TOKEN"], csrf);
  assert.equal(requests[0].csrf, "required");
  assert.equal(
    requests[1].path,
    "/draw-requests/0198a001-0000-7000-8000-000000000099",
  );
  assert.throws(
    () => draw.createDraw("valid", 2, { idempotency_key: key, csrf_token: csrf }),
    /draw_count is invalid/,
  );
});

test("Draw Facadeは100/1000結果と代表演出のobject/null/absentを変更しない", async () => {
  for (const count of [100, 1000]) {
    for (const presentation of [undefined, null, {
      rank: { id: "rank-public", name: "Awarded Rank" },
      video_snapshot: { id: "video-public", path: "/assets/snapshot.mp4" },
    }]) {
      const data = {
        results: Array.from({ length: count }, (_, index) => ({ id: `result-${index}`, sequence_number: index + 1 })),
        high_rank_results: [],
        ...(presentation === undefined ? {} : { presentation }),
      };
      const draw = createStorefrontDrawClient({ request: async () => ({ data, metadata: { status: 200 } }) });
      const post = await draw.createDraw("gacha-public", count, { idempotency_key: "full-results-key", csrf_token: "a".repeat(64) });
      const read = await draw.getDrawRequest("draw-public");
      assert.deepEqual(post.data, data);
      assert.deepEqual(read.data, data);
      assert.equal(read.data.results.length, count);
    }
  }
});

test("Draw FacadeはCurrent User履歴Read PathとOpaque Cursorだけを呼ぶ", async () => {
  const paths = [];
  const draw = createStorefrontDrawClient({
    request: async (options) => {
      paths.push(options.path);
      return {
        data: { items: [], next_cursor: null },
        metadata: { status: 200, idempotency_replayed: false },
      };
    },
  });

  await draw.listDrawHistory({ limit: 20, cursor: "opaque-cursor" });
  assert.deepEqual(paths, ["/me/draws?limit=20&cursor=opaque-cursor"]);
  assert.throws(
    () => draw.listDrawHistory({ limit: 101 }),
    /limit must be an integer/,
  );
});

test("Browser Draw ClientはCSRF初期化とCookie Headerを内部化し同じKeyでRetryする", async () => {
  const requests = [];
  const key = "0198a001-0000-7000-8000-000000000099";
  const csrf = "f".repeat(64);
  let drawCalls = 0;
  const draw = createBrowserStorefrontDrawClient({
    ...browserConfig(async (url, init) => {
      requests.push({ url, init });
      if (url === "/api/v2/auth/session") {
        return jsonResponse({ authenticated: true, user: null });
      }
      if (url.includes("/draw-requests/")) {
        assert.equal(init.method, "GET");
        assert.equal(init.headers.get("Idempotency-Key"), null);
        return jsonResponse({
          id: "0198a001-0000-7000-8000-000000000099",
          status: "completed",
        });
      }
      drawCalls += 1;
      assert.equal(init.headers.get("X-XSRF-TOKEN"), csrf);
      assert.equal(init.headers.get("Idempotency-Key"), key);
      if (drawCalls === 1) {
        return jsonResponse({ unavailable: true }, { status: 503 });
      }
      return jsonResponse({
        id: "0198a001-0000-7000-8000-000000000099",
        status: "completed",
      });
    }),
    cookie_reader: () => csrf,
  });

  const result = await draw.createDraw(
    "0198a001-0000-7000-8000-000000000011",
    10,
    { idempotency_key: key },
  );

  assert.equal(result.data.id, "0198a001-0000-7000-8000-000000000099");
  const reloaded = await draw.getDrawRequest(result.data.id);
  assert.equal(reloaded.data.id, result.data.id);
  assert.deepEqual(requests.map(({ url }) => url), [
    "/api/v2/auth/session",
    "/api/v2/gachas/0198a001-0000-7000-8000-000000000011/draws",
    "/api/v2/gachas/0198a001-0000-7000-8000-000000000011/draws",
    "/api/v2/draw-requests/0198a001-0000-7000-8000-000000000099",
  ]);
  assert.equal(drawCalls, 2);
  assert.equal(requests.every(({ init }) => init.credentials === "include"), true);
});

test("Browser Draw ClientはCSRF Problemを型付きErrorとして返す", async () => {
  const csrf = "c".repeat(64);
  const draw = createBrowserStorefrontDrawClient({
    ...browserConfig(async (url) => {
      if (url === "/api/v2/auth/session") {
        return jsonResponse({ authenticated: true, user: null });
      }
      return jsonResponse(
        {
          type: "https://oripa.example/problems/csrf-token-mismatch",
          title: "CSRF token mismatch.",
          status: 419,
          code: "CSRF_TOKEN_MISMATCH",
          request_id: "req_draw_csrf",
          retryable: false,
        },
        { status: 419, headers: { "Content-Type": "application/problem+json" } },
      );
    }),
    cookie_reader: () => csrf,
  });

  await assert.rejects(
    draw.createDraw(
      "0198a001-0000-7000-8000-000000000011",
      1,
      { idempotency_key: "draw-csrf-fixture-key" },
    ),
    (error) => isDrawProblemError(error, "CSRF_TOKEN_MISMATCH"),
  );
});

test("Prize Shipping FacadeはUser Prize一覧／詳細のCanonical Pathだけを送る", async () => {
  const paths = [];
  const prizeShipping = createStorefrontPrizeShippingClient({
    request: async (options) => {
      paths.push(options.path);
      return {
        data: { items: [], next_cursor: null },
        metadata: { status: 200, idempotency_replayed: false },
      };
    },
  });
  await prizeShipping.listPrizes("opaque-cursor");
  await prizeShipping.getPrize("0198a001-0000-7000-8000-000000000120");

  assert.deepEqual(paths, [
    "/me/prizes?cursor=opaque-cursor",
    "/me/prizes/0198a001-0000-7000-8000-000000000120",
  ]);
});

test("Browser Fulfillment ClientはCSRFを隠蔽し冪等Mutationだけ同一Keyで再試行する", async () => {
  const requests = [];
  const addressKey = "shipping-address-browser-key-0001";
  const exchangeKey = "prize-exchange-browser-key-0001";
  const shippingKey = "shipping-request-browser-key-0001";
  let createAttempts = 0;
  const client = createBrowserStorefrontPrizeShippingClient({
    ...browserConfig(async (url, init) => {
      requests.push({ url, init });
      if (url === "/api/v2/auth/session") {
        return jsonResponse({ authenticated: true, user: null });
      }
      if (url === "/api/v2/me/shipping-addresses" && init.method === "POST") {
        createAttempts += 1;
        if (createAttempts === 1) {
          return jsonResponse({ unavailable: true }, { status: 503 });
        }
        return jsonResponse({ id: "address-public-id" }, { status: 201 });
      }
      if (url.endsWith("/address-public-id") && init.method === "GET") {
        return jsonResponse({ id: "address-public-id" });
      }
      return jsonResponse({ id: "mutation-result" });
    }),
    cookie_reader: () => "f".repeat(64),
  });

  await client.createShippingAddress(
    {
      recipient_name: "Fixture User",
      postal_code: "000-0000",
      prefecture: "Fixture",
      city: "Fixture City",
      street: "1-2-3",
      building: null,
      phone_number: "000-0000-0000",
    },
    { idempotency_key: addressKey },
  );
  await client.getShippingAddress("address-public-id");
  await client.exchangePrizes(
    ["prize-public-id"],
    { idempotency_key: exchangeKey },
  );
  await client.createShippingRequest(
    "address-public-id",
    ["prize-public-id"],
    { idempotency_key: shippingKey },
  );

  const mutations = requests.filter(({ init }) => init.method === "POST");
  assert.equal(createAttempts, 2);
  assert.deepEqual(
    mutations.map(({ init }) => init.headers.get("Idempotency-Key")),
    [addressKey, addressKey, exchangeKey, shippingKey],
  );
  assert.equal(
    mutations.every(({ init }) => init.headers.get("X-XSRF-TOKEN") === "f".repeat(64)),
    true,
  );
  assert.equal(requests.every(({ init }) => init.credentials === "include"), true);
});

test("Address update／deleteは通信結果不明時に自動再送せずGET照合を利用できる", async () => {
  let mutationCalls = 0;
  const client = createBrowserStorefrontPrizeShippingClient({
    ...browserConfig(async (url, init) => {
      if (url === "/api/v2/auth/session") {
        return jsonResponse({ authenticated: true, user: null });
      }
      if (["PUT", "DELETE"].includes(init.method)) {
        mutationCalls += 1;
        throw new TypeError("synthetic unknown network result");
      }
      return jsonResponse({ id: "address-public-id" });
    }),
    cookie_reader: () => "e".repeat(64),
  });
  const address = {
    recipient_name: "Fixture User",
    postal_code: "000-0000",
    prefecture: "Fixture",
    city: "Fixture City",
    street: "1-2-3",
    building: null,
    phone_number: "000-0000-0000",
  };

  await assert.rejects(
    client.updateShippingAddress("address-public-id", address),
    (error) => error instanceof StorefrontTransportError && error.code === "NETWORK_ERROR",
  );
  await assert.rejects(
    client.deleteShippingAddress("address-public-id"),
    (error) => error instanceof StorefrontTransportError && error.code === "NETWORK_ERROR",
  );
  assert.equal(mutationCalls, 2);
  const reconciled = await client.getShippingAddress("address-public-id");
  assert.equal(reconciled.data.id, "address-public-id");
});

test("Fulfillment Problem Codeは実在Codeだけを型付きGuardで判定する", () => {
  for (const code of [
    "PRIZE_NOT_EXCHANGEABLE",
    "PRIZE_NOT_SHIPPABLE",
    "PRIZE_ON_PAYMENT_HOLD",
    "IDEMPOTENCY_KEY_REUSED",
    "CONCURRENT_OPERATION_RETRY_EXHAUSTED",
    "SHIPPING_ADDRESS_NOT_FOUND",
    "SMS_VERIFICATION_REQUIRED",
  ]) {
    const error = new ApiProblemError({
      type: `https://oripa.example/problems/${code.toLowerCase()}`,
      title: "Fulfillment request was rejected.",
      status: 409,
      code,
      request_id: `req_${code.toLowerCase()}`,
      retryable: false,
    });
    assert.equal(isFulfillmentProblemError(error), true);
    assert.equal(isFulfillmentProblemError(error, code), true);
  }

  const unknown = new ApiProblemError({
    type: "https://oripa.example/problems/unknown",
    title: "Unknown failure.",
    status: 500,
    code: "UNOBSERVED_FULFILLMENT_ERROR",
    request_id: "req_unknown_fulfillment",
    retryable: false,
  });
  assert.equal(isFulfillmentProblemError(unknown), false);
});

test("Catalog FacadeはPublic GETだけを決定的なPathへ送る", async () => {
  const paths = [];
  const catalog = createStorefrontCatalogClient({
    request: async (options) => {
      paths.push(options.path);
      return {
        data: { data: [] },
        metadata: { status: 200, idempotency_replayed: false },
      };
    },
  });
  await catalog.listGachaCategories();
  await catalog.listGachaTags();
  await catalog.listGachas({
    limit: 20,
    cursor: "opaque-cursor",
    category: "cards",
    tag: "featured",
  });
  await catalog.getGacha("Ab3Def7Gh9J");
  await catalog.getGachaBySlug("fixture-catalog");
  await catalog.getGachaPresentation(
    "Ab3Def7Gh9J",
  );
  assert.deepEqual(paths, [
    "/gacha-categories",
    "/gacha-tags",
    "/gachas?limit=20&cursor=opaque-cursor&category=cards&tag=featured",
    "/gachas/Ab3Def7Gh9J",
    "/gachas/by-slug/fixture-catalog",
    "/gacha-presentations/Ab3Def7Gh9J",
  ]);
  assert.throws(
    () => catalog.listGachas({ limit: 101 }),
    /limit must be an integer/,
  );
});

test("Point Product FacadeはCanonical一覧Pathだけを呼ぶ", async () => {
  const paths = [];
  const products = createStorefrontPointProductClient({
    request: async (options) => {
      paths.push(options.path);
      return {
        data: { data: [] },
        metadata: { status: 200, idempotency_replayed: false },
      };
    },
  });

  await products.listPointProducts();
  assert.deepEqual(paths, ["/point-products"]);
});

test("Current User Point Facadeは認証済みRead PathとCursorだけを呼ぶ", async () => {
  const paths = [];
  const points = createStorefrontCurrentUserPointClient({
    request: async (options) => {
      paths.push(options.path);
      return {
        data: options.path === "/me/wallet"
          ? { paid_points: 800, free_points: 200, total_points: 1000 }
          : { items: [], next_cursor: null },
        metadata: { status: 200, idempotency_replayed: false },
      };
    },
  });

  await points.getWallet();
  await points.listPointLedgerEntries({ limit: 20, cursor: "opaque-cursor" });
  assert.deepEqual(paths, [
    "/me/wallet",
    "/me/point-ledgers?limit=20&cursor=opaque-cursor",
  ]);
  assert.throws(
    () => points.listPointLedgerEntries({ limit: 101 }),
    /limit must be an integer/,
  );
});

test("Payment FacadeはBootstrap・作成・履歴・未払い再開・カード管理Pathを固定する", async () => {
  const requests = [];
  const payments = createStorefrontPaymentClient({
    request: async (options) => {
      requests.push(options);
      return {
        data: options.path === "/payments/payment-id"
          ? {
              grant: {
                paid_points: 10000,
                bonus_points: 1000,
                limited_bonus_points: 2000,
                total_points: 13000,
              },
            }
          : {},
        metadata: { status: 200, idempotency_replayed: false },
      };
    },
  });
  const csrfToken = "a".repeat(64);
  await payments.getPaymentCardUiBootstrap();
  await payments.startPayment(
    { point_product_id: "plan-id", payment_method: "paypay" },
    { csrf_token: csrfToken, idempotency_key: "start-key" },
  );
  const payment = await payments.getPayment("payment-id");
  await payments.listPayments({ view: "unpaid", limit: 20, cursor: "next" });
  await payments.resumeUnpaidPayment("payment-id", { csrf_token: csrfToken });
  await payments.listCards();
  await payments.startCardRegistration(
    { card_token: "tok_registration_fixture" },
    { csrf_token: csrfToken, idempotency_key: "card-registration-key" },
  );
  await payments.getCardRegistration("registration-id");
  await payments.reconcileCardRegistration("registration-id", {
    csrf_token: csrfToken,
  });
  await payments.cancelCardRegistration("registration-id", {
    csrf_token: csrfToken,
  });
  await payments.createCardRegistrationIntent({
    csrf_token: csrfToken,
    idempotency_key: "card-intent-key",
  });
  await payments.completeCardRegistration(
    "intent-id",
    { provider_card_id: "provider-card-id" },
    { csrf_token: csrfToken },
  );
  await payments.deleteCard("card-id", { csrf_token: csrfToken });
  assert.deepEqual(requests.map(({ path }) => path), [
    "/me/payment-card-ui-bootstrap",
    "/payments",
    "/payments/payment-id",
    "/me/payments?view=unpaid&limit=20&cursor=next",
    "/payments/payment-id/resume",
    "/me/payment-cards",
    "/me/payment-card-registrations",
    "/me/payment-card-registrations/registration-id",
    "/me/payment-card-registrations/registration-id/reconcile",
    "/me/payment-card-registrations/registration-id/cancel",
    "/me/payment-card-registration-intents",
    "/me/payment-card-registration-intents/intent-id/complete",
    "/me/payment-cards/card-id",
  ]);
  assert.equal(requests[0].method, undefined);
  assert.equal(requests[0].csrf, undefined);
  assert.equal(requests[1].idempotency_key, "start-key");
  assert.equal(requests[4].method, "POST");
  assert.deepEqual(requests[4].body, {});
  assert.equal(requests[4].headers["X-XSRF-TOKEN"], csrfToken);
  assert.equal(requests[4].csrf, "required");
  assert.equal(requests[4].retry, false);
  assert.equal(requests[6].method, "POST");
  assert.deepEqual(requests[6].body, { card_token: "tok_registration_fixture" });
  assert.equal(requests[6].headers["X-XSRF-TOKEN"], csrfToken);
  assert.equal(requests[6].idempotency_key, "card-registration-key");
  assert.equal(requests[6].csrf, "required");
  assert.equal(requests[7].method, undefined);
  assert.equal(requests[8].method, "POST");
  assert.equal(requests[8].retry, false);
  assert.equal(requests[9].method, "POST");
  assert.equal(requests[9].retry, false);
  assert.equal(requests[10].idempotency_key, "card-intent-key");
  assert.deepEqual(payment.data.grant, {
    paid_points: 10000,
    bonus_points: 1000,
    limited_bonus_points: 2000,
    total_points: 13000,
  });
});

test("Browser Payment FacadeはCSRFをTransport管理へ委譲する", async () => {
  const calls = [];
  const client = createBrowserStorefrontPaymentClient(browserConfig(async (url, init) => {
    calls.push({ url, init });
    if (url.endsWith("/sanctum/csrf-cookie")) {
      return jsonResponse({ initialized: true });
    }
    if (url.endsWith("/payments/payment-id/resume")) {
      return jsonResponse({
        payment_id: "payment-id",
        next_action: {
          type: "redirect",
          url: "https://pay.test.fincode.jp/session/existing",
        },
      });
    }
    return jsonResponse({ id: "payment-id" }, { status: 201 });
  }));
  await client.getPaymentCardUiBootstrap();
  assert.equal(calls.at(-1).url, "/api/v2/me/payment-card-ui-bootstrap");
  assert.equal(calls.at(-1).init.method, "GET");
  await client.startPayment(
    { point_product_id: "plan-id", payment_method: "virtual_account" },
    { idempotency_key: "browser-payment-key" },
  );
  assert.equal(calls.at(-1).url, "/api/v2/payments");
  assert.equal(calls.at(-1).init.headers.get("Idempotency-Key"), "browser-payment-key");
  const resumed = await client.resumeUnpaidPayment("payment-id");
  assert.equal(calls.at(-1).url, "/api/v2/payments/payment-id/resume");
  assert.equal(calls.at(-1).init.method, "POST");
  assert.equal(calls.at(-1).init.body, "{}");
  assert.equal(calls.at(-1).init.headers.get("Content-Type"), "application/json");
  assert.equal(calls.at(-1).init.credentials, "include");
  assert.deepEqual(resumed.data, {
    payment_id: "payment-id",
    next_action: {
      type: "redirect",
      url: "https://pay.test.fincode.jp/session/existing",
    },
  });
  await client.createCardRegistrationIntent({
    idempotency_key: "browser-card-intent-key",
  });
  assert.equal(calls.at(-1).url, "/api/v2/me/payment-card-registration-intents");
  assert.equal(calls.at(-1).init.method, "POST");
  assert.equal(calls.at(-1).init.body, "{}");
  assert.equal(calls.at(-1).init.headers.get("Content-Type"), "application/json");
  assert.equal(calls.at(-1).init.headers.get("Idempotency-Key"), "browser-card-intent-key");
  assert.equal(calls.at(-1).init.credentials, "include");
  await client.startCardRegistration(
    { card_token: "tok_browser_registration_fixture" },
    { idempotency_key: "browser-registration-key" },
  );
  assert.equal(calls.at(-1).url, "/api/v2/me/payment-card-registrations");
  assert.equal(calls.at(-1).init.method, "POST");
  assert.equal(
    calls.at(-1).init.body,
    JSON.stringify({ card_token: "tok_browser_registration_fixture" }),
  );
  assert.equal(calls.at(-1).init.headers.get("Idempotency-Key"), "browser-registration-key");
  await client.getCardRegistration("registration-id");
  assert.equal(calls.at(-1).url, "/api/v2/me/payment-card-registrations/registration-id");
  await client.reconcileCardRegistration("registration-id");
  assert.equal(
    calls.at(-1).url,
    "/api/v2/me/payment-card-registrations/registration-id/reconcile",
  );
  await client.cancelCardRegistration("registration-id");
  assert.equal(
    calls.at(-1).url,
    "/api/v2/me/payment-card-registrations/registration-id/cancel",
  );
});

test("Card Registration state machineとtyped Problemsを公開する", () => {
  assert.deepEqual(CARD_REGISTRATION_INCOMPLETE_STATUSES, [
    "pending",
    "requires_action",
  ]);
  assert.deepEqual(CARD_REGISTRATION_TERMINAL_STATUSES, [
    "completed",
    "failed",
    "canceled",
    "expired",
  ]);
  const error = new ApiProblemError({
    type: "https://oripa.example/problems/card-registration-unavailable",
    title: "The card registration status is temporarily unavailable.",
    status: 503,
    code: "CARD_REGISTRATION_UNAVAILABLE",
    request_id: "0198a001-0000-7000-8000-000000009801",
    retryable: true,
  });
  assert.equal(isCardRegistrationProblemError(error), true);
  assert.equal(
    isCardRegistrationProblemError(error, "CARD_REGISTRATION_UNAVAILABLE"),
    true,
  );
  assert.equal(isCardRegistrationProblemError(error, "CARD_REGISTRATION_FAILED"), false);
});

test("UnivaPay charge reporting is an owned CSRF mutation without automatic retry", async () => {
  const calls = [];
  const client = createStorefrontPaymentClient({request: async (request) => { calls.push(request); return {data: {status: "requires_action"}}; }});
  const charge = {charge_id: "0198a001-0000-7000-8000-000000000099"};
  const csrf = "a".repeat(64);
  const result = await client.reportUnivapayCharge("payment-id", charge, {csrf_token: csrf});
  assert.equal(result.data.status, "requires_action");
  assert.equal(calls[0].path, "/payments/payment-id/univapay-charges");
  assert.equal(calls[0].method, "POST");
  assert.deepEqual(calls[0].body, charge);
  assert.equal(calls[0].headers["X-XSRF-TOKEN"], csrf);
  assert.equal(calls[0].csrf, "required");
  assert.equal(calls[0].retry, false);
  assert.throws(() => client.reportUnivapayCharge("../other", charge, {csrf_token: csrf}), TypeError);
});

test("shipping policy reads and minimum errors retain exact decimal details", async () => {
  const { isShippingMinimumPointsProblemError } = await import("../dist/index.js");
  const calls = [];
  const policy = {minimum_points: "9007199254740991", effective_required_points: "9007199254740991", revision: 2, zero_total_allowed: false};
  const client = createStorefrontPrizeShippingClient({request: async (options) => {calls.push(options); return {data: policy};}});
  assert.deepEqual((await client.getShippingPolicy()).data, policy);
  assert.equal(calls[0].path, "/me/shipping-policy");
  const detail = {type: "https://oripa.example/problems/shipping_minimum_points_not_met", title: "Minimum", status: 409, code: "SHIPPING_MINIMUM_POINTS_NOT_MET", request_id: "request", retryable: false, minimum_points: "9007199254740991", effective_required_points: "9007199254740991", selected_total_points: "0", shortfall_points: "9007199254740991", setting_revision: 2};
  const error = new ApiProblemError(detail);
  assert.equal(isShippingMinimumPointsProblemError(error), true);
  assert.equal(isFulfillmentProblemError(error), true);
  assert.equal(error.shortfall_points, "9007199254740991");
  assert.equal(isShippingMinimumPointsProblemError(new ApiProblemError({...detail, shortfall_points: 9007199254740991})), false);
});
