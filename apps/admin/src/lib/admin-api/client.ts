import type { LineDeliveryInput, LineDeliveryList, LineDeliveryDetail, LineDeliveryPreviewInput, LineDeliveryPreview, LineDeliveryDefaults, LineDeliveryDefaultsInput, LineDeliveryRevision, LineDeliveryResend, LineDeliveryResult, LineQuotaState, LineQuotaBaseline, LineQuotaHalt, LineMediaIntentInput, LineMediaIntent, LineMediaAsset } from "./generated";
import type { LineAutomatedCollection, LineAutomatedInput, LineAutomatedSetting, LineBot, LineBotCollection, LineBotInput, LineBotUpdate, LineLoginSetting, LineLoginSettingInput } from "./generated";
import type { AdminShippingMinimumPointSettingResponse, AdminShippingMinimumPointSettingUpdate, AdminShippingMinimumPointSettingMutationResult } from "./generated";
import {
  ADMIN_API_BASE_PATH,
  GAME_ROUTES,
  type GameOperations,
  type AdminNotionStatus,
  type AdminNotionSyncRun,
  type AdminNotionSyncCollection,
  type AdminInventoryCardCollection,
  type AdminInventoryCardDetail,
  type AdminInventoryUnlinkedCollection,
  type AdminBannerImportInput,
  type AdminBannerImportJob,
  type AdminBannerImportCollection,
  type AdminGachaDraftPrizeRemove,
  type AdminGachaDraftPrizeRemovalResult,
  type AdminPrizeImportInput,
  type AdminPrizeImportApplyInput,
  type AdminPrizeImportPlan,
  type AdminPrizeImportResult,
  type AdminPrizeImportHistory,
  type AdminPrizeImportValidation,
  type AdminAgencyUserAggregate,
  type AdminAgencySalesAggregate,
  type AdminEffectivePermissions,
  type AdminDashboardDailyPoints,
  type AdminDashboardDailySales,
  type AdminDashboardMonthlyPoints,
  type AdminDashboardMonthlySales,
  type AdminDashboardReversalHistory,
  type AdminCatalogCategory,
  type AdminCatalogCategoryCreate,
  type AdminCatalogCategoryUpdate,
  type AdminCatalogCollection,
  type AdminCatalogDetail,
  type AdminCatalogDirection,
  type AdminCatalogGacha,
  type AdminGachaType,
  type AdminGachaComposition,
  type AdminGachaCompositionSave,
  type AdminGachaCompositionUpdate,
  type AdminLoginInventoryUpdate,
  type AdminPrizeExternalIdUpdate,
  type AdminCatalogGachaCoreCreate,
  type AdminCatalogGachaCreate,
  type AdminCatalogGachaUpdate,
  type AdminCatalogGachaVersionRepresentation,
  type AdminCatalogGachaVersionCreate,
  type AdminCatalogGachaVersionUpdate,
  type AdminCatalogProbabilityEntriesReplace,
  type AdminCatalogProbabilityVersion,
  type AdminCatalogPresentationAsset,
  type AdminCatalogPresentationAssetCreate,
  type AdminCatalogPresentationAssetUpdate,
  type AdminCatalogPrize,
  type AdminCatalogRank,
  type AdminCatalogRankCreate,
  type AdminCatalogRankReorder,
  type AdminCatalogRankReorderResult,
  type AdminCatalogRankUpdate,
  type AdminRankEffect,
  type AdminRankEffectCreate,
  type AdminRankEffectUpdate,
  type AdminCatalogTag,
  type AdminCatalogTagCreate,
  type AdminCatalogTagUpdate,
  type AdminCatalogMutationResult,
  type AdminCatalogVisibility,
  type AdminContentCollection,
  type AdminContentDetail,
  type AdminContentNoticeCreate,
  type AdminContentPreview,
  type AdminContentVersion,
  type AdminContentVersionInput,
  type AdminContactCollection,
  type AdminContactDetail,
  type AdminContactReplyInput,
  type AdminContactReplyResult,
  type AdminContactStatus,
  type AdminContactStatusResult,
  type AdminContactStatusUpdate,
  type AdminGachaProbabilitySelection,
  type AdminGachaProbabilitySelectionRequest,
  type AdminGachaPublishPreflight,
  type AdminGachaPublishPreflightRequest,
  type AdminGachaPublishState,
  type AdminGachaImmediatePublish,
  type AdminGachaImmediatePublishRequest,
  type AdminGachaUsageHistoryCollection,
  type AdminGachaPurchaseRights,
  type AdminReportingExportJobStatus,
  type AdminGachaUsageHistoryDetailResponse,
  type AdminGachaThumbnailUpload,
  type AdminGachaRankCollection,
  type AdminGachaRankMutationResult,
  type AdminGachaRankVideoSet,
  type AdminGachaRankVideosSet,
  type AdminGachaRankVideoUnset,
  type AdminGachaVersionPrizeCollection,
  type AdminGachaVersionPrizeCreate,
  type AdminGachaVersionPrizeUpdate,
  type AdminGachaPublishSchedule,
  type AdminGachaPublishScheduleCancelRequest,
  type AdminGachaPublishSchedulePreflight,
  type AdminGachaPublishScheduleRequest,
  type AdminGachaPublishedProbabilityCandidate,
  type AdminGachaSalesPauseRequest,
  type AdminGachaSalesPreflight,
  type AdminGachaSalesResumeRequest,
  type AdminGachaSalesState,
  type AdminGachaUnpublishPreflight,
  type AdminGachaUnpublishRequest,
  type AdminGachaUnpublishState,
  type AdminLoginRequest,
  type AdminLoginResult,
  type AdminInvitationAcceptanceRequest,
  type AdminAuthenticationPolicyResponse,
  type AdminAuthenticationPolicyUpdate,
  type AdminAuthenticationPolicyMutationResult,
  type AdminBannerAssetMutationResult,
  type AdminBannerAssetUpload,
  type AdminBannerCategoryCollection,
  type AdminBannerCategoryCreate,
  type AdminBannerCategoryMutationResult,
  type AdminPageCategoryCollection,
  type AdminPageCategoryCreate,
  type AdminPageCategoryMutationResult,
  type AdminManagedPage,
  type AdminManagedPageCollection,
  type AdminManagedPageInput,
  type AdminManagedPageMutationResult,
  type AdminManagedPagePreview,
  type AdminManagedPagePreviewInput,
  type AdminMailTemplate,
  type AdminMailTemplateCollection,
  type AdminMailTemplateMutationResult,
  type AdminMailTemplatePreview,
  type AdminMailTemplatePreviewInput,
  type AdminMailTemplateUpdate,
  type MailTemplateKey,
  type AdminAccountCreate,
  type AdminAccountCreateResponse,
  type AdminEnrollmentResult,
  type AdminLineMessagingMutationResult,
  type AdminLineMessagingPreview,
  type AdminLineMessagingPreviewRequest,
  type AdminLineMessagingSettingResponse,
  type AdminLineMessagingSettingUpdate,
  type AdminLimitedBonusCampaignCollection,
  type AdminLimitedBonusCampaignInput,
  type AdminLimitedBonusCampaignMutationResult,
  type AdminReferralPointSettingMutationResult,
  type AdminGachaNoticeDefaultsMutationResult,
  type AdminGachaNoticeDefaultsResponse,
  type AdminGachaNoticeDefaultsUpdate,
  type AdminReferralPointSettingResponse,
  type AdminReferralPointSettingUpdate,
  type AdminPointPurchasePlanCollection,
  type AdminPointPurchasePlanInput,
  type AdminPointPurchasePlanMutationResult,
  type AdminPointPurchasePlanResponse,
  type AdminPointPurchasePlanUpdate,
  type AdminPaymentCollection,
  type AdminPaymentMethod,
  type AdminPaymentStatus,
  type AdminMfaVerifyRequest,
  type AdminManagedBanner,
  type AdminManagedBannerCollection,
  type AdminManagedBannerCreate,
  type AdminManagedBannerDeleteResult,
  type AdminManagedBannerMutationResult,
  type AdminManagedBannerUpdate,
  type AdminQaMutationResult,
  type AdminQaGachaGuaranteeAssignment,
  type AdminQaGachaGuaranteeCollection,
  type AdminQaGachaGuaranteeSave,
  type AdminQaPlanCollection,
  type AdminQaPlanCreate,
  type AdminQaPlanDetail,
  type AdminQaPlanUpdate,
  type AdminQaPreflight,
  type AdminQaTestUser,
  type AdminQaTestUserCollection,
  type AdminQaTestUserModeEnvelope,
  type AdminQaTestUserSave,
  type AdminReauthenticationRequest,
  type AdminReauthenticationResponse,
  type AdminSession,
  type AdminShippingRequestCollection,
  type AdminB2ShippingExport,
  type AdminB2ShippingWarning,
  type AdminShippingRequestDetail,
  type AdminShippingStatus,
  type AdminShippingTransition,
  type AdminUserCollection,
  type AdminUserDetailResponse,
  type AdminUserStateMutationResult,
  type AdminUserStateUpdate,
  type AdminUserGachaHistoryCollection,
  type AdminUserReferralHistoryCollection,
  type AdminUserPrizeCollection,
  type AdminUserPrizeDetailResponse,
  type AdminUserPrizeStatus,
  type AdminUserTagAssignmentChange,
  type AdminAgencyCollection,
  type AdminAgencyResponse,
  type AdminAgencyDraft,
  type AdminAgencyCreate,
  type AdminAgencyUpdate,
  type AdminAgencyRevision,
  type AdminAgencyCredential,
  type AdminAgencyMutationResult,
  type AdminUserTagCollection,
  type AdminUserTagInput,
  type AdminUserTagMutationResult,
  type AdminUserTagSetMutationResult,
  type AdminUserTagSetResponse,
  type AdminUserTagUpdate,
  type AdminPointAdjustmentMutationResult,
  type AdminPointAdjustmentRequest,
  type ProblemDetails,
  type RecoveryCodes,
  type StatusResponse,
  type TotpConfirmation,
  type TotpEnrollment,
  type WebauthnOptions,
  type WebauthnOptionsRequest,
  type WebauthnRegistration,
} from "./generated";

export type PageSearchParams = Record<string, string | string[] | undefined>;

export function initialListFilter<T extends string>(
  value: string | string[] | undefined,
  allowed: readonly T[],
  fallback: T,
): T {
  const candidate = Array.isArray(value) ? value[0] : value;
  return candidate && allowed.includes(candidate as T)
    ? candidate as T
    : fallback;
}

export const ADMIN_PAYMENT_STATUS_FILTERS = [
  "all",
  "created",
  "requires_action",
  "processing",
  "succeeded",
  "failed",
  "canceled",
  "expired",
] as const;

export const ADMIN_PAYMENT_METHOD_FILTERS = [
  "all",
  "credit_card",
  "paypay",
  "konbini",
  "virtual_account",
  "netridecash",
  "paidy",
] as const;

export type AdminPaymentStatusFilter = typeof ADMIN_PAYMENT_STATUS_FILTERS[number];
export type AdminPaymentMethodFilter = typeof ADMIN_PAYMENT_METHOD_FILTERS[number];

export const ADMIN_USER_STATUS_FILTERS = [
  "all",
  "pending_verification",
  "verification_failed",
  "active",
  "restricted",
  "suspended",
  "closed",
  "anonymized",
] as const;

export type AdminUserStatusFilter = typeof ADMIN_USER_STATUS_FILTERS[number];

export const ADMIN_SHIPPING_STATUS_FILTERS = [
  "all",
  "requested",
  "packing",
  "shipped",
  "delivered",
  "hold",
  "return_requested",
  "returned",
  "canceled",
] as const;

export type AdminShippingStatusFilter = typeof ADMIN_SHIPPING_STATUS_FILTERS[number];

export interface AdminUserQuery {
  email?: string;
  phone?: string;
  user_name?: string;
  member_rank?: import("./generated").AdminMemberRankCode;
  transferred?: boolean;
  cursor?: string;
  date_from?: string;
  date_to?: string;
  status?: AdminUserStatusFilter;
  user_id?: string;
}

const ADMIN_CSRF_COOKIE = "__Host-oripa_admin_xsrf";
const REQUEST_TIMEOUT_MS = 10_000;

type FetchImplementation = typeof fetch;

interface RequestOptions {
  responseFormat?: "csv" | "binary";
  body?: unknown;
  idempotencyKey?: string;
  signal?: AbortSignal;
  transactionToken?: string;
}

export interface AdminCatalogQuery {
  gacha_type?: "all" | AdminGachaType;
  archive?: "all" | "active" | "archived";
  cursor?: string;
  direction?: AdminCatalogDirection;
  limit?: number;
  media_type?: "all" | "image" | "video";
  management_status?: "draft" | "published" | "published,draft" | "sales_paused" | "unpublished";
  q?: string;
  rank_id?: string;
  sort?: string;
  state?: "all" | "draft" | "active" | "disabled";
  status?: "all" | "active" | "inactive" | "draft" | "published";
  visibility?: AdminCatalogVisibility;
}

export interface AdminQaQuery {
  cursor?: string;
  limit?: number;
  q?: string;
  status?: "all" | "active" | "paused" | "completed" | "disabled";
}

export interface AdminContactQuery {
  cursor?: string;
  email?: string;
  status?: AdminContactStatus;
}

export interface AdminBannerQuery {
  external_id?: string;
  category_id?: string;
  cursor?: string;
  status?: "draft" | "published";
}

export interface AdminContentListQuery {
  cursor?: string;
  status?: "archived" | "draft" | "published" | "published,draft";
}

export interface AdminPointPurchasePlanQuery {
  cursor?: string;
  status?: "draft" | "published";
}

export interface AdminPaymentQuery {
  provider?: string;
  progress?: "notification_missing" | "review_required";
  from?: string;
  until?: string;
  cursor?: string;
  limit?: number;
  payment_method?: AdminPaymentMethod;
  status?: AdminPaymentStatus;
}

export interface AdminUserPrizeQuery {
  cursor?: string;
  gacha?: string;
  limit?: number;
  prize_name?: string;
  status?: AdminUserPrizeStatus;
  user?: string;
}

export interface AdminShippingQuery {
  cursor?: string;
  date_from?: string;
  date_to?: string;
  limit?: number;
  status?: AdminShippingStatus | "all";
}

export type AdminCatalogResource =
  | "categories"
  | "gachas"
  | "tags"
  | "ranks"
  | "rank-effects"
  | "prizes"
  | "presentation-assets";

type PrizeDisplayValues = { grade_label: string | null; display_name: string | null };
export interface PrizeDisplayPlan {
  plan_checksum: string;
  rows: { id: string; external_id: string; registered_name: string; before: PrizeDisplayValues; after: PrizeDisplayValues }[];
}

const invalidPurchaseReasons = {
  purchase_count_mode: ["COUNT_MODE_INVALID", "COUNT_ZERO_WITH_RIGHTS", "COUNT_LT_ONE_WITH_RIGHTS", "ZERO_COUNT_POSITIVE_AMOUNT"],
  purchase_amount_mode: ["AMOUNT_MODE_INVALID", "AMOUNT_WITH_RIGHTS", "ZERO_AMOUNT_POSITIVE_COUNT"],
  purchase_count_value: ["COUNT_REQUIRED", "COUNT_INVALID"],
  purchase_amount_value: ["AMOUNT_REQUIRED", "AMOUNT_INVALID"],
  purchase_right_unit_amount: ["UNIT_INVALID", "UNIT_TOO_LARGE", "UNIT_REQUIRED_FOR_CAP"],
  purchase_right_max_count: ["CAP_INVALID"],
  allowed_draw_counts: ["SINGLE_DRAW_REQUIRED"],
  gacha_type: ["STANDARD_ONLY"],
} as const;

const lockedPurchaseReasons = {
  purchase_count_mode: ["PURCHASE_CONDITIONS_LOCKED"],
  purchase_amount_mode: ["PURCHASE_CONDITIONS_LOCKED"],
  purchase_count_value: ["PURCHASE_CONDITIONS_LOCKED"],
  purchase_amount_value: ["PURCHASE_CONDITIONS_LOCKED"],
  purchase_right_unit_amount: ["PURCHASE_CONDITIONS_LOCKED"],
  purchase_right_max_count: ["PURCHASE_CONDITIONS_LOCKED"],
  publish_end_at: ["END_TIME_LOCKED"],
  total_inventory: ["RESTOCK_CLOSED"],
  available_inventory: ["RESTOCK_CLOSED"],
} as const;

export type PurchaseField = keyof typeof invalidPurchaseReasons | keyof typeof lockedPurchaseReasons;
export type PurchaseReason = (typeof invalidPurchaseReasons)[keyof typeof invalidPurchaseReasons][number] | (typeof lockedPurchaseReasons)[keyof typeof lockedPurchaseReasons][number];
export type PurchaseIssue = { field: PurchaseField; reason: PurchaseReason };

