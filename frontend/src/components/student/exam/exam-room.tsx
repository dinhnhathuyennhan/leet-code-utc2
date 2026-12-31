"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Clock, Loader2, Maximize, PlayCircle, Send, ShieldAlert } from "lucide-react";
import { toast } from "sonner";

import { CheckAnswerPanel } from "@/components/student/check-answer-panel";
import { CodeEditor } from "@/components/student/code-editor";
import { ProblemTagBadges } from "@/components/shared/problem-tags";
import { Button } from "@/components/ui/button";
import {
  runExamCode,
  saveExamDrafts,
  submitExamAttempt,
  submitExamAttemptKeepalive,
} from "@/lib/api/endpoints/exams";
import type { RunCodeResponse } from "@/lib/api/endpoints/submissions";
import { ApiError } from "@/lib/api/error";
import { getErrorMessage } from "@/lib/helpers/error-message";
import { formatRemaining, useExamTimer } from "@/lib/hooks/use-exam-timer";
import { useExamProctor } from "@/lib/hooks/use-exam-proctor";
import { useLocale, type TranslationKey } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import type { AttemptStartResponse, ClientEndReason, DraftItem, ExamProblemForStudent } from "@/lib/types/exam";

/** Chu kỳ tự lưu nháp lên server. */
export const AUTOSAVE_INTERVAL_MS = 15_000;
const LOW_TIME_MS = 60_000;

const LEVEL_KEYS: Record<string, TranslationKey> = {
  easy: "level.easy",
  medium: "level.medium",
  hard: "level.hard",
};

interface CodeState {
  language: string;
  code: string;
}

function initialCodes(problems: ExamProblemForStudent[]): Record<number, CodeState> {
  return Object.fromEntries(
    problems.map((problem) => {
      const language = problem.supported_languages.includes("python")
        ? "python"
        : problem.supported_languages[0] ?? "python";
      return [problem.id, { language, code: problem.starter_codes[language] ?? "" }];
    }),
  );
}

function formatSample(value: unknown): string {
  return typeof value === "string" ? value : JSON.stringify(value);
}

export interface ExamRoomProps {
  examTitle: string;
  start: AttemptStartResponse;
  /** Lệch giờ máy so với server, tính lúc nhận `start`. */
  clockOffsetMs: number;
  /** Lượt đã kết thúc (`submitted` = server đã nhận yêu cầu nộp). */
  onFinished: (attemptId: number, submitted: boolean) => void;
}

/**
 * Phòng thi: lớp phủ toàn trang hiển thị trong chế độ toàn màn hình.
 *
 * Kết thúc lượt khi: sinh viên bấm Nộp bài, hết giờ, chuyển tab/thu nhỏ cửa sổ, rời trang,
 * hoặc thoát toàn màn hình mà không quay lại trong thời gian đếm ngược.
 */
