import { createHash } from "node:crypto";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const directory = dirname(fileURLToPath(import.meta.url));
const repository = resolve(directory, "../../..");
const contractPath = resolve(repository, "openapi/bundled/admin.openapi.json");
const outputPath = resolve(directory, "../src/lib/admin-api/generated.ts");
const check = process.argv.includes("--check");
const source = await readFile(contractPath, "utf8");
const contract = JSON.parse(source);

const operations = {
  gameLifecycle: ["get","/catalog/game-registry/lifecycle"],
  gameRetire: ["post","/catalog/game-registry/builds/{build_id}/retire"],
  gameReference: ["post","/catalog/game-gachas/{parent_id}/references"],
  gameRecovery: ["post","/catalog/game-gachas/{parent_id}/recovery"],
  gameConfirm: ["post","/catalog/game-gachas/{parent_id}/confirm"],
  gameProbe: ["post","/catalog/game-gachas/{parent_id}/probe"],
  gameList: ["get","/catalog/game-gachas"],
  gameRegister: ["post","/catalog/game-registry/games"],
  gameBuild: ["post","/catalog/game-registry/builds"],
  gameEnable: ["put","/catalog/game-registry/builds/{build_id}"],
  gameCreate: ["post","/catalog/game-gachas"],
  gameDetail: ["get","/catalog/game-gachas/{parent_id}"],
  gameEdit: ["put","/catalog/game-gachas/{parent_id}"],
  gameAddTier: ["post","/catalog/game-gachas/{parent_id}/tiers"],
  gameEditTier: ["put","/catalog/game-gachas/{parent_id}/tiers/{tier_id}"],
  gameRemoveTier: ["post","/catalog/game-gachas/{parent_id}/tiers/{tier_id}/remove"],
  gamePreview: ["post","/catalog/game-gachas/{parent_id}/tiers/{tier_id}/preview"],
  gameImport: ["post","/catalog/game-gachas/{parent_id}/tiers/{tier_id}/import"],
  gamePreflight: ["post","/catalog/game-gachas/{parent_id}/preflight"],
  gameAct: ["post","/catalog/game-gachas/{parent_id}/actions"],
  gamePrizes: ["get","/catalog/game-gachas/{parent_id}/tiers/{tier_id}/versions/{gacha_version_id}/prizes"],
  gameDisplay: ["patch","/catalog/game-gachas/{parent_id}/tiers/{tier_id}/versions/{gacha_version_id}/prizes/{prize_id}/display"],
  gameCorrectionPlan: ["post","/catalog/game-gachas/{parent_id}/tiers/{tier_id}/versions/{gacha_version_id}/display-corrections/preview"],
  gameCorrect: ["post","/catalog/game-gachas/{parent_id}/tiers/{tier_id}/versions/{gacha_version_id}/display-corrections/apply"],
  listAdminLineChat: ["get", "/line-chat"],
  listAdminLineChatMedia: ["get", "/line-chat/media"],
  getAdminLineChat: ["get", "/line-chat/{conversationId}"],
  readAdminLineChat: ["post", "/line-chat/{conversationId}/read"],
  statusAdminLineChat: ["put", "/line-chat/{conversationId}/status"],
  replyAdminLineChat: ["post", "/line-chat/{conversationId}/replies"],
  attachmentAdminLineChat: ["get", "/line-chat/{conversationId}/attachments/{messageId}"],
  listAdminLineTemplates: ["get", "/line-templates"],
  createAdminLineChatTemplate: ["post", "/line-templates"],
  updateAdminLineChatTemplate: ["put", "/line-templates/{recordId}"],
  deleteAdminLineChatTemplate: ["delete", "/line-templates/{recordId}"],
  createAdminLineChatCategory: ["post", "/line-template-categories"],
  updateAdminLineChatCategory: ["put", "/line-template-categories/{recordId}"],
  deleteAdminLineChatCategory: ["delete", "/line-template-categories/{recordId}"],

  listAdminLineDeliveries: ["get", "/line-deliveries"],
  createAdminLineDelivery: ["post", "/line-deliveries"],
  getAdminLineDelivery: ["get", "/line-deliveries/{deliveryId}"],
  updateAdminLineDelivery: ["put", "/line-deliveries/{deliveryId}"],
  cancelAdminLineDelivery: ["post", "/line-deliveries/{deliveryId}/cancel"],
  duplicateAdminLineDelivery: ["post", "/line-deliveries/{deliveryId}/duplicate"],
  previewAdminLineDelivery: ["post", "/line-deliveries/preview-count"],
  resendAdminLineDelivery: ["post", "/line-deliveries/batches/{batchId}/resend"],
  getAdminLineDeliveryDefaults: ["get", "/line-deliveries/defaults"],
  updateAdminLineDeliveryDefaults: ["put", "/line-deliveries/defaults"],
  getAdminLineQuota: ["get", "/line-deliveries/quota"],
  confirmAdminLineQuota: ["post", "/line-deliveries/quota/baseline"],
  haltAdminLineQuota: ["post", "/line-deliveries/quota/halt"],
  createAdminLineMedia: ["post", "/line-deliveries/media"],
  finalizeAdminLineMedia: ["post", "/line-deliveries/media/{mediaId}/finalize"],

  getAdminLineAutomatedSettings: ["get", "/line-automated-settings"],
  updateAdminLineAutomatedSettings: ["put", "/line-automated-settings/{event}"],
  getAdminLineLoginSetting: ["get", "/settings/line-login"],
  updateAdminLineLoginSetting: ["put", "/settings/line-login"],
  listAdminLineBots: ["get", "/line-bots"],
  createAdminLineBot: ["post", "/line-bots"],
  updateAdminLineBot: ["put", "/line-bots/{botId}"],
  connectionAdminLineBot: ["post", "/line-bots/{botId}/connection"],
  activationAdminLineBot: ["post", "/line-bots/{botId}/activation"],
  quotaAdminLineBot: ["post", "/line-bots/{botId}/quota"],
  followersAdminLineBot: ["post", "/line-bots/{botId}/followers"],
  getAdminShippingMinimumPointSetting: ["get", "/settings/shipping-minimum-points"],
  updateAdminShippingMinimumPointSetting: ["put", "/settings/shipping-minimum-points"],
  getAdminPayment: ["get", "/payments/{paymentId}"],
  prepareAdminPaymentRefund: ["post", "/payments/{paymentId}/refunds"],
  completeAdminPaymentRefund: ["post", "/payments/{paymentId}/refunds/{adjustmentId}/complete"],
  cancelAdminPaymentRefund: ["post", "/payments/{paymentId}/refunds/{adjustmentId}/cancel"],
  previewAdminPaymentChargeback: ["post", "/payments/{paymentId}/chargebacks/preview"],
  recordAdminPaymentChargeback: ["post", "/payments/{paymentId}/chargebacks"],
  reverseAdminPaymentChargeback: ["post", "/payments/{paymentId}/chargebacks/{adjustmentId}/reversals"],
  listAdminMemberRankDiscrepancies: ["get", "/member-ranks/discrepancies"],
  updateAdminUserMemberRankTransfer: ["put", "/users/{user_id}/member-rank-transfer"],
  listAdminUserMemberRankTransferHistory: ["get", "/users/{user_id}/member-rank-transfer"],
  listAdminUserMemberRankCompensationHistory: ["get", "/users/{user_id}/member-rank-compensation-history"],
  getAdminMemberRankSummary: ["get", "/member-ranks/summary"],
  listAdminMemberRankManualChanges: ["get", "/member-ranks/manual-changes"],
  updateAdminUserMemberRank: ["put", "/users/{user_id}/member-rank"],
  previewAdminUserMemberRank: ["get", "/users/{user_id}/member-rank/preview"],
  listAdminUserMemberRankHistory: ["get", "/users/{user_id}/member-rank-history"],
  adjustAdminUserMemberRankPoints: ["post", "/users/{user_id}/member-rank-point-adjustments"],
  getAdminMemberRankSettings: ["get", "/settings/member-ranks"],
  updateAdminMemberRankSettings: ["put", "/settings/member-ranks"],
  activateAdminMemberRankPrelaunch: ["post", "/settings/member-ranks/prelaunch-activation"],
  cancelAdminMemberRankSettings: ["delete", "/settings/member-ranks/scheduled"],
  listAdminMemberRankSettingsRevisions: ["get", "/settings/member-ranks/revisions"],
  getAdminPreRegistration: ["get", "/settings/pre-registration"],
  updateAdminPreRegistration: ["put", "/settings/pre-registration"],
  previewAdminPreRegistration: ["post", "/settings/pre-registration/preview"],
  activateAdminPreRegistration: ["post", "/settings/pre-registration/activate"],
  getAdminUserPreRegistration: ["get", "/users/{userId}/pre-registration"],
  listAdminNotionSyncRuns: ["get", "/integrations/notion/sync-runs"],
  createAdminNotionSyncRun: ["post", "/integrations/notion/sync-runs"],
  getAdminNotionSyncRun: ["get", "/integrations/notion/sync-runs/{id}"],
  getAdminNotionStatus: ["get", "/integrations/notion/status"],
  listAdminInventoryCards: ["get", "/inventory/cards"],
  getAdminInventoryCard: ["get", "/inventory/cards/{externalId}"],
  listAdminInventoryUnlinkedPrizes: ["get", "/inventory/unlinked-prizes"],
  removeAdminGachaDraftPrize: ["delete", "/catalog/gachas/{gacha_id}/versions/{gacha_version_id}/prizes/{prize_id}"],
  listAdminBannerImports: ["get", "/banner-management/imports"],
  createAdminBannerImport: ["post", "/banner-management/imports"],
  getAdminBannerImport: ["get", "/banner-management/imports/{import_id}"],
  downloadAdminBannerImportFailures: ["get", "/banner-management/imports/{import_id}/failures"],
  previewAdminGachaPrizeImport: ["post", "/catalog/gachas/{gacha_id}/versions/{gacha_version_id}/prize-imports/preview"],
  applyAdminGachaPrizeImport: ["post", "/catalog/gachas/{gacha_id}/versions/{gacha_version_id}/prize-imports"],
  listAdminGachaPrizeImports: ["get", "/catalog/gachas/{gacha_id}/versions/{gacha_version_id}/prize-imports"],
  createAdminGachaComposition: ["post", "/catalog/gacha-compositions"],
  getAdminGachaComposition: ["get", "/catalog/gachas/{gacha_id}/composition"],
  updateAdminGachaComposition: ["put", "/catalog/gachas/{gacha_id}/composition"],
  getAdminGachaCopy: ["get", "/catalog/gachas/{gacha_id}/copy"],
  updateAdminLoginGachaInventory: ["put", "/catalog/gachas/{gacha_id}/login-inventory/{prize_id}"],
  getAdminAgencyUserAggregate: ["get", "/agencies/aggregates/users"],
  getAdminAgencySalesAggregate: ["get", "/agencies/aggregates/sales"],
  listAdminAgencies: ["get", "/agencies"],
  createAdminAgency: ["post", "/agencies"],
  issueAdminAgencyIdentifiers: ["post", "/agencies/issuance"],
  getAdminAgency: ["get", "/agencies/{agency_id}"],
  updateAdminAgency: ["put", "/agencies/{agency_id}"],
  suspendAdminAgency: ["post", "/agencies/{agency_id}/suspend"],
  reactivateAdminAgency: ["post", "/agencies/{agency_id}/reactivate"],
  resetAdminAgencyPassword: ["post", "/agencies/{agency_id}/password-reset"],
  reissueAdminAgencyLoginInformation: ["post", "/agencies/{agency_id}/login-information-reissue"],
  beginAdminLogin: ["post", "/auth/login"],
  acceptAdminInvitation: ["post", "/auth/invitations/accept"],
  getAdminAuthenticationPolicy: ["get", "/auth/policy"],
  updateAdminAuthenticationPolicy: ["put", "/auth/policy"],
  createAdminAccount: ["post", "/auth/admins"],
  verifyAdminMfa: ["post", "/auth/mfa/verify"],
  logoutAdmin: ["post", "/auth/logout"],
  getAdminEffectivePermissions: ["get", "/auth/permissions"],
  getAdminSession: ["get", "/auth/session"],
  listAdminUsers: ["get", "/users"],
  getAdminUser: ["get", "/users/{user_id}"],
  listPayments: ["get", "/payments"],
  listUserPayments: ["get", "/users/{user_id}/payments"],
  listAdminUserPrizes: ["get", "/user-prizes"],
  getAdminUserPrize: ["get", "/user-prizes/{user_prize_id}"],
  listAdminShippingRequests: ["get", "/shipping-requests"],
  getAdminShippingRequest: ["get", "/shipping-requests/{shipping_request_id}"],
  updateAdminShippingRequest: ["put", "/shipping-requests/{shipping_request_id}"],
  exportSelectedAdminShippingRequestsB2: ["post", "/shipping-requests/export-b2"],
  exportSelectedAdminShippingRequests: ["post", "/shipping-requests/export"],
  updateAdminUserState: ["put", "/users/{user_id}/state"],
  listAdminUserTags: ["get", "/user-tags"],
  createAdminUserTag: ["post", "/user-tags"],
  updateAdminUserTag: ["put", "/user-tags/{tag_id}"],
  getAdminUserTags: ["get", "/users/{user_id}/tags"],
  assignAdminUserTag: ["post", "/users/{user_id}/tags/{tag_id}"],
  detachAdminUserTag: ["delete", "/users/{user_id}/tags/{tag_id}"],
  listAdminUserGachaHistory: ["get", "/users/{user_id}/gacha-history"],
  listAdminUserReferralHistory: ["get", "/users/{user_id}/referral-history"],
  adjustAdminUserPoints: ["post", "/users/{user_id}/point-adjustments"],
  getAdminDashboardMonthlySales: [
    "get",
    "/reports/dashboard/sales/monthly",
  ],
  getAdminDashboardDailySales: [
    "get",
    "/reports/dashboard/sales/daily",
  ],
  getAdminDashboardMonthlyPointConsumption: [
    "get",
    "/reports/dashboard/points/monthly",
  ],
  getAdminDashboardDailyPointConsumption: [
    "get",
    "/reports/dashboard/points/daily",
  ],
  listAdminDashboardPaymentReversals: [
    "get",
    "/reports/dashboard/reversals",
  ],
  listAdminContentNotices: ["get", "/content/notices"],
  listAdminBannerCategories: ["get", "/banner-management/categories"],
  createAdminBannerCategory: ["post", "/banner-management/categories"],
  listAdminPageCategories: ["get", "/page-management/categories"],
  createAdminPageCategory: ["post", "/page-management/categories"],
  listManagedAdminPages: ["get", "/page-management/pages"],
  createManagedAdminPage: ["post", "/page-management/pages"],
  previewManagedAdminPage: ["post", "/page-management/pages/preview"],
  getManagedAdminPage: ["get", "/page-management/pages/{page_id}"],
  updateManagedAdminPage: ["put", "/page-management/pages/{page_id}"],
  listAdminMailTemplates: ["get", "/mail-templates"],
  getAdminMailTemplate: ["get", "/mail-templates/{template_key}"],
  updateAdminMailTemplate: ["put", "/mail-templates/{template_key}"],
  previewAdminMailTemplate: ["post", "/mail-templates/{template_key}/preview"],
  uploadAdminBannerAsset: ["post", "/banner-management/assets"],
  showAdminBannerAssetContent: ["get", "/banner-management/assets/{asset_id}/content"],
  listManagedAdminBanners: ["get", "/banner-management/banners"],
  getManagedAdminBanner: ["get", "/banner-management/banners/{banner_id}"],
  createManagedAdminBanner: ["post", "/banner-management/banners"],
  updateManagedAdminBanner: ["put", "/banner-management/banners/{banner_id}"],
  deleteManagedAdminBanner: ["delete", "/banner-management/banners/{banner_id}"],
  publishAdminContentBannerVersion: [
    "post",
    "/content/banners/{content_id}/versions/{version_id}/publish",
  ],
  createAdminContentNotice: ["post", "/content/notices"],
  previewAdminContentNotice: ["post", "/content/notices/preview"],
  getAdminContentNotice: ["get", "/content/notices/{content_id}"],
  createAdminContentNoticeVersion: [
    "post",
    "/content/notices/{content_id}/versions",
  ],
  publishAdminContentNoticeVersion: [
    "post",
    "/content/notices/{content_id}/versions/{version_id}/publish",
  ],
  unpublishAdminContentNotice: [
    "post",
    "/content/notices/{content_id}/unpublish",
  ],
  listAdminContactInquiries: ["get", "/contact-inquiries"],
  getAdminContactInquiry: ["get", "/contact-inquiries/{contact_id}"],
  updateAdminContactInquiryStatus: [
    "put",
    "/contact-inquiries/{contact_id}/status",
  ],
  createAdminContactReplyRequest: [
    "post",
    "/contact-inquiries/{contact_id}/reply-requests",
  ],
  beginAdminTotpEnrollment: ["post", "/auth/mfa/totp"],
  confirmAdminTotpEnrollment: ["post", "/auth/mfa/totp/confirm"],
  createAdminWebauthnOptions: ["post", "/auth/mfa/webauthn/options"],
  registerAdminWebauthn: ["post", "/auth/mfa/webauthn"],
  regenerateAdminRecoveryCodes: ["post", "/auth/mfa/recovery-codes/regenerate"],
  createAdminReauthenticationWebauthnOptions: [
    "post",
    "/auth/reauthenticate/webauthn/options",
  ],
  reauthenticateAdmin: ["post", "/auth/reauthenticate"],
  getAdminLineMessagingSetting: ["get", "/identity/line-messaging"],
  updateAdminLineMessagingSetting: ["put", "/identity/line-messaging"],
  previewAdminLineMessagingSetting: [
    "post",
    "/identity/line-messaging/preview",
  ],
  getAdminReferralPointSetting: ["get", "/settings/referral-points"],
  getAdminGachaNoticeDefaults: ["get", "/settings/gacha-notices"],
  updateAdminGachaNoticeDefaults: ["put", "/settings/gacha-notices"],
  updateAdminReferralPointSetting: ["put", "/settings/referral-points"],
  listAdminPointPurchasePlans: ["get", "/point-purchase-plans"],
  createAdminPointPurchasePlan: ["post", "/point-purchase-plans"],
  getAdminPointPurchasePlan: ["get", "/point-purchase-plans/{plan_id}"],
  updateAdminPointPurchasePlan: ["put", "/point-purchase-plans/{plan_id}"],
  listAdminLimitedBonusCampaigns: [
    "get",
    "/point-purchase-plans/{plan_id}/limited-bonus-campaigns",
  ],
  createAdminLimitedBonusCampaign: [
    "post",
    "/point-purchase-plans/{plan_id}/limited-bonus-campaigns",
  ],
  updateAdminLimitedBonusCampaign: [
    "put",
    "/point-purchase-plans/{plan_id}/limited-bonus-campaigns/{campaign_id}",
  ],
  listQaManagementPlans: ["get", "/qa/plans"],
  createQaManagementPlan: ["post", "/qa/plans"],
  getQaManagementPlan: ["get", "/qa/plans/{qa_plan_id}"],
  updateQaManagementPlan: ["put", "/qa/plans/{qa_plan_id}"],
  enableQaManagementPlan: ["post", "/qa/plans/{qa_plan_id}/enable"],
  disableQaManagementPlan: ["post", "/qa/plans/{qa_plan_id}/disable"],
  archiveQaManagementPlan: ["post", "/qa/plans/{qa_plan_id}/archive"],
  preflightQaManagementPlan: ["get", "/qa/plans/{qa_plan_id}/preflight"],
  preflightQaDrawExecution: [
    "post",
    "/qa/plans/{qa_plan_id}/executions/preflight",
  ],
  executeQaDraw: ["post", "/qa/plans/{qa_plan_id}/executions"],
  listQaDrawExecutions: ["get", "/qa-draw-executions"],
  getQaDrawExecution: ["get", "/qa-draw-executions/{qa_execution_id}"],
  assignQaManagementTestUser: ["post", "/qa/plans/{qa_plan_id}/assignments"],
  unassignQaManagementTestUser: [
    "post",
    "/qa/plans/{qa_plan_id}/assignments/unassign",
  ],
  listQaManagementTestUsers: ["get", "/qa/test-users"],
  searchQaManagementTestUserCandidates: ["get", "/qa/test-user-candidates"],
  getQaTestUserMode: ["get", "/users/{user_id}/qa-mode"],
  saveQaManagementTestUser: ["put", "/qa/test-users/{user_id}"],
  disableQaManagementTestUser: ["post", "/qa/test-users/{user_id}/disable"],
  getQaGachaGuarantees: ["get", "/catalog/gachas/{gacha_id}/qa-guarantees"],
  saveQaGachaGuarantee: ["put", "/catalog/gachas/{gacha_id}/qa-guarantees"],
  disableQaGachaGuarantee: [
    "post",
    "/catalog/gachas/{gacha_id}/qa-guarantees/{user_id}/disable",
  ],
  listAdminCatalogCategories: ["get", "/catalog/categories"],
  createAdminCatalogCategory: ["post", "/catalog/categories"],
  getAdminCatalogCategory: ["get", "/catalog/categories/{catalog_resource_id}"],
  updateAdminCatalogCategory: ["put", "/catalog/categories/{catalog_resource_id}"],
  archiveAdminCatalogCategory: [
    "post",
    "/catalog/categories/{catalog_resource_id}/archive",
  ],
  listAdminCatalogTags: ["get", "/catalog/tags"],
  createAdminCatalogTag: ["post", "/catalog/tags"],
  getAdminCatalogTag: ["get", "/catalog/tags/{catalog_resource_id}"],
  updateAdminCatalogTag: ["put", "/catalog/tags/{catalog_resource_id}"],
  archiveAdminCatalogTag: [
    "post",
    "/catalog/tags/{catalog_resource_id}/archive",
  ],
  listAdminCatalogRanks: ["get", "/catalog/ranks"],
  createAdminCatalogRank: ["post", "/catalog/ranks"],
  reorderAdminCatalogRanks: ["put", "/catalog/ranks/reorder"],
  getAdminCatalogRank: ["get", "/catalog/ranks/{catalog_resource_id}"],
  updateAdminCatalogRank: ["put", "/catalog/ranks/{catalog_resource_id}"],
  listAdminCatalogPrizes: ["get", "/catalog/prizes"],
  getAdminCatalogPrize: ["get", "/catalog/prizes/{catalog_resource_id}"],
  listAdminCatalogPresentationAssets: ["get", "/catalog/presentation-assets"],
  createAdminCatalogPresentationAsset: ["post", "/catalog/presentation-assets"],
  getAdminCatalogPresentationAsset: [
    "get",
    "/catalog/presentation-assets/{catalog_resource_id}",
  ],
  updateAdminCatalogPresentationAsset: [
    "put",
    "/catalog/presentation-assets/{catalog_resource_id}",
  ],
  archiveAdminCatalogPresentationAsset: [
    "post",
    "/catalog/presentation-assets/{catalog_resource_id}/archive",
  ],
  listAdminRankEffects: ["get", "/catalog/rank-effects"],
  createAdminRankEffect: ["post", "/catalog/rank-effects"],
  getAdminRankEffect: ["get", "/catalog/rank-effects/{catalog_resource_id}"],
  updateAdminRankEffect: ["put", "/catalog/rank-effects/{catalog_resource_id}"],
  listAdminCatalogGachas: ["get", "/catalog/gachas"],
  createAdminCatalogGacha: ["post", "/catalog/gachas"],
  createAdminCatalogGachaCore: ["post", "/catalog/gachas/core"],
  uploadAdminGachaThumbnail: ["post", "/catalog/gacha-thumbnails"],
  getAdminCatalogGacha: ["get", "/catalog/gachas/{gacha_id}"],
  listAdminGachaUsageHistory: [
    "get",
    "/catalog/gachas/{gacha_id}/history",
  ],
  listAdminGachaPurchaseRights: ["get", "/catalog/gachas/{gacha_id}/purchase-rights"],
  streamAdminReportingCsv: ["post", "/reports/exports/stream"],
  createAdminReportingExportJob: ["post", "/reports/export-jobs"],
  getAdminReportingExportJob: ["get", "/reports/export-jobs/{export_job_id}"],
  createAdminReportingExportDownload: ["post", "/reports/export-jobs/{export_job_id}/download"],
  getAdminGachaUsageHistory: [
    "get",
    "/catalog/gachas/{gacha_id}/history/{draw_request_id}",
  ],
  updateAdminCatalogGacha: ["put", "/catalog/gachas/{gacha_id}"],
  archiveAdminCatalogGacha: ["post", "/catalog/gachas/{gacha_id}/archive"],
  listAdminCatalogGachaVersions: ["get", "/catalog/gachas/{gacha_id}/versions"],
  createAdminCatalogGachaDraft: ["post", "/catalog/gachas/{gacha_id}/versions"],
  getAdminCatalogGachaVersion: [
    "get",
    "/catalog/gachas/{gacha_id}/versions/{gacha_version_id}",
  ],
  listAdminGachaRanks: [
    "get",
    "/catalog/gachas/{gacha_id}/ranks",
  ],
  setAdminGachaRankVideo: [
    "put",
    "/catalog/gachas/{gacha_id}/ranks/{rank_id}/video",
  ],
  setAdminGachaRankVideos: [
    "put",
    "/catalog/gachas/{gacha_id}/ranks/{rank_id}/videos",
  ],
  unsetAdminGachaRankVideo: [
    "post",
    "/catalog/gachas/{gacha_id}/ranks/{rank_id}/video/unset",
  ],
  updateAdminPrizeDisplay: ["patch", "/catalog/gachas/{gacha_id}/versions/{gacha_version_id}/prizes/{prize_id}/display"],
  previewAdminPrizeDisplay: ["post", "/catalog/gachas/{gacha_id}/versions/{gacha_version_id}/display-corrections/preview"],
  applyAdminPrizeDisplay: ["post", "/catalog/gachas/{gacha_id}/versions/{gacha_version_id}/display-corrections/apply"],
  listAdminGachaVersionPrizes: [
    "get",
    "/catalog/gachas/{gacha_id}/versions/{gacha_version_id}/prizes",
  ],
  createAdminGachaRankPrize: [
    "post",
    "/catalog/gachas/{gacha_id}/versions/{gacha_version_id}/ranks/{rank_id}/prizes",
  ],
  updateAdminGachaRankPrize: [
    "put",
    "/catalog/gachas/{gacha_id}/versions/{gacha_version_id}/ranks/{rank_id}/prizes/{prize_id}",
  ],
  updateAdminCatalogGachaDraft: [
    "put",
    "/catalog/gachas/{gacha_id}/versions/{gacha_version_id}",
  ],
  cloneAdminCatalogGachaDraft: [
    "post",
    "/catalog/gachas/{gacha_id}/versions/{gacha_version_id}/clone",
  ],
  archiveAdminCatalogGachaDraft: [
    "post",
    "/catalog/gachas/{gacha_id}/versions/{gacha_version_id}/archive",
  ],
  listAdminGachaPublishedProbabilityCandidates: [
    "get",
    "/catalog/gachas/{gacha_id}/versions/{gacha_version_id}/published-probability-candidates",
  ],
  getAdminGachaProbabilitySelection: [
    "get",
    "/catalog/gachas/{gacha_id}/versions/{gacha_version_id}/probability-selection",
  ],
  selectAdminGachaPublishedProbability: [
    "put",
    "/catalog/gachas/{gacha_id}/versions/{gacha_version_id}/probability-selection",
  ],
  preflightAdminGachaVersionPublish: [
    "post",
    "/catalog/gachas/{gacha_id}/versions/{gacha_version_id}/publish-preflight",
  ],
  getAdminGachaPublishState: [
    "get",
    "/catalog/gachas/{gacha_id}/publish-state",
  ],
  getAdminGachaSalesState: [
    "get",
    "/catalog/gachas/{gacha_id}/sales-state",
  ],
  preflightAdminGachaSalesPause: [
    "post",
    "/catalog/gachas/{gacha_id}/sales-pause/preflight",
  ],
  pauseAdminGachaSales: [
    "post",
    "/catalog/gachas/{gacha_id}/sales-pause",
  ],
  preflightAdminGachaSalesResume: [
    "post",
    "/catalog/gachas/{gacha_id}/sales-resume/preflight",
  ],
  resumeAdminGachaSales: [
    "post",
    "/catalog/gachas/{gacha_id}/sales-resume",
  ],
  getAdminGachaUnpublishState: [
    "get",
    "/catalog/gachas/{gacha_id}/unpublish-state",
  ],
  preflightAdminGachaUnpublish: [
    "post",
    "/catalog/gachas/{gacha_id}/unpublish/preflight",
  ],
  unpublishAdminGacha: [
    "post",
    "/catalog/gachas/{gacha_id}/unpublish",
  ],
  publishAdminGachaVersionImmediately: [
    "post",
    "/catalog/gachas/{gacha_id}/versions/{gacha_version_id}/publish",
  ],
  getAdminGachaPublishSchedule: [
    "get",
    "/catalog/gachas/{gacha_id}/versions/{gacha_version_id}/publish-schedule",
  ],
  preflightAdminGachaVersionPublishSchedule: [
    "post",
    "/catalog/gachas/{gacha_id}/versions/{gacha_version_id}/publish-schedule/preflight",
  ],
  scheduleAdminGachaVersionPublish: [
    "post",
    "/catalog/gachas/{gacha_id}/versions/{gacha_version_id}/publish-schedule",
  ],
  cancelAdminGachaVersionPublishSchedule: [
    "post",
    "/catalog/gachas/{gacha_id}/versions/{gacha_version_id}/publish-schedule/{schedule_id}/cancel",
  ],
  listAdminCatalogProbabilityVersions: [
    "get",
    "/catalog/gachas/{gacha_id}/versions/{gacha_version_id}/probability-versions",
  ],
  createAdminCatalogProbabilityDraft: [
    "post",
    "/catalog/gachas/{gacha_id}/versions/{gacha_version_id}/probability-versions",
  ],
  getAdminCatalogProbabilityVersion: [
    "get",
    "/catalog/gachas/{gacha_id}/versions/{gacha_version_id}/probability-versions/{probability_version_id}",
  ],
  cloneAdminCatalogProbabilityDraft: [
    "post",
    "/catalog/gachas/{gacha_id}/versions/{gacha_version_id}/probability-versions/{probability_version_id}/clone",
  ],
  replaceAdminCatalogProbabilityDraftEntries: [
    "put",
    "/catalog/gachas/{gacha_id}/versions/{gacha_version_id}/probability-versions/{probability_version_id}/entries",
  ],
  validateAdminCatalogProbabilityDraft: [
    "post",
    "/catalog/gachas/{gacha_id}/versions/{gacha_version_id}/probability-versions/{probability_version_id}/validate",
  ],
  preflightAdminCatalogProbabilityPublish: [
    "post",
    "/catalog/gachas/{gacha_id}/versions/{gacha_version_id}/probability-versions/{probability_version_id}/publish-preflight",
  ],
  publishAdminCatalogProbabilityDraft: [
    "post",
    "/catalog/gachas/{gacha_id}/versions/{gacha_version_id}/probability-versions/{probability_version_id}/publish",
  ],
  archiveAdminCatalogProbabilityDraft: [
    "post",
    "/catalog/gachas/{gacha_id}/versions/{gacha_version_id}/probability-versions/{probability_version_id}/archive",
  ],
};

