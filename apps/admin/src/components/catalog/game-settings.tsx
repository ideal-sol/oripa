"use client";

import { useState } from "react";
import type { GameDetail, GameReference, GameReferenceInput, GameReferencePlan, GameTier, GameTierConditions } from "@/lib/admin-api/generated";
import styles from "./game.module.css";

const comparison = { none: "指定なし", eq: "一致", gte: "以上", lt: "未満" };
const audience = { all_users: "全員", first_time_users: "新規会員", line_users: "LINE会員" };
const rank = { none: "指定なし", at_least: "以上", only: "のみ", at_most: "以下" };
const options = (values: Record<string, string>) => Object.entries(values).map(([id, label]) =>
  <option key={id} value={id}>{label}</option>);

export function tierSettings(form: FormData, tier: GameTier) {
  const field = <K extends keyof GameTierConditions>(key: K) => form.get(key) as GameTierConditions[K];
  const number = (key: keyof GameTierConditions) => form.get(key) ? Number(form.get(key)) : null;
  const conditions: GameTierConditions = {
    audience_code: field("audience_code"), first_time_eligible_days: Number(form.get("first_time_eligible_days")),
    member_rank_mode: field("member_rank_mode"), member_rank_level: number("member_rank_level"),
    purchase_count_mode: field("purchase_count_mode"), purchase_count_value: number("purchase_count_value"),
    purchase_amount_mode: field("purchase_amount_mode"), purchase_amount_value: number("purchase_amount_value"),
  };
  return { conditions, show_lineup: form.has("lineup"), ...(tier.version_id
    ? { hidden_ids: String(form.get("hidden_ids") ?? "").split(/\s+/u).filter(Boolean) } : {}) };
}

export function TierSettings({ tier }: { tier: GameTier }) {
  const c = tier.conditions;
  const [mode, setMode] = useState(c?.member_rank_mode ?? "none");
  const [count, setCount] = useState(c?.purchase_count_mode ?? "none");
  const [amount, setAmount] = useState(c?.purchase_amount_mode ?? "none");
  return <>
    <label><input type="checkbox" name="lineup" defaultChecked={tier.show_lineup ?? true}/> 一覧を表示する</label>
    {tier.version_id && <label>非表示カードの管理ID（1行1件）
      <textarea name="hidden_ids" defaultValue={tier.hidden_ids?.join("\n") ?? ""}/></label>}
    <details className={styles.wide}><summary>対象者条件</summary>
      <div className={styles.line}>
        <label>対象者<select name="audience_code" defaultValue={c?.audience_code ?? "all_users"}>{options(audience)}</select></label>
        <label>登録からの日数<input type="number" name="first_time_eligible_days" min={1} max={365}
          required defaultValue={c?.first_time_eligible_days ?? 7}/></label>
        <label>会員ランク条件<select name="member_rank_mode" value={mode}
          onChange={e => setMode(e.target.value as typeof mode)}>{options(rank)}</select></label>
        <label>ランク<input type="number" min={1} max={7} name="member_rank_level" defaultValue={c?.member_rank_level ?? ""}
          required disabled={mode === "none"}/></label>
        <label>累計購入回数の条件<select name="purchase_count_mode" value={count}
          onChange={e => setCount(e.target.value as typeof count)}>{options(comparison)}</select></label>
        <label>購入回数<input type="number" name="purchase_count_value" min={count === "eq" ? 0 : 1} max={1000000}
          defaultValue={c?.purchase_count_value ?? ""} required disabled={count === "none"}/></label>
        <label>累計購入額の条件<select name="purchase_amount_mode" value={amount}
          onChange={e => setAmount(e.target.value as typeof amount)}>{options(comparison)}</select></label>
        <label>購入額（円）<input type="number" name="purchase_amount_value" min={amount === "eq" ? 0 : 1} max={Number.MAX_SAFE_INTEGER}
          defaultValue={c?.purchase_amount_value ?? ""} required disabled={amount === "none"}/></label>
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
