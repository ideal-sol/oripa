"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { useAdminAuth } from "@/components/auth/admin-auth-provider";
import { AdminPageHeader } from "@/components/shell/admin-page-header";
import { AdminApiClient, AdminApiError } from "@/lib/admin-api/client";
import type {
  AdminCatalogCategory, AdminCatalogCollection, AdminCatalogRank, AdminCatalogTag, GameAction, GameCreate,
  GameReferencePlan, GameDetail, GameEvent, GameList, GameLifecycle, GameResult, GameSummary, GameTier,
} from "@/lib/admin-api/generated";
import { uploadGachaThumbnail } from "./catalog-gacha-forms";
import { GameCompatibility, GameRetirement } from "./game-lifecycle";
import { GameImport, GamePrizes } from "./game-prizes";
import { References, TierResults, TierSettings, Warning, reconcileTier, tierChanged, tierPayload, tierSettings, type TierDraft, type TierEdit } from "./game-settings";
import styles from "./game.module.css";

const client = new AdminApiClient();
const labels = { draft: "下書き", scheduled: "初回公開の予約", live: "公開中", paused: "一時停止", ended: "終了" };
const actions = { reset: "公開中の内容から作り直す", publish: "全段を即時公開", schedule: "全段を予約",
  switch: "ゲーム版だけを切替", cancel: "予約を取り消す", pause: "全段を一時停止", resume: "全段を再開", end: "終了" };
const eventLabels: Record<string, string> = { ...actions, Register: "ゲーム登録", Build: "版登録", Enable: "版の使用設定",
  Confirm: "互換確認", Recovery: "復旧版指定", Retire: "版の削除管理", Probe: "検証設定", ProbeStale: "固定景品の再設定が必要",
  Create: "作成", Edit: "編集", Import: "CSV保存", AddTier: "段の追加", RemoveTier: "段の除外",
  EditTier: "段の変更", Reference: "在庫参考値の直接変更", reference_apply: "在庫参考値の公開時処理", completed: "予約実行", expired: "予約失効" };
const text = (form: FormData, key: string) => String(form.get(key) ?? "").trim();
const tokyo = (date: string) => new Date(new Date(date).valueOf() + 32400000).toISOString().slice(0, 19);
const iso = (time: string) => new Date(time + "+09:00").toISOString();
const value = (e: FormEvent<HTMLFormElement>) => {
  e.preventDefault();
  return new FormData(e.currentTarget);
};
function status(row: GameSummary) {
  return labels[row.state] + (row.next_id && row.current_id ? "・次回予約あり" : "") + (row.processing ? "（処理中）" : "");
}
interface Data {
  list: GameList;
  ranks: AdminCatalogRank[];
  categories: AdminCatalogCategory[];
  tags: AdminCatalogTag[];
}
type Run = (job: () => Promise<unknown>) => void;
type Save = (job: () => Promise<GameResult>, select?: boolean) => void;

async function allPages<T extends { id: string }>(fetchPage: (cursor?: string) => Promise<AdminCatalogCollection<T>>) {
  const seen = new Set<string>();
  const items = new Map<string, T>();
  let cursor: string | undefined;
  for (;;) {
    const page = await fetchPage(cursor);
    for (const item of page.items) items.set(item.id, item);
    if (page.next_cursor === null) return Array.from(items.values());
    if (!page.next_cursor || seen.has(page.next_cursor)) throw new Error("Invalid master cursor");
    seen.add(page.next_cursor);
    cursor = page.next_cursor;
  }
}

async function load() {
  const [list, ranks, categories, tags] = await Promise.all([
    client.game("gameList", {}, undefined),
    allPages(cursor => client.listCatalogRanks({ limit: 100, status: "active", cursor })),
    allPages(cursor => client.listCatalogCategories({ limit: 100, visibility: "visible", cursor })),
    allPages(cursor => client.listCatalogTags({ limit: 100, visibility: "visible", cursor })),
  ]);
  return { list, ranks, categories, tags };
}

