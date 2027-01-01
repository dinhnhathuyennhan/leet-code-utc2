/**
 * Test trang bài kiểm tra của giáo viên: thống kê ai đã nộp / đang làm / chưa làm, lọc và tìm
 * sinh viên, xem đề (kể cả testcase ẩn), xem code một lượt làm; danh sách bài kiểm tra bấm
 * cả dòng để mở chi tiết. Gọi API thật qua axios + MSW.
 */
import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient } from "@tanstack/react-query";
import { http, HttpResponse } from "msw";

import { TeacherExamDetailPage } from "@/components/teacher/exam-detail-page";
import { ExamList } from "@/components/teacher/exam-list";
import { resetLocaleStore } from "@/lib/i18n";
import { server } from "@/test/mocks/server";
import { renderWithProviders } from "@/test/utils/render";

const push = vi.fn();
vi.mock("next/navigation", () => ({
  useParams: () => ({ id: "KT", examId: "1" }),
  usePathname: () => "/teacher/courses/KT/exams/1",
  useRouter: () => ({ push, replace: vi.fn(), back: vi.fn(), prefetch: vi.fn() }),
}));

const toast = vi.hoisted(() => ({ error: vi.fn(), success: vi.fn(), info: vi.fn(), warning: vi.fn() }));
vi.mock("sonner", () => ({ toast }));

const API = "http://localhost:8000";
const BASE = `${API}/courses/KT/exams`;

const EXAM = {
  exam_id: 1,
  course_id: "KT",
  title: "Kiểm tra giữa kỳ",
  description: null,
  duration_minutes: 10,
  open_at: "2026-12-31T08:00:00+07:00",
  close_at: "2027-01-07T08:00:00+07:00",
  max_attempts: 3,
  status: "open",
  problem_count: 1,
  attempt_count: 3,
  problems: [{ id: 18, code: "KT_SUM2", title: "Tổng hai số", level: "easy", total_number_testcase: 4, tags: [] }],
};

function attempt(id: number, no: number, status: "submitted" | "in_progress", reason: string | null, score: number | null) {
  return {
    attempt_id: id,
    attempt_no: no,
    started_at: "2026-12-31T20:40:00+07:00",
    deadline_at: "2026-12-31T20:50:00+07:00",
    submitted_at: status === "submitted" ? `2026-12-31T20:4${no}:00+07:00` : null,
    status,
    end_reason: reason,
    score,
    grading: false,
  };
}

function student(code: string, name: string, attempts: unknown[], best: number | null) {
  return {
    student_id: `uuid-${code}`, student_code: code, full_name: name, class_id: "CQ.67",
    attempts_allowed: 3, extra_attempts: 0, best_score: best, attempts,
  };
}

const ATTEMPTS = {
  exam_id: 1,
  students: [
    student("6751071001", "Nguyễn Văn An", [attempt(1, 1, "submitted", "tab_hidden", 0), attempt(2, 2, "submitted", "manual", 8)], 8),
    student("6751071002", "Trần Thị Bình", [attempt(3, 1, "in_progress", null, null)], null),
    student("6751071003", "Lê Văn Cường", [], null),
    student("6751071004", "Phạm Thị Dung", [attempt(4, 1, "submitted", "timeout", 6)], 6),
  ],
};

const PROBLEM = {
  id: 18, lesson_id: null, course_id: "KT", code: "KT_SUM2", title: "Tổng hai số",
  signature: { function_name: "add", params: [{ name: "a", type: "int" }, { name: "b", type: "int" }], return_type: "long" },
  function_name: "add", tags: [], description: "Trả về a + b.", constraints: "|a|, |b| <= 10^9",
  level: "easy", hint: "Cẩn thận tràn số.", complexity: null, time_limit_seconds: 2, total_number_testcase: 4,
  start_datetime: EXAM.open_at, end_datetime: EXAM.close_at, starter_code: "",
  starter_codes: { python: "def add(a, b):\n    pass\n" }, supported_languages: ["python"],
  testcases: [
    { id: 1, input: [1, 2], expected_output: 3, is_sample: true },
    { id: 2, input: [5, 7], expected_output: 12, is_sample: true },
    { id: 3, input: [2147483600, 47], expected_output: 2147483647, is_sample: false },
    { id: 4, input: [-9, 4], expected_output: -5, is_sample: false },
  ],
};

const ATTEMPT_DETAIL = {
  exam_id: 1,
  student_id: "uuid-6751071001", student_code: "6751071001", full_name: "Nguyễn Văn An",
  attempt: attempt(2, 2, "submitted", "manual", 8),
  problems: [{
    problem_id: 18, code: "KT_SUM2", title: "Tổng hai số", submitted: true, submission_id: 50,
    language: "python", status: "wrong_answer", passed_count: 3, total_testcases: 4, score: 7.5,
    compile_output: null, submitted_code: "def add(a, b):\n    return a + b + 0\n",
  }],
};

