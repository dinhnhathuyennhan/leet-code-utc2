/**
 * Test trang bài kiểm tra của sinh viên: bắt đầu lượt → vào toàn màn hình → phòng thi;
 * chuyển tab thì nộp ngay (`tab_hidden`), thoát toàn màn hình thì hỏi lại rồi nộp
 * (`fullscreen_exit`), trình duyệt không hỗ trợ toàn màn hình thì không cho bắt đầu.
 * Gọi API thật qua axios/fetch + MSW.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { delay, http, HttpResponse } from "msw";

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
    server_now: new Date(now).toISOString(),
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

describe("Thời gian còn lại khi vào muộn", () => {
  beforeEach(() => resetLocaleStore());

  function serve(closeInMs: number, clockSkewMs = 0) {
    const serverNow = Date.now() + clockSkewMs;
    server.use(http.get(`${API}/student/courses/CS101/exams/3`, () => HttpResponse.json({
      ...examPayload(),
      close_at: new Date(serverNow + closeInMs).toISOString(),
      server_now: new Date(serverNow).toISOString(),
    })));
  }

  it("còn ít hơn thời lượng thì báo trước và ghi đúng số phút trong quy định", async () => {
    serve(10.5 * 60_000);
    renderWithProviders(<StudentExamPage courseId="CS101" examId={3} />);
    expect(await screen.findByText(/Bắt đầu lúc này bạn chỉ còn khoảng 10 phút/)).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole("button", { name: /Bắt đầu làm bài/ }));
    expect(screen.getByRole("alertdialog")).toHaveTextContent(/10 phút/);
    expect(screen.getByRole("alertdialog")).not.toHaveTextContent(/30 phút/);
  });

  it("tính theo giờ server dù đồng hồ máy lệch 1 tiếng", async () => {
    serve(10.5 * 60_000, 3_600_000);
    renderWithProviders(<StudentExamPage courseId="CS101" examId={3} />);
    expect(await screen.findByText(/chỉ còn khoảng 10 phút/)).toBeInTheDocument();
  });

  it("còn đủ thời lượng thì không báo", async () => {
    serve(40 * 60_000);
    renderWithProviders(<StudentExamPage courseId="CS101" examId={3} />);
    await screen.findByRole("button", { name: /Bắt đầu làm bài/ });
    expect(screen.queryByText(/chỉ còn khoảng/)).not.toBeInTheDocument();
  });
});

describe("StudentExamPage", () => {
  let fullscreen: ReturnType<typeof installFullscreenMock>;

  beforeEach(() => {
    resetLocaleStore();
    Object.values(toast).forEach((fn) => fn.mockReset());
  });

  afterEach(async () => {
    // Phòng thi còn mở bị gỡ thì tự nộp bài: đợi request đó xong để không lẫn sang test sau
    cleanup();
    await new Promise((resolve) => setTimeout(resolve, 50));
    fullscreen?.restore();
  });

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

  // ─── Các lỗi được báo khi review PR #89 ────────────────────────────────────

  async function openRoom() {
    fullscreen = installFullscreenMock();
    const calls = installExamHandlers();
    const user = userEvent.setup();
    const view = renderWithProviders(<StudentExamPage courseId="CS101" examId={3} />);
    await startExam(user);
    await screen.findByText("Trả về a + b.");
    return { calls, user, view };
  }

  it("chạy thử gặp 409 không phải do hết lượt thì chỉ báo lỗi, không nộp bài", async () => {
    const { calls, user } = await openRoom();
    server.use(
      http.post(`${API}/exam-attempts/${ATTEMPT_ID}/run`, () =>
        HttpResponse.json({ error_code: "CONFLICT", message: "Bài tập chưa có testcase mẫu để chạy thử" }, { status: 409 }),
      ),
    );
    await user.click(screen.getByRole("button", { name: /Chạy thử/ }));
    await waitFor(() => expect(toast.error).toHaveBeenCalled());
    expect(screen.getByText("Trả về a + b.")).toBeInTheDocument();
    expect(calls.submits).toHaveLength(0);
  });

  it("chạy thử khi server báo lượt đã kết thúc thì rời phòng thi", async () => {
    const { calls, user } = await openRoom();
    server.use(
      http.post(`${API}/exam-attempts/${ATTEMPT_ID}/run`, () =>
        HttpResponse.json({ error_code: "EXAM_ATTEMPT_ENDED", message: "Lượt làm bài đã kết thúc" }, { status: 409 }),
      ),
    );
    await user.click(screen.getByRole("button", { name: /Chạy thử/ }));
    await waitFor(() => expect(calls.submits).toHaveLength(1));
    await waitFor(() => expect(screen.queryByText("Trả về a + b.")).not.toBeInTheDocument());
  });

  it("nộp lỗi thì giữ phòng thi và code; thử lại gửi kèm đủ items", async () => {
    const { calls, user } = await openRoom();
    let failures = 0;
    server.use(
      http.post(
        `${API}/exam-attempts/${ATTEMPT_ID}/submit`,
        () => {
          failures += 1;
          return HttpResponse.json({ error_code: "INTERNAL_ERROR", message: "Lỗi" }, { status: 500 });
        },
        { once: true },
      ),
    );
    await user.click(screen.getByRole("button", { name: /Kết thúc bài thi/ }));
    await user.click(screen.getByRole("button", { name: /Nộp và kết thúc/ }));

    const retry = await screen.findByRole("button", { name: /Nộp lại/ });
    expect(failures).toBe(1);
    expect(screen.getByText("Trả về a + b.")).toBeInTheDocument();
    expect(calls.submits).toHaveLength(0);

    await user.click(retry);
    await waitFor(() => expect(calls.submits).toHaveLength(1));
    expect(calls.submits[0].reason).toBe("manual");
    expect(calls.submits[0].items).toHaveLength(1);
    await waitFor(() => expect(screen.queryByText("Trả về a + b.")).not.toBeInTheDocument());
  });

  it("bấm Back thì vẫn ở phòng thi và hỏi xác nhận nộp bài", async () => {
    const { calls } = await openRoom();
    fireEvent.popState(window);
    expect(await screen.findByText("Nộp bài và kết thúc lượt?")).toBeInTheDocument();
    expect(screen.getByText("Trả về a + b.")).toBeInTheDocument();
    expect(calls.submits).toHaveLength(0);
  });

  it("phòng thi bị gỡ do điều hướng trong app thì nộp với page_leave kèm code", async () => {
    const { calls } = await openRoom();
    cleanup();
    await waitFor(() => expect(calls.submits).toHaveLength(1));
    expect(calls.submits[0].reason).toBe("page_leave");
    expect(calls.submits[0].items).toHaveLength(1);
  });

  it("chuyển tab khi code vượt giới hạn keepalive vẫn nộp đủ items", async () => {
    fullscreen = installFullscreenMock();
    const calls = installExamHandlers();
    const big = START_RESPONSE();
    big.problems[0].starter_codes.python = `# ${"x".repeat(61_000)}\n`;
    server.use(
      http.post(`${API}/student/courses/CS101/exams/3/attempts`, () => HttpResponse.json(big)),
    );
    const user = userEvent.setup();
    renderWithProviders(<StudentExamPage courseId="CS101" examId={3} />);
    await startExam(user);
    await screen.findByText("Trả về a + b.");
    fullscreen.hide();
    await waitFor(() => expect(calls.submits).toHaveLength(1));
    expect(calls.submits[0]).toMatchObject({ reason: "tab_hidden" });
    expect(calls.submits[0].items).toHaveLength(1);
  });

  it("poll trả về lượt vừa bắt đầu trước khi phòng thi mở thì không tự nộp lượt đó", async () => {
    fullscreen = installFullscreenMock();
    const calls = installExamHandlers();
    const grading = { ...attemptSummary("submitted", "manual"), attempt_id: 70, grading: true };
    let started = false;
    let pollsAfterStart = 0;
    server.use(
      http.get(`${API}/student/courses/CS101/exams/3`, async () => {
        if (started) pollsAfterStart += 1;
        else await delay(50);
        return HttpResponse.json(examPayload(started ? [grading, { ...attemptSummary("in_progress"), attempt_no: 2 }] : [grading]));
      }),
      http.post(`${API}/student/courses/CS101/exams/3/attempts`, async () => {
        started = true;
        await delay(3_000); // dài hơn chu kỳ poll 2 giây
        return HttpResponse.json(START_RESPONSE());
      }),
    );
    const user = userEvent.setup();
    renderWithProviders(<StudentExamPage courseId="CS101" examId={3} />);
    await startExam(user);
    await screen.findByText("Trả về a + b.", undefined, { timeout: 5_000 });
    expect(calls.submits).toHaveLength(0);
    expect(pollsAfterStart).toBeLessThanOrEqual(1);
  }, 10_000);

  it("chuyển sang cửa sổ khác thì hiện cảnh báo đếm ngược, quay lại thì làm tiếp", async () => {
    const { calls } = await openRoom();
    fullscreen.blur();
    expect(await screen.findByText("Bạn đang ở cửa sổ khác")).toBeInTheDocument();
    fullscreen.focus();
    await waitFor(() => expect(screen.queryByText("Bạn đang ở cửa sổ khác")).not.toBeInTheDocument());
    expect(calls.submits).toHaveLength(0);
  });

  // ─── Nộp riêng từng bài (#94) ──────────────────────────────────────────────

  function submission(id: number, status: string, passed: number, compileOutput: string | null = null) {
    return {
      submission_id: id, submitted_datetime: new Date().toISOString(), language: "python", status,
      passed_count: passed, score: passed * 2.5, compile_output: compileOutput, submitted_code: null,
    };
  }

  /** Server giả: mỗi lần nộp được chấm ngay theo `grades`; bài tính điểm là lần cao nhất. */
  function installProblemSubmit(grades: Array<ReturnType<typeof submission>>) {
    const bodies: unknown[] = [];
    server.use(
      http.post(`${API}/exam-attempts/${ATTEMPT_ID}/problems/9/submit`, async ({ request }) => {
        bodies.push(await request.json());
        return HttpResponse.json({ submission_id: bodies.length, status: "pending", cooldown_seconds: 1 }, { status: 202 });
      }),
      http.get(`${API}/exam-attempts/${ATTEMPT_ID}/result`, () => {
        const own = grades.slice(0, bodies.length);
        const best = [...own].sort((x, y) => y.passed_count - x.passed_count)[0];
        return HttpResponse.json({
          exam_id: 3,
          attempt: attemptSummary("in_progress"),
          problems: [{
            problem_id: 9, code: "SUM2", title: "Tổng hai số", submitted: own.length > 0, total_testcases: 4,
            ...(best ?? { submission_id: null, language: null, status: null, passed_count: 0, score: null, compile_output: null }),
            submitted_code: null, submissions: own,
          }],
        });
      }),
    );
    return bodies;
  }

  it("nộp riêng một bài: thấy số test đạt, vẫn ở phòng thi và chưa kết thúc lượt", async () => {
    const { calls, user } = await openRoom();
    const bodies = installProblemSubmit([submission(1, "wrong_answer", 3)]);
    await user.click(screen.getByRole("button", { name: /Nộp bài này/ }));

    expect(await screen.findByText(/Lần nộp 1/)).toHaveTextContent("3/4 test đúng");
    expect(screen.getByText(/Điểm cao nhất/)).toHaveTextContent("7.5");
    expect(bodies).toEqual([{ language: "python", code: "def add(a, b):\n    pass\n" }]);
    expect(screen.getByText("Trả về a + b.")).toBeInTheDocument();
    expect(calls.submits).toHaveLength(0);
  });

  it("phải chờ rồi mới nộp lại được; nộp lần sau kém hơn vẫn giữ điểm cao nhất", async () => {
    const { user } = await openRoom();
    installProblemSubmit([submission(1, "wrong_answer", 3), submission(2, "compile_error", 0, "SyntaxError: lỗi dòng 1")]);
    await user.click(screen.getByRole("button", { name: /Nộp bài này/ }));
    await screen.findByText(/Lần nộp 1/);
    expect(await screen.findByRole("button", { name: /Nộp lại sau 1s/ })).toBeDisabled();

    const again = await screen.findByRole("button", { name: /Nộp bài này/ }, { timeout: 3_000 });
    await waitFor(() => expect(again).toBeEnabled());
    await user.click(again);
    expect(await screen.findByText(/Lần nộp 2/)).toHaveTextContent("0/4 test đúng");
    expect(screen.getByText("SyntaxError: lỗi dòng 1")).toBeInTheDocument();
    expect(screen.getByText(/Điểm cao nhất/)).toHaveTextContent("7.5");
  });

  it("đang chấm thì chưa nộp lại được, chấm xong thì tự hiện kết quả", async () => {
    const { user } = await openRoom();
    const grades = [submission(1, "pending", 0)];
    installProblemSubmit(grades);
    await user.click(screen.getByRole("button", { name: /Nộp bài này/ }));
    await screen.findByText(/Lần nộp 1/);
    await new Promise((resolve) => setTimeout(resolve, 1_300)); // đã hết thời gian chờ
    expect(screen.getByRole("button", { name: /Đang chấm/ })).toBeDisabled();
    grades[0] = submission(1, "accepted", 4);
    await waitFor(() => expect(screen.getByText(/Lần nộp 1/)).toHaveTextContent("4/4 test đúng"), { timeout: 4_000 });
  }, 10_000);

  it("server báo phải chờ thì chỉ báo lỗi; báo lượt đã kết thúc thì rời phòng thi", async () => {
    const { calls, user } = await openRoom();
    const reply = (status: number, error_code: string) =>
      server.use(http.post(`${API}/exam-attempts/${ATTEMPT_ID}/problems/9/submit`, () =>
        HttpResponse.json({ error_code, message: "Vui lòng đợi" }, { status })));
    reply(429, "EXAM_SUBMIT_TOO_SOON");
    await user.click(screen.getByRole("button", { name: /Nộp bài này/ }));
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Vui lòng đợi"));
    expect(calls.submits).toHaveLength(0);

    reply(409, "EXAM_ATTEMPT_ENDED");
    await user.click(screen.getByRole("button", { name: /Nộp bài này/ }));
    await waitFor(() => expect(calls.submits).toHaveLength(1));
  });
});
