// Generated from openapi/bundled/admin.openapi.json.
// Contract SHA-256: 50c8d4805a2f852ee7e308bb2c04920ef7e9593aaf327c0197282856cf9fdf22
// Do not edit manually.

export const ADMIN_API_BASE_PATH = "/admin/api/v2" as const;
export const ADMIN_PERMISSION_CODES = [
  "identity.admin.read",
  "identity.admin.manage",
  "identity.admin.session.revoke",
  "identity.line.read",
  "identity.line.manage",
  "line.chat.read",
  "line.chat.reply",
  "line.template.read",
  "line.template.manage",
  "line.bot.read",
  "line.bot.manage",
  "user.tag.read",
  "agency.read",
  "agency.manage",
  "user.tag.manage",
  "user.state.manage",
  "point.ledger.read",
  "point.adjustment.request",
  "point.adjustment.free.approve",
  "point.adjustment.paid.approve",
  "point.adjustment.manage",
  "referral.settings.read",
  "member_rank.settings.read",
  "member_rank.settings.manage",
  "member_rank.user.manage",
  "payment.adjustment.manage",
  "referral.settings.manage",
  "pre_registration.settings.read",
  "pre_registration.settings.manage",
  "payment.plan.read",
  "payment.plan.manage",
  "catalog.read",
  "catalog.manage",
  "catalog.publish",
  "shipping.request.manage",
  "shipping.settings.read",
  "shipping.settings.manage",
  "qa.draw.manage",
  "reporting.financial.read",
  "reporting.financial.export",
  "content.read",
  "content.manage",
  "content.publish",
  "contact.read",
  "contact.manage"
] as const;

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

export type PaymentProgressEvent = { type: string; source: "client" | "server"; detail: { result?: string; amount?: number; method?: string; provider?: string; charge_id?: string; stripe_charge_id?: string; session_id?: string; payment_intent_id?: string; event_id?: string; dispute_id?: string; dispute_status?: string; dispute_reason?: string; refund_ids?: Array<string>; trigger?: "user" | "leave"; match?: "ok" | "amount_mismatch" | "member_mismatch" | "source_mismatch" | "mode_mismatch" | "expired" | "duplicate_charge"; operation?: "lookup" | "capture" | "cancel" | "refund"; http_status?: number; error_code?: number; reason?: "provider_event" | "provider_api" | "system" | "user" | "timeout" | "reconciliation_failed" | "capture_grant_failed" | "provider_reversed"; }; recorded_at: string; };
export type PaymentProviderSales = { method: string | null; provider: string; method_label: string; provider_label: string; count: number; gross_amount: number; refund_amount: number; chargeback_amount: number; net_amount: number; };
export type AdminStripeCheckout = { session_id: string | null; payment_intent_id: string | null; livemode: boolean | null; actual_method_type: string | null; wallet_type: string | null; attempts: Array<{ attempt_no: number; request_link_display?: "auto" | "never" | null; state: string; error_code: string | null; session_id: string | null; }>; };
export type AdminPaymentPurchaseBonusImpact = { required_amount: number; reversed_amount: number; shortfall_amount: number; };
export type AdminPaymentRankRecovery = { rank: AdminMemberRankCode; requested_amount: number; recovered_amount: number; shortfall_amount: number; };
export type AdminPaymentRankAdjustment = { month: string; effect: "none" | "current_month" | "past_month"; requested_points: number; applied_points: number; before_rank: string | null; after_rank: string | null; recoveries: Array<AdminPaymentRankRecovery>; };
export type AdminPaymentRankChoice = { current_rank: AdminMemberRankCode; rank_points_after: number; reach_line: number; preview_token: string; };
export type AdminPaymentChargebackInput = { reason: string; provider_case_id?: string | null; rank_after?: AdminMemberRankCode; rank_preview_token?: string; };
export type AdminPaymentAdjustmentInput = { reason: string; provider_case_id?: string | null; };
export type AdminPaymentRefundCompleteInput = { reason: string; provider_refund_confirmed: true; provider_adjustment_id?: string | null; rank_after?: AdminMemberRankCode; rank_preview_token?: string; };
export type AdminPaymentAdjustmentStatus = "requested" | "points_reserved" | "submitted" | "processing" | "succeeded" | "failed" | "canceled" | "manual_review";
export type AdminPaymentPointImpact = { required_paid_amount: number; required_free_amount: number; reversed_paid_from_paid: number; reversed_free_from_free: number; reversed_paid_shortage_from_free: number; shortfall_paid_amount: number; shortfall_free_amount: number; purchase_bonus?: AdminPaymentPurchaseBonusImpact; rank_adjustment?: AdminPaymentRankAdjustment; };
export type AdminPaymentAdjustmentHistory = { from_status: string | null; to_status: string; source: string; admin_id: string | null; reason_code: string | null; occurred_at: string | null; };
export type AdminPaymentAdjustment = { id: string; type: "refund" | "chargeback" | "chargeback_reversal"; status: AdminPaymentAdjustmentStatus; parent_id: string | null; amount: number; reason: string | null; requested_by_admin_id: string | null; provider_adjustment_id: string | null; provider_case_id: string | null; source: "admin" | "provider" | "system"; requested_at: string | null; succeeded_at: string | null; canceled_at: string | null; impact: AdminPaymentPointImpact | null; history: Array<AdminPaymentAdjustmentHistory>; };
export type AdminPaymentLot = { operation_id: string; point_type: "paid" | "free"; source: string; granted_amount: number; remaining_amount: number; reserved_amount: number; expire_at: string | null; member_rank_purchase_bonus: boolean; };
export type AdminPaymentAdjustmentSummary = { refund_pending: boolean; refunded: boolean; chargeback: boolean; review_required: boolean; };
export type AdminPaymentDetail = { payment: AdminPayment; lots: Array<AdminPaymentLot>; adjustments: Array<AdminPaymentAdjustment>; refund_eligibility: { allowed: boolean; code: string | null; reason: string | null; }; rank_adjustment_pending: boolean; progress?: Array<PaymentProgressEvent>; rank_change?: AdminPaymentRankChoice | null; stripe_checkout?: AdminStripeCheckout; };
export type AdminPaymentDetailResponse = { data: AdminPaymentDetail; request_id: string; };
export type AdminPaymentAdjustmentResponse = { data: AdminPaymentAdjustment; rank_adjustment_pending: boolean; idempotent_replay: boolean; request_id: string; };
export type AdminPaymentChargebackPreview = { impact: AdminPaymentPointImpact; rank_adjustment_pending: boolean; rank_change?: AdminPaymentRankChoice | null; };
export type AdminPaymentChargebackPreviewResponse = { data: AdminPaymentChargebackPreview; request_id: string; };

