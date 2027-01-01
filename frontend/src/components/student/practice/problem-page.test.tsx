/** Trang làm bài luyện tập `/student/practice/problems/[id]`: nộp, chấm lại, báo qua chặng. */
import { beforeEach, describe, expect, it, vi } from "vitest";
import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient } from "@tanstack/react-query";
import { http, HttpResponse } from "msw";

import PracticeProblemPage from "@/app/(dashboard)/student/practice/problems/[id]/page";
import { practiceKeys } from "@/lib/hooks/use-practice";
import { LocaleProvider, resetLocaleStore, setStoredLocale } from "@/lib/i18n";
import type { PracticeProblem, Roadmap, Today } from "@/lib/types/practice";
import {
  mockPracticeProblem, mockRoadmap, mockRoadmapStages, mockToday, mockTodayLit,
} from "@/test/fixtures/practice";
import { server } from "@/test/mocks/server";
import { renderWithProviders } from "@/test/utils/render";

const route = vi.hoisted(() => ({ id: "102" }));
vi.mock("next/navigation", () => ({
  useParams: () => ({ id: route.id }),
  usePathname: () => `/student/practice/problems/${route.id}`,
}));
const toast = vi.hoisted(() => ({ error: vi.fn(), success: vi.fn() }));
vi.mock("sonner", () => ({ toast }));

const API = "http://localhost:8000";
const [FIRST, SECOND, THIRD] = mockRoadmapStages;

/** Lộ trình sau khi qua chặng 2: chặng 3 mở ra. */
const AFTER_PASS: Roadmap = {
  stages: [FIRST, { ...SECOND, status: "passed", passed_via: "completed", required_solved: 5, apply_solved: 2 }, { ...THIRD, status: "unlocked" }],
  current_stage_id: 3,
};
const ALL_PASSED: Roadmap = { stages: AFTER_PASS.stages.slice(0, 2), current_stage_id: null };

/**
 * API giả: lộ trình là `before` tới khi có một bài nộp `accepted`, sau đó là `after`.
 * `results` là trạng thái chấm lần lượt trả về.
 */
function mockApi({
  before = mockRoadmap, after = AFTER_PASS, results = ["accepted"], problem = {},
}: { before?: Roadmap; after?: Roadmap; results?: string[]; problem?: Partial<PracticeProblem> } = {}) {
  const state = { roadmapCalls: 0, regraded: 0, polls: 0, accepted: false };
  server.use(
    http.get(`${API}/practice/roadmap`, () => {
      state.roadmapCalls += 1;
      return HttpResponse.json(state.accepted ? after : before);
    }),
    http.get(`${API}/practice/problems/:problemId`, ({ params }) => HttpResponse.json({
      ...mockPracticeProblem, id: Number(params.problemId), ...problem,
      ...(state.accepted && { solved: true, complexity: "O(n)" }),
    })),
    http.get(`${API}/submissions/903/result`, () => {
      const status = results[Math.min(state.polls, results.length - 1)];
      state.polls += 1;
      state.accepted ||= status === "accepted";
      return HttpResponse.json({
        submission_id: 903, status, passed_count: status === "accepted" ? 10 : 0, total_testcases: 10, compile_output: null,
      });
    }),
    http.post(`${API}/practice/submissions/903/regrade`, () => {
      state.regraded += 1;
      return HttpResponse.json({ submission_id: 903, status: "pending" }, { status: 202 });
    }),
  );
  return state;
}

const editor = () => screen.getByLabelText("Mã nguồn bài nộp");
const submitButton = () => screen.getByRole("button", { name: /Nộp bài/ });
const PASSED_TEXT = "Bạn đã qua chặng 2: Mảng và chuỗi!";

async function renderPage(queryClient?: QueryClient) {
  const user = userEvent.setup();
  renderWithProviders(<PracticeProblemPage />, { queryClient });
  await screen.findByText(mockPracticeProblem.description);
  await screen.findByRole("link", { name: "Chặng 2: Mảng và chuỗi" });
  return user;
}

beforeEach(() => {
  Element.prototype.scrollIntoView = vi.fn(); // jsdom không có
  window.localStorage.clear();
  resetLocaleStore();
  route.id = "102";
  toast.error.mockReset();
  toast.success.mockReset();
});

