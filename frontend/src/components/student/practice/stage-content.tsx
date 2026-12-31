"use client";

import Link from "next/link";
import { ArrowRight, ChevronRight, Circle, CircleCheck } from "lucide-react";
import { useId } from "react";

import { LevelBadge, PrimaryLink, RequiredProgress } from "@/components/student/practice/practice-ui";
import { COMPLETE_MIN_APPLY, SKIP_MIN_APPLY, requiredToComplete } from "@/components/student/practice/stage-progress";
import { ProblemTagBadges } from "@/components/shared/problem-tags";
import { useLocale } from "@/lib/i18n";
import { STAGE_SECTIONS, type StageDetail, type StageProblem, type StageSection } from "@/lib/types/practice";
import { cn } from "@/lib/utils";

/** Id của danh sách bài, đích của link "Xem danh sách bài" trên màn hình hẹp. */
const PROBLEMS_ID = "stage-problems";

/** Hai cách qua chặng kèm tiến độ hiện tại, và nút làm bài chưa giải đầu tiên. */
export function StageRules({ stage, className }: { stage: StageDetail; className?: string }) {
  const { t } = useLocale();
  const titleId = useId();
  const next = STAGE_SECTIONS.flatMap((section) => stage.problems.filter((item) => item.section === section))
    .find((item) => !item.solved);

  return (
    <section aria-labelledby={titleId} className={cn("space-y-4 rounded-2xl border bg-card p-5", className)}>
      <div>
        <h2 id={titleId} className="font-bold">{t("practice.stage.rules")}</h2>
        <p className="text-sm text-muted-foreground">{t("practice.stage.rulesDesc")}</p>
      </div>
      <RequiredProgress value={stage.required_solved} max={stage.required_total} />
      <ul className="space-y-3">
        <Rule
          title={t("practice.stage.complete")}
          text={t("practice.stage.completeRule", { needed: requiredToComplete(stage.required_total), total: stage.required_total })}
          solved={stage.apply_solved}
          needed={COMPLETE_MIN_APPLY}
        />
        <Rule
          title={t("practice.stage.skip")}
          text={t("practice.stage.skipRule")}
          solved={stage.apply_solved}
          needed={SKIP_MIN_APPLY}
        />
      </ul>
      <p className="text-xs text-muted-foreground">{t("practice.stage.challengeNote")}</p>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        {next && (
          <PrimaryLink href={`/student/practice/problems/${next.problem_id}`}>
            {t("practice.stage.nextProblem")} <ArrowRight className="size-4" aria-hidden />
          </PrimaryLink>
        )}
        <a href={`#${PROBLEMS_ID}`} className="text-sm font-medium text-indigo-700 hover:underline lg:hidden dark:text-indigo-300">
          {t("practice.stage.toProblems")}
        </a>
      </div>
    </section>
  );
}

function Rule({ title, text, solved, needed }: { title: string; text: string; solved: number; needed: number }) {
  const { t } = useLocale();
  return (
    <li className="rounded-xl bg-indigo-50/70 p-3 text-sm dark:bg-indigo-500/10">
      <div className="flex items-center justify-between gap-2">
        <span className="font-semibold">{title}</span>
        <span className="text-xs font-medium tabular-nums text-muted-foreground">
          {t("practice.applyProgress", { solved: Math.min(solved, needed), total: needed })}
        </span>
      </div>
      <p className="mt-1 leading-6 text-muted-foreground">{text}</p>
    </li>
  );
}

/** Ba nhóm bài của chặng; nhóm không có bài thì ẩn. */
export function StageProblems({ problems, className }: { problems: StageProblem[]; className?: string }) {
  return (
    <div id={PROBLEMS_ID} className={cn("scroll-mt-20 space-y-5", className)}>
      {STAGE_SECTIONS.map((section) => (
        <ProblemSection key={section} section={section} problems={problems.filter((item) => item.section === section)} />
      ))}
    </div>
  );
}

function ProblemSection({ section, problems }: { section: StageSection; problems: StageProblem[] }) {
  const { t } = useLocale();
  const titleId = useId();
  if (!problems.length) return null;
  return (
    <section aria-labelledby={titleId} className="overflow-hidden rounded-2xl border bg-card">
      <div className="flex items-center gap-2 border-b px-4 py-3">
        <h2 id={titleId} className="font-bold">{t(`practice.section.${section}`)}</h2>
        {section === "challenge" && (
          <span className="text-xs text-muted-foreground">{t("practice.stage.optional")}</span>
        )}
        <span className="ml-auto text-sm font-semibold tabular-nums text-muted-foreground">
          {problems.filter((item) => item.solved).length}/{problems.length}
        </span>
      </div>
      <ul className="divide-y">
        {problems.map((problem) => <ProblemRow key={problem.problem_id} problem={problem} />)}
      </ul>
    </section>
  );
}

function ProblemRow({ problem }: { problem: StageProblem }) {
  const { t } = useLocale();
  const Icon = problem.solved ? CircleCheck : Circle;
  return (
    <li>
      <Link
        href={`/student/practice/problems/${problem.problem_id}`}
        className="flex items-center gap-3 px-4 py-3 outline-none transition-colors hover:bg-muted/40 focus-visible:ring-3 focus-visible:ring-indigo-500 focus-visible:ring-inset"
      >
        <Icon
          aria-hidden
          className={cn("size-5 shrink-0", problem.solved ? "text-emerald-600 dark:text-emerald-400" : "text-muted-foreground")}
        />
        <span className="min-w-0 flex-1 space-y-1">
          <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <span className="text-sm font-semibold break-words">{problem.title}</span>
            <LevelBadge level={problem.level} />
          </span>
          <ProblemTagBadges tags={problem.tags} />
          <span className="sr-only">{t(problem.solved ? "practice.solved" : "practice.unsolved")}</span>
        </span>
        <ChevronRight className="size-4 shrink-0 text-muted-foreground" aria-hidden />
      </Link>
    </li>
  );
}
