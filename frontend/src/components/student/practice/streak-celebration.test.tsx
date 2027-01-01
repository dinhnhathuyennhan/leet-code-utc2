import { readFileSync } from "node:fs";

import { QueryClient } from "@tanstack/react-query";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { flameTier } from "./streak-flame";
import { StreakLitBanner } from "./streak-lit-banner";
import { practiceKeys } from "@/lib/hooks/use-practice";
import { mockTodayLit } from "@/test/fixtures/practice";
import { renderWithProviders } from "@/test/utils/render";

function renderLit(days: number) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  queryClient.setQueryData(practiceKeys.today(), mockTodayLit);
  return renderWithProviders(<StreakLitBanner days={days} scroll={false} />, { queryClient });
}

describe("StreakCelebration", () => {
  beforeEach(() => { Element.prototype.scrollIntoView = vi.fn(); });

  it("tên của màn chỉ đọc số ngày mới, số cũ chỉ để nhìn", async () => {
    renderLit(4);

    const dialog = await screen.findByRole("dialog", { name: "Bạn vừa thắp lửa! Chuỗi của bạn: 4 ngày." });
    expect(dialog).toHaveAccessibleDescription("Giỏi lắm! Mai quay lại để lửa không tắt nhé.");
    expect(within(dialog).getByText("3").closest("[aria-hidden=true]")).not.toBeNull();
  });

  it("7 ngày gần nhất, hôm nay ở cuối", async () => {
    renderLit(4);

    const days = within(await screen.findByRole("dialog")).getAllByRole("listitem");
    expect(days).toHaveLength(7);
    expect(days[6]).toHaveTextContent("Hôm nay: Có lửa");
    expect(days[4]).toHaveTextContent("Đóng băng");
    expect(days[0]).toHaveTextContent("Không có lửa");
  });

  it.each(["nút Tiếp tục", "phím Esc"])("đóng bằng %s thì khung báo vẫn ở lại trang", async (way) => {
    renderLit(4);
    const dialog = await screen.findByRole("dialog");

    if (way === "phím Esc") await userEvent.keyboard("{Escape}");
    else await userEvent.click(within(dialog).getByRole("button", { name: "Tiếp tục" }));

    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(screen.getByText("Chuỗi của bạn: 4 ngày.")).toBeInTheDocument();
  });

  it("đang gõ dở mà Enter hay dấu cách thì không đóng mất", async () => {
    renderLit(4);
    const dialog = await screen.findByRole("dialog");
    await waitFor(() => expect(dialog).toContainElement(document.activeElement as HTMLElement));

    await userEvent.keyboard("{Enter} ");

    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });

  it.each([
    [1, false, "Ngọn lửa đầu tiên! Mai quay lại để giữ lửa nhé."],
    [6, false, "Giỏi lắm! Mai quay lại để lửa không tắt nhé."],
    [7, true, "Cột mốc 7 ngày, lửa đã tiến hoá!"],
    [8, false, "Giỏi lắm! Mai quay lại để lửa không tắt nhé."],
    [30, true, "Cột mốc 30 ngày, lửa đã tiến hoá!"],
    [100, true, "Cột mốc 100 ngày, lửa đã tiến hoá!"],
  ])("chuỗi %i ngày (cột mốc: %s)", async (days, milestone, message) => {
    renderLit(days);

    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveAttribute("data-milestone", String(milestone));
    expect(dialog).toHaveAccessibleDescription(message);
  });

  it.each([
    [1, 0], [6, 0], [7, 7], [29, 7], [30, 30], [99, 30], [100, 100], [365, 100],
  ])("chuỗi %i ngày thì lửa ở bậc %i ngày", (days, from) => {
    expect(flameTier(days).from).toBe(from);
  });

  it("chạm mốc thì cháy lửa bậc cũ trước khi thành lửa mới, ngày thường chỉ có một màu", async () => {
    const colors = (dialog: HTMLElement) => [...dialog.querySelectorAll("svg path:first-child")].map((path) => path.getAttribute("fill"));
    const { unmount } = renderLit(7);
    const milestone = colors(await screen.findByRole("dialog"));
    expect(milestone).toEqual(expect.arrayContaining([flameTier(6).outer, flameTier(7).outer]));
    unmount();

    renderLit(8);
    const ordinary = colors(await screen.findByRole("dialog"));
    expect(ordinary).toContain(flameTier(7).outer);
    expect(ordinary).not.toContain(flameTier(6).outer);
  });

  it("mọi chuyển động nằm trong khối prefers-reduced-motion", () => {
    const css = readFileSync("src/components/student/practice/streak-effects.module.css", "utf8");
    const [still, motion] = css.split("@media (prefers-reduced-motion: no-preference)");
    expect(still).not.toMatch(/animation|transform/);
    expect(motion).toMatch(/animation: ignite/);
    // Sau khối này chỉ còn định nghĩa keyframes.
    expect(motion.slice(motion.search(/\r?\n}/))).not.toMatch(/animation/);
  });
});
