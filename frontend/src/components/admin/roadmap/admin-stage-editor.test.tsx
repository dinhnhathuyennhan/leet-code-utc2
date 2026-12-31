/** Trang sửa chặng: không mất nội dung đang sửa, gửi đúng dữ liệu, chọn bài, điều kiện công bố. */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient } from "@tanstack/react-query";
import { http, HttpResponse } from "msw";

import { AdminStageEditor } from "./admin-stage-editor";
import type { ProblemListItem } from "@/lib/api/endpoints/problems";
import { adminRoadmapKeys } from "@/lib/hooks/use-admin-roadmap";
import type { AdminStage } from "@/lib/types/practice";
import { mockAdminStages } from "@/test/fixtures/practice";
import { ALL_LANGUAGES } from "@/test/fixtures/problems";
import { server } from "@/test/mocks/server";
import { renderWithProviders } from "@/test/utils/render";

const toast = vi.hoisted(() => ({ error: vi.fn(), success: vi.fn(), info: vi.fn() }));
vi.mock("sonner", () => ({ toast }));

const API = "http://localhost:8000";
const STAGES = `${API}/admin/roadmap/stages`;
const TITLE = "Tên chặng (tiếng Việt)";
const READING = "Bài đọc (tiếng Việt)";
const [published, draft] = mockAdminStages;

function bankItem(id: number, overrides: Partial<ProblemListItem> = {}): ProblemListItem {
  return { id, code: null, title: `Bài ${id}`, level: "easy", lesson_id: null, total_number_testcase: 10, tags: [], supported_languages: ALL_LANGUAGES, practice_enabled: true, in_roadmap: false, ...overrides };
}
function renderEditor(id: number) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  renderWithProviders(<AdminStageEditor id={id} />, { queryClient });
  return { user: userEvent.setup(), queryClient };
}
const group = (name: string) => within(screen.getByRole("group", { name }));
const titlesIn = (name: string) => group(name).queryAllByRole("link").map((link) => link.textContent);

beforeEach(() => vi.clearAllMocks());
afterEach(() => vi.restoreAllMocks());

