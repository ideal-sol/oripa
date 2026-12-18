import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { AdminApiClient, purchaseIssues } from "@/lib/admin-api/client";
import { purchaseConditionLabel, purchaseMessage, validatePurchase, PurchaseCondition, type PurchaseFields } from "@/components/catalog/purchase-condition";

describe("Gacha purchase conditions", () => {
  it("distinguishes an empty cap from invalid and bounded caps in the summary", () => {
    const summary = (cap?: number | null) => purchaseConditionLabel({
      purchase_right_unit_amount: 500, purchase_right_max_count: cap,
    });
    for (const cap of [null, undefined]) expect(summary(cap)).toContain("500円ごとに1回（上限なし）");
    for (const cap of [1.5, NaN, 0, -1, 1000001]) {
      expect(summary(cap)).toBe("購入回数指定なし／購入額指定なし／500円ごとに1回（上限の入力エラー）");
    }
    expect(summary(1)).toContain("500円ごとに1回（上限1回）");
    expect(summary(1000000)).toContain("500円ごとに1回（上限1,000,000回）");
  });

  it("never summarizes invalid or incomplete numbers as valid purchase settings", () => {
    for (const unit of [0, -1, 1.5, NaN, Number.MAX_SAFE_INTEGER + 1]) {
      expect(purchaseConditionLabel({ purchase_right_unit_amount: unit })).toBe("購入回数指定なし／購入額指定なし／権利単価の入力エラー");
    }
    for (const mode of ["eq", "gte", "lt"] as const) {
      const min = mode === "eq" ? 0 : 1;
      for (const n of [min - 1, 1.5, NaN, null]) {
        expect(purchaseConditionLabel({ purchase_count_mode: mode, purchase_count_value: n,
          purchase_amount_mode: mode, purchase_amount_value: n })).toBe("購入回数の入力エラー／購入額の入力エラー");
      }
    }
    expect(purchaseConditionLabel({ purchase_count_mode: "eq", purchase_count_value: 1000001,
      purchase_amount_mode: "gte", purchase_amount_value: Number.MAX_SAFE_INTEGER + 1 })).toBe("購入回数の入力エラー／購入額の入力エラー");
    expect(purchaseConditionLabel({ purchase_count_mode: "eq", purchase_count_value: 0,
      purchase_amount_mode: "eq", purchase_amount_value: 0 })).toBe("購入回数0回／購入額0円");
  });

  it("matches the API reasons and only checks contradictions between valid operands", () => {
    const rights = { purchase_right_unit_amount: 500 };
    const cases: [PurchaseFields, string[], boolean?, number[]?][] = [
      [{ ...rights, purchase_amount_mode: "eq", purchase_amount_value: 500 }, ["AMOUNT_WITH_RIGHTS"]],
      [{ ...rights, purchase_count_mode: "eq", purchase_count_value: 0, purchase_right_max_count: 1000001 }, ["COUNT_ZERO_WITH_RIGHTS", "CAP_INVALID"]],
      [{ ...rights, purchase_count_mode: "lt", purchase_count_value: 1 }, ["COUNT_LT_ONE_WITH_RIGHTS"]],
      [{ purchase_right_unit_amount: 0 }, ["UNIT_INVALID"]],
      [{ purchase_right_unit_amount: -1 }, ["UNIT_INVALID"]],
      [{ purchase_right_unit_amount: 1.5 }, ["UNIT_INVALID"]],
      [{ purchase_right_unit_amount: Number.MAX_SAFE_INTEGER + 1 }, ["UNIT_TOO_LARGE"]],
      [{ purchase_right_max_count: 1 }, ["UNIT_REQUIRED_FOR_CAP"]],
      [{ ...rights, purchase_right_max_count: 0 }, ["CAP_INVALID"]],
      [{ ...rights, purchase_right_max_count: 1.2 }, ["CAP_INVALID"]],
      [rights, ["SINGLE_DRAW_REQUIRED"], true, [5]],
      [rights, ["STANDARD_ONLY"], false],
      [{ purchase_count_mode: "eq", purchase_amount_mode: "gte" }, ["COUNT_REQUIRED", "AMOUNT_REQUIRED"]],
      [{ purchase_count_mode: "lt", purchase_count_value: 0, purchase_amount_mode: "gte", purchase_amount_value: 0 }, ["COUNT_INVALID", "AMOUNT_INVALID"]],
      [{ purchase_count_mode: "lt", purchase_count_value: 1, purchase_amount_mode: "eq", purchase_amount_value: 1 }, ["ZERO_COUNT_POSITIVE_AMOUNT"]],
      [{ purchase_count_mode: "gte", purchase_count_value: 1, purchase_amount_mode: "eq", purchase_amount_value: 0 }, ["ZERO_AMOUNT_POSITIVE_COUNT"]],
      [{ ...rights, purchase_count_mode: "lt", purchase_count_value: 2, purchase_right_max_count: null }, []],
      [{ purchase_right_unit_amount: Number.MAX_SAFE_INTEGER, purchase_right_max_count: 1000000, purchase_count_mode: "eq", purchase_count_value: 1 }, []],
      [{ purchase_amount_mode: "none", purchase_amount_value: 0 }, ["AMOUNT_MODE_INVALID"]],
      [{ purchase_count_mode: "bad" } as unknown as PurchaseFields, ["COUNT_MODE_INVALID"]],
    ];
    for (const [input, reasons, standard = true, counts = [1]] of cases) {
      const result = validatePurchase(input, standard, counts);
      expect(result.map(({ reason }) => reason)).toEqual(reasons);
      for (const issue of result) {
        expect(purchaseIssues(422, "CATALOG_MUTATION_INVALID", { [issue.field]: [issue.reason] })).toEqual([issue]);
        expect(purchaseMessage(issue.reason, input)).toBeTruthy();
      }
    }
    for (const mode of ["eq", "lt", "gte"] as const) {
      const min = mode === "eq" ? 0 : 1;
      for (const [field, max] of [["purchase_count", 1000000], ["purchase_amount", Number.MAX_SAFE_INTEGER]] as const) {
        for (const n of [min - 1, min, 1, 1.5, max - 1, max, max + 1]) {
          const result = validatePurchase({ [`${field}_mode`]: mode, [`${field}_value`]: n }, true, [1]);
          if (n >= min && n <= max && Number.isInteger(n)) expect(result).toEqual([]);
          else expect(purchaseMessage(result[0].reason, { [`${field}_mode`]: mode })).toContain(`${min}〜`);
        }
      }
    }
  });

  it("keeps the problem allowlist separate from CSV errors and rejects mismatched codes and fields", async () => {
    const get = async (status: number, code: string, errors: unknown) => {
      vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ code, errors, error_count: 1 }), {
        status, headers: { "content-type": "application/problem+json" },
      })));
      return new AdminApiClient().getCatalogGacha("A7k9P2x4Qm8");
    };
    const code = "CATALOG_MUTATION_INVALID";
    const locked = "CATALOG_GACHA_POST_PUBLISH_FIELD_IMMUTABLE";
    const known = { purchase_amount_mode: ["AMOUNT_WITH_RIGHTS"] };
    try {
      await expect(get(422, code, known)).rejects.toMatchObject({ purchaseIssues: [{ field: "purchase_amount_mode", reason: "AMOUNT_WITH_RIGHTS" }], csvValidation: null });
      for (const errors of [undefined, null, [], { purchase_amount_mode: "AMOUNT_WITH_RIGHTS" }, { purchase_amount_mode: ["unknown"] },
        { purchase_count_mode: ["AMOUNT_WITH_RIGHTS"] }, { purchase_amount_mode: ["AMOUNT_WITH_RIGHTS", 1] }]) {
        await expect(get(422, code, errors)).rejects.toMatchObject({ purchaseIssues: [] });
      }
      for (const status of [401, 403, 409, 429, 500]) await expect(get(status, code, known)).rejects.toMatchObject({ status, purchaseIssues: [] });
      await expect(get(422, "OTHER", known)).rejects.toMatchObject({ purchaseIssues: [] });
      for (const [field, reason] of [["publish_end_at", "END_TIME_LOCKED"], ["purchase_count_value", "PURCHASE_CONDITIONS_LOCKED"],
        ["total_inventory", "RESTOCK_CLOSED"], ["available_inventory", "RESTOCK_CLOSED"]]) {
        await expect(get(409, locked, { [field]: [reason] })).rejects.toMatchObject({ purchaseIssues: [{ field, reason }] });
      }
      const csv = [{ row: 2, column: "ランク", code: "RANK_NOT_FOUND", message: "ランクがありません。" }];
      await expect(get(422, "CSV_VALIDATION_FAILED", csv)).rejects.toMatchObject({ purchaseIssues: [], csvValidation: { errors: csv } });
      await expect(get(422, "CSV_VALIDATION_FAILED", known)).rejects.toMatchObject({ purchaseIssues: [], csvValidation: null });
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("requires bounded integers, clears unspecified values and summarizes all conditions", () => {
    function Form() {
      const [value, setValue] = useState<PurchaseFields>({});
      return <PurchaseCondition value={value} audience="line_users" rank={{ member_rank_mode: "at_least", member_rank_level: 4 }} onChange={setValue} />;
    }
    render(<Form />);
    fireEvent.change(screen.getByLabelText("購入回数"), { target: { value: "eq" } });
    expect(screen.getByLabelText("購入回数の値")).toBeRequired();
    fireEvent.change(screen.getByLabelText("購入回数の値"), { target: { value: "0" } });
    expect(screen.getByLabelText("購入回数の値")).toBeValid();
    fireEvent.change(screen.getByLabelText("購入回数"), { target: { value: "gte" } });
    expect(screen.getByLabelText("購入回数の値")).toBeInvalid();
    fireEvent.change(screen.getByLabelText("購入回数の値"), { target: { value: "3" } });
    fireEvent.change(screen.getByLabelText("購入額"), { target: { value: "lt" } });
    fireEvent.change(screen.getByLabelText("購入額の値"), { target: { value: "50000" } });
    expect(screen.getByLabelText("対象条件の要約")).toHaveTextContent("LINEユーザー／ゴールド以上／購入回数3回以上／購入額50,000円未満");
    fireEvent.change(screen.getByLabelText("購入額"), { target: { value: "none" } });
    fireEvent.change(screen.getByLabelText("購入額ごとの引ける回数（1回あたりの円）"), { target: { value: "5000" } });
    fireEvent.change(screen.getByLabelText("1人あたりの権利上限（回）"), { target: { value: "3" } });
    expect(screen.getByLabelText("対象条件の要約")).toHaveTextContent("5,000円ごとに1回（上限3回）");
    fireEvent.change(screen.getByLabelText("購入回数"), { target: { value: "none" } });
    fireEvent.change(screen.getByLabelText("購入回数"), { target: { value: "eq" } });
    expect(screen.getByLabelText("購入回数の値")).toHaveValue(null);
  });

  it("disables published inputs and shows unrestricted defaults", () => {
    render(<PurchaseCondition value={{}} audience="all_users" rank={{}} disabled onChange={() => { throw new Error("immutable"); }} />);
    expect(screen.getByLabelText("購入回数")).toBeDisabled();
    expect(screen.getByLabelText("購入額")).toBeDisabled();
    expect(screen.getByLabelText("対象条件の要約")).toHaveTextContent("条件なし（すべてのユーザー）");
  });

  it("does not hide inconsistent fields behind the unrestricted summary", () => {
    render(<PurchaseCondition value={{ purchase_count_mode: "none", purchase_count_value: 2, purchase_right_max_count: 0 }}
      audience="all_users" rank={{}} onChange={vi.fn()} />);
    const summary = screen.getByLabelText("対象条件の要約");
    expect(summary).toHaveTextContent("購入回数の入力エラー");
    expect(summary).toHaveTextContent("権利単価の入力エラー（上限の入力エラー）");
  });
});
