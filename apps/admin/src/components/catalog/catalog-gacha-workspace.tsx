"use client";
import { memberRankConditionLabel } from "@/components/catalog/member-rank-condition";
import { purchaseConditionLabel } from "@/components/catalog/purchase-condition";

import {
  Archive,
  Copy,
  Database,
  LoaderCircle,
  Pencil,
  Plus,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";

import { useAdminAuth } from "@/components/auth/admin-auth-provider";
import { CatalogApiErrorBoundary } from "@/components/catalog/catalog-api-error-boundary";
import { CatalogBreadcrumb } from "@/components/catalog/catalog-breadcrumb";
import { CatalogConfirmationDialog } from "@/components/catalog/catalog-confirmation-dialog";
import { CatalogConflictBoundary } from "@/components/catalog/catalog-conflict-boundary";
import {
  CatalogGachaCoreForm,
  CatalogGachaVersionForm,
  uploadGachaThumbnail,
  type GachaCoreDraft,
  type GachaVersionDraft,
} from "@/components/catalog/catalog-gacha-forms";
import { CatalogGachaRankPrizeManager } from "@/components/catalog/catalog-gacha-rank-prize-manager";
import { CatalogGachaQaGuaranteeManager } from "@/components/catalog/catalog-gacha-qa-guarantee-manager";
import { LoginGachaWorkspace } from "@/components/catalog/login-gacha-workspace";
import { CatalogSectionNavigation } from "@/components/catalog/catalog-section-navigation";
import { CursorPagination } from "@/components/catalog/cursor-pagination";
import { PublicAssetPreview } from "@/components/catalog/public-asset-preview";
import { StatusBadge } from "@/components/catalog/status-badge";
import { ProtectedAdminRoute } from "@/components/permissions/protected-admin-route";
import { usePermissions } from "@/components/permissions/permission-provider";
import { AdminPageHeader } from "@/components/shell/admin-page-header";
import { AdminShell } from "@/components/shell/admin-shell";
import {
  AdminApiClient,
  AdminApiError,
  type AdminCatalogQuery,
} from "@/lib/admin-api/client";
import type {
  AdminCatalogGacha,
  AdminCatalogGachaVersion,
  AdminGachaPurchaseRights,
  AdminReportingExportJobStatus,
} from "@/lib/admin-api/generated";
import { catalogSection } from "@/lib/catalog/catalog-registry";
import { gachaTypeLabels, standardGachaVersion } from "@/lib/catalog/login-gacha";

type ViewState =
  | { kind: "loading" }
  | { kind: "error"; error: AdminApiError }
  | {
      kind: "list";
      items: AdminCatalogGacha[];
      nextCursor: string | null;
    }
  | {
      kind: "gacha";
      gacha: AdminCatalogGacha;
      currentVersion: AdminCatalogGachaVersion | null;
      publishedVersion: AdminCatalogGachaVersion | null;
      versions: AdminCatalogGachaVersion[];
      versionsNextCursor: string | null;
    }
  | {
      kind: "version";
      gacha: AdminCatalogGacha;
      version: AdminCatalogGachaVersion;
    };

type FormMode = "create-version" | "edit-version";
type ConfirmMode = "archive-master" | "discard-version";

export function CatalogGachaWorkspace({
  createMode = false,
  editMode = false,
  gachaId,
  initialStatus = "published,draft",
  versionId,
}: {
  createMode?: boolean;
  editMode?: boolean;
  gachaId?: string;
  initialStatus?: "all" | "draft" | "published" | "published,draft" | "sales_paused" | "unpublished";
  versionId?: string;
}) {
  const router = useRouter();
  const client = useMemo(() => new AdminApiClient(), []);
  const section = catalogSection("gachas");
  if (!section) throw new Error("Gacha section is unavailable.");
  const { expireSession } = useAdminAuth();
  const { hasPermission } = usePermissions();
  const [state, setState] = useState<ViewState>({ kind: "loading" });
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState(initialStatus);
  const [gachaType, setGachaType] = useState<NonNullable<AdminCatalogQuery["gacha_type"]>>("all");
  const [cursorHistory, setCursorHistory] = useState<(string | null)[]>([null]);
  const [cursorIndex, setCursorIndex] = useState(0);
  const [versionCursorHistory, setVersionCursorHistory] = useState<(string | null)[]>([
    null,
  ]);
  const [versionCursorIndex, setVersionCursorIndex] = useState(0);
  const [reload, setReload] = useState(0);
  const [formMode, setFormMode] = useState<FormMode | null>(null);
  const [confirmMode, setConfirmMode] = useState<ConfirmMode | null>(null);
  const [busy, setBusy] = useState(false);
  const [mutationError, setMutationError] = useState<AdminApiError | null>(null);
  const pendingMutation = useRef<{
    fingerprint: string;
    key: string;
    uploadKey?: string;
  } | null>(null);
  const canManage = hasPermission("catalog.manage");
  const cursor = cursorHistory[cursorIndex] ?? null;
  const versionCursor = versionCursorHistory[versionCursorIndex] ?? null;

  useEffect(() => {
    const controller = new AbortController();
    loadState(
      client,
      { cursor: cursor ?? undefined, direction: "desc", limit: 20, gacha_type: gachaType, management_status: status === "all" ? undefined : status, q: query || undefined },
      controller.signal,
      gachaId,
      versionId,
      versionCursor,
    )
      .then(setState)
      .catch((cause: unknown) => {
        if (controller.signal.aborted) return;
        const error = normalizeError(cause);
        if (error.isSessionExpired) expireSession();
        setState({ kind: "error", error });
      });
    return () => controller.abort();
  }, [
    client,
    cursor,
    expireSession,
    gachaId,
    gachaType,
    query,
    reload,
    status,
    versionCursor,
    versionId,
  ]);

  const currentGacha =
    state.kind === "gacha" || state.kind === "version" ? state.gacha : null;
  const currentVersion = state.kind === "version" ? state.version : null;
  const title =
    state.kind === "version"
      ? `${state.gacha.code} / バージョン ${state.version.version_number}`
      : currentGacha?.current_version?.title ?? currentGacha?.code ?? "ガチャ管理";

  async function submitCore(draft: GachaCoreDraft) {
    const fingerprint = JSON.stringify({
      action: editMode ? "edit-gacha-core" : "create-gacha-core",
      draft: { ...draft, thumbnailFile: draft.thumbnailFile ? {
        name: draft.thumbnailFile.name,
        size: draft.thumbnailFile.size,
        type: draft.thumbnailFile.type,
      } : null },
      id: currentGacha ? gachaIdentifier(currentGacha) : null,
      revision: currentGacha?.revision ?? null,
    });
    const key = mutationKey(fingerprint);
    const uploadKey = mutationUploadKey(fingerprint);
    try {
      let presentationAssetId = draft.presentationAssetId;
      if (draft.thumbnailFile) {
        const upload = await uploadGachaThumbnail(client, draft.thumbnailFile, uploadKey);
        presentationAssetId = upload.data.id;
      }
      if (!presentationAssetId) throw new Error("Gacha thumbnail is required.");
      const body = {
        allowed_draw_counts: draft.allowedDrawCounts,
        audience_code: draft.audienceCode,
        member_rank_mode: draft.memberRankMode,
        member_rank_level: draft.memberRankLevel,
        purchase_count_mode: draft.purchase_count_mode ?? "none",
        purchase_count_value: draft.purchase_count_value ?? null,
        purchase_amount_mode: draft.purchase_amount_mode ?? "none",
        purchase_amount_value: draft.purchase_amount_value ?? null,
        purchase_right_unit_amount: draft.purchase_right_unit_amount ?? null,
        purchase_right_max_count: draft.purchase_right_max_count ?? null,
        category_id: draft.categoryId,
        effect_series: draft.effectSeries,
        daily_draw_limit: draft.dailyDrawLimit,
        first_time_eligible_days: draft.firstTimeEligibleDays,
        description: draft.description,
        notices: draft.notices,
        presentation_asset_id: presentationAssetId,
        price_points: draft.pricePoints,
        publish_end_at: draft.publishEndAt,
        publish_start_at: draft.publishStartAt,
        tag_ids: draft.tagIds,
        title: draft.title,
        total_count: draft.totalCount,
      };
      const editBody = editMode && draft.managementStatus !== currentGacha?.publication_status
        ? { ...body, management_status: draft.managementStatus }
        : body;
      const versionRevision = editMode ? requireCoreVersionRevision(currentGacha) : null;
      const result = editMode
        ? await client.updateCatalogGacha(
            gachaIdentifier(currentGacha!),
            {
              ...editBody,
              expected_revision: currentGacha!.revision,
              expected_version_revision: versionRevision!,
            },
            key,
          )
        : await client.createCatalogGachaCore(body, key);
      pendingMutation.current = null;
      setMutationError(null);
      router.push(`/catalog/gachas/${gachaIdentifier(result.data)}`);
    } catch (cause) {
      // The core form owns field feedback and the fallback for older validation responses.
      handleMutationError(cause, cause instanceof AdminApiError && (cause.status === 422 || cause.purchaseIssues.length > 0));
      throw cause;
    }
  }

  async function submitVersion(draft: GachaVersionDraft) {
    const fingerprint = JSON.stringify({
      action: formMode,
      draft,
      gachaId: currentGacha ? gachaIdentifier(currentGacha) : undefined,
      revision: currentVersion?.revision ?? null,
      versionId: currentVersion?.id ?? null,
    });
    const key = mutationKey(fingerprint);
    const body = {
      description: draft.description,
      notices: draft.notices,
      presentation_asset_id: draft.presentationAssetId,
      price_points: draft.pricePoints,
      prizes: draft.prizes.map((item) => ({
        initial_inventory: item.initialInventory,
        prize_id: item.prizeId,
        sort_order: item.sortOrder,
      })),
      publish_end_at: draft.publishEndAt,
      publish_start_at: draft.publishStartAt,
      title: draft.title,
      total_count: draft.totalCount,
    };
    try {
      const result =
        formMode === "create-version"
          ? await client.createCatalogGachaDraft(gachaIdentifier(currentGacha!), body, key)
          : await client.updateCatalogGachaDraft(
              gachaIdentifier(currentGacha!),
              currentVersion!.id,
              { expected_revision: currentVersion!.revision, ...body },
              key,
            );
      pendingMutation.current = null;
      setMutationError(null);
      setFormMode(null);
      if (state.kind === "version") {
        setState({ ...state, version: standardGachaVersion(result.data) });
      } else {
        setReload((value) => value + 1);
      }
    } catch (cause) {
      handleMutationError(cause);
      throw cause;
    }
  }

  async function cloneVersion(version: AdminCatalogGachaVersion) {
    if (!currentGacha || !window.confirm(
      `バージョン ${version.version_number}から編集用データを作成しますか。`,
    )) {
      return;
    }
    const fingerprint = JSON.stringify({
      action: "clone-version",
      gachaId: gachaIdentifier(currentGacha),
      versionId: version.id,
    });
    setBusy(true);
    try {
      await client.cloneCatalogGachaDraft(
        gachaIdentifier(currentGacha),
        version.id,
        mutationKey(fingerprint),
      );
      pendingMutation.current = null;
      setMutationError(null);
      setReload((value) => value + 1);
    } catch (cause) {
      handleMutationError(cause);
    } finally {
      setBusy(false);
    }
  }

  async function confirmArchive() {
    if (!currentGacha || !confirmMode) return;
    const target = confirmMode === "discard-version" ? currentVersion : currentGacha;
    if (!target) return;
    const fingerprint = JSON.stringify({
      action: confirmMode,
      gachaId: gachaIdentifier(currentGacha),
      id: target.id,
      revision: target.revision,
    });
    setBusy(true);
    try {
      if (confirmMode === "archive-master") {
        const result = await client.archiveCatalogGacha(
          gachaIdentifier(currentGacha),
          currentGacha.revision,
          mutationKey(fingerprint),
        );
        setState(
          state.kind === "version"
            ? { ...state, gacha: result.data }
            : {
                kind: "gacha",
                gacha: result.data,
                currentVersion: state.kind === "gacha" ? state.currentVersion : null,
                publishedVersion: state.kind === "gacha" ? state.publishedVersion : null,
                versions: state.kind === "gacha" ? state.versions : [],
                versionsNextCursor:
                  state.kind === "gacha" ? state.versionsNextCursor : null,
              },
        );
      } else {
        const result = await client.discardCatalogGachaDraft(
          gachaIdentifier(currentGacha),
          currentVersion!.id,
          currentVersion!.revision,
          mutationKey(fingerprint),
        );
        if (state.kind === "version") setState({ ...state, version: standardGachaVersion(result.data) });
      }
      pendingMutation.current = null;
      setMutationError(null);
      setConfirmMode(null);
    } catch (cause) {
      handleMutationError(cause);
      setConfirmMode(null);
    } finally {
      setBusy(false);
    }
  }

  function mutationKey(fingerprint: string): string {
    if (pendingMutation.current?.fingerprint === fingerprint) {
      return pendingMutation.current.key;
    }
    const key = crypto.randomUUID();
    pendingMutation.current = { fingerprint, key };
    return key;
  }

  function mutationUploadKey(fingerprint: string): string {
    mutationKey(fingerprint);
    if (!pendingMutation.current!.uploadKey) {
      pendingMutation.current!.uploadKey = crypto.randomUUID();
    }
    return pendingMutation.current!.uploadKey;
  }

  function handleMutationError(cause: unknown, handledInForm = false) {
    const error = normalizeError(cause);
    if (!error.retryable) pendingMutation.current = null;
    if (error.isSessionExpired) expireSession();
    setMutationError(handledInForm ? null : error);
    if ([401, 403, 409, 412, 429].includes(error.status)) setFormMode(null);
  }

  if (currentGacha?.gacha_type && currentGacha.gacha_type !== "standard") {
    return <LoginGachaWorkspace sourceId={gachaId} type={currentGacha.gacha_type} />;
  }

  if (createMode) {
    return (
      <AdminShell>
        <ProtectedAdminRoute permission="catalog.manage">
          <div className="workspace">
            <CatalogBreadcrumb detail="登録" section={section} />
            <AdminPageHeader eyebrow="ガチャ管理" title="ガチャ登録" description="基本情報と初期の下書きを一度に作成します。" />
            <CatalogGachaCoreForm onCancel={() => router.push("/catalog/gachas")} onSubmit={submitCore} />
          </div>
        </ProtectedAdminRoute>
      </AdminShell>
    );
  }

  if (editMode) {
    return (
      <AdminShell>
        <ProtectedAdminRoute permission="catalog.manage">
          <div className="workspace">
            <CatalogBreadcrumb detail="基本情報を編集" section={section} />
            <AdminPageHeader
              description="基本情報、Rank、景品をこの画面で管理します。"
              eyebrow="ガチャ管理"
              title="ガチャ編集"
            />
            {state.kind === "loading" ? <LoadingState /> : null}
            {state.kind === "error" ? (
              <CatalogApiErrorBoundary
                error={state.error}
                retry={() => setReload((value) => value + 1)}
              />
            ) : null}
            {state.kind === "gacha" ? (
              <>
                <CatalogGachaCoreForm
                  current={state.gacha}
                  mode="edit"
                  onCancel={() => router.push(`/catalog/gachas/${gachaIdentifier(state.gacha)}`)}
                  onSubmit={submitCore}
                />
                <CatalogGachaRankPrizeManager
                  canManage={canManage}
                  gachaId={gachaIdentifier(state.gacha)}
                  heading="Rank"
                  presentationOnly={state.gacha.first_published_at !== null}
                  canImport={state.gacha.first_published_at === null && !state.gacha.is_archived}
                  canRemove={state.gacha.gacha_type === "standard" && state.gacha.first_published_at === null && !state.gacha.is_archived}
                  version={state.currentVersion}
                />
              </>
            ) : null}
            {mutationError ? (
              <CatalogApiErrorBoundary
                error={mutationError}
                retry={() => setMutationError(null)}
              />
            ) : null}
          </div>
        </ProtectedAdminRoute>
      </AdminShell>
    );
  }

  return (
    <AdminShell>
      <ProtectedAdminRoute permission="catalog.read">
        <div className="workspace">
          <CatalogBreadcrumb detail={gachaId ? title : undefined} section={section} />
          <AdminPageHeader
            description={
              state.kind === "version"
                ? "公開済みバージョンは参照専用です。抽選確率や公開操作は行いません。"
                : "現在公開中の内容と編集中の内容を分けて確認できます。"
            }
            eyebrow="ガチャ管理"
            title={title}
            action={
              canManage ? (
                <HeaderActions
                  currentGacha={currentGacha}
                  currentVersion={currentVersion}
                  disabled={busy}
                  onArchiveMaster={() => setConfirmMode("archive-master")}
                  onClone={() => currentVersion && cloneVersion(currentVersion)}
                  onDiscardVersion={() => setConfirmMode("discard-version")}
                  onEditVersion={() => setFormMode("edit-version")}
                  state={state.kind}
                />
              ) : undefined
            }
          />
          <CatalogSectionNavigation active="gachas" />
          {!gachaId ? (
            <form
              className="catalog-toolbar"
              onSubmit={(event) => {
                event.preventDefault();
                setCursorHistory([null]);
                setCursorIndex(0);
                setReload((value) => value + 1);
              }}
            >
              <label className="catalog-gacha-search">
                Gacha検索
                <input
                  maxLength={191}
                  onChange={(event) => setQuery(event.target.value)}
                  placeholder="Code、Slug、Category"
                  value={query}
                />
              </label>
              <label>
                公開ステータス
                <select className="admin-ui-control" value={status} onChange={(event) => { setStatus(event.target.value as typeof status); setCursorHistory([null]); setCursorIndex(0); }}>
                  <option value="published,draft">公開 + 下書き</option>
                  <option value="published">公開</option>
                  <option value="draft">下書き</option>
                  <option value="sales_paused">販売停止</option>
                  <option value="unpublished">非公開</option>
                  <option value="all">すべて</option>
                </select>
              </label>
              <label>ガチャ種別<select className="admin-ui-control" value={gachaType} onChange={(event) => { setGachaType(event.target.value as typeof gachaType); setCursorHistory([null]); setCursorIndex(0); }}>
                <option value="all">すべて</option>
                <option value="standard">通常ガチャ</option>
                <option value="signup_once">新規登録限定ガチャ</option>
                <option value="login_daily">ログインガチャ</option>
              </select></label>
              <button className="secondary-button" type="submit">
                検索
              </button>
            </form>
          ) : null}
          {state.kind === "loading" ? <LoadingState /> : null}
          {state.kind === "error" ? (
            <CatalogApiErrorBoundary
              error={state.error}
              retry={() => setReload((value) => value + 1)}
            />
          ) : null}
          {mutationError && [409, 412].includes(mutationError.status) ? (
            <CatalogConflictBoundary
              onReload={() => {
                setMutationError(null);
                setReload((value) => value + 1);
              }}
            />
          ) : null}
          {mutationError && ![409, 412].includes(mutationError.status) ? (
            <CatalogApiErrorBoundary
              error={mutationError}
              retry={() => setMutationError(null)}
            />
          ) : null}
          {state.kind === "list" ? (
            <GachaList
              canGoBack={cursorIndex > 0}
              items={state.items}
              nextCursor={state.nextCursor}
              onBack={() => setCursorIndex((value) => Math.max(0, value - 1))}
              onNext={() => {
                if (!state.nextCursor) return;
                setCursorHistory((history) => [
                  ...history.slice(0, cursorIndex + 1),
                  state.nextCursor,
                ]);
                setCursorIndex((value) => value + 1);
              }}
            />
          ) : null}
          {state.kind === "gacha" ? (
            <GachaDetail
              canManage={canManage}
              canGoBack={versionCursorIndex > 0}
              gacha={state.gacha}
              publishedVersion={state.publishedVersion}
              nextCursor={state.versionsNextCursor}
              onBack={() =>
                setVersionCursorIndex((value) => Math.max(0, value - 1))
              }
              onClone={cloneVersion}
              onNext={() => {
                if (!state.versionsNextCursor) return;
                setVersionCursorHistory((history) => [
                  ...history.slice(0, versionCursorIndex + 1),
                  state.versionsNextCursor,
                ]);
                setVersionCursorIndex((value) => value + 1);
              }}
              versions={state.versions}
            />
          ) : null}
          {state.kind === "version" ? (
            <VersionDetail version={state.version} />
          ) : null}
          {formMode === "create-version" || formMode === "edit-version" ? (
            <CatalogGachaVersionForm
              current={formMode === "edit-version" ? currentVersion ?? undefined : undefined}
              mode={formMode === "create-version" ? "create" : "edit"}
              onCancel={() => setFormMode(null)}
              onSubmit={submitVersion}
            />
          ) : null}
          {confirmMode && currentGacha ? (
            <CatalogConfirmationDialog
              busy={busy}
              name={
                confirmMode === "archive-master"
                  ? currentGacha.code
                  : `バージョン ${currentVersion?.version_number ?? ""}`
              }
              onCancel={() => setConfirmMode(null)}
              onConfirm={confirmArchive}
            />
          ) : null}
        </div>
      </ProtectedAdminRoute>
    </AdminShell>
  );
}

function HeaderActions({
  currentGacha,
  currentVersion,
  disabled,
  onArchiveMaster,
  onClone,
  onDiscardVersion,
  onEditVersion,
  state,
}: {
  currentGacha: AdminCatalogGacha | null;
  currentVersion: AdminCatalogGachaVersion | null;
  disabled: boolean;
  onArchiveMaster: () => void;
  onClone: () => void;
  onDiscardVersion: () => void;
  onEditVersion: () => void;
  state: ViewState["kind"];
}) {
  if (state === "list") {
    return (
      <Link className="primary-button" href="/catalog/gachas/new">
        <Plus size={16} aria-hidden="true" />
        ガチャ登録
      </Link>
    );
  }
  if (!currentGacha || currentGacha.is_archived) return undefined;
  if (state === "gacha") {
    return (
      <div className="catalog-header-actions">
        <Link className="secondary-button" href={`/gachas/${gachaIdentifier(currentGacha)}/edit`}>
          <Pencil size={16} aria-hidden="true" />
          基本情報を編集
        </Link>
        <button className="danger-button" onClick={onArchiveMaster} type="button">
          <Archive size={16} aria-hidden="true" />
          アーカイブ
        </button>
      </div>
    );
  }
  if (!currentVersion) return undefined;
  const mutable = isEditableGachaVersion(currentVersion);
  return (
    <div className="catalog-header-actions">
      {mutable ? (
        <button className="secondary-button" onClick={onEditVersion} type="button">
          <Pencil size={16} aria-hidden="true" />
          下書きを編集
        </button>
      ) : null}
      <button className="secondary-button" disabled={disabled} onClick={onClone} type="button">
        <Copy size={16} aria-hidden="true" />
        編集用データを作成
      </button>
      {mutable ? (
        <button className="danger-button" onClick={onDiscardVersion} type="button">
          <Archive size={16} aria-hidden="true" />
          下書きを破棄
        </button>
      ) : null}
    </div>
  );
}

function GachaList({
  canGoBack,
  items,
  nextCursor,
  onBack,
  onNext,
}: {
  canGoBack: boolean;
  items: AdminCatalogGacha[];
  nextCursor: string | null;
  onBack: () => void;
  onNext: () => void;
}) {
  if (items.length === 0) {
    return (
      <section className="catalog-state">
        <Database size={28} aria-hidden="true" />
        <h2>該当するGachaはありません</h2>
        <p>検索条件を変更してください。</p>
      </section>
    );
  }
  return (
    <>
      <div className="catalog-table-wrap">
        <table className="catalog-table catalog-gacha-list-table">
          <thead>
            <tr>
              <th>ID</th>
              <th>ガチャ名</th>
              <th>種別</th>
              <th>会員ランク条件</th>
              <th>購入条件</th>
              <th>サムネイル画像</th>
              <th>消費ポイント</th>
              <th>公開ステータス</th>
              <th>履歴</th>
              <th>詳細</th>
              <th>コピー</th>
            </tr>
          </thead>
          <tbody>
            {items.map((gacha) => (
              <tr key={gacha.id}>
                <td>
                  <code>{gacha.public_code ?? "未発行"}</code>
                </td>
                <td><strong>{gacha.current_version?.title ?? "未設定"}</strong></td>
                <td>{gachaTypeLabels[gacha.gacha_type ?? "standard"]}</td>
                <td>{memberRankConditionLabel(gacha.current_version)}</td>
                <td>{purchaseConditionLabel(gacha.current_version)}</td>
                <td><PublicAssetPreview asset={gacha.current_version?.presentation_asset ?? null} /></td>
                <td>{gacha.current_version?.price_points.toLocaleString() ?? "-"}</td>
                <td>{publicationStatusLabel(gacha.publication_status)}</td>
                <td>
                  <Link
                    aria-label={`${gacha.current_version?.title ?? gacha.code}の履歴`}
                    className="table-link"
                    href={`/catalog/gachas/${gachaIdentifier(gacha)}/history`}
                  >
                    履歴
                  </Link>
                </td>
                <td>
                  <Link
                    aria-label={`${gacha.current_version?.title ?? gacha.code}の詳細`}
                    className="table-link"
                    href={`/catalog/gachas/${gachaIdentifier(gacha)}`}
                  >
                    詳細
                  </Link>
                </td>
                <td>{(["draft", "published", "sales_paused"].includes(gacha.publication_status ?? "")
                  || (gacha.publication_status === "unpublished" && gacha.current_version?.purchase_right_unit_amount != null))
                  ? <Link className="table-link" href={`/catalog/gachas/${gachaIdentifier(gacha)}/copy`}>コピー</Link> : "-"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <CursorPagination
        canGoBack={canGoBack}
        canGoNext={nextCursor !== null}
        onBack={onBack}
        onNext={onNext}
      />
    </>
  );
}

function PurchaseRightStatus({ id }: { id: string }) {
  const client = useMemo(() => new AdminApiClient(), []);
  const { hasPermission } = usePermissions();
  const [remainingOnly, setRemainingOnly] = useState(false);
  const [page, setPage] = useState(1);
  const [result, setResult] = useState<AdminGachaPurchaseRights | null>(null);
  const [error, setError] = useState("");
  const [exporting, setExporting] = useState(false);
  const [job, setJob] = useState<AdminReportingExportJobStatus | null>(null);
  const jobRequest = useRef<{ remainingOnly: boolean; key: string } | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    void client.listGachaPurchaseRights(id, page, remainingOnly, controller.signal)
      .then((response) => { if (!controller.signal.aborted) setResult(response); })
      .catch(() => { if (!controller.signal.aborted) setError("権利の状況を取得できませんでした。"); });
    return () => controller.abort();
  }, [client, id, page, remainingOnly]);
  function showPage(nextPage: number, nextRemainingOnly = remainingOnly) {
    if (nextRemainingOnly !== remainingOnly) {
      setJob(null);
      jobRequest.current = null;
    }
    setError("");
    setResult(null);
    setRemainingOnly(nextRemainingOnly);
    setPage(nextPage);
  }
  async function exportCsv() {
    setExporting(true);
    setError("");
    try {
      let blob: Blob;
      try {
        blob = await client.exportGachaPurchaseRights(id, remainingOnly);
      } catch (problem) {
        if (!(problem instanceof AdminApiError) || problem.code !== "EXPORT_ASYNC_REQUIRED") throw problem;
        if (!jobRequest.current || jobRequest.current.remainingOnly !== remainingOnly) {
          jobRequest.current = { remainingOnly, key: crypto.randomUUID() };
        }
        setJob(await client.queueGachaPurchaseRights(id, remainingOnly, jobRequest.current.key));
        jobRequest.current = null;
        return;
      }
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = "gacha-purchase-rights.csv";
      anchor.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch {
      setError("CSVを出力できませんでした。");
    } finally {
      setExporting(false);
    }
  }
  async function checkExport() {
    if (!job) return;
    setExporting(true);
    setError("");
    try {
      const current = await client.reportingExportJob(job.export_job_id);
      setJob(current);
      if (current.status === "completed") window.location.assign(await client.reportingExportDownload(current.export_job_id));
    } catch {
      setError("CSVの状態を確認できませんでした。");
    } finally {
      setExporting(false);
    }
  }
  return <section className="catalog-detail" aria-label="権利の状況">
    <h2>権利の状況</h2>
    <label><input type="checkbox" checked={remainingOnly} disabled={exporting} onChange={(event) => showPage(1, event.target.checked)} />残り1回以上の会員のみ</label>
    {hasPermission("reporting.financial.export") && <button type="button" onClick={exportCsv} disabled={exporting}>CSV出力</button>}
    {job && <div role="status">
      {{ queued: "CSVを受け付けました。", processing: "CSVを作成中です。", completed: "CSVを作成しました。", failed: "CSVの作成に失敗しました。", expired: "CSVの有効期限が切れました。" }[job.status]}
      {["queued", "processing", "completed"].includes(job.status) && <button type="button" onClick={checkExport} disabled={exporting}>状態確認・ダウンロード</button>}
    </div>}
    {error && <p role="alert">{error}</p>}
    {result === null ? !error && <p role="status">読み込み中</p> : result.data.length === 0 ? <p>対象の会員はいません。</p> :
      <table><thead><tr>{["会員ID", "対象購入額（円）", "得た回数", "引いた回数", "残りの回数"].map((title) => <th key={title}>{title}</th>)}</tr></thead>
        <tbody>{result.data.map((row) => <tr key={row.user_id}><td>{row.user_id}</td><td>{row.counted_amount}</td><td>{row.earned_count}</td><td>{row.used_count}</td><td>{row.remaining_count}</td></tr>)}</tbody></table>}
    <button type="button" disabled={page === 1} onClick={() => showPage(page - 1)}>前へ</button>
    <button type="button" disabled={!result?.has_more} onClick={() => showPage(page + 1)}>次へ</button>
  </section>;
}

function GachaDetail({
  canManage,
  canGoBack,
  gacha,
  nextCursor,
  onBack,
  onClone,
  onNext,
  publishedVersion,
  versions,
}: {
  canManage: boolean;
  canGoBack: boolean;
  gacha: AdminCatalogGacha;
  nextCursor: string | null;
  onBack: () => void;
  onClone: (version: AdminCatalogGachaVersion) => void;
  onNext: () => void;
  publishedVersion: AdminCatalogGachaVersion | null;
  versions: AdminCatalogGachaVersion[];
}) {
  const { hasPermission } = usePermissions();
  const editableDraft = versions
    .filter(isEditableGachaVersion)
    .sort((left, right) => right.version_number - left.version_number)[0] ?? null;

  return (
    <>
      <section className="catalog-detail catalog-gacha-detail">
        <header className="catalog-detail-title-row">
          <h2>{gacha.current_version?.title ?? gacha.code}</h2>
          <nav aria-label="ガチャ設計">
            <Link className="secondary-button" href={`/catalog/gachas/${gachaIdentifier(gacha)}/profit-simulation`}>利益シミュレーション</Link>
            <Link className="secondary-button" href={`/catalog/gachas/${gachaIdentifier(gacha)}/product-design-planner`}>商品設計プランナー</Link>
          </nav>
        </header>
        <PublicAssetPreview asset={gacha.current_version?.presentation_asset ?? null} />
        <dl>
          <Detail label="公開ID" value={gacha.public_code ?? "未発行"} />
          <Detail label="ガチャタイトル" value={gacha.current_version?.title ?? "未設定"} />
          <Detail label="カテゴリ" value={gacha.category?.name ?? "なし"} />
          <Detail label="タグ" value={gacha.tags.map((tag) => tag.name).join(", ") || "なし"} />
          <Detail label="消費ポイント" value={gacha.current_version?.price_points.toLocaleString() ?? "未設定"} />
          <Detail label="総口数" value={gacha.current_version?.total_count?.toLocaleString() ?? "設定なし"} />
          <Detail label="1日規定回数" value={dailyLimitLabel(gacha.current_version?.daily_draw_limit)} />
          <Detail label="状態" value={publicationStatusLabel(gacha.publication_status)} />
          <Detail label="対象ユーザー" value={audienceLabel(gacha.current_version?.audience_code)} />
          <Detail label="会員ランク条件" value={memberRankConditionLabel(gacha.current_version)} />
          <Detail label="購入条件" value={purchaseConditionLabel(gacha.current_version)} />
          {gacha.current_version?.audience_code === "first_time_users" ? <Detail label="初回ユーザー期間" value={`${gacha.current_version.first_time_eligible_days ?? 7}日（24時間単位）`} /> : null}
          <Detail label="許可抽選回数" value={(gacha.current_version?.allowed_draw_counts ?? [1, 5, 10]).join(" / ")} />
          <Detail label="開始日時" value={gacha.current_version?.publish_start_at ?? "未設定"} />
          <Detail label="終了日時" value={gacha.current_version?.publish_end_at ?? "無期限"} />
          <Detail label="説明" value={gacha.current_version?.description ?? "未設定"} />
          <Detail label="注意事項" value={gacha.current_version?.notices ?? "未設定"} />
        </dl>
      </section>
      {gacha.first_published_at && gacha.current_version?.purchase_right_unit_amount != null && hasPermission("reporting.financial.read") &&
        <PurchaseRightStatus key={gacha.id} id={gacha.id} />}
      {publishedVersion ? (
        <CatalogGachaRankPrizeManager
          canManage={canManage}
          gachaId={gachaIdentifier(gacha)}
          heading="現在公開中の景品ラインナップ"
          presentationOnly
          version={publishedVersion}
          versionLabel={`公開済み バージョン ${publishedVersion.version_number}`}
        />
      ) : (
        <section className="catalog-rank-prize-section">
          <h2>現在公開中の景品ラインナップ</h2>
          <p className="catalog-version-empty">現在公開中の内容はありません。</p>
        </section>
      )}
      <CatalogGachaQaGuaranteeManager gachaId={gachaIdentifier(gacha)} />
      {editableDraft ? (
        <CatalogGachaRankPrizeManager
          canManage={canManage}
          gachaId={gachaIdentifier(gacha)}
          heading="編集中のランク／景品"
          canImport={gacha.first_published_at === null && !gacha.is_archived}
          canRemove={gacha.gacha_type === "standard" && gacha.first_published_at === null && !gacha.is_archived}
          version={editableDraft}
          versionLabel={`下書き バージョン ${editableDraft.version_number}`}
        />
      ) : null}
      <section className="catalog-version-section">
        <header>
          <div>
            <span className="eyebrow">変更履歴</span>
            <h2>バージョン履歴</h2>
          </div>
        </header>
        {versions.length === 0 ? (
          <p className="catalog-version-empty">変更履歴はありません。</p>
        ) : (
          <div className="catalog-table-wrap">
            <table className="catalog-table">
              <thead>
                <tr>
                  <th>バージョン</th>
                  <th>タイトル</th>
                  <th>状態</th>
                  <th>消費ポイント／口数</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                {versions.map((version) => (
                  <tr key={version.id}>
                    <td>v{version.version_number}</td>
                    <td>{version.title}</td>
                    <td>{versionStatusLabel(version)}</td>
                    <td>
                      {version.price_points.toLocaleString()} /{" "}
                      {version.total_count.toLocaleString()}
                    </td>
                    <td>
                      <div className="catalog-table-actions">
                        <Link
                          className="table-link"
                          href={`/catalog/gachas/${gachaIdentifier(gacha)}/versions/${version.id}`}
                        >
                          詳細
                        </Link>
                        <button
                          className="icon-button"
                          onClick={() => onClone(version)}
                          aria-label={`バージョン ${version.version_number}から編集用データを作成`}
                          title="編集用データを作成"
                          type="button"
                        >
                          <Copy size={16} aria-hidden="true" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <CursorPagination
          canGoBack={canGoBack}
          canGoNext={nextCursor !== null}
          onBack={onBack}
          onNext={onNext}
        />
      </section>
    </>
  );
}

function gachaIdentifier(gacha: AdminCatalogGacha): string {
  return gacha.public_code ?? gacha.id;
}

function requireCoreVersionRevision(gacha: AdminCatalogGacha | null): number {
  const revision = gacha?.current_version?.revision;
  if (!Number.isSafeInteger(revision) || (revision ?? 0) < 1) {
    throw new Error("The editable Gacha version revision is unavailable.");
  }
  return revision!;
}

function publicationStatusLabel(status?: AdminCatalogGacha["publication_status"]): string {
  return ({ draft: "下書き", published: "公開", scheduled: "予約公開", sales_paused: "販売停止", unpublished: "非公開" } as const)[status ?? "draft"];
}

function audienceLabel(code?: string): string {
  return ({ all_users: "すべてのユーザー", first_time_users: "初回ユーザー", line_users: "LINEユーザー" } as Record<string, string>)[code ?? "all_users"] ?? "未設定";
}

function dailyLimitLabel(limit?: number): string {
  return limit === undefined ? "未設定" : limit === 0 ? "無制限" : `${limit.toLocaleString()}回`;
}

function VersionDetail({ version }: { version: AdminCatalogGachaVersion }) {
  return (
    <div className="catalog-gacha-version-layout">
      <section className="catalog-detail catalog-gacha-detail">
        <dl>
          <Detail label="公開ID" value={version.id} />
          <Detail label="バージョン" value={String(version.version_number)} />
          <Detail label="状態" value={versionStatusLabel(version)} />
          <Detail label="タイトル" value={version.title} />
          <Detail label="説明" value={version.description ?? "未設定"} />
          <Detail label="注意事項" value={version.notices ?? "未設定"} />
          <Detail label="消費ポイント" value={version.price_points.toLocaleString()} />
          <Detail label="販売口数" value={version.total_count.toLocaleString()} />
          <Detail label="公開開始" value={version.publish_start_at} />
          <Detail label="公開終了" value={version.publish_end_at ?? "無期限"} />
          <Detail
            label="表示素材"
            value={version.presentation_asset?.alt_text ?? "未設定"}
          />
          <Detail
            label="景品"
            value={version.prizes
              .map(
                (item) =>
                  `${item.prize.rank.code} ${item.prize.name} × ${item.initial_inventory}`,
              )
              .join(" / ")}
          />
          <Detail label="リビジョン" value={String(version.revision)} />
        </dl>
      </section>
    </div>
  );
}

function Detail({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt>{label}</dt>
      <dd>{value}</dd>
    </div>
  );
}

function LoadingState() {
  return (
    <section className="catalog-state" role="status">
      <LoaderCircle className="spin" size={28} aria-hidden="true" />
      <h2>読み込んでいます</h2>
    </section>
  );
}

async function loadState(
  client: AdminApiClient,
  query: AdminCatalogQuery,
  signal: AbortSignal,
  gachaId?: string,
  versionId?: string,
  versionCursor?: string | null,
): Promise<ViewState> {
  if (!gachaId) {
    const response = await client.listCatalogGachas(query, signal);
    return { kind: "list", items: response.items, nextCursor: response.next_cursor };
  }
  const gacha = (await client.getCatalogGacha(gachaId, signal)).data;
  if (gacha.gacha_type && gacha.gacha_type !== "standard") {
    return { kind: "gacha", gacha, currentVersion: null, publishedVersion: null, versions: [], versionsNextCursor: null };
  }
  if (versionId) {
    const version = (
      await client.getCatalogGachaVersion(gachaId, versionId, signal)
    ).data;
    return { kind: "version", gacha, version: standardGachaVersion(version) };
  }
  const versions = await client.listCatalogGachaVersions(
    gachaId,
    {
      archive: "all",
      cursor: versionCursor ?? undefined,
      direction: "desc",
      limit: 20,
      status: "all",
    },
    signal,
  );
  const currentVersion = gacha.current_version
    ? (await client.getCatalogGachaVersion(gachaId, gacha.current_version.id, signal)).data
    : null;
  const publishedVersion = gacha.published_version
    ? (await client.getCatalogGachaVersion(
        gachaId,
        gacha.published_version.id,
        signal,
      )).data
    : null;
  return {
    kind: "gacha",
    gacha,
    currentVersion: currentVersion === null ? null : standardGachaVersion(currentVersion),
    publishedVersion: publishedVersion === null ? null : standardGachaVersion(publishedVersion),
    versions: versions.items.map(standardGachaVersion),
    versionsNextCursor: versions.next_cursor,
  };
}

function normalizeError(cause: unknown): AdminApiError {
  return cause instanceof AdminApiError
    ? cause
    : new AdminApiError(0, "NETWORK_ERROR", null, null, true);
}

export function isEditableGachaVersion(
  version: Pick<AdminCatalogGachaVersion, "status" | "is_archived">,
): boolean {
  return version.status === "draft" && !version.is_archived;
}

function versionStatusLabel(
  version: Pick<AdminCatalogGachaVersion, "status" | "is_archived">,
): string {
  if (version.is_archived) return "アーカイブ";
  return version.status === "published" ? "公開済み" : "下書き";
}
