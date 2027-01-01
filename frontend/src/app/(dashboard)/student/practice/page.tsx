"use client";

import { History, Route } from "lucide-react";

import { OutlineLink } from "@/components/student/practice/practice-ui";
import { RoadmapHero, StageMap } from "@/components/student/practice/stage-map";
import { TodayPanel } from "@/components/student/practice/today-panel";
import { EmptyState, ErrorState } from "@/components/shared/page-state";
import { Skeleton } from "@/components/ui/skeleton";
import { useRoadmap } from "@/lib/hooks/use-practice";
import { useLocale } from "@/lib/i18n";

/** Trang lộ trình luyện tập: chặng hiện tại, nút "Tiếp tục" và bản đồ mọi chặng đang công bố. */
export default function PracticeRoadmapPage() {
  const { t } = useLocale();
  const query = useRoadmap();

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight sm:text-3xl">{t("practice.roadmap.title")}</h1>
          <p className="mt-1 max-w-2xl text-sm text-muted-foreground">{t("practice.roadmap.desc")}</p>
        </div>
        <OutlineLink href="/student/practice/history">
          <History className="size-4" aria-hidden /> {t("practice.history")}
        </OutlineLink>
      </header>

      <TodayPanel showRoadmapLink={false} onGraded={() => void query.refetch()} />

      {query.isPending ? (
        <div className="space-y-5" aria-busy="true" aria-label={t("practice.roadmap.loading")}>
          <Skeleton className="h-44 w-full rounded-2xl motion-reduce:animate-none" />
          {[1, 2, 3].map((item) => <Skeleton key={item} className="ml-14 h-28 rounded-2xl motion-reduce:animate-none" />)}
        </div>
      ) : !query.data ? (
        <ErrorState error={query.error} onRetry={() => void query.refetch()} />
      ) : !query.data.stages.length ? (
        <EmptyState icon={Route} title={t("practice.roadmap.emptyTitle")} description={t("practice.roadmap.emptyDesc")} />
      ) : (
        <>
          <RoadmapHero roadmap={query.data} />
          <StageMap roadmap={query.data} />
        </>
      )}
    </div>
  );
}
