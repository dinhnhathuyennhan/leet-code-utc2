"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { ArrowLeft, Clock3, FileCode2, FlaskConical, Lightbulb, MemoryStick, Pencil, Terminal } from "lucide-react";
import Link from "next/link";

import { ErrorState, ForbiddenState } from "@/components/shared/page-state";
import { ApiError } from "@/lib/api/error";
import { ProblemSubmissionsPanel } from "@/components/teacher/problem-submissions-panel";
import { TestcaseManager } from "@/components/teacher/testcase-manager";
import { useBreadcrumbLabels } from "@/components/shared/breadcrumb-context";
import { Button } from "@/components/ui/button";
import { AdminProblemPreview } from "@/components/admin/admin-problem-preview";
import type { AdminProblem } from "@/lib/types/admin";
import { Skeleton } from "@/components/ui/skeleton";
import { StarterCodePreview } from "@/components/shared/problem-signature-editor";
import { ProblemLanguageBadges, ProblemTagBadges } from "@/components/shared/problem-tags";
import { formatSignature } from "@/lib/helpers/signature";
import { getProblemDetail, getSessionDetail } from "@/lib/api/endpoints/courses";
import type { ProblemDetailData } from "@/lib/types/course";
import { translate, useLocale } from "@/lib/i18n";

