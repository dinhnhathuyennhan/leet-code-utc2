"use client";

import { FileQuestion, LockKeyhole } from "lucide-react";
import { useParams } from "next/navigation";

import { BackLink, OutlineLink, PrimaryLink, StageStatusBadge } from "@/components/student/practice/practice-ui";
import { parseRouteId } from "@/components/student/practice/route-id";
import { StageProblems, StageRules } from "@/components/student/practice/stage-content";
import { findStage } from "@/components/student/practice/stage-progress";
import { useBreadcrumbLabel } from "@/components/shared/breadcrumb-context";
import { Markdown } from "@/components/shared/markdown";
import { EmptyState, ErrorState } from "@/components/shared/page-state";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError } from "@/lib/api/error";
import { localizedField } from "@/lib/helpers/localized-field";
import { usePracticeStage, useRoadmap } from "@/lib/hooks/use-practice";
import { useLocale } from "@/lib/i18n";

/** Trang một chặng: luật qua chặng, bài đọc và ba nhóm bài. */
export default function PracticeStagePage() {
  const stageId = parseRouteId(useParams<{ id: string }>().id);
  const { t, locale } = useLocale();
  const query = usePracticeStage(stageId);
  // Chỉ để lấy số thứ tự chặng; lộ trình lỗi thì trang vẫn dùng được.
  const roadmap = useRoadmap().data;
  const stage = query.data;

  const title = stage && localizedField(stage, "title", locale);
  useBreadcrumbLabel(title);

  const status = query.error instanceof ApiError ? query.error.status : undefined;
  // 404 là chặng đã bị gỡ hoặc xoá: báo ngay cả khi còn bản trong cache, vì các bài trong đó không còn mở được.
  if (stageId === undefined || status === 404) {
    return (
      <EmptyState icon={FileQuestion} title={t("practice.stage.notFound")} description={t("practice.stage.notFoundDesc")}>
        <OutlineLink href="/student/practice" className="mt-3">{t("practice.backToRoadmap")}</OutlineLink>
      </EmptyState>
    );
  }
  if (!stage && status === 403) return <LockedStage stageId={stageId} />;
  if (query.error && !stage) return <ErrorState error={query.error} onRetry={() => void query.refetch()} />;
  if (!stage || title === undefined) {
    return (
      <div className="space-y-5" aria-busy="true" aria-label={t("practice.stage.loading")}>
        <Skeleton className="h-20 w-full rounded-2xl motion-reduce:animate-none" />
        <Skeleton className="h-96 w-full rounded-2xl motion-reduce:animate-none" />
      </div>
    );
  }

  const number = findStage(roadmap, stageId)?.number;
  const summary = localizedField(stage, "summary", locale);
  const reading = localizedField(stage, "reading", locale);

  return (
    <div className="space-y-5">
      <header>
        <BackLink href="/student/practice">{t("practice.backToRoadmap")}</BackLink>
        <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-2">
          <h1 className="min-w-0 text-2xl font-bold break-words">
            {number ? t("practice.stageName", { number, title }) : title}
          </h1>
          <StageStatusBadge status={stage.status} />
        </div>
        {summary && <p className="mt-1 text-sm text-muted-foreground">{summary}</p>}
        {stage.passed_via === "skipped" && <p className="mt-1 text-sm text-muted-foreground">{t("practice.skipped")}</p>}
      </header>

      {/* Màn hình hẹp: luật, bài đọc, danh sách bài. Màn hình rộng: bài đọc bên trái, còn lại bên phải. */}
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(320px,380px)] lg:grid-rows-[auto_1fr]">
        <StageRules stage={stage} className="lg:col-start-2" />
        <article aria-label={t("practice.stage.reading")} className="min-w-0 rounded-2xl border bg-card p-5 sm:p-6 lg:col-start-1 lg:row-span-2 lg:row-start-1">
          <p className="mb-4 text-xs font-semibold tracking-wide text-muted-foreground uppercase">{t("practice.stage.reading")}</p>
          {reading.trim() ? (
            <Markdown className="max-w-[75ch]">{reading}</Markdown>
          ) : (
            <p className="text-sm text-muted-foreground">{t("practice.stage.noReading")}</p>
          )}
        </article>
        <StageProblems problems={stage.problems} className="lg:col-start-2" />
      </div>
    </div>
  );
}

/** Mở thẳng link của chặng còn khoá: nói rõ phải qua chặng nào và dẫn về chặng đang học. */
function LockedStage({ stageId }: { stageId: number }) {
  const { t, locale } = useLocale();
  const roadmap = useRoadmap().data;
  const locked = findStage(roadmap, stageId);
  const previous = locked && roadmap?.stages[locked.number - 2];
  const currentId = roadmap?.current_stage_id;

  return (
    <EmptyState
      icon={LockKeyhole}
      title={t("practice.stage.lockedTitle")}
      description={
        locked && previous
          ? t("practice.unlockHint", { number: locked.number - 1, title: localizedField(previous, "title", locale) })
          : t("practice.unlockHintFallback")
      }
    >
      <div className="mt-3 flex flex-wrap justify-center gap-2">
        {currentId != null && <PrimaryLink href={`/student/practice/stages/${currentId}`}>{t("practice.continue")}</PrimaryLink>}
        <OutlineLink href="/student/practice">{t("practice.backToRoadmap")}</OutlineLink>
      </div>
    </EmptyState>
  );
}