describe("thông tin và bài đọc", () => {
  it("chỉ gửi field đã đổi và xem trước được markdown", async () => {
    let body: unknown;
    server.use(http.patch(`${STAGES}/2`, async ({ request }) => {
      body = await request.json();
      return HttpResponse.json({ ...draft, ...(body as object) });
    }));
    const { user } = renderEditor(2);
    const reading = await screen.findByLabelText(READING);
    expect(screen.getByRole("button", { name: "Lưu thông tin" })).toBeDisabled();
    await user.type(reading, "## Khi nào dùng");
    await user.click(screen.getByRole("button", { name: `Xem trước: ${READING}` }));
    expect(screen.getByRole("heading", { name: "Khi nào dùng" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: `Soạn tiếp: ${READING}` }));
    expect(screen.getByLabelText(READING)).toHaveValue("## Khi nào dùng");
    await user.click(screen.getByRole("button", { name: "Lưu thông tin" }));
    await waitFor(() => expect(body).toEqual({ reading_vi: "## Khi nào dùng" }));
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith("Đã lưu thông tin chặng"));
  });

  it.each([
    ["409", () => HttpResponse.json({ error_code: "CONFLICT", message: "Lý do từ backend" }, { status: 409 }), "Lý do từ backend"],
    ["mất mạng", () => HttpResponse.error(), expect.any(String)],
  ])("lưu lỗi (%s) thì báo lỗi và giữ nội dung đang sửa", async (_, response, message) => {
    server.use(http.patch(`${STAGES}/2`, response));
    const { user } = renderEditor(2);
    await user.type(await screen.findByLabelText(READING), "Nháp");
    await user.click(screen.getByRole("button", { name: "Lưu thông tin" }));
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith(message));
    expect(screen.getByLabelText(READING)).toHaveValue("Nháp");
    expect(screen.getByRole("button", { name: "Lưu thông tin" })).toBeEnabled();
  });

  it("danh sách tải lại ngầm không ghi đè chỗ đang sửa, chỗ chưa đụng thì cập nhật", async () => {
    const { user, queryClient } = renderEditor(2);
    await user.type(await screen.findByLabelText(READING), "Nháp");
    act(() => {
      queryClient.setQueryData<AdminStage[]>(adminRoadmapKeys.stages(), [published, { ...draft, title_vi: "Tên từ Admin khác", reading_vi: "Bản khác" }]);
    });
    await waitFor(() => expect(screen.getByLabelText(TITLE)).toHaveValue("Tên từ Admin khác"));
    expect(screen.getByLabelText(READING)).toHaveValue("Nháp");
  });

  it("chặng bị Admin khác xoá trong lúc sửa thì vẫn giữ nội dung và cảnh báo", async () => {
    const { user, queryClient } = renderEditor(2);
    await user.type(await screen.findByLabelText(READING), "Nháp");
    act(() => { queryClient.setQueryData<AdminStage[]>(adminRoadmapKeys.stages(), [published]); });
    expect(await screen.findByRole("alert")).toHaveTextContent("không còn trên hệ thống");
    expect(screen.getByLabelText(READING)).toHaveValue("Nháp");
  });

  it("chặng công bố bị xoá bài đọc: hiện lý do, không cho lưu", async () => {
    const { user } = renderEditor(1);
    await user.clear(await screen.findByLabelText(READING));
    expect(screen.getByText("Thiếu bài đọc tiếng Việt")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Lưu thông tin" })).toBeDisabled();
  });

  it("còn thay đổi chưa lưu thì khoá công bố và hỏi lại khi bấm link rời trang", async () => {
    server.use(http.get(STAGES, () => HttpResponse.json([{ ...published, status: "draft" }])));
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    const { user } = renderEditor(1);
    const back = await screen.findByRole("link", { name: "Quay lại lộ trình" });
    expect(await screen.findByRole("button", { name: "Công bố: Khởi động" })).toBeEnabled();

    await user.type(screen.getByLabelText(TITLE), " 2");
    expect(screen.getByRole("button", { name: "Công bố: Khởi động" })).toBeDisabled();
    expect(fireEvent.click(back)).toBe(false);
    expect(confirm).toHaveBeenCalledOnce();
    expect(fireEvent(window, new Event("beforeunload", { cancelable: true }))).toBe(false);

    // Trả lại như cũ thì không hỏi nữa.
    await user.type(screen.getByLabelText(TITLE), "{Backspace}{Backspace}");
    expect(fireEvent(window, new Event("beforeunload", { cancelable: true }))).toBe(true);
  });

  it("không có chặng thì báo không tìm thấy", async () => {
    renderEditor(99);
    expect(await screen.findByText("Không tìm thấy chặng")).toBeInTheDocument();
  });
});

