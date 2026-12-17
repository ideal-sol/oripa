"use client";

import { useState, type FormEvent } from "react";
import { AdminApiClient, AdminApiError, type PrizeDisplayPlan } from "@/lib/admin-api/client";
import type { AdminGachaVersionPrize } from "@/lib/admin-api/generated";

type Context = { client: AdminApiClient; gachaId: string; versionId: string; reload: () => Promise<void> };

function failure(cause: unknown) {
  return cause instanceof AdminApiError && cause.status === 409
    ? "景品が更新されています。読み込み直してから訂正してください。"
    : "訂正できませんでした。入力内容と権限を確認してください。";
}

export function PrizeDisplayForm({ client, gachaId, versionId, prize, reload }: Context & { prize: AdminGachaVersionPrize }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    try {
      await client.updatePrizeDisplay(gachaId, versionId, prize.id, {
        grade_label: String(form.get("grade") ?? "") || null,
        display_name: String(form.get("name") ?? "") || null,
        expected_revision: prize.display_revision ?? 0,
      }, crypto.randomUUID());
      await reload();
    } catch (cause) {
      setError(failure(cause));
    } finally {
      setBusy(false);
    }
  }
  return <details><summary>景品の表示訂正</summary>
    <p>登録時の景品名：{prize.registered_name ?? prize.name}</p>
    <form onSubmit={save}>
      <label>グレード<input name="grade" disabled={busy || prize.exchange_only} defaultValue={prize.grade_label ?? ""} /></label>
      <label>表示名（訂正）<input name="name" disabled={busy} defaultValue={prize.display_name ?? ""} /></label>
      <button type="submit" disabled={busy}>表示を保存</button>
      {error ? <p role="alert">{error}</p> : null}
    </form>
  </details>;
}

export function PrizeDisplayCsv({ client, gachaId, versionId, reload }: Context) {
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<{ plan: PrizeDisplayPlan; input: { file_name: string; content_base64: string }; key: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [errorCsv, setErrorCsv] = useState<string | null>(null);
  const [status, setStatus] = useState("");
  async function run(apply: boolean) {
    if (!file || busy) return;
    setBusy(true);
    setError("");
    setErrorCsv(null);
    setStatus("");
    try {
      if (apply && preview) {
        const result = await client.applyDisplayCsv(gachaId, versionId, { ...preview.input, plan_checksum: preview.plan.plan_checksum }, preview.key);
        setStatus(`表示を${result.data.changed_count}件訂正しました。`);
        setPreview(null);
        await reload();
      } else {
        setPreview(null);
        if (file.size > 1048576) {
          setError("1 MiB以下のCSVを選択してください。");
          return;
        }
        const bytes = new Uint8Array(await file.arrayBuffer());
        let binary = "";
        for (const byte of bytes) binary += String.fromCharCode(byte);
        const input = { file_name: file.name, content_base64: btoa(binary) };
        setPreview({ plan: await client.previewDisplayCsv(gachaId, versionId, input), input, key: crypto.randomUUID() });
      }
    } catch (cause) {
      setError(failure(cause));
      setErrorCsv(cause instanceof AdminApiError ? cause.errorCsv : null);
      if (cause instanceof AdminApiError && cause.status === 409) setPreview(null);
    } finally {
      setBusy(false);
    }
  }
  return <details><summary>表示訂正CSV</summary>
    <p>管理IDと、訂正する列（グレード・カード名）を指定してください。空欄は訂正を解除します。</p>
    <label>訂正CSV<input type="file" accept=".csv,text/csv" disabled={busy} onChange={event => {
      setFile(event.target.files?.[0] ?? null); setPreview(null); setError(""); setErrorCsv(null); setStatus("");
    }} /></label>
    <button type="button" disabled={busy || !file} onClick={() => void run(false)}>訂正をプレビュー</button>
    {preview ? <><ul>{preview.plan.rows.map(row => <li key={row.id}>{row.external_id}　グレード：{row.before.grade_label ?? "なし"} → {row.after.grade_label ?? "なし"}　表示名：{row.before.display_name ?? row.registered_name} → {row.after.display_name ?? row.registered_name}</li>)}</ul>
      <button type="button" disabled={busy} onClick={() => void run(true)}>この訂正を確定</button></> : null}
    {error ? <p role="alert">{error}</p> : null}
    {errorCsv ? <a download="display-errors.csv" href={`data:text/csv;base64,${errorCsv}`}>エラー理由のCSVを保存</a> : null}
    {status ? <p role="status">{status}</p> : null}
  </details>;
}
