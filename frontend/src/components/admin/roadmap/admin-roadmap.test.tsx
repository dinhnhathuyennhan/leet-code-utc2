/** Trang danh sách chặng: số liệu, tạo, đổi thứ tự, công bố/gỡ, xoá. */
import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";

import { AdminRoadmap } from "./admin-roadmap";
import { LocaleProvider, resetLocaleStore, setStoredLocale } from "@/lib/i18n";
import type { AdminStage } from "@/lib/types/practice";
import { mockAdminStages } from "@/test/fixtures/practice";
import { server } from "@/test/mocks/server";
import { renderWithProviders } from "@/test/utils/render";

const toast = vi.hoisted(() => ({ error: vi.fn(), success: vi.fn(), info: vi.fn() }));
vi.mock("sonner", () => ({ toast }));
const push = vi.hoisted(() => vi.fn());
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }), usePathname: () => "/admin/roadmap" }));

const STAGES = "http://localhost:8000/admin/roadmap/stages";
const ready: AdminStage = { ...mockAdminStages[0], stage_id: 3, position: 3, title_vi: "Bảng băm", title_en: "Hash tables", status: "draft" };

function renderPage() {
  renderWithProviders(<LocaleProvider><AdminRoadmap /></LocaleProvider>);
  return userEvent.setup();
}
async function card(title: string) {
  return within((await screen.findByRole("heading", { name: title, level: 3 })).closest("li")!);
}

beforeEach(() => {
  window.localStorage.clear();
  resetLocaleStore();
  vi.clearAllMocks();
});

