/** Bài ngân hàng của Admin: bật/tắt luyện tập, chấm lại, và không làm mất nội dung đang sửa. */
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";

import { AdminBankProblemDetail } from "./admin-bank-problem-detail";
import type { AdminProblem } from "@/lib/types/admin";
import { useAdminStages } from "@/lib/hooks/use-admin-roadmap";
import { mockAdminStages } from "@/test/fixtures/practice";
import { server } from "@/test/mocks/server";
import { renderWithProviders } from "@/test/utils/render";

const toast = vi.hoisted(() => ({ error: vi.fn(), success: vi.fn(), info: vi.fn() }));
vi.mock("sonner", () => ({ toast }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));

const URL_PROBLEM = "http://localhost:8000/problems/5";
const REJUDGE = "http://localhost:8000/admin/practice/problems/5/rejudge";
const base: AdminProblem = {
  id: 5, lesson_id: null, course_id: null, code: "P5", title: "Tổng mảng",
  signature: { function_name: "total", params: [{ name: "nums", type: "int[]" }], return_type: "int" },
  function_name: "total", tags: [], description: "Đề cũ", constraints: "n > 0", level: "easy", hint: null, complexity: null,
  time_limit_seconds: 1, total_number_testcase: 10, start_datetime: "2026-01-01T00:00:00+07:00", end_datetime: "2027-01-01T00:00:00+07:00",
  starter_code: "", starter_codes: { python: "" }, supported_languages: ["python"], practice_enabled: true, in_roadmap: false,
  testcases: Array.from({ length: 10 }, (_, index) => ({
    id: index + 1, input: [[index]], expected_output: index, is_sample: index < 3, input_type: "json_args" as const, expected_output_type: "json" as const,
  })),
};

/** Backend giả có lưu thay đổi; `patches` là các body PATCH đã nhận. */
function mockProblem(initial: Partial<AdminProblem> = {}) {
  const state = { problem: { ...base, ...initial }, patches: [] as Record<string, unknown>[], gets: 0, failGet: false };
  server.use(
    http.get(URL_PROBLEM, () => {
      state.gets += 1;
      return state.failGet ? HttpResponse.json({}, { status: 500 }) : HttpResponse.json(state.problem);
    }),
    http.patch(URL_PROBLEM, async ({ request }) => {
      const body = (await request.json()) as Record<string, unknown>;
      state.patches.push(body);
      state.problem = { ...state.problem, ...body };
      return HttpResponse.json(state.problem);
    }),
    http.post(`${URL_PROBLEM}/testcases`, async ({ request }) => {
      const testcase = { id: 100, ...((await request.json()) as object) } as AdminProblem["testcases"][number];
      const testcases = [...state.problem.testcases, testcase];
      state.problem = { ...state.problem, testcases, total_number_testcase: testcases.length };
      return HttpResponse.json(state.problem);
    }),
    http.post("http://localhost:8000/problems/signature/preview", () => HttpResponse.json({ starter_codes: {}, supported_languages: ["python"] })),
  );
  return state;
}
function renderPage() {
  renderWithProviders(<AdminBankProblemDetail id={5} />);
  return userEvent.setup();
}
const title = () => screen.getByDisplayValue(/Tổng mảng/);

beforeEach(() => vi.clearAllMocks());

