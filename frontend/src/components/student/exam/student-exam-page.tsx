"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, CalendarClock, Clock, Loader2, Maximize, Repeat, ShieldCheck, Trophy } from "lucide-react";
import { toast } from "sonner";

import { ExamRoom } from "@/components/student/exam/exam-room";
import { useBreadcrumbLabel } from "@/components/shared/breadcrumb-context";
import { ErrorState } from "@/components/shared/page-state";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { startExamAttempt, submitExamAttempt } from "@/lib/api/endpoints/exams";
import { getErrorMessage } from "@/lib/helpers/error-message";
import { formatDateTime } from "@/lib/helpers/datetime";
import { BLUR_COUNTDOWN_SECONDS, enterFullscreen, exitFullscreen, EXIT_COUNTDOWN_SECONDS } from "@/lib/hooks/use-exam-proctor";
import { examKeys, useAttemptResult, useStudentExam } from "@/lib/hooks/use-exams";
import { useLocale } from "@/lib/i18n";
import type { AttemptStartResponse, StudentExam } from "@/lib/types/exam";
import { AttemptResultPanel, EndReasonLabel, ExamStatusBadge, formatScore } from "./exam-shared";

interface RoomState {
  start: AttemptStartResponse;
  clockOffsetMs: number;
}

const CLOCK_TICK_MS = 15_000;

/**
 * Số phút thực còn lại nếu bắt đầu ngay, khi đề sắp đóng nên không đủ trọn thời lượng;
 * `null` nếu còn đủ hoặc đề không mở. Tính theo giờ server: `fetchedAt` là giờ máy lúc nhận `exam`.
 */
function useShortenedMinutes(exam: StudentExam | undefined, fetchedAt: number): number | null {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const id = window.setInterval(() => setNow(Date.now()), CLOCK_TICK_MS);
    return () => window.clearInterval(id);
  }, []);
  if (!exam || exam.status !== "open") return null;
  const serverNow = new Date(exam.server_now).getTime() + Math.max(0, now - fetchedAt);
  const leftMs = new Date(exam.close_at).getTime() - serverNow;
  if (leftMs <= 0 || leftMs >= exam.duration_minutes * 60_000) return null;
  return Math.max(1, Math.floor(leftMs / 60_000));
}