interface Pending {
  tiers: Record<string, TierEdit>;
  plans: { plan: GameReferencePlan; status: string; csv: number | null; stale: boolean }[];
}

const empty: Pending = { tiers: {}, plans: [] };

function unsaved(p: GameDetail, edits: Pending) {
  return Object.keys(edits.tiers).filter(id => {
    const tier = p.tiers.find(t => t.id === id);
    const edit = edits.tiers[id];
    return !tier || edit.conflicts.length > 0 || tierChanged(tier, edit.draft);
  });
}

// Parent reloads remount the editor. Carry only deliberate, local changes across
// the reload and never silently reinterpret a stock instruction as "keep".
function reconcile(previous: GameDetail, next: GameDetail, edits: Pending): Pending {
  if (previous.id !== next.id) return empty;
  const tiers: Pending["tiers"] = {};
  for (const id of unsaved(previous, edits)) {
    const before = previous.tiers.find(t => t.id === id);
    const after = next.tiers.find(t => t.id === id);
    const edit = edits.tiers[id];
    tiers[id] = before && after ? reconcileTier(before, after, edit)
      : { ...edit, conflicts: ["候補から外れた段"] };
  }
  const plans = edits.plans.map(selection => {
    const row = next.references?.find(r => r.external_id === selection.plan.external_id);
    const stale = selection.stale || next.current_id !== previous.current_id || !!next.next_id
      || !row?.candidate || row.status !== selection.status || row.csv_value !== selection.csv;
    return { ...selection, stale };
  });
  return { tiers, plans };
}

