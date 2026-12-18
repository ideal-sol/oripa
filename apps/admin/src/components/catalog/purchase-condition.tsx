"use client";

import { useId, useState, type InvalidEvent, type RefObject } from "react";
import type { PurchaseField, PurchaseIssue, PurchaseReason } from "@/lib/admin-api/client";
import type { AdminGachaComposition } from "@/lib/admin-api/generated";
import { memberRankConditionLabel } from "./member-rank-condition";

export type PurchaseFields = Pick<AdminGachaComposition,
  "purchase_count_mode" | "purchase_count_value" | "purchase_amount_mode" | "purchase_amount_value"
  | "purchase_right_unit_amount" | "purchase_right_max_count">;
type Mode = NonNullable<PurchaseFields["purchase_count_mode"]>;

export function purchaseConditionLabel(value: PurchaseFields | null | undefined): string {
  // The summary only describes purchase fields, independently of gacha type and draw options.
  const invalid = new Set(validatePurchase(value ?? {}, true, [1]).map(({ field }) => field));
  const labels = (["purchase_count", "purchase_amount"] as const).map((field) => {
    const mode = value?.[`${field}_mode`] ?? "none";
    const title = field === "purchase_count" ? "購入回数" : "購入額";
    if (invalid.has(`${field}_mode`) || invalid.has(`${field}_value`)) return `${title}の入力エラー`;
    if (mode === "none") return `${title}指定なし`;
    const n = value?.[`${field}_value`];
    return `${title}${n?.toLocaleString()}${field === "purchase_count" ? "回" : "円"}${mode === "gte" ? "以上" : mode === "lt" ? "未満" : ""}`;
  });
  const unit = value?.purchase_right_unit_amount;
  const cap = value?.purchase_right_max_count;
  if (unit != null || cap != null) {
    const unitError = invalid.has("purchase_right_unit_amount");
    const unitLabel = unitError ? "権利単価の入力エラー" : `${unit?.toLocaleString()}円ごとに1回`;
    const capLabel = cap == null ? "上限なし" : invalid.has("purchase_right_max_count") ? "上限の入力エラー" : `上限${cap.toLocaleString()}回`;
    labels.push(unitError && cap == null ? unitLabel : `${unitLabel}（${capLabel}）`);
  }
  return labels.join("／");
}

export const invalidForm = "入力内容に誤りがあります。各項目を確認してください。";

export function purchaseMessage(reason: PurchaseReason, value: PurchaseFields = {}) {
  const messages: Record<PurchaseReason, string> = {
    AMOUNT_WITH_RIGHTS: "「購入額」と「購入額ごとの引ける回数」は同時に設定できません。チャージオリパを設定する場合は、「購入額」を「指定なし」にしてください。",
    COUNT_ZERO_WITH_RIGHTS: "チャージオリパでは購入回数を「0回」に設定できません。「指定なし」にするか、1回以上の購入実績がある会員も対象になる条件を選んでください。",
    COUNT_LT_ONE_WITH_RIGHTS: "チャージオリパでは購入回数を「1回未満」に設定できません。「指定なし」にするか、「未満」の値を2以上にしてください。",
    UNIT_INVALID: "1回あたりの購入額は1円以上の整数で入力してください。",
    UNIT_TOO_LARGE: "1回あたりの購入額は9,007,199,254,740,991円以下で入力してください。",
    UNIT_REQUIRED_FOR_CAP: "権利上限を設定するには、1回あたりの購入額を入力してください。",
    CAP_INVALID: "1人あたりの権利上限は1〜1,000,000回の整数で入力してください。上限を設けない場合は空欄にしてください。",
    SINGLE_DRAW_REQUIRED: "チャージオリパでは、許可する抽選回数に「1回」を含めてください。",
    STANDARD_ONLY: "チャージオリパの購入条件は通常オリパにのみ設定できます。",
    COUNT_REQUIRED: "購入回数の値を入力してください。",
    COUNT_INVALID: `購入回数は${value.purchase_count_mode === "eq" ? 0 : 1}〜1,000,000回の整数で入力してください。`,
    AMOUNT_REQUIRED: "購入額の値を入力してください。",
    AMOUNT_INVALID: `購入額は${value.purchase_amount_mode === "eq" ? 0 : 1}〜9,007,199,254,740,991円の整数で入力してください。`,
    ZERO_COUNT_POSITIVE_AMOUNT: "購入回数が「0回」または「1回未満」の場合、1円以上の購入を条件にできません。購入回数または購入額を変更してください。",
    ZERO_AMOUNT_POSITIVE_COUNT: "購入額が「0円」または「1円未満」の場合、1回以上の購入を条件にできません。購入額または購入回数を変更してください。",
    PURCHASE_CONDITIONS_LOCKED: "一度公開したオリパの購入条件は変更できません。条件を変更する場合は、オリパをコピーして新しく作成してください。",
    END_TIME_LOCKED: "販売終了したチャージオリパの終了日時は変更できません。",
    RESTOCK_CLOSED: "販売終了したチャージオリパには在庫を追加できません。",
    COUNT_MODE_INVALID: "購入回数の条件を選び直してください。",
    AMOUNT_MODE_INVALID: "購入額の条件を選び直してください。",
  };
  return messages[reason];
}

