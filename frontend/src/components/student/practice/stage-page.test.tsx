/** Trang chặng `/student/practice/stages/[id]`. */
import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import { QueryClient } from "@tanstack/react-query";
import { http, HttpResponse } from "msw";

import PracticeStagePage from "@/app/(dashboard)/student/practice/stages/[id]/page";
import { LocaleProvider, resetLocaleStore, setStoredLocale } from "@/lib/i18n";
import { mockStageDetail } from "@/test/fixtures/practice";
import { server } from "@/test/mocks/server";
import { renderWithProviders } from "@/test/utils/render";

const route = vi.hoisted(() => ({ id: "2" }));
vi.mock("next/navigation", () => ({
  useParams: () => ({ id: route.id }),
  usePathname: () => `/student/practice/stages/${route.id}`,
}));

const API = "http://localhost:8000";

beforeEach(() => {
  window.localStorage.clear();
  resetLocaleStore();
  route.id = "2";
});

describe("PracticeStagePage", () => {
  it("hiện bài đọc, ba nhóm bài và trạng thái đã giải", async () => {
    renderWithProviders(<PracticeStagePage />);

    expect(await screen.findByRole("heading", { name: "Chặng 2: Mảng và chuỗi", level: 1 })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Khi nào dùng" })).toBeInTheDocument();

    const practice = screen.getByRole("region", { name: "Luyện tay" });
    expect(within(practice).getAllByRole("listitem")).toHaveLength(3);
    expect(within(practice).getByText("1/3")).toBeInTheDocument();
    const solved = within(practice).getByRole("link", { name: /Tổng mảng/ });
    expect(solved).toHaveAttribute("href", "/student/practice/problems/101");
    expect(solved).toHaveAccessibleName(/Đã giải/);
    expect(within(practice).getByRole("link", { name: /Đếm nguyên âm/ })).toHaveAccessibleName(/Chưa giải/);

    expect(within(screen.getByRole("region", { name: "Vận dụng" })).getAllByRole("listitem")).toHaveLength(3);
    expect(within(screen.getByRole("region", { name: "Thử thách" })).getByText("Không bắt buộc")).toBeInTheDocument();
  });

  it("nêu cả luật hoàn thành lẫn luật vượt chặng kèm tiến độ", async () => {
    renderWithProviders(<PracticeStagePage />);

    const rules = await screen.findByRole("region", { name: "Cách qua chặng" });
    expect(within(rules).getByText("Đúng ít nhất 5/6 bài bắt buộc (80%), trong đó có ít nhất 2 bài Vận dụng.")).toBeInTheDocument();
    expect(within(rules).getByText("Đúng 3 bài Vận dụng là qua chặng, không cần làm Luyện tay.")).toBeInTheDocument();
    expect(within(rules).getByText("Bài Thử thách không bắt buộc.")).toBeInTheDocument();
    expect(within(rules).getByRole("progressbar")).toHaveAttribute("aria-valuenow", "1");
    expect(within(rules).getByRole("link", { name: "Làm bài tiếp theo" })).toHaveAttribute("href", "/student/practice/problems/102");
  });

  it("tiến độ của cả hai luật đếm bài Vận dụng, không đếm mọi bài bắt buộc", async () => {
    server.use(http.get(`${API}/practice/stages/2`, () =>
      HttpResponse.json({ ...mockStageDetail, required_solved: 4, apply_solved: 1 })));
    renderWithProviders(<PracticeStagePage />);

    const rules = await screen.findByRole("region", { name: "Cách qua chặng" });
    expect(within(rules).getByText("Vận dụng 1/2")).toBeInTheDocument();
    expect(within(rules).getByText("Vận dụng 1/3")).toBeInTheDocument();
  });

  it("đã giải hết thì không còn nút làm bài tiếp theo; nhóm không có bài thì ẩn", async () => {
    server.use(http.get(`${API}/practice/stages/2`, () => HttpResponse.json({
      ...mockStageDetail, status: "passed", passed_via: "completed", required_solved: 6, apply_solved: 3,
      problems: mockStageDetail.problems.filter((item) => item.section !== "challenge").map((item) => ({ ...item, solved: true })),
    })));
    renderWithProviders(<PracticeStagePage />);

    expect(await screen.findByText("Đã qua")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Làm bài tiếp theo" })).not.toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Thử thách" })).not.toBeInTheDocument();
  });

  it("chặng khoá (403): nói rõ phải qua chặng nào và có đường về chặng đang học", async () => {
    route.id = "3";
    renderWithProviders(<PracticeStagePage />);

    expect(await screen.findByText("Chặng này chưa mở")).toBeInTheDocument();
    expect(await screen.findByText("Qua chặng 2: Mảng và chuỗi để mở.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Tiếp tục" })).toHaveAttribute("href", "/student/practice/stages/2");
    expect(screen.queryByRole("button", { name: /Thử lại/ })).not.toBeInTheDocument();
  });

  it.each(["99", "abc", "0"])("chặng không tồn tại (%s): báo không tìm thấy", async (id) => {
    route.id = id;
    renderWithProviders(<PracticeStagePage />);

    expect(await screen.findByText("Không tìm thấy chặng")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Về lộ trình" })).toHaveAttribute("href", "/student/practice");
  });

  it("tải lại ngầm bị lỗi thì vẫn giữ nội dung", async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    renderWithProviders(<PracticeStagePage />, { queryClient });
    await screen.findByRole("heading", { name: "Khi nào dùng" });

    server.use(http.get(`${API}/practice/stages/2`, () => HttpResponse.json({}, { status: 500 })));
    await queryClient.refetchQueries();

    await waitFor(() => expect(queryClient.getQueryCache().getAll().some((query) => query.state.status === "error")).toBe(true));
    expect(screen.getByRole("heading", { name: "Khi nào dùng" })).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("chặng bị gỡ trong lúc đang xem (404): báo không tìm thấy dù còn bản trong cache", async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    renderWithProviders(<PracticeStagePage />, { queryClient });
    await screen.findByRole("heading", { name: "Khi nào dùng" });

    server.use(http.get(`${API}/practice/stages/2`, () => HttpResponse.json({ error_code: "NOT_FOUND", message: "x" }, { status: 404 })));
    await queryClient.refetchQueries();

    expect(await screen.findByText("Không tìm thấy chặng")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Khi nào dùng" })).not.toBeInTheDocument();
  });

  it("lỗi máy chủ ở lần tải đầu: hiện khung lỗi có nút thử lại", async () => {
    server.use(http.get(`${API}/practice/stages/2`, () => HttpResponse.json({}, { status: 500 })));
    renderWithProviders(<PracticeStagePage />);

    expect(await screen.findByRole("button", { name: /Thử lại/ })).toBeInTheDocument();
  });

  it("tiếng Anh: bài đọc và luật bằng tiếng Anh", async () => {
    setStoredLocale("en");
    renderWithProviders(<LocaleProvider><PracticeStagePage /></LocaleProvider>);

    expect(await screen.findByRole("heading", { name: "Stage 2: Arrays and strings" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "When to use it" })).toBeInTheDocument();
    expect(screen.getByText("Solve at least 5/6 required problems (80%), including at least 2 Apply problems.")).toBeInTheDocument();
    expect(screen.queryByText("Khi nào dùng")).not.toBeInTheDocument();
  });
});