export function GameWorkspace() {
  const { expireSession } = useAdminAuth();
  const [lifecycle, setLifecycle] = useState<GameLifecycle>();
  const [refresh, setRefresh] = useState(0);
  const refreshRegistry = async () => {
    setRefresh(value => value + 1);
    const [data, state] = await Promise.all([load(), client.game("gameLifecycle", {}, undefined)]);
    setData(data);
    setLifecycle(state);
  };
  const [data, setData] = useState<Data>();
  const [parent, setParent] = useState<GameDetail>();
  const [mode, modeSet] = useState<"list" | "create" | "edit" | "registry">("list");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [csv, setCsv] = useState<string | null>(null);
  const [editVersion, setEditVersion] = useState(0);
  const [pending, setPending] = useState<Pending>(empty);
  const leave = () => {
    if (mode === "edit" && parent && (pending.plans.length || unsaved(parent, pending).length)
        && !window.confirm("未保存の段設定と在庫の一括指定を破棄して移動しますか？")) return false;
    setPending(empty);
    return true;
  };
  const open = async (parent_id: string) => {
    const next = await client.game("gameDetail", { parent_id }, undefined);
    setPending(edits => parent ? reconcile(parent, next, edits) : empty);
    setEditVersion(value => value + 1);
    setParent(next);
    modeSet("edit");
  };
  useEffect(() => {
    let current = true;
    load().then(d => { if (current) setData(d); }).catch(e => {
      if (current && e instanceof AdminApiError && e.isSessionExpired) expireSession();
      if (current) setError("一覧を取得できません。権限と接続を確認してください。");
    });
    return () => { current = false; };
  }, [expireSession]);

  useEffect(() => {
    if (error || message) document.getElementById("game-feedback")?.scrollIntoView({ block: "nearest" });
  }, [error, message]);
  const run: Run = async job => {
    if (busy) return;
    setBusy(true);
    setMessage("");
    setError("");
    setCsv(null);
    try {
      await job();
    } catch (e) {
      if (e instanceof AdminApiError) {
        if (e.isSessionExpired) expireSession();
        setCsv(e.errorCsv);
        if (e.status === 409) {
          setError("更新できません。最新の公開状態・予約・版の使用状況を確認してください。");
          if (mode === "registry") await refreshRegistry().catch(() => {
            setLifecycle(undefined);
            setError("版の状態を再取得できません。");
          });
          if (parent && mode === "edit") await open(parent.id).catch(() => setError("再取得できません。画面を更新してください。"));
        } else setError(e.status === 422 ? "入力形式、重複、画像、公開期間を確認してください。" : e.message);
      } else setError("処理できませんでした。入力と接続を確認してください。");
    } finally {
      setBusy(false);
    }
  };
  const save: Save = (job, select = false) => run(async () => {
    const result = await job();
    try {
      if (mode === "registry") await refreshRegistry();
      else setData(await load());
    } catch (e) {
      if (mode !== "edit") {
        setData(undefined);
        modeSet("list");
      }
      if (e instanceof AdminApiError && e.isSessionExpired) expireSession();
      setError(mode === "edit" ? "保存後の一覧を取得できません。最新の状態を取得してください。" : "保存後の一覧を取得できません。一覧を更新してください。");
      return;
    }
    if (select || mode === "edit") await open(result.data.id);
    setMessage(result.data.warnings.join(" / ") || "保存しました。");
  });
  return <div className={"workspace " + styles.game}>
    <AdminPageHeader eyebrow="ガチャ管理" title="ゲームガチャ" description="段ごとの景品を準備し、全段をまとめて公開します。配信版の互換確認・復旧版の指定は「ゲームと版」で行います。" />
    <nav className="catalog-toolbar" aria-label="ゲームガチャ操作">
      <button disabled={busy || (!data && !error)} onClick={() => run(async () => {
        if (!leave()) return;
        setData(undefined);
        modeSet("list");
        setData(await load());
      })}>一覧を更新</button>
      <button disabled={busy || !data} onClick={() => { if (!leave()) return; modeSet("create"); setError(""); setMessage(""); }}>新規作成</button>
      <button disabled={busy || !data} onClick={() => run(async () => { if (!leave()) return; modeSet("registry"); setLifecycle(undefined); await refreshRegistry(); })}>ゲームと版</button>
    </nav>
    <div id="game-feedback">{error && <p className="notice notice-error" role="alert">{error} {csv && <a download="errors.csv" href={"data:text/csv;base64,"+csv}>エラーCSV</a>}</p>}
    <div role="status">{busy ? "処理中…" : message || (!data && !error ? "読み込み中…" : "")}</div></div>
    {data && <fieldset disabled={busy} className={styles.body}>
      {mode === "list" && <section><h2>ゲームガチャ一覧</h2>
        {!data.list.parents.length && <p>登録されたゲームガチャはありません。</p>}
        {data.list.parents.map(p => <div key={p.id} className={styles.line}>
          <button onClick={() => run(() => open(p.id))}>{p.title}</button>
          {p.stock_warnings?.map(item => <Warning key={item.external_id} item={item}/>)}
          <span>{status(p)}</span><span>{p.scheduled_at && tokyo(p.scheduled_at).replace("T", " ") + " JST"}</span>
        </div>)}
      </section>}
      {mode === "registry" && <Registry refresh={refresh} list={data.list} save={save} lifecycle={lifecycle}/>}
      {mode === "create" && <Settings data={data} save={save}/>}
      {mode === "edit" && parent && <Editor key={parent.id + parent.revision + ":" + editVersion} p={parent} pending={pending} update={setPending} data={data} run={run} save={save} reload={() => open(parent.id)}/>}
    </fieldset>}
  </div>;
}

function Events({ events }: { events: GameEvent[] }) {
  return <details><summary>操作の記録（{events.length}件）</summary>
    {events.map((e, i) => <p key={i}>{tokyo(e.created_at).replace("T", " ")} JST　{eventLabels[e.action] ?? e.action}　{e.actor ?? "自動実行"}　{e.detail}</p>)}
  </details>;
}

