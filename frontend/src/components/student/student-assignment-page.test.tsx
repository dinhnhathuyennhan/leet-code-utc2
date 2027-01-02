/**
 * Test trang làm bài của sinh viên: `/student/classes/[id]/assignments/[assignmentId]`.
 *
 * Gọi API thật qua axios + MSW (không mock hook) để kiểm tra cả đường đi:
 * tải đề → soạn code → "Chạy thử" (chỉ chạy test mẫu) → nộp bài → poll kết
 * quả chấm nền → hiển thị kết quả và nút AI review.
 */
import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient } from "@tanstack/react-query";
import { http, HttpResponse } from "msw";

import StudentAssignmentDetailPage from "@/app/(dashboard)/student/classes/[id]/assignments/[assignmentId]/page";
import { server } from "@/test/mocks/server";
import { renderWithProviders } from "@/test/utils/render";
import { resetLocaleStore } from "@/lib/i18n";

vi.mock("next/navigation", () => ({
  useParams: () => ({ id: "CS101", assignmentId: "5" }),
  usePathname: () => "/student/classes/CS101/assignments/5",
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn(), prefetch: vi.fn() }),
}));

const toast = vi.hoisted(() => ({ error: vi.fn(), success: vi.fn() }));
vi.mock("sonner", () => ({ toast }));

const API = "http://localhost:8000";
const PROBLEM_URL = `${API}/courses/CS101/lessons/11/problems/5`;
const STARTER = "def two_sum(nums, target):\n    pass\n";
const SOLUTION = "def two_sum(nums, target):\n    return [0, 1]\n";

const COURSE = {
  course_id: "CS101",
  course_name: "Nhập môn lập trình",
  avt_link: null,
  created_by: "teacher-uuid",
  teacher_name: "Giảng viên A",
  term: "2026-2027 - HK1",
  start_date: "2026-09-01",
  end_date: "2027-01-31",
  total_number_student: 1,
  sessions: [
    {
      id: 11,
      order: 1,
      title: "Buổi 1",
      status: "open",
      opens_at: null,
      deadline: "2026-12-31T23:59:00+07:00",
      participant_count: null,
      problems: [
        {
          id: 5, order: 1, title: "Two Sum", report: "TWO_SUM", level: "easy",
          time_limit_seconds: 2, total_number_testcase: 4, submitted_count: 0, accepted_rate: 0,
        },
      ],
    },
  ],
};

const PROBLEM = {
  id: 5,
  lesson_id: 11,
  course_id: "CS101",
  code: "TWO_SUM",
  title: "Two Sum",
  signature: {
    function_name: "two_sum",
    params: [{ name: "nums", type: "int[]" }, { name: "target", type: "int" }],
    return_type: "int[]",
  },
  function_name: "two_sum",
  tags: [{ slug: "array", name_vi: "Mảng", name_en: "Array" }],
  description: "Trả về chỉ số hai phần tử có tổng bằng target.",
  constraints: "2 <= n <= 10^4",
  level: "easy",
  hint: null,
  complexity: null,
  time_limit_seconds: 2,
  total_number_testcase: 4,
  start_datetime: "2026-09-01T00:00:00+07:00",
  end_datetime: "2026-12-31T23:59:00+07:00",
  starter_code: STARTER,
  starter_codes: { python: STARTER, javascript: "var two_sum = function(nums, target) {\n    \n};\n" },
  supported_languages: ["python", "javascript"],
  testcases: [
    { id: 1, input: [[2, 7, 11, 15], 9], expected_output: [0, 1], is_sample: true },
    { id: 2, input: [[3, 2, 4], 6], expected_output: [1, 2], is_sample: true },
    { id: 3, input: [[9, 9, 9], 18], expected_output: [0, 1], is_sample: false },
  ],
};

type Json = Record<string, unknown>;

