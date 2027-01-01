/** Lịch sử luyện tập `/student/practice/history`: danh sách phân trang và chi tiết (`?submission=`). */
import { beforeEach, describe, expect, it, vi } from "vitest";
import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient } from "@tanstack/react-query";
import { http, HttpResponse } from "msw";

import PracticeHistoryPage from "@/app/(dashboard)/student/practice/history/page";
import { LocaleProvider, resetLocaleStore, setStoredLocale } from "@/lib/i18n";
import { practiceKeys } from "@/lib/hooks/use-practice";
import {
  mockPracticeSubmissionDetail, mockPracticeSubmissions, mockRoadmap, mockRoadmapStages, mockToday, mockTodayLit,
} from "@/test/fixtures/practice";
import { server } from "@/test/mocks/server";
import { renderWithProviders } from "@/test/utils/render";

const route = vi.hoisted(() => ({ search: "" }));
vi.mock("next/navigation", () => ({
  usePathname: () => "/student/practice/history",
  useSearchParams: () => new URLSearchParams(route.search),
}));
const toast = vi.hoisted(() => ({ error: vi.fn(), success: vi.fn() }));
vi.mock("sonner", () => ({ toast }));

const API = "http://localhost:8000";
const HISTORY = "/student/practice/history";

beforeEach(() => {
  Element.prototype.scrollIntoView = vi.fn(); // jsdom không có
  window.localStorage.clear();
  resetLocaleStore();
  route.search = "";
  toast.error.mockReset();
});

