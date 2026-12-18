import { expect, test } from "@playwright/test";

const id = "0198a001-0000-7000-8000-000000000001";
const tier = "0198a001-0000-7000-8000-000000000002";

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => {
    Object.defineProperty(Document.prototype, "cookie", {
      configurable: true, get: () => "__Host-oripa_admin_xsrf=" + "a".repeat(64), set: () => undefined,
    });
  });
  await page.route(/\/admin\/api\/v2\/auth\/(session|permissions)$/u, async route => {
    const path = new URL(route.request().url()).pathname;
    const json = (body: unknown) => route.fulfill({ json: body });
    if (path.endsWith("/auth/session")) return json({
      admin: { id, mfa_verified: false, role: "owner", state: "active" },
      authenticated: true, mfa_required: false, requires_mfa_enrollment: false,
    });
    if (path.endsWith("/auth/permissions")) return json({ permissions: ["catalog.read", "catalog.manage"], role: "owner", request_id: id });
  });
});

test("preview one tier, commit the reviewed CSV, then refetch a competing reservation", async ({ page }) => {
  let revision = 1;
  let processing = false;
  const summary = () => ({ id, title: "検証ゲーム", revision, state: processing ? "scheduled" : "draft", processing,
    next_id: processing ? tier : null, scheduled_at: processing ? "2027-01-01T00:00:00Z" : null });
  await page.route(/\/admin\/api\/v2\/.+$/u, async route => {
    const req = route.request();
    const path = new URL(req.url()).pathname;
    const json = (body: unknown, status = 200) => route.fulfill({ json: body, status });
    if (path.includes("/auth/")) return route.fallback();
    if (path.endsWith("/game-gachas")) return json({ parents: [summary()], games: [], builds: [], events: [] });
    if (path.endsWith("/" + id)) return json({ ...summary(), rank_ids: [], tag_ids: [], events: [], releases: [], issues: [],
      tiers: [{ id: tier, available: true, price_points: 1000, sort_order: 1, count: revision > 1 ? 1 : 0 }] });
    if (req.method() === "GET") return json({ items: [], next_cursor: null });
    expect(req.headers()["x-xsrf-token"]).toBe("a".repeat(64));
    const body = req.postDataJSON();
    expect(body.expected_revision).toBe(revision);
    if (path.endsWith("/preview")) {
      const input = Buffer.from(body.content_base64, "base64").toString();
      const warnings = input.includes("別名") ? ["[CARD_NAME_MISMATCH] 2行目 SAMPLE カード名が異なります。"] : [];
      if (input.includes("999")) warnings.push("SAMPLE の交換ポイントが異なります。");
      return json({ plan_checksum: "b".repeat(64), errors: [], warnings,
      rows: [{ row: 2, external_id: "SAMPLE", name: "カード", rank: 6 }], percentage: "100", return_percent: "98.00", totals: [] });
    }
    if (path.endsWith("/import")) {
      expect(req.headers()["idempotency-key"]).toBeTruthy();
      expect(body.plan_checksum).toBe("b".repeat(64));
      return json({ data: { id, revision: ++revision, warnings: [] }, idempotent_replay: false });
    }
    if (path.endsWith("/preflight")) return json({ issues: [] });
    expect(body.action).toBe("publish");
    processing = true;
    revision++;
    return json({ error: { code: "GAME_CONFLICT", message: "conflict" } }, 409);
  });
  page.on("dialog", dialog => dialog.accept());
  await page.goto("/catalog/game-gachas");
  await page.getByRole("button", { name: "ゲームと版" }).click();
  await expect(page.getByLabel("ゲームキー")).toBeVisible();
  await page.getByRole("button", { name: "一覧を更新" }).click();
  await page.getByRole("button", { name: "検証ゲーム" }).click();
  await page.locator("summary").filter({ hasText: "利用可" }).click();
  const preview = async (name?: string, points = 980) => {
    const csv = "管理ID,確率,交換ポイント,原価" + (name === undefined ? "" : ",カード名") +
      "\nSAMPLE,100," + points + ",1" + (name === undefined ? "" : "," + name);
    const response = page.waitForResponse(r => r.url().endsWith("/preview"));
    await page.getByLabel(/景品CSV/u).setInputFiles({ name: "test.csv", mimeType: "text/csv", buffer: Buffer.from(csv) });
    await response;
    await expect(page.getByRole("heading", { name: /理論還元率 98.00%/u })).toBeVisible();
  };
  for (const name of [undefined, "", "カード"]) {
    await preview(name);
    await expect(page.getByRole("alert").filter({ hasText: "SAMPLE" })).toHaveCount(0);
  }
  await preview("別名", 999);
  const notice = page.getByRole("alert").filter({ hasText: "2行目 SAMPLE" });
  await expect(notice).toContainText("登録名");
  await expect(notice).not.toContainText("公開はできません");
  await expect(page.getByRole("alert").filter({ hasText: "交換ポイント" })).toContainText("公開はできません");
  await preview("別名");
  await expect(notice).toBeVisible();
  await expect(page.getByText(/公開はできません/u)).toHaveCount(0);
  await page.getByRole("button", { name: "段の下書きに保存" }).click();
  await expect(page.getByText("保存しました。")).toBeVisible();
  await page.getByRole("button", { name: "公開前の確認" }).click();
  await page.getByRole("button", { name: "全段を即時公開" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "更新できません" })).toContainText("最新の公開状態");
  await expect(page.getByRole("button", { name: "予約処理中" })).toBeDisabled();
  await expect(page.getByRole("button", { name: "全段を即時公開" })).toHaveCount(0);
});

