"use client";

import Link from "next/link";
import { ArrowRight, Check, LockKeyhole, LockKeyholeOpen, MapPin, Trophy } from "lucide-react";

import { RequiredProgress, StageStatusBadge } from "@/components/student/practice/practice-ui";
import { findStage, remainingToPass } from "@/components/student/practice/stage-progress";
import { buttonVariants } from "@/components/ui/button";
import { localizedField } from "@/lib/helpers/localized-field";
import { useLocale } from "@/lib/i18n";
import type { Roadmap, RoadmapStageSummary } from "@/lib/types/practice";
import { cn } from "@/lib/utils";

/** Khung đầu trang: đang ở chặng nào, còn thiếu gì và nút "Tiếp tục". Qua hết thì chúc mừng. */
export function RoadmapHero({ roadmap }: { roadmap: Roadmap }) {
  const { t, locale } = useLocale();
  const current = findStage(roadmap, roadmap.current_stage_id);
  const passed = roadmap.stages.filter((stage) => stage.status === "passed").length;
  const total = roadmap.stages.length;
  const remaining = current && remainingToPass(current.stage);

  return (
    <section className="rounded-2xl bg-gradient-to-br from-[#352078] to-[#5b3aa8] p-5 text-white shadow-sm sm:p-6">
      <div className="flex flex-col gap-5 sm:flex-row sm:items-center sm:justify-between">
        <div className="min-w-0 space-y-2">
          {current && remaining ? (
            <>
              <p className="inline-flex items-center gap-1.5 text-sm font-medium text-indigo-100">
                <MapPin className="size-4" aria-hidden /> {t("practice.roadmap.youAreHere")}
              </p>
              <h2 className="text-xl font-bold text-balance sm:text-2xl">
                {t("practice.stageName", { number: current.number, title: localizedField(current.stage, "title", locale) })}
              </h2>
              <p className="max-w-2xl text-sm leading-6 text-indigo-100">
                {t(remaining.apply ? "practice.roadmap.remainingApply" : "practice.roadmap.remaining", remaining)}
              </p>
            </>
          ) : (
            <>
              <h2 className="flex items-center gap-2 text-xl font-bold text-balance sm:text-2xl">
                <Trophy className="size-6 shrink-0 text-amber-300" aria-hidden /> {t("practice.roadmap.doneTitle")}
              </h2>
              <p className="max-w-2xl text-sm leading-6 text-indigo-100">{t("practice.roadmap.doneDesc")}</p>
            </>
          )}
        </div>
        {current && (
          <Link
            href={`/student/practice/stages/${current.stage.stage_id}`}
            className={cn(
              buttonVariants({ size: "lg" }),
              "h-11 bg-white px-6 text-base font-semibold text-[#352078] hover:bg-indigo-50 focus-visible:ring-white/70",
            )}
          >
            {t("practice.continue")} <ArrowRight className="size-4" aria-hidden />
          </Link>
        )}
      </div>

      <div className="mt-5 space-y-2">
        <p className="text-xs font-medium text-indigo-100">{t("practice.roadmap.passedCount", { passed, total })}</p>
        <div className="flex gap-1" aria-hidden>
          {roadmap.stages.map((stage) => (
            <span
              key={stage.stage_id}
              className={cn(
                "h-1.5 flex-1 rounded-full",
                stage.status === "passed" ? "bg-emerald-400" : stage === current?.stage ? "bg-white" : "bg-white/25",
              )}
            />
          ))}
        </div>
      </div>
    </section>
  );
}

/** Bản đồ các chặng theo thứ tự học, nối nhau bằng một đường dọc. */
export function StageMap({ roadmap }: { roadmap: Roadmap }) {
  const { t } = useLocale();
  return (
    <section className="space-y-4">
      <h2 id="roadmap-map-title" className="text-lg font-bold">{t("practice.roadmap.map")}</h2>
      <ol aria-labelledby="roadmap-map-title">
        {roadmap.stages.map((stage, index) => (
          <StageNode
            key={stage.stage_id}
            stage={stage}
            number={index + 1}
            previous={roadmap.stages[index - 1]}
            current={stage.stage_id === roadmap.current_stage_id}
            last={index === roadmap.stages.length - 1}
          />
        ))}
      </ol>
    </section>
  );
}

