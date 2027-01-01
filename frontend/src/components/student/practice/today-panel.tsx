"use client";

import { useEffect, useRef } from "react";
import Link from "next/link";
import { CircleCheck, Flame, RotateCcw, Snowflake } from "lucide-react";

import { LevelBadge, OutlineLink, PrimaryLink } from "@/components/student/practice/practice-ui";
import { StreakCalendar } from "@/components/student/practice/streak-calendar";
import { BurningFlame } from "@/components/student/practice/streak-flame";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useToday } from "@/lib/hooks/use-practice";
import { useLocale } from "@/lib/i18n";
import type { DailyProblem, Streak } from "@/lib/types/practice";
import { cn } from "@/lib/utils";

/**
 * Khung lửa và bài hôm nay, dùng chung cho trang Lộ trình và trang Tổng quan.
 * `showRoadmapLink`: tắt ở trang Lộ trình vì nút sẽ trỏ về chính trang đó.
 * `onGraded`: gọi một lần khi bài đang chờ vừa có kết quả, để trang tải lại phần của mình.
 */
export function TodayPanel({ showRoadmapLink = true, onGraded }: { showRoadmapLink?: boolean; onGraded?: () => void }) {
  const { t } = useLocale();
  const query = useToday();
  const grading = query.data?.streak.waiting === "grading";
  const wasGrading = useRef(false);

  useEffect(() => {
    if (wasGrading.current && !grading) onGraded?.();
    wasGrading.current = grading;
  }, [grading, onGraded]);

  // Mất mạng ngay lần tải đầu thì query tạm dừng mãi: báo lỗi ở nhánh dưới thay vì hiện khung chờ.
  if (query.isPending && !query.isPaused) {
    return (
      <div aria-busy="true" aria-label={t("practice.today.loading")}>
        {/* Cao gần bằng khung thật (một cột / hai cột) để nội dung bên dưới không nhảy. */}
        <Skeleton className="h-[698px] lg:h-[402px] w-full rounded-2xl motion-reduce:animate-none" />
      </div>
    );
  }

  if (!query.data) {
    return (
      <div role="alert" className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-dashed bg-card p-4 text-sm">
        <p>{t("practice.today.loadError")}</p>
        <Button variant="outline" size="lg" onClick={() => void query.refetch()}>
          <RotateCcw className="size-4" aria-hidden /> {t("action.retry")}
        </Button>
      </div>
    );
  }

  const { streak, problem } = query.data;
  // Thứ tự trong DOM (và trên điện thoại): lửa, bài hôm nay, rồi lịch.
  const panel = (
    <div className="grid grid-cols-1 overflow-hidden rounded-2xl border bg-card shadow-sm lg:grid-cols-2 lg:grid-rows-[auto_1fr]">
      <StreakSummary streak={streak} />
      <TodayProblem problem={problem} showRoadmapLink={showRoadmapLink} />
      <div className="min-w-0 border-t p-4 sm:p-5 lg:col-start-1 lg:row-start-2 lg:border-t-0 lg:pt-0">
        <StreakCalendar calendar={streak.calendar} />
      </div>
    </div>
  );

  // Tải lại lỗi hoặc mất mạng (query tạm dừng) mà còn dữ liệu cũ thì vẫn hiện khung, chỉ thêm dòng báo.
  return (
    <div className="space-y-2">
      {(query.isError || query.isPaused) && (
        <div role="status" className="flex flex-wrap items-center justify-between gap-2 text-sm text-muted-foreground">
          <p>{t("practice.today.staleError")}</p>
          <Button variant="outline" size="sm" onClick={() => void query.refetch()}>
            <RotateCcw className="size-4" aria-hidden /> {t("action.retry")}
          </Button>
        </div>
      )}
      {panel}
    </div>
  );
}

