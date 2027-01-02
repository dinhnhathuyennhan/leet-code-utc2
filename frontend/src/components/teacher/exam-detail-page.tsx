"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, CheckCircle2, ChevronRight, CircleDashed, Library, Loader2, Lock, Pencil, Plus, RefreshCw, Search, Timer, Trash2, Trophy, UserPlus, Users, X } from "lucide-react";
import { toast } from "sonner";

import { AdminProblemEditor } from "@/components/admin/admin-problem-editor";
import { AttemptResultPanel, EndReasonLabel, ExamStatusBadge, formatScore } from "@/components/student/exam/exam-shared";
import { useBreadcrumbLabel } from "@/components/shared/breadcrumb-context";
import { ErrorState, NotFoundState } from "@/components/shared/page-state";
import { StarterCodePreview } from "@/components/shared/problem-signature-editor";
import { ProblemLanguageBadges, ProblemTagBadges } from "@/components/shared/problem-tags";
import { Button, buttonVariants } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import type { ProblemCreateRequest } from "@/lib/api/endpoints/courses";
import { regradeSubmission } from "@/lib/api/endpoints/dashboard";
import {
  addExamProblems,
  createExamProblem,
  deleteExam,
  deleteExamProblem,
  grantExamAttempts,
} from "@/lib/api/endpoints/exams";
import { ApiError } from "@/lib/api/error";
import { getErrorMessage } from "@/lib/helpers/error-message";
import { formatDateTime, toDateTimeInput } from "@/lib/helpers/datetime";
import { formatSignature } from "@/lib/helpers/signature";
import { examKeys, useExam, useExamAttempts, useExamProblem, useTeacherAttemptDetail } from "@/lib/hooks/use-exams";
import { useLocale, type TranslationKey } from "@/lib/i18n";
import type { Exam, ExamAttempts, ExamStudentRow } from "@/lib/types/exam";
import { ExamFormDialog } from "./exam-form-dialog";
import { ProblemBankPicker, type PickedProblem } from "./problem-bank-picker";

const LEVEL_KEYS: Record<string, TranslationKey> = { easy: "level.easy", medium: "level.medium", hard: "level.hard" };

/**
 * Trang chi tiết bài kiểm tra cho giáo viên chủ lớp. `readOnly` (Admin): chỉ xem thống kê,
 * lượt làm, code và đề; ẩn mọi thao tác sửa. `backHref` là trang lớp học theo vai trò.
 */