export function validatePurchase(value: PurchaseFields, standard: boolean, draws: readonly number[]): PurchaseIssue[] {
  const issues: PurchaseIssue[] = [];
  function condition(field: "purchase_count" | "purchase_amount") {
    const count = field === "purchase_count";
    const mode = value[`${field}_mode`] === undefined ? "none" : value[`${field}_mode`];
    const n = value[`${field}_value`];
    if (!mode || !["none", "eq", "gte", "lt"].includes(mode) || (mode === "none" && n != null)) {
      issues.push({ field: `${field}_mode`, reason: count ? "COUNT_MODE_INVALID" : "AMOUNT_MODE_INVALID" });
    } else if (mode === "none") {
      return "none";
    } else if (n == null) {
      issues.push({ field: `${field}_value`, reason: count ? "COUNT_REQUIRED" : "AMOUNT_REQUIRED" });
    } else if (!Number.isSafeInteger(n) || n < (mode === "eq" ? 0 : 1) || (count && n > 1000000)) {
      issues.push({ field: `${field}_value`, reason: count ? "COUNT_INVALID" : "AMOUNT_INVALID" });
    } else {
      if (mode === "lt") return n === 1 ? "zero" : "other";
      return n === 0 ? "zero" : "positive";
    }
  }

  const count = condition("purchase_count");
  const amount = condition("purchase_amount");
  if (count === "zero" && amount === "positive") issues.push({ field: "purchase_count_mode", reason: "ZERO_COUNT_POSITIVE_AMOUNT" });
  if (amount === "zero" && count === "positive") issues.push({ field: "purchase_amount_mode", reason: "ZERO_AMOUNT_POSITIVE_COUNT" });
  const unit = value.purchase_right_unit_amount;
  const cap = value.purchase_right_max_count;
  if (unit == null) {
    if (cap != null) issues.push({ field: "purchase_right_unit_amount", reason: "UNIT_REQUIRED_FOR_CAP" });
  } else if (!Number.isInteger(unit) || unit < 1) {
    issues.push({ field: "purchase_right_unit_amount", reason: "UNIT_INVALID" });
  } else if (unit > Number.MAX_SAFE_INTEGER) {
    issues.push({ field: "purchase_right_unit_amount", reason: "UNIT_TOO_LARGE" });
  } else {
    if (!standard) issues.push({ field: "gacha_type", reason: "STANDARD_ONLY" });
    if (amount && amount !== "none") issues.push({ field: "purchase_amount_mode", reason: "AMOUNT_WITH_RIGHTS" });
    if (count === "zero") issues.push({ field: "purchase_count_mode",
      reason: value.purchase_count_mode === "eq" ? "COUNT_ZERO_WITH_RIGHTS" : "COUNT_LT_ONE_WITH_RIGHTS" });
    if (!draws.includes(1)) issues.push({ field: "allowed_draw_counts", reason: "SINGLE_DRAW_REQUIRED" });
  }
  if (cap != null && (!Number.isInteger(cap) || cap < 1 || cap > 1000000)) {
    issues.push({ field: "purchase_right_max_count", reason: "CAP_INVALID" });
  }
  return issues;
}

function relatedFields({ field, reason }: PurchaseIssue): PurchaseField[] {
  if (reason.startsWith("ZERO_")) return ["purchase_count_mode", "purchase_count_value", "purchase_amount_mode", "purchase_amount_value"];
  const fields: PurchaseField[] = [field];
  if (field.startsWith("purchase_count")) fields.push("purchase_count_mode", "purchase_count_value");
  if (field.startsWith("purchase_amount")) fields.push("purchase_amount_mode", "purchase_amount_value");
  if (reason.endsWith("_WITH_RIGHTS") || reason === "SINGLE_DRAW_REQUIRED") fields.push("purchase_right_unit_amount");
  if (reason === "UNIT_REQUIRED_FOR_CAP") fields.push("purchase_right_max_count");
  return fields;
}

