import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

import {
  ApiProblemError,
  StorefrontTransportError,
  createBrowserGameClient,
  createBrowserStorefrontClient,
  createBrowserStorefrontContentContactClient,
  isAuthProblemError,
} from "@oripa/storefront-client/browser";
import {
  createServerStorefrontClient,
} from "@oripa/storefront-client/server";
import { createStorefrontCatalogClient, createStorefrontDrawClient, createStorefrontMemberRankClient, createStorefrontPaymentClient } from "@oripa/storefront-client";
import { PAYMENT_FOUNDATION_FIXTURES } from "../dist/payment-foundation.js";
import {
  SiteManifestValidationError,
  validateSiteManifest,
} from "@oripa/site-schema";

import {
  CAPABILITY_SITE_MANIFEST_FIXTURE,
  MINIMAL_SITE_MANIFEST_FIXTURE,
  PLATFORM_COMPATIBILITY_FIXTURE,
  PUBLIC_ACCOUNT_SECURITY_FIXTURE,
  PUBLIC_ACCOUNT_SECURITY_PROBLEM_FIXTURES,
  PUBLIC_AUTH_FIXTURE,
  PUBLIC_ADVERTISING_ATTRIBUTION_FIXTURES,
  PUBLIC_CONTACT_FIXTURE,
  PUBLIC_CONTACT_PROBLEM_FIXTURES,
  PUBLIC_CATALOG_FIXTURE,
  PUBLIC_GACHA_CATALOG_DISPLAY_FIXTURES,
  PUBLIC_GACHA_PRESENTATION_FIXTURE,
  PUBLIC_LOGIN_GACHA_ELIGIBILITY_FIXTURES,
  PUBLIC_CONTENT_FIXTURE,
  PUBLIC_IDENTITY_RECOVERY_FIXTURE,
  PUBLIC_SMS_VERIFICATION_FIXTURES,
  PUBLIC_PRE_REGISTRATION_FIXTURES,
  PUBLIC_MEMBER_RANK_FIXTURES,
  PUBLIC_MEMBER_RANK_LIST_FIXTURE,
  PUBLIC_EXTERNAL_IDENTITY_FIXTURE,
  PUBLIC_LINE_FRIEND_STATE_FIXTURES,
  PUBLIC_LINE_FRIEND_STATE_PROBLEM_FIXTURES,
  PUBLIC_FOOTER_PAGES_FIXTURE,
  PUBLIC_TOP_BANNERS_FIXTURE,
  PUBLIC_DRAW_FIXTURE,
  PUBLIC_DRAW_HISTORY_FIXTURES,
  PUBLIC_DRAW_HISTORY_PROBLEM_FIXTURES,
  PUBLIC_PARTIAL_REMAINING_DRAW_FIXTURE,
  PUBLIC_POINT_PRODUCT_FIXTURES,
  PUBLIC_POINT_BALANCE_FIXTURES,
  PUBLIC_POINT_HISTORY_FIXTURES,
  PUBLIC_POINT_READ_PROBLEM_FIXTURES,
  PUBLIC_PAYMENT_GRANT_FIXTURES,
  PUBLIC_PAYMENT_CARD_CAPACITY_FIXTURES,
  PUBLIC_PAYMENT_CARD_REGISTRATION_FIXTURES,
  PUBLIC_PAYMENT_CARD_REGISTRATION_PROBLEM_FIXTURES,
  PUBLIC_PAYMENT_CARD_UI_BOOTSTRAP_FIXTURES,
  PUBLIC_DRAW_PROBLEM_FIXTURES,
  PUBLIC_FULFILLMENT_PROBLEM_FIXTURES,
  PUBLIC_SHIPPING_REQUEST_FIXTURE,
  PUBLIC_USER_PRIZE_FIXTURE,
  PUBLIC_SHIPPING_ONLY_PRIZE_FIXTURE,
  PUBLIC_EXCHANGE_ONLY_PRIZE_FIXTURE,
  PUBLIC_CONTRACT_FIXTURE,
  PUBLIC_RESPONSE_METADATA_FIXTURE,
  TestkitAssertionError,
  UnexpectedMockRequestError,
  assertBrowserRequestBoundary,
  assertCompatibleSiteManifest,
  assertDrawProblemDetails,
  assertFulfillmentProblemDetails,
  assertProblemDetails,
  assertPublicRequestBoundary,
  assertResponseMetadata,
  assertServerSafeRequest,
  PUBLIC_GAME_CATALOG_FIXTURES,
  PUBLIC_GAME_FIXTURES,
  createMockFetch,
} from "../dist/index.js";

test("Login eligibility preserves anonymous null progress and per-Gacha usage", () => {
  const fixtures = PUBLIC_LOGIN_GACHA_ELIGIBILITY_FIXTURES;
  assert.equal(fixtures.anonymous.purchase_progress, null);
  assert.equal(fixtures.purchase_required.reason, "purchase_count_not_eligible");
  assert.equal(fixtures.purchase_required.purchase_progress.purchase_count_remaining, 2);
  assert.equal(fixtures.eligible.purchase_progress.purchase_count_remaining, null);
  assert.equal(fixtures.used.reason, "already_used");
  assert.equal(fixtures.eligible.used, false);
});