function Registry({ list, save, lifecycle, refresh }: { refresh: number; list: GameList; save: Save; lifecycle?: GameLifecycle }) {
  return <>
    <section><h2>ゲームを登録</h2><p>登録後のキー・版名は変更できません。配信ファイルの配置を別途確認してください。</p>
      <form onSubmit={e => {
        const f = value(e);
        save(() => client.game("gameRegister", {}, { key: text(f, "key"), name: text(f, "name") }));
      }}>
        <label>ゲームキー<input name="key" required pattern="[a-z0-9\-]{1,32}" placeholder="mine" /></label>
        <label>表示名<input name="name" required maxLength={191}/></label>
        <button>ゲームを登録</button>
      </form>
    </section>
    <section><h2>版を登録</h2><form onSubmit={e => {
      const f = value(e);
      save(() => client.game("gameBuild", {}, { game_id: text(f,"game"), version: text(f,"version"),
        interface_versions: text(f,"interfaces").split(",").map(Number), memo: text(f,"memo") || null }));
    }}>
      <label>ゲーム<select name="game" required>{list.games.map(g => <option key={g.id} value={g.id}>{g.name}（{g.key}）</option>)}</select></label>
      <label>版名<input name="version" required maxLength={32}/></label>
      <label>通信仕様の版（カンマ区切り）<input name="interfaces" required pattern="[1-9][0-9]*(,[1-9][0-9]*)*" defaultValue="1"/></label>
      <label>メモ<input name="memo" maxLength={2000}/></label>
      <button>版を登録</button>
    </form></section>
    <section><h2>登録済みの版</h2>
      {list.builds.map(b => {
        const usage = lifecycle?.builds?.find(u => u.build_id === b.id);
        return <div key={b.id} className={styles.line}>
        <strong>{b.path}</strong> 通信仕様 {b.interface_versions.join(", ")}　{b.enabled ? "使用可" : "停止中"}
        <button disabled={!lifecycle || !!(usage && ["pending", "deleted"].includes(usage.status))} onClick={() => save(() => client.game("gameEnable", { build_id: b.id },
          { expected_revision: b.revision, enabled: !b.enabled }))}>{b.enabled ? "使用停止" : "使用可能にする"}</button>
        <small>{tokyo(b.created_at)} JST　{b.registered_by}　{b.memo}</small>
        {usage && <GameRetirement build={b} usage={usage} save={save} list={list} client={client}/>}
      </div>; })}
    </section>
    {lifecycle?.parents && <GameCompatibility refresh={refresh} list={list} state={lifecycle} client={client} save={save}/>}
    <Events events={list.events}/>
  </>;
}

function Builds({ list, id, onChange, required }: {
  list: GameList; id?: string; onChange?: (id: string) => void; required?: boolean;
}) {
  return <label>ゲーム版<select name="build" required={required} value={id} onChange={e => onChange?.(e.target.value)}>
    <option value="">未指定</option>
    {id && !list.builds.some(b => b.id === id) && <option value={id} disabled>未取得（{id}）</option>}
    {list.builds.filter(b => b.enabled || b.id === id).map(b => <option key={b.id} value={b.id} disabled={!b.enabled}>{b.path}{!b.enabled && "（停止中）"}</option>)}
  </select></label>;
}

