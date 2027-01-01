/** Khung lửa và bài hôm nay: gọi API thật qua axios + MSW. */
import { beforeEach, describe, expect, it, vi } from "vitest";
import { act, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { onlineManager, QueryClient } from "@tanstack/react-query";
import { http, HttpResponse } from "msw";

import { TodayPanel } from "./today-panel";
import { LocaleProvider, resetLocaleStore, setStoredLocale } from "@/lib/i18n";
import type { Today } from "@/lib/types/practice";
import {
  makeCalendar,
  mockDailyProblems,
  mockToday,
  mockTodayDone,
  mockTodayFailed,
  mockTodayGrading,
  mockTodayLit,
  mockTodayNoProblem,
  mockTodayNoStreak,
} from "@/test/fixtures/practice";
import { server } from "@/test/mocks/server";
import { renderWithProviders } from "@/test/utils/render";

const API = "http://localhost:8000";

async function renderPanel(today: Today = mockToday) {
  server.use(http.get(`${API}/practice/today`, () => HttpResponse.json(today)));
  const view = renderWithProviders(<LocaleProvider><TodayPanel /></LocaleProvider>);
  await screen.findByRole("list", { name: /30 ngày gần đây|Last 30 days/ });
  return view;
}

const cells = () => within(screen.getByRole("list", { name: /30 ngày gần đây|Last 30 days/ })).getAllByRole("img");

beforeEach(() => {
  window.localStorage.clear();
  resetLocaleStore();
});

describe("TodayPanel: lửa", () => {
  it("chưa thắp: chuỗi, kỷ lục, lượt đóng băng và lời nhắc giữ chuỗi", async () => {
    await renderPanel();

    expect(screen.getByText("3 ngày")).toBeInTheDocument();
    expect(screen.getByText("Kỷ lục: 9 ngày")).toBeInTheDocument();
    expect(screen.getByText("Lượt đóng băng còn lại: 1/2")).toBeInTheDocument();
    expect(screen.getByText("Chưa thắp lửa", { selector: "p" })).toBeInTheDocument();
    expect(screen.getByText(/để giữ chuỗi/)).toBeInTheDocument();
    expect(screen.getByTestId("streak-flame")).toHaveAttribute("data-lit", "false");
  });

  it("chuỗi 0: mời bắt đầu chuỗi", async () => {
    await renderPanel(mockTodayNoStreak);

    expect(screen.getByText("0 ngày")).toBeInTheDocument();
    expect(screen.getByText(/để bắt đầu chuỗi/)).toBeInTheDocument();
    expect(screen.queryByText(/để giữ chuỗi/)).not.toBeInTheDocument();
  });

  it("đã thắp nhưng bài hôm nay chưa xong: hai phần độc lập", async () => {
    await renderPanel(mockTodayLit);

    expect(screen.getByText("Đã thắp lửa hôm nay")).toBeInTheDocument();
    expect(screen.getByText("Hẹn bạn ngày mai nhé!")).toBeInTheDocument();
    expect(screen.getByTestId("streak-flame")).toHaveAttribute("data-lit", "true");
    expect(screen.getByRole("link", { name: "Làm bài" })).toBeInTheDocument();
    expect(screen.queryByText("Bạn đã xong bài hôm nay")).not.toBeInTheDocument();
  });

  it("bài hôm nay đã xong mà chưa thắp: vẫn báo xong, lửa vẫn xám", async () => {
    await renderPanel({ ...mockToday, problem: { ...mockDailyProblems.stage, done: true } });

    expect(screen.getByText("Bạn đã xong bài hôm nay")).toBeInTheDocument();
    expect(screen.getByTestId("streak-flame")).toHaveAttribute("data-lit", "false");
  });

  it("đang chấm: báo đang chấm, không nhắc giữ chuỗi", async () => {
    await renderPanel(mockTodayGrading);

    expect(screen.getByRole("status")).toHaveTextContent("đang được chấm");
    expect(screen.queryByText(/để giữ chuỗi/)).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Tới lịch sử để chấm lại" })).not.toBeInTheDocument();
  });

  it("máy chấm lỗi: báo lửa được giữ, dẫn tới lịch sử luyện tập", async () => {
    await renderPanel(mockTodayFailed);

    expect(screen.getByRole("status")).toHaveTextContent("bạn chưa bị mất lửa");
    expect(screen.getByRole("link", { name: "Tới lịch sử để chấm lại" })).toHaveAttribute("href", "/student/practice/history");
    expect(screen.queryByText(/để giữ chuỗi/)).not.toBeInTheDocument();
  });

  it("đã thắp mà bài hôm qua còn lỗi chấm: vẫn báo cả hai", async () => {
    await renderPanel({ ...mockTodayLit, streak: { ...mockTodayLit.streak, waiting: "failed" } });

    expect(screen.getByText("Đã thắp lửa hôm nay")).toBeInTheDocument();
    expect(screen.getByText("Hẹn bạn ngày mai nhé!")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Tới lịch sử để chấm lại" })).toBeInTheDocument();
  });
});

describe("TodayPanel: lịch 30 ngày", () => {
  it("mỗi ngày có nhãn đọc được, bốn trạng thái khác ký hiệu", async () => {
    await renderPanel({
      ...mockToday,
      streak: { ...mockToday.streak, calendar: makeCalendar({ 1: "lit", 2: "frozen", 3: "pending" }) },
    });

    const days = cells();
    expect(days).toHaveLength(30);
    expect(days[29]).toHaveAccessibleName("Hôm nay: Chưa thắp lửa");
    expect(days[28]).toHaveAccessibleName("14/1: Có lửa");
    expect(days[27]).toHaveAccessibleName("13/1: Đóng băng");
    expect(days[26]).toHaveAccessibleName("12/1: Đang chờ chấm");
    expect(days[25]).toHaveAccessibleName("11/1: Không có lửa");
    // Không dựa vào màu: mỗi trạng thái một hình riêng.
    const shapes = [28, 27, 26, 25].map((index) => days[index].querySelector("svg")?.getAttribute("class")?.match(/lucide-[a-z-]+/)?.[0]);
    expect(new Set(shapes).size).toBe(4);
  });

  it("chỉ ô hôm nay có viền ngoài; chú giải ẩn với trình đọc màn hình", async () => {
    await renderPanel();

    const days = cells();
    expect(days[29]).toHaveClass("ring-2");
    expect(days[28]).not.toHaveClass("ring-2");
    expect(screen.getAllByRole("list")).toHaveLength(1);
  });

  it("định dạng ngày theo UTC để máy ở múi giờ âm không lùi một ngày", async () => {
    // Tự thay rồi trả lại: `vi.spyOn` trên hàm dựng này không khôi phục sạch.
    const Original = Intl.DateTimeFormat;
    const format = vi.fn(function (locale?: string, options?: Intl.DateTimeFormatOptions) {
      return new Original(locale, options);
    });
    Intl.DateTimeFormat = format as unknown as typeof Intl.DateTimeFormat;
    try {
      await renderPanel();
      expect(format).toHaveBeenCalledWith("vi-VN", expect.objectContaining({ timeZone: "UTC" }));
    } finally {
      Intl.DateTimeFormat = Original;
    }
  });

  it("hôm nay đang chờ chấm thì đọc đúng trạng thái đó", async () => {
    await renderPanel(mockTodayGrading);
    expect(cells()[29]).toHaveAccessibleName("Hôm nay: Đang chờ chấm");
  });
});

describe("TodayPanel: bài hôm nay", () => {
  it.each([
    ["stage", "Bài tiếp theo trong chặng bạn đang học."],
    ["extra", "Bài làm thêm ở chặng bạn đã mở."],
    ["bank", "Bài mới từ ngân hàng đề, vừa sức bạn."],
    ["review", "Ôn lại một bài bạn đã giải."],
  ] as const)("nguồn %s: tên, level, lý do và nút làm bài", async (source, reason) => {
    const problem = mockDailyProblems[source];
    await renderPanel({ ...mockToday, problem });

    expect(screen.getByRole("heading", { name: problem.title })).toBeInTheDocument();
    expect(screen.getByText({ easy: "Dễ", medium: "Trung bình", hard: "Khó" }[problem.level]!)).toBeInTheDocument();
    expect(screen.getByText(reason)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Làm bài" })).toHaveAttribute("href", `/student/practice/problems/${problem.problem_id}`);
  });

  it("đã xong: hiện trạng thái xong và nút tới lộ trình", async () => {
    await renderPanel(mockTodayDone);

    expect(screen.getByText("Bạn đã xong bài hôm nay")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Tới lộ trình" })).toHaveAttribute("href", "/student/practice");
    expect(screen.queryByRole("link", { name: "Làm bài" })).not.toBeInTheDocument();
  });

  it("tắt nút tới lộ trình khi đang ở chính trang đó", async () => {
    server.use(http.get(`${API}/practice/today`, () => HttpResponse.json(mockTodayDone)));
    renderWithProviders(<TodayPanel showRoadmapLink={false} />);

    expect(await screen.findByText("Bạn đã xong bài hôm nay")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Tới lộ trình" })).not.toBeInTheDocument();
  });

  it("không có bài: báo chưa có bài, lửa vẫn hiện", async () => {
    await renderPanel(mockTodayNoProblem);

    expect(screen.getByText("Hôm nay chưa có bài")).toBeInTheDocument();
    expect(screen.getByText("3 ngày")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Làm bài" })).not.toBeInTheDocument();
  });
});

describe("TodayPanel: tải và ngôn ngữ", () => {
  it("đang tải thì báo bận; lỗi thì thử lại được", async () => {
    server.use(http.get(`${API}/practice/today`, () => HttpResponse.json({}, { status: 500 }), { once: true }));
    renderWithProviders(<TodayPanel />);
    expect(screen.getByLabelText("Đang tải bài hôm nay")).toHaveAttribute("aria-busy", "true");

    expect(await screen.findByRole("alert")).toHaveTextContent("Không tải được lửa và bài hôm nay.");
    await userEvent.click(screen.getByRole("button", { name: "Thử lại" }));

    expect(await screen.findByRole("link", { name: "Làm bài" })).toBeInTheDocument();
  });

  it("tải lại lỗi mà còn dữ liệu cũ: giữ khung, báo có thể đã cũ, thử lại được", async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    renderWithProviders(<TodayPanel />, { queryClient });
    await screen.findByRole("link", { name: "Làm bài" });
    expect(screen.queryByRole("status")).not.toBeInTheDocument();

    server.use(http.get(`${API}/practice/today`, () => HttpResponse.json({}, { status: 500 }), { once: true }));
    await act(() => queryClient.refetchQueries());

    expect(await screen.findByRole("status")).toHaveTextContent("Chưa cập nhật được, thông tin có thể đã cũ.");
    expect(screen.getByRole("link", { name: "Làm bài" })).toBeInTheDocument();
    expect(screen.getByText("3 ngày")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Thử lại" }));
    await vi.waitFor(() => expect(screen.queryByRole("status")).not.toBeInTheDocument());
  });

  it("mất mạng ngay lần tải đầu: báo lỗi thay vì chờ mãi, có mạng thì tự tải", async () => {
    onlineManager.setOnline(false);
    try {
      renderWithProviders(<TodayPanel />);
      expect(await screen.findByRole("alert")).toHaveTextContent("Không tải được lửa và bài hôm nay.");
    } finally {
      act(() => onlineManager.setOnline(true));
    }
    expect(await screen.findByRole("link", { name: "Làm bài" })).toBeInTheDocument();
  });

  it("trình duyệt mất mạng khi tải lại: báo có thể đã cũ, có mạng thì tự hết", async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    renderWithProviders(<TodayPanel />, { queryClient });
    await screen.findByRole("link", { name: "Làm bài" });

    try {
      act(() => {
        onlineManager.setOnline(false);
        void queryClient.refetchQueries();
      });
      expect(await screen.findByRole("status")).toHaveTextContent("Chưa cập nhật được, thông tin có thể đã cũ.");
      expect(screen.getByText("3 ngày")).toBeInTheDocument();
    } finally {
      act(() => onlineManager.setOnline(true));
    }
    await vi.waitFor(() => expect(screen.queryByRole("status")).not.toBeInTheDocument());
  });

  it.each([
    ["đang chấm", mockTodayGrading, "Your submission is being graded"],
    ["máy chấm lỗi", mockTodayFailed, "The judge failed, not you"],
    ["đã xong", mockTodayDone, "You finished today's problem"],
    ["không có bài", mockTodayNoProblem, "No problem for today"],
  ])("tiếng Anh: %s", async (_name, today, text) => {
    setStoredLocale("en");
    await renderPanel(today);

    expect(screen.getByText(text, { exact: false })).toBeInTheDocument();
  });

  it("tiếng Anh, số ít", async () => {
    setStoredLocale("en");
    await renderPanel({ ...mockToday, streak: { ...mockToday.streak, current: 1, longest: 1 } });

    expect(screen.getByText("1 day")).toBeInTheDocument();
    expect(screen.getByText("Longest: 1 day")).toBeInTheDocument();
    expect(screen.getByText("Freezes left: 1/2")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Solve it" })).toBeInTheDocument();
    expect(cells()[29]).toHaveAccessibleName("Today: Not lit yet");
    expect(cells()[28]).toHaveAccessibleName("Jan 14: Lit");
  });

  it("tiếng Anh, số nhiều", async () => {
    setStoredLocale("en");
    await renderPanel();

    expect(screen.getByText("3 days")).toBeInTheDocument();
    expect(screen.getByText("Longest: 9 days")).toBeInTheDocument();
  });
});
