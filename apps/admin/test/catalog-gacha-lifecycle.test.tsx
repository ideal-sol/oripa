import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { CatalogGachaCoreForm } from "@/components/catalog/catalog-gacha-forms";
import { AdminApiClient, AdminApiError } from "@/lib/admin-api/client";
import type { AdminCatalogGacha } from "@/lib/admin-api/generated";

const CATEGORY_ID = "01910191-0191-7191-8191-019101910191";
const TAG_ID = "01910191-0191-7191-8191-019101910192";
const ASSET_ID = "01910191-0191-7191-8191-019101910193";

beforeEach(() => {
  vi.spyOn(AdminApiClient.prototype, "listCatalogCategories").mockResolvedValue({
    items: [{
      code: "category-a",
      created_at: "2026-08-01T00:00:00Z",
      description: null,
      id: CATEGORY_ID,
      is_archived: false,
      is_visible: true,
      name: "Category A",
      revision: 1,
      slug: "category-a",
      sort_order: 1,
      updated_at: "2026-08-01T00:00:00Z",
    }],
    next_cursor: null,
  });
  vi.spyOn(AdminApiClient.prototype, "listCatalogTags").mockResolvedValue({
    items: [{
      code: "featured",
      created_at: "2026-08-01T00:00:00Z",
      id: TAG_ID,
      is_archived: false,
      is_visible: true,
      name: "Featured",
      revision: 1,
      slug: "featured",
      sort_order: 1,
      updated_at: "2026-08-01T00:00:00Z",
    }],
    next_cursor: null,
  });
});

afterEach(() => vi.restoreAllMocks());

