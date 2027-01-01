"use client";

import { useIsFetching } from "@tanstack/react-query";
import { useEffect, useRef } from "react";

import { StreakCelebration } from "@/components/student/practice/streak-celebration";
import { flameTier, isMilestone, StreakFlame } from "@/components/student/practice/streak-flame";
import { practiceKeys } from "@/lib/hooks/use-practice";
import { useLocale } from "@/lib/i18n";
import { cn } from "@/lib/utils";

/** Tiêu đề và số ngày của chuỗi, dùng chung cho khung hiện và phần đọc. */
function useStreakLitText(days: number) {
  const { t } = useLocale();
  const milestone = isMilestone(days);
  return {
    milestone,
    title: milestone ? t("practice.streakLit.milestone", { count: days }) : t("practice.streakLit.title"),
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
 * Báo vừa thắp lửa: mở màn nhóm lửa một lần, khung này ở lại trang sau khi đóng màn đó. `scroll` là
 * false khi trang còn báo qua chặng: khi đó chỉ thông báo qua chặng cuộn trang.
 */
export function StreakLitBanner({ days, scroll }: { days: number; scroll: boolean }) {
  const { milestone, title, count } = useStreakLitText(days);
  const tier = flameTier(days);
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
      className={cn(
        "flex items-center gap-4 rounded-2xl border p-5",
        milestone
          ? cn("border-transparent bg-gradient-to-r text-white", tier.celebration)
          : tier.banner,
      )}
    >
      <StreakCelebration days={days} />
      <StreakFlame tier={tier} className="h-16 w-13" />
      <div className="min-w-0">
        <p className="text-lg font-bold">{title}</p>
        <p className="text-sm">{count}</p>
      </div>
    </div>
  );
}
