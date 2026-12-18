"use client";

import { Edit3, LoaderCircle, Plus, X } from "lucide-react";
import Image from "next/image";
import { FormEvent, useEffect, useId, useMemo, useRef, useState } from "react";

import { catalogProblemMessage } from "@/components/catalog/catalog-api-error-boundary";
import { RankVideoEditor } from "@/components/catalog/rank-video-editor";
import { ExternalIdField } from "@/components/catalog/external-id-field";
import { PrizeDisplayCsv, PrizeDisplayForm } from "./prize-display-editor";
import { CatalogPrizeImport } from "@/components/catalog/catalog-prize-import";
import { CatalogBannerAssetPicker } from "@/components/catalog/catalog-prize-asset-mutation-form";
import { assetContentPath, PublicAssetPreview } from "@/components/catalog/public-asset-preview";
import { useAssetPublicOrigin } from "@/components/catalog/asset-delivery-provider";
import { assetDeliveryUrl } from "@/lib/asset-delivery";
import { focusPurchaseError, purchaseMessage } from "./purchase-condition";
import { AdminApiClient, AdminApiError } from "@/lib/admin-api/client";
import type {
  AdminCatalogGachaVersion,
  AdminGachaRankListItem,
  AdminGachaVersionPrize,
  AdminRankEffect,
  AdminRankVideoInput,
} from "@/lib/admin-api/generated";

type LoadState = "idle" | "loading" | "ready" | "error";