describe("Gacha lifecycle editing", () => {
  it("shows the canonical revision conflict guidance when saving a restored Draft", async () => {
    const error = new AdminApiError(409, "CATALOG_REVISION_CONFLICT", "request-id", null, false);
    const submit = vi.fn().mockRejectedValue(error);
    render(
      <CatalogGachaCoreForm
        current={{ ...gacha("draft", "2026-08-01T00:00:00Z"), first_published_at: "2026-08-01T00:00:00Z" }}
        mode="edit"
        onCancel={vi.fn()}
        onSubmit={submit}
      />,
    );

    await screen.findByRole("option", { name: "Category A" });
    fireEvent.click(screen.getByRole("button", { name: "編集内容を保存" }));

    expect(await screen.findByText(error.message)).toBeVisible();
    expect(screen.queryByText("時間をおいて再度お試しください。")).not.toBeInTheDocument();
  });

  it("limits an already-published Gacha to current presentation fields", async () => {
    renderForm(gacha("published", "2026-08-01T00:00:00Z"));

    await screen.findByRole("option", { name: "Category A" });
    expect(screen.getByLabelText("カテゴリ")).toBeEnabled();
    expect(screen.getByLabelText("消費ポイント")).toBeDisabled();
    expect(screen.getByLabelText("総口数")).toBeDisabled();
    expect(screen.getByLabelText(/1日規定回数/u)).toBeDisabled();
    expect(screen.getByLabelText("対象ユーザー")).toBeDisabled();
    expect(screen.getByLabelText("開始日時（Asia/Tokyo）")).toBeDisabled();
    expect(screen.getByLabelText("ガチャタイトル")).toBeEnabled();
    expect(screen.getByLabelText("終了日時（Asia/Tokyo）")).toBeEnabled();
    expect(screen.getByRole("option", { name: "販売停止" })).toBeVisible();
    expect(screen.getByRole("option", { name: "非公開" })).toBeVisible();
    expect(screen.queryByRole("option", { name: "予約公開" })).not.toBeInTheDocument();
  });

  it("allows only a future initial schedule to be changed or cancelled", async () => {
    const { unmount } = renderForm(gacha("scheduled", "2099-08-01T00:00:00Z"));

    await screen.findByRole("option", { name: "Category A" });
    await waitFor(() => expect(screen.getByLabelText("カテゴリ")).toBeEnabled());
    expect(screen.getByLabelText("消費ポイント")).toBeEnabled();
    expect(screen.getByLabelText(/1日規定回数/u)).toBeEnabled();
    await waitFor(() => expect(screen.getByLabelText("開始日時（Asia/Tokyo）")).toBeEnabled());
    expect(screen.getByRole("option", { name: "予約取消（下書きへ戻す）" }))
      .toBeVisible();
    expect(screen.queryByRole("option", { name: "販売停止" })).not.toBeInTheDocument();

    unmount();
    renderForm({
      ...gacha("scheduled", "2020-08-01T00:00:00Z"),
      first_published_at: "2020-08-01T00:00:00Z",
    });
    await screen.findByRole("option", { name: "Category A" });
    expect(screen.getByLabelText("開始日時（Asia/Tokyo）")).toBeDisabled();
    expect(screen.queryByRole("option", { name: "予約取消（下書きへ戻す）" }))
      .not.toBeInTheDocument();
    expect(screen.getByRole("option", { name: "公開中（予約開始済み）" }))
      .toBeVisible();
    expect(screen.getByRole("option", { name: "販売停止" })).toBeVisible();
  });

  it("continues to display Scheduled until the worker publishes the first version", async () => {
    renderForm(gacha("scheduled", "2020-08-01T00:00:00Z"));

    await screen.findByRole("option", { name: "Category A" });
    expect(screen.getByLabelText("状態")).toHaveDisplayValue("予約公開");
  });

  it.each(["published", "scheduled"])("submits %s with the JST start as UTC and blocks duplicate submissions", async (status) => {
    let finishSave!: () => void;
    const submit = vi.fn(() => new Promise<void>((resolve) => { finishSave = resolve; }));
    const start = "2099-08-01T15:00:00Z";
    await act(async () => {
      render(<CatalogGachaCoreForm
        current={gacha("draft", start)}
        mode="edit"
        onCancel={vi.fn()}
        onSubmit={submit}
      />);
    });
    expect(screen.getByRole("option", { name: "Category A" })).toBeVisible();
    const startField = screen.getByLabelText("開始日時（Asia/Tokyo）");
    expect(startField).toHaveValue("2099-08-02T00:00");
    fireEvent.change(startField, { target: { value: "2099-08-03T00:00" } });
    fireEvent.change(screen.getByLabelText("状態"), { target: { value: status } });
    const button = screen.getByRole("button", { name: "編集内容を保存" });
    const form = button.closest("form")!;
    act(() => {
      fireEvent.submit(form);
      fireEvent.submit(form);
    });
    expect(submit).toHaveBeenCalledOnce();
    expect(submit).toHaveBeenCalledWith(expect.objectContaining({
      managementStatus: status,
      publishStartAt: "2099-08-02T15:00:00.000Z",
    }));
    expect(button).toBeDisabled();
    await act(async () => finishSave());
  });

  it("shows a start field error when the backend rejects a past scheduled start", async () => {
    const submit = vi.fn().mockRejectedValue(new AdminApiError(
      422, "CATALOG_GACHA_MANAGEMENT_TRANSITION_INVALID", null, null, false,
    ));
    await act(async () => {
      render(<CatalogGachaCoreForm
        current={gacha("draft", "2020-08-01T00:00:00Z")}
        mode="edit"
        onCancel={vi.fn()}
        onSubmit={submit}
      />);
    });
    expect(screen.getByRole("option", { name: "Category A" })).toBeVisible();
    fireEvent.change(screen.getByLabelText("状態"), { target: { value: "scheduled" } });
    fireEvent.click(screen.getByRole("button", { name: "編集内容を保存" }));
    expect(await screen.findByText("予約公開の開始日時は現在より後に設定してください。")).toBeVisible();
  });

  it("allows an unpublished Gacha to return only to Draft", async () => {
    renderForm(gacha("unpublished", "2026-08-01T00:00:00Z"));

    await screen.findByRole("option", { name: "Category A" });
    expect(screen.getAllByRole("option", { name: "非公開" })).toHaveLength(1);
    expect(screen.getByRole("option", { name: "下書きへ戻す" })).toBeVisible();
    expect(screen.queryByRole("option", { name: "公開" })).not.toBeInTheDocument();
    expect(screen.queryByRole("option", { name: "予約公開" })).not.toBeInTheDocument();
  });

  it.each(["draft", "published", "sales_paused", "unpublished"] as const)("selects and clears the effect series while %s", async (status) => {
    const start = "2026-08-01T00:00:00Z";
    renderForm({ ...gacha(status, start), first_published_at: status === "draft" ? null : start });
    await screen.findByText("Category A");
    const series = screen.getByLabelText(/演出シリーズ/u);
    expect(series).toBeEnabled();
    expect(series).toHaveValue("");
    for (const value of ["pokezou", "iseki", "battle", "orika", ""]) {
      fireEvent.change(series, { target: { value } });
      expect(series).toHaveValue(value);
    }
  });

  it("loads the published series and submits its explicit removal through the existing save action", async () => {
    const current = gacha("published", "2026-08-01T00:00:00Z");
    if (!current.current_version) throw new Error("Published version required");
    current.current_version.effect_series = "pokezou";
    const submit = vi.fn().mockResolvedValue(undefined);
    render(<CatalogGachaCoreForm current={current} mode="edit" onCancel={vi.fn()} onSubmit={submit} />);
    await screen.findByText("Category A");
    const series = screen.getByLabelText(/演出シリーズ/u);
    expect(series).toHaveValue("pokezou");
    fireEvent.change(series, { target: { value: "" } });
    fireEvent.click(screen.getByText("編集内容を保存"));
    await waitFor(() => expect(submit).toHaveBeenCalledWith(expect.objectContaining({
      effectSeries: null, managementStatus: "published",
    })));
  });

  it("keeps every core field editable for a Draft", async () => {
    renderForm(gacha("draft", "2026-08-01T00:00:00Z"));

    await screen.findByRole("option", { name: "Category A" });
    expect(screen.getByLabelText("カテゴリ")).toBeEnabled();
    expect(screen.getByLabelText("消費ポイント")).toBeEnabled();
    expect(screen.getByLabelText("総口数")).toBeEnabled();
    expect(screen.getByLabelText(/1日規定回数/u)).toBeEnabled();
    expect(screen.getByLabelText("対象ユーザー")).toBeEnabled();
    expect(screen.getByLabelText("開始日時（Asia/Tokyo）")).toBeEnabled();
    expect(screen.getByRole("checkbox", { name: "5回" })).toBeEnabled();
    expect(screen.getByRole("option", { name: "非公開" })).toBeVisible();
  });

  it("keeps restored Draft publishable under the published edit whitelist", async () => {
    renderForm({
      ...gacha("draft", "2026-08-01T00:00:00Z"),
      first_published_at: "2026-08-01T00:00:00Z",
    });

    await screen.findByRole("option", { name: "Category A" });
    expect(screen.getByRole("option", { name: "公開" })).toBeVisible();
    expect(screen.getByRole("option", { name: "非公開" })).toBeVisible();
    expect(screen.queryByRole("option", { name: "予約公開" })).not.toBeInTheDocument();
    expect(screen.getByLabelText("消費ポイント")).toBeDisabled();
    expect(screen.getByLabelText("総口数")).toBeDisabled();
    expect(screen.getByLabelText("ガチャタイトル")).toBeEnabled();
    expect(screen.getByLabelText("終了日時（Asia/Tokyo）")).toBeEnabled();
  });

  it("shows mapped publish errors without Request ID or internal code", async () => {
    const submit = vi.fn().mockRejectedValue(new AdminApiError(
      422,
      "CATALOG_GACHA_PUBLISH_PRIZE_INSUFFICIENT",
      "01910191-0191-7191-8191-019101910199",
      null,
      false,
    ));
    render(
      <CatalogGachaCoreForm
        current={gacha("published", "2026-08-01T00:00:00Z")}
        mode="edit"
        onCancel={vi.fn()}
        onSubmit={submit}
      />,
    );

    await screen.findByRole("option", { name: "Category A" });
    fireEvent.click(screen.getByRole("button", { name: "編集内容を保存" }));

    await waitFor(() => expect(submit).toHaveBeenCalledOnce());
    expect(await screen.findByText(/公開に必要な景品が不足/u)).toBeVisible();
    expect(screen.queryByText(/Request ID/u)).not.toBeInTheDocument();
    expect(screen.queryByText("CATALOG_GACHA_PUBLISH_PRIZE_INSUFFICIENT")).not.toBeInTheDocument();
  });

  it("shows a mapped lifecycle error without Request ID or internal code", async () => {
    const submit = vi.fn().mockRejectedValue(new AdminApiError(
      422,
      "CATALOG_GACHA_MANAGEMENT_TRANSITION_INVALID",
      "01910191-0191-7191-8191-019101910199",
      null,
      false,
    ));
    render(
      <CatalogGachaCoreForm
        current={gacha("draft", "2026-08-01T00:00:00Z")}
        mode="edit"
        onCancel={vi.fn()}
        onSubmit={submit}
      />,
    );

    await screen.findByRole("option", { name: "Category A" });
    fireEvent.click(screen.getByRole("button", { name: "編集内容を保存" }));

    await waitFor(() => expect(submit).toHaveBeenCalledOnce());
    expect(await screen.findByText(/現在の状態では指定した操作/u)).toBeVisible();
    expect(screen.queryByText(/Request ID/u)).not.toBeInTheDocument();
    expect(screen.queryByText("CATALOG_GACHA_MANAGEMENT_TRANSITION_INVALID"))
      .not.toBeInTheDocument();
  });

  it("shows a mapped unpublish error without Request ID or internal code", async () => {
    const submit = vi.fn().mockRejectedValue(new AdminApiError(
      422,
      "CATALOG_GACHA_UNPUBLISH_INVALID",
      "01910191-0191-7191-8191-019101910199",
      null,
      false,
    ));
    render(
      <CatalogGachaCoreForm
        current={gacha("published", "2026-08-01T00:00:00Z")}
        mode="edit"
        onCancel={vi.fn()}
        onSubmit={submit}
      />,
    );

    await screen.findByRole("option", { name: "Category A" });
    fireEvent.click(screen.getByRole("button", { name: "編集内容を保存" }));

    await waitFor(() => expect(submit).toHaveBeenCalledOnce());
    expect(await screen.findByText(/現在の状態ではガチャを非公開にできません/u))
      .toBeVisible();
    expect(screen.queryByText(/Request ID/u)).not.toBeInTheDocument();
    expect(screen.queryByText("CATALOG_GACHA_UNPUBLISH_INVALID"))
      .not.toBeInTheDocument();
  });
});

