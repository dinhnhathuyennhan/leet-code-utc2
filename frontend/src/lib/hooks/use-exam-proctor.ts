"use client";

import { useCallback, useEffect, useRef, useState } from "react";

/** Số giây đếm ngược trong hộp thoại sau khi thoát toàn màn hình, hết giờ thì nộp bài. */
export const EXIT_COUNTDOWN_SECONDS = 10;

interface UseExamProctorOptions {
  /** Đang làm bài (chưa nộp). Tắt thì gỡ mọi listener. */
  active: boolean;
  /** Vi phạm cần nộp bài ngay: chuyển tab / thu nhỏ (`tab_hidden`), hết đếm ngược (`fullscreen_exit`). */
  onViolation: (reason: "fullscreen_exit" | "tab_hidden") => void;
  /** Trang sắp bị huỷ (đóng tab, tải lại, điều hướng đi): gửi nộp bằng request keepalive. */
  onPageLeave: () => void;
}

/**
 * Giám sát lúc làm bài kiểm tra.
 *
 * Trình duyệt không cho chặn phím Esc hay việc thoát toàn màn hình, chỉ báo sau khi đã
 * thoát. Vì vậy khi thoát toàn màn hình, hook bật đếm ngược (`exitCountdown`) để trang hiện
 * hộp thoại "có chắc muốn thoát": sinh viên bấm quay lại (`returnToFullscreen`) thì huỷ
 * đếm ngược, không thì hết giờ nộp bài. Chuyển tab và rời trang thì nộp ngay.
 */
export function useExamProctor({ active, onViolation, onPageLeave }: UseExamProctorOptions) {
  const [exitCountdown, setExitCountdown] = useState<number | null>(null);
  const onViolationRef = useRef(onViolation);
  const onPageLeaveRef = useRef(onPageLeave);
  useEffect(() => {
    onViolationRef.current = onViolation;
    onPageLeaveRef.current = onPageLeave;
  });

  useEffect(() => {
    if (!active) return;
    const handleFullscreenChange = () => {
      setExitCountdown(document.fullscreenElement ? null : EXIT_COUNTDOWN_SECONDS);
    };
    const handleVisibilityChange = () => {
      if (document.visibilityState === "hidden") onViolationRef.current("tab_hidden");
    };
    const handlePageHide = () => onPageLeaveRef.current();
    // Hỏi xác nhận khi đóng tab / tải lại; nếu vẫn rời trang thì pagehide nộp bài
    const handleBeforeUnload = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = "";
    };
    document.addEventListener("fullscreenchange", handleFullscreenChange);
    document.addEventListener("visibilitychange", handleVisibilityChange);
    window.addEventListener("pagehide", handlePageHide);
    window.addEventListener("beforeunload", handleBeforeUnload);
    return () => {
      document.removeEventListener("fullscreenchange", handleFullscreenChange);
      document.removeEventListener("visibilitychange", handleVisibilityChange);
      window.removeEventListener("pagehide", handlePageHide);
      window.removeEventListener("beforeunload", handleBeforeUnload);
    };
  }, [active]);

  useEffect(() => {
    if (!active || exitCountdown === null) return;
    if (exitCountdown <= 0) {
      onViolationRef.current("fullscreen_exit");
      return;
    }
    const id = window.setTimeout(() => setExitCountdown((value) => (value === null ? null : value - 1)), 1000);
    return () => window.clearTimeout(id);
  }, [active, exitCountdown]);

  /** Phải gọi trong handler của click (trình duyệt chỉ cho vào toàn màn hình khi có thao tác người dùng). */
  const returnToFullscreen = useCallback(async () => {
    try {
      await document.documentElement.requestFullscreen();
      setExitCountdown(null);
      return true;
    } catch {
      return false;
    }
  }, []);

  return { exitCountdown: active ? exitCountdown : null, returnToFullscreen };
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