export type AdminB2ShippingExport = { filename: string; csv_base64: string; warning_count: number; warnings: Array<AdminB2ShippingWarning>; };
export type AdminB2ShippingWarning = { shipping_id: string; codes: Array<"ADDRESS_TOO_LONG" | "BUILDING_TOO_LONG" | "NAME_TOO_LONG" | "PHONE_INVALID" | "UNSUPPORTED_CHARACTER" | "POSTAL_INVALID">; };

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

export type AdminMemberRankDiscrepancies = { request_id: string; next_cursor: string | null; items: ({ user_id: string; rank: AdminMemberRankCode; rank_points: number; reach_line: number; shortfall: number; })[]; };

export type AdminMemberRankCompensationHistory = { request_id: string; next_cursor: string | null; items: ({ id: string; month: string; setting_revision: number; delta: number; remaining: number; occurred_at: string; })[]; };

export type AdminMemberRankTransferHistory = { request_id: string; next_cursor: string | null; items: ({ id: string; actor_id: string | null; reason: string; before: AdminMemberRankTransfer; after: AdminMemberRankTransfer; occurred_at: string; })[]; };

export type AdminMemberRankTransfer = { status: "none" | "transferred"; equivalent_level: number | null; points: number; revision: number; };

export type AdminMemberRankTransferWrite = { status: "none" | "transferred"; equivalent_level: number | null; points: number; expected_revision: number; reason: string; };

export type AdminMemberRankTransferResponse = { data: AdminMemberRankTransfer; request_id: string; idempotent_replay: boolean; };

export type AdminMemberRankCode = "beginner" | "bronze" | "silver" | "gold" | "platinum" | "diamond" | "vip";

export type AdminMemberRankManualKind = "transfer" | "support" | "payment_incident" | "other";

export type AdminMemberRankDetail = { point_basis: "cumulative"; transfer: AdminMemberRankTransfer; components: { entries: number; transfer: number; compensation: number; }; enabled: boolean; rank: AdminMemberRankCode; month: string; rank_points: number; revision: number; default_skip_count: number; skip_count: number; guaranteed_until: string | null; transferred_at: string | null; frozen_at: string | null; last_transfer: AdminMemberRankHistoryItem | null; next_rank: AdminMemberRankLine | null; maintain: AdminMemberRankLine | null; achievements: (AdminMemberRankAchievement)[]; };

export type AdminMemberRankLine = { rank: AdminMemberRankCode; month: string; line: number; remaining: number; };

export type AdminMemberRankAchievement = { id: string; rank: AdminMemberRankCode; generation: number; setting_revision: number; month: string; bonus_amount: number; point_type: "free"; basis: "rank_points" | "manual_rank" | "manual_rank_points" | "monthly" | "transfer"; origin_id: string; occurred_at: string; consumed: boolean; recovered_amount: number | null; shortfall_amount: number | null; };

