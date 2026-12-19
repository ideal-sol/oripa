"use client";

import { useState } from "react";
import type { AdminApiClient } from "@/lib/admin-api/client";
import type { GameBuild, GameLifecycle, GameList, GameMeasures, GameResult, GameUsage } from "@/lib/admin-api/generated";

interface Controls {
  client: AdminApiClient;
  list: GameList;
  save: (job: () => Promise<GameResult>) => void;
}

const checks = {
  sale_storage: "販売版で過去30日の保存形式を読める",
  sale_rounds: "販売版で他の版の回を復旧できる",
  open_frames: "接続中の旧版へ応答できる",
  sale_interface: "販売版とホストが通信仕様1に対応",
  recovery_storage: "復旧版で履歴と次の販売版の保存形式を読める",
  recovery_rounds: "復旧版で他の版の回を復旧できる",
  recovery_interface: "復旧版とホストが通信仕様1に対応",
};
const keys = Object.keys(checks) as (keyof GameMeasures)[];
const remedies = { a: "保存形式に対応", b: "旧通信仕様の応答を維持", c: "互換のある復旧版を指定" };
const when = (date: string | null) => date
  ? new Date(date).toLocaleString("ja-JP", {timeZone: "Asia/Tokyo"}) + " JST" : "なし";

export function GameRetirement({ client, list, save, build, usage: u }: Controls & { build: GameBuild; usage: GameUsage }) {
  const titles = (ids: string[]) => ids.map(id => list.parents.find(p => p.id === id)?.title ?? id).join("、") || "なし";
  const pending = u.status === "pending";
  const transition = pending ? "deleted" : "pending";
  return <details>
    <summary>使用状況・削除管理　{({enabled: "使用可", stopped: "使用停止", pending: "削除待ち", deleted: "削除済み"})[u.status]}</summary>
    <p>停止日時　{when(u.stopped_at)}　{u.elapsed ? "31日経過" : "31日未経過"}</p>
    <p>使用中　{titles(u.current)}　予約・処理中　{titles(u.scheduled)}</p>
    <p>終了した親の最終版　{titles(u.last)}　復旧用　{titles(u.recovery)}</p>
    <p>最後の復旧期限　{when(u.expires_at)}</p>
    {u.status !== "deleted" && <button disabled={!pending && !u.can_queue} onClick={() => {
      if (!confirm(build.path + (pending ? " の配信ファイルを手動で削除し、成功を確認しましたか？" : " を削除待ちにしますか？"))) return;
      save(() => client.game("gameRetire", {build_id: build.id}, {expected_revision: build.revision, transition, files_removed: pending}));
    }}>{pending ? "手動削除の完了を記録" : "削除待ちにする"}</button>}
  </details>;
}

