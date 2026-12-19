import { expect, test, type Page } from "@playwright/test";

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
    if (path.endsWith("/preflight")) return json({ ...summary(), issues: [] });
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

const v2 = "0198a001-0000-7000-8000-000000000012";
const v3 = "0198a001-0000-7000-8000-000000000013";
const thumbnail = { name: "test.png", mimeType: "image/png", buffer: Buffer.from("synthetic") };

async function candidate(page: Page) {
  const ranks = Array.from({ length: 6 }, (_, i) => ({ id: id.slice(0, -1) + (i+1), rank_name: (i+1) + "等" }));
  const parent = { id, title: "候補版検証", state: "draft", revision: 1, tiers: [], events: [], issues: [],
    build_id: null as string | null, daily_limit: 5, presentation_asset_id: tier, publish_start_at: "2026-01-01T00:00:00Z",
    tag_ids: [], rank_ids: ranks.map(r => r.id), releases: [] };
  const builds = [v2, v3].map((key, i) => ({ id: key, path: "game/V" + (i+2), interface_versions: [1],
    enabled: true, revision: 1, created_at: parent.publish_start_at }));
  const writes: { build_id: string | null; daily_limit: number; expected_revision?: number }[] = [];
  const mock = { parent, builds, writes, uploads: 0, missing: false, failure: false };
  await page.route(/\/admin\/api\/v2\/catalog\/.+$/u, async route => {
    const req = route.request();
    const path = new URL(req.url()).pathname;
    const reply = (json: unknown, status = 200) => route.fulfill({ json, status });
    if (req.method() === "GET") {
      if (path.endsWith("/game-gachas")) return mock.failure ? reply({}, 503) :
        reply({ parents: [parent], games: [], builds: mock.missing ? builds.slice(1) : builds, events: [] });
      if (path.endsWith("/" + id)) return reply(parent);
      return reply({ items: path.includes("rank") ? ranks : [], next_cursor: null });
    }
    const body = req.postDataJSON();
    if (path.endsWith("/gacha-thumbnails")) {
      mock.uploads++;
      return reply({ data: { id: tier } }, 201);
    }
    if (path.endsWith("/builds/" + v2)) {
      expect(body.expected_revision).toBe(builds[0].revision);
      builds[0].enabled = body.enabled;
      return reply({ data: { id: v2, revision: ++builds[0].revision, warnings: [] } });
    }
    expect(path.endsWith("/game-gachas") || path.endsWith("/game-gachas/" + id)).toBe(true);
    writes.push(body);
    if (body.build_id === v2 && !builds[0].enabled) return reply({ error: { code: "GAME_CONFLICT" } }, 409);
    Object.assign(parent, { title: body.title, build_id: body.build_id, daily_limit: body.daily_limit });
    return reply({ data: { id, revision: ++parent.revision, warnings: [] } });
  });
  const click = (name: string) => page.getByRole("button", { name, exact: true }).click();
  const open = async () => {
    await click("一覧を更新");
    await click(parent.title);
    await page.locator("summary").filter({ hasText: "基本情報と候補の設定" }).click();
  };
  const saved = () => expect(page.getByText("保存しました。")).toBeVisible();
  const toggle = async () => {
    await click("ゲームと版");
    await page.getByText("game/V2", { exact: true }).locator("..").getByRole("button").click();
    await saved();
  };
  const build = page.locator('details select[name="build"]');
  const limit = page.locator('input[name="limit"]');
  const save = page.getByRole("button", { name: "設定を保存" });
  await page.goto("/catalog/game-gachas");
  return { mock, click, open, toggle, build, limit, save, saved };
}

