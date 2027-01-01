/** Trang lộ trình `/student/practice`: gọi API thật qua axios + MSW. */
import { beforeEach, describe, expect, it, vi } from "vitest";
import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient } from "@tanstack/react-query";
import { http, HttpResponse } from "msw";

import PracticeRoadmapPage from "@/app/(dashboard)/student/practice/page";
import { LocaleProvider, resetLocaleStore, setStoredLocale } from "@/lib/i18n";
import type { Roadmap } from "@/lib/types/practice";
import { mockRoadmap, mockRoadmapStages, mockTodayDone, mockTodayGrading } from "@/test/fixtures/practice";
import { practiceKeys } from "@/lib/hooks/use-practice";
import { server } from "@/test/mocks/server";
import { renderWithProviders } from "@/test/utils/render";

vi.mock("next/navigation", () => ({ usePathname: () => "/student/practice" }));

const API = "http://localhost:8000";
const [PASSED, CURRENT, LOCKED] = mockRoadmapStages;

const mockRoadmapApi = (roadmap: Roadmap) =>
  server.use(http.get(`${API}/practice/roadmap`, () => HttpResponse.json(roadmap)));

/** Các chặng trên bản đồ, theo đúng thứ tự. */
async function stageItems() {
  const map = await screen.findByRole("list", { name: "Bản đồ lộ trình" });
  return within(map).getAllByRole("listitem");
}

beforeEach(() => {
  window.localStorage.clear();
  resetLocaleStore();
});