export default function TeacherProblemDetailPage() {
  const { t } = useLocale();
  const { id: courseId, sessionId, problemId } = useParams<{ id: string; sessionId: string; problemId: string }>();
  const [data, setData] = useState<ProblemDetailData | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [sessionTitle, setSessionTitle] = useState<string | null>(null);

  // Breadcrumb: Lớp học phần / <lớp> / <buổi học> / <tên bài>
  useBreadcrumbLabels(courseId, sessionTitle ?? t("teacher.tabs.sessions"), data?.title ?? t("teacher.sessionsProblems.title"));

  useEffect(() => {
    getSessionDetail(courseId, sessionId)
      .then((session) => setSessionTitle(session.title))
      .catch(() => setSessionTitle(null));
  }, [courseId, sessionId]);

  useEffect(() => {
    getProblemDetail(courseId, sessionId, problemId)
      .then(setData)
      .catch(setError);
  }, [courseId, sessionId, problemId]);

  if (error) return error instanceof ApiError && error.status === 403 ? <ForbiddenState /> : <ErrorState error={error} />;
  if (!data) return <ProblemDetailSkeleton />;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <Link href={`/teacher/courses/${courseId}/sessions/${sessionId}`} className="mb-2 inline-flex items-center gap-1 text-sm font-medium text-indigo-700 hover:underline"><ArrowLeft className="size-4" /> {t("teacher.sessionsProblems.backToSession")}</Link>
          <h1 className="text-2xl font-bold text-foreground">{data.code ?? t("nav.assignments")}: {data.title}</h1>
          <p className="text-sm text-muted-foreground">{t("teacher.sessionsProblems.signature")} <code>{data.signature ? formatSignature(data.signature) : t("teacher.teacherBankProblemDetail.legacy")}</code></p>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <ProblemLanguageBadges languages={data.supported_languages} />
            <ProblemTagBadges tags={data.tags} />
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button asChild variant="outline"><Link href={`/teacher/courses/${courseId}/sessions/${sessionId}?mode=edit`}><Pencil className="size-4" /> {t("teacher.teacherBankProblemDetail.edit")}</Link></Button>
          <Button asChild className="bg-[#2f226b] text-white hover:bg-[#251b56]"><Link href="#submissions"><Terminal className="size-4" /> {t("teacher.sessionsProblems.viewSubmissions")}</Link></Button>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-4">
        <Stat icon={<Clock3 />} label={t("student.assignment.stat.runtime")} value={`${data.time_limit_seconds}s`} />
        <Stat icon={<MemoryStick />} label={t("student.assignment.stat.level")} value={levelLabel(data.level)} />
        <Stat icon={<FlaskConical />} label="Test cases" value={String(data.total_number_testcase)} />
        <Stat icon={<FileCode2 />} label={t("teacher.sessionsProblems.complexity")} value={data.complexity ?? t("teacher.sessionsProblems.notSet")} />
      </div>

      <section className="grid gap-5 lg:grid-cols-[minmax(0,1.35fr)_minmax(280px,0.65fr)]">
        <div className="space-y-5 rounded-2xl border bg-card p-6 shadow-sm">
          <Section title={t("student.assignment.section.statement")}><p className="whitespace-pre-wrap text-sm leading-7 text-muted-foreground">{data.description}</p></Section>
          <Section title={t("student.assignment.section.constraints")}><pre className="whitespace-pre-wrap rounded-xl bg-muted p-4 text-sm leading-6 text-foreground">{data.constraints}</pre></Section>
          {data.hint && <Section title={t("student.assignment.section.hint")}><p className="flex gap-2 text-sm leading-6 text-muted-foreground"><Lightbulb className="mt-1 size-4 shrink-0 text-amber-500" />{data.hint}</p></Section>}
          <Section title={t("teacher.sessionsProblems.starterCode")}>
            {data.supported_languages.length ? (
              <StarterCodePreview supportedLanguages={data.supported_languages} starterCodes={data.starter_codes} />
            ) : (
              <p className="text-sm text-muted-foreground">{t("teacher.teacherBankProblemDetail.noStarter")}</p>
            )}
          </Section>
        </div>

        <section className="h-fit space-y-3 rounded-2xl border bg-card p-6 shadow-sm"><h2 className="font-bold text-foreground">{t("teacher.sessionsProblems.sampleTests")}</h2>{data.testcases.filter((testcase) => testcase.is_sample).map((testcase, index) => <div key={testcase.id} className="rounded-xl bg-muted p-4 text-sm"><p className="mb-2 font-semibold text-foreground">Test #{index + 1}</p><div className="grid gap-2"><div><p className="text-xs text-muted-foreground">Input</p><pre className="whitespace-pre-wrap rounded bg-background p-2">{formatTestcaseValue(testcase.input)}</pre></div><div><p className="text-xs text-muted-foreground">{t("teacher.teacherBankProblemDetail.expectedOutput")}</p><pre className="whitespace-pre-wrap rounded bg-background p-2">{formatTestcaseValue(testcase.expected_output)}</pre></div></div></div>)}</section>
      </section>
      <ProblemSubmissionsPanel courseId={courseId} lessonId={sessionId} problemId={problemId} />
      <TestcaseManager courseId={courseId} lessonId={sessionId} problemId={problemId} hasSubmissions={(data.submitted_count ?? 0) > 0} />
      <AdminProblemPreview problem={toPreviewProblem(data)} />
    </div>
  );
}

function toPreviewProblem(data: ProblemDetailData): AdminProblem {
  return {
    ...data,
    testcases: data.testcases.map((testcase) => ({
      ...testcase,
      input_type: "json_args",
      expected_output_type: "json",
    })),
  };
}

function formatTestcaseValue(value: unknown): string {
  if (typeof value === "string") return value;
  return JSON.stringify(value, null, 2) ?? "null";
}

function Stat({ icon, label, value }: { icon: React.ReactNode; label: string; value: string }) {
  return <div className="rounded-xl border bg-card p-4 shadow-sm"><div className="mb-2 flex items-center gap-2 text-indigo-700">{icon}<span className="text-xs font-medium text-muted-foreground">{label}</span></div><p className="font-bold text-foreground">{value}</p></div>;
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return <section className="space-y-2"><h2 className="font-bold text-[#2f226b]">{title}</h2>{children}</section>;
}

function levelLabel(level: string) {
  return level === "easy" ? translate("level.easy") : level === "hard" ? translate("level.hard") : translate("level.medium");
}

function ProblemDetailSkeleton() {
  return <div className="space-y-6"><Skeleton className="h-16 w-full rounded-2xl" /><div className="grid gap-4 sm:grid-cols-4"><Skeleton className="h-24 rounded-xl" /><Skeleton className="h-24 rounded-xl" /><Skeleton className="h-24 rounded-xl" /><Skeleton className="h-24 rounded-xl" /></div><Skeleton className="h-[560px] w-full rounded-2xl" /></div>;
}
