"use client";

import { useIsFetching } from "@tanstack/react-query";
import { Flame } from "lucide-react";
import { useEffect, useRef } from "react";

import { practiceKeys } from "@/lib/hooks/use-practice";
import { useLocale } from "@/lib/i18n";

/** Tiêu đề và số ngày của chuỗi, dùng chung cho khung hiện và phần đọc. */
function useStreakLitText(days: number) {
  const { t } = useLocale();
  return {
    title: t("practice.streakLit.title"),
    count: t(days === 1 ? "practice.streakLit.days.one" : "practice.streakLit.days.other", { count: days }),
  };
}

/** Đọc thông báo thắp lửa cho trình đọc màn hình. Trang phải luôn dựng vùng này. */
export function StreakLitAnnouncer({ days }: { days: number | undefined }) {
  const { title, count } = useStreakLitText(days ?? 0);
  return (
    <div aria-live="polite" className="sr-only">
      {days !== undefined && `${title} ${count}`}
    </div>
  );
}

/**
 * Báo vừa thắp lửa, ngọn lửa bùng lên một lần. `scroll` là false khi trang còn báo qua chặng:
 * khi đó chỉ thông báo qua chặng cuộn trang.
 */
export function StreakLitBanner({ days, scroll }: { days: number; scroll: boolean }) {
  const { title, count } = useStreakLitText(days);
  const ref = useRef<HTMLDivElement>(null);
  const scrolled = useRef(false);
  // Lộ trình còn đang tải thì chưa biết có qua chặng không, chờ rồi mới cuộn.
  const roadmapLoading = useIsFetching({ queryKey: practiceKeys.roadmap() }) > 0;

  useEffect(() => {
    if (!scroll || roadmapLoading || scrolled.current) return;
    scrolled.current = true;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    ref.current?.scrollIntoView({ block: "center", behavior: reduced ? "auto" : "smooth" });
  }, [scroll, roadmapLoading]);

  return (
    <div
      ref={ref}
      className="flex items-center gap-4 rounded-2xl border border-orange-200 bg-orange-50 p-5 text-orange-950 dark:border-orange-500/30 dark:bg-orange-500/10 dark:text-orange-100"
    >
      <Flame
        className="size-10 shrink-0 fill-amber-300 text-orange-500 motion-safe:animate-in motion-safe:fade-in motion-safe:zoom-in-0 motion-safe:spin-in-12 motion-safe:duration-700"
        aria-hidden
      />
      <div className="min-w-0">
        <p className="text-lg font-bold">{title}</p>
        <p className="text-sm">{count}</p>
      </div>
    </div>
  );
}
