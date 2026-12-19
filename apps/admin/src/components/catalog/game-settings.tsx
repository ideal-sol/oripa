"use client";

import { useState } from "react";
import type { GameDetail, GameReference, GameReferenceInput, GameReferencePlan, GameTier, GameTierConditions } from "@/lib/admin-api/generated";
import styles from "./game.module.css";

const comparison = { none: "指定なし", eq: "一致", gte: "以上", lt: "未満" };
const audience = { all_users: "全員", first_time_users: "新規会員", line_users: "LINE会員" };
const rank = { none: "指定なし", at_least: "以上", only: "のみ", at_most: "以下" };
const options = (values: Record<string, string>) => Object.entries(values).map(([id, label]) =>
  <option key={id} value={id}>{label}</option>);

export function tierSettings(tier: GameTier) {
  const conditions: GameTierConditions = tier.conditions ?? {
    audience_code: "all_users", first_time_eligible_days: 7, member_rank_mode: "none", member_rank_level: null,
    purchase_count_mode: "none", purchase_count_value: null, purchase_amount_mode: "none", purchase_amount_value: null,
  };
  return { order: String(tier.sort_order), available: tier.available, lineup: tier.show_lineup ?? true,
    hidden: tier.hidden_ids?.join("\n") ?? "", conditions };
}

export type TierDraft = ReturnType<typeof tierSettings>;

const hiddenIds = (text: string) => text.split(/\s+/u).filter(Boolean);

const sameOrder = (a: string, b: string) => a === b || (a !== "" && b !== "" && Number(a) === Number(b));
const sameHidden = (a: string, b: string) => hiddenIds(a).sort().join("\n") === hiddenIds(b).sort().join("\n");

export function tierChanged(tier: GameTier, draft: TierDraft) {
  const saved = tierSettings(tier);
  return !sameOrder(saved.order, draft.order) || saved.available !== draft.available || saved.lineup !== draft.lineup
    || !sameHidden(saved.hidden, draft.hidden)
    || (Object.keys(saved.conditions) as (keyof GameTierConditions)[]).some(k => saved.conditions[k] !== draft.conditions[k]);
}

export interface TierEdit {
  draft: TierDraft;
  conflicts: string[];
}

// A PUT replaces the settings. Start from the freshly read tier and carry only
// local differences. A later reload must not clear an unresolved conflict.
export function reconcileTier(previous: GameTier, next: GameTier, edit: TierEdit): TierEdit {
  const base = tierSettings(previous);
  const local = edit.draft;
  const latest = tierSettings(next);
  const conflicts = new Set(edit.conflicts);

  function merge<T>(label: string, before: T, input: T, saved: T, same: (a: T, b: T) => boolean = Object.is) {
    if (same(input, before) || same(input, saved)) return saved;
    if (!same(before, saved)) conflicts.add(label);
    return input;
  }

  // A mode and its operand are one setting. Never combine a local number
  // with another editor's comparison mode.
  const conditions = { ...latest.conditions };
  function group<K extends keyof GameTierConditions>(label: string, ...keys: K[]) {
    const source = merge(label, base.conditions, local.conditions, latest.conditions,
      (left, right) => keys.every(key => left[key] === right[key]));
    for (const key of keys) conditions[key] = source[key];
  }
  group("対象者", "audience_code", "first_time_eligible_days");
  group("会員ランク", "member_rank_mode", "member_rank_level");
  group("累計購入回数", "purchase_count_mode", "purchase_count_value");
  group("累計購入額", "purchase_amount_mode", "purchase_amount_value");

  const hidden = merge("非表示カードの管理ID", base.hidden, local.hidden, latest.hidden, sameHidden);
  // The tier read only lists hidden IDs. It cannot prove that a local ID
  // still belongs to the replacement prize version.
  if (previous.version_id !== next.version_id && !sameHidden(hidden, latest.hidden)) {
    conflicts.delete("非表示カードの管理ID");
    conflicts.add("非表示カードの管理ID（景品の版が変更されました）");
  }
  const draft = {
    order: merge("表示順", base.order, local.order, latest.order, sameOrder),
    available: merge("利用可否", base.available, local.available, latest.available),
    lineup: merge("一覧の表示", base.lineup, local.lineup, latest.lineup),
    hidden, conditions,
  };
  return { draft, conflicts: [...conflicts] };
}

export function tierPayload(tier: GameTier, draft: TierDraft) {
  return { sort_order: Number(draft.order), available: draft.available, show_lineup: draft.lineup,
    conditions: draft.conditions, ...(tier.version_id ? { hidden_ids: hiddenIds(draft.hidden) } : {}) };
}

