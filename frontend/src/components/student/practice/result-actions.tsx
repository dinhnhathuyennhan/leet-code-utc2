"use client";

import { ArrowRight, RefreshCw, Trophy } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";

import { OutlineLink, PrimaryLink } from "@/components/student/practice/practice-ui";
import { findStage, nextStageAfter } from "@/components/student/practice/stage-progress";
import { Button } from "@/components/ui/button";
import { getErrorMessage } from "@/lib/helpers/error-message";
import { localizedField } from "@/lib/helpers/localized-field";
import { useLocale } from "@/lib/i18n";
import type { Roadmap } from "@/lib/types/practice";
import { cn } from "@/lib/utils";

/**
 * Đọc thông báo qua chặng cho trình đọc màn hình. Trang phải luôn dựng vùng này: vùng live xuất
 * hiện cùng lúc với nội dung thường bị bỏ qua.
 */
export function StagePassedAnnouncer({ roadmap, stageId }: { roadmap: Roadmap | undefined; stageId: number | undefined }) {
  const { t, locale } = useLocale();
  const passed = findStage(roadmap, stageId);
  const next = roadmap && passed && nextStageAfter(roadmap, passed.stage.stage_id);
  return (
    <div aria-live="polite" className="sr-only">
      {passed &&
        `${t("practice.passed.title", { number: passed.number, title: localizedField(passed.stage, "title", locale) })} ${t(next ? "practice.passed.nextReady" : "practice.passed.allDone")}`}
    </div>
  );
}

/**
 * Báo vừa qua chặng, kèm nút sang chặng kế (hoặc báo đã qua hết). Khi hiện ra thì tự cuộn vào
 * tầm nhìn, không chuyển focus.
 */
export function StagePassedBanner({ roadmap, stageId }: { roadmap: Roadmap; stageId: number }) {
  const { t, locale } = useLocale();
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    ref.current?.scrollIntoView({ block: "center", behavior: reduced ? "auto" : "smooth" });
  }, []);
  const passed = findStage(roadmap, stageId);
  if (!passed) return null;
  const next = findStage(roadmap, nextStageAfter(roadmap, stageId)?.stage_id);

  return (
    <div
      ref={ref}
      className="flex flex-col gap-4 rounded-2xl bg-gradient-to-br from-[#352078] to-[#5b3aa8] p-5 text-white motion-safe:animate-in motion-safe:fade-in motion-safe:zoom-in-95 motion-safe:duration-500 sm:flex-row sm:items-center"
    >
      <Trophy className="size-10 shrink-0 text-amber-300" aria-hidden />
      <div className="min-w-0 flex-1">
        <p className="text-lg font-bold">
          {t("practice.passed.title", { number: passed.number, title: localizedField(passed.stage, "title", locale) })}
        </p>
        <p className="text-sm text-indigo-100">{t(next ? "practice.passed.nextReady" : "practice.passed.allDone")}</p>
      </div>
      {next ? (
        <PrimaryLink
          href={`/student/practice/stages/${next.stage.stage_id}`}
          className="h-auto min-h-9 bg-white py-2 whitespace-normal text-[#352078] hover:bg-indigo-50 focus-visible:ring-white/70"
        >
          {t("practice.passed.goNext", { number: next.number, title: localizedField(next.stage, "title", locale) })}
          <ArrowRight className="size-4" aria-hidden />
        </PrimaryLink>
      ) : (
        <OutlineLink href="/student/practice" className="border-white/40 bg-transparent text-white hover:bg-white/10 hover:text-white dark:border-white/40 dark:bg-transparent">
          {t("practice.backToRoadmap")}
        </OutlineLink>
      )}
    </div>
  );
}

const SLOW_GRADING_MS = 30_000;

/** Dựng khi bài đang chấm; quá 30 giây thì giải thích là máy chấm chậm và bài không bị mất. */
export function SlowGradingNotice() {
  const { t } = useLocale();
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setSlow(true), SLOW_GRADING_MS);
    return () => clearTimeout(timer);
  }, []);
  return (
    <div aria-live="polite">
      {slow && (
        <p className="rounded-2xl bg-sky-50 p-4 text-sm text-sky-900 dark:bg-sky-500/10 dark:text-sky-200">
          {t("practice.slowGrading")}
        </p>
      )}
    </div>
  );
}

/** Bài bị lỗi hệ thống chấm: giải thích và cho chấm lại. */
export function RegradeNotice({ onRegrade, pending, className }: { onRegrade: () => Promise<unknown>; pending: boolean; className?: string }) {
  const { t } = useLocale();
  return (
    <div className={cn("flex flex-wrap items-center justify-between gap-3 rounded-2xl border bg-card p-4", className)}>
      <p className="text-sm">{t("practice.regradeHint")}</p>
      <Button
        variant="outline"
        size="lg"
        disabled={pending}
        onClick={() => void onRegrade().catch((error) => toast.error(getErrorMessage(error)))}
      >
        <RefreshCw className={cn("size-4", pending && "motion-safe:animate-spin")} aria-hidden /> {t("practice.regrade")}
      </Button>
    </div>
  );
}