function installHandlers() {
  server.use(
    http.get(`${BASE}/1`, () => HttpResponse.json(EXAM)),
    http.get(`${BASE}/1/attempts`, () => HttpResponse.json(ATTEMPTS)),
    http.get(`${BASE}/1/problems/18`, () => HttpResponse.json(PROBLEM)),
    http.get(`${BASE}/1/attempts/2`, () => HttpResponse.json(ATTEMPT_DETAIL)),
    http.get(BASE, () => HttpResponse.json([{ ...EXAM, problems: [] }])),
  );
}

function rowOf(name: string) {
  return screen.getByText(name).closest("tr") as HTMLElement;
}

/** Cột thứ 3 của bảng sinh viên là trạng thái (MSSV, họ tên, trạng thái, ...). */
function statusCell(name: string) {
  return rowOf(name).querySelectorAll("td")[2];
}

describe("TeacherExamDetailPage", () => {
  beforeEach(() => {
    resetLocaleStore();
    push.mockReset();
    installHandlers();
  });

  it("thống kê số sinh viên đã nộp, đang làm, chưa làm và trạng thái từng người", async () => {
    renderWithProviders(<TeacherExamDetailPage courseId="KT" examId={1} />);

    expect(await screen.findByText("Nguyễn Văn An")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Tất cả (4)" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Đã nộp (2)" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Đang làm (1)" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Chưa làm (1)" })).toBeInTheDocument();
    // Điểm TB của lượt cao nhất: (8 + 6) / 2
    expect(screen.getByText("7.0")).toBeInTheDocument();
    expect(statusCell("Trần Thị Bình")).toHaveTextContent("Đang làm");
    expect(statusCell("Lê Văn Cường")).toHaveTextContent("Chưa làm");
    expect(statusCell("Phạm Thị Dung")).toHaveTextContent("Đã nộp");
    expect(screen.getByText(/danh sách tự cập nhật/)).toBeInTheDocument();
  });

  it("lọc sinh viên chưa làm và tìm theo MSSV", async () => {
    const user = userEvent.setup();
    renderWithProviders(<TeacherExamDetailPage courseId="KT" examId={1} />);
    await screen.findByText("Nguyễn Văn An");

    await user.click(screen.getByRole("button", { name: "Chưa làm (1)" }));
    expect(screen.getByText("Lê Văn Cường")).toBeInTheDocument();
    expect(screen.queryByText("Nguyễn Văn An")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Tất cả (4)" }));
    await user.type(screen.getByPlaceholderText("Tìm theo tên hoặc MSSV"), "1004");
    expect(screen.getByText("Phạm Thị Dung")).toBeInTheDocument();
    expect(screen.queryByText("Lê Văn Cường")).not.toBeInTheDocument();
  });

  it("bấm vào bài trong đề thì xem được đề, gợi ý và testcase ẩn", async () => {
    const user = userEvent.setup();
    renderWithProviders(<TeacherExamDetailPage courseId="KT" examId={1} />);
    await screen.findByText("Nguyễn Văn An");

    await user.click(screen.getByRole("button", { name: /Xem đề/ }));

    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findByText("Trả về a + b.")).toBeInTheDocument();
    expect(within(dialog).getByText("add(a: int, b: int) -> long")).toBeInTheDocument();
    expect(within(dialog).getByText("Cẩn thận tràn số.")).toBeInTheDocument();
    expect(within(dialog).getByText(/Testcase ẩn \(2\)/)).toBeInTheDocument();
    expect(within(dialog).getByText("[2147483600,47]")).toBeInTheDocument();
  });

  it("bấm vào một lượt thì xem được code sinh viên đã nộp", async () => {
    const user = userEvent.setup();
    renderWithProviders(<TeacherExamDetailPage courseId="KT" examId={1} />);
    await screen.findByText("Nguyễn Văn An");

    await user.click(within(rowOf("Nguyễn Văn An")).getByRole("button", { name: /#2/ }));

    const dialog = await screen.findByRole("dialog");
    await waitFor(() => expect(within(dialog).getByText(/return a \+ b \+ 0/)).toBeInTheDocument());
    // Chỉ bài lỗi hệ thống chấm mới chấm lại được; điểm thì sửa được với mọi bài đã nộp
    expect(within(dialog).queryByRole("button", { name: /Chấm lại/ })).not.toBeInTheDocument();
    expect(within(dialog).getByRole("link", { name: /Sửa điểm/ })).toHaveAttribute(
      "href", "/teacher/submissions/50?returnTo=%2Fteacher%2Fcourses%2FKT%2Fexams%2F1",
    );
  });

  it("bài bị lỗi hệ thống chấm thì chấm lại được", async () => {
    let regraded = 0;
    const failed = { ...ATTEMPT_DETAIL, problems: [{ ...ATTEMPT_DETAIL.problems[0], status: "internal_error" }] };
    const pending = { ...ATTEMPT_DETAIL, problems: [{ ...ATTEMPT_DETAIL.problems[0], status: "pending" }] };
    server.use(
      http.get(`${BASE}/1/attempts/2`, () => HttpResponse.json(regraded ? pending : failed)),
      http.post(`${API}/submissions/50/regrade`, () => {
        regraded += 1;
        return HttpResponse.json({ submission_id: 50, status: "pending" }, { status: 202 });
      }),
    );
    const user = userEvent.setup();
    renderWithProviders(<TeacherExamDetailPage courseId="KT" examId={1} />);
    await screen.findByText("Nguyễn Văn An");
    await user.click(within(rowOf("Nguyễn Văn An")).getByRole("button", { name: /#2/ }));
    await user.click(await screen.findByRole("button", { name: /Chấm lại/ }));

    await waitFor(() => expect(screen.queryByRole("button", { name: /Chấm lại/ })).not.toBeInTheDocument());
    expect(regraded).toBe(1);
  });

  it("quay lại trang sau khi sửa điểm thì tải lại lượt làm, không dùng cache", async () => {
    let fetched = 0;
    server.use(http.get(`${BASE}/1/attempts`, () => {
      fetched += 1;
      return HttpResponse.json(ATTEMPTS);
    }));
    // Cùng cấu hình staleTime 30 giây với app
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: 30_000 } } });
    const first = renderWithProviders(<TeacherExamDetailPage courseId="KT" examId={1} />, { queryClient });
    await screen.findByText("Nguyễn Văn An");
    first.unmount();
    const before = fetched;
    renderWithProviders(<TeacherExamDetailPage courseId="KT" examId={1} />, { queryClient });
    await waitFor(() => expect(fetched).toBeGreaterThan(before));
  });
});

