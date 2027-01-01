import { readFileSync } from "node:fs";

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, render, screen } from "@testing-library/react";

import { SlowGradingNotice, StagePassedBanner } from "./result-actions";
import { StreakLitBanner } from "./streak-lit-banner";
import { mockRoadmap } from "@/test/fixtures/practice";
import { renderWithProviders } from "@/test/utils/render";

const SLOW = /Máy chấm đang chậm/;

describe("SlowGradingNotice", () => {
  beforeEach(() => { vi.useFakeTimers(); });
  afterEach(() => { vi.useRealTimers(); });

  it("chỉ hiện sau 30 giây, trong vùng aria-live có sẵn", () => {
    const { container } = render(<SlowGradingNotice />);
    const live = container.querySelector("[aria-live=polite]");
    act(() => vi.advanceTimersByTime(29_000));
    expect(live).toBeEmptyDOMElement();

    act(() => vi.advanceTimersByTime(1_000));
    expect(live).toHaveTextContent(SLOW);
  });
});

describe("StagePassedBanner", () => {
  const scrollIntoView = vi.fn();
  beforeEach(() => {
    scrollIntoView.mockReset();
    Element.prototype.scrollIntoView = scrollIntoView;
  });
  afterEach(() => { vi.restoreAllMocks(); });

  it.each([[false, "smooth"], [true, "auto"]])("cuộn vào tầm nhìn một lần, giữ focus (giảm chuyển động: %s)", (matches, behavior) => {
    vi.spyOn(window, "matchMedia").mockReturnValue({ matches } as MediaQueryList);
    const page = (banner: boolean) => (
      <>
        <textarea aria-label="code" />
        {banner && <StagePassedBanner roadmap={mockRoadmap} stageId={1} />}
      </>
    );
    const { rerender } = render(page(false));
    screen.getByLabelText("code").focus();
    expect(scrollIntoView).not.toHaveBeenCalled();

    rerender(page(true));
    rerender(page(true));

    expect(scrollIntoView).toHaveBeenCalledExactlyOnceWith({ block: "center", behavior });
    expect(screen.getByLabelText("code")).toHaveFocus();
  });
});

describe("StreakLitBanner", () => {
  const scrollIntoView = vi.fn();
  beforeEach(() => {
    scrollIntoView.mockReset();
    Element.prototype.scrollIntoView = scrollIntoView;
  });
  afterEach(() => { vi.restoreAllMocks(); });

  it.each([[false, "smooth"], [true, "auto"]])("cuộn vào tầm nhìn một lần (giảm chuyển động: %s)", (matches, behavior) => {
    vi.spyOn(window, "matchMedia").mockReturnValue({ matches } as MediaQueryList);
    renderWithProviders(<StreakLitBanner days={2} scroll />);

    expect(screen.getByText("Chuỗi của bạn: 2 ngày.")).toBeInTheDocument();
    expect(scrollIntoView).toHaveBeenCalledExactlyOnceWith({ block: "center", behavior });
  });

  it("chỉ chạy hiệu ứng khi khung vào tầm nhìn", () => {
    let notify: IntersectionObserverCallback = () => {};
    const disconnect = vi.fn();
    vi.stubGlobal("IntersectionObserver", class {
      constructor(callback: IntersectionObserverCallback) { notify = callback; }
      observe = vi.fn();
      disconnect = disconnect;
    });
    try {
      const { container } = renderWithProviders(<StreakLitBanner days={2} scroll={false} />);
      const banner = container.querySelector("[data-play]");
      const see = (intersectionRatio: number) =>
        act(() => notify([{ isIntersecting: true, intersectionRatio } as IntersectionObserverEntry], {} as IntersectionObserver));

      see(0.2);
      expect(banner).toHaveAttribute("data-play", "false");
      see(0.7);
      expect(banner).toHaveAttribute("data-play", "true");
      expect(disconnect).toHaveBeenCalled();
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("trình duyệt không có IntersectionObserver thì chạy hiệu ứng ngay", () => {
    vi.stubGlobal("IntersectionObserver", undefined);
    try {
      const { container } = renderWithProviders(<StreakLitBanner days={2} scroll={false} />);
      expect(container.querySelector("[data-play]")).toHaveAttribute("data-play", "true");
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it.each([[1, false], [6, false], [7, true], [8, false], [30, true], [100, true]])(
    "chuỗi %i ngày, ăn mừng cột mốc: %s",
    (days, milestone) => {
      const { container } = renderWithProviders(<StreakLitBanner days={days} scroll={false} />);

      expect(container.querySelector("[data-milestone]")).toHaveAttribute("data-milestone", String(milestone));
      expect(screen.getAllByTestId("streak-sparks")).toHaveLength(milestone ? 2 : 1);
      expect(screen.getByText(milestone ? `Cột mốc ${days} ngày, quá đỉnh!` : "Bạn vừa thắp lửa!")).toBeInTheDocument();
      // Số cũ và số mới chỉ để nhìn; trình đọc màn hình chỉ thấy một câu có số mới.
      expect(screen.getByText(`${days - 1} ngày`).closest("[aria-hidden]")).not.toBeNull();
      expect(screen.getByText(`${days} ngày`).closest("[aria-hidden]")).not.toBeNull();
    },
  );

  it("mọi chuyển động nằm trong khối prefers-reduced-motion", () => {
    const css = readFileSync("src/components/student/practice/streak-effects.module.css", "utf8");
    const [still, motion] = css.split("@media (prefers-reduced-motion: no-preference)");
    expect(still).not.toMatch(/animation|transform/);
    // Sau khối này chỉ còn định nghĩa keyframes, không có luật nào tự bật chuyển động.
    expect(motion.slice(motion.indexOf("\n}"))).not.toMatch(/animation/);
    expect(motion).toMatch(/animation: flicker/);
  });

  it("nhường thông báo qua chặng thì không cuộn", () => {
    renderWithProviders(<StreakLitBanner days={2} scroll={false} />);

    expect(scrollIntoView).not.toHaveBeenCalled();
  });
});