export function StudentExamPage({ courseId, examId }: { courseId: string; examId: number }) {
  const { t } = useLocale();
  const queryClient = useQueryClient();
  const [room, setRoom] = useState<RoomState | null>(null);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [starting, setStarting] = useState(false);
  const examQuery = useStudentExam(courseId, examId, !starting && !room);
  const [selectedAttemptId, setSelectedAttemptId] = useState<number | null>(null);
  const resultQuery = useAttemptResult(selectedAttemptId);
  const shortenedMinutes = useShortenedMinutes(examQuery.data, examQuery.dataUpdatedAt);
  const closedLeftover = useRef<number | null>(null);

  useBreadcrumbLabel(examQuery.data?.title ?? "exam.tab");

  const refresh = () => queryClient.invalidateQueries({ queryKey: examKeys.studentDetail(courseId, examId) });

  // Lượt còn dở khi mở trang (trang trước bị đóng/tải lại mà chưa kịp nộp): nộp ngay bằng bản nháp
  const leftover = examQuery.data?.attempts.find((attempt) => attempt.status === "in_progress");
  useEffect(() => {
    // Đang bắt đầu lượt: lượt `in_progress` poll thấy có thể chính là lượt mới, không phải lượt dở
    if (!leftover || starting || room || closedLeftover.current === leftover.attempt_id) return;
    closedLeftover.current = leftover.attempt_id;
    submitExamAttempt(leftover.attempt_id, "page_leave")
      .then(() => toast.info(t("exam.student.leftoverSubmitted")))
      .catch(() => undefined)
      .finally(() => void queryClient.invalidateQueries({ queryKey: examKeys.studentDetail(courseId, examId) }));
  }, [courseId, examId, leftover, queryClient, room, starting, t]);

  async function confirmStart() {
    if (starting) return;
    setStarting(true);
    // Vào toàn màn hình ngay trong click (trình duyệt bắt buộc), rồi mới bắt đầu lượt
    const fullscreen = await enterFullscreen();
    if (!fullscreen) {
      setStarting(false);
      toast.error(t("exam.student.fullscreenUnsupported"));
      return;
    }
    try {
      const start = await startExamAttempt(courseId, examId);
      const clockOffsetMs = new Date(start.server_now).getTime() - Date.now();
      // Phòng thi tự lo nộp lượt này; dữ liệu cũ trong cache không được coi nó là lượt dở
      closedLeftover.current = start.attempt.attempt_id;
      setConfirmOpen(false);
      setRoom({ start, clockOffsetMs });
      if (start.closed_previous_attempt) toast.info(t("exam.student.leftoverSubmitted"));
    } catch (error) {
      await exitFullscreen();
      toast.error(getErrorMessage(error));
      void refresh();
    } finally {
      setStarting(false);
    }
  }

  function handleFinished(attemptId: number, submitted: boolean) {
    void exitFullscreen();
    setRoom(null);
    setSelectedAttemptId(attemptId);
    if (submitted) toast.success(t("exam.student.submitted"));
    void refresh();
  }

  if (room && examQuery.data) {
    return (
      <ExamRoom
        examTitle={examQuery.data.title}
        start={room.start}
        clockOffsetMs={room.clockOffsetMs}
        onFinished={handleFinished}
      />
    );
  }

  if (examQuery.isPending) return <Skeleton className="h-96 w-full rounded-2xl" />;
  if (examQuery.error || !examQuery.data) {
    return <ErrorState error={examQuery.error} onRetry={() => void examQuery.refetch()} />;
  }

  const exam = examQuery.data;
  const blocked = startBlockReason(exam);
  const shownAttemptId = selectedAttemptId ?? exam.attempts.at(-1)?.attempt_id ?? null;

  return (
    <div className="space-y-5">
      <Link
        href={`/student/classes/${encodeURIComponent(courseId)}?tab=exams`}
        className="inline-flex items-center gap-1 text-sm text-indigo-700 hover:underline"
      >
        <ArrowLeft className="size-4" /> {t("exam.student.backToCourse")}
      </Link>

      <section className="space-y-4 rounded-2xl border bg-card p-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold">{exam.title}</h1>
            {exam.description && <p className="mt-2 whitespace-pre-wrap text-sm text-muted-foreground">{exam.description}</p>}
          </div>
          <ExamStatusBadge status={exam.status} />
        </div>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Info icon={<CalendarClock />} label={t("exam.field.window")} value={`${formatDateTime(exam.open_at)} → ${formatDateTime(exam.close_at)}`} />
          <Info icon={<Clock />} label={t("exam.field.duration")} value={t("exam.minutes", { n: exam.duration_minutes })} />
          <Info icon={<Repeat />} label={t("exam.col.attempts")} value={`${exam.attempts_used}/${exam.attempts_allowed}`} />
          <Info icon={<Trophy />} label={t("exam.col.best")} value={formatScore(exam.best_score)} />
        </div>
        {!blocked && shortenedMinutes !== null && (
          <p className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-500/40 dark:bg-amber-500/10 dark:text-amber-200">
            {t("exam.student.lateStart", { n: shortenedMinutes, time: formatDateTime(exam.close_at) })}
          </p>
        )}
        <div className="flex flex-wrap items-center justify-end gap-3">
          {blocked && <p className="text-sm text-muted-foreground">{t(blocked)}</p>}
          <Button
            size="lg"
            disabled={Boolean(blocked) || Boolean(leftover)}
            onClick={() => setConfirmOpen(true)}
            className="bg-[#352078] font-semibold text-white hover:bg-[#2b1a63]"
          >
            <Maximize className="size-4" /> {t("exam.student.start")}
          </Button>
        </div>
      </section>

      {exam.attempts.length > 0 && (
        <section className="space-y-3 rounded-2xl border bg-card p-6">
          <h2 className="text-lg font-bold">{t("exam.student.history")}</h2>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[640px] text-sm">
              <thead>
                <tr className="border-b text-left text-muted-foreground">
                  <th className="py-2">{t("exam.col.attemptNo")}</th>
                  <th className="py-2">{t("exam.col.startedAt")}</th>
                  <th className="py-2">{t("exam.col.submittedAt")}</th>
                  <th className="py-2">{t("exam.col.reason")}</th>
                  <th className="py-2 text-right">{t("exam.col.score")}</th>
                </tr>
              </thead>
              <tbody>
                {exam.attempts.map((attempt) => (
                  <tr
                    key={attempt.attempt_id}
                    onClick={() => setSelectedAttemptId(attempt.attempt_id)}
                    className={`cursor-pointer border-b hover:bg-muted/50 ${attempt.attempt_id === shownAttemptId ? "bg-indigo-50/60 dark:bg-indigo-500/10" : ""}`}
                  >
                    <td className="py-2 font-semibold">#{attempt.attempt_no}</td>
                    <td className="py-2">{formatDateTime(attempt.started_at)}</td>
                    <td className="py-2">{attempt.submitted_at ? formatDateTime(attempt.submitted_at) : "—"}</td>
                    <td className="py-2"><EndReasonLabel reason={attempt.end_reason} /></td>
                    <td className="py-2 text-right font-semibold">
                      {attempt.grading ? <span className="inline-flex items-center gap-1 text-muted-foreground"><Loader2 className="size-3 animate-spin" />{t("exam.grading")}</span> : formatScore(attempt.score)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {shownAttemptId !== null && shownAttemptId === selectedAttemptId && resultQuery.data && (
            <AttemptResultPanel result={resultQuery.data} />
          )}
          {shownAttemptId !== null && shownAttemptId !== selectedAttemptId && (
            <Button variant="outline" size="sm" onClick={() => setSelectedAttemptId(shownAttemptId)}>
              {t("exam.student.viewResult")}
            </Button>
          )}
        </section>
      )}

      {confirmOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div role="alertdialog" aria-modal="true" aria-labelledby="exam-rules-title" className="w-full max-w-lg space-y-4 rounded-xl bg-card p-6 shadow-xl">
            <div className="flex items-center gap-2">
              <ShieldCheck className="size-6 text-indigo-700" />
              <h2 id="exam-rules-title" className="text-lg font-bold">{t("exam.student.rulesTitle")}</h2>
            </div>
            <ul className="list-disc space-y-1.5 pl-5 text-sm">
              <li>{t("exam.student.rule.fullscreen")}</li>
              <li>{t("exam.student.rule.exit", { seconds: EXIT_COUNTDOWN_SECONDS })}</li>
              <li>{t("exam.student.rule.tab")}</li>
              <li>{t("exam.student.rule.blur", { seconds: BLUR_COUNTDOWN_SECONDS })}</li>
              <li>{t("exam.student.rule.timer", { minutes: shortenedMinutes ?? exam.duration_minutes })}</li>
              <li>{t("exam.student.rule.submit")}</li>
              <li>{t("exam.student.rule.paste")}</li>
              <li>{t("exam.student.rule.attempt", { used: exam.attempts_used + 1, allowed: exam.attempts_allowed })}</li>
            </ul>
            <div className="flex justify-end gap-2">
              <Button variant="outline" disabled={starting} onClick={() => setConfirmOpen(false)}>{t("action.cancel")}</Button>
              <Button disabled={starting} onClick={() => void confirmStart()} className="bg-[#352078] text-white hover:bg-[#2b1a63]">
                {starting ? <Loader2 className="size-4 animate-spin" /> : <Maximize className="size-4" />}
                {t("exam.student.confirmStart")}
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function startBlockReason(exam: StudentExam) {
  if (exam.status === "upcoming") return "exam.student.notOpen" as const;
  if (exam.status === "closed") return "exam.student.closed" as const;
  if (!exam.problem_count) return "exam.student.noProblems" as const;
  if (exam.attempts_used >= exam.attempts_allowed) return "exam.student.noAttemptsLeft" as const;
  return null;
}

function Info({ icon, label, value }: { icon: React.ReactNode; label: string; value: string }) {
  return (
    <div className="rounded-xl border p-3">
      <div className="flex items-center gap-2 text-indigo-700 [&_svg]:size-4">
        {icon}
        <span className="text-xs text-muted-foreground">{label}</span>
      </div>
      <strong className="mt-1 block text-sm">{value}</strong>
    </div>
  );
}