if (contract.servers?.[0]?.url !== "/admin/api/v2") {
  throw new Error("Admin OpenAPI server boundary changed.");
}
for (const [operationId, [method, path]] of Object.entries(operations)) {
  if (contract.paths?.[path]?.[method]?.operationId !== operationId) {
    throw new Error(`Admin OpenAPI operation mismatch: ${operationId}`);
  }
}

const schemas = contract.components?.schemas ?? {};
const requiredSchemas = [
  "AdminShippingMinimumPointSetting",
  "AdminShippingMinimumPointSettingResponse",
  "AdminShippingMinimumPointSettingUpdate",
  "AdminShippingMinimumPointSettingMutationResult",
  "AdminNotionStatus",
  "AdminNotionSyncRun",
  "AdminNotionSyncCollection",
  "AdminInventoryCard",
  "AdminInventoryCardCollection",
  "AdminInventoryCardDetail",
  "AdminInventoryBreakdown",
  "AdminInventoryUnlinkedPrize",
  "AdminInventoryUnlinkedCollection",
  "AdminGachaType",
  "AdminGachaComposition",
  "AdminGachaCompositionSave",
  "AdminGachaCompositionUpdate",
  "AdminGachaCompositionResponse",
  "AdminLoginInventoryUpdate",
  "AdminAgency",
  "AgencyAggregatePeriod",
  "AdminAgencyUserAggregateRow",
  "AdminAgencySalesAggregateRow",
  "AdminAgencyUserAggregate",
  "AdminAgencySalesAggregate",
  "AdminAgencyDraft",
  "AdminAgencyCreate",
  "AdminAgencyUpdate",
  "AdminAgencyCredential",
  "AdminAgencyRevision",
  "AdminAgencyResponse",
  "AdminAgencyMutationResult",
  "AdminAgencyCollection",
  "AdminIdentity",
  "AdminEffectivePermissions",
  "AdminLoginRequest",
  "AdminLoginResult",
  "AdminInvitationAcceptanceRequest",
  "AdminAuthenticationPolicy",
  "AdminAuthenticationPolicyResponse",
  "AdminAuthenticationPolicyUpdate",
  "AdminAuthenticationPolicyMutationResult",
  "AdminAccountCreate",
  "AdminAccountCreateResponse",
  "AdminEnrollmentResult",
  "AdminMfaVerifyRequest",
  "AdminPreauth",
  "AdminReauthenticationRequest",
  "AdminReauthenticationResponse",
  "AdminSession",
  "AdminUserCollection",
  "AdminUserDetailResponse",
  "AdminPayment",
  "AdminPaymentCollection",
  "AdminPaymentMethod",
  "AdminPaymentStatus",
  "AdminUserStateUpdate",
  "AdminUserStateMutationResult",
  "AdminUserTagCollection",
  "AdminUserTagMutationResult",
  "AdminUserTagSetResponse",
  "AdminUserTagSetMutationResult",
  "AdminUserGachaHistoryCollection",
  "AdminUserReferralHistoryCollection",
  "AdminUserPrizeCollection",
  "AdminUserPrizeDetailResponse",
  "AdminUserPrizeStatus",
  "AdminB2ShippingExport",
  "AdminB2ShippingWarning",
  "AdminShippingSelection",
  "AdminShippingRequestCollection",
  "AdminShippingRequestDetail",
  "AdminShippingTransition",
  "AdminPointAdjustmentRequest",
  "AdminPointAdjustmentMutationResult",
  "RecoveryCodes",
  "TotpConfirmation",
  "TotpEnrollment",
  "WebauthnOptions",
  "WebauthnOptionsRequest",
  "WebauthnRegistration",
  "AdminPermissionCode",
  "DashboardMonthlySalesReport",
  "DashboardDailySalesReport",
  "DashboardMonthlyPointReport",
  "DashboardDailyPointReport",
  "DashboardReversalReport",
  "AdminBannerCategoryCollection",
  "AdminPageCategoryCollection",
  "AdminPageCategoryCreate",
  "AdminPageCategoryMutationResult",
  "AdminManagedPageInput",
  "AdminManagedPageMutationResult",
  "AdminManagedPageCollection",
  "AdminMailTemplate",
  "AdminMailTemplateCollection",
  "AdminMailTemplateUpdate",
  "AdminMailTemplateMutationResult",
  "AdminMailTemplatePreviewInput",
  "AdminMailTemplatePreview",
  "AdminBannerCategoryCreate",
  "AdminBannerCategoryMutationResult",
  "AdminBannerImportInput",
  "AdminBannerImportJob",
  "AdminBannerImportRow",
  "AdminBannerImportCollection",
  "AdminBannerImportValidation",
  "AdminBannerAssetUpload",
  "AdminBannerAssetMutationResult",
  "AdminManagedBannerCreate",
  "AdminManagedBannerUpdate",
  "AdminManagedBannerMutationResult",
  "AdminManagedBannerCollection",
  "AdminManagedBannerDeleteResult",
  "AdminContentCollection",
  "AdminContentDetail",
  "AdminContentPreview",
  "AdminContentVersion",
  "CreateNoticeContentRequest",
  "DocumentVersionInput",
  "AdminContactSummary",
  "AdminContactCollection",
  "AdminContactDetail",
  "ContactStatusUpdate",
  "ContactStatusResult",
  "ContactReplyInput",
  "ContactReplyResult",
  "AdminLineMessagingSetting",
  "AdminLineMessagingSettingResponse",
  "AdminLineMessagingSettingUpdate",
  "AdminLineMessagingPreviewRequest",
  "AdminLineMessagingPreview",
  "AdminLineMessagingMutationResult",
  "AdminReferralPointSetting",
  "AdminMemberRankValue",
  "AdminMemberRankSettingsVersion",
  "AdminMemberRankSettings",
  "AdminMemberRankSettingsUpdate",
  "AdminMemberRankPrelaunchActivationRequest",
  "AdminMemberRankPrelaunchActivationResponse",
  "AdminMemberRankSettingsCancel",
  "AdminMemberRankSettingsResponse",
  "AdminMemberRankSettingsMutation",
  "AdminMemberRankSettingsHistory",
  "AdminPreRegistrationResponse",
  "AdminPreRegistrationUpdate",
  "AdminUserPreRegistrationResponse",
  "AdminGachaNoticeDefault",
  "AdminGachaNoticeDefaults",
  "AdminGachaNoticeDefaultUpdate",
  "AdminGachaNoticeDefaultsUpdate",
  "AdminGachaNoticeDefaultsResponse",
  "AdminGachaNoticeDefaultsMutationResult",
  "AdminReferralPointSettingResponse",
  "AdminReferralPointSettingUpdate",
  "AdminReferralPointSettingMutationResult",
  "AdminPointPurchasePlan",
  "AdminPointPurchasePlanInput",
  "AdminPointPurchasePlanUpdate",
  "AdminPointPurchasePlanCollection",
  "AdminPointPurchasePlanResponse",
  "AdminPointPurchasePlanMutationResult",
  "AdminLimitedBonusCampaign",
  "AdminLimitedBonusCampaignInput",
  "AdminLimitedBonusCampaignCollection",
  "AdminLimitedBonusCampaignMutationResult",
  "QaManagementPlanCreate",
  "QaManagementPlanUpdate",
  "QaManagementPlanSummary",
  "QaManagementPlanDetail",
  "QaManagementPlanCollection",
  "QaManagementPreflight",
  "QaManagementMutationResult",
  "QaExecutionRequest",
  "QaExecutionPreflight",
  "QaExecutionSummary",
  "QaExecutionDetail",
  "QaExecutionCollection",
  "QaExecutionMutationResult",
  "QaTestUserSave",
  "QaTestUserSummary",
  "QaTestUserCollection",
  "QaMode",
  "QaModeEnvelope",
  "QaGachaGuaranteeAssignment",
  "QaGachaGuaranteeCollection",
  "QaGachaGuaranteeSave",
  "AdminPrizeImportInput",
  "AdminGachaDraftPrizeRemove",
  "AdminGachaDraftPrizeRemovalResult",
  "AdminPrizeImportApplyInput",
  "AdminPrizeImportPlan",
  "AdminPrizeImportResult",
  "AdminPrizeImportHistory",
  "AdminPrizeImportValidation",
  "AdminCatalogCategory",
  "AdminCatalogCategoryCreate",
  "AdminCatalogCategoryMutationResult",
  "AdminCatalogCategoryUpdate",
  "AdminCatalogCategoryCollection",
  "AdminCatalogPresentationAsset",
  "AdminCatalogPresentationAssetCreate",
  "AdminCatalogPresentationAssetMutationResult",
  "AdminCatalogPresentationAssetUpdate",
  "AdminCatalogPresentationAssetCollection",
  "AdminRankEffect",
  "AdminRankEffectCreate",
  "AdminRankEffectUpdate",
  "AdminRankEffectCollection",
  "AdminRankEffectDetail",
  "AdminRankEffectMutationResult",
  "AdminCatalogPrize",
  "AdminCatalogPrizeMutationResult",
  "AdminCatalogPrizeCollection",
  "AdminCatalogRank",
  "AdminCatalogRankCreate",
  "AdminCanonicalAssetSnapshot",
  "AdminDirectUpload",
  "AdminCatalogRankMutationResult",
  "AdminCatalogRankReorder",
  "AdminCatalogRankReorderResult",
  "AdminCatalogRankUpdate",
  "AdminCatalogRankCollection",
  "AdminCatalogTag",
  "AdminCatalogTagCreate",
  "AdminCatalogTagMutationResult",
  "AdminCatalogTagUpdate",
  "AdminCatalogTagCollection",
  "AdminCatalogGacha",
  "AdminCatalogGachaCreate",
  "AdminCatalogGachaCoreCreate",
  "AdminCatalogGachaUpdate",
  "AdminGachaThumbnailUpload",
  "AdminCatalogGachaMutationResult",
  "AdminCatalogGachaCollection",
  "AdminGachaUsageHistoryCollection",
  "AdminGachaPurchaseRights",
  "AdminGachaUsageHistoryDetailResponse",
  "AdminCatalogGachaVersion",
  "AdminCatalogGachaVersionCreate",
  "AdminCatalogGachaVersionUpdate",
  "AdminCatalogGachaVersionMutationResult",
  "AdminCatalogGachaVersionCollection",
  "AdminGachaRank",
  "AdminGachaRankCollection",
  "AdminGachaRankVideoSet",
  "AdminGachaRankVideosSet",
  "AdminRankVideoInput",
  "AdminRankVideo",
  "AdminGachaRankVideoUnset",
  "AdminGachaRankMutationResult",
  "AdminGachaVersionPrizeCreate",
  "AdminGachaVersionPrizeUpdate",
  "AdminPrizeExternalIdUpdate",
  "AdminGachaVersionPrizeCollection",
  "AdminGachaPublishedProbabilityCandidate",
  "AdminGachaPublishedProbabilityCandidateCollection",
  "AdminGachaProbabilitySelection",
  "AdminGachaProbabilitySelectionRequest",
  "AdminGachaPublishPreflight",
  "AdminGachaPublishPreflightRequest",
  "AdminGachaPublishPreflightResult",
  "AdminGachaImmediatePublishRequest",
  "AdminGachaPublishState",
  "AdminGachaPublishStateDetail",
  "AdminGachaImmediatePublish",
  "AdminGachaImmediatePublishResult",
  "AdminGachaPublishScheduleRequest",
  "AdminGachaPublishScheduleCancelRequest",
  "AdminGachaPublishSchedulePreflight",
  "AdminGachaPublishSchedulePreflightResult",
  "AdminGachaPublishSchedule",
  "AdminGachaPublishScheduleDetail",
  "AdminGachaPublishScheduleResult",
  "AdminCatalogProbabilityVersion",
  "AdminCatalogProbabilityEntriesReplace",
  "AdminCatalogProbabilityVersionMutationResult",
  "AdminCatalogProbabilityVersionCollection",
];
for (const name of requiredSchemas) {
  if (!schemas[name]) {
    throw new Error(`Admin OpenAPI schema missing: ${name}`);
  }
}
const roles = schemas.AdminIdentity.properties.role.enum;
const permissions = schemas.AdminPermissionCode.enum;
const methods = schemas.AdminMfaVerifyRequest.properties.method.enum;
const reauthenticationMethods =
  schemas.AdminReauthenticationRequest.properties.method.enum;
