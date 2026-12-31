/**
 * Test trang bài kiểm tra của sinh viên: bắt đầu lượt → vào toàn màn hình → phòng thi;
 * chuyển tab thì nộp ngay (`tab_hidden`), thoát toàn màn hình thì hỏi lại rồi nộp
 * (`fullscreen_exit`), trình duyệt không hỗ trợ toàn màn hình thì không cho bắt đầu.
 * Gọi API thật qua axios/fetch + MSW.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";

import { StudentExamPage } from "@/components/student/exam/student-exam-page";
import { resetLocaleStore } from "@/lib/i18n";
import { server } from "@/test/mocks/server";
import { installFullscreenMock } from "@/test/utils/fullscreen";
import { renderWithProviders } from "@/test/utils/render";

vi.mock("next/navigation", () => ({
  useParams: () => ({ id: "CS101", examId: "3" }),
  usePathname: () => "/student/classes/CS101/exams/3",
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn(), prefetch: vi.fn() }),
}));

const toast = vi.hoisted(() => ({ error: vi.fn(), success: vi.fn(), info: vi.fn(), warning: vi.fn() }));
vi.mock("sonner", () => ({ toast }));

const API = "http://localhost:8000";
const ATTEMPT_ID = 77;

function examPayload(attempts: unknown[] = []) {
  const now = Date.now();
  return {
    exam_id: 3,
    course_id: "CS101",
    title: "Kiểm tra giữa kỳ",
    description: "Làm 1 bài trong 30 phút.",
    duration_minutes: 30,
    open_at: new Date(now - 3_600_000).toISOString(),
    close_at: new Date(now + 3_600_000).toISOString(),
    status: "open",
    problem_count: 1,
    attempts_allowed: 2,
    attempts_used: attempts.length,
    best_score: null,
    attempts,
  };
}

function attemptSummary(status: "in_progress" | "submitted", endReason: string | null = null) {
  const now = Date.now();
  return {
    attempt_id: ATTEMPT_ID,
    attempt_no: 1,
    started_at: new Date(now).toISOString(),
    deadline_at: new Date(now + 30 * 60_000).toISOString(),
    submitted_at: status === "submitted" ? new Date(now).toISOString() : null,
    status,
    end_reason: endReason,
    score: null,
    grading: false,
  };
}

const START_RESPONSE = () => ({
  attempt: attemptSummary("in_progress"),
  server_now: new Date().toISOString(),
  closed_previous_attempt: false,
  problems: [
    {
      id: 9,
      code: "SUM2",
      title: "Tổng hai số",
      description: "Trả về a + b.",
      constraints: "|a|, |b| <= 10^9",
      level: "easy",
      time_limit_seconds: 2,
      tags: [],
      samples: [{ input: { a: 1, b: 2 }, expected_output: 3 }],
      starter_codes: { python: "def add(a, b):\n    pass\n" },
      supported_languages: ["python"],
    },
  ],
});

const RESULT = {
  exam_id: 3,
  attempt: attemptSummary("submitted", "tab_hidden"),
  score: null,
  grading: false,
  problems: [],
};

interface Calls {
  started: number;
  submits: Array<{ reason: string; items?: unknown[] }>;
}

function installExamHandlers(): Calls {
  const calls: Calls = { started: 0, submits: [] };
  let attempts: unknown[] = [];
  server.use(
    http.get(`${API}/student/courses/CS101/exams/3`, () => HttpResponse.json(examPayload(attempts))),
    http.post(`${API}/student/courses/CS101/exams/3/attempts`, () => {
      calls.started += 1;
      attempts = [attemptSummary("in_progress")];
      return HttpResponse.json(START_RESPONSE());
    }),
    http.put(`${API}/exam-attempts/${ATTEMPT_ID}/drafts`, () => new HttpResponse(null, { status: 204 })),
    http.post(`${API}/exam-attempts/${ATTEMPT_ID}/submit`, async ({ request }) => {
      const body = (await request.json()) as { reason: string; items?: unknown[] };
      calls.submits.push(body);
      attempts = [attemptSummary("submitted", body.reason)];
      return HttpResponse.json({ ...RESULT, attempt: attemptSummary("submitted", body.reason) });
    }),
    http.get(`${API}/exam-attempts/${ATTEMPT_ID}/result`, () => HttpResponse.json(RESULT)),
  );
  return calls;
}

async function startExam(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await screen.findByRole("button", { name: /Bắt đầu làm bài/ }));
  await user.click(screen.getByRole("button", { name: /Tôi đồng ý, bắt đầu/ }));
}

describe("StudentExamPage", () => {
  let fullscreen: ReturnType<typeof installFullscreenMock>;

  beforeEach(() => {
    resetLocaleStore();
    Object.values(toast).forEach((fn) => fn.mockReset());
  });

  afterEach(() => fullscreen?.restore());

  it("bắt đầu thì vào toàn màn hình và mở phòng thi; chuyển tab thì nộp ngay với tab_hidden", async () => {
    fullscreen = installFullscreenMock();
    const calls = installExamHandlers();
    const user = userEvent.setup();
    renderWithProviders(<StudentExamPage courseId="CS101" examId={3} />);

    await startExam(user);

    expect(fullscreen.request).toHaveBeenCalledTimes(1);
    expect(await screen.findByText("Trả về a + b.")).toBeInTheDocument();
    expect(calls.started).toBe(1);

    fullscreen.hide();

    await waitFor(() => expect(calls.submits).toHaveLength(1));
    expect(calls.submits[0].reason).toBe("tab_hidden");
    // Nộp xong thì rời phòng thi, quay về trang thông tin bài kiểm tra
    expect(await screen.findByRole("heading", { name: "Kiểm tra giữa kỳ" })).toBeInTheDocument();
    expect(screen.queryByText("Trả về a + b.")).not.toBeInTheDocument();
  });

  it("thoát toàn màn hình thì hỏi lại; bấm nộp thì nộp với fullscreen_exit", async () => {
    fullscreen = installFullscreenMock();
    const calls = installExamHandlers();
    const user = userEvent.setup();
    renderWithProviders(<StudentExamPage courseId="CS101" examId={3} />);

    await startExam(user);
    await screen.findByText("Trả về a + b.");

    fullscreen.exit();
    expect(await screen.findByText("Bạn có chắc muốn thoát?")).toBeInTheDocument();
    expect(calls.submits).toHaveLength(0);

    await user.click(screen.getByRole("button", { name: /Thoát và nộp bài/ }));

    await waitFor(() => expect(calls.submits).toHaveLength(1));
    expect(calls.submits[0].reason).toBe("fullscreen_exit");
  });

  it("thoát toàn màn hình rồi quay lại thì tiếp tục làm bài, không nộp", async () => {
    fullscreen = installFullscreenMock();
    const calls = installExamHandlers();
    const user = userEvent.setup();
    renderWithProviders(<StudentExamPage courseId="CS101" examId={3} />);

    await startExam(user);
    await screen.findByText("Trả về a + b.");

    fullscreen.exit();
    await user.click(await screen.findByRole("button", { name: /Quay lại làm bài/ }));

    await waitFor(() => expect(screen.queryByText("Bạn có chắc muốn thoát?")).not.toBeInTheDocument());
    expect(fullscreen.request).toHaveBeenCalledTimes(2);
    expect(screen.getByText("Trả về a + b.")).toBeInTheDocument();
    expect(calls.submits).toHaveLength(0);
  });

  it("trình duyệt không hỗ trợ toàn màn hình thì báo lỗi và không bắt đầu lượt", async () => {
    fullscreen = installFullscreenMock({ supported: false });
    const calls = installExamHandlers();
    const user = userEvent.setup();
    renderWithProviders(<StudentExamPage courseId="CS101" examId={3} />);

    await startExam(user);

    await waitFor(() => expect(toast.error).toHaveBeenCalledWith(expect.stringContaining("toàn màn hình")));
    expect(calls.started).toBe(0);
    expect(screen.queryByText("Trả về a + b.")).not.toBeInTheDocument();
  });

  it("còn lượt dở khi mở trang thì nộp lượt đó với page_leave", async () => {
    fullscreen = installFullscreenMock();
    const calls = installExamHandlers();
    server.use(
      http.get(`${API}/student/courses/CS101/exams/3`, () =>
        HttpResponse.json(examPayload(calls.submits.length ? [attemptSummary("submitted", "page_leave")] : [attemptSummary("in_progress")])),
      ),
    );
    renderWithProviders(<StudentExamPage courseId="CS101" examId={3} />);

    await waitFor(() => expect(calls.submits).toHaveLength(1));
    expect(calls.submits[0].reason).toBe("page_leave");
    await waitFor(() => expect(toast.info).toHaveBeenCalled());
  });
});