describe("PracticeProblemPage: đề bài", () => {
  it("che gợi ý, chưa giải thì không hiện độ phức tạp, có link về chặng", async () => {
    mockApi();
    await renderPage();

    expect(screen.getByRole("heading", { name: "Đếm nguyên âm", level: 1 })).toBeInTheDocument();
    expect(screen.queryByText("Duyệt từng ký tự.")).not.toBeInTheDocument();
    expect(screen.queryByText("Độ phức tạp")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Chặng 2: Mảng và chuỗi" })).toHaveAttribute("href", "/student/practice/stages/2");
  });

  it("bài đã giải: có nhãn Đã giải và độ phức tạp", async () => {
    mockApi({ problem: { solved: true, complexity: "O(n)" } });
    await renderPage();

    expect(screen.getByText("Đã giải")).toBeInTheDocument();
    expect(screen.getByText("O(n)")).toBeInTheDocument();
  });

  it("bài không thuộc chặng nào thì link về lộ trình", async () => {
    mockApi({ problem: { stage_id: null } });
    renderWithProviders(<PracticeProblemPage />);

    expect(await screen.findByRole("link", { name: "Về lộ trình" })).toHaveAttribute("href", "/student/practice");
  });

  it.each(["404", "abc"])("bài không mở được (%s): báo không tìm thấy", async (id) => {
    route.id = id;
    server.use(http.get(`${API}/practice/problems/404`, () =>
      HttpResponse.json({ error_code: "NOT_FOUND", message: "Không tìm thấy bài tập" }, { status: 404 })));
    renderWithProviders(<PracticeProblemPage />);

    expect(await screen.findByText("Không mở được bài này")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Thử lại/ })).not.toBeInTheDocument();
  });
});