export function focusPurchaseError(form: HTMLFormElement | null) {
  requestAnimationFrame(() => {
    const target = form?.querySelector<HTMLElement>('[aria-invalid="true"]:is(input, select):not(:disabled)')
      ?? form?.querySelector<HTMLElement>('[data-purchase-error]');
    target?.focus({ preventScroll: true });
    target?.scrollIntoView?.({ block: "center" });
  });
}

export function usePurchaseValidation(formRef: RefObject<HTMLFormElement | null>, value: PurchaseFields, standard: boolean, draws: readonly number[]) {
  const [submitted, setSubmitted] = useState(false);
  const [remote, setRemote] = useState<PurchaseIssue[]>([]);
  const local = validatePurchase(value, standard, draws);
  const issues = local.filter(({ reason }) => submitted || reason.endsWith("_WITH_RIGHTS") || reason.startsWith("ZERO_"));
  for (const issue of remote) {
    if (!issues.some(({ reason }) => reason === issue.reason)) issues.push(issue);
  }

  function check() {
    setSubmitted(true);
    if (local.length) focusPurchaseError(formRef.current);
    return local.length === 0;
  }
  function receive(errors: PurchaseIssue[]) {
    setRemote(errors);
    if (errors.length) focusPurchaseError(formRef.current);
  }
  function clear(...changed: PurchaseField[]) {
    setRemote((previous) => previous.filter((issue) => !relatedFields(issue).some((field) => changed.includes(field))));
  }
  function changed(next: PurchaseFields) {
    const keys = ["purchase_count_mode", "purchase_count_value", "purchase_amount_mode", "purchase_amount_value",
      "purchase_right_unit_amount", "purchase_right_max_count"] as const;
    clear(...keys.filter((key) => !Object.is(value[key], next[key])));
  }
  function onInvalid(event: InvalidEvent<HTMLFormElement>) {
    if (event.target instanceof HTMLInputElement && event.target.hasAttribute("data-purchase-number")) {
      event.preventDefault();
      check();
    }
  }
  return { issues, check, receive, clear, changed, onInvalid };
}

function PurchaseNumber({ value, onValue, min, max, required, disabled, ...aria }: {
  value?: number | null; onValue: (n: number | null) => void; min: number; max: number;
  required?: boolean; disabled?: boolean; "aria-invalid"?: boolean; "aria-describedby"?: string;
}) {
  const [raw, setRaw] = useState<string | null>(null);
  function update(input: HTMLInputElement) {
    const text = input.value;
    setRaw(text);
    // An incomplete number may have an empty DOM value. Never submit it as an optional blank.
    const n = input.valueAsNumber;
    const [mantissa, exponent = "0"] = text.toLowerCase().split("e");
    const decimals = (mantissa.split(".")[1] ?? "").length;
    const scale = decimals - Number(exponent);
    const digits = mantissa.replace(/[-.]/g, "");
    const fractional = scale > 0 && /[1-9]/.test(digits.slice(-scale));
    onValue(input.validity.badInput || fractional ? NaN : text === "" ? null : n);
  }
  return <input {...aria} data-purchase-number type="number" step={1} min={min} max={max}
    disabled={disabled} required={required} value={raw ?? value ?? ""}
    onInput={(event) => { if (event.currentTarget.value === "") update(event.currentTarget); }}
    onChange={(event) => update(event.currentTarget)} />;
}