export type AdminMemberRankHistoryItem = { id: string; user_id: string; actor_id: string | null; reason: "promotion" | "demotion" | "manual" | "promotion_reversal" | "payment" | "manual_rank_points" | "payment_adjustment"; reason_text: string | null; kind: "transfer" | "support" | "payment_incident" | "other" | null; from_rank: string | null; to_rank: string | null; month: string; rank_points: number | null; requested_delta: number | null; applied_delta: number | null; grant_bonus: boolean | null; bonus_amount: number | null; skip_count: number | null; setting_revision: number | null; origin_id: string | null; payment_id?: string | null; adjustment_id?: string | null; occurred_at: string; };

export type AdminMemberRankHistoryCollection = { items: (AdminMemberRankHistoryItem)[]; next_cursor: string | null; request_id: string; };

export type AdminMemberRankEffect = { rank: AdminMemberRankCode; amount: number; recovered_amount: number; shortfall_amount: number; point_type: "free"; expires_in_days: 180; };

export type AdminMemberRankPreview = { month: string; expected_revision: number; setting_revision: number; before_rank: AdminMemberRankCode; after_rank: AdminMemberRankCode; before_points: number; after_points: number; before_skip: number; after_skip: number; grants: (AdminMemberRankEffect)[]; excluded_ranks: (AdminMemberRankCode)[]; recoveries: (AdminMemberRankEffect)[]; total_bonus: number; last_transfer: AdminMemberRankHistoryItem | null; preview_token: string; };

export type AdminMemberRankPreviewResponse = { data: AdminMemberRankPreview; request_id: string; };

export type AdminMemberRankWrite = { rank: AdminMemberRankCode; kind: AdminMemberRankManualKind; reason: string; skip_count: number; grant_bonus: boolean; expected_revision: number; preview_token: string; confirmed_transfer_id?: string | null; };

export type AdminMemberRankPointWrite = { delta: number; reason: string; expected_revision: number; preview_token: string; };

export type AdminMemberRankMutation = { data: AdminMemberRankPreview; idempotent_replay: boolean; request_id: string; };

export type AdminMemberRankSummaryResponse = { request_id: string; data: { enabled: boolean; month: string; active_total: number; ranks: ({ rank: AdminMemberRankCode; count: number; })[]; promotion_bonus: AdminMemberRankBonusTotal; purchase_bonus: AdminMemberRankBonusTotal; progress: { provisional: boolean; remaining: number; last_completed_month: string | null; status: "pending" | "processing" | "completed" | "failed" | null; lease_expired: boolean; }; payment_adjustment_reviews?: (AdminMemberRankPaymentAdjustmentReview)[]; reviews: ({ id: string; user_id: string; achievement_id: string; rank: AdminMemberRankCode; recovered_amount: number; shortfall_amount: number; occurred_at: string; })[]; }; };

export type AdminMemberRankPaymentAdjustmentReview = { id: string; user_id: string; payment_id: string; adjustment_id: string; type: "refund" | "chargeback"; month: string; past_month: boolean; requested_points: number; applied_points: number; purchase_bonus_shortfall: number; occurred_at: string; };

export type AdminMemberRankBonusTotal = { count: number; amount: number; point_type: "free"; };

export type AdminMemberRankPrelaunchActivationRequest = { authorization_id: string; expected_revision: number; };

export type AdminMemberRankPrelaunchActivationResponse = { request_id: string; idempotent_replay: boolean; data: { authorization_id: string; enabled: true; activated_at: string; revision: number; excluded_origin_count: number; }; };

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