describe("PracticeProblemPage: qua chặng", () => {
  it("vừa qua chặng thì báo và có nút sang chặng kế", async () => {
    mockApi();
    const user = await renderPage();
    expect(screen.queryByText(PASSED_TEXT)).not.toBeInTheDocument();

    await user.click(submitButton());

    expect(await screen.findByText(PASSED_TEXT)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Sang chặng 3: Bảng băm" })).toHaveAttribute("href", "/student/practice/stages/3");
  });

  it("vùng đọc cho trình đọc màn hình có sẵn từ trước, sang bài khác thì xoá", async () => {
    mockApi();
    const user = userEvent.setup();
    const { container, rerender } = renderWithProviders(<PracticeProblemPage />);
    const live = () => container.querySelector(".sr-only[aria-live=polite]");
    await screen.findByRole("link", { name: "Chặng 2: Mảng và chuỗi" });
    const region = live();
    expect(region).toBeEmptyDOMElement();

    await user.click(submitButton());
    await waitFor(() => expect(region).toHaveTextContent(`${PASSED_TEXT} Chặng kế đã mở.`));
    expect(live()).toBe(region);

    route.id = "103";
    rerender(<PracticeProblemPage />);
    await waitFor(() => expect(live()).toBeInTheDocument());
    expect(live()).toBeEmptyDOMElement();
  });

  it("bài trước làm qua chặng, bài đang mở bị sai: không đọc thông báo", async () => {
    let graded = false; // bài 103 có kết quả thì bài 102 cũng vừa chấm xong và qua chặng
    mockApi({ results: ["pending"] });
    server.use(
      http.get(`${API}/practice/roadmap`, () => HttpResponse.json(graded ? AFTER_PASS : mockRoadmap)),
      http.post(`${API}/practice/problems/103/submissions`, () =>
        HttpResponse.json({ submission_id: 904, status: "pending" }, { status: 202 })),
      http.get(`${API}/submissions/904/result`, () => {
        graded = true;
        return HttpResponse.json({ submission_id: 904, status: "wrong_answer", passed_count: 1, total_testcases: 10, compile_output: null });
      }),
    );
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const user = userEvent.setup();
    const { container, rerender } = renderWithProviders(<PracticeProblemPage />, { queryClient });
    await screen.findByRole("link", { name: "Chặng 2: Mảng và chuỗi" });
    await user.click(submitButton());
    await screen.findByText("Kết quả bài nộp");

    route.id = "103";
    rerender(<PracticeProblemPage />);
    await waitFor(() => expect(screen.queryByText("Kết quả bài nộp")).not.toBeInTheDocument());
    await screen.findByText(mockPracticeProblem.description);
    await waitFor(() => expect(queryClient.isFetching()).toBe(0));
    await user.click(submitButton());

    expect(await screen.findByText("Sai kết quả")).toBeInTheDocument();
    await waitFor(() => expect(queryClient.getQueryData<Roadmap>(practiceKeys.roadmap())?.current_stage_id).toBe(3));
    await waitFor(() => expect(queryClient.isFetching()).toBe(0));
    expect(container.querySelector(".sr-only[aria-live=polite]")).toBeEmptyDOMElement();
    expect(screen.queryByText(PASSED_TEXT)).not.toBeInTheDocument();
  });

  it("nộp khi lộ trình còn đang tải: kết quả không phải chờ, vẫn báo qua chặng", async () => {
    mockApi({ results: ["pending", "accepted"] });
    let release = () => {};
    const gate = new Promise<void>((resolve) => { release = resolve; });
    server.use(http.get(`${API}/practice/roadmap`, async () => {
      await gate;
      return HttpResponse.json(mockRoadmap);
    }, { once: true }));
    const user = userEvent.setup();
    renderWithProviders(<PracticeProblemPage />);
    await screen.findByText(mockPracticeProblem.description);
    await user.click(submitButton());
    expect(await screen.findByText("Kết quả bài nộp")).toBeInTheDocument();
    release();

    expect(await screen.findByText(PASSED_TEXT, {}, { timeout: 4000 })).toBeInTheDocument();
  }, 15_000);

  it("lần tải lộ trình đầu bị lỗi: tải lại lúc nộp và vẫn báo qua chặng", async () => {
    mockApi({ results: ["pending", "accepted"] });
    server.use(http.get(`${API}/practice/roadmap`, () => HttpResponse.json({}, { status: 500 }), { once: true }));
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const user = userEvent.setup();
    renderWithProviders(<PracticeProblemPage />, { queryClient });
    await screen.findByText(mockPracticeProblem.description);
    await waitFor(() => expect(queryClient.getQueryState(practiceKeys.roadmap())?.status).toBe("error"));
    await user.click(submitButton());

    expect(await screen.findByText(PASSED_TEXT, {}, { timeout: 4000 })).toBeInTheDocument();
  }, 15_000);

  it.each(["đang tải", "bị lỗi"])("cache cũ, lộ trình mới %s lúc nộp: không báo nhầm chặng đã qua từ trước", async (situation) => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    queryClient.setQueryData(practiceKeys.roadmap(), mockRoadmap);
    mockApi({ before: AFTER_PASS });
    let release = () => {};
    const gate = new Promise<void>((resolve) => { release = resolve; });
    server.use(http.get(`${API}/practice/roadmap`, async () => {
      if (situation === "bị lỗi") return HttpResponse.json({}, { status: 500 });
      await gate;
      return HttpResponse.json(AFTER_PASS);
    }, { once: true }));
    const user = await renderPage(queryClient);
    if (situation === "bị lỗi") {
      await waitFor(() => expect(queryClient.getQueryState(practiceKeys.roadmap())?.status).toBe("error"));
    }
    await user.click(submitButton());

    await screen.findByRole("link", { name: "Về danh sách bài của chặng" });
    release();
    await waitFor(() => expect(queryClient.getQueryData<Roadmap>(practiceKeys.roadmap())?.current_stage_id).toBe(3));
    await waitFor(() => expect(queryClient.isFetching()).toBe(0));
    expect(screen.queryByText(PASSED_TEXT)).not.toBeInTheDocument();
  });

  it("qua chặng cuối: báo đã qua hết lộ trình", async () => {
    mockApi({ before: { stages: [FIRST, SECOND], current_stage_id: 2 }, after: ALL_PASSED });
    const user = await renderPage();
    await user.click(submitButton());

    expect(await screen.findByText(PASSED_TEXT)).toBeInTheDocument();
    expect(screen.getByText("Bạn đã qua hết các chặng của lộ trình.")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Sang chặng/ })).not.toBeInTheDocument();
  });

  it("nộp đúng nhưng chưa đủ điều kiện thì không báo qua chặng", async () => {
    const state = mockApi({ after: mockRoadmap });
    const user = await renderPage();
    await user.click(submitButton());

    expect(await screen.findByRole("link", { name: "Về danh sách bài của chặng" })).toBeInTheDocument();
    await waitFor(() => expect(state.roadmapCalls).toBe(2));
    expect(screen.queryByText(PASSED_TEXT)).not.toBeInTheDocument();
  });

  it("chặng đã qua từ trước: mở trang và nộp lại đều không báo", async () => {
    const state = mockApi({ before: AFTER_PASS });
    const user = await renderPage();
    expect(screen.queryByText(PASSED_TEXT)).not.toBeInTheDocument();
    await user.click(submitButton());

    await screen.findByRole("link", { name: "Về danh sách bài của chặng" });
    await waitFor(() => expect(state.roadmapCalls).toBe(2));
    expect(screen.queryByText(PASSED_TEXT)).not.toBeInTheDocument();
  });

  it("cache cũ ghi chặng đang mở, tải về đã qua: không báo nhầm", async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    queryClient.setQueryData(practiceKeys.roadmap(), mockRoadmap);
    const state = mockApi({ before: AFTER_PASS });
    const user = await renderPage(queryClient);
    await waitFor(() => expect(queryClient.getQueryData<Roadmap>(practiceKeys.roadmap())?.current_stage_id).toBe(3));
    await user.click(submitButton());

    await screen.findByRole("link", { name: "Về danh sách bài của chặng" });
    await waitFor(() => expect(state.roadmapCalls).toBe(2));
    expect(screen.queryByText(PASSED_TEXT)).not.toBeInTheDocument();
  });
});