function Settings({ data, p, save }: { data: Data; p?: GameDetail; save: Save }) {
  const [build, setBuild] = useState(p?.build_id ?? "");
  const selectedBuild = data.list.builds.find(b => b.id === build);
  const unavailable = !!build && !selectedBuild?.enabled;
  const [category, setCategory] = useState(p?.category_id ?? "");
  const [tags, setTags] = useState(p?.tag_ids ?? []);
  const [ranks, setRanks] = useState(() => Array.from({ length: 6 }, (_, i) =>
    p ? p.rank_ids[i] ?? "" : data.ranks.find(r => r.rank_name === (i + 1) + "等")?.id ?? ""));
  const missingCategory = !!category && !data.categories.some(c => c.id === category);
  const missingTags = tags.filter(id => !data.tags.some(t => t.id === id));
  const missingRank = (id: string) => !!id && !data.ranks.some(r => r.id === id);
  const incomplete = missingCategory || missingTags.length > 0 || ranks.some(missingRank);
  return <section><h2>{p ? "基本情報と候補の設定" : "新規作成"}</h2>
    <p>表示情報・公開期間・回数上限は保存時に更新されます。ゲーム版と等級の対応は一括公開で反映します。</p>
    {incomplete && <p role="alert">選択済みの項目を取得できません。一覧を更新して再取得するか、該当の選択を変更してください。</p>}
    {unavailable && <p role="alert">
      {selectedBuild ? `ゲーム版「${selectedBuild.path}」は停止中です。「ゲームと版」で使用可能にしてから`
        : `選択中のゲーム版（${build}）は未取得です。`}「一覧を更新」を押してください。
      別の使用可能な版を選ぶか、「未指定」を選んで解除すると保存できます。
    </p>}
    <form onSubmit={e => {
      const f = value(e);
      if (incomplete || unavailable) return;
      save(async () => {
        const file = f.get("image") as File;
        const asset = file.size ? (await uploadGachaThumbnail(client, file, crypto.randomUUID())).data.id : p!.presentation_asset_id;
        const body: GameCreate = { title: text(f,"title"), description: text(f,"description") || null, notices: text(f,"notices") || null,
          how_to_play: text(f,"how") || null, important_notes: text(f,"important") || null, sort_order: Number(text(f,"position")),
          daily_limit: Number(text(f,"limit")), publish_start_at: iso(text(f,"start")), publish_end_at: text(f,"end") ? iso(text(f,"end")) : null,
          presentation_asset_id: asset, category_id: category || null, tag_ids: tags,
          build_id: build || null, rank_ids: ranks };
        return p ? client.game("gameEdit", { parent_id: p.id }, { ...body, expected_revision: p.revision }) : client.game("gameCreate", {}, body);
      }, true);
    }}>
      <label>タイトル<input name="title" required defaultValue={p?.title} maxLength={191}/></label>
      <label>サムネイル{p && "（変更時のみ）"}<input type="file" name="image" accept="image/png,image/jpeg,image/webp,image/gif" required={!p}/></label>
      <label>一覧の並び順<input type="number" name="position" min={0} max={2147483647} required defaultValue={p?.sort_order ?? 0}/></label>
      <label>遊び方<textarea name="how" defaultValue={p?.how_to_play ?? ""} maxLength={10000}/></label>
      <label>重要事項<textarea name="important" defaultValue={p?.important_notes ?? ""} maxLength={10000}/></label>
      <label>説明<textarea name="description" defaultValue={p?.description ?? ""} maxLength={10000}/></label>
      <label>注意事項<textarea name="notices" defaultValue={p?.notices ?? ""} maxLength={10000}/></label>
      <label>開始日時（日本時間）<input type="datetime-local" step="1" required name="start" defaultValue={tokyo(p?.publish_start_at ?? new Date().toISOString())}/></label>
      <label>終了日時（日本時間）<input type="datetime-local" step="1" name="end" defaultValue={p?.publish_end_at ? tokyo(p.publish_end_at) : ""}/></label>
      <label>1日の回数上限（0は無制限）<input type="number" required min="0" max="2147483647" name="limit" defaultValue={p?.daily_limit ?? 0}/></label>
      <label>カテゴリ<select name="category" value={category} onChange={e => setCategory(e.target.value)}><option value="">なし</option>
        {missingCategory && <option value={category}>取得できないカテゴリ</option>}
        {data.categories.map(c => <option value={c.id} key={c.id}>{c.name}</option>)}</select></label>
      <label>タグ（複数選択可）<select multiple name="tag" value={tags}
        onChange={e => setTags(Array.from(e.target.selectedOptions, option => option.value))}>
        {missingTags.map(id => <option key={id} value={id}>取得できないタグ（{id}）</option>)}
        {data.tags.map(t => <option key={t.id} value={t.id}>{t.name}</option>)}</select></label>
      <Builds list={data.list} id={build} onChange={setBuild}/>
      {[1,2,3,4,5,6].map((n,i) => <label key={n}>{n}等<select required name="rank" value={ranks[i]}
        onChange={e => setRanks(ranks.map((id, index) => index === i ? e.target.value : id))}>
        <option value="">選択してください</option>
        {missingRank(ranks[i]) && <option value={ranks[i]}>取得できないランク</option>}{data.ranks.map(r => <option value={r.id} key={r.id}>{r.rank_name}</option>)}</select></label>)}
      <button className="primary-button" disabled={incomplete || unavailable}>{p ? "設定を保存" : "下書きを登録"}</button>
    </form>
  </section>;
}

