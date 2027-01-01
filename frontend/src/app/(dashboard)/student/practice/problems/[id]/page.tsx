"use client";

import { CircleCheck, FileQuestion } from "lucide-react";
import { useParams } from "next/navigation";

import { BackLink, OutlineLink } from "@/components/student/practice/practice-ui";
import { RegradeNotice, SlowGradingNotice, StagePassedAnnouncer, StagePassedBanner } from "@/components/student/practice/result-actions";
import { parseRouteId } from "@/components/student/practice/route-id";
import { findStage } from "@/components/student/practice/stage-progress";
import { StreakLitAnnouncer, StreakLitBanner } from "@/components/student/practice/streak-lit-banner";
import { historyHref } from "@/components/student/practice/submission-list";
import { useStagePass } from "@/components/student/practice/use-stage-pass";
import { useStreakLit } from "@/components/student/practice/use-streak-lit";
import { ProblemWorkspace, ProblemWorkspaceSkeleton } from "@/components/student/problem-workspace";
import { useBreadcrumbLabel } from "@/components/shared/breadcrumb-context";
import { EmptyState, ErrorState } from "@/components/shared/page-state";
import { ProblemTagBadges } from "@/components/shared/problem-tags";
import { ApiError } from "@/lib/api/error";
import { localizedField } from "@/lib/helpers/localized-field";
import { isGradingStatus } from "@/lib/helpers/submission-status";
import {
  usePracticeProblem,
  useRegradePracticeSubmission,
  useRunPracticeCode,
  useSubmitPracticeCode,
} from "@/lib/hooks/use-practice";
import { useSubmissionResult } from "@/lib/hooks/use-submissions";
import { useLocale } from "@/lib/i18n";
import type { SubmissionResult } from "@/lib/types/submission";

/** Trang làm bài luyện tập. Đổi sang bài khác thì làm lại mọi trạng thái từ đầu. */
export default function PracticeProblemPage() {
  const problemId = parseRouteId(useParams<{ id: string }>().id);
  return problemId === undefined ? <ProblemNotFound /> : <PracticeProblemView key={problemId} problemId={problemId} />;
}

function PracticeProblemView({ problemId }: { problemId: number }) {
  const { t, locale } = useLocale();
  const query = usePracticeProblem(problemId);
  const run = useRunPracticeCode(problemId);
  const submit = useSubmitPracticeCode(problemId);
  const regrade = useRegradePracticeSubmission();
  const { roadmap, track: trackStage, passedStageId } = useStagePass();
  const { track: trackStreak, litDays } = useStreakLit();
  const accepted = useSubmissionResult(submit.data?.submission_id).data?.status === "accepted";
  const problem = query.data;

  useBreadcrumbLabel(problem?.title);

  // Chỉ báo lỗi khi chưa có dữ liệu: gỡ khung làm bài thì mất code đang soạn.
  if (!problem) {
    if (query.error instanceof ApiError && query.error.status === 404) return <ProblemNotFound />;
    if (query.error) return <ErrorState error={query.error} onRetry={() => void query.refetch()} />;
    return <ProblemWorkspaceSkeleton />;
  }

  /** Ghi mốc qua chặng và mốc thắp lửa trước khi nộp hoặc chấm lại. */
  function track<Result>(action: () => Promise<Result>) {
    return trackStage(() => trackStreak(action));
  }

  const stage = findStage(roadmap, problem.stage_id);
  const stageHref = problem.stage_id === null ? null : `/student/practice/stages/${problem.stage_id}`;

  function mainAction(result: SubmissionResult) {
    if (isGradingStatus(result.status)) return <SlowGradingNotice key={result.submission_id} />;
    if (result.status === "internal_error") {
      return <RegradeNotice pending={regrade.isPending} onRegrade={() => track(() => regrade.mutateAsync(result.submission_id))} />;
    }
    if (result.status !== "accepted") return null;
    return (
      <>
        {roadmap && passedStageId !== undefined && <StagePassedBanner roadmap={roadmap} stageId={passedStageId} />}
        {litDays !== undefined && <StreakLitBanner days={litDays} scroll={passedStageId === undefined} />}
      </>
    );
  }

  function renderResultActions(result: SubmissionResult) {
    const passedStage = result.status === "accepted" && passedStageId !== undefined;
    return (
      <>
        {mainAction(result)}
        <div className="flex flex-wrap gap-2">
          {result.status === "accepted" && !passedStage && stageHref && (
            <OutlineLink href={stageHref}>{t("practice.problem.backToStage")}</OutlineLink>
          )}
          <OutlineLink href={historyHref(1, result.submission_id)}>{t("practice.viewSubmission")}</OutlineLink>
        </div>
      </>
    );
  }

  return (
    <>
      <ProblemWorkspace
        problem={problem}
        collapseHint
        onRun={run.mutateAsync}
        onSubmit={(payload) => track(() => submit.mutateAsync(payload))}
        renderResultActions={renderResultActions}
        statementExtra={problem.complexity && (
          <section className="space-y-2">
            <h2 className="font-bold text-[#2f226b] dark:text-indigo-300">{t("practice.problem.complexity")}</h2>
            <p className="text-sm whitespace-pre-wrap">{problem.complexity}</p>
          </section>
        )}
        header={() => (
          <header>
            <BackLink href={stageHref ?? "/student/practice"}>
              {stage
                ? t("practice.stageName", { number: stage.number, title: localizedField(stage.stage, "title", locale) })
                : t(stageHref ? "practice.problem.backToStage" : "practice.backToRoadmap")}
            </BackLink>
            <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-2">
              <h1 className="min-w-0 text-2xl font-bold break-words">{problem.title}</h1>
              {problem.solved && (
                <span className="inline-flex items-center gap-1 rounded-md bg-emerald-100 px-2 py-0.5 text-xs font-semibold text-emerald-800 dark:bg-emerald-500/20 dark:text-emerald-300">
                  <CircleCheck className="size-3.5" aria-hidden /> {t("practice.solved")}
                </span>
              )}
            </div>
            <ProblemTagBadges tags={problem.tags} className="mt-2" />
          </header>
        )}
      />
      <StagePassedAnnouncer roadmap={roadmap} stageId={accepted ? passedStageId : undefined} />
      <StreakLitAnnouncer days={accepted ? litDays : undefined} />
    </>
  );
}

function ProblemNotFound() {
  const { t } = useLocale();
  return (
    <EmptyState icon={FileQuestion} title={t("practice.problem.notFound")} description={t("practice.problem.notFoundDesc")}>
      <OutlineLink href="/student/practice" className="mt-3">{t("practice.backToRoadmap")}</OutlineLink>
    </EmptyState>
  );
}