test("second-page selections survive sorting, failed loads and explicit removal", async ({ page }) => {
  const key = (n: number) => "0198a001-0000-7000-8000-" + String(n).padStart(12, "0");
  const ranks = [106, 105, 104, 103, 102, 101].map(key);
  const tags = [key(101), key(102)];
  const game = { id, title: "ページ検証", revision: 1, state: "draft", tiers: [], events: [], issues: [], releases: [],
    category_id: key(105), tag_ids: tags, rank_ids: ranks, daily_limit: 1, presentation_asset_id: tier,
    publish_start_at: "2026-01-01T00:00:00Z" };
  let mode = "initial";
  const writes: unknown[] = [];
  await page.route(/\/admin\/api\/v2\/catalog\/.+$/u, async route => {
    const req = route.request();
    const url = new URL(req.url());
    if (url.pathname.endsWith("/game-gachas")) {
      return route.fulfill({ json: { parents: [game], games: [], builds: [], events: [] } });
    }
    if (url.pathname.endsWith("/" + id)) {
      if (req.method() === "GET") return route.fulfill({ json: game });
      const body = req.postDataJSON();
      writes.push(body);
      Object.assign(game, body);
      return route.fulfill({ json: { data: { id, revision: ++game.revision, warnings: [] } } });
    }
    expect(url.searchParams.get("limit")).toBe("100");
    const second = url.searchParams.get("cursor") === "page2";
    if (mode === "failure" && second) return route.fulfill({ status: 503, json: {} });
    const items = Array.from({ length: 106 }, (_, i) => ({
      id: key(i + 1), name: "項目" + (i + 1), rank_name: "順位" + (i + 1),
    }));
    if (mode === "initial") items.reverse();
    if (mode === "hidden") items.splice(104, 1);
    return route.fulfill({ json: { items: second ? items.slice(100) : items.slice(0, 100), next_cursor: second ? null : "page2" } });
  });
  const open = async () => {
    await page.goto("/catalog/game-gachas");
    await page.getByRole("button", { name: game.title }).click();
    await page.locator("summary").filter({ hasText: "基本情報と候補の設定" }).click();
  };
  const category = page.locator('select[name="category"]');
  const selected = async () => {
    await expect(category).toHaveValue(key(105));
    await expect(page.locator('select[name="tag"]')).toHaveValues(tags);
    for (const [i, rank] of ranks.entries()) await expect(page.locator('select[name="rank"]').nth(i)).toHaveValue(rank);
  };
  const save = page.getByRole("button", { name: "設定を保存" });
  await open();
  await expect(category).toHaveValue(key(105));
  mode = "sorted";
  await open();
  await selected();
  await page.locator('input[name="limit"]').fill("12");
  await save.click();
  await expect(page.getByText("保存しました。")).toBeVisible();
  expect(writes).toEqual([expect.objectContaining({ category_id: key(105), tag_ids: tags, rank_ids: ranks, daily_limit: 12 })]);
  await open();
  await selected();
  mode = "failure";
  await page.reload();
  await expect(page.locator("#game-feedback").getByRole("alert")).toContainText("取得できません");
  await expect(save).toHaveCount(0);
  mode = "hidden";
  await open();
  await expect(page.getByRole("alert").filter({ hasText: "再取得" })).toBeVisible();
  await expect(save).toBeDisabled();
  expect(writes).toHaveLength(1);
  mode = "sorted";
  await open();
  await category.selectOption("");
  await page.locator('select[name="tag"]').selectOption([]);
  await save.click();
  await expect(page.getByText("保存しました。")).toBeVisible();
  expect(writes[1]).toMatchObject({ category_id: null, tag_ids: [], rank_ids: ranks });
});
