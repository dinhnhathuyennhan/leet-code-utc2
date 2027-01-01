import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { BLUR_COUNTDOWN_SECONDS, EXIT_COUNTDOWN_SECONDS, enterFullscreen, useExamProctor } from "@/lib/hooks/use-exam-proctor";
import { installFullscreenMock } from "@/test/utils/fullscreen";

/** Mỗi nhịp đếm ngược đặt timeout mới sau khi React commit: tiến từng giây trong act riêng. */
function tickSeconds(seconds: number) {
  for (let i = 0; i < seconds; i += 1) act(() => vi.advanceTimersByTime(1_000));
}

describe("useExamProctor", () => {
  let fullscreen: ReturnType<typeof installFullscreenMock>;

  beforeEach(() => {
    vi.useFakeTimers();
    fullscreen = installFullscreenMock();
    void document.documentElement.requestFullscreen();
  });
  afterEach(() => {
    vi.useRealTimers();
    fullscreen.restore();
  });

  function setup(active = true) {
    const onViolation = vi.fn();
    const onPageLeave = vi.fn();
    const hook = renderHook((props: { active: boolean }) => useExamProctor({ active: props.active, onViolation, onPageLeave }), {
      initialProps: { active },
    });
    return { ...hook, onViolation, onPageLeave };
  }

  it("thoát toàn màn hình thì đếm ngược rồi nộp với fullscreen_exit", () => {
    const { result, onViolation } = setup();
    act(() => fullscreen.exit());
    expect(result.current.exitCountdown).toBe(EXIT_COUNTDOWN_SECONDS);

    tickSeconds(3);
    expect(result.current.exitCountdown).toBe(EXIT_COUNTDOWN_SECONDS - 3);
    expect(onViolation).not.toHaveBeenCalled();

    tickSeconds(EXIT_COUNTDOWN_SECONDS - 3);
    expect(onViolation).toHaveBeenCalledWith("fullscreen_exit");
  });

  it("quay lại toàn màn hình trong lúc đếm thì huỷ đếm ngược", async () => {
    const { result, onViolation } = setup();
    act(() => fullscreen.exit());
    await act(async () => {
      expect(await result.current.returnToFullscreen()).toBe(true);
    });
    expect(result.current.exitCountdown).toBeNull();
    tickSeconds(EXIT_COUNTDOWN_SECONDS + 2);
    expect(onViolation).not.toHaveBeenCalled();
  });

  it("chuyển tab thì nộp ngay với tab_hidden", () => {
    const { onViolation } = setup();
    act(() => fullscreen.hide());
    expect(onViolation).toHaveBeenCalledWith("tab_hidden");
  });

  it("rời trang thì gọi onPageLeave và beforeunload hỏi xác nhận", () => {
    const { onPageLeave } = setup();
    const beforeUnload = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(beforeUnload);
    expect(beforeUnload.defaultPrevented).toBe(true);
    window.dispatchEvent(new Event("pagehide"));
    expect(onPageLeave).toHaveBeenCalledTimes(1);
  });

  it("đã thoát toàn màn hình trước khi phòng thi mở thì đếm ngược ngay", () => {
    fullscreen.exit();
    const { result, onViolation } = setup();
    expect(result.current.exitCountdown).toBe(EXIT_COUNTDOWN_SECONDS);
    tickSeconds(EXIT_COUNTDOWN_SECONDS);
    expect(onViolation).toHaveBeenCalledWith("fullscreen_exit");
  });

  it("tab đã bị ẩn trước khi phòng thi mở thì nộp ngay", () => {
    fullscreen.hide();
    const { onViolation } = setup();
    expect(onViolation).toHaveBeenCalledWith("tab_hidden");
  });

  it("chuyển sang cửa sổ khác thì đếm ngược rồi nộp với window_blur", () => {
    const { result, onViolation } = setup();
    act(() => fullscreen.blur());
    expect(result.current.blurCountdown).toBe(BLUR_COUNTDOWN_SECONDS);
    tickSeconds(BLUR_COUNTDOWN_SECONDS - 1);
    expect(onViolation).not.toHaveBeenCalled();
    tickSeconds(1);
    expect(onViolation).toHaveBeenCalledWith("window_blur");
  });

  it("quay lại cửa sổ thi trong lúc đếm thì huỷ", () => {
    const { result, onViolation } = setup();
    act(() => fullscreen.blur());
    tickSeconds(2);
    act(() => fullscreen.focus());
    expect(result.current.blurCountdown).toBeNull();
    tickSeconds(BLUR_COUNTDOWN_SECONDS + 1);
    expect(onViolation).not.toHaveBeenCalled();
  });

  it("đang ở cửa sổ khác lúc phòng thi mở thì đếm ngược ngay", () => {
    fullscreen.blur();
    const { result } = setup();
    expect(result.current.blurCountdown).toBe(BLUR_COUNTDOWN_SECONDS);
  });

  it("không giám sát khi không còn làm bài", () => {
    const { result, onViolation, rerender } = setup();
    rerender({ active: false });
    act(() => {
      fullscreen.exit();
      fullscreen.blur();
      fullscreen.hide();
    });
    expect(result.current.exitCountdown).toBeNull();
    expect(result.current.blurCountdown).toBeNull();
    expect(onViolation).not.toHaveBeenCalled();
  });
});

describe("enterFullscreen", () => {
  it("trả false khi trình duyệt không hỗ trợ toàn màn hình", async () => {
    const fullscreen = installFullscreenMock({ supported: false });
    expect(await enterFullscreen()).toBe(false);
    fullscreen.restore();
  });
});