function StageNode({
  stage,
  number,
  previous,
  current,
  last,
}: {
  stage: RoadmapStageSummary;
  number: number;
  previous: RoadmapStageSummary | undefined;
  current: boolean;
  last: boolean;
}) {
  const { t, locale } = useLocale();
  const name = t("practice.stageName", { number, title: localizedField(stage, "title", locale) });
  const summary = localizedField(stage, "summary", locale);
  const locked = stage.status === "locked";
  const Icon = current ? MapPin : locked ? LockKeyhole : stage.status === "passed" ? Check : LockKeyholeOpen;

  return (
    <li aria-current={current ? "step" : undefined} className={cn("relative flex gap-3 sm:gap-5", !last && "pb-5")}>
      {!last && (
        <span
          aria-hidden
          className={cn(
            "absolute top-10 bottom-0 left-[19px] w-0.5",
            stage.status === "passed" ? "bg-emerald-500" : "bg-slate-300 dark:bg-slate-700",
          )}
        />
      )}
      <span
        aria-hidden
        className={cn(
          "relative flex size-10 shrink-0 items-center justify-center rounded-full border-2",
          current
            ? "border-[#352078] bg-[#352078] text-white ring-4 ring-indigo-200 dark:border-indigo-400 dark:ring-indigo-500/30"
            : stage.status === "passed"
              ? "border-emerald-500 bg-emerald-500 text-white"
              : locked
                ? "border-slate-300 bg-card text-muted-foreground dark:border-slate-700"
                : "border-indigo-400 bg-card text-indigo-700 dark:text-indigo-300",
        )}
      >
        <Icon className="size-5" />
      </span>

      <div
        className={cn(
          "relative min-w-0 flex-1 rounded-2xl border p-4 sm:p-5",
          locked
            ? "border-dashed bg-card/60"
            : "bg-card shadow-sm transition-shadow hover:shadow-md has-focus-visible:ring-3 has-focus-visible:ring-indigo-500 motion-reduce:transition-none",
          current && "border-indigo-400 dark:border-indigo-400/70",
        )}
      >
        <div className="flex flex-wrap items-start justify-between gap-x-3 gap-y-2">
          <h3 className={cn("min-w-0 font-semibold break-words sm:text-lg", locked && "text-muted-foreground")}>
            {locked ? (
              name
            ) : (
              // Vùng bấm phủ cả khung; tên link chỉ là tên chặng.
              <Link
                href={`/student/practice/stages/${stage.stage_id}`}
                className="outline-none after:absolute after:inset-0 after:rounded-2xl hover:text-indigo-700 dark:hover:text-indigo-300"
              >
                {name}
              </Link>
            )}
          </h3>
          <div className="flex flex-wrap items-center gap-2">
            {current && (
              <span className="rounded-md bg-[#352078] px-2 py-0.5 text-xs font-semibold text-white">
                {t("practice.roadmap.youAreHere")}
              </span>
            )}
            <StageStatusBadge status={stage.status} />
          </div>
        </div>

        {summary && <p className="mt-1 text-sm text-muted-foreground">{summary}</p>}

        {locked ? (
          <p className="mt-3 text-sm font-medium text-muted-foreground">
            {previous
              ? t("practice.unlockHint", { number: number - 1, title: localizedField(previous, "title", locale) })
              : t("practice.unlockHintFallback")}
          </p>
        ) : (
          <div className="mt-3 max-w-md space-y-2">
            <RequiredProgress value={stage.required_solved} max={stage.required_total} />
            {stage.passed_via === "skipped" && (
              <p className="text-xs text-muted-foreground">{t("practice.skipped")}</p>
            )}
          </div>
        )}
      </div>
    </li>
  );
}
