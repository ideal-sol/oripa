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

async function reviewEditor(page: Page, width: number) {
  await page.setViewportSize({ width, height: 900 });
  const { mock, click, saved } = await candidate(page);
  const bets = [tier, v2].map((key, i) => ({ id: key, version_id: v3, price_points: 1000 * (i + 1),
    available: true, sort_order: 1, count: 1, show_lineup: true, hidden_ids: [] }));
  const rows = ["CARD-001", "B", "C"].map((external_id, i) => ({ external_id, status: i === 2 ? "cleared" : "active",
    candidate: true, csv_value: 30, remaining: i === 2 ? null : 1, overdraw: 0, pending_action: null, pending_value: null }));
  const parent = Object.assign(mock.parent, { revision: 8, build_id: v2, references: rows });
  Object.assign(parent, { tiers: bets });
  const actions: Record<string, unknown>[] = [];
  const edits: Record<string, unknown>[] = [];
  const requests = { checks: 0, error: 0, wait: Promise.resolve(), dismiss: false, current: {} };
  page.on("dialog", dialog => requests.dismiss ? dialog.dismiss() : dialog.accept());
  await page.route(/\/(tiers\/[^/]+|actions|preflight)$/u, async route => {
    const path = route.request().url();
    const body = route.request().postDataJSON();
    if (route.request().method() === "PUT" && body.expected_revision < parent.revision) {
      edits.push(body);
      return route.fulfill({ status: 409, json: { error: { code: "GAME_CONFLICT" } } });
    }
    expect(body.expected_revision).toBe(parent.revision);
    if (path.endsWith("/preflight")) {
      requests.checks++;
      await requests.wait;
      return route.fulfill({ json: parent });
    }
    if (path.endsWith("/actions")) {
      actions.push(body);
      if (body.action === "reset") Object.assign(bets[0], requests.current);
    } else {
      edits.push(body);
      if (requests.error) return route.fulfill({ status: requests.error, json: { error: { code: "GAME_CONFLICT" } } });
      Object.assign(bets.find(b => path.endsWith(b.id))!, body);
    }
    return route.fulfill({ json: { data: { id, revision: ++parent.revision, warnings: [] } } });
  });
  const open = async () => { await click("一覧を更新"); await click(parent.title); };
  const first = page.locator("details").filter({ has: page.locator('summary').filter({ hasText: /^1,000コイン/u }) }).first();
  const second = page.locator("details").filter({ has: page.locator('summary').filter({ hasText: /^2,000コイン/u }) }).first();
  const saveTier = async (which = first) => {
    await which.getByRole("button", { name: "段の設定を保存" }).click();
    await saved();
  };
  const check = page.getByRole("button", { name: "公開前の確認" });
  const confirm = async (schedule: boolean) => {
    await check.click();
    await expect(page.getByText("全段の確認が完了しました。")).toBeVisible();
    if (schedule) await page.getByLabel("予約日時（日本時間）", { exact: true }).fill("2027-01-12T12:00");
    await click(schedule ? "全段を予約" : "全段を即時公開");
    await saved();
  };
  return { open, first, second, parent, bets, rows, click, saveTier, check, confirm, edits, actions, requests };
}