describe("bài trong chặng", () => {
  it("đổi thứ tự, đổi nhóm rồi lưu: gửi đủ danh sách theo thứ tự đang hiện, giữ focus", async () => {
    let body: unknown;
    server.use(http.put(`${STAGES}/1/items`, async ({ request }) => {
      body = await request.json();
      return HttpResponse.json(published);
    }));
    server.use(http.get(STAGES, () => HttpResponse.json([{ ...published, status: "draft" }])));
    const { user } = renderEditor(1);
    await user.click(await screen.findByRole("button", { name: "Chuyển “Bài 103” lên" }));
    expect(titlesIn("Luyện tay")).toEqual(["Bài 101", "Bài 103", "Bài 102"]);
    expect(screen.getByRole("button", { name: "Chuyển “Bài 103” lên" })).toHaveFocus();

    await user.selectOptions(screen.getByLabelText("Nhóm của bài “Bài 101”"), "challenge");
    expect(titlesIn("Thử thách")).toEqual(["Bài 101"]);
    expect(screen.getByLabelText("Nhóm của bài “Bài 101”")).toHaveFocus();

    await user.click(screen.getByRole("button", { name: "Lưu danh sách bài" }));
    await waitFor(() => expect(body).toEqual({
      items: [
        { problem_id: 103, section: "practice" }, { problem_id: 102, section: "practice" },
        { problem_id: 104, section: "apply" }, { problem_id: 105, section: "apply" }, { problem_id: 106, section: "apply" },
        { problem_id: 101, section: "challenge" },
      ],
    }));
  });

  it("chặng công bố: bỏ bài xuống dưới mức tối thiểu thì hiện lý do đã dịch và không gửi", async () => {
    const { user } = renderEditor(1);
    await user.click(await screen.findByRole("button", { name: "Bỏ “Bài 106” khỏi chặng" }));
    expect(screen.getByText("Cần thêm bài Vận dụng: có 2/3")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Lưu danh sách bài" })).toBeDisabled();
  });

  it("bỏ một bài thì focus về nút thêm bài của nhóm đó", async () => {
    const { user } = renderEditor(1);
    await user.click(await screen.findByRole("button", { name: "Bỏ “Bài 105” khỏi chặng" }));
    expect(titlesIn("Vận dụng")).toEqual(["Bài 104", "Bài 106"]);
    expect(screen.getByRole("button", { name: "Thêm bài Vận dụng" })).toHaveFocus();
  });

  it("409 khác khi lưu bài: hiện message backend, giữ danh sách đang sửa", async () => {
    server.use(http.put(`${STAGES}/1/items`, () => HttpResponse.json({ error_code: "CONFLICT", message: "Mỗi bài chỉ thuộc một chặng" }, { status: 409 })));
    const { user } = renderEditor(1);
    await user.click(await screen.findByRole("button", { name: "Chuyển “Bài 101” xuống" }));
    await user.click(screen.getByRole("button", { name: "Lưu danh sách bài" }));
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Mỗi bài chỉ thuộc một chặng"));
    expect(titlesIn("Luyện tay")).toEqual(["Bài 102", "Bài 101", "Bài 103"]);
  });

  it("bộ chọn: khoá bài không dùng được kèm lý do, thêm và bỏ được bài hợp lệ", async () => {
    let params = new URLSearchParams();
    server.use(http.get(`${API}/problems`, ({ request }) => {
      params = new URL(request.url).searchParams;
      const items = [
        bankItem(101), bankItem(201, { practice_enabled: false }), bankItem(301, { practice_enabled: false }),
        bankItem(302, { total_number_testcase: 0 }), bankItem(303), bankItem(304, { supported_languages: [] }),
      ];
      return HttpResponse.json({ items, total: items.length, page: 1, page_size: 20 });
    }));
    const { user } = renderEditor(2);
    await user.click(await screen.findByRole("button", { name: "Thêm bài Vận dụng" }));
    const dialog = within(await screen.findByRole("dialog"));
    const option = (name: string) => dialog.getByText(name).closest("button")!;
    await dialog.findByText("Bài 303");
    expect(params.get("bank_only")).toBe("true");
    for (const [name, reason] of [
      ["Bài 101", "Đang ở chặng “Khởi động”"], ["Bài 201", "Đã có trong nhóm Luyện tay"],
      ["Bài 301", "Đang tắt luyện tập"], ["Bài 302", "Chưa có testcase"], ["Bài 304", "Cần import lại"],
    ]) {
      expect(option(name)).toBeDisabled();
      expect(option(name)).toHaveTextContent(new RegExp(reason, "i"));
    }
    await user.click(option("Bài 303"));
    expect(option("Bài 303")).toHaveAttribute("aria-pressed", "true");
    await user.click(option("Bài 303"));
    expect(option("Bài 303")).toHaveAttribute("aria-pressed", "false");
    await user.click(option("Bài 303"));
    await user.click(dialog.getByRole("button", { name: "Xong" }));
    await waitFor(() => expect(titlesIn("Vận dụng")).toEqual(["Bài 303"]));
    expect(screen.getByRole("button", { name: "Lưu danh sách bài" })).toBeEnabled();
  });
});

describe("hai phần lưu riêng", () => {
  const ITEMS = "Lưu danh sách bài";
  const INFO = "Lưu thông tin";
  const swapped = ["Bài 102", "Bài 101", "Bài 103"];

  it("lưu thông tin không làm mất danh sách bài đang sửa", async () => {
    const { user } = renderEditor(1);
    await user.click(await screen.findByRole("button", { name: "Chuyển “Bài 101” xuống" }));
    await user.type(screen.getByLabelText(TITLE), " 2");
    await user.click(screen.getByRole("button", { name: INFO }));
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith("Đã lưu thông tin chặng"));
    expect(titlesIn("Luyện tay")).toEqual(swapped);
    expect(screen.getByRole("button", { name: ITEMS })).toBeEnabled();
  });

  it("lưu danh sách bài không làm mất thông tin đang sửa", async () => {
    const { user } = renderEditor(1);
    await user.type(await screen.findByLabelText(READING), " nháp");
    await user.click(screen.getByRole("button", { name: "Chuyển “Bài 101” xuống" }));
    await user.click(screen.getByRole("button", { name: ITEMS }));
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith("Đã lưu danh sách bài"));
    expect(screen.getByLabelText(READING)).toHaveValue("## Bài đọc nháp");
    expect(screen.getByRole("button", { name: INFO })).toBeEnabled();
  });

  it("tải lại ngầm giữ danh sách bài đang sửa, chỉ cập nhật tình trạng bài", async () => {
    const { user, queryClient } = renderEditor(1);
    await user.click(await screen.findByRole("button", { name: "Chuyển “Bài 101” xuống" }));
    act(() => {
      queryClient.setQueryData<AdminStage[]>(adminRoadmapKeys.stages(), [
        { ...published, items: published.items.map((item) => (item.problem_id === 103 ? { ...item, practice_enabled: false } : item)) },
        draft,
      ]);
    });
    expect(await screen.findByText("Đang tắt luyện tập")).toBeInTheDocument();
    expect(titlesIn("Luyện tay")).toEqual(swapped);
  });
});