export function TierSettings({ tier, draft, update }: {
  tier: GameTier; draft: TierDraft; update: (v: TierDraft) => void;
}) {
  const c = draft.conditions;
  const change = (patch: Partial<GameTierConditions>) => update({ ...draft, conditions: { ...c, ...patch } });
  const number = (value: string) => value === "" ? null : Number(value);
  return <>
    <label>表示順<input required name="order" type="number" min="0" value={draft.order}
      onChange={e => update({ ...draft, order: e.target.value })}/></label>
    <label><input type="checkbox" name="available" checked={draft.available}
      onChange={e => update({ ...draft, available: e.target.checked })}/> 利用可能</label>
    <label><input type="checkbox" name="lineup" checked={draft.lineup}
      onChange={e => update({ ...draft, lineup: e.target.checked })}/> 一覧を表示する</label>
    {tier.version_id && <label>非表示カードの管理ID（1行1件）
      <textarea name="hidden_ids" value={draft.hidden} onChange={e => update({ ...draft, hidden: e.target.value })}/></label>}
    <details className={styles.wide}><summary>対象者条件</summary>
      <div className={styles.line}>
        <label>対象者<select name="audience_code" value={c.audience_code}
          onChange={e => change({ audience_code: e.target.value as GameTierConditions["audience_code"] })}>{options(audience)}</select></label>
        <label>登録からの日数<input type="number" name="first_time_eligible_days" min={1} max={365}
          required value={c.first_time_eligible_days || ""} onChange={e => change({ first_time_eligible_days: Number(e.target.value) })}/></label>
        <label>会員ランク条件<select name="member_rank_mode" value={c.member_rank_mode}
          onChange={e => change({ member_rank_mode: e.target.value as GameTierConditions["member_rank_mode"],
            member_rank_level: e.target.value === "none" ? null : c.member_rank_level })}>{options(rank)}</select></label>
        <label>ランク<input type="number" min={1} max={7} name="member_rank_level" value={c.member_rank_level ?? ""}
          onChange={e => change({ member_rank_level: number(e.target.value) })} required disabled={c.member_rank_mode === "none"}/></label>
        <label>累計購入回数の条件<select name="purchase_count_mode" value={c.purchase_count_mode}
          onChange={e => change({ purchase_count_mode: e.target.value as GameTierConditions["purchase_count_mode"],
            purchase_count_value: e.target.value === "none" ? null : c.purchase_count_value })}>{options(comparison)}</select></label>
        <label>購入回数<input type="number" name="purchase_count_value" min={c.purchase_count_mode === "eq" ? 0 : 1} max={1000000}
          value={c.purchase_count_value ?? ""} onChange={e => change({ purchase_count_value: number(e.target.value) })}
          required disabled={c.purchase_count_mode === "none"}/></label>
        <label>累計購入額の条件<select name="purchase_amount_mode" value={c.purchase_amount_mode}
          onChange={e => change({ purchase_amount_mode: e.target.value as GameTierConditions["purchase_amount_mode"],
            purchase_amount_value: e.target.value === "none" ? null : c.purchase_amount_value })}>{options(comparison)}</select></label>
        <label>購入額（円）<input type="number" name="purchase_amount_value" min={c.purchase_amount_mode === "eq" ? 0 : 1} max={Number.MAX_SAFE_INTEGER}
          value={c.purchase_amount_value ?? ""} onChange={e => change({ purchase_amount_value: number(e.target.value) })}
          required disabled={c.purchase_amount_mode === "none"}/></label>
      </div>
    </details>
  </>;
}

export function TierResults({ tier }: { tier: GameTier }) {
  const c = tier.conditions;
  const rate = tier.actual_return;
  return <div>
    <strong>{tier.price_points.toLocaleString()}コイン　{tier.available ? "利用可" : "準備中"}</strong>
    <p>理論還元率 {tier.return_percent}%　{rate && <>実績還元率 {rate.displayPercent === null ? "集計なし" : rate.displayPercent+"%"}</>}</p>
    {rate && <p>{rate.startAt.slice(0, 10)} 〜 {rate.endExclusive.slice(0, 10)} 0時未満（日本時間）　
      {rate.count}回　消費 {rate.consumedCoin}　交換ポイント {rate.exchangePoints}</p>}
    <p>排出リスト {tier.show_lineup === false ? "非表示" : "表示"}　非表示カード {tier.hidden_ids?.length ?? 0}件</p>
    {c && <p>{audience[c.audience_code]} {c.audience_code === "first_time_users" && c.first_time_eligible_days+"日間"}　
      ランク {c.member_rank_level}{rank[c.member_rank_mode]}　購入回数 {c.purchase_count_value}{comparison[c.purchase_count_mode]}　
      購入額 {c.purchase_amount_value}{comparison[c.purchase_amount_mode]}</p>}
    <small>版 {tier.version_id}</small>
  </div>;
}