export function ExamRoom({ examTitle, start, clockOffsetMs, onFinished }: ExamRoomProps) {
  const { t } = useLocale();
  const attemptId = start.attempt.attempt_id;
  const problems = start.problems;
  const [codes, setCodes] = useState<Record<number, CodeState>>(() => initialCodes(problems));
  const [activeId, setActiveId] = useState<number>(problems[0]?.id ?? 0);
  const [runResults, setRunResults] = useState<Record<number, RunCodeResponse | null>>({});
  const [running, setRunning] = useState(false);
  const [confirmSubmit, setConfirmSubmit] = useState(false);
  const [finishing, setFinishing] = useState(false);

  const finishingRef = useRef(false);
  const codesRef = useRef(codes);
  const dirtyRef = useRef(false);
  useEffect(() => {
    codesRef.current = codes;
  }, [codes]);

  const draftItems = useCallback(
    (): DraftItem[] =>
      Object.entries(codesRef.current).map(([problemId, state]) => ({
        problem_id: Number(problemId),
        language: state.language,
        code: state.code,
      })),
    [],
  );

  const finish = useCallback(
    async (reason: ClientEndReason, { keepalive = false }: { keepalive?: boolean } = {}) => {
      if (finishingRef.current) return;
      finishingRef.current = true;
      setFinishing(true);
      setConfirmSubmit(false);
      const items = draftItems();
      let submitted = false;
      if (keepalive) submitted = await submitExamAttemptKeepalive(attemptId, reason, items);
      if (!submitted) {
        try {
          await submitExamAttempt(attemptId, reason, items);
          submitted = true;
        } catch (error) {
          // 409: lượt đã kết thúc ở phía server (vd quá giờ): coi như đã nộp
          submitted = error instanceof ApiError && error.status === 409;
          if (!submitted) toast.error(t("exam.student.submitFailed"));
        }
      }
      onFinished(attemptId, submitted);
    },
    [attemptId, draftItems, onFinished, t],
  );

  const remainingMs = useExamTimer({
    deadlineAt: start.attempt.deadline_at,
    clockOffsetMs,
    active: !finishing,
    onWarn: (left) =>
      toast.warning(t("exam.student.timeWarning", { minutes: Math.max(1, Math.round(left / 60_000)) })),
    onExpire: () => void finish("timeout"),
  });

  const { exitCountdown, returnToFullscreen } = useExamProctor({
    active: !finishing,
    onViolation: (reason) => void finish(reason, { keepalive: reason === "tab_hidden" }),
    onPageLeave: () => {
      if (finishingRef.current) return;
      finishingRef.current = true;
      void submitExamAttemptKeepalive(attemptId, "page_leave", draftItems());
    },
  });

  // Tự lưu nháp: nếu trình duyệt sập, server nộp bản nháp cuối khi hết giờ
  useEffect(() => {
    if (finishing) return;
    const id = window.setInterval(() => {
      if (!dirtyRef.current || finishingRef.current) return;
      dirtyRef.current = false;
      saveExamDrafts(attemptId, draftItems()).catch((error: unknown) => {
        dirtyRef.current = true;
        if (error instanceof ApiError && error.status === 409) void finish("timeout");
      });
    }, AUTOSAVE_INTERVAL_MS);
    return () => window.clearInterval(id);
  }, [attemptId, draftItems, finish, finishing]);

  function updateCode(problemId: number, patch: Partial<CodeState>) {
    dirtyRef.current = true;
    setCodes((current) => ({ ...current, [problemId]: { ...current[problemId], ...patch } }));
  }

  async function runActive() {
    const state = codes[activeId];
    if (!state?.code.trim()) {
      toast.error(t("student.assignment.emptySource"));
      return;
    }
    setRunning(true);
    try {
      const result = await runExamCode(attemptId, activeId, state.language, state.code);
      setRunResults((current) => ({ ...current, [activeId]: result }));
    } catch (error) {
      if (error instanceof ApiError && error.status === 409) {
        void finish("timeout");
        return;
      }
      toast.error(getErrorMessage(error));
    } finally {
      setRunning(false);
    }
  }

  function blockClipboard(event: React.SyntheticEvent) {
    event.preventDefault();
    toast.info(t("exam.student.pasteBlocked"), { id: "exam-paste-blocked" });
  }

  const active = useMemo(() => problems.find((problem) => problem.id === activeId), [activeId, problems]);
  const lowTime = remainingMs !== null && remainingMs <= LOW_TIME_MS;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={examTitle}
      className="fixed inset-0 z-[100] flex flex-col bg-background"
      onPasteCapture={blockClipboard}
      onDropCapture={blockClipboard}
      onContextMenu={(event) => event.preventDefault()}
    >
      {/* ─── Thanh trên: tên bài, đồng hồ, nộp bài ─────────────────────── */}
      <header className="flex flex-wrap items-center justify-between gap-3 border-b px-4 py-2">
        <div className="min-w-0">
          <h1 className="truncate text-lg font-bold text-[#2f226b] dark:text-indigo-200">{examTitle}</h1>
          <p className="text-xs text-muted-foreground">
            {t("exam.student.attemptLabel", { n: start.attempt.attempt_no })}
          </p>
        </div>
        <div className="flex items-center gap-3">
          <span
            role="timer"
            aria-label={t("exam.student.timeLeft")}
            className={cn(
              "inline-flex items-center gap-2 rounded-lg px-3 py-1.5 font-mono text-lg font-bold tabular-nums",
              lowTime ? "bg-red-100 text-red-700 dark:bg-red-500/15 dark:text-red-300" : "bg-indigo-50 text-indigo-800 dark:bg-indigo-500/15 dark:text-indigo-200",
            )}
          >
            <Clock className="size-5" />
            {formatRemaining(remainingMs)}
          </span>
          <Button
            onClick={() => setConfirmSubmit(true)}
            disabled={finishing}
            className="bg-[#352078] font-semibold text-white hover:bg-[#2b1a63]"
          >
            <Send className="size-4" /> {t("exam.student.submit")}
          </Button>
        </div>
      </header>

      {/* ─── Danh sách bài ─────────────────────────────────────────────── */}
      <nav aria-label={t("exam.student.problemList")} className="flex gap-2 overflow-x-auto border-b px-4 py-2">
        {problems.map((problem, index) => (
          <button
            key={problem.id}
            type="button"
            onClick={() => setActiveId(problem.id)}
            aria-current={problem.id === activeId ? "true" : undefined}
            className={cn(
              "shrink-0 rounded-md border px-3 py-1.5 text-sm font-medium",
              problem.id === activeId ? "border-indigo-600 bg-indigo-600 text-white" : "hover:bg-muted",
            )}
          >
            {t("exam.student.problemN", { n: index + 1 })}: {problem.title}
          </button>
        ))}
      </nav>

      {/* ─── Đề + editor ───────────────────────────────────────────────── */}
      <div className="grid min-h-0 flex-1 gap-3 p-3 lg:grid-cols-2">
        <article className="min-h-0 space-y-4 overflow-y-auto rounded-xl border bg-card p-5">
          {active && (
            <>
              <div>
                <h2 className="text-xl font-bold">{active.code ? `${active.code}: ` : ""}{active.title}</h2>
                <p className="mt-1 text-xs text-muted-foreground">
                  {LEVEL_KEYS[active.level] ? t(LEVEL_KEYS[active.level]) : active.level} · {active.time_limit_seconds}s
                </p>
                <ProblemTagBadges tags={active.tags} className="mt-2" />
              </div>
              <section className="space-y-1">
                <h3 className="font-bold text-[#2f226b] dark:text-indigo-200">{t("student.assignment.section.statement")}</h3>
                <p className="whitespace-pre-wrap text-sm leading-7">{active.description}</p>
              </section>
              <section className="space-y-1">
                <h3 className="font-bold text-[#2f226b] dark:text-indigo-200">{t("student.assignment.section.constraints")}</h3>
                <pre className="whitespace-pre-wrap rounded-lg bg-indigo-50 p-3 text-sm dark:bg-indigo-500/10">{active.constraints || "—"}</pre>
              </section>
              <section className="space-y-2">
                <h3 className="font-bold text-[#2f226b] dark:text-indigo-200">{t("student.assignment.section.samples")}</h3>
                {active.samples.length ? (
                  active.samples.map((sample, index) => (
                    <pre key={index} className="whitespace-pre-wrap rounded-lg border bg-indigo-50/60 p-3 text-sm dark:bg-indigo-500/10">
                      <strong>Test #{index + 1}</strong>
                      {"\n"}
                      {t("student.assignment.sampleInput")}: {formatSample(sample.input)}
                      {"\n"}
                      {t("student.assignment.sampleOutput")}: {formatSample(sample.expected_output)}
                    </pre>
                  ))
                ) : (
                  <p className="text-sm text-muted-foreground">{t("student.assignment.noSamples")}</p>
                )}
              </section>
            </>
          )}
        </article>

        <div className="flex min-h-0 flex-col gap-3">
          {/* Mỗi bài một editor, chỉ hiện bài đang chọn: giữ nguyên code và ngôn ngữ khi chuyển bài */}
          {problems.map((problem) => (
            <div key={problem.id} className={cn("min-h-[320px] flex-1", problem.id !== activeId && "hidden")}>
              <CodeEditor
                value={codes[problem.id]?.code ?? ""}
                onChange={(code) => updateCode(problem.id, { code })}
                starterCodes={problem.starter_codes}
                language={codes[problem.id]?.language ?? "python"}
                onLanguageChange={(language) => updateCode(problem.id, { language })}
                supportedLanguages={problem.supported_languages}
                disabled={finishing}
                blockPaste
                hideCopy
              />
            </div>
          ))}
          <div className="flex items-center justify-end gap-2">
            <Button variant="outline" onClick={() => void runActive()} disabled={running || finishing}>
              {running ? <Loader2 className="size-4 animate-spin" /> : <PlayCircle className="size-4" />}
              {running ? t("student.assignment.checking") : t("student.assignment.checkAnswer")}
            </Button>
          </div>
          {runResults[activeId] && (
            <div className="max-h-[35vh] overflow-y-auto">
              <CheckAnswerPanel result={runResults[activeId] as RunCodeResponse} />
            </div>
          )}
        </div>
      </div>

      {/* ─── Xác nhận nộp bài ──────────────────────────────────────────── */}
      {confirmSubmit && !finishing && (
        <Overlay>
          <h2 className="text-lg font-bold">{t("exam.student.submitConfirmTitle")}</h2>
          <p className="text-sm text-muted-foreground">{t("exam.student.submitConfirmDesc")}</p>
          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={() => setConfirmSubmit(false)}>{t("action.cancel")}</Button>
            <Button onClick={() => void finish("manual")} className="bg-[#352078] text-white hover:bg-[#2b1a63]">
              <Send className="size-4" /> {t("exam.student.submit")}
            </Button>
          </div>
        </Overlay>
      )}

      {/* ─── Đã thoát toàn màn hình: hỏi lại, đếm ngược rồi nộp ─────────── */}
      {exitCountdown !== null && !finishing && (
        <Overlay tone="danger">
          <div className="flex items-center gap-2 text-red-700 dark:text-red-300">
            <ShieldAlert className="size-6" />
            <h2 className="text-lg font-bold">{t("exam.student.exitTitle")}</h2>
          </div>
          <p className="text-sm">{t("exam.student.exitDesc", { seconds: exitCountdown })}</p>
          <div className="flex flex-wrap justify-end gap-2">
            <Button variant="outline" onClick={() => void finish("fullscreen_exit")}>
              <Send className="size-4" /> {t("exam.student.exitAndSubmit")}
            </Button>
            <Button
              autoFocus
              onClick={() => {
                void returnToFullscreen().then((ok) => {
                  if (!ok) toast.error(t("exam.student.fullscreenDenied"));
                });
              }}
              className="bg-[#352078] text-white hover:bg-[#2b1a63]"
            >
              <Maximize className="size-4" /> {t("exam.student.backToExam")}
            </Button>
          </div>
        </Overlay>
      )}

      {finishing && (
        <Overlay>
          <p className="flex items-center gap-2 text-sm font-medium">
            <Loader2 className="size-4 animate-spin" /> {t("exam.student.submitting")}
          </p>
        </Overlay>
      )}
    </div>
  );
}

function Overlay({ children, tone }: { children: React.ReactNode; tone?: "danger" }) {
  return (
    <div className="fixed inset-0 z-[110] flex items-center justify-center bg-black/50 p-4">
      <div
        role="alertdialog"
        aria-modal="true"
        className={cn(
          "w-full max-w-md space-y-4 rounded-xl bg-card p-5 shadow-xl",
          tone === "danger" && "border-2 border-red-500",
        )}
      >
        {children}
      </div>
    </div>
  );
}