for (const [width, missing, recovery] of [[390, false, "enable"], [1440, true, "clear"],
  [390, false, "clear"], [1440, false, "replace"], [390, true, "replace"]] as const) {
  test("candidate build " + [width, missing, recovery].join(" "), async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    const { mock, open, toggle, build, limit, save, saved } = await candidate(page);
    await open();
    await build.selectOption(v2);
    await save.click();
    await saved();
    await toggle();
    mock.missing = missing;
    await open();
    await expect(build).toHaveValue(v2);
    await expect(build.locator("option:checked")).toContainText(missing ? "未取得" : "game/V2（停止中）");
    const guidance = page.getByRole("alert").filter({ hasText: "一覧を更新" });
    await expect(guidance).toContainText("未指定");
    await expect(guidance).toContainText(missing ? v2 : "停止中");
    await expect(save).toBeDisabled();
    await limit.fill("12");
    await limit.press("Enter");
    await page.locator('input[name="image"]').setInputFiles(thumbnail);
    await limit.evaluate(input => (input as HTMLInputElement).form!.requestSubmit());
    await expect(save).toBeDisabled();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    await open();
    await expect(build).toHaveValue(v2);
    await expect(limit).toHaveValue("5");
    expect(mock.uploads).toBe(0);
    expect(mock.writes).toMatchObject([{ build_id: v2, expected_revision: 1, daily_limit: 5 }]);
    expect(mock.parent).toMatchObject({ build_id: v2, daily_limit: 5, revision: 2 });

    const choice = recovery === "enable" ? v2 : recovery === "clear" ? "" : v3;
    if (recovery === "enable") {
      await toggle();
      await open();
    } else {
      await build.selectOption(choice);
    }
    await expect(build).toHaveValue(choice);
    await limit.fill("12");
    await save.click();
    await saved();
    await open();
    expect(mock.writes).toHaveLength(2);
    expect(mock.writes[1]).toMatchObject({ build_id: choice || null, daily_limit: 12, expected_revision: 2 });
    expect(mock.parent).toMatchObject({ build_id: choice || null, daily_limit: 12, revision: 3 });
    await expect(build).toHaveValue(choice);
    await expect(limit).toHaveValue("12");
  });
}

test("candidate build stopped during editing and failed list refresh never clear the selection", async ({ page }) => {
  const { mock, open, click, build, limit, save } = await candidate(page);
  mock.parent.build_id = v2;
  await open();
  await expect(build).toHaveValue(v2);
  mock.builds[0].enabled = false;
  await limit.fill("12");
  await save.click();
  await expect(page.getByRole("alert").filter({ hasText: "更新できません" })).toBeVisible();
  mock.failure = true;
  await click("一覧を更新");
  await expect(page.locator("#game-feedback").getByRole("alert")).toContainText("管理APIで処理できません");
  await expect(save).toHaveCount(0);
  mock.failure = false;
  await open();
  await expect(build).toHaveValue(v2);
  await expect(limit).toHaveValue("5");
  await expect(save).toBeDisabled();
  expect(mock.writes).toMatchObject([{ build_id: v2, daily_limit: 12, expected_revision: 1 }]);
  expect(mock.parent).toMatchObject({ build_id: v2, revision: 1 });
});

test("unassigned draft creation and edits allow null but switching requires an enabled build", async ({ page }) => {
  const { mock, click, open, save, saved } = await candidate(page);
  await click("新規作成");
  await page.locator('input[name="title"]').fill("新規下書き");
  await page.locator('input[name="image"]').setInputFiles(thumbnail);
  await click("下書きを登録");
  await saved();
  await open();
  await save.click();
  await saved();
  expect(mock.uploads).toBe(1);
  expect(mock.writes).toMatchObject([{ build_id: null }, { build_id: null }]);
  mock.builds[0].enabled = false;
  Object.assign(mock.parent, { current_id: tier, source_id: tier, state: "live", releases: [{ id: tier, build_id: v3, tiers: [] }] });
  await open();
  const target = page.locator("form").filter({ hasText: "ゲーム版だけを切替" }).locator("select");
  await expect(target).toHaveValue("");
  expect(await target.evaluate(el => (el as HTMLSelectElement).checkValidity())).toBe(false);
  await expect(target.locator('option[value="' + v2 + '"]')).toHaveCount(0);
  await target.selectOption(v3);
  expect(await target.evaluate(el => (el as HTMLSelectElement).checkValidity())).toBe(true);
});

