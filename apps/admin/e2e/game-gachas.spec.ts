import { expect, test } from "@playwright/test";

const id = "0198a001-0000-7000-8000-000000000001";
const tier = "0198a001-0000-7000-8000-000000000002";

test("preview one tier, commit the reviewed CSV, then refetch a competing reservation", async ({ page }) => {
  await page.addInitScript(() => {
    Object.defineProperty(Document.prototype, "cookie", {
      configurable: true, get: () => "__Host-oripa_admin_xsrf=" + "a".repeat(64), set: () => undefined,
    });
  });
  let revision = 1;
  let processing = false;
  const summary = () => ({ id, title: "検証ゲーム", revision, state: processing ? "scheduled" : "draft", processing,
    next_id: processing ? tier : null, scheduled_at: processing ? "2027-01-01T00:00:00Z" : null });
  await page.route(/\/admin\/api\/v2\/.+$/u, async route => {
    const req = route.request();
    const path = new URL(req.url()).pathname;
    const json = (body: unknown, status = 200) => route.fulfill({ json: body, status });
    if (path.endsWith("/auth/session")) return json({
      admin: { id, mfa_verified: false, role: "owner", state: "active" },
      authenticated: true, mfa_required: false, requires_mfa_enrollment: false,
    });
    if (path.endsWith("/auth/permissions")) return json({ permissions: ["catalog.read", "catalog.manage"], role: "owner", request_id: id });
    if (path.endsWith("/game-gachas")) return json({ parents: [summary()], games: [], builds: [], events: [] });
    if (path.endsWith("/" + id)) return json({ ...summary(), rank_ids: [], tag_ids: [], events: [], releases: [], issues: [],
      tiers: [{ id: tier, available: true, price_points: 1000, sort_order: 1, count: revision > 1 ? 1 : 0 }] });
    if (req.method() === "GET") return json({ items: [], next_cursor: null });
    expect(req.headers()["x-xsrf-token"]).toBe("a".repeat(64));
    const body = req.postDataJSON();
    expect(body.expected_revision).toBe(revision);
    if (path.endsWith("/preview")) return json({ plan_checksum: "b".repeat(64), errors: [], warnings: [],
      rows: [{ row: 2, external_id: "SAMPLE", name: "カード", rank: 6 }], percentage: "100", return_percent: "98.00", totals: [] });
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
  await page.getByLabel(/景品CSV/u).setInputFiles({ name: "test.csv", mimeType: "text/csv",
    buffer: Buffer.from("管理ID,確率,交換ポイント,原価\nSAMPLE,100,980,1") });
  await expect(page.getByRole("heading", { name: /理論還元率 98.00%/u })).toBeVisible();
  await page.getByRole("button", { name: "段の下書きに保存" }).click();
  await expect(page.getByText("保存しました。")).toBeVisible();
  await page.getByRole("button", { name: "公開前の確認" }).click();
  await page.getByRole("button", { name: "全段を即時公開" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "更新できません" })).toContainText("最新の公開状態");
  await expect(page.getByRole("button", { name: "予約処理中" })).toBeDisabled();
  await expect(page.getByRole("button", { name: "全段を即時公開" })).toHaveCount(0);
});
