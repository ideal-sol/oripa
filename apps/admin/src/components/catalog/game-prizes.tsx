"use client";

import { useEffect, useRef, useState } from "react";
import type { AdminApiClient } from "@/lib/admin-api/client";
import type { GameTier, GamePlan, GamePrizes as Collection, GameResult, AdminPrizeDisplayCsv, AdminPrizeDisplayPlan } from "@/lib/admin-api/generated";
import styles from "./game.module.css";

type Run = (job: () => Promise<unknown>) => void;
type Plan<T> = { file: AdminPrizeDisplayCsv; plan: T };

async function csv(file: File) {
  if (!file.size || file.size > 1048576) throw new Error("CSV size");
  const bytes = new Uint8Array(await file.arrayBuffer());
  let content = "";
  for (let i = 0; i < bytes.length; i += 8192) content += String.fromCharCode(...bytes.subarray(i, i + 8192));
  return { file_name: file.name, content_base64: btoa(content) };
}

export function GameImport({ ids, revision, client, run, save }: {
  ids: { parent_id: string; tier_id: string }; revision: number; client: AdminApiClient; run: Run;
  save: (job: () => Promise<GameResult>) => void;
}) {
  const [result, setResult] = useState<Plan<GamePlan>>();
  const plan = result?.plan;
  return <>
    <p>管理ID・確率・交換ポイント・原価が必須です。任意列は表示順・カード名・グレード・在庫参考値です。在庫参考値は空欄で未指定、0以上の整数で指定します。画像は先に画像ライブラリの「ゲームガチャ」カテゴリに登録してください。</p>
    <label>景品CSV（UTF-8・200行・1 MiBまで）<input type="file" accept=".csv" onChange={e => {
      const selected = e.target.files?.[0];
      setResult(undefined);
      if (selected) run(async () => {
        const file = await csv(selected);
        const plan = await client.game("gamePreview", ids, { ...file, expected_revision: revision });
        setResult({ file, plan });
      });
    }}/></label>
    {result && plan && <>
      <h3>確率合計 {plan.percentage}%　理論還元率 {plan.return_percent}%</h3>
      <p>{plan.totals.map(t => t.rank+"等 "+t.count+"件（"+t.percentage+"%）").join("　")}</p>
      {plan.warnings.map((w,i) => <p key={i} role="alert">
        {w.startsWith("[CARD_NAME_MISMATCH] ")
          ? w.slice("[CARD_NAME_MISMATCH] ".length) + "　登録名と訂正名は変更しません。"
          : w + (w.includes("在庫参考値") ? "　保存できますが公開はできません。在庫参考値をそろえてください。" : "　保存できますが公開はできません。交換ポイントをそろえてください。")}
      </p>)}
      {plan.errors.map((w,i) => <p key={i} role="alert">{w}</p>)}
      {plan.error_csv_base64 && <a download="errors.csv" href={"data:text/csv;base64," + plan.error_csv_base64}>エラーCSV</a>}
      <div className={styles.scroll}><table><thead><tr>
        {["行", "管理ID", "景品名", "グレード", "等級", "確率", "交換ポイント", "原価", "在庫参考値"].map(col => <th key={col}>{col}</th>)}
      </tr></thead><tbody>{plan.rows.map(r => <tr key={r.row}>
        <td>{r.row}</td><td>{r.external_id}</td><td>{r.name}</td><td>{r.grade_label ?? "なし"}</td>
        <td>{r.rank}等</td><td>{r.percentage}%</td><td>{r.exchange_points}</td><td>{r.cost_price}</td><td>{r.reference_stock ?? "未指定"}</td>
      </tr>)}</tbody></table></div>
      <button disabled={!!plan.errors.length} onClick={() => save(() => client.game("gameImport", ids,
        { ...result.file, expected_revision: revision, plan_checksum: plan.plan_checksum }))}>段の下書きに保存</button>
    </>}
  </>;
}

export function GamePrizes({ parent, tier, client, run, close }: {
  parent: string; tier: GameTier; client: AdminApiClient; run: Run; close: () => void;
}) {
  const ids = { parent_id: parent, tier_id: tier.id, gacha_version_id: tier.version_id! };
  const [items, setItems] = useState<Collection>();
  const [error, setError] = useState(false);
  const [result, setResult] = useState<Plan<AdminPrizeDisplayPlan>>();
  const ref = useRef<HTMLElement>(null);
  useEffect(() => {
    ref.current?.scrollIntoView({ block: "start" });
    client.game("gamePrizes", { parent_id: parent, tier_id: tier.id, gacha_version_id: tier.version_id! }, undefined)
      .then(setItems).catch(() => setError(true));
  }, [client, parent, tier]);
  const update = (job: () => Promise<unknown>) => run(async () => {
    try {
      await job();
    } finally {
      setResult(undefined);
      setItems(await client.game("gamePrizes", ids, undefined));
    }
  });
  return <section ref={ref}>
    <div className={styles.line}><h2>{tier.price_points}コイン・表示訂正</h2><button onClick={close}>閉じる</button></div>
    <p>対象の版　{tier.version_id}</p>
    <p>空欄でグレードを解除し、表示名を登録時の名前に戻せます。CSVで省略した列は維持します。</p>
    <label>表示訂正CSV<input type="file" accept=".csv" onChange={e => {
      const selected = e.target.files?.[0];
      setResult(undefined);
      if (selected) run(async () => {
        const file = await csv(selected);
        setResult({ file, plan: await client.game("gameCorrectionPlan", ids, file) });
      });
    }}/></label>
    {result && <><div className={styles.scroll}>{result.plan.rows.map(row => <p key={row.id}>
      {row.external_id}　{row.before.grade_label ?? "なし"} → {row.after.grade_label ?? "なし"}　
      {row.before.display_name ?? row.registered_name} → {row.after.display_name ?? row.registered_name}
    </p>)}</div><button onClick={() => update(() => client.game("gameCorrect", ids,
      { ...result.file, plan_checksum: result.plan.plan_checksum }))}>CSV訂正を確定</button></>}
    {error && <p role="alert">景品を取得できませんでした。閉じて再度お試しください。</p>}
    {items?.prizes.map(p => <form key={p.id+":"+p.revision} onSubmit={e => {
      e.preventDefault();
      const f = new FormData(e.currentTarget);
      update(() => client.game("gameDisplay", { ...ids, prize_id: p.id },
        { expected_revision: p.revision, grade_label: String(f.get("grade")), display_name: String(f.get("name")) }));
    }}>
      <p>{p.external_id}　登録名 {p.registered_name}　{p.rank}等　{p.percentage}%　交換 {p.exchange_points}　原価 {p.cost_price}　在庫参考値 {p.reference_stock ?? "未指定"}　{p.is_visible === false ? "非表示" : "表示"}</p>
      <label>グレード<input name="grade" maxLength={16} defaultValue={p.grade_label ?? ""}/></label>
      <label>表示名（訂正）<input name="name" maxLength={191} defaultValue={p.display_name ?? ""}/></label>
      <button>表示を訂正</button>
    </form>)}
  </section>;
}