const commands: Record<string, string> = {
  initialize: "初期設定", keep: "維持", reset: "CSV値で設定し直す", clear: "管理を解除", restart: "管理を再開",
  add: "補充", set: "残数を修正",
};

export function Warning({ item }: { item: GameReference }) {
  return <p role="alert">在庫参考値の警告　{item.external_id}　残数 {item.remaining}　超過 {item.overdraw}</p>;
}

function ReferenceRow({ item, change, plan, select, editable, scheduled }: {
  item: GameReference; change: (v: Omit<GameReferenceInput, "expected_revision">) => void;
  plan?: GameReferencePlan; select: (v?: GameReferencePlan) => void; editable: boolean; scheduled?: string;
}) {
  const [action, setAction] = useState<GameReferenceInput["action"]>(item.status === "cleared" ? "restart" : "set");
  const id = item.external_id;
  const active = item.status === "active";
  return <div className={styles.stock}>
    <strong>{id}</strong>　{active ? "残数 "+item.remaining : item.status === "cleared" ? "解除済み" : "未管理"}
    {item.candidate && <>　CSV {item.csv_value ?? "空欄"}</>}
    {item.pending_action && <p className="notice">{scheduled} JST の予約　{commands[item.pending_action]} {item.pending_value}
      {item.pending_action === "reset" && "（実行時に管理中の場合のみ）"}</p>}
    {editable && item.status !== "never" && <form onSubmit={e => {
      e.preventDefault();
      const value = action === "clear" ? null : Number(new FormData(e.currentTarget).get("amount"));
      if (window.confirm(id+" の"+commands[action]+"を実行しますか？")) {
        change({ external_id: id, action, value, expected_remaining: item.remaining });
      }
    }}>
      <label>直接操作<select value={action} onChange={e => setAction(e.target.value as typeof action)}>
        {(active ? ["set", "add", "clear"] : ["restart"]).map(k => <option value={k} key={k}>{commands[k]}</option>)}
      </select></label>
      {action !== "clear" && <label>{action === "add" ? "追加する数" : "設定する残数"}
        <input key={action} name="amount" type="number" min={action === "add" ? 1 : 0} max={2147483647} required/></label>}
      <button>今すぐ反映</button>
    </form>}
    {editable && !scheduled && item.candidate && <div className={styles.line}>
      <label>次の一括公開・予約<select value={plan?.action ?? ""} onChange={e => {
        const action = e.target.value as GameReferencePlan["action"];
        select(action ? { external_id: id, action, value: null } : undefined);
      }}>
        <option value="">{item.status === "never" && item.csv_value !== null ? "初期設定 "+item.csv_value : "維持"}</option>
        {active && item.csv_value !== null && <option value="reset">{commands.reset} {item.csv_value}</option>}
        {item.status === "cleared" && <option value="restart">{commands.restart}</option>}
        <option value="clear">{commands.clear}</option>
      </select></label>
      {plan?.action === "restart" && <label>再開時の残数<input type="number" min={0} max={2147483647}
        value={plan.value ?? ""} onChange={e => select({ ...plan, value: e.target.value === "" ? null : Number(e.target.value) })}/></label>}
    </div>}
  </div>;
}

export function References({ p, scheduled, plans, update, change }: {
  p: GameDetail; scheduled?: string; plans: GameReferencePlan[]; update: (v: GameReferencePlan[]) => void;
  change: (v: Omit<GameReferenceInput, "expected_revision">) => void;
}) {
  const [search, setSearch] = useState("");
  const rows = p.references ?? [];
  if (!rows.length) return null;
  return <section><h2>在庫参考値</h2><p>全段で同じ管理IDの残数を共有します。0以下でも販売は続きます。</p>
    {rows.filter(r => r.remaining !== null && r.remaining <= 0).map(r => <Warning key={r.external_id} item={r}/>)}
    <label>管理IDを検索<input type="search" value={search} onChange={e => setSearch(e.target.value)}/></label>
    <div className={styles.scroll}>{rows.filter(r => r.external_id.includes(search)).map(r =>
      <ReferenceRow key={r.external_id} item={r} change={change} editable={p.state !== "ended"}
        scheduled={scheduled} plan={plans.find(v => v.external_id === r.external_id)} select={value => {
          const rest = plans.filter(v => v.external_id !== r.external_id);
          update(value ? [...rest, value] : rest);
        }}/>)}</div>
  </section>;
}
