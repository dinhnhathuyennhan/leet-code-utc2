"use client";

import { useCallback, useEffect, useRef, useState } from "react";

/** Số giây đếm ngược trong hộp thoại sau khi thoát toàn màn hình, hết giờ thì nộp bài. */
export const EXIT_COUNTDOWN_SECONDS = 10;
/**
 * Số giây được phép mất focus (chuyển sang cửa sổ khác mà trang thi vẫn hiển thị, vd màn hình
 * thứ hai). Không nộp ngay như chuyển tab vì thông báo hệ thống, hộp thoại của trình duyệt hay
 * bộ gõ cũng làm cửa sổ mất focus trong chốc lát.
 */
export const BLUR_COUNTDOWN_SECONDS = 5;

export type ProctorViolation = "fullscreen_exit" | "tab_hidden" | "window_blur";

interface UseExamProctorOptions {
  /** Đang làm bài (chưa nộp). Tắt thì gỡ mọi listener. */
  active: boolean;
  /** Giữ sinh viên ở lại trang cho tới khi server nhận bài, kể cả lúc nộp lỗi. Mặc định theo `active`. */
  guardLeave?: boolean;
  /** Cần nộp bài ngay: chuyển tab / thu nhỏ, hoặc hết đếm ngược sau khi thoát toàn màn hình / mất focus. */
  onViolation: (reason: ProctorViolation) => void;
  /** Trang sắp bị huỷ (đóng tab, tải lại, điều hướng đi): gửi nộp bằng request keepalive. */
  onPageLeave: () => void;
  /** Bấm Back của trình duyệt: đã bị chặn lại ở trang thi, trang hỏi xác nhận nộp bài. */
  onBack?: () => void;
}

/** Đếm ngược từng giây; `null` là không đếm. Về 0 thì gọi `onZero`. */
function useCountdown(active: boolean, onZero: () => void) {
  const [value, setValue] = useState<number | null>(null);
  const onZeroRef = useRef(onZero);
  useEffect(() => {
    onZeroRef.current = onZero;
  });
  useEffect(() => {
    if (!active || value === null) return;
    if (value <= 0) {
      onZeroRef.current();
      return;
    }
    const id = window.setTimeout(() => setValue((current) => (current === null ? null : current - 1)), 1000);
    return () => window.clearTimeout(id);
  }, [active, value]);
  return [active ? value : null, setValue] as const;
}

/**
 * Giám sát lúc làm bài kiểm tra.
 *
 * Trình duyệt không cho chặn phím Esc hay việc thoát toàn màn hình, chỉ báo sau khi đã
 * thoát. Vì vậy khi thoát toàn màn hình, hook bật đếm ngược (`exitCountdown`) để trang hiện
 * hộp thoại "có chắc muốn thoát": sinh viên bấm quay lại (`returnToFullscreen`) thì huỷ
 * đếm ngược, không thì hết giờ nộp bài. Mất focus sang cửa sổ khác cũng đếm ngược
 * (`blurCountdown`), quay lại cửa sổ thi thì huỷ. Chuyển tab và rời trang thì nộp ngay.
 */
export function useExamProctor({
  active,
  guardLeave = active,
  onViolation,
  onPageLeave,
  onBack,
}: UseExamProctorOptions) {
  const [exitCountdown, setExitCountdown] = useCountdown(active, () => onViolation("fullscreen_exit"));
  const [blurCountdown, setBlurCountdown] = useCountdown(active, () => onViolation("window_blur"));
  const onViolationRef = useRef(onViolation);
  const onPageLeaveRef = useRef(onPageLeave);
  const onBackRef = useRef(onBack);
  useEffect(() => {
    onViolationRef.current = onViolation;
    onPageLeaveRef.current = onPageLeave;
    onBackRef.current = onBack;
  });

  useEffect(() => {
    if (!active) return;
    const handleFullscreenChange = () => {
      setExitCountdown(document.fullscreenElement ? null : EXIT_COUNTDOWN_SECONDS);
    };
    const handleVisibilityChange = () => {
      if (document.visibilityState === "hidden") onViolationRef.current("tab_hidden");
    };
    const handleBlur = () => setBlurCountdown((current) => current ?? BLUR_COUNTDOWN_SECONDS);
    const handleFocus = () => setBlurCountdown(null);
    document.addEventListener("fullscreenchange", handleFullscreenChange);
    document.addEventListener("visibilitychange", handleVisibilityChange);
    window.addEventListener("blur", handleBlur);
    window.addEventListener("focus", handleFocus);
    // Vi phạm có thể xảy ra trong lúc chờ API trả đề, trước khi gắn listener
    handleVisibilityChange();
    if (!document.fullscreenElement) handleFullscreenChange();
    if (!document.hasFocus()) handleBlur();
    return () => {
      document.removeEventListener("fullscreenchange", handleFullscreenChange);
      document.removeEventListener("visibilitychange", handleVisibilityChange);
      window.removeEventListener("blur", handleBlur);
      window.removeEventListener("focus", handleFocus);
    };
  }, [active, setBlurCountdown, setExitCountdown]);

  useEffect(() => {
    if (!guardLeave) return;
    const handlePageHide = () => onPageLeaveRef.current();
    // Hỏi xác nhận khi đóng tab / tải lại; nếu vẫn rời trang thì pagehide nộp bài
    const handleBeforeUnload = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = "";
    };
    // Next.js điều hướng Back phía client nên không có pagehide/beforeunload. Thêm một mục lịch
    // sử cùng URL để Back chỉ lùi về chính trang này; giữ `history.state` cho router của Next.
    const pushGuard = () => window.history.pushState(window.history.state, "", window.location.href);
    const handlePopState = () => {
      pushGuard();
      onBackRef.current?.();
    };
    pushGuard();
    window.addEventListener("popstate", handlePopState);
    window.addEventListener("pagehide", handlePageHide);
    window.addEventListener("beforeunload", handleBeforeUnload);
    return () => {
      window.removeEventListener("popstate", handlePopState);
      window.removeEventListener("pagehide", handlePageHide);
      window.removeEventListener("beforeunload", handleBeforeUnload);
    };
  }, [guardLeave]);

  /** Phải gọi trong handler của click (trình duyệt chỉ cho vào toàn màn hình khi có thao tác người dùng). */
  const returnToFullscreen = useCallback(async () => {
    try {
      await document.documentElement.requestFullscreen();
      setExitCountdown(null);
      return true;
    } catch {
      return false;
    }
  }, [setExitCountdown]);

  return { exitCountdown, blurCountdown, returnToFullscreen };
}

/** Vào toàn màn hình; `false` nếu trình duyệt không hỗ trợ hoặc từ chối. Gọi trong handler của click. */
export async function enterFullscreen(): Promise<boolean> {
  const element = document.documentElement;
  if (typeof element.requestFullscreen !== "function") return false;
  try {
    await element.requestFullscreen();
    return Boolean(document.fullscreenElement);
  } catch {
    return false;
  }
}

export async function exitFullscreen(): Promise<void> {
  if (document.fullscreenElement && typeof document.exitFullscreen === "function") {
    try {
      await document.exitFullscreen();
    } catch {
      // Đã thoát hoặc trình duyệt từ chối: không ảnh hưởng luồng nộp bài
    }
  }
}