function Changes({ p, builds }: { p: GameDetail; builds: GameList["builds"] }) {
  const source = p.releases.find(r => r.id === p.source_id);
  const current = p.releases.find(r => r.id === p.current_id);
  if (!current || p.source_id === p.current_id) return null;
  const name = (id?: string) => builds.find(b => b.id === id)?.path ?? (id ? "未取得" : "なし");
  const tiers = [...new Set([...(source?.tiers ?? []), ...current.tiers, ...p.tiers].map(t => t.id))];
  const describe = (rows: GameTier[], id: string) => {
    const t = rows.find(t => t.id === id);
    return t ? t.price_points + "コイン・順序 " + t.sort_order + (t.available ? "・利用可" : "・準備中") + (t.show_lineup === false ? "・排出リスト非表示" : "・排出リスト表示") + "・" + (t.version_id ?? "景品未登録") : "なし";
  };
  return <div className={styles.scroll}>
    <h3>候補の作成後に公開内容が変わりました</h3>
    <table><thead><tr><th>作成元</th><th>現在の公開内容</th><th>編集中の候補</th></tr></thead>
      <tbody><tr><td>{name(source?.build_id)}</td><td>{name(current.build_id)}</td><td>{name(p.build_id ?? undefined)}</td></tr>
        {tiers.map(id => {
          const values = [source?.tiers ?? [], current.tiers, p.tiers].map(rows => describe(rows, id));
          return new Set(values).size > 1 && <tr key={id}>{values.map((v,i) => <td key={i}>{v}</td>)}</tr>;
        })}
      </tbody>
    </table>
    <p>作り直すと未公開の段・版の変更が失われます。必要な変更を控えてから操作してください。</p>
  </div>;
}