export function TeacherExamDetailPage({
  courseId,
  examId,
  readOnly = false,
  backHref,
}: {
  courseId: string;
  examId: number;
  readOnly?: boolean;
  backHref?: string;
}) {
  const { t } = useLocale();
  const router = useRouter();
  const queryClient = useQueryClient();
  const examQuery = useExam(courseId, examId);
  const attemptsQuery = useExamAttempts(courseId, examId, examQuery.data);
  const [editing, setEditing] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [picked, setPicked] = useState<PickedProblem[]>([]);
  const [busy, setBusy] = useState(false);
  const [creatingProblem, setCreatingProblem] = useState(false);
  const [viewAttemptId, setViewAttemptId] = useState<number | null>(null);
  const [viewProblemId, setViewProblemId] = useState<number | null>(null);
  const [allowanceForId, setAllowanceForId] = useState<string | null>(null);
  // Lấy dòng mới nhất: danh sách tự cập nhật trong lúc hộp thoại đang mở
  const allowanceFor = attemptsQuery.data?.students.find((row) => row.student_id === allowanceForId);

  useBreadcrumbLabel(examQuery.data?.title ?? "exam.tab");
  const courseHref = backHref ?? `/teacher/courses/${encodeURIComponent(courseId)}?tab=exams`;

  const setExam = (exam: Exam) => {
    queryClient.setQueryData(examKeys.detail(courseId, examId), exam);
    void queryClient.invalidateQueries({ queryKey: examKeys.list(courseId) });
  };
  const refetchExam = () => queryClient.invalidateQueries({ queryKey: examKeys.detail(courseId, examId) });

  if (examQuery.isPending) return <Skeleton className="h-96 w-full rounded-2xl" />;
  if (examQuery.error || !examQuery.data) {
    if (examQuery.error instanceof ApiError && examQuery.error.status === 404) {
      return <NotFoundState description={t("exam.teacher.notFound")} />;
    }
    return <ErrorState error={examQuery.error} onRetry={() => void examQuery.refetch()} />;
  }

  const exam = examQuery.data;
  const locked = exam.attempt_count > 0;

  async function run(action: () => Promise<unknown>, success: TranslationKey) {
    setBusy(true);
    try {
      await action();
      toast.success(t(success));
      return true;
    } catch (error) {
      toast.error(getErrorMessage(error));
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function addPicked() {
    const ok = await run(async () => setExam(await addExamProblems(courseId, examId, picked.map((p) => p.id))), "exam.teacher.added");
    if (ok) {
      setPicked([]);
      setPickerOpen(false);
    }
  }

  return (
    <div className="space-y-5">
      <Link href={courseHref} className="inline-flex items-center gap-1 text-sm text-indigo-700 hover:underline">
        <ArrowLeft className="size-4" /> {t("exam.teacher.back")}
      </Link>

      {/* ─── Thông tin bài kiểm tra ─────────────────────────────────────── */}
      <section className="space-y-3 rounded-2xl border bg-card p-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-2xl font-bold">{exam.title}</h1>
              <ExamStatusBadge status={exam.status} />
            </div>
            {exam.description && <p className="mt-2 whitespace-pre-wrap text-sm text-muted-foreground">{exam.description}</p>}
          </div>
          {!readOnly && <div className="flex gap-2">
            <Button variant="outline" onClick={() => setEditing(true)}><Pencil className="size-4" /> {t("exam.teacher.edit")}</Button>
            <Button variant="outline" disabled={locked} title={locked ? t("exam.teacher.locked") : undefined} onClick={() => setConfirmDelete(true)} className="text-red-700">
              <Trash2 className="size-4" /> {t("exam.teacher.delete")}
            </Button>
          </div>}
        </div>
        <dl className="grid gap-2 text-sm sm:grid-cols-4">
          <Meta label={t("exam.field.openAt")} value={formatDateTime(exam.open_at)} />
          <Meta label={t("exam.field.closeAt")} value={formatDateTime(exam.close_at)} />
          <Meta label={t("exam.field.duration")} value={t("exam.minutes", { n: exam.duration_minutes })} />
          <Meta label={t("exam.field.maxAttempts")} value={String(exam.max_attempts)} />
        </dl>
      </section>

      {/* ─── Bài làm của sinh viên ─────────────────────────────────────── */}
      <section className="space-y-4 rounded-2xl border bg-card p-6">
        <h2 className="text-lg font-bold">{t("exam.teacher.attempts")}</h2>
        {attemptsQuery.isPending ? (
          <Skeleton className="h-32 w-full rounded-xl" />
        ) : attemptsQuery.error ? (
          <ErrorState error={attemptsQuery.error} onRetry={() => void attemptsQuery.refetch()} />
        ) : !attemptsQuery.data?.students.length ? (
          <p className="text-sm text-muted-foreground">{t("exam.teacher.noStudents")}</p>
        ) : (
          <StudentAttemptsTable
            data={attemptsQuery.data}
            onViewAttempt={setViewAttemptId}
            onAllowance={readOnly ? undefined : (row) => setAllowanceForId(row.student_id)}
          />
        )}
      </section>

      {/* ─── Đề ─────────────────────────────────────────────────────────── */}
      <section className="space-y-3 rounded-2xl border bg-card p-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-lg font-bold">{t("exam.teacher.problems")} ({exam.problem_count})</h2>
          {!readOnly && <div className="flex gap-2">
            <Button variant="outline" disabled={locked} onClick={() => setPickerOpen(true)}><Library className="size-4" /> {t("exam.teacher.addFromBank")}</Button>
            <Button disabled={locked} onClick={() => setCreatingProblem(true)} className="bg-[#2f226b] text-white"><Plus className="size-4" /> {t("exam.teacher.createProblem")}</Button>
          </div>}
        </div>
        {locked && !readOnly && (
          <p className="flex items-center gap-2 rounded-lg bg-amber-50 p-3 text-sm text-amber-800 dark:bg-amber-500/10 dark:text-amber-200">
            <Lock className="size-4" /> {t("exam.teacher.locked")}
          </p>
        )}
        {exam.problems.length > 0 && <p className="text-sm text-muted-foreground">{t("exam.teacher.problemHint")}</p>}
        {exam.problems.length ? (
          <ul className="divide-y rounded-lg border">
            {exam.problems.map((problem, index) => (
              <li key={problem.id} className="flex flex-wrap items-center justify-between gap-2 px-4 py-3">
                <button
                  type="button"
                  onClick={() => setViewProblemId(problem.id)}
                  className="group min-w-0 flex-1 text-left"
                  title={t("exam.teacher.viewProblem")}
                >
                  <p className="font-semibold text-indigo-700 group-hover:underline">
                    {t("exam.student.problemN", { n: index + 1 })}: {problem.code ? `${problem.code} · ` : ""}{problem.title}
                  </p>
                  <p className="text-xs text-muted-foreground">
                    {LEVEL_KEYS[problem.level] ? t(LEVEL_KEYS[problem.level]) : problem.level} · {problem.total_number_testcase} testcase
                  </p>
                  <ProblemTagBadges tags={problem.tags} className="mt-1" />
                </button>
                <Button variant="outline" size="sm" onClick={() => setViewProblemId(problem.id)}>
                  {t("exam.teacher.viewProblem")} <ChevronRight className="size-4" />
                </Button>
                {!locked && !readOnly && (
                  <Button
                    variant="ghost"
                    size="sm"
                    disabled={busy}
                    aria-label={t("exam.teacher.removeProblem")}
                    onClick={() => void run(async () => { await deleteExamProblem(courseId, examId, problem.id); await refetchExam(); }, "exam.teacher.removed")}
                  >
                    <Trash2 className="size-4 text-red-600" />
                  </Button>
                )}
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-muted-foreground">{t("exam.teacher.noProblems")}</p>
        )}
      </section>

      <ExamFormDialog key={`${editing}-${exam.exam_id}`} courseId={courseId} exam={exam} open={editing} onOpenChange={setEditing} onSaved={setExam} />

      <Dialog open={confirmDelete} onOpenChange={setConfirmDelete}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t("exam.teacher.delete")}</DialogTitle>
            <DialogDescription>{t("exam.teacher.deleteConfirm", { title: exam.title })}</DialogDescription>
          </DialogHeader>
          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={() => setConfirmDelete(false)}>{t("action.cancel")}</Button>
            <Button
              disabled={busy}
              className="bg-red-600 text-white hover:bg-red-700"
              onClick={() => void run(() => deleteExam(courseId, examId), "exam.teacher.deleted").then((ok) => {
                if (!ok) return;
                void queryClient.invalidateQueries({ queryKey: examKeys.list(courseId) });
                router.push(courseHref);
              })}
            >
              {t("exam.teacher.delete")}
            </Button>
          </div>
        </DialogContent>
      </Dialog>

      {pickerOpen && (
        <Modal title={t("exam.teacher.addFromBank")} onClose={() => setPickerOpen(false)} disabled={busy}>
          <ProblemBankPicker
            courseId={courseId}
            enabled={pickerOpen}
            selected={picked}
            onToggle={(problem) =>
              setPicked((current) =>
                current.some((item) => item.id === problem.id)
                  ? current.filter((item) => item.id !== problem.id)
                  : [...current, problem],
              )
            }
            listClassName="max-h-[55vh]"
          />
          <div className="mt-4 flex justify-end gap-2">
            <Button variant="outline" onClick={() => setPickerOpen(false)}>{t("action.cancel")}</Button>
            <Button disabled={!picked.length || busy} onClick={() => void addPicked()} className="bg-[#2f226b] text-white">
              {busy && <Loader2 className="size-4 animate-spin" />}
              {t("exam.teacher.addSelected", { n: picked.length })}
            </Button>
          </div>
        </Modal>
      )}

      {creatingProblem && (
        <Modal title={t("exam.teacher.createProblem")} onClose={() => setCreatingProblem(false)} wide>
          <AdminProblemEditor
            defaultStart={`${toDateTimeInput(exam.open_at)}:00`}
            defaultEnd={`${toDateTimeInput(exam.close_at)}:00`}
            onSave={async (payload) => {
              await createExamProblem(courseId, examId, payload as ProblemCreateRequest);
              await refetchExam();
              toast.success(t("exam.teacher.problemCreated"));
              setCreatingProblem(false);
            }}
          />
        </Modal>
      )}

      {viewProblemId !== null && (
        <ExamProblemModal courseId={courseId} examId={examId} problemId={viewProblemId} onClose={() => setViewProblemId(null)} />
      )}

      {viewAttemptId !== null && (
        <AttemptDetailModal courseId={courseId} examId={examId} attemptId={viewAttemptId} readOnly={readOnly} onClose={() => setViewAttemptId(null)} />
      )}

      {allowanceFor && (
        <AllowanceDialog
          key={allowanceFor.student_id}
          row={allowanceFor}
          onClose={() => setAllowanceForId(null)}
          onSave={async (count) => {
            const ok = await run(async () => {
              const data = await grantExamAttempts(courseId, examId, allowanceFor.student_id, count);
              queryClient.setQueryData(examKeys.attempts(courseId, examId), data);
            }, "exam.teacher.allowanceSaved");
            if (ok) setAllowanceForId(null);
          }}
        />
      )}
    </div>
  );
}

function Meta({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border p-3">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="font-semibold">{value}</dd>
    </div>
  );
}

function Modal({ title, onClose, children, wide = false, disabled = false }: { title: string; onClose: () => void; children: React.ReactNode; wide?: boolean; disabled?: boolean }) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
      <div role="dialog" aria-modal="true" aria-label={title} className={`max-h-[95dvh] w-full overflow-y-auto rounded-2xl bg-card p-6 ${wide ? "max-w-5xl" : "max-w-3xl"}`}>
        <div className="mb-4 flex items-start justify-between gap-4">
          <h2 className="text-xl font-bold text-[#2f226b] dark:text-indigo-200">{title}</h2>
          <Button variant="ghost" size="icon" disabled={disabled} onClick={onClose} aria-label="close"><X className="size-4" /></Button>
        </div>
        {children}
      </div>
    </div>
  );
}

function AttemptDetailModal({ courseId, examId, attemptId, readOnly, onClose }: { courseId: string; examId: number; attemptId: number; readOnly: boolean; onClose: () => void }) {
  const { t } = useLocale();
  const queryClient = useQueryClient();
  const [regradingId, setRegradingId] = useState<number | null>(null);
  const query = useTeacherAttemptDetail(courseId, examId, attemptId);
  const detail = query.data;
  const returnTo = `/teacher/courses/${encodeURIComponent(courseId)}/exams/${examId}`;

  async function regrade(submissionId: number) {
    setRegradingId(submissionId);
    try {
      await regradeSubmission(submissionId);
      toast.success(t("exam.teacher.regradeQueued"));
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: examKeys.attemptDetail(attemptId) }),
        queryClient.invalidateQueries({ queryKey: examKeys.attempts(courseId, examId) }),
      ]);
    } catch (error) {
      toast.error(getErrorMessage(error));
    } finally {
      setRegradingId(null);
    }
  }

  return (
    <Modal title={t("exam.teacher.attemptDetail")} onClose={onClose} wide>
      {query.isPending ? (
        <Skeleton className="h-40 w-full" />
      ) : query.error || !detail ? (
        <ErrorState error={query.error} onRetry={() => void query.refetch()} />
      ) : (
        <div className="space-y-3">
          <div className="grid gap-2 text-sm sm:grid-cols-2">
            <p><span className="text-muted-foreground">{t("exam.col.student")}:</span> <strong>{detail.full_name}</strong> ({detail.student_code ?? "—"})</p>
            <p><span className="text-muted-foreground">{t("exam.col.reason")}:</span> <EndReasonLabel reason={detail.attempt.end_reason} /></p>
            <p><span className="text-muted-foreground">{t("exam.col.startedAt")}:</span> {formatDateTime(detail.attempt.started_at)}</p>
            <p><span className="text-muted-foreground">{t("exam.col.submittedAt")}:</span> {detail.attempt.submitted_at ? formatDateTime(detail.attempt.submitted_at) : "—"}</p>
          </div>
          <AttemptResultPanel
            result={detail}
            showCode
            renderActions={readOnly ? undefined : (submission) => (
              <>
                {submission.status === "internal_error" && (
                  <Button
                    variant="outline"
                    size="sm"
                    disabled={regradingId !== null}
                    onClick={() => void regrade(submission.submission_id)}
                  >
                    {t("teacher.teacherSubmissions.regrade")}
                  </Button>
                )}
                <Link
                  href={`/teacher/submissions/${submission.submission_id}?returnTo=${encodeURIComponent(returnTo)}`}
                  className={buttonVariants({ variant: "outline", size: "sm" })}
                >
                  {t("exam.teacher.editScore")}
                </Link>
              </>
            )}
          />
        </div>
      )}
    </Modal>
  );
}

