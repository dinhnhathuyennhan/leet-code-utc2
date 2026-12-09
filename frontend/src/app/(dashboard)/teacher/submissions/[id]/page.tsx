"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import {
  ArrowLeft,
  CheckCircle2,
  CircleSlash,
  Clock,
  Code2,
  RefreshCw,
  Save,
  XCircle,
} from "lucide-react";

import { useBreadcrumbLabels } from "@/components/shared/breadcrumb-context";
import { ErrorState } from "@/components/shared/page-state";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { getSubmissionDetail, regradeSubmission, updateSubmission } from "@/lib/api/endpoints/dashboard";
import type { SubmissionDetail } from "@/lib/types/dashboard";
import { safeReturnTo } from "@/lib/helpers/safe-return-to";
import { testcaseVerdict } from "@/lib/helpers/submission-status";
import { formatDateTime } from "@/lib/helpers/datetime";
import { translate, useLocale } from "@/lib/i18n";

export default function SubmissionDetailPage() {
  const { t } = useLocale();
  const { id } = useParams<{ id: string }>();
  const searchParams = useSearchParams();
  const router = useRouter();

  const [data, setData] = useState<SubmissionDetail | null>(null);
  const [error, setError] = useState<unknown>(null);
  // Lỗi khi chấm điểm hiển thị ngay trong form, không được thay thế cả trang
  // vì như vậy giáo viên mất hết nhận xét vừa gõ.
  const [saveError, setSaveError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState("");
  const [manualScore, setManualScore] = useState("");
  const [saved, setSaved] = useState(false);
  const [regrading, setRegrading] = useState(false);

  /** Chỉ nhận đường dẫn nội bộ, tránh bị lợi dụng để điều hướng ra ngoài hệ thống. */
  const returnTo = safeReturnTo(searchParams.get("returnTo"));

  useBreadcrumbLabels(data?.course_code, data?.session_label, data ? t("teacher.teacherSubmissions.docTitle", { p0: data.problem_code ?? t("nav.assignments"), id }) : t("teacher.teacherSubmissions.submissionId", { id }));

  useEffect(() => {
    getSubmissionDetail(id)
      .then((submission) => {
        setData(submission);
        setFeedback(submission.feedback ?? "");
        setManualScore(submission.manual_score == null
          ? (submission.total_testcases ? ((submission.passed_count / submission.total_testcases) * 10).toFixed(1) : "0.0")
          : String(submission.manual_score));
      })
      .catch(setError);
  }, [id]);

  useEffect(() => {
    if (data?.status !== "pending" && data?.status !== "processing") return;
    let consecutiveErrors = 0;
    const timer = window.setInterval(() => {
      void getSubmissionDetail(id)
        .then((submission) => {
          consecutiveErrors = 0;
          setSaveError(null);
          setData(submission);
        })
        .catch((error) => {
          consecutiveErrors += 1;
          setSaveError(
            error instanceof Error
              ? error.message
              : translate("teacher.teacherSubmissions.statusFailed"),
          );
          if (consecutiveErrors >= 3) window.clearInterval(timer);
        });
    }, 1_500);
    return () => window.clearInterval(timer);
  }, [data?.status, id]);

  if (error) return <ErrorState error={error} />;
  if (!data) return <div className="rounded-xl border bg-card p-6 text-sm text-muted-foreground">{t("teacher.teacherSubmissions.loading")}</div>;

  async function saveSubmission() {
    const parsedScore = Number(manualScore);
    if (!Number.isFinite(parsedScore) || parsedScore < 0 || parsedScore > 10) {
      setSaveError(t("teacher.courseGradesTable.scoreRange"));
      return;
    }
    setSaveError(null);
    try {
      const submission = await updateSubmission(id, {
        feedback,
        manual_score: parsedScore,
      });
      setData(submission);
      setSaved(true);
      window.dispatchEvent(new CustomEvent("submission:updated", { detail: submission }));
      if (returnTo) router.push(returnTo);
    } catch (requestError) {
      setSaveError(requestError instanceof Error ? requestError.message : t("teacher.teacherSubmissions.saveScoreFailed"));
    }
  }

  async function regrade() {
    setRegrading(true);
    setSaveError(null);
    try {
      await regradeSubmission(id);
      setData((current) => current ? { ...current, status: "pending" } : current);
    } catch (requestError) {
      setSaveError(requestError instanceof Error ? requestError.message : t("teacher.teacherSubmissions.regradeFailed"));
    } finally { setRegrading(false); }
  }

  const statusLabel = data.status === "compile_error" ? t("status.compileError") : data.status === "accepted" ? t("teacher.pendingSubmissionsTable.accepted") : data.status === "pending" ? t("history.filter.pending") : data.status === "internal_error" ? t("teacher.teacherSubmissions.judgeError") : t("status.wrongAnswer");

  return (
    <div className="space-y-6">
      {/* ─── Top Header ────────────────────────────────────────────────────── */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <Button asChild variant="outline" size="sm" className="gap-1.5 border-slate-300">
            <Link href={returnTo ?? "/teacher/submissions"}>
              <ArrowLeft className="size-4" /> {t("action.back")}
            </Link>
          </Button>
          <div>
            <h1 className="text-xl font-bold tracking-tight text-slate-900 dark:text-slate-100 sm:text-2xl">
              {t("teacher.teacherSubmissions.heading")}{id}
            </h1>
            <p className="text-xs text-muted-foreground">
              {t("teacher.teacherSubmissions.problem")} {data.problem_code ?? data.problem_title} - {data.problem_title} {t("teacher.teacherSubmissions.courseSep")} {data.course_code}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-3">
          {data.status === "internal_error" && <Button variant="outline" onClick={() => void regrade()} disabled={regrading}><RefreshCw className={`size-4 ${regrading ? "animate-spin" : ""}`} /> {t("teacher.teacherSubmissions.regrade")}</Button>}
          <Button
            onClick={() => void saveSubmission()}
            className="h-10 bg-[#2f226b] gap-2 font-semibold text-white shadow-sm hover:bg-[#251b56]"
          >
            <Save className="size-4" /> {saved ? t("teacher.teacherSubmissions.resultSaved") : t("teacher.teacherSubmissions.saveAndSend")}
          </Button>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_24rem]">
        {/* ─── Left column: Code viewer & Test cases ───────────────────────── */}
        <div className="space-y-6">
          {/* Sinh viên info card */}
          <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border bg-card p-4 shadow-xs">
            <div className="flex items-center gap-3">
              <span className="flex size-10 items-center justify-center rounded-full bg-indigo-100 font-bold text-indigo-900 dark:bg-indigo-500/20 dark:text-indigo-200">
                {data.student_name.trim().charAt(0).toUpperCase() || "?"}
              </span>
              <div>
                <p className="font-semibold text-slate-900 dark:text-slate-100">{data.student_name}</p>
                <p className="text-xs text-muted-foreground">MSSV: {data.student_code} {t("teacher.teacherSubmissions.courseSep")} {data.class_id ?? t("teacher.teacherSubmissions.noCourse")}</p>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-3 text-xs">
              <span className="flex items-center gap-1 rounded-md bg-amber-50 px-2.5 py-1 font-medium text-amber-800 dark:bg-amber-500/20 dark:text-amber-300">
                <Clock className="size-3.5" /> {t("result.submittedAt")} {formatDateTime(data.submitted_datetime)}
              </span>
              <span className="rounded-md bg-red-100 px-2.5 py-1 font-semibold text-red-700 dark:bg-red-500/20 dark:text-red-300">
                {statusLabel}: {data.passed_count}/{data.total_testcases} Test Passed
              </span>
            </div>
          </div>

          {/* Source code viewer */}
          <div className="overflow-hidden rounded-xl border bg-slate-950 text-slate-100 shadow-md">
            <div className="flex items-center justify-between border-b border-slate-800 bg-slate-900/80 px-4 py-2.5">
              <div className="flex items-center gap-2">
                <Code2 className="size-4 text-sky-400" />
                <span className="font-mono text-xs text-slate-300">{t("teacher.teacherSubmissions.submissionCode")}{data.language})</span>
              </div>
              <span className="text-xs text-slate-400">{formatDateTime(data.submitted_datetime)}</span>
            </div>
            <pre className="max-h-[720px] min-h-[420px] overflow-auto whitespace-pre-wrap p-5 font-mono text-sm leading-6 text-slate-200">
              <code>{data.submitted_code}</code>
            </pre>
          </div>

          {/* Test cases execution status */}
          <div className="rounded-xl border bg-card p-5 shadow-xs">
            <h3 className="mb-3 text-sm font-bold text-slate-900 dark:text-slate-100">
              {t("teacher.teacherSubmissions.testDetails")}{data.passed_count}/{data.total_testcases} {t("teacher.teacherSubmissions.passedSuffix")}
            </h3>
            {data.testcases.every((testcase) => !testcase.status) ? (
              <p className="text-xs text-muted-foreground">
                {t("teacher.teacherSubmissions.legacyResult")}
              </p>
            ) : (
              <div className="grid gap-2 sm:grid-cols-2">
                {data.testcases.map((testcase, index) => {
                  const verdict = testcaseVerdict(testcase.status);
                  return <div key={testcase.id} className={`flex items-center justify-between rounded-lg border px-3 py-2 text-xs ${verdict.tone === "pass" ? "bg-muted/30" : verdict.tone === "fail" ? "border-red-200 bg-red-50/50 dark:bg-red-500/10" : "bg-muted/50 text-muted-foreground"}`}>
                    <span className="font-medium">Test #{index + 1}{testcase.is_sample && <span className="ml-1.5 text-[10px] text-muted-foreground">{t("teacher.teacherSubmissions.sampleTag")}</span>}</span>
                    <span className={`flex items-center gap-1 font-semibold ${verdict.tone === "pass" ? "text-emerald-600 dark:text-emerald-400" : verdict.tone === "fail" ? "text-red-600 dark:text-red-400" : ""}`}>
                      {verdict.tone === "pass" ? <CheckCircle2 className="size-3.5" /> : verdict.tone === "fail" ? <XCircle className="size-3.5" /> : <CircleSlash className="size-3.5" />} {verdict.label}
                    </span>
                  </div>;
                })}
              </div>
            )}
          </div>
        </div>

        {/* ─── Right column: Grading panel ─────────────────────────────────── */}
        <div className="space-y-6">
          <div className="space-y-4 rounded-xl border bg-card p-5 shadow-xs">
            <h3 className="text-base font-bold text-slate-900 dark:text-slate-100">
              {t("teacher.teacherSubmissions.reviewHeading")}
            </h3>

            {saveError && (
              <p role="alert" className="rounded-md border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-700 dark:border-red-500/40 dark:bg-red-500/10 dark:text-red-300">
                {saveError}
              </p>
            )}

            <div>
              <p className="text-xs font-semibold text-slate-700 dark:text-slate-300">{t("student.classDetail.col.status")}</p>
              {/* Trạng thái do máy chấm quyết định, giáo viên không sửa được nên chỉ hiển thị */}
              <p className="mt-1 text-sm font-semibold text-slate-900 dark:text-slate-100">{statusLabel}</p>
            </div>

            <div>
              <label className="text-xs font-semibold text-slate-700 dark:text-slate-300">
                {t("teacher.teacherSubmissions.scoreLabel")}
              </label>
              <Input
                type="number"
                step="0.5"
                max="10"
                min="0"
                value={manualScore}
                onChange={(event) => setManualScore(event.target.value)}
                className="mt-1 h-11 text-lg font-bold"
              />
            </div>

            <div>
              <label className="text-xs font-semibold text-slate-700 dark:text-slate-300">
                {t("teacher.teacherSubmissions.reasonHeading")}
              </label>
              <div className="mt-1 rounded-lg border bg-amber-50/70 p-3 text-xs text-amber-900 dark:bg-amber-500/10 dark:text-amber-200">
                <p className="font-semibold">{t("teacher.teacherSubmissions.lateReason")}</p>
                <p className="mt-0.5">{data.feedback || t("teacher.teacherSubmissions.noReason")}</p>
              </div>
            </div>

            <div>
              <label className="text-xs font-semibold text-slate-700 dark:text-slate-300">
                {t("result.feedbackTitle")}
              </label>
              <Textarea
                rows={4}
                value={feedback}
                  onChange={(e) => setFeedback(e.target.value)}
                className="mt-1 text-sm"
                placeholder={t("teacher.teacherSubmissions.commentPlaceholder")}
              />
            </div>

            <Button
              onClick={() => void saveSubmission()}
              className="w-full h-11 bg-[#2f226b] font-semibold text-white shadow-sm hover:bg-[#251b56]"
            >
              <Save className="size-4 mr-2" /> {saved ? t("teacher.teacherSubmissions.commentSaved") : t("teacher.teacherSubmissions.saveComment")}
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}