describe("PracticeHistoryPage: danh sách", () => {
  it("liệt kê bài nộp kèm link chi tiết; một trang thì không có phân trang", async () => {
    renderWithProviders(<PracticeHistoryPage />);

    const row = await screen.findByRole("link", { name: /Đếm nguyên âm/ });
    expect(row).toHaveAttribute("href", `${HISTORY}?submission=902`);
    expect(within(row).getByText("4/10 test")).toBeInTheDocument();
    expect(within(row).getByText("30/12/2026 20:15")).toBeInTheDocument();
    expect(screen.queryByRole("navigation", { name: "Phân trang" })).not.toBeInTheDocument();
  });

  it("bài lỗi hệ thống chưa có kết quả thật nên không hiện số test đạt", async () => {
    server.use(http.get(`${API}/practice/submissions`, () => HttpResponse.json({
      items: [{ ...mockPracticeSubmissions[0], status: "internal_error", passed_count: 0 }], total: 1, page: 1, page_size: 20,
    })));
    renderWithProviders(<PracticeHistoryPage />);

    expect(await screen.findByText("Lỗi hệ thống")).toBeInTheDocument();
    expect(screen.queryByText(/0\/10/)).not.toBeInTheDocument();
  });

  it("phân trang theo URL và giữ số trang khi mở chi tiết", async () => {
    route.search = "page=2";
    const pages: (string | null)[] = [];
    server.use(http.get(`${API}/practice/submissions`, ({ request }) => {
      pages.push(new URL(request.url).searchParams.get("page"));
      return HttpResponse.json({ items: mockPracticeSubmissions, total: 45, page: 2, page_size: 20 });
    }));
    renderWithProviders(<PracticeHistoryPage />);

    const nav = await screen.findByRole("navigation", { name: "Phân trang" });
    expect(within(nav).getByText("Trang 2/3")).toBeInTheDocument();
    expect(within(nav).getByRole("link", { name: "Trang trước" })).toHaveAttribute("href", HISTORY);
    expect(within(nav).getByRole("link", { name: "Trang sau" })).toHaveAttribute("href", `${HISTORY}?page=3`);
    expect(screen.getByRole("link", { name: /Tổng mảng/ })).toHaveAttribute("href", `${HISTORY}?page=2&submission=901`);
    expect(pages).toEqual(["2"]);
  });

  it("trang đầu và trang cuối không có link ra ngoài phạm vi", async () => {
    route.search = "page=3";
    server.use(http.get(`${API}/practice/submissions`, () =>
      HttpResponse.json({ items: mockPracticeSubmissions, total: 45, page: 3, page_size: 20 })));
    renderWithProviders(<PracticeHistoryPage />);

    await screen.findByRole("link", { name: "Trang trước" });
    expect(screen.queryByRole("link", { name: "Trang sau" })).not.toBeInTheDocument();
  });

  it("số trang quá lớn: vẫn có đường quay về trang có dữ liệu", async () => {
    route.search = "page=9";
    renderWithProviders(<PracticeHistoryPage />);

    expect(await screen.findByText("Trang này không có bài nộp")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Về trang đầu" })).toHaveAttribute("href", HISTORY);
  });

  it.each(["page=abc", "page=-1", "page=0"])("số trang không hợp lệ (%s) thì xem trang 1", async (search) => {
    route.search = search;
    renderWithProviders(<PracticeHistoryPage />);

    expect(await screen.findByRole("link", { name: /Đếm nguyên âm/ })).toBeInTheDocument();
  });

  it("chưa nộp bài nào: mời vào lộ trình", async () => {
    server.use(http.get(`${API}/practice/submissions`, () => HttpResponse.json({ items: [], total: 0, page: 1, page_size: 20 })));
    renderWithProviders(<PracticeHistoryPage />);

    expect(await screen.findByText("Bạn chưa luyện bài nào")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Mở lộ trình" })).toHaveAttribute("href", "/student/practice");
  });

  it("tải lại ngầm bị lỗi thì vẫn giữ danh sách", async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    renderWithProviders(<PracticeHistoryPage />, { queryClient });
    await screen.findByRole("link", { name: /Đếm nguyên âm/ });

    server.use(http.get(`${API}/practice/submissions`, () => HttpResponse.json({}, { status: 500 })));
    await queryClient.refetchQueries();

    await waitFor(() => expect(queryClient.getQueryCache().getAll().some((query) => query.state.status === "error")).toBe(true));
    expect(screen.getByRole("link", { name: /Đếm nguyên âm/ })).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("lỗi tải: hiện khung lỗi", async () => {
    server.use(http.get(`${API}/practice/submissions`, () => HttpResponse.json({}, { status: 500 })));
    renderWithProviders(<PracticeHistoryPage />);

    expect(await screen.findByRole("alert")).toBeInTheDocument();
  });
});

describe("PracticeHistoryPage: chi tiết", () => {
  it("hiện kết quả, mã nguồn và quay về đúng trang danh sách", async () => {
    route.search = "page=2&submission=902";
    renderWithProviders(<PracticeHistoryPage />);

    expect(await screen.findByRole("heading", { name: "Đếm nguyên âm", level: 1 })).toBeInTheDocument();
    expect(screen.getByText(/def count_vowels/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Lịch sử luyện tập" })).toHaveAttribute("href", `${HISTORY}?page=2`);
    expect(screen.getByRole("link", { name: "Làm lại bài này" })).toHaveAttribute("href", "/student/practice/problems/102");
    expect(screen.queryByText(/Testcase của đề đã thay đổi/)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Chấm lại" })).not.toBeInTheDocument();
  });

  it("báo khi testcase của đề đã đổi sau lần nộp", async () => {
    route.search = "submission=902";
    server.use(http.get(`${API}/practice/submissions/902`, () =>
      HttpResponse.json({ ...mockPracticeSubmissionDetail, testcase_results: [], testcases_changed: true })));
    renderWithProviders(<PracticeHistoryPage />);

    expect(await screen.findByText(/Testcase của đề đã thay đổi/)).toBeInTheDocument();
  });

  it("internal_error: chấm lại tới khi có kết quả, báo nếu vừa qua chặng", async () => {
    route.search = "submission=902";
    let regraded = false;
    let polls = 0; // như backend: lần tải đầu sau khi chấm lại vẫn đang chấm
    server.use(
      http.get(`${API}/practice/submissions/902`, () => {
        const status = !regraded ? "internal_error" : (polls += 1) === 1 ? "pending" : "accepted";
        return HttpResponse.json({ ...mockPracticeSubmissionDetail, status, passed_count: 0, testcase_results: [] });
      }),
      http.post(`${API}/practice/submissions/902/regrade`, () => {
        regraded = true;
        return HttpResponse.json({ submission_id: 902, status: "pending" }, { status: 202 });
      }),
      http.get(`${API}/practice/roadmap`, () => HttpResponse.json(polls > 1
        ? { stages: [mockRoadmapStages[0], { ...mockRoadmapStages[1], status: "passed" }, { ...mockRoadmapStages[2], status: "unlocked" }], current_stage_id: 3 }
        : mockRoadmap)),
    );
    renderWithProviders(<PracticeHistoryPage />);

    await userEvent.click(await screen.findByRole("button", { name: "Chấm lại" }));

    expect(await screen.findByText("Bạn đã qua chặng 2: Mảng và chuỗi!", {}, { timeout: 4000 })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Chấm lại" })).not.toBeInTheDocument();
  }, 15_000);

  it("mở trang lúc bài đang chấm: chấm xong thì báo vừa qua chặng", async () => {
    route.search = "submission=902";
    let polls = 0;
    server.use(
      http.get(`${API}/practice/submissions/902`, () => {
        polls += 1;
        return HttpResponse.json({ ...mockPracticeSubmissionDetail, status: polls > 1 ? "accepted" : "pending", testcase_results: [] });
      }),
      http.get(`${API}/practice/roadmap`, () => HttpResponse.json(polls > 1
        ? { stages: [mockRoadmapStages[0], { ...mockRoadmapStages[1], status: "passed" }, { ...mockRoadmapStages[2], status: "unlocked" }], current_stage_id: 3 }
        : mockRoadmap)),
    );
    renderWithProviders(<PracticeHistoryPage />);

    expect(await screen.findByText("Bạn đã qua chặng 2: Mảng và chuỗi!", {}, { timeout: 4000 })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Sang chặng 3: Bảng băm" })).toBeInTheDocument();
  }, 15_000);

  it("bài khác làm qua chặng, bài đang xem bị sai: không đọc thông báo", async () => {
    route.search = "submission=902";
    let polls = 0;
    let passedLoaded = false;
    server.use(
      http.get(`${API}/practice/submissions/902`, () => {
        polls += 1;
        return HttpResponse.json({ ...mockPracticeSubmissionDetail, status: polls > 1 ? "wrong_answer" : "pending", testcase_results: [] });
      }),
      http.get(`${API}/practice/roadmap`, () => {
        if (polls <= 1) return HttpResponse.json(mockRoadmap);
        passedLoaded = true;
        return HttpResponse.json({ stages: [mockRoadmapStages[0], { ...mockRoadmapStages[1], status: "passed" }, { ...mockRoadmapStages[2], status: "unlocked" }], current_stage_id: 3 });
      }),
    );
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const { container } = renderWithProviders(<PracticeHistoryPage />, { queryClient });

    expect(await screen.findByText("Sai kết quả", {}, { timeout: 4000 })).toBeInTheDocument();
    await waitFor(() => expect(passedLoaded).toBe(true));
    await waitFor(() => expect(queryClient.isFetching()).toBe(0));
    expect(container.querySelector(".sr-only[aria-live=polite]")).toBeEmptyDOMElement();
  }, 15_000);

  it.each(["mở lúc đang chấm", "chấm lại"])("%s: chấm đúng thì báo vừa thắp lửa", async (situation) => {
    route.search = "submission=902";
    let regraded = situation === "mở lúc đang chấm";
    let polls = 0;
    server.use(
      http.get(`${API}/practice/submissions/902`, () => {
        const status = !regraded ? "internal_error" : (polls += 1) === 1 ? "pending" : "accepted";
        return HttpResponse.json({ ...mockPracticeSubmissionDetail, status, testcase_results: [] });
      }),
      http.post(`${API}/practice/submissions/902/regrade`, () => {
        regraded = true;
        return HttpResponse.json({ submission_id: 902, status: "pending" }, { status: 202 });
      }),
      http.get(`${API}/practice/today`, () => HttpResponse.json(polls > 1 ? mockTodayLit : mockToday)),
    );
    renderWithProviders(<PracticeHistoryPage />);
    if (situation === "chấm lại") await userEvent.click(await screen.findByRole("button", { name: "Chấm lại" }));

    expect(await screen.findByText("Bạn vừa thắp lửa!", {}, { timeout: 4000 })).toBeInTheDocument();
    expect(screen.getByText("Chuỗi của bạn: 4 ngày.")).toBeInTheDocument();
  }, 15_000);

  it("xem bài đã đúng từ trước, lửa được thắp ở nơi khác: không báo", async () => {
    route.search = "submission=902";
    let lit = false;
    server.use(
      http.get(`${API}/practice/submissions/902`, () =>
        HttpResponse.json({ ...mockPracticeSubmissionDetail, status: "accepted" })),
      http.get(`${API}/practice/today`, () => HttpResponse.json(lit ? mockTodayLit : mockToday)),
    );
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    renderWithProviders(<PracticeHistoryPage />, { queryClient });
    await screen.findByText(/def count_vowels/);
    await waitFor(() => expect(queryClient.isFetching()).toBe(0));
    lit = true;
    await act(() => queryClient.refetchQueries());

    expect(queryClient.getQueryData(practiceKeys.today())).toEqual(mockTodayLit);
    expect(screen.queryByText("Bạn vừa thắp lửa!")).not.toBeInTheDocument();
  });

  it("tải lại ngầm bị lỗi thì vẫn giữ chi tiết", async () => {
    route.search = "submission=902";
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    renderWithProviders(<PracticeHistoryPage />, { queryClient });
    await screen.findByText(/def count_vowels/);

    server.use(http.get(`${API}/practice/submissions/902`, () => HttpResponse.json({}, { status: 500 })));
    await queryClient.refetchQueries();

    await waitFor(() => expect(queryClient.getQueryCache().getAll().some((query) => query.state.status === "error")).toBe(true));
    expect(screen.getByText(/def count_vowels/)).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("chấm lại bị từ chối thì báo lỗi", async () => {
    route.search = "submission=902";
    server.use(
      http.get(`${API}/practice/submissions/902`, () => HttpResponse.json({ ...mockPracticeSubmissionDetail, status: "internal_error" })),
      http.post(`${API}/practice/submissions/902/regrade`, () =>
        HttpResponse.json({ error_code: "CONFLICT", message: "Bạn có bài đang được chấm" }, { status: 409 })),
    );
    renderWithProviders(<PracticeHistoryPage />);
    await userEvent.click(await screen.findByRole("button", { name: "Chấm lại" }));

    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Bạn có bài đang được chấm"));
  });

  it.each(["999", "abc"])("bài nộp không tồn tại (%s): báo không tìm thấy", async (id) => {
    route.search = `submission=${id}`;
    renderWithProviders(<PracticeHistoryPage />);

    expect(await screen.findByText("Không tìm thấy bài nộp")).toBeInTheDocument();
  });

  it("tiếng Anh", async () => {
    setStoredLocale("en");
    route.search = "submission=902";
    server.use(http.get(`${API}/practice/submissions/902`, () =>
      HttpResponse.json({ ...mockPracticeSubmissionDetail, testcases_changed: true })));
    renderWithProviders(<LocaleProvider><PracticeHistoryPage /></LocaleProvider>);

    expect(await screen.findByText(/test cases have changed/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Try this problem again" })).toBeInTheDocument();
  });
});