describe("PracticeProblemPage: sau khi nộp", () => {
  it.each(["pending", "wrong_answer", "internal_error", "accepted"])("có link sang chi tiết bài nộp (%s), không cuộn khi không qua chặng", async (status) => {
    mockApi({ results: [status], after: mockRoadmap });
    const user = await renderPage();
    await user.click(submitButton());

    expect(await screen.findByRole("link", { name: "Xem chi tiết bài nộp" }))
      .toHaveAttribute("href", "/student/practice/history?submission=903");
    expect(Element.prototype.scrollIntoView).not.toHaveBeenCalled();
  });

  it("chấm quá 30 giây thì giải thích, có kết quả thì bỏ", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      let status = "pending";
      mockApi();
      server.use(http.get(`${API}/submissions/903/result`, () =>
        HttpResponse.json({ submission_id: 903, status, passed_count: 0, total_testcases: 10, compile_output: null })));
      const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
      renderWithProviders(<PracticeProblemPage />);
      await screen.findByText(mockPracticeProblem.description);
      await user.click(submitButton());
      await screen.findByText("Kết quả bài nộp");
      expect(screen.queryByText(/Máy chấm đang chậm/)).not.toBeInTheDocument();

      await act(() => vi.advanceTimersByTimeAsync(31_000));
      expect(screen.getByText(/Máy chấm đang chậm/)).toBeInTheDocument();

      status = "wrong_answer";
      await act(() => vi.advanceTimersByTimeAsync(2_000));
      expect(await screen.findByText("Sai kết quả")).toBeInTheDocument();
      expect(screen.queryByText(/Máy chấm đang chậm/)).not.toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  }, 15_000);
});

