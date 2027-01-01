"use client";

import { useIsFetching } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";

import styles from "@/components/student/practice/streak-effects.module.css";
import { BurningFlame, Sparks } from "@/components/student/practice/streak-flame";
import { practiceKeys } from "@/lib/hooks/use-practice";
import { useLocale } from "@/lib/i18n";
import { cn } from "@/lib/utils";

/** Số ngày của chuỗi được ăn mừng lớn hơn. */
const MILESTONES = [7, 30, 100];
/** Phần khung phải vào tầm nhìn thì hiệu ứng mới chạy. */
const VISIBLE_RATIO = 0.6;

/** Tiêu đề và số ngày của chuỗi, dùng chung cho khung hiện và phần đọc. */
function useStreakLitText(days: number) {
  const { t } = useLocale();
  const milestone = MILESTONES.includes(days);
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
 * Báo vừa thắp lửa: ngọn lửa bùng lên, tia lửa bắn ra và số ngày nhảy lên một. Hiệu ứng chờ khung
 * vào tầm nhìn mới chạy, vì trang còn đang cuộn tới khung. `scroll` là false khi trang còn báo qua chặng:
 * khi đó chỉ thông báo qua chặng cuộn trang.
 */
export function StreakLitBanner({ days, scroll }: { days: number; scroll: boolean }) {
  const { t } = useLocale();
  const { milestone, title, count } = useStreakLitText(days);
  const [play, setPlay] = useState(() => typeof IntersectionObserver === "undefined");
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

  useEffect(() => {
    if (play || !ref.current) return;
    const observer = new IntersectionObserver(
      (entries) => { if (entries.some((entry) => entry.intersectionRatio >= VISIBLE_RATIO)) setPlay(true); },
      { threshold: VISIBLE_RATIO },
    );
    observer.observe(ref.current);
    return () => observer.disconnect();
  }, [play]);

  const daysText = (value: number) => t(value === 1 ? "practice.streak.days.one" : "practice.streak.days.other", { count: value });

  return (
    <div
      ref={ref}
      data-play={play}
      data-milestone={milestone}
      className={cn(
        "relative flex items-center gap-5 overflow-hidden rounded-2xl border p-5",
        styles.celebrate,
        milestone
          ? "border-transparent bg-gradient-to-r from-orange-700 to-red-700 py-7 text-white"
          : "border-orange-200 bg-orange-50 text-orange-950 dark:border-orange-500/30 dark:bg-orange-500/10 dark:text-orange-100",
      )}
    >
      {milestone && <Sparks count={44} spread light />}
      <span className="relative shrink-0">
        <Sparks count={14} light={milestone} />
        <span className={cn("block", styles.ignite)}>
          <BurningFlame
            className={milestone ? "size-20" : "size-16"}
            outerClassName={milestone ? "text-amber-300" : "text-orange-500"}
            innerClassName={milestone ? "text-red-600" : "text-amber-200"}
          />
        </span>
      </span>
      <div className="relative min-w-0">
        <p className={cn("font-bold", milestone ? "text-xl" : "text-lg")}>{title}</p>
        <p className="sr-only">{count}</p>
        <p aria-hidden className={cn("whitespace-nowrap leading-tight font-extrabold tabular-nums", milestone ? "text-4xl sm:text-5xl" : "text-4xl")}>
          <span className={styles.roll}>
            <span className={styles.previous}>{daysText(days - 1)}</span>
            <span className={styles.next}>{daysText(days)}</span>
          </span>
        </p>
      </div>
    </div>
  );
}