describe("rời trang", () => {
  /** Link giả trong trang; trả về `true` nếu cú bấm không bị chặn. */
  function clickLink(href: string, init: MouseEventInit = {}) {
    const link = document.createElement("a");
    link.href = href;
    // Chỉ xem có bị chặn hay không, không để jsdom điều hướng thật.
    let reached = false;
    link.addEventListener("click", (event) => { reached = !event.defaultPrevented; event.preventDefault(); });
    document.body.append(link);
    fireEvent.click(link, init);
    link.remove();
    return reached;
  }

  it("tính cả danh sách bài; đồng ý thì đi, Ctrl+click và link ngoài không bị hỏi", async () => {
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    const { user } = renderEditor(1);
    const down = await screen.findByRole("button", { name: "Chuyển “Bài 101” xuống" });
    expect(clickLink("/admin/courses")).toBe(true);
    expect(confirm).not.toHaveBeenCalled();

    await user.click(down);
    expect(clickLink("/admin/courses")).toBe(false);
    expect(confirm).toHaveBeenCalledOnce();

    confirm.mockClear().mockReturnValue(true);
    expect(clickLink("/admin/courses", { ctrlKey: true })).toBe(true);
    expect(clickLink("https://example.com/docs")).toBe(true);
    expect(confirm).not.toHaveBeenCalled();
    expect(clickLink("/admin/courses")).toBe(true);
    expect(confirm).toHaveBeenCalledOnce();
  });
});

it("bộ chọn gửi mức độ và tag đang lọc", async () => {
  let params = new URLSearchParams();
  server.use(http.get(`${API}/problems`, ({ request }) => {
    params = new URL(request.url).searchParams;
    return HttpResponse.json({ items: [bankItem(303)], total: 1, page: 1, page_size: 20 });
  }));
  const { user } = renderEditor(2);
  await user.click(await screen.findByRole("button", { name: "Thêm bài Vận dụng" }));
  await screen.findByText("Bài 303");
  await user.click(screen.getByRole("combobox", { name: "Lọc mức độ" }));
  await user.click(await screen.findByRole("option", { name: "Khó" }));
  await user.click(screen.getByRole("combobox", { name: "Lọc theo tag" }));
  await user.click(await screen.findByRole("option", { name: "Mảng" }));
  await waitFor(() => {
    expect(params.get("level")).toBe("hard");
    expect(params.getAll("tag")).toEqual(["array"]);
  });
});