export function CatalogGachaRankPrizeManager({
  canManage,
  canImport = false,
  canRemove = false,
  gachaId,
  heading = "Rank設定",
  presentationOnly = false,
  versionLabel,
  version,
}: {
  canManage: boolean;
  canImport?: boolean;
  canRemove?: boolean;
  gachaId: string;
  heading?: string;
  presentationOnly?: boolean;
  versionLabel?: string;
  version: AdminCatalogGachaVersion | null;
}) {
  const headingId = useId();
  const client = useMemo(() => new AdminApiClient(), []);
  const [loadState, setLoadState] = useState<LoadState>("idle");
  const [error, setError] = useState<string | null>(null);
  const [videoDrafts, setVideoDrafts] = useState<Record<string, AdminRankVideoInput[]>>({});
  const [videoNotice, setVideoNotice] = useState("");
  const [ranks, setRanks] = useState<AdminGachaRankListItem[]>([]);
  const [prizes, setPrizes] = useState<AdminGachaVersionPrize[]>([]);
  const [rankEffects, setRankEffects] = useState<AdminRankEffect[]>([]);
  const [versionRevision, setVersionRevision] = useState(version?.revision ?? 0);
  const [busyRankId, setBusyRankId] = useState<string | null>(null);
  const [busyPrize, setBusyPrize] = useState(false);
  const [prizeRank, setPrizeRank] = useState<AdminGachaRankListItem | null>(null);
  const [prizeEditing, setPrizeEditing] = useState<AdminGachaVersionPrize | null>(null);
  const [prizeDialog, setPrizeDialog] = useState(false);
  const firstDialogControl = useRef<HTMLInputElement>(null);
  const [removal, setRemoval] = useState<{ prize: AdminGachaVersionPrize; revision: number; key: string } | null>(null);
  const [removing, setRemoving] = useState(false);
  const removalPending = useRef(false);

  async function load(signal?: AbortSignal) {
    if (!version) return;
    setLoadState("loading");
    setError(null);
    try {
      const [rankResult, prizeResult, rankEffectResult] = await Promise.all([
        client.listGachaRanks(gachaId, signal),
        client.listGachaVersionPrizes(gachaId, version.id, signal),
        listAllRankEffects(client, signal),
      ]);
      setRanks(rankResult.items);
      setVideoDrafts(Object.fromEntries(rankResult.items.map((rank) => [rank.rank.id,
        rank.videos?.map((item) => ({ video_asset_id: item.video.id, weight_percent: item.weight_percent }))
          ?? (rank.current_video ? [{ video_asset_id: rank.current_video.id, weight_percent: "100.00" }] : []),
      ])));
      setPrizes(prizeResult.items);
      setRankEffects(rankEffectResult.filter((effect) => effect.media_type === "video" && effect.is_public));
      setVersionRevision(prizeResult.version_revision);
      setLoadState("ready");
    } catch (cause) {
      if (signal?.aborted) return;
      setError(errorMessage(cause));
      setLoadState("error");
    }
  }

  useEffect(() => {
    if (!version) return;
    const controller = new AbortController();
    queueMicrotask(() => {
      if (!controller.signal.aborted) void load(controller.signal);
    });
    return () => controller.abort();
  }, [gachaId, version?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (prizeDialog) firstDialogControl.current?.focus();
  }, [prizeDialog]);

  if (!version) {
    return (
      <section aria-labelledby={headingId} className="catalog-rank-prize-section">
        <h2 id={headingId}>{heading}</h2>
        <p className="catalog-version-empty">対象データはありません。</p>
      </section>
    );
  }
  const versionId = version.id;
  const removalAllowed = canManage && canRemove && !presentationOnly && version.status === "draft" && !version.is_archived;

  async function removePrize() {
    if (!removal || !removalAllowed || removalPending.current) return;
    removalPending.current = true;
    setRemoving(true);
    setError(null);
    try {
      await client.removeGachaDraftPrize(gachaId, versionId, removal.prize.id,
        { expected_version_revision: removal.revision }, removal.key);
      setRemoval(null);
      await load();
    } catch (cause) {
      setError(cause instanceof AdminApiError && cause.code === "CATALOG_PRIZE_REMOVAL_INVENTORY_HISTORY"
        ? "在庫調整履歴があるため、この景品は外せません。CSVに対象景品を戻してください"
        : cause instanceof AdminApiError && cause.code === "CATALOG_PRIZE_REMOVAL_REFERENCED"
          ? "確率設定または他の参照があるため、この景品は外せません。CSVに対象景品を戻してください"
          : errorMessage(cause));
    } finally {
      removalPending.current = false;
      setRemoving(false);
    }
  }

  async function saveVideo(rank: AdminGachaRankListItem, unset = false) {
    if (!canManage) return;
    if (presentationOnly && !confirmVideoChange(unset)) return;
    if (unset && rank.current_video === null) return;
    setBusyRankId(rank.rank.id);
    setError(null);
    setVideoNotice("");
    try {
      if (unset) {
        if (!rank.can_unset_video || rank.gacha_rank_revision === null) {
          throw new AdminApiError(409, "CATALOG_GACHA_RANK_VIDEO_REQUIRED", null, null, false);
        }
        await client.unsetGachaRankVideo(
          gachaId,
          rank.rank.id,
          { expected_revision: rank.gacha_rank_revision },
          crypto.randomUUID(),
        );
      } else {
        await client.setGachaRankVideos(
          gachaId,
          rank.rank.id,
          {
            items: videoDrafts[rank.rank.id] ?? [],
            ...(rank.gacha_rank_revision === null
              ? {}
              : { expected_revision: rank.gacha_rank_revision }),
          },
          crypto.randomUUID(),
        );
      }
      await load();
      setVideoNotice("動画設定を保存しました。");
    } catch (cause) {
      const message = errorMessage(cause);
      await load();
      setError(message);
    } finally {
      setBusyRankId(null);
    }
  }

  function openPrizeCreate(rank: AdminGachaRankListItem) {
    if (rank.current_video === null) {
      setError("抽選演出動画が設定されていません。先に抽選演出動画を選択してください。");
      return;
    }
    setError(null);
    setPrizeRank(rank);
    setPrizeEditing(null);
    setPrizeDialog(true);
  }

  function openPrizeEdit(prize: AdminGachaVersionPrize) {
    const rank = ranks.find((item) => item.rank.id === prize.rank.id) ?? null;
    if (!rank) {
      setError("景品のCanonical Rankを解決できませんでした。");
      return;
    }
    setPrizeRank(rank);
    setPrizeEditing(prize);
    setPrizeDialog(true);
  }

  async function submitPrize(form: HTMLFormElement) {
    if (!prizeRank) return;
    const data = new FormData(form);
    const common = {
      external_id: nullable(String(data.get("external_id") ?? "").trim()),
      presentation_asset_id: nullable(String(data.get("presentation_asset_id") ?? "")),
      name: String(data.get("name") ?? "").trim(),
      total_inventory: Number(data.get("total_inventory")),
      exchange_points: Number(data.get("exchange_points")),
      ...(data.get("banner_id") ? { banner_id: String(data.get("banner_id")) } : {}),
      shipping_only: version?.status === "published" ? (prizeEditing?.shipping_only ?? false) : data.get("shipping_only") === "on",
      cost_price: Number(data.get("cost_price")),
      is_active: data.get("is_active") === "true",
      expected_version_revision: versionRevision,
    };
    setBusyPrize(true);
    setError(null);
    try {
      if (prizeEditing) {
        await client.updateGachaRankPrize(
          gachaId,
          versionId,
          prizeRank.rank.id,
          prizeEditing.id,
          {
            ...common,
            available_inventory: Number(data.get("available_inventory")),
            expected_revision: prizeEditing.revision,
            expected_inventory_revision: prizeEditing.inventory_revision ?? 0,
            inventory_reason: String(data.get("inventory_reason") ?? "").trim(),
          },
          crypto.randomUUID(),
        );
      } else {
        await client.createGachaRankPrize(
          gachaId,
          versionId,
          prizeRank.rank.id,
          common,
          crypto.randomUUID(),
        );
      }
      setPrizeDialog(false);
      setPrizeEditing(null);
      setPrizeRank(null);
      await load();
    } finally {
      setBusyPrize(false);
    }
  }

  return (
    <section aria-labelledby={headingId} className="catalog-rank-prize-section">
      <header className="catalog-rank-prize-heading">
        <div>
          <span className="eyebrow">{versionLabel ?? `バージョン ${version.version_number}`}</span>
          <h2 id={headingId}>{heading}</h2>
        </div>
      </header>
      {loadState === "loading" ? <p className="catalog-inline-loading"><LoaderCircle aria-hidden="true" size={18} /> 読み込み中</p> : null}
      {videoNotice ? <p role="status">{videoNotice}</p> : null}
      {error && !removal ? <p className="form-field-error" role="alert">{error}</p> : null}
      {loadState === "ready" && ranks.length === 0 ? <p className="catalog-version-empty">有効なRank Masterはありません。</p> : null}
      {ranks.length > 0 ? (
        <div className="catalog-table-wrap">
          <table className="catalog-table catalog-rank-media-table">
            <thead><tr><th>Rank</th><th>ラインナップ画像</th><th>抽選結果画像</th><th>抽選演出動画</th><th>景品登録</th></tr></thead>
            <tbody>{ranks.map((rank) => (
              <tr key={rank.rank.id}>
                <td>{rank.rank.rank_name}</td>
                <td><RankImage asset={rank.rank.lineup_image} /></td>
                <td><RankImage asset={rank.rank.result_image} /></td>
                <td>
                  <RankVideoEditor name={rank.rank.rank_name} items={videoDrafts[rank.rank.id] ?? []}
                    materials={rankEffects} disabled={!canManage || loadState !== "ready" || busyRankId !== null}
                    busy={busyRankId === rank.rank.id}
                    onChange={(items) => setVideoDrafts((current) => ({ ...current, [rank.rank.id]: items }))}
                    onSave={() => void saveVideo(rank)}
                    onUnset={rank.can_unset_video && rank.current_video ? () => void saveVideo(rank, true) : undefined}
                  />
                </td>
                <td>{canManage && !presentationOnly ? (
                  <button className="secondary-button" onClick={() => openPrizeCreate(rank)} type="button"><Plus aria-hidden="true" size={16} />景品登録</button>
                ) : "-"}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      ) : null}

      <div className="catalog-prize-heading"><h3>登録済み景品</h3></div>
      {loadState === "ready" && prizes.length === 0 ? <p className="catalog-version-empty">登録済み景品はありません。</p> : null}
      {prizes.length > 0 ? (
        <div className="catalog-table-wrap">
          <table className="catalog-table catalog-prize-media-table">
            <thead><tr><th>ランク</th><th>景品名</th><th>管理ID</th><th>サムネイル</th><th>交換ポイント</th><th>状態</th><th>登録日</th><th>編集</th></tr></thead>
            <tbody>{prizes.map((prize) => (
              <tr key={prize.id}>
                <td>{prize.rank.name}</td>
                <td>{prize.name}
                  {canManage ? <PrizeDisplayForm key={`${prize.id}:${prize.display_revision ?? 0}`} client={client} gachaId={gachaId} versionId={versionId} prize={prize} reload={load} /> : null}
                </td><td>{prize.external_id ?? "—"}</td>
                <td><PublicAssetPreview allowAuthenticatedContent asset={prize.presentation_asset} /></td>
                <td>{prize.exchange_points.toLocaleString()}</td>
                <td>{prize.is_visible ? "有効" : "無効"}</td>
                <td>{formatJst(prize.created_at)}</td>
                <td>{canManage && !presentationOnly ? <button aria-label={`${prize.name}を編集`} className="icon-button" onClick={() => openPrizeEdit(prize)} title="編集" type="button"><Edit3 aria-hidden="true" size={16} /></button> : "-"}
                  {removalAllowed ? <button aria-label={`${prize.name}を外す`} className="secondary-button" disabled={removing || busyPrize || loadState !== "ready"} onClick={() => { setError(null); setRemoval({ prize, revision: versionRevision, key: crypto.randomUUID() }); }} type="button">外す</button> : null}
                </td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      ) : null}

      {removal ? (
        <Dialog onClose={() => { if (!removalPending.current) setRemoval(null); }} title="景品を外す">
          <p>下書きから「{removal.prize.name}」を外します。管理ID：{removal.prize.external_id ?? "未設定"}</p>
          <p>在庫調整履歴や他の参照がある景品は外せません。</p>
          {error ? <p className="form-field-error" role="alert">{error}</p> : null}
          <div className="catalog-dialog-actions">
            <button className="secondary-button" disabled={removing} onClick={() => setRemoval(null)} type="button">キャンセル</button>
            <button className="primary-button" disabled={removing} onClick={() => void removePrize()} type="button">{removing ? "処理中" : "外す"}</button>
          </div>
        </Dialog>
      ) : null}
      {prizeDialog && prizeRank ? (
        <Dialog onClose={() => { setPrizeDialog(false); setPrizeEditing(null); setPrizeRank(null); }} title={prizeEditing ? "景品編集" : "新規景品登録"}>
          <PrizeForm
            busy={busyPrize}
            current={prizeEditing}
            inputRef={firstDialogControl}
            key={prizeEditing?.id ?? `new-${prizeRank.rank.id}`}
            onCancel={() => { setPrizeDialog(false); setPrizeEditing(null); setPrizeRank(null); }}
            onSubmit={submitPrize}
            prizes={prizes}
            published={version.status === "published"}
            rankName={prizeRank.rank.rank_name}
            totalCount={version.total_count}
          />
        </Dialog>
      ) : null}
      {canManage ? <PrizeDisplayCsv key={versionId} client={client} gachaId={gachaId} versionId={versionId} reload={load} /> : null}
      <CatalogPrizeImport key={`${gachaId}:${versionId}`} gachaId={gachaId} versionId={versionId} revision={versionRevision} canManage={canManage} enabled={canManage && canImport && !presentationOnly && version.status === "draft"} onApplied={() => load()} />
    </section>
  );
}

function Dialog({ children, onClose, title }: { children: React.ReactNode; onClose: () => void; title: string }) {
  const titleId = useId();
  const dialogRef = useRef<HTMLElement>(null);
  useEffect(() => {
    dialogRef.current?.querySelector<HTMLElement>("button, input, select, textarea")?.focus();
  }, []);
  return <div className="dialog-backdrop" onMouseDown={(event) => { if (event.currentTarget === event.target) onClose(); }} role="presentation">
    <section aria-labelledby={titleId} aria-modal="true" className="catalog-mutation-panel catalog-rank-prize-dialog prize-edit-dialog" onKeyDown={(event) => { if (event.key === "Escape") onClose(); }} ref={dialogRef} role="dialog">
      <header className="catalog-dialog-title"><h2 id={titleId}>{title}</h2><button aria-label="閉じる" className="icon-button" onClick={onClose} type="button"><X aria-hidden="true" size={18} /></button></header>
      {children}
    </section>
  </div>;
}

function PrizeForm({ busy, current, inputRef, onCancel, onSubmit, prizes, published, rankName, totalCount }: { busy: boolean; current: AdminGachaVersionPrize | null; inputRef: React.RefObject<HTMLInputElement | null>; onCancel: () => void; onSubmit: (form: HTMLFormElement) => Promise<void>; prizes: AdminGachaVersionPrize[]; published: boolean; rankName: string; totalCount: number }) {
  const [externalId, setExternalId] = useState(current?.external_id ?? "");
  const externalIdTouched = useRef(false);
  const [presentationAssetId, setPresentationAssetId] = useState(current?.presentation_asset?.id ?? null);
  const [selectedBannerId, setSelectedBannerId] = useState<string | null>(null);
  const [exchangeOnly, setExchangeOnly] = useState(current?.exchange_only ?? false);
  const [shippingOnly, setShippingOnly] = useState(current?.shipping_only ?? false);
  const [bannerPickerChanged, setBannerPickerChanged] = useState(false);
  const errorId = useId();
  const [stockError, setStockError] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [bannerPickerError, setBannerPickerError] = useState<string | null>(null);
  const [totalInventory, setTotalInventory] = useState(current?.total_inventory ?? 0);
  const otherPrizeInventory = prizes.filter((prize) => prize.id !== current?.id).reduce((total, prize) => total + prize.total_inventory, 0);
  const remainingTotalCount = totalCount - otherPrizeInventory - totalInventory;

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (bannerPickerChanged && selectedBannerId === null) {
      setBannerPickerError("選択したBanner CategoryからBannerを選択してください。");
      return;
    }
    if (remainingTotalCount < 0) {
      setBannerPickerError("景品の総在庫数がガチャの総口数を超えています。総在庫数を減らしてください。");
      return;
    }
    setBannerPickerError(null);
    const form = event.currentTarget;
    setSaveError(null);
    setStockError(null);
    void onSubmit(form).catch((cause: unknown) => {
      const stock = cause instanceof AdminApiError && cause.purchaseIssues.find(({ reason }) => reason === "RESTOCK_CLOSED");
      if (stock) {
        setStockError(stock.field);
        focusPurchaseError(form);
      } else {
        setSaveError(errorMessage(cause));
      }
    });
  }

  return <form className="catalog-mutation-form" onSubmit={submit}>
    <div className="catalog-dialog-body">
    <label>ランク<input readOnly value={rankName} /></label>
    <ExternalIdField disabled={busy} value={externalId} onChange={(value) => { externalIdTouched.current = true; setExternalId(value); }} />
    <label>景品名<input defaultValue={current?.name ?? ""} maxLength={191} name="name" ref={inputRef} required /></label>
    <CatalogBannerAssetPicker assetId={presentationAssetId} disabled={busy} onSelectionChange={(selection) => { setBannerPickerChanged(selection.changed); setPresentationAssetId(selection.assetId); setSelectedBannerId(selection.bannerId); setExchangeOnly(selection.exchangeOnly ?? false); if (selection.exchangeOnly) setShippingOnly(false); if (!externalIdTouched.current) setExternalId(selection.externalId ?? ""); }} />
    <input name="banner_id" type="hidden" value={selectedBannerId ?? ""} />
    {exchangeOnly ? <p>コイン交換限定（発送不可）</p> : null}
    <input name="presentation_asset_id" type="hidden" value={presentationAssetId ?? ""} />
    {saveError && <p className="form-field-error" role="alert">{saveError}</p>}
    {bannerPickerError ? <p className="form-field-error" role="alert">{bannerPickerError}</p> : null}
    <div className="catalog-form-grid">
      <div>
        <label>総在庫数<input aria-label="総在庫数" min={0} name="total_inventory" required type="number" value={totalInventory}
          aria-invalid={stockError === "total_inventory" || undefined} aria-describedby={stockError === "total_inventory" ? errorId : undefined}
          onChange={(event) => { setTotalInventory(Number(event.target.value)); if (stockError === "total_inventory") setStockError(null); }} />
          <span className="field-hint">（総口数残り{remainingTotalCount.toLocaleString()}）</span></label>
        {stockError === "total_inventory" && <p id={errorId} role="alert" className="form-field-error">{purchaseMessage("RESTOCK_CLOSED")}</p>}
      </div>
      {current && <div>
        <label>現在個数<input defaultValue={current.available_inventory ?? 0} min={0} name="available_inventory" required type="number"
          aria-invalid={stockError === "available_inventory" || undefined} aria-describedby={stockError === "available_inventory" ? errorId : undefined}
          onChange={() => { if (stockError === "available_inventory") setStockError(null); }} /></label>
        {stockError === "available_inventory" && <p id={errorId} role="alert" className="form-field-error">{purchaseMessage("RESTOCK_CLOSED")}</p>}
      </div>}
      <label>交換ポイント<input defaultValue={current?.exchange_points ?? 0} min={exchangeOnly ? 1 : 0} name="exchange_points" required type="number" /></label>
      <label className="admin-ui-check-row"><input checked={shippingOnly} onChange={(event) => setShippingOnly(event.target.checked)} disabled={busy || published || exchangeOnly} name="shipping_only" type="checkbox" /><span>配送のみ・ポイント交換不可<span className="field-hint">自動発送ではありません。通常の配送条件・保管期限が適用され、期限後はポイント化せず失効します。公開後は変更できません。</span></span></label>
      <label>原価<input defaultValue={current?.cost_price ?? 0} min={0} name="cost_price" required type="number" /></label>
      <label>状態<select defaultValue={String(current?.is_visible ?? true)} name="is_active"><option value="true">有効</option><option value="false">無効</option></select></label>
    </div>
    {remainingTotalCount < 0 ? <p className="form-field-error" role="alert">景品の総在庫数がガチャの総口数を超えています。総在庫数を減らしてください。</p> : null}
    {current ? <label>変更理由<textarea maxLength={500} name="inventory_reason" required /></label> : null}
    </div>
    <div className="catalog-dialog-actions"><button className="secondary-button" onClick={onCancel} type="button">キャンセル</button><button className="primary-button" disabled={busy || remainingTotalCount < 0} type="submit">{busy ? "保存中" : "保存"}</button></div>
  </form>;
}

function RankImage({ asset }: { asset: AdminGachaRankListItem["rank"]["lineup_image"] }) {
  const source = assetDeliveryUrl(asset.path, useAssetPublicOrigin(), assetContentPath(asset.id));
  return source ? <Image alt={asset.alt_text ?? "Rank image"} className="catalog-rank-image" height={144} src={source} unoptimized width={144} /> : <span>Previewなし</span>;
}

async function listAllRankEffects(client: AdminApiClient, signal?: AbortSignal): Promise<AdminRankEffect[]> {
  const effects: AdminRankEffect[] = [];
  let cursor: string | undefined;
  do {
    const response = await client.listRankEffects({ cursor, direction: "asc", limit: 100, sort: "created_at", visibility: "visible" }, signal);
    effects.push(...response.items);
    cursor = response.next_cursor ?? undefined;
  } while (cursor);
  return effects;
}

function confirmVideoChange(unset: boolean) {
  return window.confirm(
    `抽選演出動画を${unset ? "解除" : "変更"}しますか？\n\n公開中のガチャです。\n変更後に開始される抽選から新しい動画が適用されます。\n変更前の抽選結果には影響しません。`,
  );
}

function nullable(value: string): string | null { return value === "" ? null : value; }
function formatJst(value: string): string { return new Intl.DateTimeFormat("ja-JP", { dateStyle: "medium", timeZone: "Asia/Tokyo" }).format(new Date(value)); }
function errorMessage(cause: unknown): string {
  if (cause instanceof AdminApiError && cause.code === "CATALOG_GACHA_RANK_VIDEO_REQUIRED") return "景品が登録されているため、抽選演出動画を未設定に戻せません。";
  return cause instanceof AdminApiError ? catalogProblemMessage(cause) : "通信に失敗しました。";
}