export function purchaseIssues(status: number, code: string | undefined, errors: unknown): PurchaseIssue[] {
  const rules = status === 422 && code === "CATALOG_MUTATION_INVALID" ? invalidPurchaseReasons
    : status === 409 && code === "CATALOG_GACHA_POST_PUBLISH_FIELD_IMMUTABLE" ? lockedPurchaseReasons : null;
  if (!rules || !errors || typeof errors !== "object" || Array.isArray(errors)) return [];
  const issues: PurchaseIssue[] = [];
  for (const [field, allowed] of Object.entries(rules)) {
    const values = (errors as Record<string, unknown>)[field];
    if (!Array.isArray(values) || !values.every((value) => typeof value === "string")) continue;
    for (const reason of allowed) {
      if (values.includes(reason) && !issues.some((issue) => issue.reason === reason)) {
        issues.push({ field: field as PurchaseField, reason });
      }
    }
  }
  return issues;
}

export class AdminApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    readonly requestId: string | null,
    readonly retryAfter: number | null,
    readonly retryable: boolean,
    readonly csvValidation: AdminPrizeImportValidation | null = null,
    readonly errorCsv: string | null = null,
    readonly purchaseIssues: PurchaseIssue[] = [],
  ) {
    super(publicErrorMessage(status, code));
    this.name = "AdminApiError";
  }

  get isSessionExpired(): boolean {
    return this.status === 401;
  }

  get requiresFreshMfa(): boolean {
    return this.status === 403 && this.code === "FRESH_AUTHENTICATION_REQUIRED";
  }
}

export class AdminApiClient {
  game<K extends keyof GameOperations>(
    op: K, ids: GameOperations[K]["ids"], body: GameOperations[K]["input"], key?: string,
  ): Promise<GameOperations[K]["output"]> {
    const route = GAME_ROUTES[op];
    const path = route.path.replace(/\{(\w+)\}/gu, (_, name: string) => {
      const id = (ids as Record<string, string>)[name];
      if (!id || !/^[0-9a-f-]{36}$/iu.test(id)) throw new Error("Invalid game resource ID");
      return id;
    });
    if (!path.startsWith("/catalog/game-")) throw new Error("Invalid game resource");
    return this.request(route.method, path as `/catalog/${string}`, {
      body, idempotencyKey: route.write ? key ?? crypto.randomUUID() : undefined,
    });
  }

  getMemberRankSettings(signal?: AbortSignal): Promise<import("./generated").AdminMemberRankSettingsResponse> {
    return this.request("GET", "/settings/member-ranks", { signal });
  }

  updateMemberRankSettings(body: import("./generated").AdminMemberRankSettingsUpdate, idempotencyKey: string): Promise<import("./generated").AdminMemberRankSettingsMutation> {
    return this.request("PUT", "/settings/member-ranks", { body, idempotencyKey });
  }

  cancelMemberRankSettings(expectedRevision: number, idempotencyKey: string): Promise<import("./generated").AdminMemberRankSettingsMutation> {
    return this.request("DELETE", "/settings/member-ranks/scheduled", { body: { expected_revision: expectedRevision }, idempotencyKey });
  }

  getMemberRankSettingsHistory(beforeRevision?: number, signal?: AbortSignal): Promise<import("./generated").AdminMemberRankSettingsHistory> {
    const query = beforeRevision === undefined ? "" : "?before_revision=" + encodeURIComponent(beforeRevision);
    return this.request("GET", `/settings/member-ranks/revisions${query}`, { signal });
  }

  getPreRegistration(signal?: AbortSignal): Promise<import("./generated").AdminPreRegistrationResponse> {
    return this.request("GET", "/settings/pre-registration", { signal });
  }

  updatePreRegistration(body: import("./generated").AdminPreRegistrationUpdate, idempotencyKey: string): Promise<import("./generated").AdminPreRegistrationResponse> {
    return this.request("PUT", "/settings/pre-registration", { body, idempotencyKey });
  }

  previewPreRegistration(body: import("./generated").AdminPreRegistrationUpdate): Promise<{ affected_applicants: number }> {
    return this.request("POST", "/settings/pre-registration/preview", { body });
  }

  activatePreRegistration(expectedRevision: number, idempotencyKey: string): Promise<import("./generated").AdminPreRegistrationResponse> {
    return this.request("POST", "/settings/pre-registration/activate", { body: { expected_revision: expectedRevision }, idempotencyKey });
  }

  getUserPreRegistration(userId: string, signal?: AbortSignal): Promise<import("./generated").AdminUserPreRegistrationResponse> {
    return this.request("GET", `/users/${encodeURIComponent(userId)}/pre-registration`, { signal });
  }

  constructor(
    private readonly fetchImplementation: FetchImplementation = fetch,
    private readonly csrfToken: () => string | null = readAdminCsrfCookie,
  ) {}

  getSession(signal?: AbortSignal): Promise<AdminSession> {
    return this.request("GET", "/auth/session", { signal });
  }

  getPermissions(signal?: AbortSignal): Promise<AdminEffectivePermissions> {
    return this.request("GET", "/auth/permissions", { signal });
  }

  listAdminUsers(
    query: AdminUserQuery = {},
    signal?: AbortSignal,
  ): Promise<AdminUserCollection> {
    const parameters = new URLSearchParams({ limit: "50" });
    if (query.cursor) parameters.set("cursor", query.cursor);
    if (query.date_from) parameters.set("date_from", query.date_from);
    if (query.date_to) parameters.set("date_to", query.date_to);
    if (query.status) parameters.set("status", query.status);
    if (query.user_id) parameters.set("user_id", query.user_id);
    for (const key of ["email", "phone", "user_name"] as const) {
      const value = query[key]?.trim();
      if (value) parameters.set(key, value);
    }
    if (query.member_rank) parameters.set("member_rank", query.member_rank);
    if (query.transferred) parameters.set("transferred", "true");
    return this.request("GET", `/users?${parameters.toString()}`, { signal });
  }

  getAdminUser(
    userId: string,
    signal?: AbortSignal,
  ): Promise<AdminUserDetailResponse> {
    if (!isOpaqueId(userId)) {
      return Promise.reject(
        new AdminApiError(404, "ADMIN_USER_NOT_FOUND", null, null, false),
      );
    }
    return this.request("GET", `/users/${encodeURIComponent(userId)}`, { signal });
  }

  getMemberRankSummary(signal?: AbortSignal): Promise<import("./generated").AdminMemberRankSummaryResponse> {
    return this.request("GET", "/member-ranks/summary", { signal });
  }

  getMemberRankDiscrepancies(cursor?: string, signal?: AbortSignal): Promise<import("./generated").AdminMemberRankDiscrepancies> {
    return this.request("GET", `/member-ranks/discrepancies${cursor ? `?cursor=${encodeURIComponent(cursor)}` : ""}`, { signal });
  }

  updateMemberRankTransfer(userId: string, body: import("./generated").AdminMemberRankTransferWrite, key: string): Promise<import("./generated").AdminMemberRankTransferResponse> {
    return this.request("PUT", `/users/${encodeURIComponent(userId)}/member-rank-transfer`, { body, idempotencyKey: key });
  }

  getMemberRankTransferHistory(userId: string, cursor?: string, signal?: AbortSignal): Promise<import("./generated").AdminMemberRankTransferHistory> {
    const query = new URLSearchParams(cursor ? { cursor } : {});
    return this.request("GET", `/users/${encodeURIComponent(userId)}/member-rank-transfer?${query}`, { signal });
  }

  getMemberRankCompensationHistory(userId: string, cursor?: string, signal?: AbortSignal): Promise<import("./generated").AdminMemberRankCompensationHistory> {
    const query = new URLSearchParams(cursor ? { cursor } : {});
    return this.request("GET", `/users/${encodeURIComponent(userId)}/member-rank-compensation-history?${query}`, { signal });
  }

  listMemberRankManualChanges(filters: { cursor?: string; kind?: string; date_from?: string; date_to?: string } = {}, signal?: AbortSignal): Promise<import("./generated").AdminMemberRankHistoryCollection> {
    const query = new URLSearchParams({ limit: "20" });
    for (const [key, value] of Object.entries(filters)) if (value) query.set(key, value);
    return this.request("GET", `/member-ranks/manual-changes?${query}`, { signal });
  }

  getMemberRankHistory(userId: string, history: "rank" | "points", cursor?: string, signal?: AbortSignal): Promise<import("./generated").AdminMemberRankHistoryCollection> {
    const query = new URLSearchParams({ history, limit: "20" });
    if (cursor) query.set("cursor", cursor);
    return this.request("GET", `/users/${encodeURIComponent(userId)}/member-rank-history?${query}`, { signal });
  }

  previewMemberRank(userId: string, operation: "rank" | "points", input: Omit<import("./generated").AdminMemberRankWrite, "expected_revision" | "preview_token" | "confirmed_transfer_id"> | Pick<import("./generated").AdminMemberRankPointWrite, "delta" | "reason">, signal?: AbortSignal): Promise<import("./generated").AdminMemberRankPreviewResponse> {
    const query = new URLSearchParams({ operation });
    for (const [key, value] of Object.entries(input)) query.set(key, String(value));
    return this.request("GET", `/users/${encodeURIComponent(userId)}/member-rank/preview?${query}`, { signal });
  }

  saveMemberRank(userId: string, operation: "rank" | "points", body: import("./generated").AdminMemberRankWrite | import("./generated").AdminMemberRankPointWrite, key: string): Promise<import("./generated").AdminMemberRankMutation> {
    return this.request(operation === "rank" ? "PUT" : "POST", `/users/${encodeURIComponent(userId)}/${operation === "rank" ? "member-rank" : "member-rank-point-adjustments"}`, { body, idempotencyKey: key });
  }

  listAdminUserPrizes(
    query: AdminUserPrizeQuery = {},
    signal?: AbortSignal,
  ): Promise<AdminUserPrizeCollection> {
    const parameters = new URLSearchParams({ limit: String(query.limit ?? 20) });
    for (const key of ["cursor", "user", "prize_name", "gacha", "status"] as const) {
      const value = query[key];
      if (value) parameters.set(key, String(value));
    }
    return this.request("GET", `/user-prizes?${parameters.toString()}`, { signal });
  }

  getAdminUserPrize(
    userPrizeId: string,
    signal?: AbortSignal,
  ): Promise<AdminUserPrizeDetailResponse> {
    if (!isOpaqueId(userPrizeId)) {
      return Promise.reject(
        new AdminApiError(404, "ADMIN_USER_PRIZE_NOT_FOUND", null, null, false),
      );
    }
    return this.request("GET", `/user-prizes/${encodeURIComponent(userPrizeId)}`, {
      signal,
    });
  }

  listAdminShippingRequests(
    query: AdminShippingQuery = {},
    signal?: AbortSignal,
  ): Promise<AdminShippingRequestCollection> {
    const parameters = new URLSearchParams({ limit: String(query.limit ?? 20) });
    for (const key of ["cursor", "date_from", "date_to", "status"] as const) {
      const value = query[key];
      if (value) parameters.set(key, String(value));
    }
    return this.request("GET", `/shipping-requests?${parameters.toString()}`, { signal });
  }

  getAdminShippingRequest(
    shippingRequestId: string,
    signal?: AbortSignal,
  ): Promise<AdminShippingRequestDetail> {
    if (!isOpaqueId(shippingRequestId)) {
      return Promise.reject(
        new AdminApiError(404, "SHIPPING_REQUEST_NOT_FOUND", null, null, false),
      );
    }
    return this.request(
      "GET",
      `/shipping-requests/${encodeURIComponent(shippingRequestId)}`,
      { signal },
    );
  }

  updateAdminShippingRequest(
    shippingRequestId: string,
    input: AdminShippingTransition,
    signal?: AbortSignal,
  ): Promise<AdminShippingRequestDetail> {
    if (!isOpaqueId(shippingRequestId)) {
      return Promise.reject(
        new AdminApiError(404, "SHIPPING_REQUEST_NOT_FOUND", null, null, false),
      );
    }
    return this.request(
      "PUT",
      `/shipping-requests/${encodeURIComponent(shippingRequestId)}`,
      { body: input, signal },
    );
  }

  exportAdminShippingRequests(
    shippingIds: string[],
    signal?: AbortSignal,
  ): Promise<{ blob: Blob; filename: string }> {
    if (
      shippingIds.length < 1
      || shippingIds.length > 500
      || shippingIds.some((id) => !isOpaqueId(id))
    ) {
      return Promise.reject(
        new AdminApiError(422, "ADMIN_SHIPPING_REQUEST_INVALID", null, null, false),
      );
    }
    return this.requestCsv("/shipping-requests/export", { shipping_ids: shippingIds }, signal);
  }

  async exportAdminShippingRequestsB2(
    shippingIds: string[],
    signal?: AbortSignal,
  ): Promise<{ blob: Blob; filename: string; warnings: AdminB2ShippingWarning[]; warningCount: number }> {
    const ids = [...new Set(shippingIds)];
    if (ids.length < 1 || ids.length > 500 || ids.some((id) => !isOpaqueId(id))) {
      throw new AdminApiError(422, "ADMIN_SHIPPING_REQUEST_INVALID", null, null, false);
    }
    const result = await this.request<AdminB2ShippingExport>("POST", "/shipping-requests/export-b2", {
      body: { shipping_ids: ids }, signal,
    });
    if (!/^b2cloud-shipping-[0-9]{8}-[0-9]{4}\.csv$/.test(result.filename)) {
      throw new AdminApiError(0, "INVALID_RESPONSE", null, null, false);
    }
    const bytes = Uint8Array.from(atob(result.csv_base64), (character) => character.charCodeAt(0));
    return {
      blob: new Blob([bytes], { type: "text/csv;charset=Windows-31J" }),
      filename: result.filename,
      warnings: result.warnings,
      warningCount: result.warning_count,
    };
  }

