"use client";

import { useState } from "react";
import { Ban, Check, Loader2, Plus, Search } from "lucide-react";

import {
  ProblemLevelSelect,
  ProblemTagSelect,
  type ProblemLevelFilter,
} from "@/components/shared/problem-filter-selects";
import { ProblemTagBadges } from "@/components/shared/problem-tags";
import { ErrorState } from "@/components/shared/page-state";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type { ProblemListItem } from "@/lib/api/endpoints/problems";
import { localizedField } from "@/lib/helpers/localized-field";
import { useAdminStages } from "@/lib/hooks/use-admin-roadmap";
import { useDebouncedValue } from "@/lib/hooks/use-debounced-value";
import { useInfiniteProblems } from "@/lib/hooks/use-problems";
import { useLocale } from "@/lib/i18n";
import type { AdminStageItem, StageSection } from "@/lib/types/practice";
import { cn } from "@/lib/utils";
import { adminLevelLabel } from "../admin-problem-bank";

/**
 * Chọn bài ngân hàng cho một nhóm của chặng. Bài không dùng được (ở chặng khác, tắt luyện tập, chưa có
 * testcase...) vẫn hiện kèm lý do nhưng không bấm được.
 */
export function StageProblemPicker({ stageId, section, items, onToggle }: {
  stageId: number;
  section: StageSection;
  /** Bài đang có trong chặng, gồm cả thay đổi chưa lưu. */
  items: AdminStageItem[];
  onToggle: (problem: ProblemListItem) => void;
}) {
  const { t, locale } = useLocale();
  const [query, setQuery] = useState("");
  const [level, setLevel] = useState<ProblemLevelFilter>("");
  const [tag, setTag] = useState("");
  const debounced = useDebouncedValue(query, 300);
  const stages = useAdminStages();
  const problems = useInfiniteProblems({
    q: debounced.trim() || undefined,
    level: level || undefined,
    tag: tag ? [tag] : undefined,
    bank_only: true,
    page_size: 20,
  });
  const list = problems.data?.pages.flatMap((page) => page.items) ?? [];

  function blockedReason(problem: ProblemListItem): string | null {
    const current = items.find((item) => item.problem_id === problem.id);
    if (current) {
      return current.section === section ? null : t("adminRoadmap.inSection", { section: t(`practice.section.${current.section}`) });
    }
    const other = stages.data?.find(
      (stage) => stage.stage_id !== stageId && stage.items.some((item) => item.problem_id === problem.id),
    );
    if (other) return t("adminRoadmap.inStage", { title: localizedField(other, "title", locale) });
    if (problem.practice_enabled === false) return t("adminRoadmap.practiceOff");
    if (problem.total_number_testcase === 0) return t("adminRoadmap.noTestcase");
    if (!problem.supported_languages.length) return t("problem.needsReimport");
    return null;
  }

  return (
    <div className="min-w-0 space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative min-w-0 flex-1 basis-56">
          <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input value={query} onChange={(event) => setQuery(event.target.value)} className="h-9 pl-9" placeholder={t("adminRoadmap.picker.search")} aria-label={t("adminRoadmap.picker.search")} />
        </div>
        <ProblemLevelSelect value={level} onChange={setLevel} />
        <ProblemTagSelect value={tag} onChange={setTag} />
      </div>
      <div className="max-h-[45dvh] space-y-2 overflow-y-auto rounded-xl border bg-muted/40 p-2">
        {problems.isPending ? (
          <p role="status" className="flex items-center justify-center gap-2 py-8 text-sm text-muted-foreground">
            <Loader2 className="size-4 animate-spin" />{t("admin.adminProblemBank.loading")}
          </p>
        ) : !list.length && !problems.isError ? (
          <p className="py-8 text-center text-sm text-muted-foreground">{t("adminRoadmap.picker.empty")}</p>
        ) : (
          list.map((problem) => {
            const selected = items.some((item) => item.problem_id === problem.id && item.section === section);
            const blocked = blockedReason(problem);
            const Icon = selected ? Check : blocked ? Ban : Plus;
            return (
              <button
                key={problem.id}
                type="button"
                aria-pressed={selected}
                disabled={Boolean(blocked)}
                onClick={() => onToggle(problem)}
                className={cn(
                  "flex w-full min-w-0 items-center justify-between gap-3 rounded-lg border bg-card px-3 py-2.5 text-left text-sm transition-colors outline-none focus-visible:ring-3 focus-visible:ring-ring/50",
                  selected && "border-indigo-400 bg-indigo-50 dark:border-indigo-500/60 dark:bg-indigo-500/15",
                  blocked ? "cursor-not-allowed" : "hover:border-indigo-300 dark:hover:border-indigo-500/50",
                )}
              >
                <span className={cn("min-w-0 flex-1 space-y-1", blocked && "text-muted-foreground")}>
                  <span className="block font-medium break-words">{problem.title}</span>
                  <span className="flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground">
                    <span>{problem.code || `#${problem.id}`} · {adminLevelLabel(problem.level)} · {t("adminRoadmap.testcaseCount", { count: problem.total_number_testcase })}</span>
                    <ProblemTagBadges tags={problem.tags} />
                  </span>
                  {blocked && <span className="block text-xs font-medium text-amber-700 dark:text-amber-300">{blocked}</span>}
                </span>
                <Icon aria-hidden className={cn("size-4 shrink-0", selected ? "text-indigo-700 dark:text-indigo-300" : "text-muted-foreground")} />
              </button>
            );
          })
        )}
        {problems.isError && (
          <ErrorState error={problems.error} onRetry={() => void (problems.data ? problems.fetchNextPage() : problems.refetch())} />
        )}
        {problems.hasNextPage && !problems.isError && (
          <div className="flex justify-center">
            <Button type="button" variant="ghost" size="sm" disabled={problems.isFetchingNextPage} onClick={() => void problems.fetchNextPage()}>
              {problems.isFetchingNextPage && <Loader2 className="size-4 animate-spin" />}{t("adminRoadmap.picker.more")}
            </Button>
          </div>
        )}
      </div>
    </div>
  );
}