describe("PracticeProblemPage: lỗi", () => {
  it("internal_error: chấm lại được, chấm xong vẫn báo qua chặng", async () => {
    const state = mockApi({ results: ["internal_error", "pending", "accepted"] });
    const user = await renderPage();
    await user.click(submitButton());

    await user.click(await screen.findByRole("button", { name: "Chấm lại" }));

    expect(await screen.findByText(PASSED_TEXT, {}, { timeout: 4000 })).toBeInTheDocument();
    expect(state.regraded).toBe(1);
    expect(screen.queryByRole("button", { name: "Chấm lại" })).not.toBeInTheDocument();
    // Chờ poll thật (~1,5 giây) nên cho rộng hơn mặc định 5 giây khi CI tải nặng.
  }, 15_000);

  it("lúc nộp không lấy được lộ trình: chấm lại vẫn ghi mốc mới và báo qua chặng", async () => {
    const state = mockApi({ results: ["internal_error", "pending", "accepted"] });
    server.use(http.get(`${API}/practice/roadmap`, () =>
      state.polls === 0 ? HttpResponse.json({}, { status: 500 }) : undefined));
    const user = userEvent.setup();
    renderWithProviders(<PracticeProblemPage />);
    await screen.findByText(mockPracticeProblem.description);
    await user.click(submitButton());
    await screen.findByRole("link", { name: "Chặng 2: Mảng và chuỗi" });
    await user.click(await screen.findByRole("button", { name: "Chấm lại" }));

    expect(await screen.findByText(PASSED_TEXT, {}, { timeout: 4000 })).toBeInTheDocument();
  }, 15_000);

  it("chấm lại gặp 409 vì đã được chấm ở nơi khác: hiện trạng thái mới", async () => {
    mockApi({ results: ["internal_error", "accepted"] });
    server.use(http.post(`${API}/practice/submissions/903/regrade`, () =>
      HttpResponse.json({ error_code: "CONFLICT", message: "Chỉ chấm lại được bài bị lỗi" }, { status: 409 })));
    const user = await renderPage();
    await user.click(submitButton());
    await user.click(await screen.findByRole("button", { name: "Chấm lại" }));

    await waitFor(() => expect(screen.queryByRole("button", { name: "Chấm lại" })).not.toBeInTheDocument());
    expect(toast.error).toHaveBeenCalledWith("Chỉ chấm lại được bài bị lỗi");
  });

  it("chấm lại bị từ chối: báo lỗi và vẫn bấm lại được", async () => {
    mockApi({ results: ["internal_error"] });
    server.use(http.post(`${API}/practice/submissions/903/regrade`, () =>
      HttpResponse.json({ error_code: "CONFLICT", message: "Bạn có bài đang được chấm" }, { status: 409 })));
    const user = await renderPage();
    await user.click(submitButton());
    await user.click(await screen.findByRole("button", { name: "Chấm lại" }));

    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Bạn có bài đang được chấm"));
    expect(screen.getByRole("button", { name: "Chấm lại" })).toBeEnabled();
  });

  it("bài đang tắt luyện tập (409): hiện lý do, giữ nguyên code", async () => {
    mockApi();
    server.use(http.post(`${API}/practice/problems/102/submissions`, () =>
      HttpResponse.json({ error_code: "CONFLICT", message: "Bài tập đang tắt luyện tập" }, { status: 409 })));
    const user = await renderPage();
    await user.clear(editor());
    await user.paste("print(1)");
    await user.click(submitButton());

    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Bài tập đang tắt luyện tập"));
    expect(toast.error).toHaveBeenCalledTimes(1);
    expect(editor()).toHaveValue("print(1)");
    expect(submitButton()).toBeEnabled();
  });

  it("tải lại ngầm bị lỗi thì giữ code đang soạn", async () => {
    mockApi();
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const user = await renderPage(queryClient);
    await user.clear(editor());
    await user.paste("print(1)");

    server.use(
      http.get(`${API}/practice/problems/102`, () => HttpResponse.json({}, { status: 500 })),
      http.get(`${API}/practice/roadmap`, () => HttpResponse.json({}, { status: 500 })),
    );
    await queryClient.refetchQueries();

    await waitFor(() =>
      expect(queryClient.getQueryCache().getAll().filter((query) => query.state.status === "error")).toHaveLength(2));
    expect(editor()).toHaveValue("print(1)");
  });

  it("tiếng Anh: thông báo qua chặng bằng tiếng Anh", async () => {
    setStoredLocale("en");
    mockApi();
    const user = userEvent.setup();
    renderWithProviders(<LocaleProvider><PracticeProblemPage /></LocaleProvider>);
    await screen.findByRole("link", { name: "Stage 2: Arrays and strings" });
    await user.click(screen.getByRole("button", { name: /Submit/ }));

    expect(await screen.findByText("You passed stage 2: Arrays and strings!")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Go to stage 3: Hash tables" })).toBeInTheDocument();
  });
});

const LIT_TITLE = "Bạn vừa thắp lửa!";
const LIT_DAYS = "Chuỗi của bạn: 4 ngày.";

/** Như `mockApi`, thêm lửa: `today` trước khi có bài `accepted`, sau đó là `lit`. */
function mockStreakApi({
  today = mockToday, lit = mockTodayLit, ...options
}: Parameters<typeof mockApi>[0] & { today?: Today; lit?: Today } = {}) {
  const state = mockApi({ after: mockRoadmap, ...options });
  server.use(http.get(`${API}/practice/today`, () => HttpResponse.json(state.accepted ? lit : today)));
  return state;
}

const newClient = () => new QueryClient({ defaultOptions: { queries: { retry: false } } });

/** Chờ kết quả "đúng" hiện ra và mọi dữ liệu tải lại xong. */
async function settled(queryClient: QueryClient) {
  await screen.findByRole("link", { name: "Về danh sách bài của chặng" });
  await waitFor(() => expect(queryClient.isFetching()).toBe(0));
}

const todayLit = (queryClient: QueryClient) => queryClient.getQueryData<Today>(practiceKeys.today())?.streak.lit_today;

describe("PracticeProblemPage: thắp lửa", () => {
  it("lần đầu trong ngày: báo số ngày mới, đọc qua vùng có sẵn, cuộn một lần", async () => {
    mockStreakApi();
    const user = await renderPage();
    const regions = () => [...document.querySelectorAll(".sr-only[aria-live=polite]")];
    const before = regions();
    expect(before).toHaveLength(2);
    before.forEach((region) => expect(region).toBeEmptyDOMElement());

    await user.click(submitButton());

    expect(await screen.findByText(LIT_TITLE)).toBeInTheDocument();
    expect(screen.getByText(LIT_DAYS)).toBeInTheDocument();
    expect(regions()).toEqual(before);
    expect(before[1]).toHaveTextContent(`${LIT_TITLE} ${LIT_DAYS}`);
    await waitFor(() => expect(Element.prototype.scrollIntoView).toHaveBeenCalledTimes(1));
  });

  it("nộp đúng lần nữa trên cùng trang: không báo lại", async () => {
    mockStreakApi();
    const queryClient = newClient();
    const user = await renderPage(queryClient);
    await user.click(submitButton());
    await screen.findByText(LIT_TITLE);
    await waitFor(() => expect(queryClient.isFetching()).toBe(0));
    await user.click(screen.getByRole("button", { name: "Tiếp tục" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    // Đóng màn nhóm lửa thì khung báo vẫn ở lại trang.
    expect(screen.getByText(LIT_TITLE)).toBeInTheDocument();

    await user.click(submitButton());
    await settled(queryClient);

    expect(screen.queryByText(LIT_TITLE)).not.toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("hôm nay đã thắp từ trước (bài thứ hai trong ngày): không báo", async () => {
    mockStreakApi({ today: mockTodayLit });
    const queryClient = newClient();
    const user = await renderPage(queryClient);
    await user.click(submitButton());
    await settled(queryClient);

    expect(screen.queryByText(LIT_TITLE)).not.toBeInTheDocument();
  });

  it("nộp sai thì không báo, kể cả khi lửa được thắp ở nơi khác", async () => {
    mockStreakApi({ results: ["wrong_answer"] });
    const queryClient = newClient();
    const user = await renderPage(queryClient);
    await user.click(submitButton());
    await screen.findByText("Sai kết quả");
    server.use(http.get(`${API}/practice/today`, () => HttpResponse.json(mockTodayLit)));
    await act(() => queryClient.refetchQueries());

    expect(todayLit(queryClient)).toBe(true);
    expect(screen.queryByText(LIT_TITLE)).not.toBeInTheDocument();
  });

  it("chấm xong sau nửa đêm: ngày mới chưa thắp thì không báo", async () => {
    mockStreakApi({ lit: { ...mockToday, date: "2027-01-16" } });
    const queryClient = newClient();
    const user = await renderPage(queryClient);
    await user.click(submitButton());
    await settled(queryClient);

    expect(screen.queryByText(LIT_TITLE)).not.toBeInTheDocument();
  });

  it("đã sang ngày khác: lửa của ngày mới không so với mốc ngày cũ", async () => {
    mockStreakApi({ lit: { ...mockTodayLit, date: "2027-01-16" } });
    const queryClient = newClient();
    const user = await renderPage(queryClient);
    await user.click(submitButton());
    await settled(queryClient);

    expect(screen.queryByText(LIT_TITLE)).not.toBeInTheDocument();
  });

  it.each(["đang tải", "bị lỗi"])("cache cũ ghi chưa thắp, dữ liệu mới %s lúc nộp: không báo nhầm", async (situation) => {
    const queryClient = newClient();
    queryClient.setQueryData(practiceKeys.today(), mockToday);
    mockStreakApi({ today: mockTodayLit });
    let release = () => {};
    const gate = new Promise<void>((resolve) => { release = resolve; });
    server.use(http.get(`${API}/practice/today`, async () => {
      if (situation === "bị lỗi") return HttpResponse.json({}, { status: 500 });
      await gate;
      return HttpResponse.json(mockTodayLit);
    }, { once: true }));
    const user = await renderPage(queryClient);
    if (situation === "bị lỗi") {
      await waitFor(() => expect(queryClient.getQueryState(practiceKeys.today())?.status).toBe("error"));
    }
    await user.click(submitButton());
    await screen.findByRole("link", { name: "Về danh sách bài của chặng" });
    release();
    await waitFor(() => expect(queryClient.isFetching()).toBe(0));

    expect(todayLit(queryClient)).toBe(true);
    expect(screen.queryByText(LIT_TITLE)).not.toBeInTheDocument();
  });

  it("lần tải lửa đầu bị lỗi: tải lại lúc nộp và vẫn báo", async () => {
    mockStreakApi({ results: ["pending", "accepted"] });
    server.use(http.get(`${API}/practice/today`, () => HttpResponse.json({}, { status: 500 }), { once: true }));
    const queryClient = newClient();
    const user = await renderPage(queryClient);
    await waitFor(() => expect(queryClient.getQueryState(practiceKeys.today())?.status).toBe("error"));
    await user.click(submitButton());

    expect(await screen.findByText(LIT_TITLE, {}, { timeout: 4000 })).toBeInTheDocument();
  }, 15_000);

  it("chấm lại bài lỗi hệ thống rồi đúng thì báo", async () => {
    // Như backend: ngay sau khi chấm lại bài còn đang chấm.
    mockStreakApi({ results: ["internal_error", "pending", "accepted"] });
    const user = await renderPage();
    await user.click(submitButton());
    await user.click(await screen.findByRole("button", { name: "Chấm lại" }));

    expect(await screen.findByText(LIT_TITLE, {}, { timeout: 4000 })).toBeInTheDocument();
  }, 15_000);

  it.each(["lửa về trước", "lộ trình về trước"])("vừa qua chặng vừa thắp lửa (%s): qua chặng đứng trên và chỉ nó cuộn", async (order) => {
    const state = mockStreakApi({ after: AFTER_PASS });
    let release = () => {};
    const gate = new Promise<void>((resolve) => { release = resolve; });
    const slow = order === "lửa về trước" ? "roadmap" : "today";
    server.use(http.get(`${API}/practice/${slow}`, async () => {
      if (!state.accepted) return HttpResponse.json(slow === "roadmap" ? mockRoadmap : mockToday);
      await gate;
      return HttpResponse.json(slow === "roadmap" ? AFTER_PASS : mockTodayLit);
    }));
    const scrolled: (string | null)[] = [];
    Element.prototype.scrollIntoView = vi.fn(function (this: Element) { scrolled.push(this.textContent); });
    const user = await renderPage();
    await user.click(submitButton());
    await screen.findByText(slow === "roadmap" ? LIT_TITLE : PASSED_TEXT);
    release();

    const passed = await screen.findByText(PASSED_TEXT);
    const lit = await screen.findByText(LIT_TITLE);
    expect(passed.compareDocumentPosition(lit) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    // Lộ trình về trước thì qua chặng đã cuộn xong khi lửa mới về.
    await waitFor(() => expect(scrolled).toHaveLength(1));
    expect(scrolled[0]).toContain(PASSED_TEXT);

    await user.click(screen.getByRole("button", { name: "Tiếp tục" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(screen.getByText(PASSED_TEXT)).toBeInTheDocument();
    expect(scrolled).toHaveLength(1);
  });

  it("tiếng Anh, chuỗi 1 ngày dùng số ít", async () => {
    setStoredLocale("en");
    mockStreakApi({ lit: { ...mockTodayLit, streak: { ...mockTodayLit.streak, current: 1 } } });
    const user = userEvent.setup();
    renderWithProviders(<LocaleProvider><PracticeProblemPage /></LocaleProvider>);
    await screen.findByRole("link", { name: "Stage 2: Arrays and strings" });
    await user.click(screen.getByRole("button", { name: /Submit/ }));

    expect(await screen.findByText("You lit your streak!")).toBeInTheDocument();
    expect(screen.getByText("Your streak is now 1 day.")).toBeInTheDocument();
  });
});