for (const width of [390, 1440]) {
  test("review unsaved tier cannot be released at " + width, async ({ page }) => {
    const { open, first, check, edits, actions, requests } = await reviewEditor(page, width);
    await open();
    await first.locator("summary").first().click();
    await first.getByLabel("一覧を表示する").uncheck();
    await first.locator("summary").filter({ hasText: "対象者条件" }).click();
    await first.locator('[name="audience_code"]').selectOption("line_users");
    await check.evaluate(b => (b as HTMLButtonElement).click());
    await expect(check).toBeDisabled({ timeout: 1500 });
    await expect(page.getByRole("alert").filter({ hasText: "未保存" })).toContainText("1,000");
    expect([edits.length, requests.checks, actions.length]).toEqual([0, 0, 0]);
  });

  for (const schedule of [true, false]) {
    test("review reset survives save " + (schedule ? "schedule " : "publish ") + width, async ({ page }) => {
      const { open, first, saveTier, confirm, actions, edits } = await reviewEditor(page, width);
      const select = page.getByLabel("次の一括公開・予約").first();
      for (const before of [true, false]) {
        await open();
        if (before) await select.selectOption("reset");
        await first.locator("summary").first().click();
        await first.getByLabel("一覧を表示する").uncheck();
        await first.locator("summary").filter({ hasText: "対象者条件" }).click();
        await first.locator('[name="audience_code"]').selectOption("line_users");
        await saveTier();
        expect(edits.at(-1)).toMatchObject({ show_lineup: false, hidden_ids: [],
          conditions: { audience_code: "line_users" }, available: true, sort_order: 1 });
        if (!before) await select.selectOption("reset");
        await expect(select).toHaveValue("reset", { timeout: 1500 });
        await expect(page.getByText(/管理中の場合のみCSV値で設定し直す 30/u)).toBeVisible();
        await confirm(schedule);
        expect(actions.at(-1)).toMatchObject({ action: schedule ? "schedule" : "publish",
          references: [{ external_id: "CARD-001", action: "reset", value: null }] });
        await expect(select).toHaveValue("");
      }
      expect(actions).toHaveLength(2);
    });
  }

  test("review release comparison includes lineup at " + width, async ({ page }) => {
    const { open, parent, bets } = await reviewEditor(page, width);
    const table = page.locator("table").filter({ hasText: "作成元" });
    const line = table.locator("tr").filter({ hasText: "1000コイン" });
    for (const visible of [false, true]) {
      const original = { ...bets[0], show_lineup: visible ? false : undefined };
      Object.assign(parent, { source_id: v2, current_id: v3, tiers: [original, bets[1]], releases: [
        { id: v2, build_id: v2, tiers: [original, bets[1]] },
        { id: v3, build_id: v2, tiers: [{ ...original, show_lineup: visible }, bets[1]] },
      ] });
      await open();
      await expect(line).toHaveCount(1, { timeout: 1500 });
      await expect(line.locator("td")).toContainText(visible ?
        ["排出リスト非表示", "排出リスト表示", "排出リスト非表示"] : ["排出リスト表示", "排出リスト非表示", "排出リスト表示"]);
      await expect(table.locator("tr").filter({ hasText: "2000コイン" })).toHaveCount(0);
    }
    Object.assign(parent, { tiers: [{ ...bets[1], available: false }], releases: [
      { id: v2, build_id: v2, tiers: [bets[0]] }, { id: v3, build_id: v2, tiers: [bets[1]] },
    ] });
    await open();
    await expect(line.locator("td")).toContainText(["排出リスト表示", "なし", "なし"]);
    await expect(table.locator("tr").filter({ hasText: "2000コイン" }).locator("td")).toContainText(["なし", "利用可", "準備中"]);
  });

  test("review dirty tiers survive failures, other saves, discard and recheck at " + width, async ({ page }) => {
    const { open, first, second, saveTier, check, confirm, requests, actions, parent } = await reviewEditor(page, width);
    await open();
    await first.locator("summary").first().click();
    await first.locator("summary").filter({ hasText: "対象者条件" }).click();
    await check.click();
    const publish = page.getByRole("button", { name: "全段を即時公開" });
    await expect(publish).toBeVisible();
    await page.getByLabel("予約日時（日本時間）", { exact: true }).fill("2027-01-12T12:00");
    const oldForm = await publish.evaluateHandle(button => (button as HTMLButtonElement).form!);
    await first.getByLabel(/非表示カード/u).fill("CARD-001");
    await expect(publish).toHaveCount(0);
    await oldForm.evaluate(form => {
      form.querySelector("button")!.click();
      form.requestSubmit();
    });
    await expect(check).toBeDisabled();
    await first.getByLabel(/非表示カード/u).fill("");
    await expect(check).toBeEnabled();
    await expect(publish).toHaveCount(0);
    for (const [mode, input, option, amount] of [
      ["member_rank_mode", "member_rank_level", "only", "3"],
      ["purchase_count_mode", "purchase_count_value", "gte", "2"],
      ["purchase_amount_mode", "purchase_amount_value", "gte", "500"],
    ]) {
      const select = first.locator('[name="' + mode + '"]');
      await select.selectOption(option);
      await first.locator('[name="' + input + '"]').fill(amount);
      await expect(check).toBeDisabled();
      await select.selectOption("none");
      await expect(check).toBeEnabled();
    }
    await first.getByLabel("一覧を表示する").uncheck();
    await second.locator("summary").first().click();
    await second.getByLabel("利用可能").uncheck();
    await saveTier(second);
    await expect(check).toBeDisabled();
    await first.locator("summary").first().click();
    await expect(first.getByLabel("一覧を表示する")).not.toBeChecked();
    for (const status of [422, 409]) {
      requests.error = status;
      await first.getByRole("button", { name: "段の設定を保存" }).click();
      await expect(page.locator("#game-feedback").getByRole("alert")).toBeVisible();
      await expect(check).toBeDisabled();
      await expect(first.getByLabel("一覧を表示する")).not.toBeChecked();
    }
    expect([requests.checks, actions.length, parent.revision]).toEqual([1, 0, 9]);
    await page.getByRole("button", { name: "この段の変更を破棄" }).click();
    await expect(first.getByLabel("一覧を表示する")).toBeChecked();
    await expect(publish).toHaveCount(0);
    await page.getByLabel("管理IDを検索").fill("unknown");
    await confirm(false);
    expect(actions).toEqual([{ action: "publish", expected_revision: 9 }]);
  });

  test("review late preflight and a new edit at " + width, async ({ page }) => {
    const { open, first, check, requests, actions } = await reviewEditor(page, width);
    await open();
    await first.locator("summary").first().click();
    let respond!: () => void;
    requests.wait = new Promise<void>(resolve => { respond = resolve; });
    await check.click();
    await expect.poll(() => requests.checks).toBe(1);
    // Simulate an input event already in flight when the fieldset was disabled.
    await first.locator('[name="audience_code"]').evaluate(el => {
      (el as HTMLSelectElement).value = "line_users";
      el.dispatchEvent(new Event("change", { bubbles: true }));
    });
    respond();
    await expect(page.getByText("処理中…", { exact: true })).toHaveCount(0);
    await expect(check).toBeDisabled();
    await expect(page.getByText("全段の確認が完了しました。")).toHaveCount(0);
    await page.getByRole("button", { name: "この段の変更を破棄" }).click();
    await expect(page.getByRole("button", { name: "全段を予約" })).toHaveCount(0);
    await check.click();
    await expect(page.getByRole("button", { name: "全段を予約" })).toBeEnabled();
    expect(actions).toHaveLength(0);
  });

  test("review stock plans survive only valid reloads at " + width, async ({ page }) => {
    const { open, rows, first, saveTier, check, click, confirm, requests, actions } = await reviewEditor(page, width);
    await open();
    const select = page.getByLabel("次の一括公開・予約");
    await select.nth(0).selectOption("reset");
    await select.nth(1).selectOption("clear");
    await select.nth(2).selectOption("restart");
    await page.getByLabel("再開時の残数").fill("12");
    await first.locator("summary").first().click();
    await saveTier();
    await expect(select.nth(1)).toHaveValue("clear");
    await expect(page.getByLabel("再開時の残数")).toHaveValue("12");
    await select.nth(1).selectOption("");
    rows[0].csv_value = 40;
    requests.error = 409;
    await first.locator("summary").first().click();
    await first.getByRole("button", { name: "段の設定を保存" }).click();
    const warning = page.getByRole("alert").filter({ hasText: "在庫指定の前提" });
    await expect(warning).toContainText("CARD-001");
    await expect(check).toBeDisabled();
    await select.nth(0).selectOption("reset");
    await expect(warning).toHaveCount(0);
    rows[0].candidate = false;
    await click("最新の状態を取得");
    await expect(warning).toContainText("CARD-001");
    await expect(check).toBeDisabled();
    await click("指定を取り消す");
    await select.first().selectOption("clear");
    await confirm(false);
    expect(actions[0].references).toEqual([{ external_id: "C", action: "restart", value: 12 },
      { external_id: "B", action: "clear", value: null }]);
    await expect(select.first()).toHaveValue("");
    await select.first().selectOption("clear");
    rows[1].status = "cleared";
    await click("最新の状態を取得");
    await expect(warning).toContainText("B");
    await expect(check).toBeDisabled();
    await click("指定を取り消す");
    await select.first().selectOption("restart");
    await open();
    await expect(select.first()).toHaveValue("");
    await expect(check).toBeEnabled();
    expect(actions).toHaveLength(1);
  });

  test("review switching parents never transfers a plan at " + width, async ({ page }) => {
    const { parent, click, open, check } = await reviewEditor(page, width);
    await open();
    const other = { ...parent, id: v3, title: "別の親" };
    await page.route("**/catalog/game-gachas", route => route.fulfill({
      json: { parents: [parent, other], builds: [], games: [], events: [] },
    }));
    await page.route("**/catalog/game-gachas/" + v3, route => route.fulfill({ json: other }));
    await page.getByLabel("次の一括公開・予約").first().selectOption("reset");
    await click("一覧を更新");
    await click(other.title);
    await expect(page.getByLabel("次の一括公開・予約").first()).toHaveValue("");
    await expect(check).toBeEnabled();
  });
}