export type LineChatConversation = { "id": string; "bot_id": string; "member_id": string | null; "name": string; "rank_level": number | null; "points": number | null; "status": "open" | "closed"; "revision": number; "unread_count": number; "last_message_at": string; "summary": string; };
export type LineChatList = { "data": Array<LineChatConversation>; "next_page": number | null; };
export type LineChatMessage = { "id": string; "sequence": number; "direction": "inbound" | "outbound"; "type": string; "unsent": boolean; "body": null | { "text"?: string; "title"?: string; "address"?: string; "packageId"?: string; "stickerId"?: string; } | Array<LineDeliveryMessage>; "media_state": string; "has_attachment": boolean; "received_at": string; "batch_status": string | null; };
export type LineChatDetail = { "conversation": LineChatConversation; "messages": Array<LineChatMessage>; "next_before": number | null; };
export type LineChatReplyInput = { "request_key": string; "messages": Array<LineDeliveryMessage>; };
export type LineChatReadInput = { "through": number; };
export type LineChatStatusInput = { "status": "open" | "closed"; "expected_revision": number; };
export type LineChatResult = { "id": string; };
export type LineChatCategory = { "id": string; "name": string; "sort_order": number; "revision": number; };
export type LineChatTemplate = { "id": string; "name": string; "category_id": string | null; "revision": number; "messages": Array<LineDeliveryMessage>; };
export type LineChatTemplateList = { "bot_id": string; "data": Array<LineChatTemplate>; "next_page": number | null; "categories": Array<LineChatCategory>; "bots": Array<{ "id": string; "name": string; "is_active": boolean; }>; };
export type LineChatTemplateInput = { "bot_id": string; "expected_revision": number; "name": string; "category_id": string | null; "messages": Array<LineDeliveryMessage>; };
export type LineChatCategoryInput = { "bot_id": string; "expected_revision": number; "name": string; "sort_order": number; };
export type LineChatDeleteInput = { "bot_id": string; "expected_revision": number; };
export type LineChatTemplateResult = { "id": string; "revision": number; };
export type LineChatMediaList = { "data": Array<LineMediaAsset>; "next_page": number | null; "bot_id"?: string; "authentication_revision"?: number; };
export type LineDeliverySummary = { "title": string; "category": "transactional" | "promotional"; "recipient_group": "linked_members" | "unlinked_friends" | "all_friends"; "id": string; "revision": number; "status": string; "scheduled_at": string | null; "created_by": string | null; "created_at": string; "recipient_count": number; "planned_count": number; "bot_id": string | null; "authentication_revision": number | null; "batch_counts": LineDeliveryCounts; "recipient_counts": LineDeliveryCounts; };
export type LineDeliverySegment = { "purchase_min"?: number; "purchase_max"?: number; "points_min"?: number; "points_max"?: number; "purchase_within_days"?: number; "purchase_absent_days"?: number; "registered_from"?: string; "registered_to"?: string; "followed_from"?: string; "followed_to"?: string; "rank_levels"?: Array<number>; };
export type LineDeliveryPacing = { "push_every": number; "push_wait_seconds": number; "multicast_wait_seconds": number; };
export type LineDeliveryMessage = { "type": "text"; "text": string; } | { "type": "image" | "video"; "originalContentUrl": string; "previewImageUrl": string; } | { "type": "imagemap"; "baseUrl": string; "altText": string; "height": number; "layout": "full"; "links": Array<string>; } | { "type": "image_carousel"; "altText": string; "columns": Array<{ "imageUrl": string; "uri": string; "label"?: string; }>; };
export type LineDeliveryInput = { "title": string; "category": "transactional" | "promotional"; "recipient_group": "linked_members" | "unlinked_friends" | "all_friends"; "segment": LineDeliverySegment; "messages": Array<LineDeliveryMessage>; "pacing": LineDeliveryPacing; "expected_revision": number; "mode": "draft" | "now" | "scheduled"; "scheduled_at": string | null; "request_key": string; };
export type LineDeliveryPreviewInput = { "category": "transactional" | "promotional"; "recipient_group": "linked_members" | "unlinked_friends" | "all_friends"; "segment": LineDeliverySegment; "messages": Array<LineDeliveryMessage>; "pacing": LineDeliveryPacing; };
export type LineDeliveryPreview = { "recipient_count": number; "remaining": number; "sufficient": boolean; "method": "push" | "multicast"; "duration_seconds": number; };
export type LineDeliveryCounts = { "accepted": number; "failed": number; "unknown": number; "skipped": number; "pending": number; "sending": number; "retrying": number; };
export type LineDeliveryRow = { "title": string; "category": "transactional" | "promotional"; "recipient_group": "linked_members" | "unlinked_friends" | "all_friends"; "segment": LineDeliverySegment; "messages": Array<LineDeliveryMessage>; "pacing": LineDeliveryPacing; "id": string; "revision": number; "status": string; "scheduled_at": string | null; "created_by": string | null; "created_at": string; "recipient_count": number; "planned_count": number; "bot_id": string | null; "authentication_revision": number | null; "batch_counts": LineDeliveryCounts; "recipient_counts": LineDeliveryCounts; };
export type LineDeliveryBatch = { "id": string; "status": string; "method": string; "attempts": number; "recipient_count": number; "reason_code": string | null; "not_before": string; };
export type LineDeliveryDetail = { "data": LineDeliveryRow; "batches": Array<LineDeliveryBatch>; "next_batch_cursor": number | null; "estimated_dispatch_end": string | null; };
export type LineDeliveryList = { "data": Array<LineDeliverySummary>; "next_cursor": number | null; };
export type LineDeliveryRevision = { "expected_revision": number; "request_key": string; };
export type LineDeliveryResend = { "request_key": string; "confirmation": "すでに届いている可能性があります"; };
export type LineDeliveryResult = { "id": string; };
export type LineDeliveryDefaults = { "revision": number; "pacing": LineDeliveryPacing; };
export type LineDeliveryDefaultsInput = { "expected_revision": number; "pacing": LineDeliveryPacing; };
export type LineQuotaPeriod = { "baseline_origin"?: "human" | "system" | "system_initial" | null; "month": string; "configured": boolean; "opening_used": number; "approved_limit": number; "effective_limit": number; "reserved": number; "unknown": number; "accepted": number; "remaining": number; "evidence_id": string | null; "baseline_cut_at": string | null; "verified_at": string | null; };
export type LineQuotaState = { "automation_state"?: "initialization_pending" | "initialized" | "managed" | "limit_reached" | "provider_error" | "halted"; "last_checked_at"?: string | null; "bot_id": string; "authentication_revision": number; "halted": boolean; "halt_reason": string | null; "periods": Array<LineQuotaPeriod>; };
export type LineQuotaBaseline = { "bot_id": string; "authentication_revision": number; "month": string; "opening_used": number; "approved_limit": number; "evidence_id": string; "verified_at": string; "confirmation": "課金対象送信の一元管理・正確な基準値・未確定の外部送信なしを確認しました"; };
export type LineQuotaHalt = { "bot_id": string; "authentication_revision": number; "evidence_id": string; };
export type LineMediaFile = { "mime": "image/jpeg" | "image/png" | "video/mp4"; "bytes": number; "sha256": string; };
export type LineMediaIntentInput = { "kind": "image" | "video" | "imagemap" | "carousel"; "original": LineMediaFile; "preview"?: LineMediaFile; };
export type LineMediaUpload = { "slot": "original" | "preview"; "url": string; "headers": Record<string, unknown>; };
export type LineMediaIntent = { "id": string; "expires_at": string; "uploads": Array<LineMediaUpload>; };
export type LineMediaAsset = { "id": string; "kind": string; "original_url": string; "preview_url": string; "width": number; "height": number; };
export type LineAutomatedMessage = { "type": "text"; "text": string; };
export type LineAutomatedSetting = { "event": "shipping" | "payment" | "first_purchase" | "rank_promotion"; "revision": number; "enabled": boolean; "category": "transactional" | "promotional"; "messages": Array<LineAutomatedMessage>; "effective_at": string | null; };
export type LineAutomatedInput = { "enabled": boolean; "category": "transactional" | "promotional"; "expected_revision": number; "messages": Array<LineAutomatedMessage>; };
export type LineAutomatedCollection = { "data": Array<LineAutomatedSetting>; };
export type LineLoginSetting = { "channel_id": string | null; "secret_configured": boolean; "source": "database" | "environment" | "unconfigured"; "revision": number; };
export type LineLoginSettingInput = { "channel_id": string; "channel_secret": string; "expected_revision": number; };
export type LineBot = { "id": string; "name": string; "channel_id": string | null; "secret_configured": boolean; "basic_id": string | null; "display_name": string | null; "is_active": boolean; "legacy": boolean; "connection_status": "unconfigured" | "pending" | "succeeded" | "failed"; "connected_at": string | null; "quota_snapshot": Record<string, unknown> | null; "quota_fetched_at": string | null; "followers_snapshot": Record<string, unknown> | null; "followers_fetched_at": string | null; "revision": number; "webhook_path": string; "webhook_url": string | null; };
export type LineBotCollection = { "items": Array<LineBot>; };
export type LineBotInput = { "name": string; "channel_id": string; "channel_secret": string; };
export type LineBotUpdate = { "name": string; "channel_id": string; "channel_secret"?: string; "expected_revision": number; };
export type LineBotRevision = { "expected_revision": number; };
export type GameRetireInput = { "expected_revision": number; "transition": "pending" | "deleted"; "files_removed": boolean; };
export type GameRecoveryInput = { "expected_revision": number; "recovery_id": string | null; };
export type GameMeasures = { "sale_storage": Array<"a" | "b" | "c">; "sale_rounds": Array<"a" | "b" | "c">; "open_frames": Array<"a" | "b" | "c">; "sale_interface": Array<"a" | "b" | "c">; "recovery_storage": Array<"a" | "b" | "c">; "recovery_rounds": Array<"a" | "b" | "c">; "recovery_interface": Array<"a" | "b" | "c">; };
export type GameConfirmInput = { "expected_revision": number; "sale_id": string; "recovery_id": string | null; "source_ids": Array<string>; "measures": GameMeasures; "confirmed": boolean; };
export type GameConfirmation = { "parent_id": string; "sale_id": string; "recovery_id": string | null; "source_ids": Array<string>; "measures": GameMeasures; "formats": Array<string>; "actor": string; "confirmed_at": string; };
export type GameUsage = { "build_id": string; "status": "enabled" | "stopped" | "pending" | "deleted"; "stopped_at": string | null; "elapsed": boolean; "current": Array<string>; "scheduled": Array<string>; "last": Array<string>; "recovery": Array<string>; "expires_at": string | null; "can_queue": boolean; };
export type GameLifecycle = { "builds": Array<GameUsage>; "parents": Array<{ "parent_id": string; "source_ids": Array<string>; "recovery_id": string | null; "sale_id": string | null; }>; "confirmations": Array<GameConfirmation>; };
export type GameProbeInput = { "expected_revision": number; "user_id": string; "mode": "fixed" | "fail_debit" | "delay" | "short_storage" | "hold_exchange" | "fail_exchange" | "sms_off" | "sms_on" | "shipping_minimum" | "expire" | "purge" | "clear"; "tier_id"?: string; "prize_id"?: string; "round_id"?: string; "seed"?: number; };
export type GameProductInput = { "key": string; "name": string; };
export type GameBuildInput = { "game_id": string; "version": string; "interface_versions": Array<number>; "memo": string | null; };
export type GameBuild = { "game_id": string; "version": string; "interface_versions": Array<number>; "memo": string | null; "id": string; "path": string; "enabled": boolean; "revision": number; "created_at": string; "registered_by": string; };
export type GameEnable = { "expected_revision": number; "enabled": boolean; };
export type GameCreate = { "how_to_play"?: string | null; "important_notes"?: string | null; "sort_order"?: number; "title": string; "description": string | null; "notices": string | null; "presentation_asset_id": string; "category_id": string | null; "tag_ids": Array<string>; "daily_limit": number; "publish_start_at": string; "publish_end_at": string | null; "build_id": string | null; "rank_ids": Array<string>; };
export type GameEdit = { "how_to_play"?: string | null; "important_notes"?: string | null; "sort_order"?: number; "expected_revision": number; "title": string; "description": string | null; "notices": string | null; "presentation_asset_id": string; "category_id": string | null; "tag_ids": Array<string>; "daily_limit": number; "publish_start_at": string; "publish_end_at": string | null; "build_id": string | null; "rank_ids": Array<string>; };
export type GameRevision = { "expected_revision": number; };
export type GameSummary = { "stock_warnings"?: Array<GameReference>; "id": string; "title": string; "state": "draft" | "scheduled" | "live" | "paused" | "ended"; "revision": number; "current_id": string | null; "next_id": string | null; "scheduled_at": string | null; "processing": boolean; };
export type GameTier = { "show_lineup"?: boolean; "conditions"?: GameTierConditions; "hidden_ids"?: Array<string>; "actual_return"?: GameActualReturn; "id": string; "price_points": number; "sort_order": number; "available": boolean; "version_id": string | null; "probability_id": string | null; "detail_id": string | null; "count": number; "return_percent": string | null; "ranks": Array<number>; };
export type GameActualReturn = { "startAt": string; "endExclusive": string; "count": string; "consumedCoin": string; "exchangePoints": string; "percent": string | null; "displayPercent": string | null; "unit": "%"; };
export type GameTierConditions = { "audience_code": "all_users" | "first_time_users" | "line_users"; "first_time_eligible_days": number; "member_rank_mode": "none" | "at_least" | "only" | "at_most"; "member_rank_level": number | null; "purchase_count_mode": "none" | "eq" | "gte" | "lt"; "purchase_count_value": number | null; "purchase_amount_mode": "none" | "eq" | "gte" | "lt"; "purchase_amount_value": number | null; };
export type GameReference = { "external_id": string; "status": "never" | "active" | "cleared"; "remaining": number | null; "overdraw": number; "candidate": boolean; "csv_value": number | null; "pending_action": string | null; "pending_value": number | null; };
export type GameReferencePlan = { "external_id": string; "action": "reset" | "clear" | "restart"; "value": number | null; };
export type GameReferenceInput = { "expected_revision": number; "external_id": string; "action": "set" | "add" | "clear" | "restart"; "value": number | null; "expected_remaining": number | null; };
export type GameTierInput = { "show_lineup"?: boolean; "conditions"?: GameTierConditions; "expected_revision": number; "price_points": number; "sort_order": number; "available": boolean; };
export type GameTierEdit = { "show_lineup"?: boolean; "conditions"?: GameTierConditions; "hidden_ids"?: Array<string>; "expected_revision": number; "sort_order": number; "available": boolean; };
export type GameAction = { "references"?: Array<GameReferencePlan>; "expected_revision": number; "action": "reset" | "publish" | "schedule" | "switch" | "cancel" | "pause" | "resume" | "end"; "scheduled_at"?: string; "build_id"?: string; };
export type GameResult = { "data": { "id": string; "revision": number; "warnings": Array<string>; }; "idempotent_replay": boolean; };
export type GameCsv = { "file_name": string; "content_base64": string; "expected_revision": number; };
export type GameCsvApply = { "file_name": string; "content_base64": string; "expected_revision": number; "plan_checksum": string; };
export type GamePlan = { "plan_checksum": string; "rows": Array<{ "reference_stock"?: number | null; "row": number; "external_id": string; "name": string; "grade_label": string | null; "exchange_points": number; "cost_price": number; "rank": number; "percentage": string; }>; "totals": Array<{ "rank": number; "count": number; "percentage": string; }>; "percentage": string; "return_percent": string; "return_exact": string; "warnings": Array<string>; "errors": Array<string>; "error_csv_base64": string | null; };
export type GameList = { "parents": Array<GameSummary>; "games": Array<{ "id": string; "key": string; "name": string; }>; "builds": Array<GameBuild>; "events": Array<GameEvent>; };
export type GameEvent = { "action": string; "created_at": string; "actor": string | null; "detail": string; };
export type GameRelease = { "id": string; "build_id": string; "rank_ids": Array<string>; "tiers": Array<GameTier>; };
export type GameDetail = { "current_tiers"?: Array<GameTier>; "references"?: Array<GameReference>; "how_to_play"?: string | null; "important_notes"?: string | null; "sort_order"?: number; "id": string; "title": string; "state": "draft" | "scheduled" | "live" | "paused" | "ended"; "revision": number; "current_id": string | null; "next_id": string | null; "scheduled_at": string | null; "processing": boolean; "description": string | null; "notices": string | null; "presentation_asset_id": string; "category_id": string | null; "tag_ids": Array<string>; "daily_limit": number; "publish_start_at": string; "publish_end_at": string | null; "build_id": string | null; "rank_ids": Array<string>; "source_id": string | null; "tiers": Array<GameTier>; "issues": Array<string>; "releases": Array<GameRelease>; "events": Array<GameEvent>; };
export type GamePrizes = { "prizes": Array<{ "is_visible"?: boolean; "reference_stock"?: number | null; "id": string; "external_id": string; "registered_name": string; "display_name": string | null; "grade_label": string | null; "revision": number; "rank": number; "exchange_points": number; "cost_price": number; "percentage": string; }>; };
export type AdminPrizeDisplayPatch = { "grade_label"?: string | null; "display_name"?: string | null; "expected_revision": number; };
export type AdminPrizeDisplayResult = { "data": { "id": string; "grade_label": string | null; "display_name": string | null; "revision": number; }; "idempotent_replay": boolean; };
export type AdminPrizeDisplayCsv = { "file_name": string; "content_base64": string; };
export type AdminPrizeDisplayApply = { "file_name": string; "content_base64": string; "plan_checksum": string; };
export type AdminPrizeDisplayValues = { "grade_label": string | null; "display_name": string | null; };
export type AdminPrizeDisplayPlan = { "rows": Array<{ "id": string; "external_id": string; "registered_name": string; "revision": number; "before": AdminPrizeDisplayValues; "after": AdminPrizeDisplayValues; }>; "plan_checksum": string; };
export type AdminPrizeDisplayApplied = { "data": { "id": string; "changed_count": number; }; "idempotent_replay": boolean; };
export const GAME_ROUTES = {
  "gameLifecycle": {
    "method": "GET",
    "path": "/catalog/game-registry/lifecycle",
    "write": false
  },
  "gameRetire": {
    "method": "POST",
    "path": "/catalog/game-registry/builds/{build_id}/retire",
    "write": true
  },
  "gameReference": {
    "method": "POST",
    "path": "/catalog/game-gachas/{parent_id}/references",
    "write": true
  },
  "gameRecovery": {
    "method": "POST",
    "path": "/catalog/game-gachas/{parent_id}/recovery",
    "write": true
  },
  "gameConfirm": {
    "method": "POST",
    "path": "/catalog/game-gachas/{parent_id}/confirm",
    "write": true
  },
  "gameProbe": {
    "method": "POST",
    "path": "/catalog/game-gachas/{parent_id}/probe",
    "write": true
  },
  "gameList": {
    "method": "GET",
    "path": "/catalog/game-gachas",
    "write": false
  },
  "gameRegister": {
    "method": "POST",
    "path": "/catalog/game-registry/games",
    "write": true
  },
  "gameBuild": {
    "method": "POST",
    "path": "/catalog/game-registry/builds",
    "write": true
  },
  "gameEnable": {
    "method": "PUT",
    "path": "/catalog/game-registry/builds/{build_id}",
    "write": true
  },
  "gameCreate": {
    "method": "POST",
    "path": "/catalog/game-gachas",
    "write": true
  },
  "gameDetail": {
    "method": "GET",
    "path": "/catalog/game-gachas/{parent_id}",
    "write": false
  },
  "gameEdit": {
    "method": "PUT",
    "path": "/catalog/game-gachas/{parent_id}",
    "write": true
  },
  "gameAddTier": {
    "method": "POST",
    "path": "/catalog/game-gachas/{parent_id}/tiers",
    "write": true
  },
  "gameEditTier": {
    "method": "PUT",
    "path": "/catalog/game-gachas/{parent_id}/tiers/{tier_id}",
    "write": true
  },
  "gameRemoveTier": {
    "method": "POST",
    "path": "/catalog/game-gachas/{parent_id}/tiers/{tier_id}/remove",
    "write": true
  },
  "gamePreview": {
    "method": "POST",
    "path": "/catalog/game-gachas/{parent_id}/tiers/{tier_id}/preview",
    "write": false
  },
  "gameImport": {
    "method": "POST",
    "path": "/catalog/game-gachas/{parent_id}/tiers/{tier_id}/import",
    "write": true
  },
  "gamePreflight": {
    "method": "POST",
    "path": "/catalog/game-gachas/{parent_id}/preflight",
    "write": false
  },
  "gameAct": {
    "method": "POST",
    "path": "/catalog/game-gachas/{parent_id}/actions",
    "write": true
  },
  "gamePrizes": {
    "method": "GET",
    "path": "/catalog/game-gachas/{parent_id}/tiers/{tier_id}/versions/{gacha_version_id}/prizes",
    "write": false
  },
  "gameDisplay": {
    "method": "PATCH",
    "path": "/catalog/game-gachas/{parent_id}/tiers/{tier_id}/versions/{gacha_version_id}/prizes/{prize_id}/display",
    "write": true
  },
  "gameCorrectionPlan": {
    "method": "POST",
    "path": "/catalog/game-gachas/{parent_id}/tiers/{tier_id}/versions/{gacha_version_id}/display-corrections/preview",
    "write": false
  },
  "gameCorrect": {
    "method": "POST",
    "path": "/catalog/game-gachas/{parent_id}/tiers/{tier_id}/versions/{gacha_version_id}/display-corrections/apply",
    "write": true
  }
} as const;
export interface GameOperations {
  gameLifecycle: { ids: {  }; input: undefined; output: GameLifecycle };
  gameRetire: { ids: { build_id: string }; input: GameRetireInput; output: GameResult };
  gameReference: { ids: { parent_id: string }; input: GameReferenceInput; output: GameResult };
  gameRecovery: { ids: { parent_id: string }; input: GameRecoveryInput; output: GameResult };
  gameConfirm: { ids: { parent_id: string }; input: GameConfirmInput; output: GameResult };
  gameProbe: { ids: { parent_id: string }; input: GameProbeInput; output: GameResult };
  gameList: { ids: {  }; input: undefined; output: GameList };
  gameRegister: { ids: {  }; input: GameProductInput; output: GameResult };
  gameBuild: { ids: {  }; input: GameBuildInput; output: GameResult };
  gameEnable: { ids: { build_id: string }; input: GameEnable; output: GameResult };
  gameCreate: { ids: {  }; input: GameCreate; output: GameResult };
  gameDetail: { ids: { parent_id: string }; input: undefined; output: GameDetail };
  gameEdit: { ids: { parent_id: string }; input: GameEdit; output: GameResult };
  gameAddTier: { ids: { parent_id: string }; input: GameTierInput; output: GameResult };
  gameEditTier: { ids: { parent_id: string; tier_id: string }; input: GameTierEdit; output: GameResult };
  gameRemoveTier: { ids: { parent_id: string; tier_id: string }; input: GameRevision; output: GameResult };
  gamePreview: { ids: { parent_id: string; tier_id: string }; input: GameCsv; output: GamePlan };
  gameImport: { ids: { parent_id: string; tier_id: string }; input: GameCsvApply; output: GameResult };
  gamePreflight: { ids: { parent_id: string }; input: GameRevision; output: GameDetail };
  gameAct: { ids: { parent_id: string }; input: GameAction; output: GameResult };
  gamePrizes: { ids: { parent_id: string; tier_id: string; gacha_version_id: string }; input: undefined; output: GamePrizes };
  gameDisplay: { ids: { parent_id: string; tier_id: string; gacha_version_id: string; prize_id: string }; input: AdminPrizeDisplayPatch; output: AdminPrizeDisplayResult };
  gameCorrectionPlan: { ids: { parent_id: string; tier_id: string; gacha_version_id: string }; input: AdminPrizeDisplayCsv; output: AdminPrizeDisplayPlan };
  gameCorrect: { ids: { parent_id: string; tier_id: string; gacha_version_id: string }; input: AdminPrizeDisplayApply; output: AdminPrizeDisplayApplied };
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