const MAX_GRANT = 20;

function AllowanceDialog({ row, onClose, onSave }: { row: ExamStudentRow; onClose: () => void; onSave: (count: number) => Promise<void> }) {
  const { t } = useLocale();
  const [value, setValue] = useState("1");
  const [saving, setSaving] = useState(false);
  // Ô số trả chuỗi rỗng khi nhập chữ, mà Number("") là 0: phải kiểm tra chuỗi trước
  const count = /^\d+$/.test(value) ? Number(value) : 0;
  const valid = count >= 1 && count <= MAX_GRANT;
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-w-sm">
        <DialogHeader>
          <DialogTitle>{t("exam.teacher.allowanceTitle")}</DialogTitle>
          <DialogDescription>{t("exam.teacher.allowanceDesc", { name: row.full_name })}</DialogDescription>
        </DialogHeader>
        <label className="text-sm font-semibold">
          {t("exam.teacher.extraAttempts")}
          <Input
            type="number"
            min={1}
            max={MAX_GRANT}
            value={value}
            onChange={(event) => setValue(event.target.value)}
            aria-invalid={!valid}
            className="mt-1"
          />
        </label>
        {!valid && <p role="alert" className="text-xs text-red-600">{t("exam.teacher.grantRange", { max: MAX_GRANT })}</p>}
        <dl className="grid grid-cols-[1fr_auto] gap-x-4 gap-y-1 rounded-lg border p-3 text-sm">
          <dt className="text-muted-foreground">{t("exam.teacher.attemptsUsed")}</dt>
          <dd className="text-right font-semibold">{row.attempts.length}</dd>
          <dt className="text-muted-foreground">{t("exam.teacher.attemptsTotal")}</dt>
          <dd className="text-right font-semibold">{row.attempts_allowed}</dd>
          <dt className="text-muted-foreground">{t("exam.teacher.attemptsAfter")}</dt>
          <dd className="text-right font-semibold">{valid ? row.attempts_allowed + count : "—"}</dd>
        </dl>
        <div className="flex justify-end gap-2">
          <Button variant="outline" onClick={onClose}>{t("action.cancel")}</Button>
          <Button
            disabled={!valid || saving}
            className="bg-[#2f226b] text-white"
            onClick={() => {
              setSaving(true);
              void onSave(count).finally(() => setSaving(false));
            }}
          >
            {t("exam.teacher.grant")}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

type StudentStatus = "submitted" | "in_progress" | "not_started";
type StudentFilter = "all" | StudentStatus;

const STUDENT_STATUS: Record<StudentStatus, { key: TranslationKey; className: string }> = {
  submitted: { key: "exam.teacher.statSubmitted", className: "bg-emerald-100 text-emerald-800 dark:bg-emerald-500/15 dark:text-emerald-200" },
  in_progress: { key: "exam.teacher.statInProgress", className: "bg-amber-100 text-amber-800 dark:bg-amber-500/15 dark:text-amber-200" },
  not_started: { key: "exam.teacher.statNotStarted", className: "bg-slate-100 text-slate-700 dark:bg-slate-500/15 dark:text-slate-200" },
};

/** Đang làm (còn lượt dở) được ưu tiên hơn đã nộp: giáo viên cần thấy ai còn trong phòng thi. */
function studentStatus(row: ExamStudentRow): StudentStatus {
  if (row.attempts.some((attempt) => attempt.status === "in_progress")) return "in_progress";
  if (row.attempts.some((attempt) => attempt.status === "submitted")) return "submitted";
  return "not_started";
}

function lastSubmittedAt(row: ExamStudentRow): string | null {
  const times = row.attempts.map((attempt) => attempt.submitted_at).filter((value): value is string => Boolean(value));
  return times.length ? times.reduce((latest, value) => (new Date(value) > new Date(latest) ? value : latest)) : null;
}

function StudentAttemptsTable({
  data,
  onViewAttempt,
  onAllowance,
}: {
  data: ExamAttempts;
  onViewAttempt: (attemptId: number) => void;
  /** Không truyền (Admin chỉ xem) thì ẩn nút cấp thêm lượt. */
  onAllowance?: (row: ExamStudentRow) => void;
}) {
  const { t } = useLocale();
  const [filter, setFilter] = useState<StudentFilter>("all");
  const [search, setSearch] = useState("");

  const rows = useMemo(
    () => data.students.map((row) => ({ row, status: studentStatus(row), last: lastSubmittedAt(row) })),
    [data],
  );
  const counts = useMemo(() => {
    const result: Record<StudentStatus, number> = { submitted: 0, in_progress: 0, not_started: 0 };
    rows.forEach(({ status }) => { result[status] += 1; });
    return result;
  }, [rows]);
  const bestScores = rows.map(({ row }) => row.best_score).filter((score): score is number => score !== null);
  const average = bestScores.length ? Math.round((bestScores.reduce((sum, score) => sum + score, 0) / bestScores.length) * 10) / 10 : null;

  const keyword = search.trim().toLowerCase();
  const visible = rows.filter(({ row, status }) =>
    (filter === "all" || status === filter) &&
    (!keyword || row.full_name.toLowerCase().includes(keyword) || (row.student_code ?? "").includes(keyword)),
  );

  const filters: Array<{ value: StudentFilter; label: string; count: number }> = [
    { value: "all", label: t("exam.teacher.filterAll"), count: rows.length },
    { value: "submitted", label: t("exam.teacher.statSubmitted"), count: counts.submitted },
    { value: "in_progress", label: t("exam.teacher.statInProgress"), count: counts.in_progress },
    { value: "not_started", label: t("exam.teacher.statNotStarted"), count: counts.not_started },
  ];

  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-5">
        <StatCard icon={<Users />} label={t("exam.teacher.statTotal")} value={String(rows.length)} />
        <StatCard icon={<CheckCircle2 />} label={t("exam.teacher.statSubmitted")} value={String(counts.submitted)} tone="text-emerald-700" />
        <StatCard icon={<Timer />} label={t("exam.teacher.statInProgress")} value={String(counts.in_progress)} tone="text-amber-700" />
        <StatCard icon={<CircleDashed />} label={t("exam.teacher.statNotStarted")} value={String(counts.not_started)} tone="text-slate-600" />
        <StatCard icon={<Trophy />} label={t("exam.teacher.statAverage")} value={formatScore(average)} />
      </div>

      {counts.in_progress > 0 && (
        <p className="flex items-center gap-2 text-xs text-muted-foreground">
          <RefreshCw className="size-3.5" /> {t("exam.teacher.autoRefresh")}
        </p>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-2" role="group">
          {filters.map((item) => (
            <Button
              key={item.value}
              size="sm"
              variant={filter === item.value ? "default" : "outline"}
              aria-pressed={filter === item.value}
              onClick={() => setFilter(item.value)}
              className={filter === item.value ? "bg-[#2f226b] text-white" : undefined}
            >
              {item.label} ({item.count})
            </Button>
          ))}
        </div>
        <div className="relative w-full sm:w-72">
          <Search className="pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder={t("exam.teacher.search")}
            aria-label={t("exam.teacher.search")}
            className="pl-8"
          />
        </div>
      </div>

      {!visible.length ? (
        <p className="py-6 text-center text-sm text-muted-foreground">{t("exam.teacher.noMatch")}</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[980px] text-sm">
            <thead>
              <tr className="border-b text-left text-muted-foreground">
                <th className="px-3 py-2">{t("exam.col.studentCode")}</th>
                <th className="px-3 py-2">{t("exam.col.student")}</th>
                <th className="px-3 py-2">{t("exam.col.status")}</th>
                <th className="px-3 py-2">{t("exam.col.attempts")}</th>
                <th className="px-3 py-2">{t("exam.col.attemptList")}</th>
                <th className="px-3 py-2">{t("exam.teacher.lastSubmitted")}</th>
                <th className="px-3 py-2 text-right">{t("exam.col.best")}</th>
                {onAllowance && <th className="px-3 py-2" />}
              </tr>
            </thead>
            <tbody>
              {visible.map(({ row, status, last }) => (
                <tr key={row.student_id} className="border-b align-top">
                  <td className="px-3 py-3 whitespace-nowrap font-semibold">{row.student_code ?? "—"}</td>
                  <td className="px-3 py-3 whitespace-nowrap">{row.full_name}</td>
                  <td className="px-3 py-3">
                    <span className={`inline-flex whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-semibold ${STUDENT_STATUS[status].className}`}>
                      {t(STUDENT_STATUS[status].key)}
                    </span>
                  </td>
                  <td className="px-3 py-3">
                    {row.attempts.length}/{row.attempts_allowed}
                    {row.extra_attempts > 0 && <span className="ml-1 text-xs text-muted-foreground">(+{row.extra_attempts})</span>}
                  </td>
                  <td className="px-3 py-3">
                    <div className="flex flex-wrap gap-1.5">
                      {row.attempts.map((attempt) => (
                        <button
                          key={attempt.attempt_id}
                          type="button"
                          onClick={() => onViewAttempt(attempt.attempt_id)}
                          className="rounded-md border px-2 py-1 text-left text-xs hover:bg-muted"
                        >
                          <span className="font-semibold">#{attempt.attempt_no}</span> · <EndReasonLabel reason={attempt.end_reason} /> ·{" "}
                          {attempt.grading ? t("exam.grading") : formatScore(attempt.score)}
                        </button>
                      ))}
                      {!row.attempts.length && <span className="text-muted-foreground">—</span>}
                    </div>
                  </td>
                  <td className="px-3 py-3 whitespace-nowrap">{last ? formatDateTime(last) : "—"}</td>
                  <td className="px-3 py-3 text-right font-semibold">{formatScore(row.best_score)}</td>
                  {onAllowance && (
                    <td className="px-3 py-3 text-right">
                      <Button variant="ghost" size="sm" onClick={() => onAllowance(row)}>
                        <UserPlus className="size-4" /> {t("exam.teacher.allowance")}
                      </Button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function StatCard({ icon, label, value, tone = "text-indigo-700" }: { icon: React.ReactNode; label: string; value: string; tone?: string }) {
  return (
    <div className="rounded-xl border p-3">
      <div className={`flex items-center gap-2 [&_svg]:size-4 ${tone}`}>
        {icon}
        <span className="text-xs text-muted-foreground">{label}</span>
      </div>
      <strong className="mt-1 block text-xl">{value}</strong>
    </div>
  );
}

function formatTestValue(value: unknown): string {
  if (typeof value === "string") return value;
  return JSON.stringify(value) ?? "null";
}

/** Xem đề đầy đủ của một bài trong bài kiểm tra: mô tả, chữ ký, starter code, testcase mẫu và ẩn. */
function ExamProblemModal({ courseId, examId, problemId, onClose }: { courseId: string; examId: number; problemId: number; onClose: () => void }) {
  const { t } = useLocale();
  const query = useExamProblem(courseId, examId, problemId);
  const problem = query.data;
  const samples = problem?.testcases.filter((testcase) => testcase.is_sample) ?? [];
  const hidden = problem?.testcases.filter((testcase) => !testcase.is_sample) ?? [];
  return (
    <Modal title={problem ? `${problem.code ? `${problem.code} · ` : ""}${problem.title}` : t("exam.teacher.viewProblem")} onClose={onClose} wide>
      {query.isPending ? (
        <Skeleton className="h-60 w-full" />
      ) : query.error || !problem ? (
        <ErrorState error={query.error} onRetry={() => void query.refetch()} />
      ) : (
        <div className="space-y-5 text-sm">
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded-full bg-muted px-2 py-0.5 text-xs font-semibold">
              {LEVEL_KEYS[problem.level] ? t(LEVEL_KEYS[problem.level]) : problem.level}
            </span>
            <span className="text-xs text-muted-foreground">{problem.time_limit_seconds}s · {problem.total_number_testcase} testcase</span>
            <ProblemLanguageBadges languages={problem.supported_languages} />
            <ProblemTagBadges tags={problem.tags} />
          </div>
          {problem.signature && (
            <p>
              <span className="text-muted-foreground">{t("exam.teacher.signature")}:</span>{" "}
              <code className="rounded bg-muted px-1.5 py-0.5">{formatSignature(problem.signature)}</code>
            </p>
          )}
          <ProblemSection title={t("student.assignment.section.statement")}>
            <p className="whitespace-pre-wrap leading-7 text-muted-foreground">{problem.description}</p>
          </ProblemSection>
          <ProblemSection title={t("student.assignment.section.constraints")}>
            <pre className="whitespace-pre-wrap rounded-xl bg-muted p-3 leading-6">{problem.constraints}</pre>
          </ProblemSection>
          {problem.hint && (
            <ProblemSection title={t("exam.teacher.hintHidden")}>
              <p className="whitespace-pre-wrap text-muted-foreground">{problem.hint}</p>
            </ProblemSection>
          )}
          {problem.supported_languages.length > 0 && (
            <ProblemSection title={t("teacher.sessionsProblems.starterCode")}>
              <StarterCodePreview supportedLanguages={problem.supported_languages} starterCodes={problem.starter_codes} />
            </ProblemSection>
          )}
          <ProblemSection title={`${t("exam.teacher.sampleTests")} (${samples.length})`}>
            <TestcaseTable testcases={samples} />
          </ProblemSection>
          <ProblemSection title={`${t("exam.teacher.hiddenTests")} (${hidden.length})`}>
            <TestcaseTable testcases={hidden} />
          </ProblemSection>
        </div>
      )}
    </Modal>
  );
}

function ProblemSection({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="space-y-2">
      <h3 className="font-bold text-[#2f226b] dark:text-indigo-200">{title}</h3>
      {children}
    </section>
  );
}

function TestcaseTable({ testcases }: { testcases: Array<{ id: number; input: unknown; expected_output: unknown }> }) {
  const { t } = useLocale();
  if (!testcases.length) return <p className="text-muted-foreground">—</p>;
  return (
    <div className="overflow-x-auto rounded-lg border">
      <table className="w-full text-xs">
        <thead>
          <tr className="border-b bg-muted/50 text-left text-muted-foreground">
            <th className="w-12 px-3 py-2">#</th>
            <th className="px-3 py-2">Input</th>
            <th className="px-3 py-2">{t("teacher.teacherBankProblemDetail.expectedOutput")}</th>
          </tr>
        </thead>
        <tbody>
          {testcases.map((testcase, index) => (
            <tr key={testcase.id} className="border-b last:border-0 align-top">
              <td className="px-3 py-2 font-semibold">{index + 1}</td>
              <td className="px-3 py-2"><code className="whitespace-pre-wrap break-all">{formatTestValue(testcase.input)}</code></td>
              <td className="px-3 py-2"><code className="whitespace-pre-wrap break-all">{formatTestValue(testcase.expected_output)}</code></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