function StreakSummary({ streak }: { streak: Streak }) {
  const { t } = useLocale();
  const { current, longest, lit_today: lit, waiting } = streak;

  return (
    <section aria-labelledby="streak-title" className="min-w-0 space-y-3 p-4 sm:p-5 lg:col-start-1 lg:row-start-1">
      <div className="flex items-center gap-4">
        <span
          data-testid="streak-flame"
          data-lit={lit}
          aria-hidden
          className={cn(
            "flex size-16 shrink-0 items-center justify-center rounded-2xl",
            lit ? "bg-gradient-to-t from-orange-500 to-amber-300 text-white" : "border-2 border-dashed bg-muted text-muted-foreground",
          )}
        >
          {lit
            ? <BurningFlame className="size-11" outerClassName="text-white" innerClassName="text-amber-400" />
            : <Flame className="size-9" />}
        </span>
        <div className="min-w-0">
          <h2 id="streak-title" className="text-sm font-semibold text-muted-foreground">{t("practice.streak.title")}</h2>
          <p className="text-3xl font-bold leading-tight tabular-nums">
            {t(current === 1 ? "practice.streak.days.one" : "practice.streak.days.other", { count: current })}
          </p>
          <p className="text-xs text-muted-foreground">
            {t(longest === 1 ? "practice.streak.longest.one" : "practice.streak.longest.other", { count: longest })}
          </p>
        </div>
      </div>

      <div className="space-y-0.5">
        <p className="font-semibold">{t(lit ? "practice.streak.lit" : "practice.streak.unlit")}</p>
        {/* Còn bài chờ kết quả thì không nhắc giữ chuỗi: lửa chưa mất. */}
        {(lit || !waiting) && (
          <p className="text-sm text-muted-foreground">
            {t(lit ? "practice.streak.litHint" : current > 0 ? "practice.streak.unlitHint" : "practice.streak.startHint")}
          </p>
        )}
      </div>

      {waiting && (
        <div role="status" className="rounded-lg bg-indigo-50 px-3 py-2 text-sm text-indigo-900 dark:bg-indigo-500/15 dark:text-indigo-100">
          <p>{t(waiting === "grading" ? "practice.streak.grading" : "practice.streak.failed")}</p>
          {waiting === "failed" && (
            <Link href="/student/practice/history" className="mt-1 inline-block font-semibold underline underline-offset-2">
              {t("practice.streak.failedLink")}
            </Link>
          )}
        </div>
      )}

      <div className="flex items-start gap-2 text-sm">
        <Snowflake className="mt-0.5 size-4 shrink-0 text-sky-600 dark:text-sky-300" aria-hidden />
        <div>
          <p className="font-medium">
            {t("practice.streak.freezes", { count: streak.freezes_left, total: streak.freezes_per_month })}
          </p>
          <p className="text-xs text-muted-foreground">{t("practice.streak.freezesHint")}</p>
        </div>
      </div>
    </section>
  );
}

function TodayProblem({ problem, showRoadmapLink }: { problem: DailyProblem | null; showRoadmapLink: boolean }) {
  const { t } = useLocale();

  return (
    <section
      aria-labelledby="today-title"
      className="flex min-w-0 flex-col items-start justify-center gap-3 border-t bg-indigo-50/60 p-4 sm:p-5 lg:col-start-2 lg:row-span-2 lg:row-start-1 lg:border-t-0 lg:border-l dark:bg-indigo-500/10"
    >
      <h2 id="today-title" className="text-sm font-semibold text-muted-foreground">{t("practice.today.title")}</h2>
      {!problem ? (
        <div className="space-y-1">
          <p className="text-lg font-bold">{t("practice.today.emptyTitle")}</p>
          <p className="text-sm text-muted-foreground">{t("practice.today.emptyDesc")}</p>
        </div>
      ) : (
        <>
          <div className="flex max-w-full flex-wrap items-center gap-2">
            <h3 className="min-w-0 text-xl font-bold break-words">{problem.title}</h3>
            <LevelBadge level={problem.level} />
          </div>
          {problem.done ? (
            <>
              <p className="inline-flex items-center gap-1.5 font-semibold text-emerald-700 dark:text-emerald-300">
                <CircleCheck className="size-5 shrink-0" aria-hidden /> {t("practice.today.done")}
              </p>
              {showRoadmapLink && <OutlineLink href="/student/practice">{t("practice.today.toRoadmap")}</OutlineLink>}
            </>
          ) : (
            <>
              <p className="text-sm text-muted-foreground">{t(`practice.today.source.${problem.source}`)}</p>
              <PrimaryLink href={`/student/practice/problems/${problem.problem_id}`}>{t("practice.today.solve")}</PrimaryLink>
            </>
          )}
        </>
      )}
    </section>
  );
}