test("audit compatibility, change recovery and record removal only after confirmation", async ({ page }) => {
  const { mock, click } = await candidate(page);
  let status = "stopped";
  let recovery: string | null = null;
  const history: unknown[] = [];
  mock.builds[0].enabled = false;
  await page.route(/\/admin\/api\/v2\/catalog\/.+$/u, async route => {
    const path = new URL(route.request().url()).pathname;
    const json = (body: unknown) => route.fulfill({ json: body });
    if (path.endsWith("/lifecycle")) return json({
      parents: [{ parent_id: id, sale_id: v3, recovery_id: recovery, source_ids: [v3] }],
      confirmations: history,
      builds: [{ build_id: v2, status, stopped_at: "2026-01-01T00:00:00Z", elapsed: true,
        current: [], scheduled: [], last: [], recovery: [], expires_at: null, can_queue: status === "stopped" }],
    });
    if (!/\/(confirm|recovery|retire)$/u.test(path)) return route.fallback();
    const data = route.request().postDataJSON();
    expect(route.request().headers()["idempotency-key"]).toBeTruthy();
    if (path.endsWith("/retire")) {
      expect(data.files_removed).toBe(status === "pending");
      expect(data.expected_revision).toBe(mock.builds[0].revision++);
      status = data.transition;
    } else {
      expect(data.expected_revision).toBe(mock.parent.revision++);
      if (path.endsWith("/confirm")) {
        expect(data.source_ids).toEqual([v3]);
        expect(data.measures.sale_storage).toEqual(["a"]);
        expect(data.confirmed).toBe(true);
        history.push({...data, parent_id: id, actor: id, formats: ["game/V3"], confirmed_at: "2026-04-01T00:00:00Z"});
      } else recovery = data.recovery_id;
    }
    return json({ data: {id, revision: mock.parent.revision, warnings: []} });
  });
  await click("ゲームと版");
  await page.getByLabel("対象の親").selectOption(id);
  await page.getByLabel("確認する復旧版").selectOption(v3);
  await page.getByLabel("保存形式に対応").first().check();
  await page.getByLabel("選択した版の組", {exact: false}).check();
  await click("互換確認を記録");
  await expect(page.getByText("確認履歴（1件）")).toBeVisible();
  await page.getByLabel("復旧の入口").selectOption(v3);
  await click("復旧設定を保存");
  await expect(page.getByText(/復旧版　game\/V3/u)).toBeVisible();
  await page.getByText(/使用状況・削除管理/u).click();
  page.on("dialog", d => d.accept());
  await click("削除待ちにする");
  await click("手動削除の完了を記録");
  await expect(page.getByText(/使用状況・削除管理　削除済み/u)).toBeVisible();
});

for (const width of [390, 1440]) {
  test("compatibility approval belongs to one reviewed combination at " + width, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    const { mock, click } = await candidate(page);
    const v1 = tier;
    mock.builds.push({ ...mock.builds[0], id: v1, path: "game/V1" });
    const peer = { ...mock.parent, id: v1, title: "別の親" };
    let sources = [v1];
    const history: unknown[] = [];
    const writes: unknown[] = [];
    await page.route(/\/admin\/api\/v2\/catalog\/(game-gachas|game-registry\/lifecycle|game-gachas\/[^/]+\/confirm)$/u, async route => {
      const req = route.request();
      if (req.url().endsWith("/game-gachas")) return route.fulfill({ json: {
        parents: [mock.parent, peer], games: [], builds: mock.builds, events: [],
      } });
      if (req.url().endsWith("/lifecycle")) return route.fulfill({ json: {
        parents: [id, v1].map(parent_id => ({ parent_id, sale_id: v1, recovery_id: null, source_ids: sources })),
        confirmations: history, builds: [],
      } });
      const data = req.postDataJSON();
      writes.push(data);
      history.push({ ...data, parent_id: id, actor: v3, formats: ["game/V1", "game/V2", "game/V3"],
        confirmed_at: "2026-12-19T15:00:00.125456Z" });
      return route.fulfill({ json: { data: { id, revision: ++mock.parent.revision, warnings: [] } } });
    });
    const parent = page.getByLabel("対象の親");
    const sale = page.getByLabel("確認する販売版");
    const recovery = page.getByLabel("確認する復旧版");
    const checked = page.getByLabel("選択した版の組");
    const measure = page.getByLabel("保存形式に対応").first();
    const submit = page.getByRole("button", { name: "互換確認を記録" });
    const registry = async () => {
      await click("ゲームと版");
      await parent.selectOption(id);
    };
    const approve = async () => {
      await sale.selectOption(v2);
      await recovery.selectOption(v1);
      await measure.check();
      await checked.check();
      await expect(submit).toBeEnabled();
    };
    const invalidated = async (retain = false, count = 0) => {
      await expect(checked).not.toBeChecked();
      await expect(measure).toBeChecked({ checked: retain });
      await expect(submit).toBeDisabled();
      await checked.press("Enter");
      await submit.evaluate(button => (button as HTMLButtonElement).form?.requestSubmit());
      expect(writes).toHaveLength(count);
    };
    await registry();
    await approve();
    await sale.selectOption(v3);
    await invalidated();
    await sale.selectOption(v2);
    await invalidated();
    await approve();
    await recovery.selectOption(v2);
    await invalidated();
    await approve();
    await recovery.selectOption("");
    await invalidated();
    await approve();
    await parent.selectOption(v1);
    await invalidated();
    await parent.selectOption(id);
    await invalidated();
    await approve();
    sources = [v1, v3];
    await registry();
    await invalidated();
    await approve();
    await page.getByLabel("旧通信仕様の応答を維持").first().check();
    await invalidated(true);
    await checked.check();
    // A changed DOM value without a change event must also fail the submit-time comparison.
    await sale.evaluate((el, value) => { (el as HTMLSelectElement).value = value; }, v3);
    await submit.click();
    expect(writes).toHaveLength(0);
    await recovery.selectOption(v2);
    await sale.selectOption(v3);
    await invalidated();
    await measure.check();
    await checked.check();
    await submit.click();
    await expect(page.getByText("確認履歴（1件）")).toBeVisible();
    expect(writes).toEqual([expect.objectContaining({ sale_id: v3, recovery_id: v2, source_ids: sources,
      confirmed: true, measures: expect.objectContaining({ sale_storage: ["a"], recovery_rounds: [] }) })]);
    await page.reload();
    await registry();
    await page.getByText("確認履歴（1件）").click();
    const item = page.locator("details").filter({ hasText: "確認履歴" });
    await expect(item).toContainText(/2026\/12\/20 0+?:00:00 JST/u);
    await expect(item).toContainText("確認者 " + v3);
    await expect(item).toContainText("販売版 game/V3 復旧版 game/V2");
    await expect(item).toContainText("対象形式 game/V1、game/V2、game/V3");
    await expect(item).toContainText("保存形式に対応");
    await approve();
    mock.builds[0].enabled = false;
    await registry();
    await invalidated(false, 1);
    await expect(sale.locator('option[value="' + v2 + '"]')).toHaveCount(0);
    expect(writes).toHaveLength(1);
  });
}