function ConfirmationForm({ client, list, save, info, revision }: Controls & {
  info: GameLifecycle["parents"][number]; revision: number;
}) {
  const builds = list.builds.filter(b => b.enabled && b.interface_versions.includes(1));
  const available = (id: string | null) => builds.some(b => b.id === id);
  const [sale, setSale] = useState(available(info.sale_id) ? info.sale_id! : "");
  const [recovery, setRecovery] = useState(available(info.recovery_id) ? info.recovery_id! : "");
  const [confirmed, setConfirmed] = useState<string>();
  const options = builds.map(b => <option key={b.id} value={b.id}>{b.path}</option>);
  function inputs(form: HTMLFormElement) {
    const data = new FormData(form);
    return {
      expected_revision: revision, sale_id: String(data.get("sale")), recovery_id: String(data.get("recovery")) || null,
      source_ids: info.source_ids,
      measures: Object.fromEntries(keys.map(key => [key, data.getAll(key)])) as GameMeasures,
    };
  }
  return <form onSubmit={e => {
    e.preventDefault();
    const body = inputs(e.currentTarget);
    const checked = new FormData(e.currentTarget).has("confirmed");
    if (!checked || !confirmed || confirmed !== JSON.stringify(body) || !available(body.sale_id)
      || (body.recovery_id && !available(body.recovery_id))) return;
    setConfirmed(undefined);
    save(() => client.game("gameConfirm", {parent_id: info.parent_id}, {...body, confirmed: checked}));
  }}>
    <label>確認する販売版<select name="sale" required value={sale} onChange={e => {
      setSale(e.target.value);
      setConfirmed(undefined);
    }}><option value="">選択してください</option>{options}</select></label>
    <label>確認する復旧版<select name="recovery" value={recovery} onChange={e => {
      setRecovery(e.target.value);
      setConfirmed(undefined);
    }}><option value="">販売版を使う</option>{options}</select></label>
    <p>条件を満たすために行った対応を記録してください。復旧版の指定後も販売版の全条件を確認します。</p>
    <div key={JSON.stringify([sale, recovery])} onChange={() => setConfirmed(undefined)}>
      {keys.map(k => <fieldset key={k}>
        <legend>{checks[k]}</legend>
        {Object.entries(remedies).filter(([v]) => v !== "c" || (recovery && k.startsWith("recovery_"))).map(([v, title]) =>
          <label key={v}><input type="checkbox" name={k} value={v}/>{v}　{title}</label>)}
      </fieldset>)}
    </div>
    <label><input required type="checkbox" name="confirmed" checked={!!confirmed} disabled={!sale}
      onChange={e => setConfirmed(e.target.checked ? JSON.stringify(inputs(e.currentTarget.form!)) : undefined)}/>
      選択した版の組ですべての条件を確認しました</label>
    <button disabled={!confirmed}>互換確認を記録</button>
  </form>;
}

export function GameCompatibility({ client, list, state, save, refresh }: Controls & { state: GameLifecycle; refresh: number }) {
  const [id, setId] = useState("");
  const p = list.parents.find(item => item.id === id);
  const info = state.parents.find(item => item.parent_id === id);
  const path = (value: string | null) => value ? list.builds.find(b => b.id === value)?.path ?? value : "指定なし";
  const options = list.builds.filter(b => b.enabled).map(b => <option key={b.id} value={b.id}>{b.path}</option>);
  const labels = state.confirmations.filter(item => item.parent_id === id);

  return <section>
    <h2>版の互換確認と復旧設定</h2>
    <label>対象の親<select value={id} onChange={e => setId(e.target.value)}>
      <option value="">選択してください</option>
      {list.parents.map(row => <option key={row.id} value={row.id}>{row.title}</option>)}
    </select></label>
    {!list.parents.length && <p>登録された親はありません。</p>}
    {p && info && <div key={id + p.revision}>
      <p>現在の販売版　{path(info.sale_id)}　復旧版　{path(info.recovery_id)}</p>
      <p>過去30日の保存形式　{info.source_ids.map(path).join("、") || "なし"}</p>
      <ConfirmationForm key={JSON.stringify([refresh, id, p.revision, info, list.builds.map(b => [b.id, b.revision, b.enabled])])}
        info={info} revision={p.revision} client={client} list={list} save={save}/>
      <form onSubmit={e => {
        e.preventDefault();
        const recovery_id = String(new FormData(e.currentTarget).get("destination")) || null;
        save(() => client.game("gameRecovery", {parent_id: id}, {expected_revision: p.revision, recovery_id}));
      }}>
        <label>復旧の入口<select name="destination" defaultValue={info.recovery_id ?? ""}>
          <option value="">指定解除（最終販売版）</option>{options}</select></label>
        <button>復旧設定を保存</button>
      </form>
      <details><summary>確認履歴（{labels.length}件）</summary>
        {labels.map(item => <div key={item.confirmed_at}>
          <p>{when(item.confirmed_at)}　確認者 {item.actor}　販売版 {path(item.sale_id)}　復旧版 {path(item.recovery_id)}</p>
          <p>対象形式　{item.formats.join("、")}</p>
          {keys.map(k => <p key={k}>{checks[k]}　{item.measures[k].map(v => remedies[v]).join("、") || "対応不要"}</p>)}
        </div>)}
      </details>
    </div>}
  </section>;
}
