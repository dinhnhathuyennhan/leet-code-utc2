import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { formatRemaining, useExamTimer } from "@/lib/hooks/use-exam-timer";

describe("useExamTimer", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-12-25T10:00:00+07:00"));
  });
  afterEach(() => vi.useRealTimers());

  it("đếm theo giờ server, cảnh báo ở mốc 5 phút và 1 phút, hết giờ thì gọi onExpire một lần", () => {
    const onExpire = vi.fn();
    const onWarn = vi.fn();
    // Máy chạy chậm hơn server 60s: còn 6 phút theo server
    const { result } = renderHook(() =>
      useExamTimer({
        deadlineAt: "2026-12-25T10:07:00+07:00",
        clockOffsetMs: 60_000,
        active: true,
        onWarn,
        onExpire,
      }),
    );
    act(() => vi.advanceTimersByTime(500));
    expect(formatRemaining(result.current)).toBe("06:00");

    act(() => vi.advanceTimersByTime(60_000));
    expect(onWarn).toHaveBeenCalledTimes(1);
    act(() => vi.advanceTimersByTime(4 * 60_000));
    expect(onWarn).toHaveBeenCalledTimes(2);

    act(() => vi.advanceTimersByTime(2 * 60_000));
    expect(result.current).toBe(0);
    expect(onExpire).toHaveBeenCalledTimes(1);
  });

  it("formatRemaining hiển thị giờ khi còn trên 1 giờ", () => {
    expect(formatRemaining(3_725_000)).toBe("01:02:05");
    expect(formatRemaining(null)).toBe("--:--");
  });
});