test("preflight shows the blocking build and discards a stale success on conflict", async ({ page }) => {
  const { mock, click } = await candidate(page);
  const missing = "販売版と復旧版の互換確認が必要です。「ゲームと版」で候補の販売版、復旧版、対象の保存形式を確認して記録してください。";
  const unsupported = "販売版が通信仕様1に未対応です。通信仕様1に対応する販売版を選び直してください。";
  let issues: string[] = [];
  let attempts = 0;
  await page.route("**/preflight", route => route.fulfill({ json: { ...mock.parent, issues } }));
  await page.route("**/actions", route => {
    attempts++;
    return route.fulfill({ status: 409, json: { code: "GAME_CONFLICT", message: missing } });
  });
  await click(mock.parent.title);
  const success = page.getByText("全段の確認が完了しました。");
  const publish = page.getByRole("button", { name: "全段を即時公開" });
  const schedule = page.getByRole("button", { name: "全段を予約" });
  for (const reason of [missing, unsupported, "復旧版は使用できません。", missing]) {
    issues = [reason, "景品を確認してください。"];
    await click("公開前の確認");
    await expect(page.getByRole("status").filter({ hasText: reason })).toContainText("景品を確認");
    await expect(success).toHaveCount(0);
    await expect(publish).toBeDisabled();
    await expect(schedule).toBeDisabled();
  }
  for (const mode of ["single", "edited", "confirmed"]) {
    issues = [];
    await click("公開前の確認");
    await expect(success).toBeVisible();
    await expect(schedule).toBeEnabled();
    await expect(publish).toBeEnabled();
    if (mode === "single") {
      await click("最新の状態を取得");
      await expect(success).toHaveCount(0);
    } else if (mode === "edited") {
      await page.locator("summary").filter({ hasText: "基本情報と候補の設定" }).click();
      await page.locator('details select[name="build"]').selectOption(v2);
      await expect(success).toHaveCount(0);
      await expect(publish).toHaveCount(0);
    }
  }
  expect(attempts).toBe(0);
  page.on("dialog", dialog => dialog.accept());
  await publish.click();
  await expect(page.getByRole("alert").filter({ hasText: "更新できません" })).toBeVisible();
  await expect(success).toHaveCount(0);
  await expect(publish).toHaveCount(0);
  expect(attempts).toBe(1);
});