describe("nội dung đang sửa", () => {
  it.each([["đề có chữ ký", {}], ["đề cũ", { signature: null, supported_languages: [] }]])(
    "tắt luyện tập không làm mất nội dung (%s)",
    async (_, initial) => {
      const state = mockProblem(initial);
      const user = renderPage();
      await user.type(await screen.findByDisplayValue("Tổng mảng"), " (nháp)");
      await user.click(screen.getByRole("button", { name: "Tắt luyện tập" }));
      expect(await screen.findByRole("button", { name: "Bật luyện tập" })).toBeInTheDocument();
      await waitFor(() => expect(state.gets).toBeGreaterThan(1));
      expect(title()).toHaveValue("Tổng mảng (nháp)");
    },
  );

  it("lần tải lại ngầm bị lỗi cũng không làm mất nội dung", async () => {
    const state = mockProblem();
    const user = renderPage();
    await user.type(await screen.findByDisplayValue("Tổng mảng"), " (nháp)");
    state.failGet = true;
    await user.click(screen.getByRole("button", { name: "Tắt luyện tập" }));
    await waitFor(() => expect(state.gets).toBeGreaterThan(1));
    expect(await screen.findByRole("button", { name: "Bật luyện tập" })).toBeInTheDocument();
    expect(title()).toHaveValue("Tổng mảng (nháp)");
  });

  it("chấm lại không làm mất nội dung", async () => {
    mockProblem();
    const user = renderPage();
    await user.type(await screen.findByDisplayValue("Tổng mảng"), " (nháp)");
    await user.click(screen.getByRole("button", { name: "Chấm lại bài chưa đạt" }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Xác nhận" }));
    await waitFor(() => expect(toast.success).toHaveBeenCalled());
    expect(title()).toHaveValue("Tổng mảng (nháp)");
  });

  it("lưu sau khi bài đã đổi ở server chỉ gửi field mình sửa, không ghi đè phần còn lại", async () => {
    const state = mockProblem();
    const user = renderPage();
    await user.type(await screen.findByDisplayValue("Tổng mảng"), " 2");
    // Trong lúc đó mô tả và testcase đổi ở nơi khác.
    state.problem = {
      ...state.problem, description: "Đề mới",
      testcases: state.problem.testcases.map((testcase) => ({ ...testcase, expected_output: 99 })),
    };
    await user.click(screen.getByRole("button", { name: "Tắt luyện tập" }));
    expect(await screen.findByText("Đề mới")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Lưu bài tập" }));
    await waitFor(() => expect(state.patches).toEqual([{ practice_enabled: false }, { title: "Tổng mảng 2" }]));
    // Lưu xong thì form theo bản mới nhất của server.
    expect(await screen.findByDisplayValue("Đề mới")).toBeInTheDocument();
    expect(title()).toHaveValue("Tổng mảng 2");
  });
});

describe("testcase đổi trong lúc đang sửa", () => {
  async function addTestcase(user: ReturnType<typeof userEvent.setup>) {
    await user.click(screen.getByRole("button", { name: "Thêm testcase" }));
    await user.click(await screen.findByRole("button", { name: "Lưu testcase" }));
    await screen.findByText("Testcase (10)");
  }
  const nine = { testcases: base.testcases.slice(0, 9), total_number_testcase: 9 };

  it("sửa tên, thêm testcase thứ 10 rồi lưu: chỉ gửi tên", async () => {
    const state = mockProblem(nine);
    const user = renderPage();
    await user.type(await screen.findByDisplayValue("Tổng mảng"), " 2");
    await addTestcase(user);
    await user.click(screen.getByRole("button", { name: "Lưu bài tập" }));
    await waitFor(() => expect(state.patches).toEqual([{ title: "Tổng mảng 2" }]));
  });

  it("mới bấm vào form, thêm testcase, sửa tên rồi lưu: chỉ gửi tên", async () => {
    const state = mockProblem(nine);
    const user = renderPage();
    await user.click(await screen.findByDisplayValue("Tổng mảng"));
    await addTestcase(user);
    await user.type(title(), " 2");
    await user.click(screen.getByRole("button", { name: "Lưu bài tập" }));
    await waitFor(() => expect(state.patches).toEqual([{ title: "Tổng mảng 2" }]));
  });
});

describe("KeepDraft", () => {
  // `fireEvent` không đưa focus vào nút, giống Safari: phải giữ được chỉ nhờ click hoặc change.
  it.each([
    ["tag", () => fireEvent.click(screen.getByRole("button", { name: "Mảng" })), () => expect(screen.getByRole("button", { name: "Mảng" })).toHaveAttribute("aria-pressed", "true")],
    ["thêm tham số", () => fireEvent.click(screen.getByRole("button", { name: "Thêm tham số" })), () => expect(screen.getByDisplayValue("arg2")).toBeInTheDocument()],
    ["kiểu trả về", () => fireEvent.change(screen.getByLabelText("Kiểu trả về"), { target: { value: "string" } }), () => expect(screen.getByLabelText("Kiểu trả về")).toHaveValue("string")],
  ])("giữ thay đổi ở %s khi bài được tải lại", async (_, change, check) => {
    const state = mockProblem();
    renderPage();
    await screen.findByRole("button", { name: "Mảng" });
    change();
    check();
    fireEvent.click(screen.getByRole("button", { name: "Tắt luyện tập" }));
    await screen.findByRole("button", { name: "Bật luyện tập" });
    await waitFor(() => expect(state.gets).toBeGreaterThan(1));
    check();
  });

  it.each([["đề có chữ ký", {}, "Lưu bài tập"], ["đề cũ", { signature: null, supported_languages: [] }, "Lưu nội dung đề"]])(
    "lưu khi không có thay đổi thì form theo lại dữ liệu mới (%s)",
    async (_, initial, save) => {
      const state = mockProblem(initial);
      const user = renderPage();
      await user.click(await screen.findByDisplayValue("Tổng mảng"));
      state.problem = { ...state.problem, constraints: "n > 5" };
      await user.click(screen.getByRole("button", { name: "Tắt luyện tập" }));
      await screen.findByText("n > 5");
      expect(screen.getByDisplayValue("n > 0")).toBeInTheDocument();
      await user.click(screen.getByRole("button", { name: save }));
      expect(await screen.findByDisplayValue("n > 5")).toBeInTheDocument();
      expect(state.patches).toEqual([{ practice_enabled: false }]);
    },
  );
});

it("lưu bài thì lộ trình cũng được làm mới", async () => {
  const calls = vi.fn();
  mockProblem();
  server.use(http.get("http://localhost:8000/admin/roadmap/stages", () => { calls(); return HttpResponse.json(mockAdminStages); }));
  function Page() {
    useAdminStages();
    return <AdminBankProblemDetail id={5} />;
  }
  renderWithProviders(<Page />);
  const user = userEvent.setup();
  await user.type(await screen.findByDisplayValue("Tổng mảng"), " 2");
  expect(calls).toHaveBeenCalledOnce();
  await user.click(screen.getByRole("button", { name: "Lưu bài tập" }));
  await waitFor(() => expect(calls).toHaveBeenCalledTimes(2));
});

describe("khu luyện tập", () => {
  it("bài ở chặng công bố thì không tắt được và nói lý do", async () => {
    mockProblem({ in_roadmap: true });
    renderPage();
    expect(await screen.findByRole("button", { name: "Tắt luyện tập" })).toBeDisabled();
    expect(screen.getByText(/đang ở chặng đã công bố nên không tắt được/)).toBeInTheDocument();
  });

  it("bật/tắt lỗi thì hiện message backend và giữ trạng thái cũ", async () => {
    mockProblem();
    server.use(http.patch(URL_PROBLEM, () => HttpResponse.json({ error_code: "CONFLICT", message: "Bài đang nằm trong chặng đã công bố, không thể tắt luyện tập" }, { status: 409 })));
    const user = renderPage();
    await user.click(await screen.findByRole("button", { name: "Tắt luyện tập" }));
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Bài đang nằm trong chặng đã công bố, không thể tắt luyện tập"));
    expect(screen.getByRole("button", { name: "Tắt luyện tập" })).toBeEnabled();
  });

  it.each([[7, "Đã đưa 7 bài nộp vào hàng đợi chấm lại"], [0, "Đã đưa 0 bài nộp vào hàng đợi: không có bài nào cần chấm lại"]])(
    "chấm lại phải xác nhận rồi báo số bài (%i)",
    async (queued, message) => {
      const calls = vi.fn();
      mockProblem();
      server.use(http.post(REJUDGE, () => { calls(); return HttpResponse.json({ queued }); }));
      const user = renderPage();
      await user.click(await screen.findByRole("button", { name: "Chấm lại bài chưa đạt" }));
      const dialog = await screen.findByRole("dialog");
      expect(dialog).toHaveTextContent("có thể phải chờ lâu hơn");
      expect(calls).not.toHaveBeenCalled();
      await user.click(within(dialog).getByRole("button", { name: "Xác nhận" }));
      await waitFor(() => expect(toast.success).toHaveBeenCalledWith(message));
    },
  );

  it("bản sao trong buổi học không có phần luyện tập", async () => {
    mockProblem({ lesson_id: 1, course_id: "CS101" });
    renderPage();
    await screen.findByText("Đề cũ");
    expect(screen.queryByText("Khu luyện tập")).not.toBeInTheDocument();
  });
});
