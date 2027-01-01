"use client";

import { FileQuestion, TriangleAlert } from "lucide-react";

import { AiReviewSection } from "@/components/student/ai-review-panel";
import { GradingResultPanel } from "@/components/student/grading-result-panel";
import { BackLink, OutlineLink } from "@/components/student/practice/practice-ui";
import { RegradeNotice, SlowGradingNotice, StagePassedAnnouncer, StagePassedBanner } from "@/components/student/practice/result-actions";
import { StreakLitAnnouncer, StreakLitBanner } from "@/components/student/practice/streak-lit-banner";
import { useStagePass } from "@/components/student/practice/use-stage-pass";
import { useStreakLit } from "@/components/student/practice/use-streak-lit";
import { EmptyState, ErrorState } from "@/components/shared/page-state";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError } from "@/lib/api/error";
import { isGradingStatus } from "@/lib/helpers/submission-status";
import { usePracticeSubmission, useRegradePracticeSubmission } from "@/lib/hooks/use-practice";
import { useLocale } from "@/lib/i18n";

/** Chi tiết một bài nộp luyện tập. `submissionId` là `undefined` khi URL sai. */
export function PracticeSubmissionView({ submissionId, backHref }: { submissionId: number | undefined; backHref: string }) {
  const { t } = useLocale();
  const query = usePracticeSubmission(submissionId);
  const regrade = useRegradePracticeSubmission();
  const grading = isGradingStatus(query.data?.status);
  const { roadmap, track: trackStage, passedStageId } = useStagePass({ grading });
  const { track: trackStreak, litDays } = useStreakLit({ grading });
  const submission = query.data;

  const back = <BackLink href={backHref}>{t("practice.history")}</BackLink>;

  if (submissionId === undefined || (!submission && query.error instanceof ApiError && query.error.status === 404)) {
    return (
      <div className="space-y-5">
        {back}
        <EmptyState icon={FileQuestion} title={t("practice.history.notFound")} description={t("practice.history.notFoundDesc")} />
      </div>
    );
  }
  if (!submission) {
    return (
      <div className="space-y-5">
        {back}
        {query.error ? (
          <ErrorState error={query.error} onRetry={() => void query.refetch()} />
        ) : (
          <div className="space-y-4" aria-busy="true" aria-label={t("history.loading")}>
            <Skeleton className="h-12 w-full rounded-xl motion-reduce:animate-none" />
            <Skeleton className="h-56 w-full rounded-2xl motion-reduce:animate-none" />
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-0">
          {back}
          <h1 className="mt-2 text-2xl font-bold break-words">{submission.problem_title}</h1>
        </div>
        <OutlineLink href={`/student/practice/problems/${submission.problem_id}`}>{t("practice.history.tryAgain")}</OutlineLink>
      </header>

      {submission.testcases_changed && (
        <p className="flex items-start gap-2 rounded-xl bg-amber-50 p-4 text-sm text-amber-800 dark:bg-amber-500/10 dark:text-amber-200">
          <TriangleAlert className="mt-0.5 size-4 shrink-0" aria-hidden /> {t("practice.history.testcasesChanged")}
        </p>
      )}

      <GradingResultPanel submission={submission} />

      {isGradingStatus(submission.status) && <SlowGradingNotice />}
      {submission.status === "internal_error" && (
        <RegradeNotice pending={regrade.isPending} onRegrade={() => trackStage(() => trackStreak(() => regrade.mutateAsync(submission.id)))} />
      )}
      {submission.status === "accepted" && roadmap && passedStageId !== undefined && (
        <StagePassedBanner roadmap={roadmap} stageId={passedStageId} />
      )}
      {submission.status === "accepted" && litDays !== undefined && (
        <StreakLitBanner days={litDays} scroll={passedStageId === undefined} />
      )}

      <section className="overflow-hidden rounded-2xl border bg-slate-950 text-slate-100">
        <h2 className="border-b border-white/10 px-4 py-2.5 font-mono text-xs text-slate-300">
          {t("submission.sourceTitle")} ({submission.language})
        </h2>
        <pre tabIndex={0} className="overflow-x-auto p-4 font-mono text-xs leading-relaxed text-slate-200">
          <code>{submission.submitted_code}</code>
        </pre>
      </section>

      <AiReviewSection key={submission.id} submission={submission} />
      <StagePassedAnnouncer roadmap={roadmap} stageId={submission.status === "accepted" ? passedStageId : undefined} />
      <StreakLitAnnouncer days={submission.status === "accepted" ? litDays : undefined} />
    </div>
  );
}