const defaults = {
  audience_code: "all_users", first_time_eligible_days: 7, member_rank_mode: "none", member_rank_level: null,
  purchase_count_mode: "none", purchase_count_value: null, purchase_amount_mode: "none", purchase_amount_value: null,
};
const restricted = {
  available: false, show_lineup: false, hidden_ids: ["CARD-001"],
  conditions: { ...defaults, audience_code: "line_users" },
};

for (const width of [390, 1440]) {
  for (const path of ["manual", "409", "reset"]) {
    test("tier reload " + path + " at " + width, async ({ page }) => {
      const { open, click, first, parent, bets, saveTier, requests, edits, actions, check } = await reviewEditor(page, width);
      const published = { ...bets[0], ...restricted, version_id: v2 };
      Object.assign(parent, { current_id: v3, source_id: v3, current_tiers: [published] });
      requests.current = published;
      await open();
      const expand = () => first.locator("summary").first().click();
      await expand();
      const order = first.getByLabel("表示順", { exact: true });
      const lineup = first.getByLabel("一覧を表示する");
      await lineup.uncheck();
      await lineup.check(); // reverted before reload
      await order.fill("2");
      if (path === "reset") {
        requests.dismiss = true;
        await click("公開中の内容から作り直す");
        await expect(order).toHaveValue("2");
        expect(actions).toHaveLength(0);
        requests.dismiss = false;
        await click("公開中の内容から作り直す");
      } else {
        Object.assign(bets[0], published);
        parent.revision++;
        if (path === "409") await first.getByRole("button", { name: "段の設定を保存" }).click();
        else await click("最新の状態を取得");
      }
      await expect(page.getByText(/改訂 9$/u)).toBeVisible();
      expect(edits).toHaveLength(path === "409" ? 1 : 0);
      if (path === "409") expect(edits[0]).toMatchObject({ expected_revision: 8, sort_order: 2 });
      expect(actions).toEqual(path === "reset" ? [{ action: "reset", expected_revision: 8 }] : []);
      expect(bets[0]).toMatchObject({ ...restricted, sort_order: 1 });
      await expect(check).toBeDisabled();
      await expand();
      const inspect = async () => ({
        sort_order: Number(await order.inputValue()),
        available: await first.getByLabel("利用可能").isChecked(),
        show_lineup: await lineup.isChecked(),
        hidden_ids: (await first.locator('[name="hidden_ids"]').inputValue()).split(/\s+/u).filter(Boolean),
        audience: await first.locator('[name="audience_code"]').inputValue(),
      });
      const expected = { sort_order: 2, available: false, show_lineup: false, hidden_ids: ["CARD-001"], audience: "line_users" };
      expect.soft(await inspect()).toEqual(expected);
      await saveTier();
      expect(edits).toHaveLength(path === "409" ? 2 : 1);
      expect.soft(edits.at(-1)).toEqual({ expected_revision: 9, sort_order: 2, ...restricted });
      await expect(page.getByText(/改訂 10$/u)).toBeVisible();
      await expand();
      expect(await inspect()).toEqual(expected);
      await expect(check).toBeEnabled();
    });
  }

  test("tier conflict survives reloads and another save until discard at " + width, async ({ page }) => {
    const { open, first, second, parent, bets, saveTier, click, edits, actions, requests, check } = await reviewEditor(page, width);
    await open();
    await check.click();
    const plan = page.getByLabel("次の一括公開・予約").first();
    await plan.selectOption("reset");
    const expand = () => first.locator("summary").first().click();
    await expand();
    const order = first.getByLabel("表示順", { exact: true });
    await order.fill("2");
    Object.assign(bets[0], { sort_order: 3, show_lineup: false });
    parent.revision++;
    const warning = page.getByRole("alert").filter({ hasText: "競合" });
    for (let i = 0; i < 2; i++) {
      await click("最新の状態を取得");
      await expect(warning).toContainText("1,000");
      await expect(warning).toContainText("表示順");
      await expand();
      await expect(order).toHaveValue("2");
      await expect(first.getByLabel("一覧を表示する")).not.toBeChecked();
      const save = first.getByRole("button", { name: "段の設定を保存" });
      await expect(save).toBeDisabled();
      await save.evaluate(button => (button as HTMLButtonElement).form!.requestSubmit());
      await expect(check).toBeDisabled();
      await expect(page.getByRole("button", { name: /全段を(即時公開|予約)/u })).toHaveCount(0);
    }
    expect([edits.length, actions.length, requests.checks]).toEqual([0, 0, 1]);
    await second.locator("summary").first().click();
    await second.getByLabel("利用可能").uncheck();
    await saveTier(second);
    await expect(warning).toContainText("表示順");
    await expect(plan).toHaveValue("reset");
    await expand();
    await expect(order).toHaveValue("2");
    await click("この段の変更を破棄");
    await expect(order).toHaveValue("3");
    await expect(check).toBeEnabled();
    await order.fill("4");
    await saveTier();
    expect(edits).toHaveLength(2);
    expect(edits[1]).toMatchObject({ expected_revision: 10, sort_order: 4, show_lineup: false });
    await check.click();
    await expect(page.getByRole("button", { name: "全段を予約" })).toBeEnabled();
  });

  test("tier independent conditions, equal edits and paired conflicts at " + width, async ({ page }) => {
    const { open, first, parent, bets, saveTier, click, edits, check } = await reviewEditor(page, width);
    await open();
    const expand = async () => {
      await first.locator("summary").first().click();
      await first.locator("summary").filter({ hasText: "対象者条件" }).click();
    };
    await expand();
    await first.getByLabel("表示順", { exact: true }).fill("2");
    await first.locator('[name="member_rank_mode"]').selectOption("only");
    const level = first.locator('[name="member_rank_level"]');
    await level.fill("3");
    const conditions = { ...restricted.conditions, purchase_count_mode: "gte", purchase_count_value: 2,
      purchase_amount_mode: "eq", purchase_amount_value: 500 };
    Object.assign(bets[0], { sort_order: 2, conditions, version_id: v2 });
    parent.revision++;
    await click("最新の状態を取得");
    await expand();
    await expect(level).toHaveValue("3");
    await expect(first.locator('[name="purchase_count_value"]')).toHaveValue("2");
    await saveTier();
    expect(edits[0]).toMatchObject({ expected_revision: 9, sort_order: 2,
      conditions: { ...conditions, member_rank_mode: "only", member_rank_level: 3 } });
    await expand();
    await level.fill("4");
    Object.assign(bets[0], { conditions: { ...conditions, member_rank_mode: "at_least", member_rank_level: 3 } });
    parent.revision++;
    await click("最新の状態を取得");
    await expect(page.getByRole("alert").filter({ hasText: "この段の変更を破棄" })).toContainText("会員ランク");
    await expect(check).toBeDisabled();
    expect(edits).toHaveLength(1);
    await click("この段の変更を破棄");
    await expand();
    await expect(first.locator('[name="member_rank_mode"]')).toHaveValue("at_least");
    await expect(level).toHaveValue("3");
  });

  test("tier missing card and replaced tier cannot inherit old inputs at " + width, async ({ page }) => {
    const { open, first, parent, bets, click, edits, check } = await reviewEditor(page, width);
    await open();
    await first.locator("summary").first().click();
    await first.getByLabel(/非表示カード/u).fill("OLD-CARD");
    bets[0].version_id = v2;
    parent.revision++;
    await click("最新の状態を取得");
    await expect(page.getByRole("alert").filter({ hasText: "この段の変更を破棄" })).toContainText("非表示カードの管理ID");
    await first.locator("summary").first().click();
    await expect(first.getByLabel(/非表示カード/u)).toHaveValue("OLD-CARD");
    await expect(first.getByRole("button", { name: "段の設定を保存" })).toBeDisabled();
    await expect(check).toBeDisabled();
    bets[0].id = v3;
    parent.revision++;
    await click("最新の状態を取得");
    await expect(page.getByRole("alert").filter({ hasText: "この段の変更を破棄" })).toContainText(tier);
    await first.locator("summary").first().click();
    await expect(first.getByLabel(/非表示カード/u)).toHaveValue("");
    await expect(check).toBeDisabled();
    await click("この段の変更を破棄");
    await expect(check).toBeEnabled();
    expect(edits).toHaveLength(0);
  });

  test("tier keeps local edits when manual and automatic fetch fail at " + width, async ({ page }) => {
    const { open, first, parent, bets, click, edits, actions, check } = await reviewEditor(page, width);
    await open();
    await first.locator("summary").first().click();
    const order = first.getByLabel("表示順", { exact: true });
    await order.fill("2");
    bets[0].show_lineup = false;
    parent.revision++;
    await page.route("**/catalog/game-gachas/" + id, route => route.fulfill({ status: 503, json: {} }), { times: 2 });
    await click("最新の状態を取得");
    await expect(page.locator("#game-feedback").getByRole("alert")).toBeVisible();
    await expect(order).toHaveValue("2");
    await first.getByRole("button", { name: "段の設定を保存" }).click();
    await expect(page.locator("#game-feedback")).toContainText("再取得できません");
    await expect(order).toHaveValue("2");
    await expect(check).toBeDisabled();
    await click("最新の状態を取得");
    await expect(page.getByText(/改訂 9$/u)).toBeVisible();
    await first.locator("summary").first().click();
    await expect(order).toHaveValue("2");
    await expect(first.getByLabel("一覧を表示する")).not.toBeChecked();
    expect(edits).toHaveLength(1);
    expect(actions).toHaveLength(0);
  });
}