function Editor({ p, data, run, save, reload, pending, update }: {
  p: GameDetail; data: Data; run: Run; save: Save; reload: () => Promise<void>;
  pending: Pending; update: (value: Pending) => void;
}) {
  const dirty = unsaved(p, pending);
  const stale = pending.plans.filter(v => v.stale);
  const plans = pending.plans.filter(v => !v.stale).map(v => v.plan);
  const invalid = plans.some(v => v.action === "restart" && (v.value === null || !Number.isInteger(v.value) || v.value < 0 || v.value > 2147483647));
  const blocked = invalid || dirty.length > 0 || stale.length > 0;
  const [checked, setChecked] = useState<GameDetail>();
  const generation = useRef(0);
  const invalidate = () => {
    generation.current++;
    setChecked(undefined);
  };
  const editTier = (key: string, draft?: TierDraft) => {
    invalidate();
    const tiers = { ...pending.tiers };
    if (draft) tiers[key] = { draft, conflicts: tiers[key]?.conflicts ?? [] };
    else delete tiers[key];
    update({ ...pending, tiers });
  };
  const [selected, select] = useState<GameTier>();
  const id = { parent_id: p.id };
  const rev = { expected_revision: p.revision };
  const build = (id: string | null) => data.list.builds.find(b => b.id === id)?.path ?? (id ? "未取得" : "未指定");
  const act = (action: GameAction["action"], args: Partial<GameAction> = {}) => {
    const release = action === "publish" || action === "schedule";
    if (release && (blocked || locked || !checked || checked.issues.length || checked.revision !== p.revision)) return;
    if (window.confirm(actions[action] + "を実行しますか？" + (action === "end" ? " 終了後は再開できません。" : ""))) {
      invalidate();
      const references = plans.length && release ? { references: plans } : {};
      save(async () => {
        const result = await client.game("gameAct", id, { ...rev, action, ...args, ...references });
        if (release) update(empty);
        return result;
      });
    }
  };
  const locked = !!p.next_id;
  const ended = p.state === "ended";
  return <>
    <section><div className={styles.line}><h2>{p.title}</h2><strong>{status(p)}</strong><button onClick={() => run(reload)}>最新の状態を取得</button></div>
      <p>現在の版　{build(p.releases.find(r => r.id === p.current_id)?.build_id ?? null)}　上限 {p.daily_limit || "なし"}　改訂 {p.revision}</p>
      {locked && <p className="notice">予約日時　{tokyo(p.scheduled_at!)} JST　候補は編集できます。即時公開・段の利用可否の反映・版の切替には先に予約を取り消してください。</p>}
      {!ended && <div className={styles.line}>
        {locked && <button disabled={p.processing} onClick={() => act("cancel")}>{p.processing ? "予約処理中" : actions.cancel}</button>}
        {p.current_id && <button onClick={() => act(p.state === "paused" ? "resume" : "pause")}>{p.state === "paused" ? actions.resume : actions.pause}</button>}
        <button onClick={() => act("end")}>終了</button>
      </div>}
    </section>
    {!!p.current_tiers?.length && <section><h2>公開中の段と還元率</h2>
      {p.current_tiers.map(t => <TierResults key={t.id} tier={t}/>)}</section>}
    <References p={p} plans={plans} scheduled={p.scheduled_at ? tokyo(p.scheduled_at).replace("T"," ") : undefined}
      update={values => {
        invalidate();
        const selected = values.map(plan => {
          const row = p.references!.find(r => r.external_id === plan.external_id)!;
          return { plan, status: row.status, csv: row.csv_value, stale: false };
        });
        update({ ...pending, plans: [...stale.filter(v => !values.some(plan => plan.external_id === v.plan.external_id)), ...selected] });
      }}
      change={v => save(() => client.game("gameReference", id, { ...rev, ...v }))}/>
    {!ended && <>
      <details onChangeCapture={invalidate}><summary>基本情報と候補の設定</summary><Settings data={data} p={p} save={save}/></details>
      <section onChangeCapture={invalidate}><div className={styles.line}><h2>公開候補・{p.tiers.length}段</h2>{build(p.build_id)}
        {p.current_id && <button onClick={() => act("reset")}>{actions.reset}</button>}</div>
        <Changes p={p} builds={data.list.builds}/>
        {p.issues.map((v,i) => <p key={i} className="notice notice-error">{v}</p>)}
        <form onSubmit={e => {
          const f = value(e);
          save(() => client.game("gameAddTier", id, { ...rev, price_points: Number(text(f,"price")), sort_order: p.tiers.length + 1, available: true }));
        }}><label>消費コイン<input type="number" min="1" max="2147483647" name="price" required/></label><button>段を追加</button></form>
        {p.tiers.map(t => {
          const ids = { ...id, tier_id: t.id };
          const edit = pending.tiers[t.id];
          const draft = edit?.draft ?? tierSettings(t);
          const conflicted = !!edit?.conflicts.length;
          return <details key={t.id}>
            <summary>{t.price_points.toLocaleString()}コイン　{t.available ? "利用可" : "準備中"}　{t.count}件　理論還元率 {t.return_percent ? t.return_percent+"%" : "未設定"}</summary>
            <form onSubmit={e => {
              e.preventDefault();
              if (conflicted) return;
              invalidate();
              save(async () => {
                const result = await client.game("gameEditTier", ids, { ...rev, ...tierPayload(t, draft) });
                editTier(t.id);
                return result;
              });
            }}>
              <TierSettings tier={t} draft={draft} update={changes => editTier(t.id, changes)}/>
              <button disabled={conflicted}>段の設定を保存</button>
            </form>
            <div className={styles.line}>
              {t.version_id && <button onClick={() => select(t)}>景品・表示訂正</button>}
              <button onClick={() => { if (confirm("この段を公開候補から外しますか？")) save(() => client.game("gameRemoveTier", ids, rev)); }}>候補から外す</button>
            </div>
            <GameImport client={client} ids={ids} revision={p.revision} run={run} save={save}/>
          </details>;
        })}
      </section>
      <section><h2>一括操作</h2>
        <p>段の追加・除外・利用可否と景品は公開時に一括で切り替わります。確定前に全段を確認してください。</p>
        {dirty.map(key => {
          const t = p.tiers.find(item => item.id === key);
          const conflicts = pending.tiers[key].conflicts;
          return <div key={key} role="alert" className="notice notice-error">
            {!t ? "候補から外れた段に未保存の設定があります。 "+key
              : conflicts.length ? <>{t.price_points.toLocaleString()}コインの段で変更が競合しています（{conflicts.join("、")}）。
                この段の変更を破棄して最新の設定を確認し、必要な項目を入力し直してください。</>
              : t.price_points.toLocaleString()+"コインの段に未保存の設定があります。段の設定を保存してください。"}
            <button onClick={() => editTier(key)}>この段の変更を破棄</button>
          </div>;
        })}
        {stale.map(({ plan }) => <div key={plan.external_id} role="alert" className="notice notice-error">
          {plan.external_id} の在庫指定の前提が変わりました。選び直すか指定を取り消してください。
          <button onClick={() => {
            invalidate();
            update({ ...pending, plans: pending.plans.filter(v => v.plan !== plan) });
          }}>指定を取り消す</button>
        </div>)}
        {plans.map(v => <p key={v.external_id}>{v.external_id}　
          {v.action === "restart" ? "再開 "+(v.value ?? "（未入力）") : v.action === "clear" ? "管理を解除"
            : "管理中の場合のみCSV値で設定し直す "+p.references?.find(r => r.external_id === v.external_id)?.csv_value}</p>)}
        {invalid && <p role="alert">再開時の残数を0から2147483647の整数で入力してください。</p>}
        <button disabled={blocked} onClick={() => run(async () => {
          if (blocked) return;
          invalidate();
          const request = generation.current;
          const result = await client.game("gamePreflight", id, rev);
          if (generation.current === request && result.id === p.id && result.revision === p.revision) setChecked(result);
        })}>公開前の確認</button>
        {!blocked && checked && <><p role="status">{checked.issues.join(" / ") || "全段の確認が完了しました。"}</p>
          <form onSubmit={e => {
            const at = text(value(e),"at");
            if (locked || checked.issues.length) return;
            act("schedule", { scheduled_at: iso(at) });
          }}>
            <button type="button" disabled={locked || !!checked.issues.length} onClick={() => act("publish")}>{actions.publish}</button>
            <label>予約日時（日本時間）<input type="datetime-local" name="at" required/></label>
            <button disabled={locked || !!checked.issues.length}>{actions.schedule}</button>
          </form></>}
        {p.current_id && <><h3>現在の全段を維持して版を切替・切り戻し</h3>
          <form onSubmit={e => {
            const f = value(e);
            const at = text(f,"at");
            act("switch", { build_id: text(f,"build"), ...(at ? { scheduled_at: iso(at) } : {}) });
          }}><Builds list={data.list} required/>
            <label>版の予約日時（空欄で即時・日本時間）<input type="datetime-local" name="at"/></label>
            <button disabled={locked}>{actions.switch}</button>
          </form></>}
      </section>
    </>}
    <section><h2>公開改訂</h2>
      {p.releases.map(r => <details key={r.id}><summary>
        {r.id === p.current_id ? "現在" : r.id === p.next_id ? "予約先" : "履歴"}　{r.id === p.source_id && "候補の作成元　"}{build(r.build_id)}　{r.tiers.length}段
      </summary>
        <small>{r.id}</small>
        {r.tiers.map(t => <div className={styles.line} key={t.id}>
          <TierResults tier={t}/>
          <button onClick={() => select(t)}>景品・表示訂正</button>
        </div>)}
      </details>)}
    </section>
    {selected && <GamePrizes key={selected.version_id} parent={p.id} tier={selected} client={client} run={run} close={() => select(undefined)}/>}
    <Events events={p.events}/>
  </>;
}