function renderForm(current: AdminCatalogGacha) {
  return render(
    <CatalogGachaCoreForm
      current={current}
      mode="edit"
      onCancel={vi.fn()}
      onSubmit={vi.fn().mockResolvedValue(undefined)}
    />,
  );
}

function gacha(
  publicationStatus: AdminCatalogGacha["publication_status"],
  publishStartAt: string,
): AdminCatalogGacha {
  return {
    archived_at: null,
    category: { code: "category-a", id: CATEGORY_ID, name: "Category A" },
    code: "gacha-code",
    created_at: "2026-08-01T00:00:00Z",
    current_version: {
      allowed_draw_counts: [1, 5, 10],
      audience_code: "all_users",
      daily_draw_limit: 0,
      description: "説明",
      first_time_eligible_days: 7,
      id: "01910191-0191-7191-8191-019101910194",
      notices: "注意",
      presentation_asset: {
        alt_text: "現在のサムネイル",
        id: ASSET_ID,
        is_public: true,
        media_type: "image",
        mime_type: "image/png",
        public_path: "/assets/gacha.png",
      },
      price_points: 100,
      publish_end_at: null,
      publish_start_at: publishStartAt,
      revision: 1,
      status: "published",
      title: "公開中ガチャ",
      total_count: 100,
      version_number: 1,
    },
    first_published_at: publicationStatus === "published" ? publishStartAt : null,
    has_draw_history: false,
    id: "01910191-0191-7191-8191-019101910195",
    is_archived: false,
    public_code: "A7k9P2x4Qm8",
    publication_status: publicationStatus,
    published_version: null,
    revision: 1,
    slug: "gacha-code",
    sold_count: 0,
    state: "active",
    tags: [{ code: "featured", id: TAG_ID, name: "Featured" }],
    updated_at: "2026-08-01T00:00:00Z",
    version_count: 1,
  };
}