/** Dựng API giả; trả về danh sách request đã gửi để kiểm tra. */
function mockApi({
  course = COURSE,
  problem = PROBLEM as Json,
  run = { status: "accepted", compile_output: null, cases: [] } as Json,
  submit = () => HttpResponse.json({ submission_id: 42, status: "pending" }, { status: 202 }),
  results = [{ status: "accepted", passed_count: 4 }] as Json[],
}: {
  course?: Json;
  problem?: Json;
  run?: Json;
  submit?: () => Response;
  results?: Json[];
} = {}) {
  const calls: { method: string; url: string; body?: unknown }[] = [];
  let poll = 0;
  server.use(
    http.get(`${API}/courses/CS101`, () => HttpResponse.json(course)),
    http.get(PROBLEM_URL, () => HttpResponse.json(problem)),
    http.post(`${PROBLEM_URL}/run`, async ({ request }) => {
      calls.push({ method: "run", url: request.url, body: await request.json() });
      return HttpResponse.json(run);
    }),
    http.post(`${PROBLEM_URL}/submissions`, async ({ request }) => {
      calls.push({ method: "submit", url: request.url, body: await request.json() });
      return submit();
    }),
    http.get(`${API}/submissions/42/result`, () => {
      const result = results[Math.min(poll, results.length - 1)];
      poll += 1;
      return HttpResponse.json({
        submission_id: 42, total_testcases: 4, compile_output: null, passed_count: 0, ...result,
      });
    }),
    http.get(`${API}/ai/review/42/usage`, () => HttpResponse.json({ limit: 3, used: 0, remaining: 3 })),
  );
  return calls;
}

const editor = () => screen.getByLabelText("Mã nguồn bài nộp");
const checkButton = () => screen.getByRole("button", { name: /Chạy thử/ });
const submitButton = () => screen.getByRole("button", { name: /Nộp bài/ });

async function renderPage() {
  const user = userEvent.setup();
  renderWithProviders(<StudentAssignmentDetailPage />);
  await screen.findByText(PROBLEM.description);
  return user;
}

/** Dán code thay vì gõ từng ký tự: `user.type` chậm, dễ vượt timeout 5s khi CI tải nặng. */
async function replaceCode(user: ReturnType<typeof userEvent.setup>, code: string) {
  await user.clear(editor());
  if (code) await user.paste(code);
}

beforeEach(() => {
  window.localStorage.clear();
  resetLocaleStore();
  toast.error.mockReset();
  toast.success.mockReset();
});

describe("StudentAssignmentDetailPage — đề bài", () => {
  it("hiển thị đề, nạp mã mẫu và chỉ hiện testcase mẫu", async () => {
    mockApi();
    await renderPage();

    expect(screen.getByRole("heading", { name: /TWO_SUM: Two Sum/ })).toBeInTheDocument();
    expect(editor()).toHaveValue(STARTER);
    expect(screen.getByText("Test #1")).toBeInTheDocument();
    expect(screen.getByText("Test #2")).toBeInTheDocument();
    expect(screen.queryByText("Test #3")).not.toBeInTheDocument();
    expect(screen.queryByText(/\[9,9,9\]/)).not.toBeInTheDocument();
    expect(screen.getByText("Mảng")).toBeInTheDocument();
  });

  it("đổi ngôn ngữ thì nạp mã khởi tạo sinh từ chữ ký của ngôn ngữ đó", async () => {
    mockApi();
    const user = await renderPage();

    const select = screen.getByRole("combobox", { name: "Ngôn ngữ lập trình" });
    await user.selectOptions(select, "javascript");

    expect(editor()).toHaveValue(PROBLEM.starter_codes.javascript);
    // Chỉ hiện ngôn ngữ chữ ký của đề hỗ trợ
    expect(Array.from(select.querySelectorAll("option")).map((option) => option.value)).not.toContain("java");
  });

  it("đề cũ chưa có chữ ký: báo cần cập nhật và khoá chạy/nộp", async () => {
    mockApi({
      problem: { ...PROBLEM, signature: null, function_name: null, supported_languages: [], starter_code: "", starter_codes: {} },
    });
    await renderPage();

    expect(screen.getByRole("alert")).toHaveTextContent("chưa được cập nhật sang định dạng chấm mới");
    expect(checkButton()).toBeDisabled();
    expect(submitButton()).toBeDisabled();
  });

  it("báo không tìm thấy khi bài không thuộc buổi học nào của lớp", async () => {
    mockApi({ course: { ...COURSE, sessions: [] } });
    renderWithProviders(<StudentAssignmentDetailPage />);

    expect(await screen.findByText("Không tìm thấy bài tập")).toBeInTheDocument();
  });
});

