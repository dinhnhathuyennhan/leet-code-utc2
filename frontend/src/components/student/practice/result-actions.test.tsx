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

  it.each([[false, "smooth"], [true, "auto"]])("cuộn một lần; ngọn lửa chỉ bùng khi được phép (giảm chuyển động: %s)", (matches, behavior) => {
    vi.spyOn(window, "matchMedia").mockReturnValue({ matches } as MediaQueryList);
    const { container } = renderWithProviders(<StreakLitBanner days={2} scroll />);

    expect(screen.getByText("Chuỗi của bạn: 2 ngày.")).toBeInTheDocument();
    expect(scrollIntoView).toHaveBeenCalledExactlyOnceWith({ block: "center", behavior });
    // Mọi lớp hiệu ứng đều phải đi qua `motion-safe:`.
    const animated = [...container.querySelectorAll("[class*=animate-]")];
    expect(animated.length).toBeGreaterThan(0);
    for (const element of animated) {
      const classes = element.getAttribute("class")!.split(" ").filter((name) => /animate-|zoom-|fade-|spin-/.test(name));
      expect(classes.every((name) => name.startsWith("motion-safe:"))).toBe(true);
    }
  });

  it("nhường thông báo qua chặng thì không cuộn", () => {
    renderWithProviders(<StreakLitBanner days={2} scroll={false} />);

    expect(scrollIntoView).not.toHaveBeenCalled();
  });
});