for (const width of [390, 1440]) {
  test("game catalog, conditions, stock and release at " + width, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    page.on("dialog", dialog => dialog.accept());
    const { mock, click, saved } = await candidate(page);
    const row = { external_id: "CARD-001", status: "active", candidate: true, csv_value: 30,
      remaining: -1, overdraw: 1, pending_action: null, pending_value: null };
    const bet = { id: tier, version_id: v3, price_points: 1000, available: true, sort_order: 1, count: 1,
      return_percent: "85.00", show_lineup: true, hidden_ids: [] };
    Object.assign(mock.parent, { state: "live", current_id: v3, references: [row], stock_warnings: [row], build_id: v2,
      tiers: [bet], current_tiers: [{ ...bet, actual_return: { startAt: "2026-12-09T00:00:00+09:00",
        endExclusive: "2026-12-16T00:00:00+09:00", count: "2", consumedCoin: "2000", exchangePoints: "1500",
        displayPercent: "75.0" } }], events: [{ action: "Reference", detail: "CARD-001 set", actor: tier,
        created_at: "2026-12-15T00:00:00Z" }] });
    const writes: Record<string, unknown>[] = [];
    await page.route(/\/(tiers\/[^/]+|actions|preflight|references)$/u, async route => {
      const path = route.request().url();
      if (path.endsWith("/preflight")) return route.fulfill({ json: mock.parent });
      const body = route.request().postDataJSON();
      writes.push(body);
      if (path.endsWith("/actions")) {
        Object.assign(mock.parent, { next_id: tier, scheduled_at: body.scheduled_at });
        Object.assign(row, { pending_action: "reset", pending_value: 30 });
      }
      return route.fulfill({ json: { data: { id, revision: ++mock.parent.revision, warnings: [] } } });
    });
    await click("一覧を更新");
    await expect(page.getByText(/在庫参考値の警告.*超過 1/u)).toBeVisible();
    await click(mock.parent.title);
    await expect(page.getByText(/理論還元率 85.00%.*実績還元率 75.0%/u)).toBeVisible();
    await page.locator("summary").filter({ hasText: "基本情報と候補の設定" }).click();
    await page.getByLabel("遊び方").fill("手順 A");
    await page.getByLabel("重要事項").fill("項目 B");
    await click("設定を保存");
    await saved();
    expect(mock.writes[0]).toMatchObject({ how_to_play: "手順 A", important_notes: "項目 B" });
    await page.locator("summary").filter({ hasText: "1,000コイン" }).click();
    await page.getByLabel("一覧を表示する").uncheck();
    await page.getByLabel(/非表示カードの管理ID/u).fill("CARD-001");
    await page.locator("summary").filter({ hasText: "対象者条件" }).click();
    await page.locator('[name="member_rank_mode"]').selectOption("only");
    await page.locator('[name="member_rank_level"]').fill("4");
    await page.locator('[name="purchase_count_mode"]').selectOption("gte");
    await page.locator('[name="purchase_count_value"]').fill("2");
    await click("段の設定を保存");
    await saved();
    expect(writes[0]).toMatchObject({ show_lineup: false, hidden_ids: ["CARD-001"], conditions: {
      member_rank_mode: "only", member_rank_level: 4, purchase_count_mode: "gte", purchase_count_value: 2,
    } });
    await page.getByLabel("次の一括公開・予約").selectOption("reset");
    await click("公開前の確認");
    await page.getByLabel("予約日時（日本時間）", { exact: true }).fill("2027-01-12T12:00");
    await click("全段を予約");
    await expect(page.getByText(/JST の予約.*設定し直す 30/u)).toBeVisible();
    expect(writes[1]).toMatchObject({ action: "schedule", references: [{ external_id: row.external_id, action: "reset", value: null }] });
    await page.getByLabel("直接操作").selectOption("add");
    await page.getByLabel("追加する数").fill("12");
    await click("今すぐ反映");
    await saved();
    expect(writes[2]).toMatchObject({ action: "add", value: 12, expected_remaining: -1 });
    await page.locator("summary").filter({ hasText: "操作の記録" }).click();
    await expect(page.getByText(/在庫参考値の直接変更.*CARD-001 set/u)).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
  });
}