describe("ExamList", () => {
  beforeEach(() => {
    resetLocaleStore();
    push.mockReset();
    installHandlers();
  });

  it("bấm vào cả dòng thì mở trang chi tiết; có nút Xem chi tiết", async () => {
    const user = userEvent.setup();
    renderWithProviders(<ExamList courseId="KT" />);

    const link = await screen.findByRole("link", { name: /Xem chi tiết/ });
    expect(link).toHaveAttribute("href", "/teacher/courses/KT/exams/1");

    await user.click(screen.getByText("10 phút"));
    expect(push).toHaveBeenCalledWith("/teacher/courses/KT/exams/1");
  });
});

describe("Chế độ chỉ xem cho Admin", () => {
  beforeEach(() => {
    resetLocaleStore();
    push.mockReset();
    installHandlers();
  });

  it("trang chi tiết vẫn có thống kê, xem đề, xem lượt nhưng ẩn mọi thao tác sửa", async () => {
    const user = userEvent.setup();
    renderWithProviders(
      <TeacherExamDetailPage courseId="KT" examId={1} readOnly backHref="/admin/courses/KT?tab=exams" />,
    );

    expect(await screen.findByText("Nguyễn Văn An")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Đã nộp (2)" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Quay lại lớp học/ })).toHaveAttribute("href", "/admin/courses/KT?tab=exams");
    for (const name of [/Sửa bài kiểm tra/, /Xoá bài kiểm tra/, /Thêm từ ngân hàng/, /Tạo bài mới/, /Cấp thêm lượt/]) {
      expect(screen.queryByRole("button", { name })).not.toBeInTheDocument();
    }
    expect(screen.queryByText(/Đã có sinh viên làm bài: không đổi đề/)).not.toBeInTheDocument();

    await user.click(within(rowOf("Nguyễn Văn An")).getByRole("button", { name: /#2/ }));
    const dialog = await screen.findByRole("dialog");
    await waitFor(() => expect(within(dialog).getByText(/return a \+ b \+ 0/)).toBeInTheDocument());
    expect(within(dialog).queryByRole("link", { name: /Sửa điểm/ })).not.toBeInTheDocument();
  });

  it("danh sách không có nút tạo và mở chi tiết theo đường dẫn admin", async () => {
    const user = userEvent.setup();
    renderWithProviders(<ExamList courseId="KT" readOnly basePath="/admin/courses/KT/exams" />);

    const link = await screen.findByRole("link", { name: /Xem chi tiết/ });
    expect(link).toHaveAttribute("href", "/admin/courses/KT/exams/1");
    expect(screen.queryByRole("button", { name: /Tạo bài kiểm tra/ })).not.toBeInTheDocument();

    await user.click(screen.getByText("10 phút"));
    expect(push).toHaveBeenCalledWith("/admin/courses/KT/exams/1");
  });
});
