"use client";

import { useEffect, useRef, useState } from "react";

/** Mốc cảnh báo (ms còn lại), mỗi mốc cảnh báo một lần. */
export const EXAM_WARNING_MARKS_MS = [5 * 60_000, 60_000] as const;
const TICK_MS = 250;

interface UseExamTimerOptions {
  /** Hạn nộp của lượt (server ghi lúc bắt đầu). */
  deadlineAt: string;
  /** Lệch giờ máy so với server: `server_now − Date.now()` lúc nhận response bắt đầu lượt. */
  clockOffsetMs: number;
  active: boolean;
  onWarn?: (remainingMs: number) => void;
  onExpire: () => void;
}

/**
 * Đồng hồ đếm ngược của lượt thi theo giờ server (đổi giờ máy không kéo dài được bài).
 * Trả số ms còn lại; `null` trước nhịp đầu tiên.
 */
export function useExamTimer({ deadlineAt, clockOffsetMs, active, onWarn, onExpire }: UseExamTimerOptions) {
  const [remainingMs, setRemainingMs] = useState<number | null>(null);
  const onWarnRef = useRef(onWarn);
  const onExpireRef = useRef(onExpire);
  useEffect(() => {
    onWarnRef.current = onWarn;
    onExpireRef.current = onExpire;
  });

  useEffect(() => {
    if (!active) return;
    const deadline = new Date(deadlineAt).getTime();
    const warned = new Set<number>();
    let expired = false;
    // Đã qua mốc nào lúc bắt đầu (vd lượt chỉ còn 3 phút) thì không cảnh báo mốc đó nữa
    const initialLeft = deadline - (Date.now() + clockOffsetMs);
    for (const mark of EXAM_WARNING_MARKS_MS) if (initialLeft <= mark) warned.add(mark);

    const tick = () => {
      const left = Math.max(0, deadline - (Date.now() + clockOffsetMs));
      setRemainingMs(left);
      for (const mark of EXAM_WARNING_MARKS_MS) {
        if (left <= mark && left > 0 && !warned.has(mark)) {
          warned.add(mark);
          onWarnRef.current?.(left);
        }
      }
      if (left <= 0 && !expired) {
        expired = true;
        onExpireRef.current();
      }
    };
    const id = window.setInterval(tick, TICK_MS);
    return () => window.clearInterval(id);
  }, [active, clockOffsetMs, deadlineAt]);

  return remainingMs;
}

/** 3725000 → "01:02:05"; dưới 1 giờ → "02:05". */
export function formatRemaining(ms: number | null): string {
  if (ms === null) return "--:--";
  const total = Math.ceil(ms / 1000);
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const seconds = total % 60;
  const pad = (value: number) => String(value).padStart(2, "0");
  return hours ? `${pad(hours)}:${pad(minutes)}:${pad(seconds)}` : `${pad(minutes)}:${pad(seconds)}`;
}