describe("PracticeRoadmapPage", () => {
  it("nút Tiếp tục dẫn tới chặng hiện tại và nói còn thiếu gì", async () => {
    renderWithProviders(<PracticeRoadmapPage />);

    expect(await screen.findByRole("link", { name: "Tiếp tục" })).toHaveAttribute("href", "/student/practice/stages/2");
    expect(screen.getByRole("heading", { name: "Chặng 2: Mảng và chuỗi", level: 2 })).toBeInTheDocument();
    expect(screen.getByText("Đã qua 1/3 chặng")).toBeInTheDocument();
    expect(
      screen.getByText("Còn 4 bài bắt buộc (ít nhất 2 bài Vận dụng) là hoàn thành chặng, hoặc 3 bài Vận dụng là vượt chặng."),
    ).toBeInTheDocument();
  });

  it("phân biệt ba trạng thái chặng bằng chữ, chặng hiện tại có aria-current", async () => {
    renderWithProviders(<PracticeRoadmapPage />);
    const [passed, current, locked] = await stageItems();

    expect(within(passed).getByText("Đã qua")).toBeInTheDocument();
    expect(within(passed).getByRole("link", { name: "Chặng 1: Khởi động" })).toHaveAttribute("href", "/student/practice/stages/1");
    expect(passed).not.toHaveAttribute("aria-current");

    expect(within(current).getByText("Đang mở")).toBeInTheDocument();
    expect(within(current).getByText("Bạn đang ở đây")).toBeInTheDocument();
    expect(current).toHaveAttribute("aria-current", "step");
    expect(within(current).getByRole("progressbar")).toHaveAttribute("aria-valuenow", "1");

    expect(within(locked).getByText("Chưa mở")).toBeInTheDocument();
    expect(within(locked).queryByRole("link")).not.toBeInTheDocument();
    expect(within(locked).getByText("Qua chặng 2: Mảng và chuỗi để mở.")).toBeInTheDocument();
  });

  it("bài đang chờ vừa chấm xong: tải lại lộ trình đúng một lần", async () => {
    let roadmapCalls = 0;
    let today = mockTodayGrading;
    server.use(
      http.get(`${API}/practice/today`, () => HttpResponse.json(today)),
      http.get(`${API}/practice/roadmap`, () => {
        roadmapCalls += 1;
        // Mỗi lần trả tiến độ khác để trang render lại, mới lộ lỗi gọi lặp
        return HttpResponse.json({ ...mockRoadmap, stages: [PASSED, { ...CURRENT, required_solved: roadmapCalls }, LOCKED] });
      }),
    );
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    renderWithProviders(<PracticeRoadmapPage />, { queryClient });
    await screen.findByText(/Bài của bạn đang được chấm/);
    await stageItems();
    expect(roadmapCalls).toBe(1);

    today = mockTodayDone;
    await act(() => queryClient.refetchQueries({ queryKey: practiceKeys.today() }));
    await waitFor(() => expect(roadmapCalls).toBe(2));
    await act(() => queryClient.refetchQueries({ queryKey: practiceKeys.today() }));
    expect(roadmapCalls).toBe(2);
  });

  it("đánh số theo vị trí trong danh sách, không theo position", async () => {
    mockRoadmapApi({
      stages: [{ ...PASSED, position: 2 }, { ...CURRENT, position: 5 }, { ...LOCKED, position: 9 }],
      current_stage_id: 2,
    });
    renderWithProviders(<PracticeRoadmapPage />);

    const items = await stageItems();
    expect(items.map((item) => within(item).getByRole("heading").textContent)).toEqual([
      "Chặng 1: Khởi động", "Chặng 2: Mảng và chuỗi", "Chặng 3: Bảng băm",
    ]);
  });

  it("chặng qua nhờ vượt thì ghi rõ để không khó hiểu khi tiến độ chưa đủ", async () => {
    mockRoadmapApi({
      ...mockRoadmap,
      stages: [{ ...PASSED, passed_via: "skipped", required_solved: 3, apply_solved: 3 }, CURRENT, LOCKED],
    });
    renderWithProviders(<PracticeRoadmapPage />);

    const [passed] = await stageItems();
    expect(within(passed).getByText("Đã vượt chặng bằng bài Vận dụng")).toBeInTheDocument();
  });

  it("đã qua mọi chặng: chúc mừng, không còn nút Tiếp tục, vẫn vào lại được các chặng", async () => {
    mockRoadmapApi({ stages: [PASSED, { ...CURRENT, status: "passed", passed_via: "completed" }], current_stage_id: null });
    renderWithProviders(<PracticeRoadmapPage />);

    expect(await screen.findByRole("heading", { name: "Chúc mừng, bạn đã qua hết lộ trình!" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Tiếp tục" })).not.toBeInTheDocument();
    for (const item of await stageItems()) {
      expect(within(item).getByRole("link")).toBeInTheDocument();
      expect(item).not.toHaveAttribute("aria-current");
    }
  });

  it("chưa công bố chặng nào: trạng thái rỗng, vẫn xem được lịch sử", async () => {
    mockRoadmapApi({ stages: [], current_stage_id: null });
    renderWithProviders(<PracticeRoadmapPage />);

    expect(await screen.findByText("Lộ trình đang được chuẩn bị")).toBeInTheDocument();
    expect(screen.queryByText(/Chúc mừng/)).not.toBeInTheDocument();
    expect(screen.queryByRole("list", { name: "Bản đồ lộ trình" })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Lịch sử luyện tập" })).toHaveAttribute("href", "/student/practice/history");
    // Chưa có chặng vẫn có bài hôm nay.
    expect(await screen.findByRole("link", { name: "Làm bài" })).toHaveAttribute("href", "/student/practice/problems/102");
  });

  it("bài hôm nay đã xong: không có nút trỏ về chính trang này", async () => {
    server.use(http.get(`${API}/practice/today`, () => HttpResponse.json(mockTodayDone)));
    renderWithProviders(<PracticeRoadmapPage />);

    expect(await screen.findByText("Bạn đã xong bài hôm nay")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Tới lộ trình" })).not.toBeInTheDocument();
  });

  it("đang tải thì báo bận; lỗi thì thử lại được", async () => {
    server.use(http.get(`${API}/practice/roadmap`, () => HttpResponse.json({}, { status: 500 }), { once: true }));
    renderWithProviders(<PracticeRoadmapPage />);
    expect(screen.getByLabelText("Đang tải lộ trình")).toHaveAttribute("aria-busy", "true");

    await screen.findByRole("alert");
    await userEvent.click(screen.getByRole("button", { name: /Thử lại/ }));

    expect(await screen.findByRole("link", { name: "Tiếp tục" })).toBeInTheDocument();
  });

  it("tiếng Anh: dùng tiêu đề và chữ tiếng Anh", async () => {
    setStoredLocale("en");
    renderWithProviders(<LocaleProvider><PracticeRoadmapPage /></LocaleProvider>);

    expect(await screen.findByRole("link", { name: "Continue" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Stage 1: Warm-up" })).toBeInTheDocument();
    expect(screen.getByText("Pass stage 2: Arrays and strings to unlock.")).toBeInTheDocument();
    expect(screen.queryByText(/Chặng/)).not.toBeInTheDocument();
  });
});