describe("StudentAssignmentDetailPage — kiểm tra đáp án", () => {
  it("chạy test mẫu với code và ngôn ngữ đang chọn, không tạo bài nộp", async () => {
    const calls = mockApi({
      run: {
        status: "wrong_answer",
        compile_output: null,
        cases: [
          { index: 0, status: "accepted", input: [[2, 7, 11, 15], 9], expected_output: [0, 1],
            actual_output: [0, 1], stderr: null, time: 0.01 },
          { index: 1, status: "wrong_answer", input: [[3, 2, 4], 6], expected_output: [1, 2],
            actual_output: [0, 1], stderr: null, time: 0.01 },
        ],
      },
    });
    const user = await renderPage();
    await replaceCode(user, SOLUTION);

    await user.click(checkButton());

    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0]).toMatchObject({ method: "run", body: { language: "python", code: SOLUTION } });
    expect(await screen.findByText(/1\s*\/\s*2/)).toBeInTheDocument();
    expect(screen.queryByText("Kết quả bài nộp")).not.toBeInTheDocument();
  });

  it("code rỗng thì không gọi API", async () => {
    const calls = mockApi();
    const user = await renderPage();
    await replaceCode(user, "");

    await user.click(checkButton());
    await user.click(submitButton());

    expect(toast.error).toHaveBeenCalledWith("Vui lòng nhập mã nguồn trước khi nộp bài.");
    expect(toast.error).toHaveBeenCalledTimes(2);
    expect(calls).toEqual([]);
  });
});

describe("StudentAssignmentDetailPage — nộp bài", () => {
  it("nộp → khoá nút trong lúc chấm → hiện kết quả và nút AI review khi đúng hết", async () => {
    const calls = mockApi({
      results: [{ status: "pending" }, { status: "accepted", passed_count: 4 }],
    });
    const user = await renderPage();
    await replaceCode(user, SOLUTION);

    await user.click(submitButton());

    expect(await screen.findByText("Đang chấm bài, vui lòng chờ...")).toBeInTheDocument();
    expect(submitButton()).toBeDisabled();
    expect(checkButton()).toBeDisabled();
    expect(calls[0]).toMatchObject({ method: "submit", body: { language: "python", code: SOLUTION } });
    expect(toast.success).toHaveBeenCalledWith("Đã nộp bài. Xem kết quả chấm bên dưới.");

    // Poll lần 2 (sau ~1,5 giây) trả accepted.
    expect(await screen.findByRole("button", { name: /Review code/ }, { timeout: 4000 }))
      .toBeInTheDocument();
    expect(screen.getByText("Kết quả bài nộp")).toBeInTheDocument();
    expect(screen.queryByText("Đang chấm bài, vui lòng chờ...")).not.toBeInTheDocument();
    expect(submitButton()).toBeEnabled();
    // Chờ poll thật (~1,5 giây) nên cho rộng hơn mặc định 5 giây khi CI tải nặng.
  }, 15_000);

  it("bài sai không có nút AI review", async () => {
    mockApi({ results: [{ status: "wrong_answer", passed_count: 2 }] });
    const user = await renderPage();

    await user.click(submitButton());

    expect(await screen.findByText("Kết quả bài nộp")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Review code/ })).not.toBeInTheDocument();
  });

  it("nộp sau hạn: hiện lỗi từ backend và không có kết quả", async () => {
    mockApi({
      submit: () => HttpResponse.json(
        { error_code: "SUBMISSION_CLOSED", message: "Bài tập đã hết hạn nộp" },
        { status: 403 },
      ),
    });
    const user = await renderPage();

    await user.click(submitButton());

    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Bài tập đã hết hạn nộp"));
    expect(screen.queryByText("Kết quả bài nộp")).not.toBeInTheDocument();
    expect(submitButton()).toBeEnabled();
  });

  it("tải lại ngầm bị lỗi thì vẫn giữ trang và code đang soạn", async () => {
    mockApi();
    const user = userEvent.setup();
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    renderWithProviders(<StudentAssignmentDetailPage />, { queryClient });
    await screen.findByText(PROBLEM.description);
    await replaceCode(user, SOLUTION);

    server.use(
      http.get(`${API}/courses/CS101`, () => new HttpResponse(null, { status: 500 })),
      http.get(PROBLEM_URL, () => new HttpResponse(null, { status: 500 })),
    );
    await queryClient.refetchQueries();

    await waitFor(() =>
      expect(queryClient.getQueryCache().getAll().filter((query) => query.state.status === "error")).toHaveLength(2));
    expect(editor()).toHaveValue(SOLUTION);
  });
});
