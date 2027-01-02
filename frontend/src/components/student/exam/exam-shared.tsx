"use client";

import { Badge } from "@/components/ui/badge";
import { SubmissionStatusBadge } from "@/components/student/submission-status-badge";
import { useLocale, type TranslationKey } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import { formatDateTime } from "@/lib/helpers/datetime";
import type { AttemptEndReason, AttemptProblemResult, AttemptResult, ExamStatus } from "@/lib/types/exam";

const STATUS_KEYS: Record<ExamStatus, TranslationKey> = {
  upcoming: "exam.status.upcoming",
  open: "exam.status.open",
  closed: "exam.status.closed",
};

const STATUS_CLASS: Record<ExamStatus, string> = {
  upcoming: "bg-amber-50 text-amber-800 dark:bg-amber-500/15 dark:text-amber-200",
  open: "bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300",
  closed: "bg-slate-100 text-slate-600 dark:bg-slate-500/15 dark:text-slate-300",
};

const REASON_KEYS: Record<AttemptEndReason, TranslationKey> = {
  manual: "exam.reason.manual",
  timeout: "exam.reason.timeout",
  fullscreen_exit: "exam.reason.fullscreen_exit",
  tab_hidden: "exam.reason.tab_hidden",
  window_blur: "exam.reason.window_blur",
  page_leave: "exam.reason.page_leave",
  server_expired: "exam.reason.server_expired",
};

/** Lý do vi phạm giám sát (không phải tự nộp hay hết giờ). */
const VIOLATIONS = new Set<AttemptEndReason>(["fullscreen_exit", "tab_hidden", "window_blur", "page_leave"]);

export function formatScore(value: number | null | undefined): string {
  return value === null || value === undefined ? "—" : value.toFixed(1);
}

export function ExamStatusBadge({ status }: { status: ExamStatus }) {
  const { t } = useLocale();
  return <Badge className={STATUS_CLASS[status]}>{t(STATUS_KEYS[status])}</Badge>;
}

export function EndReasonLabel({ reason }: { reason: AttemptEndReason | null }) {
  const { t } = useLocale();
  if (!reason) return <span className="text-muted-foreground">{t("exam.reason.inProgress")}</span>;
  return (
    <span className={cn(VIOLATIONS.has(reason) && "font-semibold text-red-700 dark:text-red-300")}>
      {t(REASON_KEYS[reason])}
    </span>
  );
}

type RenderActions = (submission: { submission_id: number; status: string }) => React.ReactNode;

function CodeBlock({ language, code }: { language: string | null; code: string }) {
  return (
    <pre className="max-h-80 overflow-auto rounded bg-slate-950 p-3 font-mono text-xs text-slate-100">
      {language ? `// ${language}\n` : ""}
      {code}
    </pre>
  );
}

/** Các lần nộp của một bài khi nộp nhiều lần; code và thao tác của lần tính điểm đã có ở trên. */
function SubmissionHistory({
  problem,
  showCode,
  renderActions,
}: {
  problem: AttemptProblemResult;
  showCode: boolean;
  renderActions?: RenderActions;
}) {
  const { t } = useLocale();
  if (problem.submissions.length < 2) return null;
  // Lần nộp lỗi hệ thống chấm cần giáo viên chấm lại: mở sẵn để không bị bỏ sót
  const needsRegrade = Boolean(renderActions) && problem.submissions.some((item) => item.status === "internal_error");
  return (
    <details className="text-sm" open={needsRegrade || undefined}>
      <summary className="cursor-pointer text-indigo-700 dark:text-indigo-300">
        {t("exam.submissions", { n: problem.submissions.length })}
      </summary>
      <ol className="mt-2 space-y-2">
        {problem.submissions.map((item, index) => {
          const counted = item.submission_id === problem.submission_id;
          return (
            <li key={item.submission_id} className="space-y-2 rounded border p-2">
              <div className="flex flex-wrap items-center gap-2">
                <strong>{t("exam.submissionNo", { n: index + 1 })}</strong>
                <span className="text-muted-foreground">{formatDateTime(item.submitted_datetime)}</span>
                <SubmissionStatusBadge status={item.status} />
                <span className="text-muted-foreground">
                  {t("exam.passed", { passed: item.passed_count, total: problem.total_testcases })}
                </span>
                <strong>{formatScore(item.score)}</strong>
                {counted && <Badge className="bg-indigo-100 text-indigo-800 dark:bg-indigo-500/20 dark:text-indigo-200">{t("exam.counted")}</Badge>}
              </div>
              {!counted && renderActions && (
                <div className="flex flex-wrap justify-end gap-2">
                  {renderActions({ submission_id: item.submission_id, status: item.status })}
                </div>
              )}
              {!counted && showCode && item.submitted_code && (
                <CodeBlock language={item.language} code={item.submitted_code} />
              )}
            </li>
          );
        })}
      </ol>
    </details>
  );
}

/** Kết quả từng bài của một lượt; `showCode` cho giáo viên xem code đã nộp. */
export function AttemptResultPanel({
  result,
  showCode = false,
  renderActions,
}: {
  result: AttemptResult;
  showCode?: boolean;
  /** Thao tác của giáo viên trên một lần nộp (chấm lại, sửa điểm). */
  renderActions?: RenderActions;
}) {
  const { t } = useLocale();
  return (
    <div className="space-y-3">
      <p className="text-sm">
        {t("exam.attemptScore", { n: result.attempt.attempt_no })}:{" "}
        <strong className="text-base">{formatScore(result.attempt.score)}</strong>
        {result.attempt.grading && <span className="ml-2 text-muted-foreground">({t("exam.grading")})</span>}
      </p>
      <div className="space-y-2">
        {result.problems.map((problem, index) => (
          <div key={problem.problem_id} className="space-y-2 rounded-lg border p-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <strong className="text-sm">
                {t("exam.student.problemN", { n: index + 1 })}: {problem.title}
              </strong>
              <div className="flex items-center gap-2 text-sm">
                {problem.submitted && problem.status ? (
                  <SubmissionStatusBadge status={problem.status} />
                ) : (
                  <span className="text-muted-foreground">{t("exam.notSubmitted")}</span>
                )}
                {problem.submitted && (
                  <span className="text-muted-foreground">
                    {t("exam.passed", { passed: problem.passed_count, total: problem.total_testcases })}
                  </span>
                )}
                <strong>{formatScore(problem.score)}</strong>
              </div>
            </div>
            {renderActions && problem.submission_id !== null && problem.status !== null && (
              <div className="flex flex-wrap justify-end gap-2">
                {renderActions({ submission_id: problem.submission_id, status: problem.status })}
              </div>
            )}
            {problem.compile_output && (
              <pre className="max-h-40 overflow-auto whitespace-pre-wrap rounded bg-red-50 p-2 text-xs text-red-800 dark:bg-red-500/10 dark:text-red-200">
                {problem.compile_output}
              </pre>
            )}
            {showCode && problem.submitted_code && (
              <CodeBlock language={problem.language} code={problem.submitted_code} />
            )}
            <SubmissionHistory problem={problem} showCode={showCode} renderActions={renderActions} />
          </div>
        ))}
      </div>
    </div>
  );
}