test("景品Lineupは同Rankの全景品画像と個別総在庫を公開する", () => {
  const { ranks } = PUBLIC_CATALOG_FIXTURE.data;
  const prizes = PUBLIC_CATALOG_FIXTURE.data.prizes.filter((prize) => prize.rank_id === ranks[0].rank_id);
  assert.equal(ranks[0].show_total_stock, true);
  assert.deepEqual(prizes.map((prize) => prize.total_inventory), [3, 5, 2]);
  assert.deepEqual(prizes.map((prize) => prize.shipping_only), [true, false, false]);
  assert.deepEqual(prizes.map((prize) => prize.display_order), [10, 20, 30]);
  assert.equal(new Set(prizes.map((prize) => prize.presentation_asset.id)).size, 3);
  for (const prize of prizes) {
    assert.equal(prize.rank_id, ranks[0].rank_id);
    assert.match(prize.presentation_asset.path, /^\/api\/v2\/content\/assets\//);
  }
  const hiddenStock = PUBLIC_CATALOG_FIXTURE.data.prizes.filter((prize) => prize.rank_id === ranks[1].rank_id);
  assert.equal(ranks[1].show_total_stock, false);
  assert.equal(hiddenStock.length, 1);
  assert.equal(hiddenStock[0].total_inventory, 4);
  assert.equal(hiddenStock[0].presentation_asset, null);
  const award = PUBLIC_DRAW_FIXTURE.prize_counts[0];
  assert.deepEqual(award.rank_lineup_image, ranks[0].lineup_image);
  assert.notEqual(award.prize.presentation_asset.id, award.rank_lineup_image.id);
  assert.equal("total_inventory" in award, false);
});

test("Testkit VersionとClient bundle metadataを一致させる", async () => {
  const packageManifest = JSON.parse(
    await readFile(new URL("../package.json", import.meta.url), "utf8"),
  );
  assert.equal(
    packageManifest.version,
    packageManifest.oripaCompatibility.storefrontClientVersion,
  );
  assert.equal(
    packageManifest.dependencies["@oripa/storefront-client"],
    `workspace:${packageManifest.version}`,
  );
});

test("game catalog and member history use the packaged read clients", async () => {
  const mock = createMockFetch();
  const client = createBrowserStorefrontClient({
    base_url: "/api/v2", site_version: "1.0.0", default_timeout_ms: 1000, fetch: mock.fetch,
  });
  const catalog = createStorefrontCatalogClient(client);
  const { page, detail, ended, lineup, hidden, history } = PUBLIC_GAME_CATALOG_FIXTURES;
  const id = page.items[0].id;
  const url = "/api/v2/game-gachas/" + id;
  mock.enqueueJson({method: "GET", url: "/api/v2/game-gachas"}, {body: page});
  assert.deepEqual((await catalog.listGameGachas()).data, page);
  const cursor = "g1.1." + "a".repeat(64);
  const first = { method: "GET", url: "/api/v2/game-gachas?limit=1&category=sample" };
  mock.enqueueJson(first, { body: { ...page, nextCursor: cursor } });
  mock.enqueueProblem({ method: "GET", url: "/api/v2/game-gachas?limit=1&cursor=" + cursor + "&category=sample" },
    { type: "https://oripa.example/problems/game_cursor_expired", title: "先頭から再取得", status: 422,
      code: "GAME_CURSOR_EXPIRED", request_id: id, retryable: false });
  mock.enqueueJson(first, { body: page });
  const query = { limit: 1, category: "sample" };
  const { nextCursor } = (await catalog.listGameGachas(query)).data;
  await assert.rejects(catalog.listGameGachas({ ...query, cursor: nextCursor }),
    error => error instanceof ApiProblemError && error.status === 422 && error.code === "GAME_CURSOR_EXPIRED");
  assert.deepEqual((await catalog.listGameGachas(query)).data, page);
  for (const body of [detail, ended]) {
    mock.enqueueJson({method: "GET", url}, {body});
    assert.deepEqual((await catalog.getGameGacha(id)).data, body);
  }
  const rev = detail.publicationRevisionId;
  for (const body of [lineup, hidden]) {
    mock.enqueueJson({method: "GET", url: url + "/lineups?betCoin=1000&publicationRevisionId=" + rev}, {body});
    assert.deepEqual((await catalog.getGameLineup(id, 1000, rev)).data, body);
  }
  mock.enqueueJson({method: "GET", url: "/api/v2/me/game-draws"}, {body: history});
  assert.deepEqual((await createStorefrontDrawClient(client).listGameDraws()).data, history);
  mock.assertExhausted();
});

test("game recovery preserves typed stages, optional balances and uncertain responses", async () => {
  const mock = createMockFetch();
  const game = createBrowserGameClient({
    base_url: "/api/v2", site_version: "1.0.0", default_timeout_ms: 1000, fetch: mock.fetch,
    csrf_initializer: async () => "a".repeat(64),
  });
  const id = "00000000-0000-4000-8000-000000000001";
  const url = "/api/v2/game-gachas/" + id + "/rounds/status";
  for (const [name, body] of Object.entries(PUBLIC_GAME_FIXTURES)) {
    if (name === "session" || name === "balance") continue;
    mock.enqueueJson({method: "POST", url}, {body});
    const result = await game.status(id, {playerKey: PUBLIC_GAME_FIXTURES.session.playerKey, spinRequestId: "spin-001"});
    assert.deepEqual(result.data, body);
  }
  mock.assertExhausted();
});

test("Paidy fixture and mock preserve authorization correlation and processing uncertainty", async () => {
  const mock = createMockFetch();
  mock.enqueueJson({method: "GET", url: "/api/v2/auth/session"}, {body: PUBLIC_AUTH_FIXTURE.authenticated_session});
  const client = createStorefrontPaymentClient(createBrowserStorefrontClient({
    base_url: "/api/v2", site_version: "1.0.0", default_timeout_ms: 1000, fetch: mock.fetch,
    cookie_reader: () => "a".repeat(64),
  }));
  mock.enqueueJson({method: "POST", url: "/api/v2/payments/synthetic/paidy-authorizations"}, {
    body: {id: "synthetic", status: "processing"}, headers: {"Cache-Control": "private, no-store"},
  });
  const response = await client.confirmPaidyAuthorization("synthetic", PAYMENT_FOUNDATION_FIXTURES.paidy_authorization,
    {csrf_token: "a".repeat(64), idempotency_key: "synthetic-paidy-key"});
  assert.equal(response.data.status, "processing");
  assert.deepEqual(JSON.parse(mock.requests[1].body), PAYMENT_FOUNDATION_FIXTURES.paidy_authorization);
  assert.equal(mock.requests[1].headers["idempotency-key"], "synthetic-paidy-key");
  assert.equal(PAYMENT_FOUNDATION_FIXTURES.paidy_checkout.payload.amount, 1000);
  mock.assertExhausted();
});

test("Member rank fixtures exercise private reads, public list and inherited Problem Details", async () => {
  const mock = createMockFetch();
  const ranks = createStorefrontMemberRankClient(createBrowserStorefrontClient({
    base_url: "/api/v2", site_version: "1.0.0", default_timeout_ms: 1000, fetch: mock.fetch,
  }));
  for (const fixture of Object.values(PUBLIC_MEMBER_RANK_FIXTURES)) {
    mock.enqueueJson({ method: "GET", url: "/api/v2/me/member-rank" }, {
      body: fixture, headers: { "Cache-Control": "private, no-store", "Vary": "Cookie" },
    });
    assert.deepEqual((await ranks.getMyMemberRank()).data, fixture);
    assert.doesNotMatch(JSON.stringify(fixture), /user_id|saved_by|revision|reason|email|password/);
  }
  mock.enqueueJson({ method: "GET", url: "/api/v2/member-ranks" }, { body: PUBLIC_MEMBER_RANK_LIST_FIXTURE });
  assert.deepEqual((await ranks.listMemberRanks()).data, PUBLIC_MEMBER_RANK_LIST_FIXTURE);
  assert.deepEqual(PUBLIC_MEMBER_RANK_LIST_FIXTURE.data.map(rank => rank.level), [1, 2, 3, 4, 5, 6, 7]);
  for (const rank of PUBLIC_MEMBER_RANK_LIST_FIXTURE.data) {
    assert.equal(rank.promotion_bonus.point_type, "free");
    assert.equal(rank.purchase_bonus.point_type, "free");
  }
  for (const problem of Object.values(PUBLIC_POINT_READ_PROBLEM_FIXTURES)) {
    mock.enqueueJson({ method: "GET", url: "/api/v2/me/member-rank" }, {
      body: problem, status: problem.status, headers: { "Content-Type": "application/problem+json" },
    });
    await assert.rejects(ranks.getMyMemberRank(), error => error instanceof ApiProblemError && error.code === problem.code);
  }
  mock.assertExhausted();
});

test("Public Auth FixtureはCookie Session状態をCredentialなしで表現する", () => {
  assert.equal(PUBLIC_AUTH_FIXTURE.anonymous_session.authenticated, false);
  assert.equal(PUBLIC_AUTH_FIXTURE.authenticated_session.authenticated, true);
  assert.equal(PUBLIC_AUTH_FIXTURE.pending_registration.status, "pending_verification");
  assert.equal(PUBLIC_AUTH_FIXTURE.accepted.status, "accepted");
  assert.doesNotMatch(
    JSON.stringify(PUBLIC_AUTH_FIXTURE),
    /password|token|cookie|session_id|secret/i,
  );
});

test("Account Security FixtureはSession保持差分とtyped Problemsを表現する", () => {
  assert.equal(
    PUBLIC_ACCOUNT_SECURITY_FIXTURE.password_reset_completed.authenticated,
    false,
  );
  assert.equal(
    PUBLIC_ACCOUNT_SECURITY_FIXTURE.password_reset_completed.next_action,
    "login",
  );
  assert.equal(
    PUBLIC_ACCOUNT_SECURITY_FIXTURE.email_change_completed_same_browser
      .session_rotated,
    true,
  );
  assert.equal(
    PUBLIC_ACCOUNT_SECURITY_FIXTURE.email_change_completed_cross_browser
      .initiating_session_preserved,
    true,
  );
  assert.equal(
    PUBLIC_ACCOUNT_SECURITY_FIXTURE.password_changed.authenticated,
    true,
  );
  for (const problem of Object.values(
    PUBLIC_ACCOUNT_SECURITY_PROBLEM_FIXTURES,
  )) {
    const error = new ApiProblemError(problem);
    assert.equal(isAuthProblemError(error, problem.code), true);
  }
  assert.doesNotMatch(
    JSON.stringify(PUBLIC_ACCOUNT_SECURITY_FIXTURE),
    /current_password|new_password|"token"|cookie|session_id|secret/i,
  );
});

test("Payment Card UI Bootstrap FixtureはPublic KeyとCanonical environmentだけを公開する", () => {
  assert.deepEqual(PUBLIC_PAYMENT_CARD_UI_BOOTSTRAP_FIXTURES.sandbox, {
    provider: "fincode",
    public_api_key: "p_test_public-safe-fixture",
    is_live_mode: false,
  });
  assert.equal(PUBLIC_PAYMENT_CARD_UI_BOOTSTRAP_FIXTURES.live.is_live_mode, true);
  assert.doesNotMatch(
    JSON.stringify(PUBLIC_PAYMENT_CARD_UI_BOOTSTRAP_FIXTURES),
    /secret|webhook|token|credential|customer_id|card_id|user_id/i,
  );
});

test("Card Registration Fixtureは3DS2 state machine・capacity・typed Problemsを表現する", () => {
  assert.equal(
    PUBLIC_PAYMENT_CARD_REGISTRATION_FIXTURES.requires_action.next_action.type,
    "three_d_secure",
  );
  assert.equal(PUBLIC_PAYMENT_CARD_REGISTRATION_FIXTURES.pending.saved_card_id, null);
  assert.equal(PUBLIC_PAYMENT_CARD_REGISTRATION_FIXTURES.completed.status, "completed");
  assert.equal(
    PUBLIC_PAYMENT_CARD_REGISTRATION_FIXTURES.completed.saved_card_id,
    PUBLIC_PAYMENT_CARD_REGISTRATION_FIXTURES.duplicate_return.saved_card_id,
  );
  assert.equal(
    PUBLIC_PAYMENT_CARD_REGISTRATION_FIXTURES.completed.saved_card_id,
    PUBLIC_PAYMENT_CARD_REGISTRATION_FIXTURES.duplicate_reconcile.saved_card_id,
  );
  for (const status of ["failed", "canceled", "expired"]) {
    assert.equal(PUBLIC_PAYMENT_CARD_REGISTRATION_FIXTURES[status].saved_card_id, null);
    assert.equal(PUBLIC_PAYMENT_CARD_REGISTRATION_FIXTURES[status].next_action, null);
  }
  assert.equal(
    PUBLIC_PAYMENT_CARD_CAPACITY_FIXTURES.saved_2_pending_1.limits.registration_remaining,
    0,
  );
  assert.equal(
    PUBLIC_PAYMENT_CARD_CAPACITY_FIXTURES.pending_terminal_released.limits.registration_remaining,
    1,
  );
  assert.equal(
    PUBLIC_PAYMENT_CARD_REGISTRATION_PROBLEM_FIXTURES.legacy_rejected.code,
    "CARD_REGISTRATION_3DS_REQUIRED",
  );
  assert.equal(
    PUBLIC_PAYMENT_CARD_REGISTRATION_PROBLEM_FIXTURES.unavailable.retryable,
    true,
  );
  assert.doesNotMatch(
    JSON.stringify({
      registrations: PUBLIC_PAYMENT_CARD_REGISTRATION_FIXTURES,
      capacity: PUBLIC_PAYMENT_CARD_CAPACITY_FIXTURES,
      problems: PUBLIC_PAYMENT_CARD_REGISTRATION_PROBLEM_FIXTURES,
    }),
    /card_token|provider_card_id|customer_id|secret|credential|pan|cvc/i,
  );
});

test("LINE Friend State Fixtureは連携・友だち確認・LINEユーザー判定をBackend Presentationで固定する", () => {
  assert.equal(PUBLIC_LINE_FRIEND_STATE_FIXTURES.unlinked.linked, false);
  assert.equal(
    PUBLIC_LINE_FRIEND_STATE_FIXTURES.friend_add_required.primary_action.code,
    "open_friend_add_url",
  );
  assert.equal(PUBLIC_LINE_FRIEND_STATE_FIXTURES.confirmed.friend_confirmed, true);
  assert.equal(PUBLIC_LINE_FRIEND_STATE_FIXTURES.confirmed.is_line_user, true);
  for (const problem of Object.values(PUBLIC_LINE_FRIEND_STATE_PROBLEM_FIXTURES)) {
    const error = new ApiProblemError(problem);
    assertProblemDetails(error);
    assert.equal(error.code, problem.code);
  }
  assert.doesNotMatch(
    JSON.stringify(PUBLIC_LINE_FRIEND_STATE_FIXTURES),
    /subject_hash|issuer|provider|channel_secret|access_token|internal_id/i,
  );
});

test("Draw Fixtureは全1000結果と代表演出1件を公開し個別ppmと内部IDを含まない", () => {
  assert.equal(PUBLIC_DRAW_FIXTURE.requested_count, 1000);
  assert.equal(PUBLIC_DRAW_FIXTURE.executed_count, 1000);
  assert.equal(PUBLIC_DRAW_FIXTURE.results.length, 1000);
  assert.equal(new Set(PUBLIC_DRAW_FIXTURE.results.map((result) => result.id)).size, 1000);
  assert.deepEqual(PUBLIC_DRAW_FIXTURE.results.map((result) => result.sequence_number), Array.from({ length: 1000 }, (_, index) => index + 1));
  assert.deepEqual(PUBLIC_DRAW_FIXTURE.presentation, {
    rank: PUBLIC_DRAW_FIXTURE.results[0].rank,
    video_snapshot: PUBLIC_DRAW_FIXTURE.results[0].video_snapshot,
  });
  assert.equal(PUBLIC_DRAW_FIXTURE.high_rank_results.length, 20);
  const serialized = JSON.stringify(PUBLIC_DRAW_FIXTURE);
  assert.doesNotMatch(serialized, /individual_ppm|internal_id|cost_price|secret/i);
});

test("Draw全件Contractは100/1000件、null演出、旧field省略を区別する", async () => {
  const contract = JSON.parse(await readFile(new URL("../../../openapi/bundled/public.openapi.json", import.meta.url), "utf8"));
  const schema = contract.components.schemas.DrawResponse;
  assert.equal(schema.properties.results.maxItems, 1000);
  assert.equal(schema.properties.high_rank_results.maxItems, 20);
  assert.equal(schema.required.includes("results"), false);
  assert.equal(schema.required.includes("presentation"), false);
  for (const count of [100, 1000]) {
    const response = JSON.parse(JSON.stringify({
      ...PUBLIC_DRAW_FIXTURE, requested_count: count, executed_count: count,
      results: PUBLIC_DRAW_FIXTURE.results.slice(0, count),
    }));
    assert.equal(response.results.length, count);
    assert.equal(new Set(response.results.map((result) => result.id)).size, count);
    assert.deepEqual(response.presentation, PUBLIC_DRAW_FIXTURE.presentation);
  }
  const unavailable = { ...PUBLIC_DRAW_FIXTURE, presentation: null };
  assert.equal(JSON.parse(JSON.stringify(unavailable)).presentation, null);
  const legacy = { ...PUBLIC_DRAW_FIXTURE };
  delete legacy.results;
  delete legacy.presentation;
  assert.equal("presentation" in JSON.parse(JSON.stringify(legacy)), false);
});

test("Draw History FixtureはPresentation、Stable Ordering、Cursor、Typed Errorを固定する", () => {
  assert.equal(PUBLIC_DRAW_HISTORY_FIXTURES.empty.items.length, 0);
  assert.equal(PUBLIC_DRAW_HISTORY_FIXTURES.multiple.items[0].executed_count, 2);
  assert.deepEqual(PUBLIC_DRAW_HISTORY_FIXTURES.multiple.items[0].status, {
    code: "completed",
    label: "完了",
  });
  assert.equal(
    PUBLIC_DRAW_HISTORY_FIXTURES.multiple.items[0].gacha.title,
    "Fixture Catalog Gacha",
  );
  assert.equal(
    PUBLIC_DRAW_HISTORY_FIXTURES.continuation.items[0].id,
    PUBLIC_DRAW_HISTORY_FIXTURES.multiple.items[1].id,
  );
  assert.match(PUBLIC_DRAW_HISTORY_FIXTURES.first_page.next_cursor, /^[A-Za-z0-9_-]+$/);
  for (const problem of Object.values(PUBLIC_DRAW_HISTORY_PROBLEM_FIXTURES)) {
    const error = new ApiProblemError(problem);
    assertProblemDetails(error);
    assert.equal(error.code, problem.code);
  }
  assert.doesNotMatch(
    JSON.stringify(PUBLIC_DRAW_HISTORY_FIXTURES),
    /user_id|gacha_version_id|probability_version_id|event_code|is_qa_draw|internal_id/i,
  );
});

test("Point Read Fixtureは残高、増減、空履歴、Cursor、Typed Errorを固定する", () => {
  assert.equal(PUBLIC_POINT_BALANCE_FIXTURES.positive.total_points, 1000);
  assert.equal(PUBLIC_POINT_BALANCE_FIXTURES.canonical_expiry.paid_points, 130);
  assert.equal(PUBLIC_POINT_BALANCE_FIXTURES.canonical_expiry.free_points, 160);
  assert.deepEqual(PUBLIC_POINT_BALANCE_FIXTURES.canonical_expiry.expiring_within_7_days, [
    { expires_at: "2026-08-21T00:00:00Z", amount: 60 },
    { expires_at: "2026-08-21T01:00:00Z", amount: 10 },
    { expires_at: "2026-08-22T00:00:00Z", amount: 80 },
  ]);
  assert.equal(PUBLIC_POINT_BALANCE_FIXTURES.legacy_no_expiry.total_points, 50);
  assert.equal(PUBLIC_POINT_BALANCE_FIXTURES.legacy_no_expiry.expiring_within_7_days.length, 0);
  assert.equal(PUBLIC_POINT_BALANCE_FIXTURES.expired_excluded.total_points, 0);
  assert.equal(PUBLIC_POINT_BALANCE_FIXTURES.reserved_excluded.total_points, 0);
  assert.deepEqual(PUBLIC_POINT_BALANCE_FIXTURES.seven_day_boundary.expiring_within_7_days, [
    { expires_at: "2026-08-22T00:00:00Z", amount: 20 },
  ]);
  assert.equal(PUBLIC_POINT_BALANCE_FIXTURES.seven_day_boundary.total_points, 30);
  assert.equal(PUBLIC_POINT_BALANCE_FIXTURES.less_than_seven_days.expiring_within_7_days.length, 1);
  assert.equal(PUBLIC_POINT_BALANCE_FIXTURES.over_seven_days.expiring_within_7_days.length, 0);
  assert.equal(PUBLIC_POINT_BALANCE_FIXTURES.expires_at_as_of_excluded.total_points, 0);
  assert.equal(PUBLIC_POINT_BALANCE_FIXTURES.same_expiry_aggregated.expiring_within_7_days[0].amount, 30);
  assert.equal(PUBLIC_POINT_BALANCE_FIXTURES.timestamp_separation.expiring_within_7_days.length, 2);
  assert.equal(PUBLIC_POINT_BALANCE_FIXTURES.zero.total_points, 0);
  assert.equal(PUBLIC_POINT_HISTORY_FIXTURES.empty.items.length, 0);
  assert.equal(PUBLIC_POINT_HISTORY_FIXTURES.multiple.items[0].amount_delta, -300);
  assert.equal(PUBLIC_POINT_HISTORY_FIXTURES.multiple.items[2].amount_delta, 1000);
  assert.ok(
    PUBLIC_POINT_HISTORY_FIXTURES.multiple.items.every(
      (item, index, items) =>
        index === 0 || item.occurred_at < items[index - 1].occurred_at,
    ),
  );
  assert.equal(
    PUBLIC_POINT_HISTORY_FIXTURES.continuation.items[0].id,
    PUBLIC_POINT_HISTORY_FIXTURES.multiple.items[1].id,
  );
  assert.match(PUBLIC_POINT_HISTORY_FIXTURES.first_page.next_cursor, /^[A-Za-z0-9_-]+$/);
  for (const problem of Object.values(PUBLIC_POINT_READ_PROBLEM_FIXTURES)) {
    const error = new ApiProblemError(problem);
    assertProblemDetails(error);
    assert.equal(error.code, problem.code);
  }
  assert.doesNotMatch(
    JSON.stringify({
      balance: PUBLIC_POINT_BALANCE_FIXTURES,
      history: PUBLIC_POINT_HISTORY_FIXTURES,
    }),
    /wallet_id|ledger_id|point_lot_id|source_type|operation_type|internal_id/i,
  );
});

test("端数Draw Fixtureは要求数と実行数を分離してReplayを固定する", () => {
  assert.deepEqual(
    PUBLIC_PARTIAL_REMAINING_DRAW_FIXTURE.presentation.allowed_draw_counts,
    [1, 100, 1000],
  );
  assert.equal(PUBLIC_PARTIAL_REMAINING_DRAW_FIXTURE.request.requested_count, 1000);
  assert.equal(PUBLIC_PARTIAL_REMAINING_DRAW_FIXTURE.response.executed_count, 900);
  assert.equal(PUBLIC_PARTIAL_REMAINING_DRAW_FIXTURE.final_sale_state, "sold_out");
  assert.deepEqual(PUBLIC_PARTIAL_REMAINING_DRAW_FIXTURE.replay, {
    requested_count: 1000,
    executed_count: 900,
    idempotent_replay: true,
  });
});

test("Draw Problem FixtureはGenerated Codeと型付きAssertionを同期する", () => {
  for (const code of ["GACHA_PURCHASE_COUNT_NOT_ELIGIBLE", "GACHA_PURCHASE_AMOUNT_NOT_ELIGIBLE"]) {
    const problem = PUBLIC_DRAW_PROBLEM_FIXTURES.find((item) => item.code === code);
    assert.equal(problem.status, 403);
    assert.equal(problem.retryable, false);
  }
  for (const problem of PUBLIC_DRAW_PROBLEM_FIXTURES) {
    const error = new ApiProblemError(problem);
    assertDrawProblemDetails(error, problem.code);
    assert.equal(error.code, problem.code);
  }

  const unknown = new ApiProblemError({
    type: "https://oripa.example/problems/unknown",
    title: "Unknown error.",
    status: 500,
    code: "UNOBSERVED_DRAW_ERROR",
    request_id: "request-fixture-unknown",
    retryable: false,
  });
  assert.throws(
    () => assertDrawProblemDetails(unknown),
    TestkitAssertionError,
  );
});

test("Fulfillment Problem FixtureはGenerated Codeと型付きAssertionを同期する", () => {
  for (const problem of PUBLIC_FULFILLMENT_PROBLEM_FIXTURES) {
    const error = new ApiProblemError(problem);
    assertFulfillmentProblemDetails(error, problem.code);
    assert.equal(error.code, problem.code);
  }

  const unknown = new ApiProblemError({
    type: "https://oripa.example/problems/unknown",
    title: "Unknown error.",
    status: 500,
    code: "UNOBSERVED_FULFILLMENT_ERROR",
    request_id: "request-fixture-unknown-fulfillment",
    retryable: false,
  });
  assert.throws(
    () => assertFulfillmentProblemDetails(unknown),
    TestkitAssertionError,
  );
});

test("Prize／Shipping FixtureはPublic-safeなOpaque IDと状態だけを公開する", () => {
  assert.equal(PUBLIC_USER_PRIZE_FIXTURE.status, "stored");
  assert.equal(PUBLIC_USER_PRIZE_FIXTURE.shipping_only, false);
  assert.equal(PUBLIC_SHIPPING_ONLY_PRIZE_FIXTURE.shipping_only, true);
  assert.deepEqual(PUBLIC_SHIPPING_ONLY_PRIZE_FIXTURE.allowed_actions.point_exchange, {
    allowed: false, unavailable_reason: "shipping_only",
  });
  assert.equal(PUBLIC_SHIPPING_ONLY_PRIZE_FIXTURE.allowed_actions.shipping.allowed, true);
  assert.equal(PUBLIC_SHIPPING_ONLY_PRIZE_FIXTURE.allowed_actions.selection.allowed, true);
  assert.equal(PUBLIC_EXCHANGE_ONLY_PRIZE_FIXTURE.exchange_only, true);
  assert.equal(PUBLIC_EXCHANGE_ONLY_PRIZE_FIXTURE.shipping_only, false);
  assert.deepEqual(PUBLIC_EXCHANGE_ONLY_PRIZE_FIXTURE.allowed_actions.shipping, {
    allowed: false, unavailable_reason: "exchange_only",
  });
  assert.equal(PUBLIC_EXCHANGE_ONLY_PRIZE_FIXTURE.allowed_actions.point_exchange.allowed, true);
  assert.equal(PUBLIC_USER_PRIZE_FIXTURE.presentation.rank.name, "Sランク");
  assert.equal(PUBLIC_USER_PRIZE_FIXTURE.allowed_actions.shipping.allowed, true);
  assert.equal(
    PUBLIC_USER_PRIZE_FIXTURE.allowed_actions.point_exchange.unavailable_reason,
    null,
  );
  assert.equal(PUBLIC_SHIPPING_REQUEST_FIXTURE.status, "requested");
  const serialized = JSON.stringify({
    prize: PUBLIC_USER_PRIZE_FIXTURE,
    shipping: PUBLIC_SHIPPING_REQUEST_FIXTURE,
  });
  assert.doesNotMatch(
    serialized,
    /internal_id|cost_price|individual_ppm|address_ciphertext|phone_number|secret/i,
  );
});

test("Content Fixtureは公開AssetとSanitize済み本文だけを含む", () => {
  assert.equal(PUBLIC_CONTENT_FIXTURE.banner.link_url, "/gachas");
  assert.match(PUBLIC_CONTENT_FIXTURE.banner.image_url, /^\/api\/v2\/content\/assets\//u);
  assert.equal(PUBLIC_CONTENT_FIXTURE.notice.is_important, false);
  const serialized = JSON.stringify(PUBLIC_CONTENT_FIXTURE);
  assert.doesNotMatch(
    serialized,
    /storage_identifier|internal_id|cost_price|individual_ppm|script|secret/i,
  );
});

test("Top Banner Fixtureは公開中かつTop ONだけを一覧へ含める", () => {
  assert.equal(PUBLIC_TOP_BANNERS_FIXTURE.response.items.length, 1);
  assert.equal(PUBLIC_TOP_BANNERS_FIXTURE.response.items[0].link_url, "/gachas");
  assert.equal(PUBLIC_TOP_BANNERS_FIXTURE.excluded.top_off.title, "トップ非表示");
  assert.equal(
    PUBLIC_TOP_BANNERS_FIXTURE.excluded.outside_publication_period.title,
    "公開期間外",
  );
});

test("Point Product Fixtureは順序、Eligibility、CTAをBackend判定済みで表す", () => {
  assert.equal(PUBLIC_POINT_PRODUCT_FIXTURES.anonymous.data.length, 2);
  assert.equal(PUBLIC_POINT_PRODUCT_FIXTURES.anonymous_empty.data.length, 0);
  assert.equal(
    PUBLIC_POINT_PRODUCT_FIXTURES.anonymous.data[0].cta.action,
    "login",
  );
  assert.deepEqual(
    PUBLIC_POINT_PRODUCT_FIXTURES.authenticated_eligible.data.map(
      (product) => product.audience.code,
    ),
    ["all_users", "first_purchase_users"],
  );
  assert.equal(
    PUBLIC_POINT_PRODUCT_FIXTURES.authenticated_after_first_purchase.data[1]
      .ineligible_reason,
    "first_purchase_required",
  );
  const pending = PUBLIC_POINT_PRODUCT_FIXTURES.authenticated_pending;
  assert.equal(pending.data[1].eligible, false);
  assert.equal(pending.data[1].cta.reason, "first_purchase_pending");
  assert.deepEqual(pending.first_user_offer.blocking_payments, pending.data[1].blocking_payments);
  assert.equal(PUBLIC_POINT_PRODUCT_FIXTURES.unavailable.data[0].is_available, false);
  assert.equal(PUBLIC_POINT_PRODUCT_FIXTURES.authenticated_eligible.data[0].limited_bonus.state, "active");
  assert.equal(PUBLIC_POINT_PRODUCT_FIXTURES.authenticated_eligible.data[1].limited_bonus.state, "upcoming");
  assert.equal(PUBLIC_POINT_PRODUCT_FIXTURES.unavailable.data[0].limited_bonus.state, "inactive");
  assert.equal(PUBLIC_POINT_PRODUCT_FIXTURES.unavailable.data[0].limited_bonus.presentation.is_visible, false);
  assert.doesNotMatch(
    JSON.stringify(PUBLIC_POINT_PRODUCT_FIXTURES),
    /point_purchase_plan_id|target_user_tag_id|provider_code|internal_id|secret/i,
  );
});

test("Footer Page Fixtureは公開中かつFooter ONだけを一覧へ含める", () => {
  assert.equal(PUBLIC_FOOTER_PAGES_FIXTURE.response.items.length, 1);
  assert.equal(PUBLIC_FOOTER_PAGES_FIXTURE.response.items[0].slug, "terms");
  assert.equal(PUBLIC_FOOTER_PAGES_FIXTURE.excluded.footer_off.slug, "guide");
  assert.equal(
    PUBLIC_FOOTER_PAGES_FIXTURE.excluded.outside_publication_period.slug,
    "future-policy",
  );
});

test("Identity Recovery FixtureはToken、Code、Full PIIを公開しない", () => {
  assert.equal(PUBLIC_IDENTITY_RECOVERY_FIXTURE.password_reset.status, "accepted");
  assert.equal(PUBLIC_IDENTITY_RECOVERY_FIXTURE.sms_status.verified, false);
  assert.match(PUBLIC_IDENTITY_RECOVERY_FIXTURE.sms_status.phone_masked, /\*/);
  const serialized = JSON.stringify(PUBLIC_IDENTITY_RECOVERY_FIXTURE);
  assert.doesNotMatch(
    serialized,
    /"(?:password|token|verification_code|full_email|full_phone|secret)"\s*:/i,
  );
  assert.doesNotMatch(serialized, /@[a-z0-9.-]+|\+819[0-9]{9}/i);
});

test("SMS Verification Fixtureはdelivery、change、safe Problemを網羅する", () => {
  assert.equal(PUBLIC_SMS_VERIFICATION_FIXTURES.unverified.verified, false);
  assert.equal(PUBLIC_SMS_VERIFICATION_FIXTURES.pending.challenge.delivery_state, "pending");
  assert.equal(PUBLIC_SMS_VERIFICATION_FIXTURES.accepted.challenge.delivery_state, "accepted");
  assert.equal(PUBLIC_SMS_VERIFICATION_FIXTURES.failed.challenge.delivery_state, "failed");
  assert.equal(PUBLIC_SMS_VERIFICATION_FIXTURES.expired.challenge.status, "expired");
  assert.equal(PUBLIC_SMS_VERIFICATION_FIXTURES.verified.phone, "+819012345678");
  assert.equal(PUBLIC_SMS_VERIFICATION_FIXTURES.phone_change.phone, "+818012345678");
  assert.equal(PUBLIC_SMS_VERIFICATION_FIXTURES.problems.phone_unavailable.code, "PHONE_NUMBER_UNAVAILABLE");
  assert.equal(PUBLIC_SMS_VERIFICATION_FIXTURES.problems.cooldown.retry_after_seconds, 59);
  assert.equal(PUBLIC_SMS_VERIFICATION_FIXTURES.problems.five_failed_attempts.code, "INVALID_SMS_VERIFICATION");
  assert.equal(PUBLIC_SMS_VERIFICATION_FIXTURES.problems.address_sms_required.code, "SMS_VERIFICATION_REQUIRED");
  assert.equal(PUBLIC_SMS_VERIFICATION_FIXTURES.problems.shipping_sms_required.code, "SMS_VERIFICATION_REQUIRED");
  assert.doesNotMatch(
    JSON.stringify(PUBLIC_SMS_VERIFICATION_FIXTURES.problems),
    /verification_code|provider_request_id|error_message|user_id/i,
  );
});

function browserContactClient(mock, authenticated, csrf = "a".repeat(64)) {
  mock.enqueueJson(
    { method: "GET", url: "/api/v2/auth/session" },
    {
      body: authenticated
        ? PUBLIC_AUTH_FIXTURE.authenticated_session
        : PUBLIC_AUTH_FIXTURE.anonymous_session,
    },
  );
  return createBrowserStorefrontContentContactClient({
    base_url: "/api/v2",
    site_version: SITE_VERSION,
    client_version: CLIENT_VERSION,
    default_timeout_ms: 500,
    fetch: mock.fetch,
    cookie_reader: () => csrf,
  });
}

test("Contact fixtures match required editable identity fields for new and follow-up submissions", async () => {
  const contract = JSON.parse(await readFile(new URL("../../../openapi/bundled/public.openapi.json", import.meta.url), "utf8"));
  const schema = contract.components.schemas.CreateContactInquiryRequest;
  for (const field of ["name", "email", "phone"]) {
    assert.ok(schema.required.includes(field));
    assert.equal(schema.properties[field].type, "string");
    for (const input of [PUBLIC_CONTACT_FIXTURE.input, PUBLIC_CONTACT_FIXTURE.follow_up_input]) {
      assert.equal(typeof input[field], "string");
      assert.ok(input[field].length > 0);
    }
  }
  assert.equal(schema.properties.phone.minLength, 1);
  assert.equal(schema.properties.phone.maxLength, 32);
});

test("Contact Testkitはログイン済みfirst submit／bootstrap／202を固定する", async () => {
  const mock = createMockFetch();
  const client = browserContactClient(mock, true);
  mock.enqueueJson(
    { method: "POST", url: "/api/v2/contact-inquiries" },
    {
      body: PUBLIC_CONTACT_FIXTURE.receipt,
      status: 202,
      headers: { "X-Request-Id": PUBLIC_CONTACT_FIXTURE.receipt.request_id },
    },
  );
  const response = await client.submitContact(PUBLIC_CONTACT_FIXTURE.input, { idempotency_key: PUBLIC_CONTACT_FIXTURE.idempotency_key });

  assert.equal(response.metadata.status, 202);
  assert.deepEqual(response.data, PUBLIC_CONTACT_FIXTURE.receipt);
  assert.deepEqual(mock.requests.map(({ method, url }) => ({ method, url })), [
    { method: "GET", url: "/api/v2/auth/session" },
    { method: "POST", url: "/api/v2/contact-inquiries" },
  ]);
  assert.equal(mock.requests[1].headers["x-xsrf-token"], "a".repeat(64));
  assert.equal(mock.requests[1].headers["idempotency-key"], PUBLIC_CONTACT_FIXTURE.idempotency_key);
  assert.deepEqual(JSON.parse(mock.requests[1].body), PUBLIC_CONTACT_FIXTURE.input);
  assertBrowserRequestBoundary(mock.requests[1], {
    client_version: CLIENT_VERSION,
    site_version: SITE_VERSION,
  });
  mock.assertExhausted();
});

test("Contact Testkitはauthenticated submitを同じBrowser境界で固定する", async () => {
  const mock = createMockFetch();
  const client = browserContactClient(mock, true, "b".repeat(64));
  mock.enqueueJson(
    { method: "POST", url: "/api/v2/contact-inquiries" },
    { body: PUBLIC_CONTACT_FIXTURE.receipt, status: 202 },
  );
  const response = await client.submitContact(PUBLIC_CONTACT_FIXTURE.input, { idempotency_key: PUBLIC_CONTACT_FIXTURE.idempotency_key });

  assert.equal(response.data.status, "accepted");
  assert.equal(mock.requests[1].headers["x-xsrf-token"], "b".repeat(64));
  assert.equal(mock.requests.every(({ credentials }) => credentials === "include"), true);
  mock.assertExhausted();
});

test("Contact Testkitはvalidation Problem Detailsと429をtyped errorへ変換する", async () => {
  for (const problem of Object.values(PUBLIC_CONTACT_PROBLEM_FIXTURES)) {
    const mock = createMockFetch();
    const client = browserContactClient(mock, true);
    mock.enqueueProblem(
      { method: "POST", url: "/api/v2/contact-inquiries" },
      problem,
    );
    await assert.rejects(
      client.submitContact(PUBLIC_CONTACT_FIXTURE.input, { idempotency_key: PUBLIC_CONTACT_FIXTURE.idempotency_key }),
      (error) => {
        assertProblemDetails(error);
        assert.equal(error.code, problem.code);
        assert.equal(error.status, problem.status);
        if (problem.status === 422) {
          assert.deepEqual(error.errors, problem.errors);
        }
        if (problem.status === 429) {
          assert.equal(error.retry_after_seconds, 3600);
        }
        return true;
      },
    );
    assert.equal(mock.requests.length, 2);
    mock.assertExhausted();
  }
});

test("Contact Testkitは本人追記の通信再試行で同じIDとkeyを保持する", async () => {
  const mock = createMockFetch();
  const client = browserContactClient(mock, true);
  const options = { idempotency_key: PUBLIC_CONTACT_FIXTURE.idempotency_key };
  mock.enqueueNetworkError({ method: "POST", url: "/api/v2/contact-inquiries" });
  await assert.rejects(client.submitContact(PUBLIC_CONTACT_FIXTURE.follow_up_input, options));
  mock.enqueueJson({ method: "POST", url: "/api/v2/contact-inquiries" }, { body: PUBLIC_CONTACT_FIXTURE.receipt, status: 202 });
  await client.submitContact(PUBLIC_CONTACT_FIXTURE.follow_up_input, options);
  const submissions = mock.requests.filter(({ method }) => method === "POST");
  assert.equal(submissions.length, 2);
  for (const submission of submissions) {
    assert.equal(submission.headers["idempotency-key"], options.idempotency_key);
    assert.deepEqual(JSON.parse(submission.body), PUBLIC_CONTACT_FIXTURE.follow_up_input);
  }
  mock.assertExhausted();
});

test("Contact Testkitは匿名の認証エラーを新規成功として扱わない", async () => {
  const mock = createMockFetch();
  const client = browserContactClient(mock, false);
  mock.enqueueJson({ method: "POST", url: "/api/v2/contact-inquiries" }, { status: 401, body: { message: "Unauthenticated." } });
  await assert.rejects(client.submitContact(PUBLIC_CONTACT_FIXTURE.input, { idempotency_key: PUBLIC_CONTACT_FIXTURE.idempotency_key }), (error) => error instanceof StorefrontTransportError && error.code === "HTTP_ERROR" && error.metadata.status === 401);
  assert.equal(mock.requests.length, 2);
  mock.assertExhausted();
});

test("Contact Testkitはtransport errorをtyped errorへ変換し再送しない", async () => {
  const mock = createMockFetch();
  const client = browserContactClient(mock, true);
  mock.enqueueNetworkError({ method: "POST", url: "/api/v2/contact-inquiries" });
  await assert.rejects(
    client.submitContact(PUBLIC_CONTACT_FIXTURE.input, { idempotency_key: PUBLIC_CONTACT_FIXTURE.idempotency_key }),
    (error) =>
      error instanceof StorefrontTransportError
      && error.code === "NETWORK_ERROR",
  );
  assert.equal(mock.requests.length, 2);
  mock.assertExhausted();
});

const SITE_VERSION = "1.0.0-alpha.1";
const CLIENT_VERSION = "2.0.0-alpha.1";
const TEST_URL = "/api/v2/transport-boundary";

function browserClient(mock, timeout = 500) {
  return createBrowserStorefrontClient({
    base_url: "/api/v2",
    site_version: SITE_VERSION,
    client_version: CLIENT_VERSION,
    default_timeout_ms: timeout,
    fetch: mock.fetch,
  });
}

test("Mock TransportはRequestとFIFO応答順序を決定的に記録する", async () => {
  const mock = createMockFetch();
  mock.enqueueJson(
    { method: "POST", url: TEST_URL },
    {
      body: { sequence: 1 },
      headers: { "X-Request-Id": "request-fixture-001" },
    },
  );
  mock.enqueueJson(
    { method: "GET", url: TEST_URL },
    { body: { sequence: 2 } },
  );
  const client = browserClient(mock);

  const first = await client.request({
    path: "/transport-boundary",
    method: "POST",
    body: { fixture: true },
    idempotency_key: "idempotency-fixture-0001",
    retry: false,
  });
  const second = await client.request({
    path: "/transport-boundary",
    retry: false,
  });

  assert.deepEqual(first.data, { sequence: 1 });
  assert.deepEqual(second.data, { sequence: 2 });
  assert.equal(mock.requests.length, 2);
  assert.equal(mock.requests[0].body, '{"fixture":true}');
  assert.equal(mock.requests[0].headers["idempotency-key"], "idempotency-fixture-0001");
  assertBrowserRequestBoundary(mock.requests[0], {
    client_version: CLIENT_VERSION,
    site_version: SITE_VERSION,
  });
  assertResponseMetadata(first.metadata);
  mock.assertExhausted();
});

test("未登録Requestと期待値不一致を即時拒否し入力値をErrorへ含めない", async () => {
  const mock = createMockFetch();
  const client = browserClient(mock);
  await assert.rejects(
    client.request({
      path: "/transport-boundary",
      retry: false,
    }),
    (error) => {
      assert.equal(error instanceof StorefrontTransportError, true);
      assert.equal(error.code, "NETWORK_ERROR");
      assert.equal(error.cause instanceof UnexpectedMockRequestError, true);
      assert.equal(error.message.includes(TEST_URL), false);
      return true;
    },
  );
});

test("応答Queue残存を明示的に拒否する", () => {
  const mock = createMockFetch();
  mock.enqueueJson(
    { method: "GET", url: TEST_URL },
    { body: { fixture: true } },
  );
  assert.throws(() => mock.assertExhausted(), TestkitAssertionError);
});

test("Network ErrorをStorefront Clientの安全なErrorへ変換する", async () => {
  const mock = createMockFetch();
  mock.enqueueNetworkError({ method: "GET", url: TEST_URL });
  await assert.rejects(
    browserClient(mock).request({
      path: "/transport-boundary",
      retry: false,
    }),
    (error) => {
      assert.equal(error instanceof StorefrontTransportError, true);
      assert.equal(error.code, "NETWORK_ERROR");
      return true;
    },
  );
  mock.assertExhausted();
});

test("Pending応答でTimeoutを検証できる", async () => {
  const mock = createMockFetch();
  mock.enqueuePending({ method: "GET", url: TEST_URL });
  await assert.rejects(
    browserClient(mock, 10).request({
      path: "/transport-boundary",
      retry: false,
    }),
    (error) => {
      assert.equal(error instanceof StorefrontTransportError, true);
      assert.equal(error.code, "TIMEOUT");
      return true;
    },
  );
  mock.assertExhausted();
});

test("Pending応答でCaller Abortを検証できる", async () => {
  const mock = createMockFetch();
  mock.enqueuePending({ method: "GET", url: TEST_URL });
  const controller = new AbortController();
  const pending = browserClient(mock).request({
    path: "/transport-boundary",
    signal: controller.signal,
    retry: false,
  });
  controller.abort();
  await assert.rejects(pending, (error) => {
    assert.equal(error instanceof StorefrontTransportError, true);
    assert.equal(error.code, "ABORTED");
    return true;
  });
});

test("RFC 9457 Problem DetailsをApiProblemErrorへ変換する", async () => {
  const mock = createMockFetch();
  mock.enqueueProblem(
    { method: "GET", url: TEST_URL },
    {
      type: "urn:oripa:problem:fixture",
      title: "Contract fixture failure",
      status: 409,
      code: "CONTRACT_FIXTURE",
      request_id: "request-fixture-problem",
      retryable: false,
    },
  );
  try {
    await browserClient(mock).request({
      path: "/transport-boundary",
      retry: false,
    });
    assert.fail("Problem Details must reject");
  } catch (error) {
    assertProblemDetails(error);
    assert.equal(error instanceof ApiProblemError, true);
    assert.equal(error.code, "CONTRACT_FIXTURE");
    assert.equal(error.request_id, "request-fixture-problem");
  }
});

test("Authorization HeaderをStorefront Clientへ付与できない", async () => {
  const mock = createMockFetch();
  await assert.rejects(
    browserClient(mock).request({
      path: "/transport-boundary",
      headers: { Authorization: "" },
      retry: false,
    }),
    /Authorization header is not accepted/,
  );
  assert.equal(mock.requests.length, 0);
});

test("Public Surface AssertionはAdmin／Webhook相当Pathを拒否する", () => {
  const base = {
    method: "GET",
    headers: {},
    credentials: "include",
  };
  assert.doesNotThrow(() =>
    assertPublicRequestBoundary({ ...base, url: TEST_URL }),
  );
  assert.throws(
    () => assertPublicRequestBoundary({ ...base, url: "/api/v2/admin/users" }),
    TestkitAssertionError,
  );
  assert.throws(
    () => assertPublicRequestBoundary({ ...base, url: "/webhook/events" }),
    TestkitAssertionError,
  );
});

test("Server ClientとAssertionはGET／HEADだけを許可する", async () => {
  const mock = createMockFetch();
  mock.enqueueJson(
    { method: "GET", url: TEST_URL },
    { body: { fixture: true } },
  );
  mock.enqueueJson(
    { method: "HEAD", url: TEST_URL },
    { body: undefined, status: 204 },
  );
  const client = createServerStorefrontClient({
    base_url: "/api/v2",
    site_version: SITE_VERSION,
    default_timeout_ms: 500,
    fetch: mock.fetch,
  });
  await client.request({ path: "/transport-boundary", retry: false });
  assertServerSafeRequest(mock.requests[0]);
  await client.request({
    path: "/transport-boundary",
    method: "HEAD",
    retry: false,
  });
  assertServerSafeRequest(mock.requests[1]);
  assert.throws(
    () => assertServerSafeRequest({ ...mock.requests[0], method: "POST" }),
    TestkitAssertionError,
  );
  await assert.rejects(
    client.request({
      path: "/transport-boundary",
      method: "POST",
      retry: false,
    }),
    /allows only GET and HEAD/,
  );
});

test("Valid Site ManifestとRequired Capabilityを検証する", () => {
  assert.equal(validateSiteManifest(MINIMAL_SITE_MANIFEST_FIXTURE), true);
  assert.deepEqual(
    assertCompatibleSiteManifest(
      CAPABILITY_SITE_MANIFEST_FIXTURE,
      PLATFORM_COMPATIBILITY_FIXTURE,
    ),
    CAPABILITY_SITE_MANIFEST_FIXTURE,
  );
});

test("Invalid Site ManifestとSecret風Fieldを拒否する", () => {
  const prohibitedField = ["api", "token"].join("_");
  const invalid = {
    ...MINIMAL_SITE_MANIFEST_FIXTURE,
    public: {
      ...MINIMAL_SITE_MANIFEST_FIXTURE.public,
      [prohibitedField]: "",
    },
  };
  assert.equal(validateSiteManifest(invalid), false);
  assert.throws(
    () => assertCompatibleSiteManifest(invalid, PLATFORM_COMPATIBILITY_FIXTURE),
    SiteManifestValidationError,
  );
});

test("Compatibility Family不一致とRequired Capability不足を拒否する", () => {
  assert.throws(
    () =>
      assertCompatibleSiteManifest(MINIMAL_SITE_MANIFEST_FIXTURE, {
        ...PLATFORM_COMPATIBILITY_FIXTURE,
        compatibility_family: 3,
      }),
    TestkitAssertionError,
  );
  assert.throws(
    () =>
      assertCompatibleSiteManifest(CAPABILITY_SITE_MANIFEST_FIXTURE, {
        ...PLATFORM_COMPATIBILITY_FIXTURE,
        capabilities: [],
      }),
    TestkitAssertionError,
  );
});

test("Pre-registration fixtures distinguish eligibility from actual grants without PII", () => {
  const fixtures = PUBLIC_PRE_REGISTRATION_FIXTURES;
  for (const [status, fixture] of Object.entries(fixtures)) {
    if (status !== "activated") assert.equal(fixture.point_amount, null);
    assert.equal(Object.hasOwn(fixture, "phone_hmac"), false);
    assert.equal(Object.hasOwn(fixture, "email"), false);
  }
  assert.equal(fixtures.awaiting_activation.registration_completed, true);
  assert.equal(fixtures.awaiting_activation.granted_at, null);
  assert.equal(fixtures.sms_after_cutoff.reason, "sms_after_cutoff");
  assert.equal(Date.parse(fixtures.activated.expires_at) - Date.parse(fixtures.activated.granted_at), 180 * 86400000);
});

test("Advertising fixtures keep validity minimal and new registration candidates optional", () => {
  const fixtures = PUBLIC_ADVERTISING_ATTRIBUTION_FIXTURES;
  assert.deepEqual(fixtures.valid, { valid: true });
  assert.deepEqual(fixtures.invalid, { valid: false });
  assert.deepEqual(fixtures.stopped_agency, { valid: false });
  assert.equal(fixtures.registration.advertising_code, "Ab12Cd34");
  assert.equal(fixtures.external_start.advertising_code, "Ab12Cd34");
  assert.equal(Object.hasOwn(fixtures.registration_without_code, "advertising_code"), false);
  assert.deepEqual(Object.keys(fixtures.external_new_user).sort(), ["authenticated", "provider", "purpose", "return_path", "user"]);
});

test("Public OpenAPIは3.1.1かつStripe決済を含むOperation 111件である", () => {
  assert.equal(PUBLIC_CONTRACT_FIXTURE.openapi, "3.1.1");
  assert.equal(PUBLIC_CONTRACT_FIXTURE.operation_count, 111);
  assert.ok(PUBLIC_CONTRACT_FIXTURE.operation_ids.includes("listPaymentMethods"));
  assert.ok(PUBLIC_CONTRACT_FIXTURE.operation_ids.includes("recordPaymentClientEvent"));
  assert.deepEqual(PUBLIC_CONTRACT_FIXTURE.operation_ids, [
    "abandonPaidyCheckout",
    "cancelPayment",
    "cancelPaymentCardRegistration",
    "cancelStripeCheckout",
    "changeUserPassword",
    "claimConversionEvent",
    "closeAccount",
    "completeEmailChange",
    "completeGoogleOidc",
    "completeLineLogin",
    "completePaymentCardRegistration",
    "confirmPaidyAuthorization",
    "confirmPasswordReset",
    "createContactInquiry",
    "createDraw",
    "createEmailChangeRequest",
    "createPayment",
    "createPaymentCardRegistrationIntent",
    "createShippingAddress",
    "createShippingRequest",
    "deletePaymentCard",
    "deleteShippingAddress",
    "deliverConversionEvent",
    "exchangeUserPrizes",
    "gameBalance",
    "gameCardAction",
    "gameRoundEnd",
    "gameRoundStatus",
    "gameSession",
    "gameSpin",
    "getAccountClosurePreview",
    "getCanonicalPresentationAssetContent",
    "getContentNotice",
    "getContentStaticPage",
    "getDrawRequest",
    "getGacha",
    "getGachaBySlug",
    "getGachaPresentation",
    "getGameGacha",
    "getGameLineup",
    "getLineFriendState",
    "getLoginGacha",
    "getMyMemberRank",
    "getMyPreRegistrationBonus",
    "getPayment",
    "getPaymentCardRegistration",
    "getPaymentCardUiBootstrap",
    "getPendingConversionEvents",
    "getPreRegistrationCampaign",
    "getShippingAddress",
    "getShippingPolicy",
    "getShippingRequest",
    "getSmsVerificationStatus",
    "getUserPrize",
    "getUserSession",
    "getWallet",
    "listContentBanners",
    "listContentFooterPages",
    "listContentNotices",
    "listDrawHistory",
    "listExternalIdentities",
    "listGachaCategories",
    "listGachaTags",
    "listGachas",
    "listGameDraws",
    "listGameGachas",
    "listLoginGachas",
    "listMemberRanks",
    "listMyPayments",
    "listPaymentCards",
    "listPaymentMethods",
    "listPointLedgerEntries",
    "listPointProducts",
    "listShippingAddresses",
    "listShippingRequests",
    "listUserPrizes",
    "loginUser",
    "logoutUser",
    "normalizeFincodePaymentFailureReturn",
    "normalizeFincodePaymentReturn",
    "normalizeTechcoinPaymentFailureReturn",
    "normalizeTechcoinPaymentReturn",
    "preRegisterUser",
    "reauthenticateUserPassword",
    "reconcileFincodeCardRegistrationFailureReturn",
    "reconcileFincodeCardRegistrationReturn",
    "reconcilePaymentCardRegistration",
    "recordPaymentClientEvent",
    "registerUser",
    "reportUnivapayCharge",
    "requestPasswordReset",
    "resendSmsVerification",
    "resendUserEmailVerification",
    "resumeStripeCheckout",
    "resumeUnpaidPayment",
    "sendAccountClosureEmailCode",
    "sendSmsVerification",
    "startGoogleIdentityLink",
    "startGoogleLogin",
    "startGoogleReauthentication",
    "startLineIdentityLink",
    "startLineLogin",
    "startLineReauthentication",
    "startPaymentCardRegistration",
    "syncStripePayment",
    "unlinkGoogleIdentity",
    "unlinkLineIdentity",
    "updateShippingAddress",
    "validateAdvertisingCode",
    "verifySmsCode",
    "verifyUserEmail",
  ]);
  assert.match(PUBLIC_CONTRACT_FIXTURE.bundle_sha256, /^[0-9a-f]{64}$/);
});

test("Payment Grant Fixtureは通常・期間限定・Canonical合計を分離する", () => {
  assert.deepEqual(PUBLIC_PAYMENT_GRANT_FIXTURES.without_limited_bonus, {
    paid_points: 10000,
    bonus_points: 1000,
    limited_bonus_points: 0,
    total_points: 11000,
  });
  assert.deepEqual(PUBLIC_PAYMENT_GRANT_FIXTURES.limited_bonus_applied, {
    paid_points: 10000,
    bonus_points: 1000,
    limited_bonus_points: 2000,
    total_points: 13000,
  });
  for (const grant of Object.values(PUBLIC_PAYMENT_GRANT_FIXTURES)) {
    assert.equal(
      grant.total_points,
      grant.paid_points + grant.bonus_points + grant.limited_bonus_points,
    );
  }
});

test("External Identity FixtureはProvider Subject／Token／Secretを公開しない", () => {
  assert.equal(PUBLIC_EXTERNAL_IDENTITY_FIXTURE.start.provider, "google");
  assert.equal(PUBLIC_EXTERNAL_IDENTITY_FIXTURE.line_start.provider, "line");
  assert.equal(PUBLIC_EXTERNAL_IDENTITY_FIXTURE.linked.items.length, 2);
  const serialized = JSON.stringify(PUBLIC_EXTERNAL_IDENTITY_FIXTURE);
  assert.doesNotMatch(
    serialized,
    /subject|access_token|refresh_token|authorization_code|client_secret|internal_id/i,
  );
});

test("Public Catalog Fixtureは集約確率だけを持ち内部情報を公開しない", () => {
  const serialized = JSON.stringify(PUBLIC_CATALOG_FIXTURE);
  const rank = PUBLIC_CATALOG_FIXTURE.data.ranks[0];
  assert.equal(PUBLIC_CATALOG_FIXTURE.data.probability_stages.length, 1);
  assert.equal(rank.rank_name, "Sランク");
  assert.equal(rank.show_total_stock, true);
  assert.equal(rank.total_stock, 10);
  assert.equal(rank.current_video.media_type, "video");
  assert.equal("prizes" in rank, false);
  assert.equal("code" in rank, false);
  assert.equal(
    PUBLIC_CATALOG_FIXTURE.data.probability_stages[0].rank_probabilities[0]
      .total_ppm,
    100000,
  );
  for (const prohibited of [
    "individual_ppm",
    "cost_price",
    "internal_id",
    "provider_secret",
  ]) {
    assert.equal(serialized.includes(prohibited), false);
  }
});

test("Gacha Presentation FixtureはBackend判定済みCTAだけを公開する", () => {
  assert.equal(PUBLIC_GACHA_PRESENTATION_FIXTURE.data.sale_state, "on_sale");
  assert.deepEqual(
    PUBLIC_GACHA_PRESENTATION_FIXTURE.data.allowed_draw_counts,
    [1, 5, 10],
  );
  assert.equal(PUBLIC_GACHA_PRESENTATION_FIXTURE.data.cta.action, "draw");
  assert.doesNotMatch(
    JSON.stringify(PUBLIC_GACHA_PRESENTATION_FIXTURE),
    /user_id|internal_id|email|cookie|session|password/i,
  );
});

test("Gacha Catalog Fixtureは販売状態とUser判定をBackend Presentationで表現する", () => {
  assert.deepEqual(
    Object.keys(PUBLIC_GACHA_CATALOG_DISPLAY_FIXTURES),
    [
      "on_sale",
      "coming_soon",
      "paused",
      "ended",
      "sold_out",
      "authenticated_eligible",
      "charge_anonymous",
      "charge_insufficient",
      "authenticated_ineligible",
      "anonymous",
    ],
  );
  assert.equal(PUBLIC_GACHA_CATALOG_DISPLAY_FIXTURES.charge_insufficient.presentation.purchase_right.amount_to_next, "3000");
  assert.deepEqual(Object.keys(PUBLIC_GACHA_CATALOG_DISPLAY_FIXTURES.charge_anonymous.presentation.purchase_right).sort(),
    ["closed", "counting_started_at", "max_count", "unit_amount"]);
  assert.equal(
    PUBLIC_GACHA_CATALOG_DISPLAY_FIXTURES.authenticated_ineligible.presentation
      .ineligible_reason,
    "audience_not_eligible",
  );
  assert.equal(
    PUBLIC_GACHA_CATALOG_DISPLAY_FIXTURES.paused.presentation.cta.state,
    "disabled",
  );
  assert.equal(
    PUBLIC_GACHA_CATALOG_DISPLAY_FIXTURES.paused.presentation.cta.reason,
    "sales_paused",
  );
  for (const state of ["ended", "sold_out"]) {
    const display =
      PUBLIC_GACHA_CATALOG_DISPLAY_FIXTURES[state].presentation.display;
    assert.equal(display.show_price_points, false);
    assert.equal(display.show_total_count, false);
    assert.equal(display.show_drawn_count, false);
  }
  assert.match(
    PUBLIC_GACHA_CATALOG_DISPLAY_FIXTURES.on_sale.presentation_asset.path,
    /^\/api\/v2\/content\/assets\//,
  );
});

test("Public-safeなResponse Metadata Fixtureを固定する", () => {
  assert.doesNotThrow(() =>
    assertResponseMetadata(PUBLIC_RESPONSE_METADATA_FIXTURE),
  );
  assert.deepEqual(Object.keys(PUBLIC_RESPONSE_METADATA_FIXTURE).sort(), [
    "api_version",
    "idempotency_replayed",
    "request_id",
    "status",
  ]);
});

test("実Networkを使わず固定Export Surfaceだけを公開する", async () => {
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async () => {
    throw new Error("Real network must not be used");
  };
  try {
    const mock = createMockFetch();
    mock.enqueueJson(
      { method: "GET", url: TEST_URL },
      { body: { fixture: true } },
    );
    const response = await browserClient(mock).request({
      path: "/transport-boundary",
      retry: false,
    });
    assert.deepEqual(response.data, { fixture: true });
  } finally {
    globalThis.fetch = originalFetch;
  }

  const exports = Object.keys(await import("../dist/index.js")).sort();
  assert.deepEqual(exports, [
    "CAPABILITY_SITE_MANIFEST_FIXTURE",
    "MINIMAL_SITE_MANIFEST_FIXTURE",
    "PAYMENT_FOUNDATION_FIXTURES",
    "PLATFORM_COMPATIBILITY_FIXTURE",
    "PUBLIC_ACCOUNT_CLOSURE_FIXTURES",
    "PUBLIC_ACCOUNT_SECURITY_FIXTURE",
    "PUBLIC_ACCOUNT_SECURITY_PROBLEM_FIXTURES",
    "PUBLIC_ADVERTISING_ATTRIBUTION_FIXTURES",
    "PUBLIC_AUTH_FIXTURE",
    "PUBLIC_CATALOG_FIXTURE",
    "PUBLIC_CONTACT_FIXTURE",
    "PUBLIC_CONTACT_PROBLEM_FIXTURES",
    "PUBLIC_CONTENT_FIXTURE",
    "PUBLIC_CONTRACT_FIXTURE",
    "PUBLIC_DRAW_FIXTURE",
    "PUBLIC_DRAW_HISTORY_FIXTURES",
    "PUBLIC_DRAW_HISTORY_PROBLEM_FIXTURES",
    "PUBLIC_DRAW_PROBLEM_FIXTURES",
    "PUBLIC_EXCHANGE_ONLY_PRIZE_FIXTURE",
    "PUBLIC_EXTERNAL_IDENTITY_FIXTURE",
    "PUBLIC_FOOTER_PAGES_FIXTURE",
    "PUBLIC_FULFILLMENT_PROBLEM_FIXTURES",
    "PUBLIC_GACHA_CATALOG_DISPLAY_FIXTURES",
    "PUBLIC_GACHA_PRESENTATION_FIXTURE",
    "PUBLIC_GAME_CATALOG_FIXTURES",
    "PUBLIC_GAME_FIXTURES",
    "PUBLIC_IDENTITY_RECOVERY_FIXTURE",
    "PUBLIC_LINE_FRIEND_STATE_FIXTURES",
    "PUBLIC_LINE_FRIEND_STATE_PROBLEM_FIXTURES",
    "PUBLIC_LOGIN_GACHA_ELIGIBILITY_FIXTURES",
    "PUBLIC_MEMBER_RANK_FIXTURES",
    "PUBLIC_MEMBER_RANK_LIST_FIXTURE",
    "PUBLIC_PARTIAL_REMAINING_DRAW_FIXTURE",
    "PUBLIC_PAYMENT_CARD_CAPACITY_FIXTURES",
    "PUBLIC_PAYMENT_CARD_REGISTRATION_FIXTURES",
    "PUBLIC_PAYMENT_CARD_REGISTRATION_PROBLEM_FIXTURES",
    "PUBLIC_PAYMENT_CARD_UI_BOOTSTRAP_FIXTURES",
    "PUBLIC_PAYMENT_GRANT_FIXTURES",
    "PUBLIC_POINT_BALANCE_FIXTURES",
    "PUBLIC_POINT_HISTORY_FIXTURES",
    "PUBLIC_POINT_PRODUCT_FIXTURES",
    "PUBLIC_POINT_READ_PROBLEM_FIXTURES",
    "PUBLIC_PRE_REGISTRATION_FIXTURES",
    "PUBLIC_RESPONSE_METADATA_FIXTURE",
    "PUBLIC_SHIPPING_ONLY_PRIZE_FIXTURE",
    "PUBLIC_SHIPPING_REQUEST_FIXTURE",
    "PUBLIC_SMS_VERIFICATION_FIXTURES",
    "PUBLIC_TOP_BANNERS_FIXTURE",
    "PUBLIC_USER_PRIZE_FIXTURE",
    "SHIPPING_MINIMUM_PROBLEM_FIXTURE",
    "SHIPPING_POLICY_FIXTURES",
    "TestkitAssertionError",
    "TestkitNetworkError",
    "UnexpectedMockRequestError",
    "assertBrowserRequestBoundary",
    "assertCompatibleSiteManifest",
    "assertDrawProblemDetails",
    "assertFulfillmentProblemDetails",
    "assertProblemDetails",
    "assertPublicRequestBoundary",
    "assertResponseMetadata",
    "assertServerSafeRequest",
    "createMockFetch",
  ]);
});

test("shipping minimum fixtures preserve decimal bounds and positive-zero policy", async () => {
  const { SHIPPING_POLICY_FIXTURES, SHIPPING_MINIMUM_PROBLEM_FIXTURE } = await import("../dist/fixtures.js");
  assert.equal(SHIPPING_POLICY_FIXTURES.unrestricted.minimum_points, "0");
  assert.equal(SHIPPING_POLICY_FIXTURES.unrestricted.effective_required_points, "1");
  assert.equal(SHIPPING_POLICY_FIXTURES.unrestricted.zero_total_allowed, false);
  assert.equal(BigInt(SHIPPING_POLICY_FIXTURES.maximum.minimum_points) * 100n, 900719925474099100n);
  const problem = SHIPPING_MINIMUM_PROBLEM_FIXTURE;
  assert.equal(BigInt(problem.selected_total_points) + BigInt(problem.shortfall_points), BigInt(problem.effective_required_points));
  assert.equal(problem.code, "SHIPPING_MINIMUM_POINTS_NOT_MET");
});