if (
  JSON.stringify(roles) !== JSON.stringify(["owner", "admin", "operator"]) ||
  JSON.stringify(methods) !==
    JSON.stringify(["totp", "webauthn", "recovery_code"]) ||
  JSON.stringify(reauthenticationMethods) !==
    JSON.stringify(["password", "totp", "webauthn"])
) {
  throw new Error("Admin OpenAPI authentication enums changed.");
}

const sha256 = createHash("sha256").update(source).digest("hex");
function memberRankSchemaType(schema) {
  if (schema.$ref) {
    const name = schema.$ref.split("/").at(-1);
    return name === "OpaqueId" ? "string" : name;
  }
  if (schema.oneOf) return schema.oneOf.map(memberRankSchemaType).join(" | ");
  if (schema.const !== undefined) return JSON.stringify(schema.const);
  if (schema.enum) return schema.enum.map((value) => JSON.stringify(value)).join(" | ");
  if (Array.isArray(schema.type)) return schema.type.map((type) => memberRankSchemaType({ ...schema, type })).join(" | ");
  if (schema.type === "array") return `(${memberRankSchemaType(schema.items)})[]`;
  if (schema.type === "object") return `{ ${Object.entries(schema.properties ?? {}).map(([name, property]) => `${name}${schema.required?.includes(name) ? "" : "?"}: ${memberRankSchemaType(property)};`).join(" ")} }`;
  return { integer: "number", number: "number", boolean: "boolean", string: "string", null: "null" }[schema.type] ?? "unknown";
}

const memberRankTypes = Object.entries(contract.components.schemas)
  .filter(([name]) => name.startsWith("AdminMemberRank") && !name.startsWith("AdminMemberRankSettings") && name !== "AdminMemberRankValue")
  .map(([name, schema]) => `export type ${name} = ${memberRankSchemaType(schema)};`)
  .join("\n\n");

const paymentSchemaNames = [
  "PaymentProgressEvent", "PaymentProviderSales", "AdminStripeCheckout",
  "AdminPaymentPurchaseBonusImpact", "AdminPaymentRankRecovery", "AdminPaymentRankAdjustment",
  "AdminPaymentRankChoice", "AdminPaymentChargebackInput",
  "AdminPaymentAdjustmentInput", "AdminPaymentRefundCompleteInput", "AdminPaymentAdjustmentStatus",
  "AdminPaymentPointImpact", "AdminPaymentAdjustmentHistory", "AdminPaymentAdjustment", "AdminPaymentLot",
  "AdminPaymentAdjustmentSummary", "AdminPaymentDetail", "AdminPaymentDetailResponse",
  "AdminPaymentAdjustmentResponse", "AdminPaymentChargebackPreview", "AdminPaymentChargebackPreviewResponse",
];
function paymentSchemaType(schema) {
  if (!schema) throw new Error("Payment adjustment schema is missing");
  if (schema.$ref) {
    const name = schema.$ref.split("/").at(-1);
    return name === "OpaqueId" ? "string" : name;
  }
  if (schema.const !== undefined) return JSON.stringify(schema.const);
  if (schema.enum) return schema.enum.map(value => JSON.stringify(value)).join(" | ");
  if (schema.anyOf) return schema.anyOf.map(paymentSchemaType).join(" | ");
  if (Array.isArray(schema.type)) return schema.type.map(type => paymentSchemaType({ ...schema, type })).join(" | ");
  if (schema.type === "object" && !schema.properties) return "Record<string, unknown>";
  if (schema.type === "object") return "{ " + Object.entries(schema.properties).map(([key, value]) =>
    key + (schema.required?.includes(key) ? "" : "?") + ": " + paymentSchemaType(value) + ";").join(" ") + " }";
  if (schema.type === "array") return "Array<" + paymentSchemaType(schema.items) + ">";
  if (schema.type === "integer" || schema.type === "number") return "number";
  if (["string", "boolean", "null"].includes(schema.type)) return schema.type;
  throw new Error("Unsupported Payment adjustment schema");
}
const paymentDeclarations = paymentSchemaNames.map(name => "export type " + name + " = " + paymentSchemaType(schemas[name]) + ";").join("\n");