describe("AdminRoadmap", () => {
  it("hiện số liệu và khoá nút công bố kèm lý do khi chặng còn thiếu điều kiện", async () => {
    renderPage();
    const draft = await card("Mảng và chuỗi");
    expect(draft.getByRole("button", { name: "Công bố: Mảng và chuỗi" })).toBeDisabled();
    expect(draft.getByText("Cần thêm bài Luyện tay: có 1/3")).toBeInTheDocument();
    expect(draft.getByText("Bài “Bài 201” đang tắt luyện tập")).toBeInTheDocument();
    expect(await screen.findByText("42")).toBeInTheDocument();
    expect(screen.getByText("Trên tổng số 2 chặng")).toBeInTheDocument();
  });

  it("dịch tên chặng và lý do sang tiếng Anh", async () => {
    setStoredLocale("en");
    renderPage();
    const draft = await card("Arrays and strings");
    expect(draft.getByText("Needs more Apply problems: 0/3")).toBeInTheDocument();
  });

  it("số liệu lỗi thì vẫn quản lý được chặng và tải lại được", async () => {
    server.use(http.get("http://localhost:8000/admin/roadmap/health", () => HttpResponse.json({}, { status: 500 }), { once: true }));
    const user = renderPage();
    await user.click(await screen.findByRole("button", { name: "Thử lại" }));
    expect(await screen.findByText("42")).toBeInTheDocument();
    expect((await card("Khởi động")).getByRole("link", { name: "Sửa chặng: Khởi động" })).toHaveAttribute("href", "/admin/roadmap/1");
  });

  it("công bố chặng đủ điều kiện; 409 thì hiện message của backend", async () => {
    server.use(
      http.get(STAGES, () => HttpResponse.json([mockAdminStages[0], { ...ready, position: 2 }])),
      http.post(`${STAGES}/3/publish`, () =>
        HttpResponse.json({ error_code: "CONFLICT", message: "Bài vừa bị tắt luyện tập" }, { status: 409 }),
      ),
    );
    const user = renderPage();
    await user.click((await card("Bảng băm")).getByRole("button", { name: "Công bố: Bảng băm" }));
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Bài vừa bị tắt luyện tập"));
  });

  it.each([
    ["vi", "Công bố", "Bảng băm", "Huỷ", "“Mảng và chuỗi”. Sinh viên sẽ bỏ qua các chặng đó"],
    ["en", "Publish", "Hash tables", "Cancel", "“Arrays and strings”. Students will skip them"],
  ] as const)("công bố khi chặng trước còn nháp thì cảnh báo nhưng vẫn cho công bố (%s)", async (locale, label, title, cancel, text) => {
    const calls = vi.fn();
    setStoredLocale(locale);
    server.use(
      http.get(STAGES, () => HttpResponse.json([...mockAdminStages, ready])),
      http.post(`${STAGES}/3/publish`, () => { calls(); return HttpResponse.json({ ...ready, status: "published" }); }),
    );
    const user = renderPage();
    const open = (await card(title)).getByRole("button", { name: `${label}: ${title}` });
    await user.click(open);
    let dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveTextContent(text);
    await user.click(within(dialog).getByRole("button", { name: cancel }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(calls).not.toHaveBeenCalled();

    await user.click(open);
    dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: label }));
    await waitFor(() => expect(calls).toHaveBeenCalledOnce());
  });

  it("gỡ công bố phải xác nhận, nói rõ sinh viên không thấy chặng nữa", async () => {
    const calls = vi.fn();
    server.use(http.post(`${STAGES}/1/unpublish`, () => { calls(); return HttpResponse.json({ ...mockAdminStages[0], status: "draft" }); }));
    const user = renderPage();
    const published = await card("Khởi động");
    expect(published.queryByRole("button", { name: /^Xoá chặng/ })).not.toBeInTheDocument();
    await user.click(published.getByRole("button", { name: "Gỡ công bố: Khởi động" }));
    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveTextContent("Sinh viên sẽ không thấy chặng này nữa");
    expect(dialog).toHaveTextContent("được mở luôn chặng kế tiếp, và công bố lại cũng không khoá chặng đó");
    expect(calls).not.toHaveBeenCalled();
    await user.click(within(dialog).getByRole("button", { name: "Xác nhận" }));
    await waitFor(() => expect(calls).toHaveBeenCalledOnce());
  });

  it("xoá chặng nháp sau khi xác nhận; backend từ chối thì chặng còn nguyên", async () => {
    server.use(http.delete(`${STAGES}/2`, () => HttpResponse.json({ error_code: "CONFLICT", message: "Không thể xoá chặng đã có sinh viên mở" }, { status: 409 }), { once: true }));
    const user = renderPage();
    await user.click((await card("Mảng và chuỗi")).getByRole("button", { name: "Xoá chặng: Mảng và chuỗi" }));
    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveTextContent("không khôi phục được");
    await user.click(within(dialog).getByRole("button", { name: "Xác nhận" }));
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Không thể xoá chặng đã có sinh viên mở"));
    expect(screen.getByText("Mảng và chuỗi")).toBeInTheDocument();

    server.use(http.get(STAGES, () => HttpResponse.json([mockAdminStages[0]])));
    await user.click(within(dialog).getByRole("button", { name: "Xác nhận" }));
    await waitFor(() => expect(screen.queryByText("Mảng và chuỗi")).not.toBeInTheDocument());
  });

  it("đổi thứ tự gửi đủ mọi chặng, khoá nút khi đang gửi và giữ focus", async () => {
    let order: unknown;
    let release = () => {};
    const gate = new Promise<void>((resolve) => { release = resolve; });
    const all = [...mockAdminStages, ready];
    server.use(
      http.get(STAGES, () => HttpResponse.json(all)),
      http.patch(`${STAGES}/reorder`, async ({ request }) => {
        ({ order } = (await request.json()) as { order: number[] });
        await gate;
        return HttpResponse.json([all[0], all[2], all[1]].map((stage, index) => ({ ...stage, position: index + 1 })));
      }),
    );
    const user = renderPage();
    const up = await screen.findByRole("button", { name: "Chuyển “Bảng băm” lên" });
    expect(screen.getByRole("button", { name: "Chuyển “Khởi động” lên" })).toHaveAttribute("aria-disabled", "true");
    await user.click(up);
    await waitFor(() => expect(order).toEqual([1, 3, 2]));
    expect(up).toHaveAttribute("aria-disabled", "true");
    expect(up).toHaveFocus();

    release();
    await waitFor(() => expect(screen.getAllByRole("heading", { level: 3 }).map((node) => node.textContent)).toEqual(["Khởi động", "Bảng băm", "Mảng và chuỗi"]));
    expect(await screen.findByText("Đã chuyển “Bảng băm” tới vị trí 2")).toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole("button", { name: "Chuyển “Bảng băm” lên" })).toHaveFocus());
  });

  describe("đổi chỗ hai chặng đang công bố", () => {
    const second: AdminStage = { ...mockAdminStages[0], stage_id: 5, position: 2, title_vi: "Sắp xếp", title_en: "Sorting" };

    async function openDialog() {
      const orders: number[][] = [];
      const all = [mockAdminStages[0], second, { ...mockAdminStages[1], position: 3 }];
      server.use(
        http.get(STAGES, () => HttpResponse.json(all)),
        http.patch(`${STAGES}/reorder`, async ({ request }) => {
          const { order } = (await request.json()) as { order: number[] };
          orders.push(order);
          return HttpResponse.json(order.map((id, index) => ({ ...all.find((stage) => stage.stage_id === id), position: index + 1 })));
        }),
      );
      const user = renderPage();
      await user.click(await screen.findByRole("button", { name: "Chuyển “Sắp xếp” lên" }));
      return { user, orders, dialog: await screen.findByRole("dialog") };
    }
    const up = () => screen.getByRole("button", { name: "Chuyển “Sắp xếp” lên" });

    it("hỏi trước; huỷ thì không gửi và focus về nút vừa bấm", async () => {
      const { user, orders, dialog } = await openDialog();
      expect(dialog).toHaveTextContent("Đổi chỗ “Sắp xếp” và “Khởi động”?");
      expect(dialog).toHaveTextContent("đảo lại cũng không khoá chặng đó");
      await user.click(within(dialog).getByRole("button", { name: "Huỷ" }));
      await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
      await waitFor(() => expect(up()).toHaveFocus());
      expect(orders).toEqual([]);
    });

    it("xác nhận thì gửi đủ danh sách và giữ focus sau khi đổi", async () => {
      const { user, orders, dialog } = await openDialog();
      await user.click(within(dialog).getByRole("button", { name: "Đổi thứ tự" }));
      await waitFor(() => expect(orders).toEqual([[5, 1, 2]]));
      expect(await screen.findByText("Đã chuyển “Sắp xếp” tới vị trí 1")).toBeInTheDocument();
      await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
      await waitFor(() => expect(up()).toHaveFocus());
    });

    it("đổi chỗ với chặng nháp thì gửi ngay, không hỏi", async () => {
      const { user, orders, dialog } = await openDialog();
      await user.click(within(dialog).getByRole("button", { name: "Huỷ" }));
      await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
      await user.click(screen.getByRole("button", { name: "Chuyển “Sắp xếp” xuống" }));
      await waitFor(() => expect(orders).toEqual([[1, 2, 5]]));
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
  });

  it("chỉ chặng công bố đầu tiên mới báo là mở chặng kế cho mọi sinh viên khi gỡ", async () => {
    server.use(http.get(STAGES, () => HttpResponse.json([
      { ...mockAdminStages[1], position: 1 }, { ...mockAdminStages[0], position: 2 }, { ...ready, status: "published" },
    ])));
    const user = renderPage();
    for (const [title, first] of [["Khởi động", true], ["Bảng băm", false]] as const) {
      await user.click((await card(title)).getByRole("button", { name: `Gỡ công bố: ${title}` }));
      const dialog = await screen.findByRole("dialog");
      expect(dialog.textContent?.includes("mọi sinh viên vào khu luyện tập đều được mở chặng kế tiếp")).toBe(first);
      await user.click(within(dialog).getByRole("button", { name: "Huỷ" }));
      await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    }
  });

  it("đổi thứ tự lỗi thì báo và tải lại danh sách", async () => {
    let calls = 0;
    server.use(
      http.get(STAGES, () => { calls += 1; return HttpResponse.json(mockAdminStages); }),
      http.patch(`${STAGES}/reorder`, () => HttpResponse.json({ error_code: "INVALID_FORMAT", message: "Thứ tự phải gồm đủ và đúng mọi chặng hiện có" }, { status: 422 })),
    );
    const user = renderPage();
    await user.click(await screen.findByRole("button", { name: "Chuyển “Khởi động” xuống" }));
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Thứ tự phải gồm đủ và đúng mọi chặng hiện có"));
    await waitFor(() => expect(calls).toBe(2));
  });

  it("tạo chặng: lỗi thì giữ tên đã nhập, thành công thì sang trang sửa", async () => {
    server.use(http.post(STAGES, () => HttpResponse.error(), { once: true }));
    const user = renderPage();
    await screen.findByText("Khởi động");
    await user.click(screen.getByRole("button", { name: "Thêm chặng" }));
    const dialog = within(await screen.findByRole("dialog"));
    await user.type(dialog.getByLabelText("Tên chặng (tiếng Việt)"), "Bảng băm");
    await user.type(dialog.getByLabelText("Tên chặng (tiếng Anh)"), "Hash tables");
    await user.click(dialog.getByRole("button", { name: "Thêm chặng" }));
    await waitFor(() => expect(toast.error).toHaveBeenCalled());
    expect(dialog.getByLabelText("Tên chặng (tiếng Việt)")).toHaveValue("Bảng băm");
    await user.click(dialog.getByRole("button", { name: "Thêm chặng" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/admin/roadmap/3"));
    // Đang chuyển trang: bấm nữa không được tạo trùng.
    expect(dialog.getByRole("button", { name: "Đang xử lý..." })).toBeDisabled();
  });

  it("chưa có chặng nào thì hiện hướng dẫn", async () => {
    server.use(http.get(STAGES, () => HttpResponse.json([])));
    renderPage();
    expect(await screen.findByText("Lộ trình chưa có chặng nào")).toBeInTheDocument();
  });
});