  updateAdminUserState(
    userId: string,
    input: AdminUserStateUpdate,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminUserStateMutationResult> {
    if (!isOpaqueId(userId)) {
      return Promise.reject(
        new AdminApiError(404, "ADMIN_USER_NOT_FOUND", null, null, false),
      );
    }
    return this.request("PUT", `/users/${encodeURIComponent(userId)}/state`, {
      body: input,
      idempotencyKey,
      signal,
    });
  }

  listAgencies(cursor?: string, signal?: AbortSignal): Promise<AdminAgencyCollection> {
    const query = new URLSearchParams({ limit: "50" });
    if (cursor) query.set("cursor", cursor);
    return this.request("GET", `/agencies?${query}`, { signal });
  }

  agencyUserAggregate(query: Record<string, string>, signal?: AbortSignal): Promise<AdminAgencyUserAggregate> {
    return this.request("GET", `/agencies/aggregates/users?${new URLSearchParams(query)}`, { signal });
  }

  agencySalesAggregate(query: Record<string, string>, signal?: AbortSignal): Promise<AdminAgencySalesAggregate> {
    return this.request("GET", `/agencies/aggregates/sales?${new URLSearchParams(query)}`, { signal });
  }

  getAgency(agencyId: string, signal?: AbortSignal): Promise<AdminAgencyResponse> {
    return this.request("GET", `/agencies/${encodeURIComponent(agencyId)}`, { signal });
  }

  issueAgencyIdentifiers(): Promise<AdminAgencyDraft> {
    return this.request("POST", "/agencies/issuance", {});
  }

  createAgency(input: AdminAgencyCreate, idempotencyKey: string): Promise<AdminAgencyMutationResult> {
    return this.request("POST", "/agencies", { body: input, idempotencyKey });
  }

  updateAgency(agencyId: string, input: AdminAgencyUpdate, idempotencyKey: string): Promise<AdminAgencyMutationResult> {
    return this.request("PUT", `/agencies/${encodeURIComponent(agencyId)}`, { body: input, idempotencyKey });
  }

  suspendAgency(agencyId: string, input: AdminAgencyRevision, idempotencyKey: string): Promise<AdminAgencyMutationResult> {
    return this.request("POST", `/agencies/${encodeURIComponent(agencyId)}/suspend`, { body: input, idempotencyKey });
  }

  reactivateAgency(agencyId: string, input: AdminAgencyRevision, idempotencyKey: string): Promise<AdminAgencyMutationResult> {
    return this.request("POST", `/agencies/${encodeURIComponent(agencyId)}/reactivate`, { body: input, idempotencyKey });
  }

  resetAgencyPassword(agencyId: string, input: AdminAgencyCredential, idempotencyKey: string): Promise<AdminAgencyMutationResult> {
    return this.request("POST", `/agencies/${encodeURIComponent(agencyId)}/password-reset`, { body: input, idempotencyKey });
  }

  reissueAgencyLoginInformation(agencyId: string, input: AdminAgencyCredential, idempotencyKey: string): Promise<AdminAgencyMutationResult> {
    return this.request("POST", `/agencies/${encodeURIComponent(agencyId)}/login-information-reissue`, { body: input, idempotencyKey });
  }


  listUserTags(
    cursor?: string,
    signal?: AbortSignal,
  ): Promise<AdminUserTagCollection> {
    const parameters = new URLSearchParams({ limit: "50" });
    if (cursor) parameters.set("cursor", cursor);
    return this.request("GET", `/user-tags?${parameters.toString()}`, { signal });
  }

  createUserTag(
    input: AdminUserTagInput,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminUserTagMutationResult> {
    return this.request("POST", "/user-tags", { body: input, idempotencyKey, signal });
  }

  updateUserTag(
    tagId: string,
    input: AdminUserTagUpdate,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminUserTagMutationResult> {
    if (!isOpaqueId(tagId)) {
      return Promise.reject(new AdminApiError(404, "USER_TAG_NOT_FOUND", null, null, false));
    }
    return this.request("PUT", `/user-tags/${encodeURIComponent(tagId)}`, {
      body: input,
      idempotencyKey,
      signal,
    });
  }

  getUserTags(userId: string, signal?: AbortSignal): Promise<AdminUserTagSetResponse> {
    if (!isOpaqueId(userId)) {
      return Promise.reject(new AdminApiError(404, "ADMIN_USER_NOT_FOUND", null, null, false));
    }
    return this.request("GET", `/users/${encodeURIComponent(userId)}/tags`, { signal });
  }

  assignUserTag(
    userId: string,
    tagId: string,
    input: AdminUserTagAssignmentChange,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminUserTagSetMutationResult> {
    return this.changeUserTag("POST", userId, tagId, input, idempotencyKey, signal);
  }

  detachUserTag(
    userId: string,
    tagId: string,
    input: AdminUserTagAssignmentChange,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminUserTagSetMutationResult> {
    return this.changeUserTag("DELETE", userId, tagId, input, idempotencyKey, signal);
  }

  listAdminUserGachaHistory(
    userId: string,
    cursor?: string,
    signal?: AbortSignal,
  ): Promise<AdminUserGachaHistoryCollection> {
    if (!isOpaqueId(userId)) {
      return Promise.reject(
        new AdminApiError(404, "ADMIN_USER_NOT_FOUND", null, null, false),
      );
    }
    const parameters = new URLSearchParams({ limit: "50" });
    if (cursor) parameters.set("cursor", cursor);
    return this.request(
      "GET",
      `/users/${encodeURIComponent(userId)}/gacha-history?${parameters.toString()}`,
      { signal },
    );
  }

  listAdminUserReferralHistory(
    userId: string,
    cursor?: string,
    signal?: AbortSignal,
  ): Promise<AdminUserReferralHistoryCollection> {
    if (!isOpaqueId(userId)) {
      return Promise.reject(
        new AdminApiError(404, "ADMIN_USER_NOT_FOUND", null, null, false),
      );
    }
    const parameters = new URLSearchParams({ limit: "50" });
    if (cursor) parameters.set("cursor", cursor);
    return this.request(
      "GET",
      `/users/${encodeURIComponent(userId)}/referral-history?${parameters.toString()}`,
      { signal },
    );
  }

  listAdminPayments(
    query: AdminPaymentQuery = {},
    signal?: AbortSignal,
  ): Promise<AdminPaymentCollection> {
    return this.paymentHistory("/payments", query, signal);
  }

  getAdminPayment(paymentId: string, signal?: AbortSignal): Promise<import("./generated").AdminPaymentDetailResponse> {
    return this.request("GET", `/payments/${encodeURIComponent(paymentId)}`, { signal });
  }

  previewAdminPaymentChargeback(paymentId: string, body: import("./generated").AdminPaymentAdjustmentInput): Promise<import("./generated").AdminPaymentChargebackPreviewResponse> {
    return this.request("POST", `/payments/${encodeURIComponent(paymentId)}/chargebacks/preview`, { body });
  }

  writeAdminPaymentAdjustment(paymentId: string, operation: "refund" | "complete" | "cancel" | "chargeback" | "reversal", body: import("./generated").AdminPaymentAdjustmentInput | import("./generated").AdminPaymentRefundCompleteInput, idempotencyKey: string, adjustmentId?: string): Promise<import("./generated").AdminPaymentAdjustmentResponse> {
    const suffix = operation === "refund" ? "refunds" : operation === "chargeback" ? "chargebacks"
      : operation === "reversal" ? `chargebacks/${encodeURIComponent(adjustmentId ?? "")}/reversals`
        : `refunds/${encodeURIComponent(adjustmentId ?? "")}/${operation}`;
    return this.request("POST", `/payments/${encodeURIComponent(paymentId)}/${suffix}`, { body, idempotencyKey });
  }

  listAdminUserPayments(
    userId: string,
    query: AdminPaymentQuery = {},
    signal?: AbortSignal,
  ): Promise<AdminPaymentCollection> {
    if (!isOpaqueId(userId)) {
      return Promise.reject(
        new AdminApiError(404, "ADMIN_USER_NOT_FOUND", null, null, false),
      );
    }
    return this.paymentHistory(
      `/users/${encodeURIComponent(userId)}/payments`,
      query,
      signal,
    );
  }

  adjustAdminUserPoints(
    userId: string,
    input: AdminPointAdjustmentRequest,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminPointAdjustmentMutationResult> {
    if (!isOpaqueId(userId)) {
      return Promise.reject(
        new AdminApiError(404, "ADMIN_USER_NOT_FOUND", null, null, false),
      );
    }
    return this.request(
      "POST",
      `/users/${encodeURIComponent(userId)}/point-adjustments`,
      { body: input, idempotencyKey, signal },
    );
  }

  getDashboardMonthlySales(
    month: string,
    signal?: AbortSignal,
  ): Promise<AdminDashboardMonthlySales> {
    return this.dashboardReport("/reports/dashboard/sales/monthly", { month }, signal);
  }

  getDashboardDailySales(
    date: string,
    cursor?: string,
    signal?: AbortSignal,
  ): Promise<AdminDashboardDailySales> {
    return this.dashboardReport(
      "/reports/dashboard/sales/daily",
      { cursor, date, limit: 50 },
      signal,
    );
  }

  getDashboardMonthlyPoints(
    month: string,
    signal?: AbortSignal,
  ): Promise<AdminDashboardMonthlyPoints> {
    return this.dashboardReport("/reports/dashboard/points/monthly", { month }, signal);
  }

  getDashboardDailyPoints(
    date: string,
    cursor?: string,
    signal?: AbortSignal,
  ): Promise<AdminDashboardDailyPoints> {
    return this.dashboardReport(
      "/reports/dashboard/points/daily",
      { cursor, date, limit: 50 },
      signal,
    );
  }

  getDashboardReversals(
    startDate: string,
    endDate: string,
    cursor?: string,
    signal?: AbortSignal,
  ): Promise<AdminDashboardReversalHistory> {
    return this.dashboardReport(
      "/reports/dashboard/reversals",
      { cursor, end_date: endDate, limit: 50, start_date: startDate },
      signal,
    );
  }

  getLineBots(): Promise<LineBotCollection> {
    return this.request("GET", "/line-bots", {});
  }
  getLineLoginSetting(): Promise<LineLoginSetting> {
    return this.request("GET", "/settings/line-login", {});
  }
  updateLineLoginSetting(body: LineLoginSettingInput, idempotencyKey: string): Promise<LineLoginSetting> {
    return this.request("PUT", "/settings/line-login", {body, idempotencyKey});
  }
  createLineBot(body: LineBotInput, idempotencyKey: string): Promise<LineBot> {
    return this.request("POST", "/line-bots", {body, idempotencyKey});
  }
  updateLineBot(id: string, body: LineBotUpdate, idempotencyKey: string): Promise<LineBot> {
    return this.request("PUT", `/line-bots/${encodeURIComponent(id)}`, {body, idempotencyKey});
  }
  lineBotAction(id: string, operation: "connection" | "activation" | "quota" | "followers", expectedRevision: number, idempotencyKey: string): Promise<LineBot> {
    return this.request("POST", `/line-bots/${encodeURIComponent(id)}/${operation}`, {body: {expected_revision: expectedRevision}, idempotencyKey});
  }

  getLineMessagingSetting(
    signal?: AbortSignal,
  ): Promise<AdminLineMessagingSettingResponse> {
    return this.request("GET", "/identity/line-messaging", { signal });
  }

  getShippingMinimumPointSetting(
    signal?: AbortSignal,
  ): Promise<AdminShippingMinimumPointSettingResponse> {
    return this.request("GET", "/settings/shipping-minimum-points", { signal });
  }

  getReferralPointSetting(
    signal?: AbortSignal,
  ): Promise<AdminReferralPointSettingResponse> {
    return this.request("GET", "/settings/referral-points", { signal });
  }

  getGachaNoticeDefaults(signal?: AbortSignal): Promise<AdminGachaNoticeDefaultsResponse> {
    return this.request("GET", "/settings/gacha-notices", { signal });
  }

  updateGachaNoticeDefaults(
    body: AdminGachaNoticeDefaultsUpdate,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminGachaNoticeDefaultsMutationResult> {
    if (!isIdempotencyKey(idempotencyKey)) {
      return Promise.reject(new AdminApiError(422, "CATALOG_MUTATION_INVALID", null, null, false));
    }
    return this.request("PUT", "/settings/gacha-notices", { body, idempotencyKey, signal });
  }

  listPointPurchasePlans(
    filters: AdminPointPurchasePlanQuery = {},
    signal?: AbortSignal,
  ): Promise<AdminPointPurchasePlanCollection> {
    const query = new URLSearchParams({ limit: "20" });
    if (filters.cursor) query.set("cursor", filters.cursor);
    if (filters.status) query.set("status", filters.status);
    return this.request("GET", `/point-purchase-plans?${query.toString()}`, { signal });
  }

  getPointPurchasePlan(
    id: string,
    signal?: AbortSignal,
  ): Promise<AdminPointPurchasePlanResponse> {
    return this.request("GET", `/point-purchase-plans/${encodeURIComponent(id)}`, { signal });
  }

  listLimitedBonusCampaigns(
    planId: string,
    signal?: AbortSignal,
  ): Promise<AdminLimitedBonusCampaignCollection> {
    return this.request(
      "GET",
      `/point-purchase-plans/${encodeURIComponent(planId)}/limited-bonus-campaigns`,
      { signal },
    );
  }

  listContentNotices(
    filters: AdminContentListQuery = {},
    signal?: AbortSignal,
  ): Promise<AdminContentCollection> {
    const query = new URLSearchParams({ limit: "20" });
    if (filters.cursor) query.set("cursor", filters.cursor);
    if (filters.status) query.set("status", filters.status);
    return this.request("GET", `/content/notices?${query.toString()}`, { signal });
  }

  listBannerCategories(
    signal?: AbortSignal,
  ): Promise<AdminBannerCategoryCollection> {
    return this.request("GET", "/banner-management/categories", { signal });
  }

  createBannerCategory(
    body: AdminBannerCategoryCreate,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminBannerCategoryMutationResult> {
    if (!isIdempotencyKey(idempotencyKey)) {
      return Promise.reject(
        new AdminApiError(422, "BANNER_IDEMPOTENCY_KEY_INVALID", null, null, false),
      );
    }
    return this.request("POST", "/banner-management/categories", {
      body,
      idempotencyKey,
      signal,
    });
  }

  uploadBannerAsset(
    body: AdminBannerAssetUpload,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminBannerAssetMutationResult> {
    if (!isIdempotencyKey(idempotencyKey)) {
      return Promise.reject(
        new AdminApiError(422, "BANNER_IDEMPOTENCY_KEY_INVALID", null, null, false),
      );
    }
    return this.request("POST", "/banner-management/assets", {
      body,
      idempotencyKey,
      signal,
    });
  }

  listManagedBanners(
    query: AdminBannerQuery = {},
    signal?: AbortSignal,
  ): Promise<AdminManagedBannerCollection> {
    const parameters = new URLSearchParams({ limit: "20" });
    if (query.category_id) parameters.set("category_id", query.category_id);
    if ("external_id" in query && query.external_id) parameters.set("external_id", query.external_id);
    if (query.cursor) parameters.set("cursor", query.cursor);
    if (query.status) parameters.set("status", query.status);
    return this.request(
      "GET",
      `/banner-management/banners?${parameters.toString()}`,
      { signal },
    );
  }

  getManagedBanner(id: string, signal?: AbortSignal): Promise<AdminManagedBanner> {
    if (!isOpaqueId(id)) return Promise.reject(new AdminApiError(422, "BANNER_REQUEST_INVALID", null, null, false));
    return this.request("GET", `/banner-management/banners/${encodeURIComponent(id)}`, { signal });
  }

  createManagedBanner(
    body: AdminManagedBannerCreate,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminManagedBannerMutationResult> {
    if (!isIdempotencyKey(idempotencyKey)) {
      return Promise.reject(
        new AdminApiError(422, "BANNER_IDEMPOTENCY_KEY_INVALID", null, null, false),
      );
    }
    return this.request("POST", "/banner-management/banners", {
      body,
      idempotencyKey,
      signal,
    });
  }

  updateManagedBanner(
    id: string,
    body: AdminManagedBannerUpdate,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminManagedBannerMutationResult> {
    if (!isOpaqueId(id) || !isIdempotencyKey(idempotencyKey)) {
      return Promise.reject(
        new AdminApiError(422, "BANNER_REQUEST_INVALID", null, null, false),
      );
    }
    return this.request(
      "PUT",
      `/banner-management/banners/${encodeURIComponent(id)}`,
      { body, idempotencyKey, signal },
    );
  }

  deleteManagedBanner(
    id: string,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminManagedBannerDeleteResult> {
    if (!isOpaqueId(id) || !isIdempotencyKey(idempotencyKey)) {
      return Promise.reject(
        new AdminApiError(422, "BANNER_REQUEST_INVALID", null, null, false),
      );
    }
    return this.request(
      "DELETE",
      `/banner-management/banners/${encodeURIComponent(id)}`,
      { body: {}, idempotencyKey, signal },
    );
  }

  publishContentBanner(
    id: string,
    versionId: string,
    signal?: AbortSignal,
  ): Promise<AdminContentDetail> {
    if (!isOpaqueId(id) || !isOpaqueId(versionId)) {
      return Promise.reject(
        new AdminApiError(404, "CONTENT_NOT_FOUND", null, null, false),
      );
    }
    return this.request(
      "POST",
      `/content/banners/${encodeURIComponent(id)}/versions/${encodeURIComponent(versionId)}/publish`,
      { signal },
    );
  }

  listPageCategories(signal?: AbortSignal): Promise<AdminPageCategoryCollection> {
    return this.request("GET", "/page-management/categories", { signal });
  }

  createPageCategory(
    body: AdminPageCategoryCreate,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminPageCategoryMutationResult> {
    if (!isIdempotencyKey(idempotencyKey)) {
      return Promise.reject(new AdminApiError(422, "PAGE_IDEMPOTENCY_KEY_INVALID", null, null, false));
    }
    return this.request("POST", "/page-management/categories", { body, idempotencyKey, signal });
  }

  listManagedPages(filters: AdminContentListQuery = {}, signal?: AbortSignal): Promise<AdminManagedPageCollection> {
    const parameters = new URLSearchParams({ limit: "20" });
    if (filters.cursor) parameters.set("cursor", filters.cursor);
    if (filters.status) parameters.set("status", filters.status);
    return this.request("GET", `/page-management/pages?${parameters.toString()}`, { signal });
  }

  getManagedPage(id: string, signal?: AbortSignal): Promise<AdminManagedPage> {
    if (!isOpaqueId(id)) {
      return Promise.reject(new AdminApiError(404, "PAGE_NOT_FOUND", null, null, false));
    }
    return this.request("GET", `/page-management/pages/${encodeURIComponent(id)}`, { signal });
  }

  createManagedPage(
    body: AdminManagedPageInput,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminManagedPageMutationResult> {
    if (!isIdempotencyKey(idempotencyKey)) {
      return Promise.reject(new AdminApiError(422, "PAGE_IDEMPOTENCY_KEY_INVALID", null, null, false));
    }
    return this.request("POST", "/page-management/pages", { body, idempotencyKey, signal });
  }

  previewManagedPage(
    body: AdminManagedPagePreviewInput,
    signal?: AbortSignal,
  ): Promise<AdminManagedPagePreview> {
    return this.request("POST", "/page-management/pages/preview", { body, signal });
  }

  updateManagedPage(
    id: string,
    body: AdminManagedPageInput,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminManagedPageMutationResult> {
    if (!isOpaqueId(id) || !isIdempotencyKey(idempotencyKey)) {
      return Promise.reject(new AdminApiError(422, "PAGE_REQUEST_INVALID", null, null, false));
    }
    return this.request("PUT", `/page-management/pages/${encodeURIComponent(id)}`, {
      body, idempotencyKey, signal,
    });
  }

  listMailTemplates(signal?: AbortSignal): Promise<AdminMailTemplateCollection> {
    return this.request("GET", "/mail-templates", { signal });
  }

  getMailTemplate(
    key: MailTemplateKey,
    signal?: AbortSignal,
  ): Promise<AdminMailTemplate> {
    return this.request("GET", `/mail-templates/${encodeURIComponent(key)}`, { signal });
  }

  updateMailTemplate(
    key: MailTemplateKey,
    body: AdminMailTemplateUpdate,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminMailTemplateMutationResult> {
    if (!isIdempotencyKey(idempotencyKey)) {
      return Promise.reject(new AdminApiError(422, "MAIL_TEMPLATE_REQUEST_INVALID", null, null, false));
    }
    return this.request("PUT", `/mail-templates/${encodeURIComponent(key)}`, {
      body, idempotencyKey, signal,
    });
  }

  previewMailTemplate(
    key: MailTemplateKey,
    body: AdminMailTemplatePreviewInput,
    signal?: AbortSignal,
  ): Promise<AdminMailTemplatePreview> {
    return this.request("POST", `/mail-templates/${encodeURIComponent(key)}/preview`, {
      body, signal,
    });
  }

  getContentNotice(
    id: string,
    signal?: AbortSignal,
  ): Promise<AdminContentDetail> {
    if (!isOpaqueId(id)) {
      return Promise.reject(
        new AdminApiError(404, "CONTENT_NOT_FOUND", null, null, false),
      );
    }
    return this.request("GET", `/content/notices/${encodeURIComponent(id)}`, {
      signal,
    });
  }

  previewContentNotice(
    body: AdminContentVersionInput,
    signal?: AbortSignal,
  ): Promise<AdminContentPreview> {
    return this.request("POST", "/content/notices/preview", { body, signal });
  }

  createContentNotice(
    body: AdminContentNoticeCreate,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminContentDetail> {
    if (!isIdempotencyKey(idempotencyKey)) {
      return Promise.reject(
        new AdminApiError(422, "CONTENT_IDEMPOTENCY_KEY_INVALID", null, null, false),
      );
    }
    return this.request("POST", "/content/notices", {
      body,
      idempotencyKey,
      signal,
    });
  }

  createContentNoticeVersion(
    id: string,
    body: AdminContentVersionInput,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminContentVersion> {
    if (!isOpaqueId(id) || !isIdempotencyKey(idempotencyKey)) {
      return Promise.reject(
        new AdminApiError(422, "CONTENT_REQUEST_INVALID", null, null, false),
      );
    }
    return this.request(
      "POST",
      `/content/notices/${encodeURIComponent(id)}/versions`,
      { body, idempotencyKey, signal },
    );
  }

  publishContentNotice(
    id: string,
    versionId: string,
    signal?: AbortSignal,
  ): Promise<AdminContentDetail> {
    if (!isOpaqueId(id) || !isOpaqueId(versionId)) {
      return Promise.reject(
        new AdminApiError(404, "CONTENT_NOT_FOUND", null, null, false),
      );
    }
    return this.request(
      "POST",
      `/content/notices/${encodeURIComponent(id)}/versions/${encodeURIComponent(versionId)}/publish`,
      { signal },
    );
  }

  unpublishContentNotice(
    id: string,
    signal?: AbortSignal,
  ): Promise<AdminContentDetail> {
    if (!isOpaqueId(id)) {
      return Promise.reject(
        new AdminApiError(404, "CONTENT_NOT_FOUND", null, null, false),
      );
    }
    return this.request(
      "POST",
      `/content/notices/${encodeURIComponent(id)}/unpublish`,
      { signal },
    );
  }

  listContactInquiries(
    query: AdminContactQuery = {},
    signal?: AbortSignal,
  ): Promise<AdminContactCollection> {
    const parameters = new URLSearchParams({ limit: "20" });
    if (query.cursor) parameters.set("cursor", query.cursor);
    if (query.email) parameters.set("email", query.email);
    if (query.status) parameters.set("status", query.status);
    return this.request("GET", `/contact-inquiries?${parameters.toString()}`, {
      signal,
    });
  }

  getContactInquiry(
    id: string,
    signal?: AbortSignal,
  ): Promise<AdminContactDetail> {
    if (!isOpaqueId(id)) {
      return Promise.reject(
        new AdminApiError(404, "CONTACT_NOT_FOUND", null, null, false),
      );
    }
    return this.request("GET", `/contact-inquiries/${encodeURIComponent(id)}`, {
      signal,
    });
  }

  updateContactInquiryStatus(
    id: string,
    body: AdminContactStatusUpdate,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminContactStatusResult> {
    if (!isOpaqueId(id) || !isIdempotencyKey(idempotencyKey)) {
      return Promise.reject(
        new AdminApiError(422, "CONTACT_REQUEST_INVALID", null, null, false),
      );
    }
    return this.request(
      "PUT",
      `/contact-inquiries/${encodeURIComponent(id)}/status`,
      { body, idempotencyKey, signal },
    );
  }

  requestContactInquiryReply(
    id: string,
    body: AdminContactReplyInput,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminContactReplyResult> {
    if (!isOpaqueId(id) || !isIdempotencyKey(idempotencyKey)) {
      return Promise.reject(
        new AdminApiError(422, "CONTACT_REQUEST_INVALID", null, null, false),
      );
    }
    return this.request(
      "POST",
      `/contact-inquiries/${encodeURIComponent(id)}/reply-requests`,
      { body, idempotencyKey, signal },
    );
  }

  previewLineMessagingSetting(
    body: AdminLineMessagingPreviewRequest,
    signal?: AbortSignal,
  ): Promise<AdminLineMessagingPreview> {
    return this.request("POST", "/identity/line-messaging/preview", {
      body,
      signal,
    });
  }

  updateLineMessagingSetting(
    body: AdminLineMessagingSettingUpdate,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminLineMessagingMutationResult> {
    if (!isIdempotencyKey(idempotencyKey)) {
      return Promise.reject(
        new AdminApiError(
          422,
          "LINE_MESSAGING_SETTING_INVALID",
          null,
          null,
          false,
        ),
      );
    }
    return this.request("PUT", "/identity/line-messaging", {
      body,
      idempotencyKey,
      signal,
    });
  }

  updateShippingMinimumPointSetting(
    body: AdminShippingMinimumPointSettingUpdate,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminShippingMinimumPointSettingMutationResult> {
    if (!isIdempotencyKey(idempotencyKey)) {
      return Promise.reject(
        new AdminApiError(422, "SHIPPING_SETTING_INVALID", null, null, false),
      );
    }
    return this.request("PUT", "/settings/shipping-minimum-points", {
      body,
      idempotencyKey,
      signal,
    });
  }

  updateReferralPointSetting(
    body: AdminReferralPointSettingUpdate,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminReferralPointSettingMutationResult> {
    if (!isIdempotencyKey(idempotencyKey)) {
      return Promise.reject(
        new AdminApiError(422, "REFERRAL_SETTING_INVALID", null, null, false),
      );
    }
    return this.request("PUT", "/settings/referral-points", {
      body,
      idempotencyKey,
      signal,
    });
  }

  createPointPurchasePlan(
    body: AdminPointPurchasePlanInput,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminPointPurchasePlanMutationResult> {
    if (!isIdempotencyKey(idempotencyKey)) {
      return Promise.reject(new AdminApiError(422, "POINT_PURCHASE_PLAN_INVALID", null, null, false));
    }
    return this.request("POST", "/point-purchase-plans", { body, idempotencyKey, signal });
  }

  updatePointPurchasePlan(
    id: string,
    body: AdminPointPurchasePlanUpdate,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminPointPurchasePlanMutationResult> {
    if (!isIdempotencyKey(idempotencyKey)) {
      return Promise.reject(new AdminApiError(422, "POINT_PURCHASE_PLAN_INVALID", null, null, false));
    }
    return this.request("PUT", `/point-purchase-plans/${encodeURIComponent(id)}`, {
      body,
      idempotencyKey,
      signal,
    });
  }

  createLimitedBonusCampaign(
    planId: string,
    body: AdminLimitedBonusCampaignInput,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminLimitedBonusCampaignMutationResult> {
    if (!isIdempotencyKey(idempotencyKey)) {
      return Promise.reject(new AdminApiError(422, "LIMITED_BONUS_CAMPAIGN_INVALID", null, null, false));
    }
    return this.request(
      "POST",
      `/point-purchase-plans/${encodeURIComponent(planId)}/limited-bonus-campaigns`,
      { body, idempotencyKey, signal },
    );
  }

  updateLimitedBonusCampaign(
    planId: string,
    campaignId: string,
    body: AdminLimitedBonusCampaignInput,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminLimitedBonusCampaignMutationResult> {
    if (!isIdempotencyKey(idempotencyKey)) {
      return Promise.reject(new AdminApiError(422, "LIMITED_BONUS_CAMPAIGN_INVALID", null, null, false));
    }
    return this.request(
      "PUT",
      `/point-purchase-plans/${encodeURIComponent(planId)}/limited-bonus-campaigns/${encodeURIComponent(campaignId)}`,
      { body, idempotencyKey, signal },
    );
  }

  listInventoryCards(query: Record<string, string | number | boolean | undefined>, signal?: AbortSignal): Promise<AdminInventoryCardCollection> {
    return this.inventoryRead("/inventory/cards", query, signal);
  }

  notionStatus(signal?: AbortSignal): Promise<AdminNotionStatus> {
    return this.request("GET", "/integrations/notion/status", { signal });
  }

  listNotionSyncRuns(signal?: AbortSignal): Promise<AdminNotionSyncCollection> {
    return this.request("GET", "/integrations/notion/sync-runs", { signal });
  }

  notionSyncRun(id: string, signal?: AbortSignal): Promise<AdminNotionSyncRun> {
    return this.request("GET", `/integrations/notion/sync-runs/${encodeURIComponent(id)}`, { signal });
  }

  createNotionSyncRun(idempotencyKey: string, signal?: AbortSignal): Promise<AdminNotionSyncRun> {
    return this.request("POST", "/integrations/notion/sync-runs", { idempotencyKey, signal });
  }

  getInventoryCard(externalId: string, query: Record<string, string | number | undefined>, signal?: AbortSignal): Promise<AdminInventoryCardDetail> {
    return this.inventoryRead(`/inventory/cards/${encodeURIComponent(externalId)}`, query, signal);
  }

  listInventoryUnlinkedPrizes(query: Record<string, string | number | undefined>, signal?: AbortSignal): Promise<AdminInventoryUnlinkedCollection> {
    return this.inventoryRead("/inventory/unlinked-prizes", query, signal);
  }

  private inventoryRead<T>(path: `/inventory/${string}`, query: Record<string, string | number | boolean | undefined>, signal?: AbortSignal): Promise<T> {
    const parameters = new URLSearchParams();
    for (const [name, value] of Object.entries(query)) {
      if (value !== undefined) parameters.set(name, String(value));
    }
    return this.request("GET", `${path}?${parameters.toString()}`, { signal });
  }

  listCatalogCategories(
    query: AdminCatalogQuery,
    signal?: AbortSignal,
  ): Promise<AdminCatalogCollection<AdminCatalogCategory>> {
    return this.catalogList("categories", query, signal);
  }

  getCatalogCategory(
    id: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogDetail<AdminCatalogCategory>> {
    return this.catalogDetail("categories", id, signal);
  }

  createCatalogCategory(
    body: AdminCatalogCategoryCreate,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminCatalogCategory>> {
    return this.catalogMutation("POST", "categories", null, body, idempotencyKey, signal);
  }

  updateCatalogCategory(
    id: string,
    body: AdminCatalogCategoryUpdate,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminCatalogCategory>> {
    return this.catalogMutation("PUT", "categories", id, body, idempotencyKey, signal);
  }

  archiveCatalogCategory(
    id: string,
    expectedRevision: number,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminCatalogCategory>> {
    return this.catalogArchive("categories", id, expectedRevision, idempotencyKey, signal);
  }

  listCatalogTags(
    query: AdminCatalogQuery,
    signal?: AbortSignal,
  ): Promise<AdminCatalogCollection<AdminCatalogTag>> {
    return this.catalogList("tags", query, signal);
  }

  getCatalogTag(
    id: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogDetail<AdminCatalogTag>> {
    return this.catalogDetail("tags", id, signal);
  }

  createCatalogTag(
    body: AdminCatalogTagCreate,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminCatalogTag>> {
    return this.catalogMutation("POST", "tags", null, body, idempotencyKey, signal);
  }

  updateCatalogTag(
    id: string,
    body: AdminCatalogTagUpdate,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminCatalogTag>> {
    return this.catalogMutation("PUT", "tags", id, body, idempotencyKey, signal);
  }

  archiveCatalogTag(
    id: string,
    expectedRevision: number,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminCatalogTag>> {
    return this.catalogArchive("tags", id, expectedRevision, idempotencyKey, signal);
  }

  listCatalogRanks(
    query: AdminCatalogQuery,
    signal?: AbortSignal,
  ): Promise<AdminCatalogCollection<AdminCatalogRank>> {
    return this.catalogList("ranks", query, signal);
  }

  getCatalogRank(
    id: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogDetail<AdminCatalogRank>> {
    return this.catalogDetail("ranks", id, signal);
  }

  createCatalogRank(
    body: AdminCatalogRankCreate,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminCatalogRank>> {
    return this.catalogMutation("POST", "ranks", null, body, idempotencyKey, signal);
  }

  updateCatalogRank(
    id: string,
    body: AdminCatalogRankUpdate,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminCatalogRank>> {
    return this.catalogMutation("PUT", "ranks", id, body, idempotencyKey, signal);
  }

  reorderCatalogRanks(
    body: AdminCatalogRankReorder,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogRankReorderResult> {
    return this.request("PUT", "/catalog/ranks/reorder", {
      body,
      idempotencyKey,
      signal,
    });
  }

  listCatalogPrizes(
    query: AdminCatalogQuery,
    signal?: AbortSignal,
  ): Promise<AdminCatalogCollection<AdminCatalogPrize>> {
    return this.catalogList("prizes", query, signal);
  }

  getCatalogPrize(
    id: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogDetail<AdminCatalogPrize>> {
    return this.catalogDetail("prizes", id, signal);
  }

  listCatalogPresentationAssets(
    query: AdminCatalogQuery,
    signal?: AbortSignal,
  ): Promise<AdminCatalogCollection<AdminCatalogPresentationAsset>> {
    return this.catalogList("presentation-assets", query, signal);
  }

  getCatalogPresentationAsset(
    id: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogDetail<AdminCatalogPresentationAsset>> {
    return this.catalogDetail("presentation-assets", id, signal);
  }

  createCatalogPresentationAsset(
    body: AdminCatalogPresentationAssetCreate,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminCatalogPresentationAsset>> {
    return this.catalogMutation(
      "POST",
      "presentation-assets",
      null,
      body,
      idempotencyKey,
      signal,
    );
  }

  updateCatalogPresentationAsset(
    id: string,
    body: AdminCatalogPresentationAssetUpdate,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminCatalogPresentationAsset>> {
    return this.catalogMutation(
      "PUT",
      "presentation-assets",
      id,
      body,
      idempotencyKey,
      signal,
    );
  }

  archiveCatalogPresentationAsset(
    id: string,
    expectedRevision: number,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminCatalogPresentationAsset>> {
    return this.catalogArchive(
      "presentation-assets",
      id,
      expectedRevision,
      idempotencyKey,
      signal,
    );
  }

  listRankEffects(
    query: AdminCatalogQuery,
    signal?: AbortSignal,
  ): Promise<AdminCatalogCollection<AdminRankEffect>> {
    return this.catalogList("rank-effects", query, signal);
  }

  getRankEffect(
    id: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogDetail<AdminRankEffect>> {
    return this.catalogDetail("rank-effects", id, signal);
  }

  createRankVideo(
    body: Omit<AdminRankEffectCreate, "asset_type"> & { asset_type: "video" },
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminRankEffect>> {
    return this.catalogMutation("POST", "rank-effects", null, body, idempotencyKey, signal, "video");
  }

  updateRankVideo(
    id: string,
    body: Omit<AdminRankEffectUpdate, "asset_type"> & { asset_type: "video" },
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminRankEffect>> {
    return this.catalogMutation("PUT", "rank-effects", id, body, idempotencyKey, signal, "video");
  }

  createRankEffect(
    body: AdminRankEffectCreate,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminRankEffect>> {
    return this.catalogMutation("POST", "rank-effects", null, body, idempotencyKey, signal);
  }

  updateRankEffect(
    id: string,
    body: AdminRankEffectUpdate,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminRankEffect>> {
    return this.catalogMutation("PUT", "rank-effects", id, body, idempotencyKey, signal);
  }

  getGachaComposition(id: string, copy = false, signal?: AbortSignal): Promise<AdminCatalogDetail<AdminGachaComposition>> {
    if (!isGachaIdentifier(id)) {
      return Promise.reject(new AdminApiError(404, "CATALOG_RESOURCE_NOT_FOUND", null, null, false));
    }
    return this.request("GET", `/catalog/gachas/${encodeURIComponent(id)}/${copy ? "copy" : "composition"}`, { signal });
  }

  createGachaComposition(body: AdminGachaCompositionSave, idempotencyKey: string): Promise<AdminCatalogMutationResult<AdminCatalogGacha>> {
    return this.request("POST", "/catalog/gacha-compositions", { body, idempotencyKey });
  }

  updateGachaComposition(id: string, body: AdminGachaCompositionUpdate, idempotencyKey: string): Promise<AdminCatalogMutationResult<AdminCatalogGacha>> {
    if (!isGachaIdentifier(id)) {
      return Promise.reject(new AdminApiError(404, "CATALOG_RESOURCE_NOT_FOUND", null, null, false));
    }
    return this.request("PUT", `/catalog/gachas/${encodeURIComponent(id)}/composition`, { body, idempotencyKey });
  }

  updateLoginGachaInventory(id: string, prizeId: string, body: AdminLoginInventoryUpdate, idempotencyKey: string): Promise<AdminCatalogMutationResult<AdminCatalogGacha>> {
    if (!isGachaIdentifier(id) || !isOpaqueId(prizeId)) {
      return Promise.reject(new AdminApiError(404, "CATALOG_RESOURCE_NOT_FOUND", null, null, false));
    }
    return this.request("PUT", `/catalog/gachas/${encodeURIComponent(id)}/login-inventory/${encodeURIComponent(prizeId)}`, { body, idempotencyKey });
  }

  listCatalogGachas(
    query: AdminCatalogQuery,
    signal?: AbortSignal,
  ): Promise<AdminCatalogCollection<AdminCatalogGacha>> {
    return this.catalogList("gachas", query, signal);
  }

  getCatalogGacha(
    id: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogDetail<AdminCatalogGacha>> {
    return this.catalogDetail("gachas", id, signal);
  }

  listGachaPurchaseRights(id: string, page: number, remainingOnly: boolean, signal?: AbortSignal): Promise<AdminGachaPurchaseRights> {
    return this.request("GET", `/catalog/gachas/${encodeURIComponent(id)}/purchase-rights?page=${page}&remaining_only=${remainingOnly}`, { signal });
  }

  exportGachaPurchaseRights(id: string, remainingOnly: boolean): Promise<Blob> {
    return this.request("POST", "/reports/exports/stream", { responseFormat: "csv",
      body: { report_type: "gacha_purchase_rights", period_type: "gacha", gacha_id: id, remaining_only: remainingOnly } });
  }

  queueGachaPurchaseRights(id: string, remainingOnly: boolean, key: string): Promise<AdminReportingExportJobStatus> {
    return this.request("POST", "/reports/export-jobs", { idempotencyKey: key,
      body: { report_type: "gacha_purchase_rights", period_type: "gacha", gacha_id: id, remaining_only: remainingOnly } });
  }

  reportingExportJob(id: string): Promise<AdminReportingExportJobStatus> {
    return this.request("GET", `/reports/export-jobs/${encodeURIComponent(id)}`);
  }

  async reportingExportDownload(id: string): Promise<string> {
    const jobPath = `/reports/export-jobs/${encodeURIComponent(id)}` as const;
    const result = await this.request<{ download_url: string }>("POST", `${jobPath}/download`);
    const url = new URL(result.download_url, window.location.origin);
    if (url.origin !== window.location.origin || url.pathname !== `${ADMIN_API_BASE_PATH}${jobPath}/file`) {
      throw new Error("Invalid export download URL");
    }
    return url.href;
  }

  listGachaUsageHistory(
    gachaId: string,
    cursor?: string | null,
    signal?: AbortSignal,
  ): Promise<AdminGachaUsageHistoryCollection> {
    if (!isGachaIdentifier(gachaId)) {
      return Promise.reject(
        new AdminApiError(404, "CATALOG_RESOURCE_NOT_FOUND", null, null, false),
      );
    }
    const query = new URLSearchParams({ limit: "20" });
    if (cursor) query.set("cursor", cursor);
    return this.request(
      "GET",
      `/catalog/gachas/${encodeURIComponent(gachaId)}/history?${query.toString()}`,
      { signal },
    );
  }

  getGachaUsageHistory(
    gachaId: string,
    drawRequestId: string,
    signal?: AbortSignal,
  ): Promise<AdminGachaUsageHistoryDetailResponse> {
    if (!isGachaIdentifier(gachaId) || !isOpaqueId(drawRequestId)) {
      return Promise.reject(
        new AdminApiError(404, "CATALOG_RESOURCE_NOT_FOUND", null, null, false),
      );
    }
    return this.request(
      "GET",
      `/catalog/gachas/${encodeURIComponent(gachaId)}/history/${encodeURIComponent(drawRequestId)}`,
      { signal },
    );
  }

  createCatalogGacha(
    body: AdminCatalogGachaCreate,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminCatalogGacha>> {
    return this.catalogMutation("POST", "gachas", null, body, idempotencyKey, signal);
  }

  createCatalogGachaCore(
    body: AdminCatalogGachaCoreCreate,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminCatalogGacha>> {
    return this.request<AdminCatalogMutationResult<AdminCatalogGacha>>(
      "POST",
      "/catalog/gachas/core",
      { body, idempotencyKey, signal },
    );
  }

  uploadGachaThumbnail(
    body: AdminGachaThumbnailUpload,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminCatalogPresentationAsset>> {
    if (!isIdempotencyKey(idempotencyKey)) {
      return Promise.reject(
        new AdminApiError(422, "CATALOG_MUTATION_INVALID", null, null, false),
      );
    }
    return this.request("POST", "/catalog/gacha-thumbnails", {
      body,
      idempotencyKey,
      signal,
    });
  }

  updateCatalogGacha(
    id: string,
    body: AdminCatalogGachaUpdate,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminCatalogGacha>> {
    return this.catalogMutation("PUT", "gachas", id, body, idempotencyKey, signal);
  }

  archiveCatalogGacha(
    id: string,
    expectedRevision: number,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminCatalogGacha>> {
    return this.catalogArchive("gachas", id, expectedRevision, idempotencyKey, signal);
  }

  listCatalogGachaVersions(
    gachaId: string,
    query: AdminCatalogQuery,
    signal?: AbortSignal,
  ): Promise<AdminCatalogCollection<AdminCatalogGachaVersionRepresentation>> {
    return this.gachaVersionList(gachaId, query, signal);
  }

  getCatalogGachaVersion(
    gachaId: string,
    versionId: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogDetail<AdminCatalogGachaVersionRepresentation>> {
    if (!isGachaIdentifier(gachaId) || !isOpaqueId(versionId)) {
      return Promise.reject(
        new AdminApiError(404, "CATALOG_RESOURCE_NOT_FOUND", null, null, false),
      );
    }
    return this.request(
      "GET",
      `/catalog/gachas/${encodeURIComponent(gachaId)}/versions/${encodeURIComponent(versionId)}`,
      { signal },
    );
  }

  listGachaRanks(
    gachaId: string,
    signal?: AbortSignal,
  ): Promise<AdminGachaRankCollection> {
    if (!isGachaIdentifier(gachaId)) {
      return Promise.reject(
        new AdminApiError(404, "CATALOG_RESOURCE_NOT_FOUND", null, null, false),
      );
    }
    return this.request(
      "GET",
      `/catalog/gachas/${encodeURIComponent(gachaId)}/ranks`,
      { signal },
    );
  }

  setGachaRankVideo(
    gachaId: string,
    rankId: string,
    body: AdminGachaRankVideoSet,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminGachaRankMutationResult> {
    return this.gachaRankMutation(
      "PUT", gachaId, rankId, "video", body, idempotencyKey, signal,
    );
  }

  setGachaRankVideos(
    gachaId: string,
    rankId: string,
    body: AdminGachaRankVideosSet,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminGachaRankMutationResult> {
    return this.gachaRankMutation(
      "PUT", gachaId, rankId, "videos", body, idempotencyKey, signal,
    );
  }

  unsetGachaRankVideo(
    gachaId: string,
    rankId: string,
    body: AdminGachaRankVideoUnset,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminGachaRankMutationResult> {
    return this.gachaRankMutation(
      "POST", gachaId, rankId, "video/unset", body, idempotencyKey, signal,
    );
  }

  previewPrizeImport(gachaId: string, versionId: string, body: AdminPrizeImportInput): Promise<AdminPrizeImportPlan> {
    return this.request("POST", `/catalog/gachas/${encodeURIComponent(gachaId)}/versions/${encodeURIComponent(versionId)}/prize-imports/preview`, { body });
  }

  applyPrizeImport(gachaId: string, versionId: string, body: AdminPrizeImportApplyInput, idempotencyKey: string): Promise<AdminPrizeImportResult> {
    return this.request("POST", `/catalog/gachas/${encodeURIComponent(gachaId)}/versions/${encodeURIComponent(versionId)}/prize-imports`, { body, idempotencyKey });
  }

  listPrizeImports(gachaId: string, versionId: string, before?: string): Promise<AdminPrizeImportHistory> {
    return this.request("GET", `/catalog/gachas/${encodeURIComponent(gachaId)}/versions/${encodeURIComponent(versionId)}/prize-imports${before ? `?before=${encodeURIComponent(before)}` : ""}`, {});
  }

  updatePrizeDisplay(gachaId: string, versionId: string, prizeId: string,
    body: { expected_revision: number; grade_label: string | null; display_name: string | null }, idempotencyKey: string,
  ): Promise<{ data: { revision: number } }> {
    return this.request("PATCH", `/catalog/gachas/${encodeURIComponent(gachaId)}/versions/${encodeURIComponent(versionId)}/prizes/${encodeURIComponent(prizeId)}/display`, { body, idempotencyKey });
  }

  previewDisplayCsv(gachaId: string, versionId: string, body: { file_name: string; content_base64: string }): Promise<PrizeDisplayPlan> {
    return this.request("POST", `/catalog/gachas/${encodeURIComponent(gachaId)}/versions/${encodeURIComponent(versionId)}/display-corrections/preview`, { body });
  }

  applyDisplayCsv(gachaId: string, versionId: string, body: { file_name: string; content_base64: string; plan_checksum: string }, idempotencyKey: string): Promise<{ data: { changed_count: number } }> {
    return this.request("POST", `/catalog/gachas/${encodeURIComponent(gachaId)}/versions/${encodeURIComponent(versionId)}/display-corrections/apply`, { body, idempotencyKey });
  }

  listGachaVersionPrizes(
    gachaId: string,
    versionId: string,
    signal?: AbortSignal,
  ): Promise<AdminGachaVersionPrizeCollection> {
    return this.gachaVersionResourceRequest(
      "GET", gachaId, versionId, "prizes", null, null, null, signal,
    );
  }

  removeGachaDraftPrize(gachaId: string, versionId: string, prizeId: string,
    body: AdminGachaDraftPrizeRemove, idempotencyKey: string,
  ): Promise<AdminGachaDraftPrizeRemovalResult> {
    return this.request("DELETE", `/catalog/gachas/${encodeURIComponent(gachaId)}/versions/${encodeURIComponent(versionId)}/prizes/${encodeURIComponent(prizeId)}`, { body, idempotencyKey });
  }

  createGachaRankPrize(
    gachaId: string,
    versionId: string,
    rankId: string,
    body: AdminGachaVersionPrizeCreate,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminCatalogPrize>> {
    return this.gachaRankPrizeMutation(
      "POST", gachaId, versionId, rankId, null, body, idempotencyKey, signal,
    );
  }

  updatePrizeExternalId(gachaId: string, versionId: string, rankId: string, prizeId: string,
    body: AdminPrizeExternalIdUpdate, idempotencyKey: string,
  ): Promise<AdminCatalogMutationResult<AdminCatalogPrize>> {
    return this.request("PUT", `/catalog/gachas/${encodeURIComponent(gachaId)}/versions/${encodeURIComponent(versionId)}/ranks/${encodeURIComponent(rankId)}/prizes/${encodeURIComponent(prizeId)}`, { body, idempotencyKey });
  }

  updateGachaRankPrize(
    gachaId: string,
    versionId: string,
    rankId: string,
    prizeId: string,
    body: AdminGachaVersionPrizeUpdate,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminCatalogPrize>> {
    return this.gachaRankPrizeMutation(
      "PUT", gachaId, versionId, rankId, prizeId, body, idempotencyKey, signal,
    );
  }

  createCatalogGachaDraft(
    gachaId: string,
    body: AdminCatalogGachaVersionCreate,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminCatalogGachaVersionRepresentation>> {
    return this.gachaVersionMutation(
      "POST",
      gachaId,
      null,
      null,
      body,
      idempotencyKey,
      signal,
    );
  }

  cloneCatalogGachaDraft(
    gachaId: string,
    sourceVersionId: string,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminCatalogGachaVersionRepresentation>> {
    return this.gachaVersionMutation(
      "POST",
      gachaId,
      sourceVersionId,
      "clone",
      {},
      idempotencyKey,
      signal,
    );
  }

  updateCatalogGachaDraft(
    gachaId: string,
    versionId: string,
    body: AdminCatalogGachaVersionUpdate,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminCatalogGachaVersionRepresentation>> {
    return this.gachaVersionMutation(
      "PUT",
      gachaId,
      versionId,
      null,
      body,
      idempotencyKey,
      signal,
    );
  }

  discardCatalogGachaDraft(
    gachaId: string,
    versionId: string,
    expectedRevision: number,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminCatalogGachaVersionRepresentation>> {
    return this.gachaVersionMutation(
      "POST",
      gachaId,
      versionId,
      "archive",
      { expected_revision: expectedRevision },
      idempotencyKey,
      signal,
    );
  }

  listGachaPublishedProbabilityCandidates(
    gachaId: string,
    gachaVersionId: string,
    query: Pick<AdminCatalogQuery, "cursor" | "direction" | "limit"> = {},
    signal?: AbortSignal,
  ): Promise<AdminCatalogCollection<AdminGachaPublishedProbabilityCandidate>> {
    const path = this.gachaVersionPublishPath(gachaId, gachaVersionId);
    if (path === null) {
      return Promise.reject(
        new AdminApiError(404, "CATALOG_RESOURCE_NOT_FOUND", null, null, false),
      );
    }
    const parameters = new URLSearchParams();
    for (const [name, value] of Object.entries(query)) {
      if (value !== undefined && value !== "") parameters.set(name, String(value));
    }
    const suffix = parameters.size > 0 ? `?${parameters.toString()}` : "";
    return this.request(
      "GET",
      `${path}/published-probability-candidates${suffix}`,
      { signal },
    );
  }

  getGachaProbabilitySelection(
    gachaId: string,
    gachaVersionId: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogDetail<AdminGachaProbabilitySelection>> {
    const path = this.gachaVersionPublishPath(gachaId, gachaVersionId);
    if (path === null) {
      return Promise.reject(
        new AdminApiError(404, "CATALOG_RESOURCE_NOT_FOUND", null, null, false),
      );
    }
    return this.request("GET", `${path}/probability-selection`, { signal });
  }

  selectGachaPublishedProbability(
    gachaId: string,
    gachaVersionId: string,
    body: AdminGachaProbabilitySelectionRequest,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminCatalogGachaVersionRepresentation>> {
    const path = this.gachaVersionPublishPath(gachaId, gachaVersionId);
    if (path === null || !isIdempotencyKey(idempotencyKey)) {
      return Promise.reject(
        new AdminApiError(422, "CATALOG_MUTATION_INVALID", null, null, false),
      );
    }
    return this.request("PUT", `${path}/probability-selection`, {
      body,
      idempotencyKey,
      signal,
    });
  }

  preflightGachaVersionPublish(
    gachaId: string,
    gachaVersionId: string,
    body: AdminGachaPublishPreflightRequest,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminGachaPublishPreflight>> {
    const path = this.gachaVersionPublishPath(gachaId, gachaVersionId);
    if (path === null || !isIdempotencyKey(idempotencyKey)) {
      return Promise.reject(
        new AdminApiError(422, "CATALOG_MUTATION_INVALID", null, null, false),
      );
    }
    return this.request("POST", `${path}/publish-preflight`, {
      body,
      idempotencyKey,
      signal,
    });
  }

  getGachaPublishState(
    gachaId: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogDetail<AdminGachaPublishState>> {
    if (!isGachaIdentifier(gachaId)) {
      return Promise.reject(
        new AdminApiError(404, "CATALOG_RESOURCE_NOT_FOUND", null, null, false),
      );
    }
    return this.request(
      "GET",
      `/catalog/gachas/${encodeURIComponent(gachaId)}/publish-state`,
      { signal },
    );
  }

  getGachaSalesState(
    gachaId: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogDetail<AdminGachaSalesState>> {
    if (!isGachaIdentifier(gachaId)) {
      return Promise.reject(
        new AdminApiError(404, "CATALOG_RESOURCE_NOT_FOUND", null, null, false),
      );
    }
    return this.request(
      "GET",
      `/catalog/gachas/${encodeURIComponent(gachaId)}/sales-state`,
      { signal },
    );
  }

  preflightGachaSalesPause(
    gachaId: string,
    body: AdminGachaSalesPauseRequest,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminGachaSalesPreflight>> {
    return this.gachaSalesMutation<
      AdminGachaSalesPauseRequest,
      AdminGachaSalesPreflight
    >(
      gachaId,
      "sales-pause/preflight",
      body,
      idempotencyKey,
      signal,
    );
  }

  pauseGachaSales(
    gachaId: string,
    body: AdminGachaSalesPauseRequest,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminGachaSalesState>> {
    return this.gachaSalesMutation<
      AdminGachaSalesPauseRequest,
      AdminGachaSalesState
    >(
      gachaId,
      "sales-pause",
      body,
      idempotencyKey,
      signal,
    );
  }

  preflightGachaSalesResume(
    gachaId: string,
    body: AdminGachaSalesResumeRequest,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminGachaSalesPreflight>> {
    return this.gachaSalesMutation<
      AdminGachaSalesResumeRequest,
      AdminGachaSalesPreflight
    >(
      gachaId,
      "sales-resume/preflight",
      body,
      idempotencyKey,
      signal,
    );
  }

  resumeGachaSales(
    gachaId: string,
    body: AdminGachaSalesResumeRequest,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminGachaSalesState>> {
    return this.gachaSalesMutation<
      AdminGachaSalesResumeRequest,
      AdminGachaSalesState
    >(
      gachaId,
      "sales-resume",
      body,
      idempotencyKey,
      signal,
    );
  }

  getGachaUnpublishState(
    gachaId: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogDetail<AdminGachaUnpublishState>> {
    if (!isGachaIdentifier(gachaId)) {
      return Promise.reject(
        new AdminApiError(404, "CATALOG_RESOURCE_NOT_FOUND", null, null, false),
      );
    }
    return this.request(
      "GET",
      `/catalog/gachas/${encodeURIComponent(gachaId)}/unpublish-state`,
      { signal },
    );
  }

  preflightGachaUnpublish(
    gachaId: string,
    body: AdminGachaUnpublishRequest,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminGachaUnpublishPreflight>> {
    return this.gachaSalesMutation<
      AdminGachaUnpublishRequest,
      AdminGachaUnpublishPreflight
    >(gachaId, "unpublish/preflight", body, idempotencyKey, signal);
  }

  unpublishGacha(
    gachaId: string,
    body: AdminGachaUnpublishRequest,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminGachaUnpublishState>> {
    return this.gachaSalesMutation<
      AdminGachaUnpublishRequest,
      AdminGachaUnpublishState
    >(gachaId, "unpublish", body, idempotencyKey, signal);
  }

  publishGachaVersionImmediately(
    gachaId: string,
    gachaVersionId: string,
    body: AdminGachaImmediatePublishRequest,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminGachaImmediatePublish>> {
    const path = this.gachaVersionPublishPath(gachaId, gachaVersionId);
    if (path === null || !isIdempotencyKey(idempotencyKey)) {
      return Promise.reject(
        new AdminApiError(422, "CATALOG_MUTATION_INVALID", null, null, false),
      );
    }
    return this.request("POST", `${path}/publish`, {
      body,
      idempotencyKey,
      signal,
    });
  }

  getGachaPublishSchedule(
    gachaId: string,
    gachaVersionId: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogDetail<AdminGachaPublishSchedule | null>> {
    const path = this.gachaVersionPublishPath(gachaId, gachaVersionId);
    if (path === null) {
      return Promise.reject(
        new AdminApiError(404, "CATALOG_RESOURCE_NOT_FOUND", null, null, false),
      );
    }
    return this.request("GET", `${path}/publish-schedule`, { signal });
  }

  preflightGachaVersionPublishSchedule(
    gachaId: string,
    gachaVersionId: string,
    body: AdminGachaPublishScheduleRequest,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminGachaPublishSchedulePreflight>> {
    const path = this.gachaVersionPublishPath(gachaId, gachaVersionId);
    if (path === null || !isIdempotencyKey(idempotencyKey)) {
      return Promise.reject(
        new AdminApiError(422, "CATALOG_MUTATION_INVALID", null, null, false),
      );
    }
    return this.request("POST", `${path}/publish-schedule/preflight`, {
      body,
      idempotencyKey,
      signal,
    });
  }

  scheduleGachaVersionPublish(
    gachaId: string,
    gachaVersionId: string,
    body: AdminGachaPublishScheduleRequest,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminGachaPublishSchedule>> {
    const path = this.gachaVersionPublishPath(gachaId, gachaVersionId);
    if (path === null || !isIdempotencyKey(idempotencyKey)) {
      return Promise.reject(
        new AdminApiError(422, "CATALOG_MUTATION_INVALID", null, null, false),
      );
    }
    return this.request("POST", `${path}/publish-schedule`, {
      body,
      idempotencyKey,
      signal,
    });
  }

  cancelGachaVersionPublishSchedule(
    gachaId: string,
    gachaVersionId: string,
    scheduleId: string,
    body: AdminGachaPublishScheduleCancelRequest,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminGachaPublishSchedule>> {
    const path = this.gachaVersionPublishPath(gachaId, gachaVersionId);
    if (
      path === null ||
      !isOpaqueId(scheduleId) ||
      !isIdempotencyKey(idempotencyKey)
    ) {
      return Promise.reject(
        new AdminApiError(422, "CATALOG_MUTATION_INVALID", null, null, false),
      );
    }
    return this.request(
      "POST",
      `${path}/publish-schedule/${encodeURIComponent(scheduleId)}/cancel`,
      { body, idempotencyKey, signal },
    );
  }

  listCatalogProbabilityVersions(
    gachaId: string,
    gachaVersionId: string,
    query: AdminCatalogQuery,
    signal?: AbortSignal,
  ): Promise<AdminCatalogCollection<AdminCatalogProbabilityVersion>> {
    const path = this.probabilityVersionPath(gachaId, gachaVersionId);
    if (path === null) {
      return Promise.reject(
        new AdminApiError(404, "CATALOG_RESOURCE_NOT_FOUND", null, null, false),
      );
    }
    const parameters = new URLSearchParams();
    for (const [name, value] of Object.entries(query)) {
      if (value !== undefined && value !== "") parameters.set(name, String(value));
    }
    const suffix = parameters.size > 0 ? `?${parameters.toString()}` : "";
    return this.request("GET", `${path}${suffix}`, { signal });
  }

  getCatalogProbabilityVersion(
    gachaId: string,
    gachaVersionId: string,
    probabilityVersionId: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogDetail<AdminCatalogProbabilityVersion>> {
    const path = this.probabilityVersionPath(
      gachaId,
      gachaVersionId,
      probabilityVersionId,
    );
    if (path === null) {
      return Promise.reject(
        new AdminApiError(404, "CATALOG_RESOURCE_NOT_FOUND", null, null, false),
      );
    }
    return this.request("GET", path, { signal });
  }

  createCatalogProbabilityDraft(
    gachaId: string,
    gachaVersionId: string,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminCatalogProbabilityVersion>> {
    return this.probabilityVersionMutation(
      "POST",
      gachaId,
      gachaVersionId,
      null,
      null,
      {},
      idempotencyKey,
      signal,
    );
  }

  cloneCatalogProbabilityDraft(
    gachaId: string,
    gachaVersionId: string,
    probabilityVersionId: string,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminCatalogProbabilityVersion>> {
    return this.probabilityVersionMutation(
      "POST",
      gachaId,
      gachaVersionId,
      probabilityVersionId,
      "clone",
      {},
      idempotencyKey,
      signal,
    );
  }

  replaceCatalogProbabilityEntries(
    gachaId: string,
    gachaVersionId: string,
    probabilityVersionId: string,
    body: AdminCatalogProbabilityEntriesReplace,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminCatalogProbabilityVersion>> {
    return this.probabilityVersionMutation(
      "PUT",
      gachaId,
      gachaVersionId,
      probabilityVersionId,
      "entries",
      body,
      idempotencyKey,
      signal,
    );
  }

  validateCatalogProbabilityDraft(
    gachaId: string,
    gachaVersionId: string,
    probabilityVersionId: string,
    expectedRevision: number,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminCatalogProbabilityVersion>> {
    return this.probabilityVersionMutation(
      "POST",
      gachaId,
      gachaVersionId,
      probabilityVersionId,
      "validate",
      { expected_revision: expectedRevision },
      idempotencyKey,
      signal,
    );
  }

  preflightCatalogProbabilityPublish(
    gachaId: string,
    gachaVersionId: string,
    probabilityVersionId: string,
    expectedRevision: number,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminCatalogProbabilityVersion>> {
    return this.probabilityVersionMutation(
      "POST",
      gachaId,
      gachaVersionId,
      probabilityVersionId,
      "publish-preflight",
      { expected_revision: expectedRevision },
      idempotencyKey,
      signal,
    );
  }

  publishCatalogProbabilityDraft(
    gachaId: string,
    gachaVersionId: string,
    probabilityVersionId: string,
    expectedRevision: number,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminCatalogProbabilityVersion>> {
    return this.probabilityVersionMutation(
      "POST",
      gachaId,
      gachaVersionId,
      probabilityVersionId,
      "publish",
      { expected_revision: expectedRevision },
      idempotencyKey,
      signal,
    );
  }

  discardCatalogProbabilityDraft(
    gachaId: string,
    gachaVersionId: string,
    probabilityVersionId: string,
    expectedRevision: number,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminCatalogProbabilityVersion>> {
    return this.probabilityVersionMutation(
      "POST",
      gachaId,
      gachaVersionId,
      probabilityVersionId,
      "archive",
      { expected_revision: expectedRevision },
      idempotencyKey,
      signal,
    );
  }

  login(body: AdminLoginRequest, signal?: AbortSignal): Promise<AdminLoginResult> {
    return this.request("POST", "/auth/login", { body, signal });
  }

  acceptInvitation(
    body: AdminInvitationAcceptanceRequest,
    signal?: AbortSignal,
  ): Promise<AdminLoginResult> {
    return this.request("POST", "/auth/invitations/accept", { body, signal });
  }

  getAuthenticationPolicy(
    signal?: AbortSignal,
  ): Promise<AdminAuthenticationPolicyResponse> {
    return this.request("GET", "/auth/policy", { signal });
  }

  updateAuthenticationPolicy(
    body: AdminAuthenticationPolicyUpdate,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminAuthenticationPolicyMutationResult> {
    if (!isIdempotencyKey(idempotencyKey)) {
      return Promise.reject(
        new AdminApiError(422, "ADMIN_AUTHENTICATION_POLICY_INVALID", null, null, false),
      );
    }
    return this.request("PUT", "/auth/policy", {
      body,
      idempotencyKey,
      signal,
    });
  }

  createAdminAccount(
    body: AdminAccountCreate,
    signal?: AbortSignal,
  ): Promise<AdminAccountCreateResponse> {
    return this.request("POST", "/auth/admins", { body, signal });
  }

  verifyMfa(
    transactionToken: string,
    body: AdminMfaVerifyRequest,
    signal?: AbortSignal,
  ): Promise<AdminSession> {
    return this.request("POST", "/auth/mfa/verify", {
      body,
      signal,
      transactionToken,
    });
  }

  beginTotp(
    transactionToken: string,
    signal?: AbortSignal,
  ): Promise<TotpEnrollment> {
    return this.request("POST", "/auth/mfa/totp", {
      body: {},
      signal,
      transactionToken,
    });
  }

  confirmTotp(
    transactionToken: string,
    body: TotpConfirmation,
    signal?: AbortSignal,
  ): Promise<AdminEnrollmentResult> {
    return this.request("POST", "/auth/mfa/totp/confirm", {
      body,
      signal,
      transactionToken,
    });
  }

  createWebauthnOptions(
    transactionToken: string,
    body: WebauthnOptionsRequest,
    signal?: AbortSignal,
  ): Promise<WebauthnOptions> {
    return this.request("POST", "/auth/mfa/webauthn/options", {
      body,
      signal,
      transactionToken,
    });
  }

  registerWebauthn(
    transactionToken: string,
    body: WebauthnRegistration,
    signal?: AbortSignal,
  ): Promise<AdminEnrollmentResult> {
    return this.request("POST", "/auth/mfa/webauthn", {
      body,
      signal,
      transactionToken,
    });
  }

  regenerateRecoveryCodes(signal?: AbortSignal): Promise<RecoveryCodes> {
    return this.request("POST", "/auth/mfa/recovery-codes/regenerate", {
      body: {},
      signal,
    });
  }

  createReauthenticationWebauthnOptions(
    signal?: AbortSignal,
  ): Promise<WebauthnOptions> {
    return this.request("POST", "/auth/reauthenticate/webauthn/options", {
      body: {},
      signal,
    });
  }

  reauthenticate(
    body: AdminReauthenticationRequest,
    signal?: AbortSignal,
  ): Promise<AdminReauthenticationResponse> {
    return this.request("POST", "/auth/reauthenticate", { body, signal });
  }

  async logout(signal?: AbortSignal): Promise<void> {
    await this.request("POST", "/auth/logout", { body: {}, signal });
  }

  listQaPlans(
    query: AdminQaQuery,
    signal?: AbortSignal,
  ): Promise<AdminQaPlanCollection> {
    return this.qaList<AdminQaPlanCollection>("/qa/plans", query, signal);
  }

  getQaPlan(id: string, signal?: AbortSignal): Promise<AdminQaPlanDetail> {
    if (!isOpaqueId(id)) {
      return Promise.reject(
        new AdminApiError(422, "QA_CONFIGURATION_INVALID", null, null, false),
      );
    }
    return this.request("GET", `/qa/plans/${id}`, { signal });
  }

  createQaPlan(
    body: AdminQaPlanCreate,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminQaMutationResult<AdminQaPlanDetail>> {
    return this.qaMutation("POST", "/qa/plans", body, idempotencyKey, signal);
  }

  updateQaPlan(
    id: string,
    body: AdminQaPlanUpdate,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminQaMutationResult<AdminQaPlanDetail>> {
    return this.qaMutation(
      "PUT",
      `/qa/plans/${id}`,
      body,
      idempotencyKey,
      signal,
    );
  }

  transitionQaPlan(
    id: string,
    action: "enable" | "disable" | "archive",
    revision: number,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminQaMutationResult<AdminQaPlanDetail>> {
    return this.qaMutation(
      "POST",
      `/qa/plans/${id}/${action}`,
      { revision },
      idempotencyKey,
      signal,
    );
  }

  preflightQaPlan(id: string, signal?: AbortSignal): Promise<AdminQaPreflight> {
    if (!isOpaqueId(id)) {
      return Promise.reject(
        new AdminApiError(422, "QA_CONFIGURATION_INVALID", null, null, false),
      );
    }
    return this.request("GET", `/qa/plans/${id}/preflight`, { signal });
  }

  assignQaTestUser(
    planId: string,
    userId: string,
    revision: number,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminQaMutationResult<AdminQaPlanDetail>> {
    return this.qaMutation(
      "POST",
      `/qa/plans/${planId}/assignments`,
      { revision, user_id: userId },
      idempotencyKey,
      signal,
    );
  }

  unassignQaTestUser(
    planId: string,
    userId: string,
    revision: number,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminQaMutationResult<AdminQaPlanDetail>> {
    return this.qaMutation(
      "POST",
      `/qa/plans/${planId}/assignments/unassign`,
      { revision, user_id: userId },
      idempotencyKey,
      signal,
    );
  }

  listQaTestUsers(
    query: AdminQaQuery,
    signal?: AbortSignal,
  ): Promise<AdminQaTestUserCollection> {
    return this.qaList<AdminQaTestUserCollection>("/qa/test-users", query, signal);
  }

  getQaTestUserMode(
    userId: string,
    signal?: AbortSignal,
  ): Promise<AdminQaTestUserModeEnvelope> {
    if (!isOpaqueId(userId)) {
      return Promise.reject(
        new AdminApiError(422, "QA_CONFIGURATION_INVALID", null, null, false),
      );
    }
    return this.request("GET", `/users/${userId}/qa-mode`, { signal });
  }

  searchQaTestUserCandidates(
    query: AdminQaQuery,
    signal?: AbortSignal,
  ): Promise<AdminQaTestUserCollection> {
    return this.qaList<AdminQaTestUserCollection>(
      "/qa/test-user-candidates",
      query,
      signal,
    );
  }

  saveQaTestUser(
    userId: string,
    body: AdminQaTestUserSave,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminQaMutationResult<AdminQaTestUser>> {
    return this.qaMutation(
      "PUT",
      `/qa/test-users/${userId}`,
      body,
      idempotencyKey,
      signal,
    );
  }

  disableQaTestUser(
    userId: string,
    revision: number,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminQaMutationResult<AdminQaTestUser>> {
    return this.qaMutation(
      "POST",
      `/qa/test-users/${userId}/disable`,
      { revision },
      idempotencyKey,
      signal,
    );
  }

  getQaGachaGuarantees(
    gachaId: string,
    signal?: AbortSignal,
  ): Promise<AdminQaGachaGuaranteeCollection> {
    if (!isGachaIdentifier(gachaId)) {
      return Promise.reject(
        new AdminApiError(422, "QA_CONFIGURATION_INVALID", null, null, false),
      );
    }
    return this.request("GET", `/catalog/gachas/${gachaId}/qa-guarantees`, { signal });
  }

  saveQaGachaGuarantee(
    gachaId: string,
    body: AdminQaGachaGuaranteeSave,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminQaMutationResult<AdminQaGachaGuaranteeAssignment>> {
    if (!isGachaIdentifier(gachaId) || !isIdempotencyKey(idempotencyKey)) {
      return Promise.reject(
        new AdminApiError(422, "QA_CONFIGURATION_INVALID", null, null, false),
      );
    }
    return this.request("PUT", `/catalog/gachas/${gachaId}/qa-guarantees`, {
      body,
      idempotencyKey,
      signal,
    });
  }

  disableQaGachaGuarantee(
    gachaId: string,
    userId: string,
    revision: number,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminQaMutationResult<AdminQaGachaGuaranteeAssignment>> {
    if (
      !isGachaIdentifier(gachaId) ||
      !isOpaqueId(userId) ||
      !isIdempotencyKey(idempotencyKey)
    ) {
      return Promise.reject(
        new AdminApiError(422, "QA_CONFIGURATION_INVALID", null, null, false),
      );
    }
    return this.request(
      "POST",
      `/catalog/gachas/${gachaId}/qa-guarantees/${userId}/disable`,
      { body: { revision }, idempotencyKey, signal },
    );
  }

  preflightQaExecution(
    planId: string,
    body: import("./generated").AdminQaExecutionRequest,
    signal?: AbortSignal,
  ): Promise<import("./generated").AdminQaExecutionPreflight> {
    return this.request("POST", `/qa/plans/${planId}/executions/preflight`, {
      body,
      signal,
    });
  }

  executeQaDraw(
    planId: string,
    body: import("./generated").AdminQaExecutionRequest,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<import("./generated").AdminQaExecutionMutationResult> {
    return this.qaMutation(
      "POST",
      `/qa/plans/${planId}/executions`,
      body,
      idempotencyKey,
      signal,
    );
  }

  listQaExecutions(
    query: AdminQaQuery,
    signal?: AbortSignal,
  ): Promise<import("./generated").AdminQaExecutionCollection> {
    const parameters = new URLSearchParams();
    for (const [name, value] of Object.entries(query)) {
      if (value !== undefined && value !== "") parameters.set(name, String(value));
    }
    const suffix = parameters.size > 0 ? `?${parameters.toString()}` : "";
    return this.request("GET", `/qa-draw-executions${suffix}`, { signal });
  }

  getQaExecution(
    executionId: string,
    signal?: AbortSignal,
  ): Promise<import("./generated").AdminQaExecutionDetail> {
    return this.request("GET", `/qa-draw-executions/${executionId}`, { signal });
  }

  private qaList<T>(
    path: "/qa/plans" | "/qa/test-users" | "/qa/test-user-candidates",
    query: AdminQaQuery,
    signal?: AbortSignal,
  ): Promise<T> {
    const parameters = new URLSearchParams();
    for (const [name, value] of Object.entries(query)) {
      if (value !== undefined && value !== "") {
        parameters.set(name, String(value));
      }
    }
    const suffix = parameters.size > 0 ? `?${parameters.toString()}` : "";
    return this.request("GET", `${path}${suffix}`, { signal });
  }

  private qaMutation<TBody, TResult>(
    method: "POST" | "PUT",
    path: `/qa/${string}`,
    body: TBody,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminQaMutationResult<TResult>> {
    if (!isIdempotencyKey(idempotencyKey) || path.includes("..")) {
      return Promise.reject(
        new AdminApiError(422, "QA_CONFIGURATION_INVALID", null, null, false),
      );
    }
    return this.request(method, path, { body, idempotencyKey, signal });
  }

  private catalogList<T>(
    resource: AdminCatalogResource,
    query: AdminCatalogQuery,
    signal?: AbortSignal,
  ): Promise<AdminCatalogCollection<T>> {
    const parameters = new URLSearchParams();
    for (const [name, value] of Object.entries(query)) {
      if (value !== undefined && value !== "") {
        parameters.set(name, String(value));
      }
    }
    const suffix = parameters.size > 0 ? `?${parameters.toString()}` : "";
    return this.request("GET", `/catalog/${resource}${suffix}`, { signal });
  }

  private catalogDetail<T>(
    resource: AdminCatalogResource,
    id: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogDetail<T>> {
    if (!(resource === "gachas" ? isGachaIdentifier(id) : isOpaqueId(id))) {
      return Promise.reject(
        new AdminApiError(404, "CATALOG_RESOURCE_NOT_FOUND", null, null, false),
      );
    }
    return this.request("GET", `/catalog/${resource}/${encodeURIComponent(id)}`, {
      signal,
    });
  }

  private catalogMutation<TBody, TResult>(
    method: "POST" | "PUT",
    resource: AdminCatalogResource,
    id: string | null,
    body: TBody,
    idempotencyKey: string,
    signal?: AbortSignal,
    mediaType?: "video",
  ): Promise<AdminCatalogMutationResult<TResult>> {
    if (
      (id !== null && !(resource === "gachas" ? isGachaIdentifier(id) : isOpaqueId(id))) ||
      !isIdempotencyKey(idempotencyKey)
    ) {
      return Promise.reject(
        new AdminApiError(422, "CATALOG_MUTATION_INVALID", null, null, false),
      );
    }
    const suffix = id === null ? "" : `/${encodeURIComponent(id)}`;
    return this.request(method, `/catalog/${resource}${suffix}${mediaType ? "?media_type=video" : ""}`, {
      body,
      idempotencyKey,
      signal,
    });
  }

  private gachaVersionResourceRequest<TResult>(
    method: "GET" | "POST" | "PUT",
    gachaId: string,
    versionId: string,
    resource: "prizes",
    resourceId: string | null,
    body: unknown,
    idempotencyKey: string | null,
    signal?: AbortSignal,
  ): Promise<TResult> {
    if (
      !isGachaIdentifier(gachaId) ||
      !isOpaqueId(versionId) ||
      (resourceId !== null && !isOpaqueId(resourceId)) ||
      (method !== "GET" && (idempotencyKey === null || !isIdempotencyKey(idempotencyKey)))
    ) {
      return Promise.reject(
        new AdminApiError(422, "CATALOG_MUTATION_INVALID", null, null, false),
      );
    }
    const suffix = resourceId === null ? "" : `/${encodeURIComponent(resourceId)}`;
    return this.request(
      method,
      `/catalog/gachas/${encodeURIComponent(gachaId)}/versions/${encodeURIComponent(versionId)}/${resource}${suffix}`,
      { body, idempotencyKey: idempotencyKey ?? undefined, signal },
    );
  }

  private gachaRankMutation<TResult>(
    method: "POST" | "PUT",
    gachaId: string,
    rankId: string,
    action: "video" | "videos" | "video/unset",
    body: unknown,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<TResult> {
    if (
      !isGachaIdentifier(gachaId) ||
      !isOpaqueId(rankId) ||
      !isIdempotencyKey(idempotencyKey)
    ) {
      return Promise.reject(
        new AdminApiError(422, "CATALOG_MUTATION_INVALID", null, null, false),
      );
    }
    return this.request(
      method,
      `/catalog/gachas/${encodeURIComponent(gachaId)}/ranks/${encodeURIComponent(rankId)}/${action}`,
      { body, idempotencyKey, signal },
    );
  }

  private gachaRankPrizeMutation<TResult>(
    method: "POST" | "PUT",
    gachaId: string,
    versionId: string,
    rankId: string,
    prizeId: string | null,
    body: unknown,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<TResult> {
    if (
      !isGachaIdentifier(gachaId) ||
      !isOpaqueId(versionId) ||
      !isOpaqueId(rankId) ||
      (prizeId !== null && !isOpaqueId(prizeId)) ||
      !isIdempotencyKey(idempotencyKey)
    ) {
      return Promise.reject(
        new AdminApiError(422, "CATALOG_MUTATION_INVALID", null, null, false),
      );
    }
    const suffix = prizeId === null ? "" : `/${encodeURIComponent(prizeId)}`;
    return this.request(
      method,
      `/catalog/gachas/${encodeURIComponent(gachaId)}/versions/${encodeURIComponent(versionId)}/ranks/${encodeURIComponent(rankId)}/prizes${suffix}`,
      { body, idempotencyKey, signal },
    );
  }

  private catalogArchive<TResult>(
    resource: AdminCatalogResource,
    id: string,
    expectedRevision: number,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<TResult>> {
    if (
      !(resource === "gachas" ? isGachaIdentifier(id) : isOpaqueId(id)) ||
      !Number.isSafeInteger(expectedRevision) ||
      expectedRevision < 1 ||
      !isIdempotencyKey(idempotencyKey)
    ) {
      return Promise.reject(
        new AdminApiError(422, "CATALOG_MUTATION_INVALID", null, null, false),
      );
    }
    return this.request("POST", `/catalog/${resource}/${encodeURIComponent(id)}/archive`, {
      body: { expected_revision: expectedRevision },
      idempotencyKey,
      signal,
    });
  }

  private gachaVersionList<T>(
    gachaId: string,
    query: AdminCatalogQuery,
    signal?: AbortSignal,
  ): Promise<AdminCatalogCollection<T>> {
    if (!isGachaIdentifier(gachaId)) {
      return Promise.reject(
        new AdminApiError(404, "CATALOG_RESOURCE_NOT_FOUND", null, null, false),
      );
    }
    const parameters = new URLSearchParams();
    for (const [name, value] of Object.entries(query)) {
      if (value !== undefined && value !== "") parameters.set(name, String(value));
    }
    const suffix = parameters.size > 0 ? `?${parameters.toString()}` : "";
    return this.request(
      "GET",
      `/catalog/gachas/${encodeURIComponent(gachaId)}/versions${suffix}`,
      { signal },
    );
  }

  private gachaVersionMutation<TBody>(
    method: "POST" | "PUT",
    gachaId: string,
    versionId: string | null,
    action: "clone" | "archive" | null,
    body: TBody,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminCatalogGachaVersionRepresentation>> {
    if (
      !isGachaIdentifier(gachaId) ||
      (versionId !== null && !isOpaqueId(versionId)) ||
      !isIdempotencyKey(idempotencyKey)
    ) {
      return Promise.reject(
        new AdminApiError(422, "CATALOG_MUTATION_INVALID", null, null, false),
      );
    }
    const versionPath = versionId === null
      ? ""
      : `/${encodeURIComponent(versionId)}`;
    const actionPath = action === null ? "" : `/${action}`;
    return this.request(
      method,
      `/catalog/gachas/${encodeURIComponent(gachaId)}/versions${versionPath}${actionPath}`,
      { body, idempotencyKey, signal },
    );
  }

  private gachaSalesMutation<TBody, TResult>(
    gachaId: string,
    action:
      | "sales-pause/preflight"
      | "sales-pause"
      | "sales-resume/preflight"
      | "sales-resume"
      | "unpublish/preflight"
      | "unpublish",
    body: TBody,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<TResult>> {
    if (!isGachaIdentifier(gachaId) || !isIdempotencyKey(idempotencyKey)) {
      return Promise.reject(
        new AdminApiError(422, "CATALOG_MUTATION_INVALID", null, null, false),
      );
    }
    return this.request(
      "POST",
      `/catalog/gachas/${encodeURIComponent(gachaId)}/${action}`,
      { body, idempotencyKey, signal },
    );
  }

  private probabilityVersionPath(
    gachaId: string,
    gachaVersionId: string,
    probabilityVersionId?: string,
  ): `/catalog/${string}` | null {
    if (
      !isGachaIdentifier(gachaId) ||
      !isOpaqueId(gachaVersionId) ||
      (probabilityVersionId !== undefined && !isOpaqueId(probabilityVersionId))
    ) {
      return null;
    }
    const root =
      `/catalog/gachas/${encodeURIComponent(gachaId)}` +
      `/versions/${encodeURIComponent(gachaVersionId)}/probability-versions`;
    return (probabilityVersionId === undefined
      ? root
      : `${root}/${encodeURIComponent(probabilityVersionId)}`) as `/catalog/${string}`;
  }

  private gachaVersionPublishPath(
    gachaId: string,
    gachaVersionId: string,
  ): `/catalog/${string}` | null {
    if (!isGachaIdentifier(gachaId) || !isOpaqueId(gachaVersionId)) {
      return null;
    }
    return (
      `/catalog/gachas/${encodeURIComponent(gachaId)}` +
      `/versions/${encodeURIComponent(gachaVersionId)}`
    ) as `/catalog/${string}`;
  }

  private probabilityVersionMutation<TBody>(
    method: "POST" | "PUT",
    gachaId: string,
    gachaVersionId: string,
    probabilityVersionId: string | null,
    action:
      | "clone"
      | "entries"
      | "validate"
      | "publish-preflight"
      | "publish"
      | "archive"
      | null,
    body: TBody,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminCatalogMutationResult<AdminCatalogProbabilityVersion>> {
    const path = this.probabilityVersionPath(
      gachaId,
      gachaVersionId,
      probabilityVersionId ?? undefined,
    );
    if (path === null || !isIdempotencyKey(idempotencyKey)) {
      return Promise.reject(
        new AdminApiError(422, "CATALOG_MUTATION_INVALID", null, null, false),
      );
    }
    return this.request(
      method,
      action === null ? path : `${path}/${action}`,
      { body, idempotencyKey, signal },
    );
  }

  listBannerImports(signal?: AbortSignal): Promise<AdminBannerImportCollection> {
    return this.request("GET", "/banner-management/imports", { signal });
  }

  createBannerImport(input: AdminBannerImportInput, idempotencyKey: string, signal?: AbortSignal): Promise<AdminBannerImportJob> {
    return this.request("POST", "/banner-management/imports", { body: input, idempotencyKey, signal });
  }

  bannerImport(id: string, signal?: AbortSignal): Promise<AdminBannerImportJob> {
    return this.request("GET", `/banner-management/imports/${encodeURIComponent(id)}`, { signal });
  }

  bannerImportFailures(id: string, signal?: AbortSignal): Promise<Blob> {
    return this.request("GET", `/banner-management/imports/${encodeURIComponent(id)}/failures`, { signal, responseFormat: "csv" });
  }

  listLineDeliveries(cursor = 0): Promise<LineDeliveryList> { return this.request("GET", `/line-deliveries?cursor=${cursor}`); }
  getLineDelivery(id: string, cursor = 0): Promise<LineDeliveryDetail> { return this.request("GET", `/line-deliveries/${encodeURIComponent(id)}?cursor=${cursor}`); }
  saveLineDelivery(id: string | null, body: LineDeliveryInput): Promise<LineDeliveryDetail> { return this.request(id ? "PUT" : "POST", `/line-deliveries${id ? "/" + encodeURIComponent(id) : ""}`, { body }); }
  actionLineDelivery(id: string, action: "cancel" | "duplicate", body: LineDeliveryRevision): Promise<LineDeliveryDetail> { return this.request("POST", `/line-deliveries/${encodeURIComponent(id)}/${action}`, { body }); }
  previewLineDelivery(body: LineDeliveryPreviewInput): Promise<LineDeliveryPreview> { return this.request("POST", "/line-deliveries/preview-count", { body }); }
  getLineDeliveryDefaults(): Promise<LineDeliveryDefaults> { return this.request("GET", "/line-deliveries/defaults"); }
  updateLineDeliveryDefaults(body: LineDeliveryDefaultsInput): Promise<LineDeliveryDefaults> { return this.request("PUT", "/line-deliveries/defaults", { body }); }
  resendLineDelivery(id: string, body: LineDeliveryResend): Promise<LineDeliveryResult> { return this.request("POST", `/line-deliveries/batches/${encodeURIComponent(id)}/resend`, { body }); }
  getLineQuota(): Promise<LineQuotaState> { return this.request("GET", "/line-deliveries/quota"); }
  confirmLineQuota(body: LineQuotaBaseline): Promise<LineQuotaState> { return this.request("POST", "/line-deliveries/quota/baseline", { body }); }
  haltLineQuota(body: LineQuotaHalt): Promise<LineQuotaState> { return this.request("POST", "/line-deliveries/quota/halt", { body }); }
  createLineMedia(body: LineMediaIntentInput): Promise<LineMediaIntent> { return this.request("POST", "/line-deliveries/media", { body }); }
  finalizeLineMedia(id: string): Promise<LineMediaAsset> { return this.request("POST", `/line-deliveries/media/${encodeURIComponent(id)}/finalize`); }

  getLineAutomatedSettings(): Promise<LineAutomatedCollection> {
    return this.request("GET", "/line-automated-settings");
  }

  listLineChat(page = 1, status = "", unread = false, search = ""): Promise<import("./generated").LineChatList> { return this.request("GET", `/line-chat?page=${page}&status=${encodeURIComponent(status)}&unread=${unread ? 1 : 0}&search=${encodeURIComponent(search)}`); }
  getLineChat(id: string, before = 0): Promise<import("./generated").LineChatDetail> { return this.request("GET", `/line-chat/${encodeURIComponent(id)}?before=${before}`); }
  readLineChat(id: string, through: number): Promise<import("./generated").LineChatResult> { return this.request("POST", `/line-chat/${encodeURIComponent(id)}/read`, { body: { through } }); }
  statusLineChat(id: string, status: "open" | "closed", expected_revision: number): Promise<import("./generated").LineChatResult> { return this.request("PUT", `/line-chat/${encodeURIComponent(id)}/status`, { body: { status, expected_revision } }); }
  replyLineChat(id: string, body: import("./generated").LineChatReplyInput): Promise<import("./generated").LineChatResult> { return this.request("POST", `/line-chat/${encodeURIComponent(id)}/replies`, { body }); }
  lineChatAttachment(id: string, message: string): Promise<Blob> { return this.request("GET", `/line-chat/${encodeURIComponent(id)}/attachments/${encodeURIComponent(message)}`, { responseFormat: "binary" }); }
  lineChatMedia(page = 1, kind?: import("./generated").LineMediaAsset["kind"]): Promise<import("./generated").LineChatMediaList> { return this.request("GET", `/line-chat/media?page=${page}${kind ? `&kind=${encodeURIComponent(kind)}` : ""}`); }
  lineTemplates(bot = "", category = "", page = 1): Promise<import("./generated").LineChatTemplateList> { const q = new URLSearchParams({ page: String(page), ...(bot ? { bot_id: bot } : {}), ...(category ? { category_id: category } : {}) }); return this.request("GET", `/line-templates?${q}`); }
  saveLineTemplate(kind: "templates" | "template-categories", id: string | null, body: import("./generated").LineChatTemplateInput | import("./generated").LineChatCategoryInput): Promise<import("./generated").LineChatTemplateResult> { return this.request(id ? "PUT" : "POST", `/line-${kind}${id ? "/" + encodeURIComponent(id) : ""}`, { body }); }
  deleteLineTemplate(kind: "templates" | "template-categories", id: string, body: import("./generated").LineChatDeleteInput): Promise<import("./generated").LineChatResult> { return this.request("DELETE", `/line-${kind}/${encodeURIComponent(id)}`, { body }); }

  updateLineAutomatedSettings(event: LineAutomatedSetting["event"], body: LineAutomatedInput): Promise<LineAutomatedCollection> {
    return this.request("PUT", `/line-automated-settings/${event}`, { body });
  }

  private async request<T>(
    method: "DELETE" | "GET" | "PATCH" | "POST" | "PUT",
    path:
      | `/line-chat${string}`
      | `/line-templates${string}`
      | `/line-template-categories${string}`
      | `/line-deliveries${string}`
      | `/line-bots${string}`
      | `/line-automated-settings${string}`
      | "/settings/line-login"
      | `/auth/${string}`
      | `/agencies${string}`
      | `/banner-management/${string}`
      | `/page-management/${string}`
      | `/point-purchase-plans${string}`
      | `/catalog/${string}`
      | `/inventory/${string}`
      | `/integrations/notion/${string}`
      | `/contact-inquiries${string}`
      | `/content/${string}`
      | `/identity/${string}`
      | `/mail-templates${string}`
      | `/member-ranks/${string}`
      | `/payments${string}`
      | `/qa/${string}`
      | `/qa-draw-executions${string}`
      | `/reports/dashboard/${string}`
      | "/reports/export-jobs"
      | "/reports/exports/stream"
      | `/reports/export-jobs/${string}`
      | "/settings/shipping-minimum-points"
      | "/settings/referral-points"
      | `/settings/member-ranks${string}`
      | "/settings/pre-registration"
      | "/settings/pre-registration/preview"
      | "/settings/pre-registration/activate"
      | "/settings/gacha-notices"
      | `/shipping-requests${string}`
      | `/user-prizes${string}`
      | `/user-tags${string}`
      | `/users${string}`,
    options: RequestOptions = {},
  ): Promise<T> {
    if (
      (!path.startsWith("/auth/") &&
        !path.startsWith("/line-deliveries") &&
        !path.startsWith("/line-chat") &&
        !path.startsWith("/line-templates") &&
        !path.startsWith("/line-template-categories") &&
        !path.startsWith("/line-bots") &&
        !path.startsWith("/line-automated-settings") &&
        path !== "/settings/line-login" &&
        path !== "/agencies" &&
        !path.startsWith("/agencies?") &&
        !path.startsWith("/agencies/") &&
        !path.startsWith("/banner-management/") &&
        !path.startsWith("/page-management/") &&
        !path.startsWith("/point-purchase-plans") &&
        !path.startsWith("/catalog/") &&
        !path.startsWith("/inventory/") &&
        !path.startsWith("/integrations/notion/") &&
        !path.startsWith("/contact-inquiries") &&
        !path.startsWith("/content/") &&
        !path.startsWith("/identity/") &&
        !path.startsWith("/mail-templates") &&
        !path.startsWith("/member-ranks/") &&
        path !== "/payments" &&
        !path.startsWith("/payments?") &&
        !path.startsWith("/payments/") &&
        !path.startsWith("/qa/") &&
        !path.startsWith("/qa-draw-executions") &&
        !path.startsWith("/reports/dashboard/") &&
        path !== "/reports/export-jobs" && !path.startsWith("/reports/export-jobs/") &&
        path !== "/reports/exports/stream" &&
        path !== "/settings/shipping-minimum-points" &&
        path !== "/settings/referral-points" &&
        path !== "/settings/member-ranks" &&
        path !== "/settings/member-ranks/scheduled" &&
        path !== "/settings/member-ranks/revisions" &&
        !path.startsWith("/settings/member-ranks/revisions?") &&
        path !== "/settings/pre-registration" &&
        path !== "/settings/pre-registration/preview" &&
        path !== "/settings/pre-registration/activate" &&
        path !== "/settings/gacha-notices" &&
        !path.startsWith("/shipping-requests") &&
        path !== "/user-prizes" &&
        !path.startsWith("/user-prizes?") &&
        !path.startsWith("/user-prizes/") &&
        path !== "/user-tags" &&
        !path.startsWith("/user-tags?") &&
        !path.startsWith("/user-tags/") &&
        path !== "/users" &&
        !path.startsWith("/users?") &&
        !path.startsWith("/users/")) ||
      path.includes("://") ||
      path.includes("..")
    ) {
      throw new Error("Admin API path is outside the approved surface.");
    }
    const requestId = crypto.randomUUID();
    const headers = new Headers({
      Accept: options.responseFormat === "csv" ? "text/csv, application/problem+json" : "application/json, application/problem+json",
      "X-Request-Id": requestId,
    });
    if (method !== "GET") {
      const csrf = this.csrfToken();
      if (!csrf) {
        throw new AdminApiError(403, "CSRF_TOKEN_MISSING", requestId, null, false);
      }
      headers.set("Content-Type", "application/json");
      headers.set("X-XSRF-TOKEN", csrf);
    }
    if (options.transactionToken) {
      headers.set("X-Oripa-Auth-Transaction", options.transactionToken);
    }
    if (options.idempotencyKey) {
      headers.set("Idempotency-Key", options.idempotencyKey);
    }

    const timeout = new AbortController();
    const timeoutId = window.setTimeout(() => timeout.abort("timeout"), REQUEST_TIMEOUT_MS);
    const abort = () => timeout.abort(options.signal?.reason);
    if (options.signal?.aborted) {
      abort();
    } else {
      options.signal?.addEventListener("abort", abort, { once: true });
    }
    try {
      timeout.signal.throwIfAborted();
      const response = await this.fetchImplementation.call(
        globalThis,
        `${ADMIN_API_BASE_PATH}${path}`,
        {
          body: method === "GET" ? undefined : JSON.stringify(options.body ?? {}),
          cache: "no-store",
          credentials: "include",
          headers,
          method,
          redirect: "error",
          signal: timeout.signal,
        },
      );
      const responseRequestId = response.headers.get("X-Request-Id") ?? requestId;
      if (!response.ok) {
        throw await toAdminApiError(response, responseRequestId);
      }
      if (response.status === 204) {
        return undefined as T;
      }
      if (options.responseFormat === "csv" || options.responseFormat === "binary") {
        return (await response.blob()) as T;
      }
      return (await response.json()) as T;
    } catch (error) {
      if (error instanceof AdminApiError) {
        throw error;
      }
      if (timeout.signal.aborted) {
        throw new AdminApiError(0, "REQUEST_ABORTED", requestId, null, true);
      }
      throw new AdminApiError(0, "NETWORK_ERROR", requestId, null, true);
    } finally {
      window.clearTimeout(timeoutId);
      options.signal?.removeEventListener("abort", abort);
    }
  }

  private async requestCsv(
    path: "/shipping-requests/export",
    body: { shipping_ids: string[] },
    signal?: AbortSignal,
  ): Promise<{ blob: Blob; filename: string }> {
    const requestId = crypto.randomUUID();
    const csrf = this.csrfToken();
    if (!csrf) {
      throw new AdminApiError(403, "CSRF_TOKEN_MISSING", requestId, null, false);
    }
    const timeout = new AbortController();
    const timeoutId = window.setTimeout(() => timeout.abort("timeout"), REQUEST_TIMEOUT_MS);
    const abort = () => timeout.abort(signal?.reason);
    if (signal?.aborted) abort();
    else signal?.addEventListener("abort", abort, { once: true });
    try {
      const response = await this.fetchImplementation.call(
        globalThis,
        `${ADMIN_API_BASE_PATH}${path}`,
        {
          body: JSON.stringify(body),
          cache: "no-store",
          credentials: "include",
          headers: new Headers({
            Accept: "text/csv, application/problem+json",
            "Content-Type": "application/json",
            "X-Request-Id": requestId,
            "X-XSRF-TOKEN": csrf,
          }),
          method: "POST",
          redirect: "error",
          signal: timeout.signal,
        },
      );
      const responseRequestId = response.headers.get("X-Request-Id") ?? requestId;
      if (!response.ok) throw await toAdminApiError(response, responseRequestId);
      return {
        blob: await response.blob(),
        filename: "oripa-v2-selected-shipping.csv",
      };
    } catch (error) {
      if (error instanceof AdminApiError) throw error;
      if (timeout.signal.aborted) {
        throw new AdminApiError(0, "REQUEST_ABORTED", requestId, null, true);
      }
      throw new AdminApiError(0, "NETWORK_ERROR", requestId, null, true);
    } finally {
      window.clearTimeout(timeoutId);
      signal?.removeEventListener("abort", abort);
    }
  }

  private dashboardReport<T>(
    path: `/reports/dashboard/${string}`,
    query: Record<string, number | string | undefined>,
    signal?: AbortSignal,
  ): Promise<T> {
    const parameters = new URLSearchParams();
    for (const [name, value] of Object.entries(query).sort(([left], [right]) =>
      left.localeCompare(right))) {
      if (value !== undefined) {
        parameters.set(name, String(value));
      }
    }
    return this.request("GET", `${path}?${parameters.toString()}`, { signal });
  }

  private paymentHistory(
    path: "/payments" | `/users/${string}/payments`,
    query: AdminPaymentQuery,
    signal?: AbortSignal,
  ): Promise<AdminPaymentCollection> {
    const parameters = new URLSearchParams({ limit: String(query.limit ?? 20) });
    if (query.cursor) parameters.set("cursor", query.cursor);
    if (query.status) parameters.set("status", query.status);
    if (query.payment_method) {
      parameters.set("payment_method", query.payment_method);
    }
    for (const key of ["provider", "progress", "from", "until"] as const) {
      if (query[key]) parameters.set(key, query[key]);
    }
    return this.request("GET", `${path}?${parameters.toString()}`, { signal });
  }

  private changeUserTag(
    method: "DELETE" | "POST",
    userId: string,
    tagId: string,
    input: AdminUserTagAssignmentChange,
    idempotencyKey: string,
    signal?: AbortSignal,
  ): Promise<AdminUserTagSetMutationResult> {
    if (!isOpaqueId(userId) || !isOpaqueId(tagId)) {
      return Promise.reject(new AdminApiError(404, "USER_TAG_NOT_FOUND", null, null, false));
    }
    return this.request(
      method,
      `/users/${encodeURIComponent(userId)}/tags/${encodeURIComponent(tagId)}`,
      { body: input, idempotencyKey, signal },
    );
  }
}

function isOpaqueId(value: string): boolean {
  return /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(
    value,
  );
}

function isGachaIdentifier(value: string): boolean {
  return /^[A-Za-z0-9]{11}$/.test(value) || isOpaqueId(value);
}

function isIdempotencyKey(value: string): boolean {
  return value.length > 0 && value.length <= 255 && !/[\u0000-\u001f\u007f]/.test(value);
}

export function readAdminCsrfCookie(): string | null {
  if (typeof document === "undefined") {
    return null;
  }
  for (const item of document.cookie.split(";")) {
    const [name, ...value] = item.trim().split("=");
    if (name === ADMIN_CSRF_COOKIE) {
      const token = decodeURIComponent(value.join("="));
      return /^[0-9a-f]{64}$/.test(token) ? token : null;
    }
  }
  return null;
}

async function toAdminApiError(
  response: Response,
  requestId: string,
): Promise<AdminApiError> {
  let problem: ProblemDetails & { error_csv_base64?: string; errors?: unknown; error_count?: number } = {};
  const contentType = response.headers.get("Content-Type") ?? "";
  if (contentType.includes("application/problem+json") || contentType.includes("application/json")) {
    const data: unknown = await response.json().catch(() => null);
    if (data && typeof data === "object" && !Array.isArray(data)) problem = data as typeof problem;
  }
  const retryHeader = response.headers.get("Retry-After");
  const retryAfter =
    problem.retry_after ??
    (retryHeader && /^\d+$/.test(retryHeader) ? Number(retryHeader) : null);
  return new AdminApiError(
    response.status,
    problem.code ?? statusCode(response.status),
    problem.request_id ?? requestId,
    retryAfter,
    problem.retryable === true,
    problem.code === "CSV_VALIDATION_FAILED" && Array.isArray(problem.errors) && typeof problem.error_count === "number"
      ? { code: "CSV_VALIDATION_FAILED", errors: problem.errors, error_count: problem.error_count }
      : null,
    problem.code === "CSV_VALIDATION_FAILED" && typeof problem.error_csv_base64 === "string" ? problem.error_csv_base64 : null,
    purchaseIssues(response.status, problem.code, problem.errors),
  );
}

function statusCode(status: number): string {
  if (status === 401) return "AUTHENTICATION_REQUIRED";
  if (status === 403) return "AUTHORIZATION_DENIED";
  if (status === 429) return "RATE_LIMITED";
  return "ADMIN_API_ERROR";
}

function publicErrorMessage(status: number, code: string): string {
  if (code === "PAYMENT_RANK_ADJUSTMENT_NOT_READY") return "M8連動未対応のため、購入ボーナス・ランクポイントの取消が必要な操作は記録できません。";
  if (code === "REFUND_POINTS_NOT_FULLY_UNUSED") return "対象ポイントに使用済み・失効・予約中のものがあります。";
  if (code === "REFUND_PAYMENT_NOT_SUCCEEDED") return "成立済みの決済のみ操作できます。";
  if (code === "PAYMENT_ADJUSTMENT_INPUT_INVALID") return "理由・確認事項・決済会社の参照番号を確認してください。";
  if (code === "CHARGEBACK_REVERSAL_ALREADY_RECORDED") return "このチャージバックの取消は記録済みです。";
  if (code === "IDEMPOTENCY_KEY_REUSED") return "同じキーで異なる操作内容が送信されました。";
  if (status === 401) return "管理セッションの有効期限が切れました。";
  if (status === 403 && code === "FRESH_AUTHENTICATION_REQUIRED") {
    return "この操作は旧認証要件で拒否されました。画面を再読み込みしてください。";
  }
  if (status === 403) return "この操作を実行する権限がありません。";
  if (status === 429) return "試行回数が上限に達しました。時間をおいてください。";
  if (code === "CATALOG_REVISION_CONFLICT") {
    return "別の操作で更新されています。最新状態を再取得してください。";
  }
  if (code === "CATALOG_PUBLISHED_REFERENCE_CONFLICT") {
    return "公開中Gachaから参照されているため、この項目は変更できません。";
  }
  if (code === "CATALOG_MUTATION_INVALID") {
    return "入力内容を確認してください。";
  }
  if (status === 409 || status === 412) {
    return "別の操作で更新されています。最新状態を再取得してください。";
  }
  if (code === "REQUEST_ABORTED") return "リクエストを中止しました。";
  if (code === "NETWORK_ERROR") return "管理APIへ接続できませんでした。";
  return "管理APIで処理できませんでした。";
}