const b2Declarations = ["AdminB2ShippingExport", "AdminB2ShippingWarning"].map(name => "export type " + name + " = " + paymentSchemaType(schemas[name]) + ";").join("\n");

function lineType(schema) {
  if (!schema) throw new Error("Missing LINE management schema");
  if (schema.oneOf) return schema.oneOf.map(lineType).join(" | ");
  if (schema.$ref) return schema.$ref.split("/").at(-1);
  if (schema.enum) return schema.enum.map((v) => JSON.stringify(v)).join(" | ");
  if (Array.isArray(schema.type)) return schema.type.map((type) => lineType({...schema, type})).join(" | ");
  if (schema.type === "null") return "null";
  if (schema.type === "array") return "Array<" + lineType(schema.items) + ">";
  if (schema.type === "object") {
    if (!schema.properties) return "Record<string, unknown>";
    return "{ " + Object.entries(schema.properties).map(([key, value]) => JSON.stringify(key) + (schema.required?.includes(key) ? "" : "?") + ": " + lineType(value) + ";").join(" ") + " }";
  }
  return schema.type === "integer" || schema.type === "number" ? "number" : schema.type;
}
const lineTypes = [...Object.keys(schemas).filter((name) => name.startsWith("LineChat")),"LineDeliverySummary","LineDeliverySegment","LineDeliveryPacing","LineDeliveryMessage","LineDeliveryInput","LineDeliveryPreviewInput","LineDeliveryPreview","LineDeliveryCounts","LineDeliveryRow","LineDeliveryBatch","LineDeliveryDetail","LineDeliveryList","LineDeliveryRevision","LineDeliveryResend","LineDeliveryResult","LineDeliveryDefaults","LineDeliveryDefaultsInput","LineQuotaPeriod","LineQuotaState","LineQuotaBaseline","LineQuotaHalt","LineMediaFile","LineMediaIntentInput","LineMediaUpload","LineMediaIntent","LineMediaAsset","LineAutomatedMessage","LineAutomatedSetting","LineAutomatedInput","LineAutomatedCollection","LineLoginSetting","LineLoginSettingInput","LineBot","LineBotCollection","LineBotInput","LineBotUpdate","LineBotRevision"].map((name) => "export type " + name + " = " + lineType(contract.components.schemas[name]) + ";").join("\n");

const gameTypes = Object.keys(schemas).filter(name => name.startsWith("Game") || name.startsWith("AdminPrizeDisplay"))
  .map(name => "export type " + name + " = " + lineType(schemas[name]) + ";").join("\n");

const gameRoutes = {};
const gameSignatures = [];
for (const [id, [method, path]] of Object.entries(operations)) {
  if (!id.startsWith("game")) continue;
  const op = contract.paths[path][method];
  gameRoutes[id] = { method: method.toUpperCase(), path, write: op["x-idempotency"] === "required" };
  const input = op.requestBody ? lineType(op.requestBody.content["application/json"].schema) : "undefined";
  const output = lineType(op.responses["200"].content["application/json"].schema);
  const params = Array.from(path.matchAll(/\{(\w+)\}/g), m => m[1] + ": string").join("; ");
  gameSignatures.push("  " + id + ": { ids: { " + params + " }; input: " + input + "; output: " + output + " };");
}