export function PurchaseCondition({ value, disabled = false, standard = true, onChange, audience, rank, issues = [] }: {
  issues?: PurchaseIssue[];
  standard?: boolean;
  value: PurchaseFields; disabled?: boolean; onChange: (value: PurchaseFields) => void;
  audience: AdminGachaComposition["audience_code"];
  rank: Pick<AdminGachaComposition, "member_rank_mode" | "member_rank_level">;
}) {
  const id = useId();
  const group = issues.filter(({ reason, field }) => reason === "PURCHASE_CONDITIONS_LOCKED" || reason === "STANDARD_ONLY"
    || (!standard && field.startsWith("purchase_right_"))
    || (field === "purchase_count_value" && (value.purchase_count_mode ?? "none") === "none")
    || (field === "purchase_amount_value" && (value.purchase_amount_mode ?? "none") === "none"));
  const inline = issues.filter((issue) => !group.includes(issue));
  const describe = (field: PurchaseField, hint?: string) => {
    const ids = issues.filter((issue) => issue.field === field ||
      ((issue.reason.endsWith("_WITH_RIGHTS") || issue.reason.startsWith("ZERO_") || issue.reason === "UNIT_REQUIRED_FOR_CAP")
        && relatedFields(issue).includes(field)))
      .map(({ reason }) => id + reason);
    return { "aria-invalid": ids.length > 0 || undefined, "aria-describedby": [...ids, hint].filter(Boolean).join(" ") || undefined };
  };
  const messages = (items: PurchaseIssue[]) => items.map(({ reason }) =>
    <p key={reason} id={id + reason} tabIndex={-1} data-purchase-error role="alert" className="form-field-error">{purchaseMessage(reason, value)}</p>);
  const noConditions = audience === "all_users" && (rank.member_rank_mode ?? "none") === "none"
    && (value.purchase_count_mode === undefined || value.purchase_count_mode === "none") && value.purchase_count_value == null
    && (value.purchase_amount_mode === undefined || value.purchase_amount_mode === "none") && value.purchase_amount_value == null
    && value.purchase_right_unit_amount == null && value.purchase_right_max_count == null;
  return <fieldset disabled={disabled}>
    <legend>購入条件</legend>
    {messages(group)}
    <div className="catalog-form-grid">
      {(["purchase_count", "purchase_amount"] as const).map((field) => {
        const title = field === "purchase_count" ? "購入回数" : "購入額";
        const unit = field === "purchase_count" ? "回" : "円";
        const mode = value[`${field}_mode`] ?? "none";
        return <div key={field}>
          <label>{title}<select {...describe(`${field}_mode`, standard && field === "purchase_amount" ? id + "amount" : undefined)} value={mode} onChange={(event) => {
            const next = event.target.value as Mode;
            onChange({ ...value, [`${field}_mode`]: next, [`${field}_value`]: next === "none" ? null : value[`${field}_value`] ?? null });
          }}>
            <option value="none">指定なし</option><option value="eq">{unit}</option>
            <option value="gte">{unit}以上</option><option value="lt">{unit}未満</option>
          </select></label>
          {mode !== "none" ? <label>{title}の値<PurchaseNumber required {...describe(`${field}_value`)}
            min={mode === "eq" ? 0 : 1} max={field === "purchase_count" ? 1000000 : Number.MAX_SAFE_INTEGER}
            value={value[`${field}_value`]} onValue={(n) => onChange({ ...value, [`${field}_value`]: n })} /></label> : null}
          {messages(inline.filter((issue) => issue.field.startsWith(field) && !issue.reason.startsWith("ZERO_")))}
          {standard && field === "purchase_amount" && <span className="field-hint" id={id + "amount"}>累計購入額で参加条件を設定します。チャージオリパでは『指定なし』を選びます。</span>}
        </div>;
      })}
    </div>
    {messages(inline.filter(({ reason }) => reason.startsWith("ZERO_")))}
    {standard && <div className="catalog-form-grid">
      <div>
        <label>購入額ごとの引ける回数（1回あたりの円）<PurchaseNumber min={1} max={Number.MAX_SAFE_INTEGER}
          {...describe("purchase_right_unit_amount", id + "unit")} value={value.purchase_right_unit_amount}
          onValue={(unit) => onChange({ ...value, purchase_right_unit_amount: unit, purchase_right_max_count: unit === null ? null : value.purchase_right_max_count })} /></label>
        {messages(inline.filter(({ field }) => field === "purchase_right_unit_amount"))}
        <span className="field-hint" id={id + "unit"}>公開後、何円のコイン購入ごとに1回引けるかを入力します。500円ごとに1回なら「500」と入力します。通常オリパでは空欄にします。</span>
      </div>
      <div>
        <label>1人あたりの権利上限（回）<PurchaseNumber min={1} max={1000000} {...describe("purchase_right_max_count")}
          key={value.purchase_right_unit_amount == null ? "disabled" : "enabled"}
          disabled={value.purchase_right_unit_amount == null} value={value.purchase_right_max_count}
          onValue={(cap) => onChange({ ...value, purchase_right_max_count: cap })} /></label>
        {messages(inline.filter(({ field }) => field === "purchase_right_max_count"))}
      </div>
    </div>}
    <p aria-label="対象条件の要約">{noConditions ? "条件なし（すべてのユーザー）"
      : `${({ all_users: "すべてのユーザー", first_time_users: "初回ユーザー", line_users: "LINEユーザー" })[audience]}／${memberRankConditionLabel(rank)}／${purchaseConditionLabel(value)}`}</p>
  </fieldset>;
}