const generated = `// Generated from openapi/bundled/admin.openapi.json.
// Contract SHA-256: ${sha256}
// Do not edit manually.

export const ADMIN_API_BASE_PATH = "/admin/api/v2" as const;
export const ADMIN_PERMISSION_CODES = ${JSON.stringify(permissions, null, 2)} as const;

export type AdminRole = "owner" | "admin" | "operator";
export type AdminPermissionCode = (typeof ADMIN_PERMISSION_CODES)[number];
export type AdminMfaMethod = "totp" | "webauthn" | "recovery_code";
export type AdminFreshAuthenticationMethod = "password" | "totp" | "webauthn";

export interface AgencyAggregatePeriod { start_date: string; end_date: string; timezone: "Asia/Tokyo"; }
export interface AdminAgencyUserAggregateRow { company_name: string; advertising_code: string; temporary_users: number; full_users: number; }
export interface AdminAgencySalesAggregateRow { company_name: string; advertising_code: string; temporary_paying_users: number; temporary_amount: number; full_paying_users: number; full_amount: number; }
export interface AdminAgencyUserAggregate { items: AdminAgencyUserAggregateRow[]; period: AgencyAggregatePeriod; next_cursor: string | null; }
export interface AdminAgencySalesAggregate { items: AdminAgencySalesAggregateRow[]; period: AgencyAggregatePeriod; next_cursor: string | null; }

export interface AdminAgencyInput {
  company_name: string;
  contact_name: string;
  phone: string;
  email: string;
  address: string;
  memo?: string | null;
}

export interface AdminAgency extends AdminAgencyInput {
  id: string;
  memo: string | null;
  login_id: string;
  advertising_code: string;
  status: "active" | "suspended";
  revision: number;
  created_at: string;
  updated_at: string;
}

export interface AdminAgencyDraft {
  login_id: string;
  advertising_code: string;
  issuance_token: string;
  request_id: string;
}

export interface AdminAgencyCreate extends AdminAgencyInput {
  issuance_token: string;
  password: string;
}

export interface AdminAgencyUpdate extends AdminAgencyInput {
  login_id: string;
  expected_revision: number;
}

export interface AdminAgencyRevision { expected_revision: number; }
export interface AdminAgencyCredential extends AdminAgencyRevision { password: string; }
export interface AdminAgencyResponse { data: AdminAgency; request_id: string; }
export interface AdminAgencyMutationResult extends AdminAgencyResponse { idempotent_replay: boolean; }
export interface AdminAgencyCollection { items: AdminAgency[]; next_cursor: string | null; request_id: string; }

export interface AdminIdentity {
  id: string;
  role: AdminRole;
  state: "active";
  mfa_verified?: boolean;
}

export interface AdminEffectivePermissions {
  role: AdminRole;
  permissions: AdminPermissionCode[];
  request_id: string;
}

export interface AdminLoginRequest {
  email: string;
  password: string;
}

export interface AdminInvitationAcceptanceRequest {
  email: string;
  password: string;
  invitation_token: string;
}

export interface WebauthnOptions {
  challenge_token: string;
  options: Record<string, unknown>;
  expires_in: number;
}

export interface AdminLoginResult {
  status: "authenticated" | "mfa_required" | "enrollment_required";
  authenticated: boolean;
  requires_mfa_enrollment: boolean;
  transaction_token: string | null;
  expires_in: number | null;
  methods: AdminMfaMethod[];
  webauthn: WebauthnOptions | null;
  mfa_required: boolean;
  admin: AdminIdentity | null;
}

export type AdminPreauth = AdminLoginResult & {
  status: "mfa_required";
  transaction_token: string;
  expires_in: number;
};

export interface AdminMfaVerifyRequest {
  method: AdminMfaMethod;
  code?: string;
  challenge_token?: string;
  credential?: Record<string, unknown>;
}

export interface AdminSession {
  authenticated: boolean;
  mfa_required?: boolean;
  requires_mfa_enrollment?: boolean;
  enrollment_transaction_token?: string | null;
  enrollment_transaction_expires_in?: number | null;
  admin?: AdminIdentity | null;
}

export type AdminUserState =
  | "pending_verification"
  | "verification_failed"
  | "active"
  | "restricted"
  | "suspended"
  | "closed"
  | "anonymized";

export interface AdminUserPointBalance {
  total_balance: number;
  paid_balance: number;
  free_balance: number;
  next_expiring_amount?: number;
  next_expires_at?: string | null;
}

export interface AdminUserSummary {
  member_rank?: AdminMemberRankCode;
  member_rank_points?: number;
  member_rank_transferred?: boolean;
  id: string;
  display_name: string | null;
  status: AdminUserState;
  point_balance: AdminUserPointBalance | null;
  created_at: string;
}

export interface AdminUserCollection {
  items: AdminUserSummary[];
  next_cursor: string | null;
  request_id: string;
}

export interface AdminUserDetail extends AdminUserSummary {
  account_closure?: { completed_at: string; closed_by: "self" | "admin"; closure_kind: "normal" | "forced" | "financial"; financial_suspended_at: string | null; forfeited_points: number; forfeited_prizes: number } | null;
  member_rank_detail?: AdminMemberRankDetail;
  email: string;
  email_verified_at: string | null;
  sms_verified: boolean;
  phone: string | null;
  verified_at: string | null;
  state_revision: number;
  tag_assignment_revision?: number;
  tags?: AdminUserTagAssignment[];
  updated_at: string;
}

export interface AdminUserDetailResponse {
  data: AdminUserDetail;
  request_id: string;
}

export interface AdminUserStateUpdate {
  closure_kind?: "normal" | "forced";
  status: "active" | "suspended" | "closed";
  expected_revision: number;
  reason: string;
}

export interface AdminUserStateMutation {
  user_id: string;
  status: "active" | "suspended" | "closed";
  state_revision: number;
  updated_at: string;
}

export interface AdminUserStateMutationResult {
  data: AdminUserStateMutation;
  idempotent_replay: boolean;
  request_id: string;
}

export interface AdminUserTag {
  id: string;
  name: string;
  is_active: boolean;
  revision: number;
  created_at: string;
  updated_at: string;
}

export interface AdminUserTagAssignment {
  id: string;
  name: string;
  is_active: boolean;
  assigned_at: string;
}

export interface AdminUserTagInput {
  name: string;
  is_active: boolean;
}

export interface AdminUserTagUpdate extends AdminUserTagInput {
  expected_revision: number;
}

export interface AdminUserTagCollection {
  items: AdminUserTag[];
  next_cursor: string | null;
  request_id: string;
}

export interface AdminUserTagMutationResult {
  data: AdminUserTag;
  idempotent_replay: boolean;
  request_id: string;
}

export interface AdminUserTagSet {
  user_id: string;
  revision: number;
  tags: AdminUserTagAssignment[];
}

export interface AdminUserTagSetResponse {
  data: AdminUserTagSet;
  request_id: string;
}

export interface AdminUserTagAssignmentChange {
  expected_revision: number;
}

export interface AdminUserTagSetMutationResult {
  data: AdminUserTagSet;
  idempotent_replay: boolean;
  request_id: string;
}

export interface AdminUserGachaHistoryItem {
  id: string;
  draw_result_id: string;
  gacha_id: string;
  gacha_version_id: string;
  gacha_title: string;
  prize_id: string;
  prize_name: string;
  rank_id: string;
  rank_name: string;
  status: string;
  exchange_point_snapshot: number;
  exchanged_point_amount: number | null;
  acquired_at: string;
  storage_expires_at: string;
  terminal_at: string | null;
}

export interface AdminUserGachaHistoryCollection {
  user_id: string;
  items: AdminUserGachaHistoryItem[];
  next_cursor: string | null;
  request_id: string;
}

export interface AdminUserReferralHistoryItem {
  id: string;
  referred_user_id: string;
  referred_user_display_name: string | null;
  status: "pending" | "rewarded" | "canceled";
  referred_at: string;
  registered_at: string;
}

export interface AdminUserReferralHistoryCollection {
  user_id: string;
  items: AdminUserReferralHistoryItem[];
  next_cursor: string | null;
  request_id: string;
}

export type AdminPaymentMethod =
  | "credit_card"
  | "paypay"
  | "konbini"
  | "virtual_account"
  | "netridecash"
  | "paidy";

export type AdminPaymentStatus =
  | "created"
  | "requires_action"
  | "processing"
  | "succeeded"
  | "failed"
  | "canceled"
  | "expired";

export interface AdminPayment {
  id: string;
  user: { id: string; display_name: string | null };
  provider: string;
  provider_label?: string;
  method_label?: string;
  adjustments?: AdminPaymentAdjustmentSummary;
  provider_payment_reference: string;
  method: AdminPaymentMethod;
  status: AdminPaymentStatus;
  provider_status: string | null;
  amount: { amount: number; currency: "JPY" };
  grant: {
    paid_points: number;
    bonus_points: number;
    granted_at: string | null;
  };
  expires_at: string | null;
  succeeded_at: string | null;
  created_at: string;
  updated_at: string;
}

${paymentDeclarations}

${b2Declarations}

export interface AdminPaymentCollection {
  data: AdminPayment[];
  pagination: {
    limit: number;
    has_more: boolean;
    next_cursor: string | null;
  };
  request_id: string;
}

export type AdminShippingStatus =
  | "requested"
  | "packing"
  | "shipped"
  | "delivered"
  | "hold"
  | "return_requested"
  | "returned"
  | "canceled";

export interface AdminShippingRequestSummary {
  id: string;
  user_id?: string;
  status: AdminShippingStatus;
  prize_count: number;
  created_at?: string;
  requested_at: string;
  shipped_at: string | null;
  carrier_code: string | null;
}

export interface AdminShippingItem {
  external_id?: string | null;
  model_number?: string | null;
  image?: AdminCatalogAssetReference | null;
  user_prize_id: string;
  product_id: string;
  name: string;
}

export interface AdminShippingRequestDetail extends AdminShippingRequestSummary {
  prize_ids: string[];
  items?: AdminShippingItem[];
  tracking_number: string | null;
  shipping_address: {
    recipient_name: string;
    postal_code: string;
    prefecture: string;
    city: string;
    street: string;
    building: string | null;
    phone_number: string;
  };
  status_history: Array<{
    from_status: string | null;
    to_status: string;
    reason_code: string;
    occurred_at: string;
  }>;
}

export interface AdminShippingRequestCollection {
  items: AdminShippingRequestSummary[];
  next_cursor: string | null;
}

export interface AdminShippingTransition {
  status: AdminShippingStatus;
  carrier_code?: string | null;
  tracking_number?: string | null;
  reason?: string | null;
}

export type AdminUserPrizeStatus =
  | "forfeited"
  | "stored"
  | "exchange_processing"
  | "converted"
  | "shipping_requested"
  | "packing"
  | "shipped"
  | "delivered"
  | "hold"
  | "return_requested"
  | "returned"
  | "expired"
  | "canceled";

export interface AdminUserPrizeActionState {
  allowed: boolean;
  unavailable_reason:
    | "payment_hold"
    | "status_not_actionable"
    | "storage_expired"
    | "exchange_points_unavailable"
    | "shipping_only"
    | "exchange_only"
    | null;
}

export interface AdminUserPrizeSummary {
  id: string;
  user: { id: string; display_name: string | null };
  prize: {
    id: string;
    name: string;
    image: AdminCatalogAssetReference | null;
    rank: { id: string; code: string; name: string };
  };
  gacha: { id: string; version_id: string; title: string };
  status: AdminUserPrizeStatus;
  fulfillment: {
    shipping_status: string | null;
    point_exchange_status: "processing" | "completed" | null;
  };
  exchange_points: number;
  exchanged_points: number | null;
  shipping_only?: boolean;
  exchange_only?: boolean;
  acquired_at: string;
  storage_expires_at: string;
  terminal_at: string | null;
  status_updated_at: string;
  allowed_actions: {
    shipping: AdminUserPrizeActionState;
    point_exchange: AdminUserPrizeActionState;
    selection: AdminUserPrizeActionState;
  };
}

export interface AdminUserPrizeCollection {
  items: AdminUserPrizeSummary[];
  next_cursor: string | null;
  request_id: string;
}

export interface AdminUserPrizeDetail extends AdminUserPrizeSummary {
  draw: {
    request_id: string;
    result_id: string;
    requested_count: number;
    executed_count: number;
    consumed_points: number;
    completed_at: string;
  };
  status_history: Array<{
    from_status: string | null;
    to_status: AdminUserPrizeStatus;
    reason_code: string;
    occurred_at: string;
  }>;
  shipping: {
    id: string;
    user_id?: string;
    status: string;
    prize_count: number;
    created_at?: string;
    requested_at: string;
    shipped_at: string | null;
    carrier_code: string | null;
    prize_ids: string[];
    items?: AdminShippingItem[];
    tracking_number: string | null;
    shipping_address: {
      recipient_name: string;
      postal_code: string;
      prefecture: string;
      city: string;
      street: string;
      building: string | null;
      phone_number: string;
    };
    status_history: Array<{
      from_status: string | null;
      to_status: string;
      reason_code: string;
      occurred_at: string;
    }>;
  } | null;
  point_exchange: {
    id: string;
    status: "processing" | "completed";
    exchange_points: number;
    completed_at: string | null;
  } | null;
}

export interface AdminUserPrizeDetailResponse {
  data: AdminUserPrizeDetail;
  request_id: string;
}

export interface AdminPointAdjustmentRequest {
  point_type: "paid" | "free";
  direction: "grant" | "deduct";
  amount: number;
  reason: string;
  current_password?: string;
}

export interface AdminPointAdjustment {
  adjustment_public_id: string;
  user_public_id: string;
  operation_public_id: string;
  point_type: "paid" | "free";
  direction: "grant" | "deduct";
  amount: number;
  reason: string;
  paid_balance_before: number;
  paid_balance_after: number;
  free_balance_before: number;
  free_balance_after: number;
  executed_at: string;
}

export interface AdminPointAdjustmentMutationResult {
  data: AdminPointAdjustment;
  idempotent_replay: boolean;
  request_id: string;
}

export interface AdminDashboardSalesSummary {
  payment_count: number;
  gross_sales_amount: number;
  refund_count: number;
  refund_amount: number;
  chargeback_count: number;
  chargeback_amount: number;
  net_sales_amount: number;
}

export interface AdminDashboardMonthlySales {
  provider_breakdown?: PaymentProviderSales[];
  month: string;
  timezone: "Asia/Tokyo";
  currency: "JPY";
  basis: "operational_event_aggregation_not_accounting_recognition";
  summary: AdminDashboardSalesSummary;
  days: Array<{ date: string; summary: AdminDashboardSalesSummary }>;
}

export interface AdminDashboardPayment {
  provider_label?: string;
  method_label?: string;
  payment_id: string;
  user_id: string;
  amount: number;
  currency: "JPY";
  plan_name: string;
  provider: string;
  payment_method?: AdminPaymentMethod | null;
  status: "succeeded";
  succeeded_at: string;
}

export interface AdminDashboardDailySales {
  date: string;
  timezone: "Asia/Tokyo";
  currency: "JPY";
  basis: "operational_event_aggregation_not_accounting_recognition";
  summary: AdminDashboardSalesSummary;
  items: AdminDashboardPayment[];
  next_cursor: string | null;
}

export interface AdminDashboardPointSummary {
  paid_consumed: number;
  free_consumed: number;
}

export interface AdminDashboardMonthlyPoints {
  month: string;
  timezone: "Asia/Tokyo";
  qa_excluded: true;
  summary: AdminDashboardPointSummary;
  days: Array<{ date: string; summary: AdminDashboardPointSummary }>;
}

export interface AdminDashboardPointConsumption {
  operation_id: string;
  user_id: string;
  source_type: string;
  draw_request_id: string | null;
  gacha_version_id: string | null;
  gacha_title: string | null;
  draw_count: number | null;
  paid_consumed: number;
  free_consumed: number;
  occurred_at: string;
}

export interface AdminDashboardDailyPoints {
  date: string;
  timezone: "Asia/Tokyo";
  qa_excluded: true;
  summary: AdminDashboardPointSummary;
  items: AdminDashboardPointConsumption[];
  next_cursor: string | null;
}

export interface AdminDashboardPaymentReversal {
  adjustment_id: string;
  payment_id: string;
  type: "refund" | "chargeback" | "chargeback_reversal";
  status:
    | "requested"
    | "points_reserved"
    | "submitted"
    | "processing"
    | "succeeded"
    | "failed"
    | "canceled"
    | "manual_review";
  amount: number;
  currency: "JPY";
  occurred_at: string;
  succeeded_at: string | null;
}

export interface AdminDashboardReversalHistory {
  start_date: string;
  end_date: string;
  timezone: "Asia/Tokyo";
  items: AdminDashboardPaymentReversal[];
  next_cursor: string | null;
}

export interface TotpEnrollment {
  enrollment_token: string;
  secret: string;
  otpauth_uri: string;
  expires_in: number;
}

export interface TotpConfirmation {
  enrollment_token: string;
  code: string;
}

export interface AdminEnrollmentResult {
  status: "confirmed" | "registered" | "authenticated";
  authenticated: boolean;
  admin: AdminIdentity | null;
}

export interface WebauthnOptionsRequest {
  label?: string;
}

export interface WebauthnRegistration {
  challenge_token: string;
  credential: Record<string, unknown>;
}

export interface RecoveryCodes {
  recovery_codes: string[];
}

export interface AdminReauthenticationRequest {
  method: AdminFreshAuthenticationMethod;
  password?: string;
  code?: string;
  challenge_token?: string;
  credential?: Record<string, unknown>;
}

export interface AdminAuthenticationPolicy {
  id: string;
  mfa_required: boolean;
  invitation_required: boolean;
  mfa_enrolled_admin_count: number;
  active_owner_count: number;
  revision: number;
  updated_at: string;
}

export interface AdminAuthenticationPolicyResponse {
  data: AdminAuthenticationPolicy;
  request_id: string;
}

export interface AdminAuthenticationPolicyUpdate {
  expected_revision: number;
  mfa_required: boolean;
  invitation_required: boolean;
  current_password?: string;
}

export interface AdminAuthenticationPolicyMutationResult {
  data: AdminAuthenticationPolicy;
  idempotent_replay: boolean;
  request_id: string;
}

export interface AdminAccountCreate {
  email: string;
  role: "admin" | "operator";
  temporary_password?: string;
}

export interface AdminAccountCreateResponse {
  data: {
    admin: { id: string; role: "admin" | "operator"; state: "active" | "invited" };
    invitation_token: string | null;
    invitation_expires_at: string | null;
  };
  request_id: string;
}

export interface AdminReauthenticationResponse {
  authenticated: true;
  fresh_mfa_expires_in: 300;
  admin: AdminIdentity;
}

export interface AdminLineMessagingSetting {
  id: string;
  linked_follow_message: string;
  pending_follow_message: string;
  login_relative_path: string;
  friend_add_url?: string | null;
  friends_count?: number;
  blocked_count?: number;
  reward_enabled?: boolean;
  reward_point_amount?: number;
  reward_expiration_days?: number;
  revision: number;
  updated_at: string;
}

export interface AdminLineMessagingSettingResponse {
  data: AdminLineMessagingSetting;
  request_id: string;
}

export interface AdminLineMessagingSettingUpdate {
  expected_revision: number;
  linked_follow_message: string;
  pending_follow_message: string;
  friend_add_url?: string | null;
  reward_enabled?: boolean;
  reward_point_amount?: number;
  reward_expiration_days?: number;
}

export interface AdminLineMessagingPreviewRequest {
  linked_follow_message: string;
  pending_follow_message: string;
  reward_enabled?: boolean;
  reward_point_amount?: number;
  reward_expiration_days?: number;
}

export interface AdminLineMessagingPreview {
  linked_follow_message: string;
  pending_follow_message: string;
  reward_enabled?: boolean;
  reward_point_amount?: number;
  reward_expiration_days?: number;
  request_id: string;
}

export interface AdminLineMessagingMutationResult {
  data: AdminLineMessagingSetting;
  idempotent_replay: boolean;
  request_id: string;
}

export interface AdminGachaNoticeDefault {
  default_notices: string | null;
  revision: number;
}

export interface AdminGachaNoticeDefaults {
  standard: AdminGachaNoticeDefault;
  login: AdminGachaNoticeDefault;
}

export interface AdminGachaNoticeDefaultUpdate {
  default_notices: string | null;
  expected_revision: number;
}

export interface AdminGachaNoticeDefaultsUpdate {
  standard: AdminGachaNoticeDefaultUpdate;
  login: AdminGachaNoticeDefaultUpdate;
}

export interface AdminGachaNoticeDefaultsResponse {
  data: AdminGachaNoticeDefaults;
  request_id: string;
}

export interface AdminGachaNoticeDefaultsMutationResult extends AdminGachaNoticeDefaultsResponse {
  idempotent_replay: boolean;
}

export interface AdminPreRegistrationUpdate {
  expected_revision: number;
  is_enabled: boolean;
  cutoff_at: string | null;
  point_amount: number;
}

export interface AdminPreRegistrationResponse {
  idempotent_replay?: boolean;
  data: {
    is_enabled: boolean;
    cutoff_at: string | null;
    point_amount: number;
    revision: number;
    snapshot_amount: number | null;
    started_at: string | null;
    completed_at: string | null;
    summary: {
      applicants: number; email_pending: number; sms_pending: number;
      eligible: number; pending: number; activated: number;
      failed: number; excluded: number; granted_points: number;
    };
    results: { user_id: string; status: "pending" | "activated" | "failed" | "excluded"; reason: string | null }[];
  };
}

export interface AdminUserPreRegistrationResponse {
  data: {
    pre_registered_at: string | null; created_at: string;
    email_verified: boolean; sms_verified: boolean;
    activated_at: string | null; point_amount: number | null; expires_at: string | null;
  };
}

${memberRankTypes}

export interface AdminMemberRankValue {
  code: "beginner" | "bronze" | "silver" | "gold" | "platinum" | "diamond" | "vip";
  reach_line: number | null;
  maintain_line: number | null;
  promotion_bonus: number;
  purchase_bonus_rate_bp: number;
}

export interface AdminMemberRankSettingsVersion {
  revision: number;
  action: "initial" | "schedule" | "cancel";
  effective_at: string;
  saved_at: string;
  saved_by: string | null;
  default_skip_count: number;
  ranks: AdminMemberRankValue[];
}

export interface AdminMemberRankSettings {
  revision: number;
  enabled: boolean;
  activated_at: string | null;
  current: AdminMemberRankSettingsVersion;
  scheduled: AdminMemberRankSettingsVersion | null;
  next_effective_at: string;
}

export interface AdminMemberRankSettingsUpdate {
  expected_revision: number;
  enabled: boolean;
  default_skip_count: number;
  ranks: AdminMemberRankValue[];
}

export interface AdminMemberRankSettingsCancel {
  expected_revision: number;
}

export interface AdminMemberRankSettingsResponse {
  data: AdminMemberRankSettings;
  request_id: string;
}

export interface AdminMemberRankSettingsMutation extends AdminMemberRankSettingsResponse {
  idempotent_replay: boolean;
}

export interface AdminMemberRankSettingsHistory {
  items: { before: AdminMemberRankSettingsVersion | null; after: AdminMemberRankSettingsVersion }[];
  next_before_revision: number | null;
  request_id: string;
}

export interface AdminShippingMinimumPointSetting {
  id: string;
  minimum_points: string;
  revision: number;
  updated_by_admin_id: string | null;
  updated_at: string;
}
export interface AdminShippingMinimumPointSettingResponse {
  data: AdminShippingMinimumPointSetting;
  request_id: string;
}
export interface AdminShippingMinimumPointSettingUpdate {
  minimum_points: string;
  expected_revision: number;
}
export interface AdminShippingMinimumPointSettingMutationResult extends AdminShippingMinimumPointSettingResponse {
  idempotent_replay: boolean;
}
export interface AdminReferralPointSetting {
  id: string;
  is_enabled: boolean;
  referrer_point_amount: number;
  referred_user_point_amount: number;
  reward_expiration_days: number;
  grant_condition: "referred_user_sms_verified";
  grant_timing: "on_sms_verification_completion";
  applies_to: "future_referrals_only";
  revision: number;
  updated_at: string;
}

export interface AdminReferralPointSettingResponse {
  data: AdminReferralPointSetting;
  request_id: string;
}

export interface AdminReferralPointSettingUpdate {
  expected_revision: number;
  is_enabled: boolean;
  referrer_point_amount: number;
  referred_user_point_amount: number;
  reward_expiration_days: number;
}

export interface AdminReferralPointSettingMutationResult {
  data: AdminReferralPointSetting;
  idempotent_replay: boolean;
  request_id: string;
}

export type AdminPointPurchaseAudience = "all_users" | "first_purchase_users";

export interface AdminPointPurchaseTargetTag {
  id: string;
  name: string;
  is_active: boolean;
}

export interface AdminPointPurchasePlan {
  id: string;
  name: string;
  amount: number;
  paid_point_amount: number;
  free_point_amount: number;
  sort_order: number;
  audience_code: AdminPointPurchaseAudience;
  target_user_tag?: AdminPointPurchaseTargetTag | null;
  is_active: boolean;
  status: "draft" | "published" | "retired";
  available_from: string | null;
  available_until: string | null;
  version: number;
  revision: number;
  created_at: string;
  updated_at: string;
}

export interface AdminPointPurchasePlanInput {
  name: string;
  amount: number;
  paid_point_amount: number;
  free_point_amount: number;
  sort_order: number;
  audience_code: AdminPointPurchaseAudience;
  target_user_tag_id?: string | null;
  is_active: boolean;
  available_from: string | null;
  available_until: string | null;
}

export interface AdminPointPurchasePlanUpdate extends AdminPointPurchasePlanInput {
  expected_revision: number;
}

export interface AdminPointPurchasePlanCollection {
  items: AdminPointPurchasePlan[];
  next_cursor: string | null;
  request_id: string;
}

export interface AdminPointPurchasePlanResponse {
  data: AdminPointPurchasePlan;
  request_id: string;
}

export interface AdminPointPurchasePlanMutationResult {
  data: AdminPointPurchasePlan;
  idempotent_replay: boolean;
  request_id: string;
}

export interface AdminLimitedBonusCampaign {
  id: string;
  point_purchase_plan_id: string;
  point_purchase_plan_version: number;
  is_enabled: boolean;
  starts_at: string;
  ends_at: string;
  bonus_point_amount: number;
  created_at: string;
  updated_at: string;
}

export interface AdminLimitedBonusCampaignInput {
  is_enabled: boolean;
  starts_at: string;
  ends_at: string;
  bonus_point_amount: number;
}

export interface AdminLimitedBonusCampaignCollection {
  items: AdminLimitedBonusCampaign[];
  request_id: string;
}

export interface AdminLimitedBonusCampaignMutationResult {
  data: AdminLimitedBonusCampaign;
  idempotent_replay: boolean;
  request_id: string;
}

export type AdminQaPlanStatus =
  | "active"
  | "paused"
  | "completed"
  | "disabled";

export interface AdminQaPlanItemInput {
  prize_id: string;
  quantity: number;
  sort_order: number;
  fixed_image_asset_id: string | null;
  fixed_video_asset_id: string | null;
}

export interface AdminQaPlanItem extends AdminQaPlanItemInput {
  id: string;
  consumed_count: number;
}

export interface AdminQaPlanCreate {
  user_id: string;
  gacha_id: string;
  title: string;
  reason: string;
  starts_at: string | null;
  ends_at: string | null;
  items: AdminQaPlanItemInput[];
}

export interface AdminQaPlanUpdate {
  revision: number;
  title: string;
  reason: string;
  starts_at: string | null;
  ends_at: string | null;
}

export interface AdminQaPlanSummary {
  id: string;
  code: string;
  revision: number;
  user_id: string;
  gacha_id: string;
  status: AdminQaPlanStatus;
  title: string;
  starts_at: string | null;
  ends_at: string | null;
  archived_at: string | null;
}

export interface AdminQaPlanAssignment {
  id: string;
  user_id: string;
  status: "assigned" | "unassigned";
  revision: number;
  assigned_at: string;
  unassigned_at: string | null;
}

export interface AdminQaPlanDetail extends AdminQaPlanSummary {
  reason: string;
  items: AdminQaPlanItem[];
  assignments: AdminQaPlanAssignment[];
  execution_count: number;
}

export interface AdminQaPlanCollection {
  items: AdminQaPlanSummary[];
  next_cursor: string | null;
}

export interface AdminQaTestUser {
  user_id: string;
  user_state: string;
  mode_id: string | null;
  revision: number | null;
  is_enabled: boolean;
  is_active: boolean;
  reason: string | null;
  starts_at: string | null;
  ends_at: string | null;
  updated_at: string | null;
}

export interface AdminQaTestUserCollection {
  items: AdminQaTestUser[];
  next_cursor: string | null;
}

export interface AdminQaTestUserSave {
  revision?: number;
  reason: string;
}

export interface AdminQaTestUserMode {
  id: string;
  revision: number;
  is_enabled: boolean;
  is_active: boolean;
  reason: string;
  starts_at: string | null;
  ends_at: string | null;
  disabled_at: string | null;
  updated_at: string;
}

export interface AdminQaTestUserModeEnvelope {
  user_id: string;
  mode: AdminQaTestUserMode | null;
}

export interface AdminQaGachaGuaranteeUser {
  id: string;
  display_name: string | null;
  state: string;
}

export interface AdminQaGachaGuaranteePrize {
  id: string;
  name: string;
  rank_name: string | null;
}

export interface AdminQaGachaGuaranteeAssignment {
  id: string;
  revision: number;
  status: "assigned" | "unassigned";
  user: AdminQaGachaGuaranteeUser;
  prize: AdminQaGachaGuaranteePrize;
  is_resolvable: boolean;
  issue_code: "PUBLISHED_PRIZE_UNAVAILABLE" | null;
  assigned_at: string;
  unassigned_at: string | null;
  updated_at: string;
}

export interface AdminQaGachaGuaranteeUserOption {
  id: string;
  display_name: string | null;
}

export interface AdminQaGachaGuaranteePrizeOption {
  id: string;
  name: string;
  rank_name: string | null;
}

export interface AdminQaGachaGuaranteeCollection {
  gacha_id: string;
  items: AdminQaGachaGuaranteeAssignment[];
  test_users: AdminQaGachaGuaranteeUserOption[];
  prizes: AdminQaGachaGuaranteePrizeOption[];
}

export interface AdminQaGachaGuaranteeSave {
  revision?: number;
  user_id: string;
  prize_id: string;
}

export interface AdminQaPreflight {
  plan_id: string;
  revision: number;
  valid: boolean;
  validation_codes: string[];
  assigned_test_user_count: number;
  remaining_draw_count: number;
  gacha_version_id: string | null;
  probability_version_id: string | null;
}

export interface AdminQaMutationResult<T> {
  data: T;
  idempotent_replay: boolean;
}

export type AdminQaDrawCount = 1 | 5 | 10 | 100 | 1000;

export interface AdminQaExecutionRequest {
  assignment_id: string;
  plan_revision: number;
  assignment_revision: number;
  draw_count: AdminQaDrawCount;
}

export interface AdminQaExecutionPreflight extends AdminQaExecutionRequest {
  plan_id: string;
  user_id: string | null;
  gacha_id: string | null;
  valid: boolean;
  validation_codes: string[];
  required_points: number;
  available_points: number;
  remaining_sales_count: number;
  remaining_plan_count: number;
  gacha_version_id: string | null;
  probability_version_id: string | null;
}

export interface AdminQaExecutionSummary {
  id: string;
  plan_id: string | null;
  assignment_id: string | null;
  guarantee_assignment_id: string | null;
  user_id: string;
  gacha_id: string;
  gacha_version_id: string;
  draw_request_id: string;
  executed_count: number;
  status: "completed";
  executed_at: string;
}

export interface AdminQaCountRow {
  count: number;
  rank?: { id: string; code: string; name: string };
  prize?: { id: string; name: string };
}

export interface AdminQaExecutionDetail extends AdminQaExecutionSummary {
  requested_count: AdminQaDrawCount;
  point_cost_total: number;
  consumed_paid_points: number;
  consumed_free_points: number;
  point_back_total: number;
  sales_count_delta: number;
  inventory_prize_delta_total: number;
  rank_counts: AdminQaCountRow[];
  prize_counts: AdminQaCountRow[];
  probability_version: { id: string; version: number } | null;
  processing_duration_ms: number;
  failure_reason: null;
  metadata: {
    qa_mode_public_id: string;
    qa_kind: "legacy_plan" | "persistent_guarantee";
    qa_plan_public_id: string | null;
    qa_guarantee_assignment_public_id: string | null;
    guaranteed_prize_public_id: string | null;
    plan_item_public_ids: string[];
  };
}

export interface AdminQaExecutionCollection {
  items: AdminQaExecutionSummary[];
  next_cursor: string | null;
}

export interface AdminQaExecutionMutationResult {
  data: AdminQaExecutionDetail;
  idempotent_replay: boolean;
}

export interface AdminCatalogCategory {
  id: string;
  code: string;
  slug: string;
  name: string;
  description: string | null;
  sort_order: number;
  is_visible: boolean;
  is_archived?: boolean;
  revision?: number;
  archived_at?: string | null;
  created_at: string;
  updated_at: string;
}

export interface AdminCatalogTag {
  id: string;
  code: string;
  slug: string;
  name: string;
  sort_order: number;
  is_visible: boolean;
  is_archived?: boolean;
  revision?: number;
  archived_at?: string | null;
  created_at: string;
  updated_at: string;
}

export interface AdminCatalogRank {
  id: string;
  rank_name: string;
  lineup_image: AdminCanonicalAssetSnapshot;
  result_image: AdminCanonicalAssetSnapshot;
  show_total_stock: boolean;
  status: "active" | "inactive";
  display_order: number;
  revision_number: number;
  revision: number;
  has_usage: boolean;
  used_by_published_gacha: boolean;
  created_at: string;
  updated_at: string;
}

export interface AdminCatalogRankReference {
  id: string;
  code?: string;
  name: string;
  sort_order: number;
}

export interface AdminCanonicalAssetSnapshot {
  id: string;
  path: string;
  mime_type: string;
  alt_text: string | null;
}

export interface AdminCatalogAssetReference {
  id: string;
  media_type: "image" | "video";
  mime_type: string;
  alt_text: string | null;
  public_path: string | null;
  is_public: boolean;
}

export interface AdminCatalogPrize {
  external_id?: string | null;
  id: string;
  code: string;
  name: string;
  description: string | null;
  display_price: number;
  exchange_points: number;
  shipping_only?: boolean;
  exchange_only?: boolean;
  cost_price: number;
  is_visible: boolean;
  rank: AdminCatalogRankReference;
  presentation_asset: AdminCatalogAssetReference | null;
  is_archived?: boolean;
  revision?: number;
  archived_at?: string | null;
  created_at: string;
  updated_at: string;
}

export interface AdminCatalogPresentationAsset extends AdminCatalogAssetReference {
  byte_size: number;
  checksum_sha256: string;
  is_archived?: boolean;
  revision?: number;
  archived_at?: string | null;
  created_at: string;
  updated_at: string;
}

export interface AdminRankEffect extends AdminCatalogPresentationAsset {
  content_path: string;
  is_default?: boolean;
}

export interface AdminRankEffectCreate {
  title: string;
  asset_type: "image" | "video";
  is_active: boolean;
  file_name: string;
  mime_type: string;
  content_base64: string;
}

export interface AdminRankEffectUpdate {
  expected_revision: number;
  is_default?: boolean;
  title: string;
  asset_type: "image" | "video";
  is_active: boolean;
  file_name?: string;
  mime_type?: string;
  content_base64?: string;
}

export interface AdminCatalogCategoryCreate {
  code: string;
  slug: string;
  name: string;
  description: string | null;
  sort_order: number;
  is_visible: boolean;
}

export interface AdminCatalogCategoryUpdate {
  expected_revision: number;
  slug: string;
  name: string;
  description: string | null;
  sort_order: number;
  is_visible: boolean;
}

export interface AdminCatalogTagCreate {
  code: string;
  slug: string;
  name: string;
  sort_order: number;
  is_visible: boolean;
}

export interface AdminCatalogTagUpdate {
  expected_revision: number;
  slug: string;
  name: string;
  sort_order: number;
  is_visible: boolean;
}

export interface AdminDirectUpload {
  file_name: string;
  mime_type: "image/gif" | "image/jpeg" | "image/png" | "image/webp";
  content_base64: string;
}

export interface AdminCatalogRankCreate {
  rank_name: string;
  lineup_image: AdminDirectUpload;
  result_image: AdminDirectUpload;
  show_total_stock?: boolean;
  status?: "active" | "inactive";
}

export interface AdminCatalogRankUpdate {
  expected_revision: number;
  rank_name: string;
  lineup_image?: AdminDirectUpload;
  result_image?: AdminDirectUpload;
  show_total_stock: boolean;
  status: "active" | "inactive";
}

export interface AdminCatalogRankReorderItem {
  rank_id: string;
  expected_revision: number;
  display_order: number;
}

export interface AdminCatalogRankReorder {
  items: AdminCatalogRankReorderItem[];
}

export interface AdminCatalogRankReorderResult {
  data: { items: AdminCatalogRank[] };
  idempotent_replay: boolean;
}

export interface AdminGachaRank {
  videos?: AdminRankVideo[];
  id: string;
  gacha_id: string;
  rank: AdminCatalogRank;
  current_video: AdminCanonicalAssetSnapshot | null;
  video_revision_number: number | null;
  revision: number;
  first_published_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface AdminGachaRankListItem {
  videos?: AdminRankVideo[];
  rank: AdminCatalogRank;
  gacha_rank_id: string | null;
  gacha_rank_revision: number | null;
  video_revision_number: number | null;
  current_video: AdminCanonicalAssetSnapshot | null;
  can_unset_video: boolean;
}

export interface AdminGachaRankCollection {
  items: AdminGachaRankListItem[];
}

export interface AdminRankVideoInput {
  video_asset_id: string;
  weight_percent: string;
}

export interface AdminRankVideo {
  video: AdminCanonicalAssetSnapshot;
  weight_percent: string;
  sort_order: number;
}

export interface AdminGachaRankVideosSet {
  items: AdminRankVideoInput[];
  expected_revision?: number;
}

export interface AdminGachaRankVideoSet {
  video_asset_id: string;
  expected_revision?: number;
}

export interface AdminGachaRankVideoUnset {
  expected_revision: number;
}

export interface AdminGachaRankMutationResult {
  data: AdminGachaRank;
  idempotent_replay: boolean;
}

export interface AdminGachaVersionPrize extends AdminCatalogPrize {
  registered_name?: string;
  display_revision?: number;
  display_name?: string | null;
  grade_label?: string | null;
  cost_price: number;
  total_inventory: number;
  available_inventory: number;
  awarded_inventory?: number;
  withdrawn_inventory?: number;
  inventory_revision?: number;
  version_sort_order: number;
  revision: number;
}

export interface AdminGachaVersionPrizeCreate {
  external_id?: string | null;
  presentation_asset_id: string | null;
  name: string;
  total_inventory: number;
  exchange_points: number;
  shipping_only?: boolean;
  banner_id?: string;
  cost_price: number;
  is_active: boolean;
  expected_version_revision: number;
}

export interface AdminPrizeExternalIdUpdate {
  external_id: string | null;
  expected_revision: number;
  expected_version_revision: number;
}

export interface AdminGachaVersionPrizeUpdate extends AdminGachaVersionPrizeCreate {
  available_inventory?: number;
  expected_revision: number;
  expected_inventory_revision?: number;
  inventory_reason?: string;
}

export interface AdminGachaVersionPrizeCollection {
  items: AdminGachaVersionPrize[];
  version_revision: number;
}

export interface AdminCatalogPresentationAssetCreate {
  storage_identifier: string;
  public_path: string;
  checksum_sha256: string;
  media_type: "image" | "video";
  mime_type: string;
  byte_size: number;
  alt_text: string | null;
  is_public: boolean;
}

export interface AdminCatalogPresentationAssetUpdate {
  expected_revision: number;
  alt_text: string | null;
  is_public: boolean;
}

export interface AdminCatalogReference {
  id: string;
  code: string;
  name: string;
}

export interface AdminCatalogGachaVersionSummary {
  id: string;
  version_number: number;
  status: "draft" | "published";
  title: string;
}

export type AdminGachaAllowedDrawCount = 1 | 5 | 10 | 100 | 1000;

export type AdminGachaType = "standard" | "login_daily" | "signup_once";

export interface AdminCompositionRank {
  rank_id: string;
  rank_revision_number: number | null;
  video_asset_id?: string | null;
  videos?: AdminRankVideoInput[];
  presentation?: { name: string; lineup_image: AdminCanonicalAssetSnapshot; result_image: AdminCanonicalAssetSnapshot };
}

export interface AdminCompositionPrize {
  source_prize_id?: string;
  source_version_id?: string;
  external_id?: string | null;
  name: string;
  presentation_asset_id: string;
  rank_id: string;
  exchange_points: number;
  cost_price: number;
  initial_inventory: number;
  shipping_only: boolean;
  exchange_only?: boolean;
  banner_id?: string;
  percentage: string | null;
}

export interface AdminNotionSyncRun {
  id: string;
  status: "queued" | "processing" | "completed" | "failed";
  trigger: "manual" | "periodic" | "business";
  read_count: number;
  updated_count: number;
  unchanged_count: number;
  duplicate_count: number;
  invalid_count: number;
  missing_count: number;
  failed_count: number;
  error_code: string | null;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
  duplicate_ids: string[];
  missing_ids: string[];
}
export interface AdminNotionSyncCollection {
  items: AdminNotionSyncRun[];
}
export interface AdminNotionStatus {
  enabled: boolean;
  configured: boolean;
  latest: AdminNotionSyncRun | null;
  active: AdminNotionSyncRun | null;
  last_success_at: string | null;
  last_failure_at: string | null;
  error_code: string | null;
}
export interface AdminInventoryCard {
  external_id: string;
  name: string | null;
  asset: AdminCatalogAssetReference | null;
  allocation: number;
  stored: number;
  required_quantity: number;
  shipped: number;
  returned: number;
  notion_on_hand: number | null;
  notion_available: number | null;
  notion_read_at: string | null;
}
export interface AdminInventoryCardCollection {
  items: AdminInventoryCard[];
  next_cursor: string | null;
  unlinked_prize_count: number;
}
export interface AdminInventoryBreakdown {
  gacha_id: string;
  gacha_name: string;
  management_status: "draft" | "scheduled" | "published" | "sales_paused" | "unpublished";
  gacha_archived: boolean;
  version_id: string;
  version_number: number;
  is_selected_version: boolean;
  allocation: number;
  unwon: number;
  won: number;
  stored: number;
  shipped: number;
  returned: number;
}
export interface AdminInventoryCardDetail {
  data: AdminInventoryCard;
  breakdown: AdminInventoryBreakdown[];
  next_cursor: string | null;
  status_counts: Record<string, number>;
}
export interface AdminInventoryUnlinkedPrize {
  id: string;
  prize_id: string;
  prize_name: string;
  gacha_id: string;
  gacha_name: string;
  management_status: AdminInventoryBreakdown["management_status"];
  gacha_archived: boolean;
  version_id: string;
  version_number: number;
  allocation: number;
  stored: number;
  quantity: number;
}
export interface AdminInventoryUnlinkedCollection {
  items: AdminInventoryUnlinkedPrize[];
  next_cursor: string | null;
  total_count: number;
}
export interface AdminGachaDraftPrizeRemove {
  expected_version_revision: number;
}
export interface AdminGachaDraftPrizeRemovalResult {
  data: { id: string; gacha_version_id: string; gacha_version_revision: number };
  idempotent_replay: boolean;
}
export interface AdminPrizeImportInput {
  file_name: string;
  content_base64: string;
  expected_version_revision: number;
}
export interface AdminPrizeImportApplyInput extends AdminPrizeImportInput {
  plan_checksum: string;
}
export interface AdminPrizeImportSummary {
  create: number;
  update: number;
  unchanged: number;
}
export interface AdminPrizeImportMessage {
  row: number | null;
  column: string | null;
  code: string;
  message: string;
  items?: { external_id: string | null; name: string; rank: string; quantity: number }[];
}
export interface AdminPrizeImportValidation {
  code: "CSV_VALIDATION_FAILED";
  errors: AdminPrizeImportMessage[];
  error_count: number;
}
export interface AdminPrizeImportPlan {
  plan_checksum: string;
  summary: AdminPrizeImportSummary;
  rows: {
    row: number;
    external_id: string;
    action: "create" | "update" | "unchanged";
    changes: { field: string; before: string | number | boolean | null; after: string | number | boolean | null }[];
  }[];
  warnings: AdminPrizeImportMessage[];
}
export interface AdminPrizeImportResult {
  data: { id: string; gacha_version_id: string; gacha_version_revision: number; summary: AdminPrizeImportSummary };
  idempotent_replay: boolean;
}
export interface AdminPrizeImportHistory {
  items: { id: string; actor_public_id: string; occurred_at: string; file_name: string; summary: AdminPrizeImportSummary }[];
  next_before: string | null;
}

export type AdminEffectSeries = "pokezou" | "iseki" | "battle" | "orika";

export interface AdminGachaComposition {
  use_default_rank_video?: boolean;
  gacha_type: AdminGachaType;
  title: string;
  description: string | null;
  notices: string | null;
  presentation_asset_id: string;
  price_points: number;
  minimum_exchange_points: number | null;
  publish_start_at: string | null;
  publish_end_at: string | null;
  category_id: string | null;
  tag_ids: string[];
  total_count: number | null;
  effect_series?: AdminEffectSeries | null;
  daily_draw_limit: number;
  audience_code: "all_users" | "first_time_users" | "line_users";
  member_rank_mode?: "none" | "at_least" | "only" | "at_most";
  member_rank_level?: number | null;
  purchase_count_mode?: "none" | "eq" | "gte" | "lt";
  purchase_count_value?: number | null;
  purchase_amount_mode?: "none" | "eq" | "gte" | "lt";
  purchase_amount_value?: number | null;
  purchase_right_unit_amount?: number | null;
  purchase_right_max_count?: number | null;
  first_time_eligible_days: number;
  allowed_draw_counts: AdminGachaAllowedDrawCount[];
  ranks: AdminCompositionRank[];
  prizes: AdminCompositionPrize[];
}

export interface AdminGachaCompositionSave extends AdminGachaComposition {
  publish_start_at: string;
}

export interface AdminGachaCompositionUpdate {
  expected_revision: number;
  expected_version_revision: number;
  composition: AdminGachaCompositionSave;
}

export interface AdminLoginInventoryUpdate {
  expected_revision: number;
  available_quantity: number;
  reason: string;
}

export interface AdminCatalogGachaCoreVersion {
  id: string;
  version_number: number;
  status: "draft" | "published";
  title: string;
  description: string | null;
  notices: string | null;
  price_points: number;
  total_count: number;
  minimum_exchange_points?: number | null;
  effect_series?: AdminEffectSeries | null;
  daily_draw_limit: number;
  audience_code: "all_users" | "first_time_users" | "line_users";
  member_rank_mode?: "none" | "at_least" | "only" | "at_most";
  member_rank_level?: number | null;
  purchase_count_mode?: "none" | "eq" | "gte" | "lt";
  purchase_count_value?: number | null;
  purchase_amount_mode?: "none" | "eq" | "gte" | "lt";
  purchase_amount_value?: number | null;
  purchase_right_unit_amount?: number | null;
  purchase_right_max_count?: number | null;
  first_time_eligible_days?: number;
  allowed_draw_counts?: AdminGachaAllowedDrawCount[];
  presentation_asset: AdminCatalogAssetReference | null;
  publish_start_at: string;
  publish_end_at: string | null;
  revision?: number;
}

export interface AdminLoginGachaCoreVersion extends Omit<AdminCatalogGachaCoreVersion, "total_count"> {
  total_count: null;
}

export type AdminCatalogGachaCoreVersionRepresentation = AdminCatalogGachaCoreVersion | AdminLoginGachaCoreVersion;

export interface AdminCatalogGacha {
  gacha_type?: AdminGachaType;
  id: string;
  public_code?: string;
  code: string;
  slug: string;
  state: "draft" | "active" | "disabled";
  sold_count: number;
  category: AdminCatalogReference | null;
  tags: AdminCatalogReference[];
  published_version: AdminCatalogGachaVersionSummary | null;
  current_version?: AdminCatalogGachaCoreVersionRepresentation | null;
  publication_status?: "draft" | "published" | "scheduled" | "sales_paused" | "unpublished";
  first_published_at?: string | null;
  version_count: number;
  has_draw_history: boolean;
  is_archived: boolean;
  revision: number;
  archived_at: string | null;
  created_at: string;
  updated_at: string;
}

export type AdminGachaUsageHistoryStatus =
  | "selection_pending"
  | "shipping"
  | "point_exchange"
  | "expired"
  | "hold"
  | "canceled";

export interface AdminGachaUsageHistoryStatusCount {
  status: AdminGachaUsageHistoryStatus;
  count: number;
}

export interface AdminGachaUsageHistoryUser {
  id: string;
  display_name: string | null;
}

export interface AdminGachaUsageHistoryItem {
  id: string;
  user: AdminGachaUsageHistoryUser;
  executed_count: 1 | 5 | 10 | 100 | 1000;
  status_summary: AdminGachaUsageHistoryStatusCount[];
  used_at: string;
}

export interface AdminGachaPurchaseRights {
  data: Array<{ user_id: string; counted_amount: string; earned_count: string; used_count: string; remaining_count: string }>;
  has_more: boolean;
}

export interface AdminReportingExportJobStatus {
  export_job_id: string;
  status: "queued" | "processing" | "completed" | "failed" | "expired";
}

export interface AdminGachaUsageHistoryCollection {
  gacha_id: string;
  items: AdminGachaUsageHistoryItem[];
  next_cursor: string | null;
  request_id: string;
}

export type AdminGachaUsagePrizeStatus =
  | "stored"
  | "exchange_processing"
  | "converted"
  | "shipping_requested"
  | "packing"
  | "shipped"
  | "delivered"
  | "hold"
  | "return_requested"
  | "returned"
  | "expired"
  | "canceled";

export interface AdminGachaUsageHistoryPrize {
  draw_result_id: string;
  sequence: number;
  prize_id: string;
  rank: { id: string; name: string };
  prize_name: string;
  thumbnail: AdminCatalogAssetReference | null;
  exchange_points: number;
  status: AdminGachaUsagePrizeStatus;
  status_updated_at: string;
}

export interface AdminGachaUsageHistoryDetail {
  id: string;
  gacha: { id: string; version_id: string; title: string };
  user: AdminGachaUsageHistoryUser;
  executed_count: 1 | 5 | 10 | 100 | 1000;
  consumed_points: number;
  used_at: string;
  status_summary: AdminGachaUsageHistoryStatusCount[];
  prizes: AdminGachaUsageHistoryPrize[];
}

export interface AdminGachaUsageHistoryDetailResponse {
  data: AdminGachaUsageHistoryDetail;
  request_id: string;
}

export interface AdminCatalogGachaCreate {
  code: string;
  slug: string;
  category_id: string;
  tag_ids: string[];
}

export interface AdminCatalogGachaCoreCreate {
  title: string;
  category_id: string;
  tag_ids: string[];
  price_points: number;
  total_count: number;
  effect_series?: AdminEffectSeries | null;
  daily_draw_limit: number;
  audience_code: "all_users" | "first_time_users" | "line_users";
  member_rank_mode?: "none" | "at_least" | "only" | "at_most";
  member_rank_level?: number | null;
  purchase_count_mode?: "none" | "eq" | "gte" | "lt";
  purchase_count_value?: number | null;
  purchase_amount_mode?: "none" | "eq" | "gte" | "lt";
  purchase_amount_value?: number | null;
  purchase_right_unit_amount?: number | null;
  purchase_right_max_count?: number | null;
  first_time_eligible_days?: number;
  allowed_draw_counts?: AdminGachaAllowedDrawCount[];
  presentation_asset_id: string;
  publish_start_at: string;
  publish_end_at: string | null;
  description: string | null;
  notices: string | null;
}

export interface AdminCatalogGachaUpdate {
  expected_revision: number;
  expected_version_revision?: number;
  title?: string;
  category_id: string;
  tag_ids: string[];
  price_points?: number;
  total_count?: number;
  effect_series?: AdminEffectSeries | null;
  daily_draw_limit?: number;
  audience_code?: "all_users" | "first_time_users" | "line_users";
  member_rank_mode?: "none" | "at_least" | "only" | "at_most";
  member_rank_level?: number | null;
  purchase_count_mode?: "none" | "eq" | "gte" | "lt";
  purchase_count_value?: number | null;
  purchase_amount_mode?: "none" | "eq" | "gte" | "lt";
  purchase_amount_value?: number | null;
  purchase_right_unit_amount?: number | null;
  purchase_right_max_count?: number | null;
  first_time_eligible_days?: number;
  allowed_draw_counts?: AdminGachaAllowedDrawCount[];
  management_status?: "draft" | "scheduled" | "published" | "sales_paused" | "unpublished";
  presentation_asset_id?: string;
  publish_start_at?: string;
  publish_end_at?: string | null;
  description?: string | null;
  notices?: string | null;
}

export interface AdminGachaThumbnailUpload {
  file_name: string;
  mime_type: "image/gif" | "image/jpeg" | "image/png" | "image/webp";
  content_base64: string;
}

export interface AdminCatalogGachaVersionPrizeInput {
  prize_id: string;
  initial_inventory: number;
  sort_order: number;
}

export interface AdminCatalogGachaVersionPrize {
  prize: {
    id: string;
    code: string;
    name: string;
    rank: AdminCatalogReference;
  };
  initial_inventory: number;
  sort_order: number;
}

export interface AdminCatalogGachaVersion {
  id: string;
  version_number: number;
  status: "draft" | "published";
  title: string;
  description: string | null;
  notices: string | null;
  price_points: number;
  total_count: number;
  minimum_exchange_points?: number | null;
  effect_series?: AdminEffectSeries | null;
  daily_draw_limit?: number;
  audience_code?: "all_users" | "first_time_users" | "line_users";
  member_rank_mode?: "none" | "at_least" | "only" | "at_most";
  member_rank_level?: number | null;
  purchase_count_mode?: "none" | "eq" | "gte" | "lt";
  purchase_count_value?: number | null;
  purchase_amount_mode?: "none" | "eq" | "gte" | "lt";
  purchase_amount_value?: number | null;
  purchase_right_unit_amount?: number | null;
  purchase_right_max_count?: number | null;
  first_time_eligible_days?: number;
  allowed_draw_counts?: AdminGachaAllowedDrawCount[];
  presentation_asset: AdminCatalogAssetReference | null;
  published_probability_version: {
    id: string;
    version_number: number;
    status: "draft" | "published";
  } | null;
  cloned_from_version: {
    id: string;
    version_number: number;
  } | null;
  publish_start_at: string;
  publish_end_at: string | null;
  published_at: string | null;
  prizes: AdminCatalogGachaVersionPrize[];
  is_archived: boolean;
  revision: number;
  archived_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface AdminLoginGachaVersion extends Omit<AdminCatalogGachaVersion, "total_count"> {
  total_count: null;
}

export type AdminCatalogGachaVersionRepresentation = AdminCatalogGachaVersion | AdminLoginGachaVersion;

export interface AdminCatalogGachaVersionCreate {
  member_rank_mode?: "none" | "at_least" | "only" | "at_most";
  member_rank_level?: number | null;
  purchase_count_mode?: "none" | "eq" | "gte" | "lt";
  purchase_count_value?: number | null;
  purchase_amount_mode?: "none" | "eq" | "gte" | "lt";
  purchase_amount_value?: number | null;
  purchase_right_unit_amount?: number | null;
  purchase_right_max_count?: number | null;
  title: string;
  description: string | null;
  notices: string | null;
  price_points: number;
  total_count: number;
  presentation_asset_id: string | null;
  publish_start_at: string;
  publish_end_at: string | null;
  prizes: AdminCatalogGachaVersionPrizeInput[];
}

export interface AdminCatalogGachaVersionUpdate
  extends AdminCatalogGachaVersionCreate {
  expected_revision: number;
}

export interface AdminGachaPublishedProbabilityCandidate {
  id: string;
  version_number: number;
  published_at: string | null;
  snapshot_sha256: string;
  stage_count: number;
  validation_status: "valid" | "invalid";
}

export interface AdminGachaProbabilitySelection {
  gacha_version_id: string;
  gacha_version_revision: number;
  selected_probability: AdminGachaPublishedProbabilityCandidate | null;
}

export interface AdminGachaProbabilitySelectionRequest {
  expected_revision: number;
  probability_version_id: string;
}

export interface AdminGachaPublishBlockingReason {
  code: string;
  message: string;
}

export interface AdminGachaPublishPreflight {
  gacha_version_id: string;
  publishable: boolean;
  selected_probability: {
    id: string;
    snapshot_sha256: string;
  } | null;
  validation_codes: string[];
  blocking_reasons: AdminGachaPublishBlockingReason[];
  gacha_version_revision: number;
  request_id: string;
}

export interface AdminGachaPublishPreflightRequest {
  expected_revision: number;
}

export interface AdminGachaImmediatePublishRequest {
  expected_revision: number;
  expected_gacha_revision: number;
}

export interface AdminGachaPublishScheduleRequest {
  scheduled_for: string;
  expected_revision: number;
  expected_gacha_revision: number;
}

export interface AdminGachaPublishScheduleCancelRequest {
  expected_schedule_revision: number;
  expected_gacha_revision: number;
  expected_version_revision: number;
}

export interface AdminGachaPublishedVersionState {
  id: string;
  version_number: number;
  status?: "published";
  published_at?: string | null;
}

export interface AdminGachaDrawStateSummary {
  status: "selling" | "paused" | "sold_out";
  sold_count: number;
  total_count: number;
}

export interface AdminLoginGachaDrawStateSummary extends Omit<AdminGachaDrawStateSummary, "total_count"> {
  total_count: null;
}

export type AdminGachaDrawStateRepresentation = AdminGachaDrawStateSummary | AdminLoginGachaDrawStateSummary;

export interface AdminGachaPublishState {
  gacha_id: string;
  gacha_revision: number;
  current_published_version: AdminGachaPublishedVersionState | null;
  selected_probability: {
    id: string;
    snapshot_sha256: string;
  } | null;
  draw_state: AdminGachaDrawStateRepresentation | null;
  publish_schedule?: AdminGachaPublishSchedule | null;
}

export type AdminGachaSalesPauseReason =
  | "operations_review"
  | "inventory_review"
  | "incident_response";

export interface AdminGachaSalesPauseRequest {
  expected_gacha_revision: number;
  reason_code: AdminGachaSalesPauseReason;
}

export interface AdminGachaSalesResumeRequest {
  expected_gacha_revision: number;
}

export interface AdminGachaSalesState {
  gacha_id: string;
  status: "selling" | "paused";
  gacha_revision: number;
  paused_at: string | null;
  resumed_at: string | null;
  reason_code: AdminGachaSalesPauseReason | null;
  current_published_version: AdminGachaPublishedVersionState | null;
  selected_probability: {
    id: string;
    snapshot_sha256: string;
  } | null;
  draw_state: AdminGachaDrawStateRepresentation | null;
  publish_schedule: AdminGachaPublishSchedule | null;
  request_id: string;
}

export interface AdminGachaSalesPreflight {
  operation: "pause" | "resume";
  allowed: boolean;
  validation_codes: string[];
  blocking_reasons: AdminGachaPublishBlockingReason[];
  sales_state: AdminGachaSalesState;
  request_id: string;
}

export interface AdminGachaUnpublishRequest {
  expected_gacha_revision: number;
}

export interface AdminGachaUnpublishState {
  gacha_id: string;
  status: "published" | "unpublished";
  gacha_revision: number;
  sales_status: "selling" | "paused";
  deactivated_at: string | null;
  current_published_version: AdminGachaPublishedVersionState | null;
  selected_probability: {
    id: string;
    snapshot_sha256: string;
  } | null;
  draw_state: AdminGachaDrawStateRepresentation | null;
  publish_schedule: AdminGachaPublishSchedule | null;
  request_id: string;
}

export interface AdminGachaUnpublishPreflight {
  allowed: boolean;
  validation_codes: string[];
  blocking_reasons: AdminGachaPublishBlockingReason[];
  state: AdminGachaUnpublishState;
  request_id: string;
}

export interface AdminGachaImmediatePublish {
  gacha_version_id: string;
  status: "published";
  published_at: string;
  gacha_version_revision: number;
  gacha_revision: number;
  selected_probability: {
    id: string;
    snapshot_sha256: string;
  };
  previous_published_version: AdminGachaPublishedVersionState | null;
  current_published_version: AdminGachaPublishedVersionState;
  draw_state: AdminGachaDrawStateRepresentation;
  request_id: string;
}

export interface AdminGachaPublishSchedulePreflight
  extends AdminGachaPublishPreflight {
  scheduled_for: string;
  server_timezone: "UTC";
  display_timezone: "Asia/Tokyo";
}

export interface AdminGachaPublishSchedule {
  id: string;
  status: "scheduled" | "processing" | "completed" | "cancelled" | "failed";
  scheduled_for: string;
  next_attempt_at: string;
  server_timezone: "UTC";
  display_timezone: "Asia/Tokyo";
  gacha_version_id: string;
  selected_probability: {
    id: string;
    snapshot_sha256: string;
  };
  attempts: number;
  failure_code: string | null;
  revision: number;
  gacha_revision: number;
  gacha_version_revision: number;
  started_at: string | null;
  completed_at: string | null;
  cancelled_at: string | null;
  failed_at: string | null;
  request_id: string;
}

export interface AdminCatalogProbabilityPrizeReference {
  id: string;
  code: string;
  name: string;
  rank: AdminCatalogRankReference;
}

export interface AdminCatalogProbabilityTarget {
  result_type: "prize" | "point_back";
  prize: AdminCatalogProbabilityPrizeReference | null;
  point_amount: number | null;
  probability_ppm: number;
}

export interface AdminCatalogProbabilityEntry
  extends AdminCatalogProbabilityTarget {
  sort_order: number;
}

export interface AdminCatalogProbabilityStage {
  id: string;
  code: string;
  name: string;
  condition_type: "sold_count";
  min_draw_number: number;
  max_draw_number: number | null;
  sort_order: number;
  entries: AdminCatalogProbabilityEntry[];
  minimum_guarantee: AdminCatalogProbabilityTarget | null;
}

export interface AdminCatalogProbabilityStageValidation {
  stage_id: string | null;
  code: string;
  current_total_ppm: number;
  required_total_ppm: 1000000;
  remaining_ppm: number;
  excess_ppm: number;
  errors: string[];
}

export interface AdminCatalogProbabilityValidation {
  is_valid: boolean;
  current_total_ppm: number;
  required_total_ppm: number;
  remaining_ppm: number;
  excess_ppm: number;
  errors: string[];
  stages: AdminCatalogProbabilityStageValidation[];
}

export interface AdminCatalogProbabilityVersion {
  id: string;
  gacha_version_id: string;
  version_number: number;
  status: "draft" | "published";
  snapshot_sha256: string;
  cloned_from_version: {
    id: string;
    version_number: number;
    status: "draft" | "published";
  } | null;
  stages: AdminCatalogProbabilityStage[];
  validation: AdminCatalogProbabilityValidation;
  is_archived: boolean;
  revision: number;
  archived_at: string | null;
  published_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface AdminCatalogProbabilityTargetInput {
  result_type: "prize" | "point_back";
  prize_id: string | null;
  point_amount: number | null;
  probability_ppm: number;
}

export interface AdminCatalogProbabilityStageInput {
  code: string;
  name: string;
  min_draw_number: number;
  max_draw_number: number | null;
  entries: AdminCatalogProbabilityTargetInput[];
  minimum_guarantee: AdminCatalogProbabilityTargetInput | null;
}

export interface AdminCatalogProbabilityEntriesReplace {
  expected_revision: number;
  stages: AdminCatalogProbabilityStageInput[];
}

export interface AdminCatalogArchiveRequest {
  expected_revision: number;
}

export interface AdminBannerCategory {
  id: string;
  name: string;
  created_at?: string;
}

export type AdminPageVisibility = "visible" | "hidden";

export interface AdminPageCategory {
  id: string;
  name: string;
  visibility: AdminPageVisibility;
  created_at: string;
}

export interface AdminPageCategoryCollection {
  items: AdminPageCategory[];
}

export interface AdminPageCategoryCreate {
  name: string;
  visibility: AdminPageVisibility;
}

export interface AdminPageCategoryMutationResult extends AdminPageCategory {
  idempotent_replay: boolean;
}

export interface AdminManagedPageInput {
  category_id: string;
  title: string;
  body_html: string;
  slug: string;
  visibility: AdminPageVisibility;
  show_in_footer?: boolean;
  footer_sort_order?: number;
}

export interface AdminManagedPagePreviewInput {
  title: string;
  body_html: string;
}

export interface AdminManagedPagePreview {
  title: string;
  body_html: string;
}

export interface AdminManagedPage {
  id: string;
  slug: string;
  title: string;
  body_html: string;
  visibility: AdminPageVisibility;
  show_in_footer: boolean;
  footer_sort_order: number;
  category: AdminPageCategory | null;
  version_id: string;
  version_number: number;
  created_at: string;
  updated_at: string;
}

export interface AdminManagedPageMutationResult extends AdminManagedPage {
  idempotent_replay: boolean;
}

export interface AdminManagedPageCollection {
  items: AdminManagedPage[];
  next_cursor: string | null;
}

export type MailTemplateKey =
  | "email_verification"
  | "registration_completed"
  | "coin_purchase_completed"
  | "shipping_requested"
  | "shipping_completed"
  | "user_closed"
  | "account_closure_code"
  | "account_closure_payment"
  | "contact_received"
  | "contact_reply"
  | "password_reset"
  | "email_change_verification"
  | "email_change_completed"
  | "password_changed"
  | "phone_changed"
  | "agency_account_created"
  | "agency_password_changed"
  | "agency_login_information_reissued"
  | "agency_email_changed";

export interface AdminMailTemplateVariable {
  key: string;
  label: string;
  token: string;
}

export interface AdminMailTemplate {
  key: MailTemplateKey;
  label: string;
  subject: string;
  body_html: string;
  revision: number;
  variables: AdminMailTemplateVariable[];
  updated_at: string;
}

export interface AdminMailTemplateCollection {
  items: AdminMailTemplate[];
}

export interface AdminMailTemplateUpdate {
  subject: string;
  body_html: string;
  expected_revision: number;
}

export interface AdminMailTemplateMutationResult extends AdminMailTemplate {
  idempotent_replay: boolean;
}

export interface AdminMailTemplatePreviewInput {
  body_html: string;
}

export interface AdminMailTemplatePreview {
  body_html: string;
}

export interface AdminBannerCategoryCollection {
  items: AdminBannerCategory[];
}

export interface AdminBannerCategoryCreate {
  name: string;
}

export interface AdminBannerCategoryMutationResult extends AdminBannerCategory {
  idempotent_replay: boolean;
}

export interface AdminBannerImportInput {
  file_name: string;
  content_base64: string;
  default_category_id: string;
  refresh_existing_images?: boolean;
}
export interface AdminBannerImportRow {
  model_number?: string | null;
  row: number;
  external_id: string;
  title: string;
  category: string;
  status: "pending" | "processing" | "asset_registered" | "completed" | "failed";
  result: "created" | "updated" | "unchanged" | "failed" | null;
  error_code: string | null;
}
export interface AdminBannerImportJob {
  id: string;
  status: "queued" | "processing" | "completed" | "failed";
  total: number;
  processed: number;
  created: number;
  updated: number;
  unchanged: number;
  failed: number;
  created_at: string;
  completed_at: string | null;
  rows: AdminBannerImportRow[];
}
export interface AdminBannerImportCollection {
  enabled: boolean;
  items: AdminBannerImportJob[];
}
export interface AdminBannerImportValidation {
  code: "CSV_VALIDATION_FAILED";
  errors: { row: number | null; column: string | null; code: string; message: string }[];
  error_count: number;
}
export interface AdminBannerAssetUpload {
  file_name: string;
  mime_type: "image/gif" | "image/jpeg" | "image/png" | "image/webp";
  content_base64: string;
}

export interface AdminBannerAssetMutationResult {
  id: string;
  public_url: string;
  mime_type: string;
  byte_size: number;
  idempotent_replay: boolean;
}

export interface AdminManagedBannerInput {
  exchange_only?: boolean;
  external_id?: string | null;
  category_id: string;
  title: string;
  asset_id?: string | null;
  show_on_top: boolean;
  link_url?: string | null;
}

export interface AdminManagedBannerCreate extends AdminManagedBannerInput {
  asset_id: string;
}

export type AdminManagedBannerUpdate = AdminManagedBannerInput;

export interface AdminManagedBanner {
  exchange_only?: boolean;
  external_id?: string | null;
  id: string;
  title: string;
  status: "draft" | "published";
  show_on_top: boolean;
  link_url: string | null;
  category: AdminBannerCategory;
  asset: { id: string; public_url: string };
  version_id: string;
  version_number: number;
  created_at: string;
  updated_at: string;
}

export interface AdminManagedBannerMutationResult extends AdminManagedBanner {
  idempotent_replay: boolean;
}

export interface AdminManagedBannerCollection {
  items: AdminManagedBanner[];
  next_cursor: string | null;
}

export interface AdminManagedBannerDeleteResult {
  id: string;
  deleted: true;
  asset_retained: true;
  idempotent_replay: boolean;
}

export interface AdminContentVersionInput {
  title: string;
  summary?: string | null;
  body_html: string;
  sort_order?: number;
  is_important?: boolean;
  asset_id?: string | null;
  publish_start_at: string;
  publish_end_at?: string | null;
}

export interface AdminContentNoticeCreate extends AdminContentVersionInput {
  slug: string;
}

export interface AdminContentVersion {
  id: string;
  version_number: number;
  status: "draft" | "published";
  title: string;
  summary: string | null;
  body_html: string | null;
  link_url: string | null;
  sort_order: number;
  is_important: boolean;
  publish_start_at: string;
  publish_end_at: string | null;
  checksum_sha256: string;
  asset_id: string | null;
  published_at: string | null;
  idempotent_replay?: boolean;
}

export interface AdminContentSummary {
  id: string;
  identifier: string;
  status: "draft" | "published" | "archived";
  is_legal: boolean;
  published_version_id: string | null;
  latest_version?: AdminContentVersion | null;
  created_at: string;
  updated_at: string;
}

export interface AdminContentCollection {
  items: AdminContentSummary[];
  next_cursor: string | null;
}

export interface AdminContentDetail {
  id: string;
  identifier: string;
  status: "draft" | "published" | "archived";
  is_legal: boolean;
  versions: AdminContentVersion[];
  idempotent_replay?: boolean;
}

export interface AdminContentPreview {
  title: string;
  summary: string | null;
  body_html: string;
  is_important: boolean;
  asset_id: string | null;
  publish_start_at: string;
  publish_end_at: string | null;
}

export type AdminContactStatus = "new" | "in_progress" | "replied" | "closed";

export interface AdminContactSummary {
  id: string;
  receipt_code: string;
  status: AdminContactStatus;
  authenticated: boolean;
  received_at: string;
  name?: string;
  email?: string;
  phone?: string | null;
  body_excerpt?: string;
  updated_at?: string;
}

export interface AdminContactCollection {
  items: AdminContactSummary[];
  next_cursor: string | null;
}

export interface AdminContactStatusHistory {
  from_status: AdminContactStatus | null;
  to_status: AdminContactStatus;
  reason_code: string;
  occurred_at: string;
}

export interface AdminContactInternalNote {
  note: string;
  created_at: string;
}

export interface AdminContactUserMessage {
  id: string;
  message: string;
  created_at: string;
}

export interface AdminContactReplyRequest {
  id: string;
  message: string;
  created_at: string;
}

export interface AdminContactDetail extends AdminContactSummary {
  name: string;
  email: string;
  phone: string | null;
  subject: string;
  body: string;
  closed_at: string | null;
  updated_at: string;
  status_history: AdminContactStatusHistory[];
  internal_notes: AdminContactInternalNote[];
  reply_requests?: AdminContactReplyRequest[];
  user_messages?: AdminContactUserMessage[];
}

export interface AdminContactStatusUpdate {
  status: AdminContactStatus;
  reason_code: string;
}

export interface AdminContactStatusResult {
  id: string;
  status: AdminContactStatus;
  updated_at: string;
  idempotent_replay?: boolean;
}

export interface AdminContactReplyInput {
  message: string;
}

export interface AdminContactReplyResult {
  id: string;
  status: "queued";
  idempotent_replay?: boolean;
}

export interface AdminCatalogMutationResult<T> {
  data: T;
  idempotent_replay: boolean;
}

export interface AdminCatalogCollection<T> {
  items: T[];
  next_cursor: string | null;
}

export interface AdminCatalogDetail<T> {
  data: T;
}

export type AdminCatalogVisibility = "all" | "visible" | "hidden";
export type AdminCatalogDirection = "asc" | "desc";

${lineTypes}
${gameTypes}
export const GAME_ROUTES = ${JSON.stringify(gameRoutes, null, 2)} as const;
export interface GameOperations {
${gameSignatures.join("\n")}
}

export interface StatusResponse {
  status: string;
}

export interface ProblemDetails {
  type?: string;
  title?: string;
  status?: number;
  detail?: string;
  instance?: string;
  code?: string;
  retryable?: boolean;
  request_id?: string;
  retry_after?: number;
}
`;

if (check) {
  const current = await readFile(outputPath, "utf8").catch(() => "");
  if (current !== generated) {
    throw new Error("Generated Admin OpenAPI types are stale.");
  }
} else {
  await mkdir(dirname(outputPath), { recursive: true });
  await writeFile(outputPath, generated);
}
