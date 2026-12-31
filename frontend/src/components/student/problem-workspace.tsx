"use client";

import { useMemo, useState, type ReactNode } from "react";
import { useMutation } from "@tanstack/react-query";
import { Clock, FileCode2, FlaskConical, PlayCircle, Send } from "lucide-react";
import { toast } from "sonner";

import { AiReviewSection } from "@/components/student/ai-review-panel";
import { CheckAnswerPanel } from "@/components/student/check-answer-panel";
import { CodeEditor } from "@/components/student/code-editor";
import { GradingResultPanel } from "@/components/student/grading-result-panel";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { RunCodeResponse } from "@/lib/api/endpoints/submissions";
import { getErrorMessage } from "@/lib/helpers/error-message";
import { findLanguageOption } from "@/lib/helpers/languages";
import { isGradingStatus } from "@/lib/helpers/submission-status";
import { useSubmissionResult } from "@/lib/hooks/use-submissions";
import { useLocale, type TranslationKey } from "@/lib/i18n";
import type { SubmissionResult, SubmitCodePayload } from "@/lib/types/submission";

const LEVEL_KEYS: Record<string, TranslationKey> = {
  easy: "level.easy",
  medium: "level.medium",
  hard: "level.hard",
};

/** Giá trị JSON hiển thị đúng dạng, vd `[]` thay vì chuỗi rỗng; chuỗi của đề cũ giữ nguyên. */
function formatSampleValue(value: unknown): string {
  return typeof value === "string" ? value : JSON.stringify(value);
}

/** Phần của đề mà khung làm bài cần; đề trên lớp và đề luyện tập đều khớp. */
export interface WorkspaceProblem {
  id: number;
  description: string;
  constraints: string;
  level: string;
  hint: string | null;
  time_limit_seconds: number;
  total_number_testcase: number;
  starter_codes: Record<string, string>;
  /** Rỗng: đề cũ chưa có chữ ký, khoá chạy thử và nộp. */
  supported_languages: string[];
  testcases: { id: number; input: unknown; expected_output: unknown; is_sample: boolean }[];
}

export interface ProblemWorkspaceProps {
  problem: WorkspaceProblem;
  /** Phần đầu trang; nhận tên ngôn ngữ đang chọn vì khung làm bài giữ lựa chọn này. */
  header: (context: { languageLabel: string }) => ReactNode;
  /** Chạy thử với testcase mẫu. Reject thì khung làm bài tự báo lỗi. */
  onRun: (payload: SubmitCodePayload) => Promise<RunCodeResponse>;
  /** Nộp bài. Khung làm bài tự theo dõi kết quả theo `submission_id`. */
  onSubmit: (payload: SubmitCodePayload) => Promise<{ submission_id: number; status: string }>;
  /** Che gợi ý tới khi sinh viên bấm mở. */
  collapseHint?: boolean;
  /** Nội dung thêm ở cuối khung đề, vd độ phức tạp sau khi đã giải. */
  statementExtra?: ReactNode;
  /** Nội dung thêm ngay dưới kết quả chấm, vd nút chấm lại. Gọi cả khi bài đang chấm. */
  renderResultActions?: (result: SubmissionResult) => ReactNode;
}

/**
 * Khung làm bài dùng chung: đề, ô soạn code, chạy thử, nộp và kết quả chấm.
 *
 * Tự giữ code, ngôn ngữ và bài đang chờ chấm. Đề tải lại (cùng `id`) thì giữ nguyên
 * các trạng thái này; đổi sang bài khác thì làm lại từ đầu. Trang gọi không nên gỡ
 * khung này khi tải lại đề bị lỗi, vì code đang soạn sẽ mất.
 */
export function ProblemWorkspace(props: ProblemWorkspaceProps) {
  return <Workspace key={props.problem.id} {...props} />;
}

function Workspace({
  problem,
  header,
  onRun,
  onSubmit,
  collapseHint = false,
  statementExtra,
  renderResultActions,
}: ProblemWorkspaceProps) {
  const { t } = useLocale();
  const [language, setLanguage] = useState("python");
  const [code, setCode] = useState(problem.starter_codes[language] ?? "");
  const [hintOpen, setHintOpen] = useState(false);
  /** Id bài vừa nộp — dùng để poll kết quả chấm nền. */
  const [submittedId, setSubmittedId] = useState<number | null>(null);
  /** Kết quả lần "Chạy thử" gần nhất (null = chưa chạy). */
  const [checkResult, setCheckResult] = useState<RunCodeResponse | null>(null);

  const submitMutation = useMutation({ mutationFn: (payload: SubmitCodePayload) => onSubmit(payload) });
  const runMutation = useMutation({ mutationFn: (payload: SubmitCodePayload) => onRun(payload) });
  const resultQuery = useSubmissionResult(submittedId ?? undefined);

  const sample = useMemo(
    () => problem.testcases.filter((testcase) => testcase.is_sample),
    [problem.testcases],
  );

  // Backend chấm nền nên sau khi nộp vẫn đang ở pending/processing.
  const isGrading =
    submitMutation.isPending || (submittedId !== null && isGradingStatus(resultQuery.data?.status));

  function handleSubmit() {
    if (!code.trim()) {
      toast.error(t("student.assignment.emptySource"));
      return;
    }
    submitMutation.mutate(
      { code, language },
      {
        onSuccess: (data) => {
          setSubmittedId(data.submission_id);
          // Kết quả chạy thử nằm trên kết quả nộp: xoá đi, kể cả lượt chạy thử chưa xong.
          setCheckResult(null);
          runMutation.reset();
          toast.success(t("student.assignment.toastSubmitted"));
        },
        onError: (error) => {
          toast.error(getErrorMessage(error));
        },
      },
    );
  }

  /**
   * "Chạy thử": chạy code với testcase MẪU (`POST .../run`).
   * Không tạo bài nộp và không ảnh hưởng điểm — chỉ để sinh viên tự soát.
   */
  function handleCheckAnswer() {
    if (!code.trim()) {
      toast.error(t("student.assignment.emptySource"));
      return;
    }
    runMutation.mutate(
      { code, language },
      {
        onSuccess: (data) => {
          setCheckResult(data);
        },
        onError: (error) => {
          setCheckResult(null);
          toast.error(getErrorMessage(error));
        },
      },
    );
  }

  const languageLabel = findLanguageOption(language)?.label ?? language;
  // Đề cũ chưa có chữ ký: backend trả 409 khi chạy/nộp, cần giảng viên import lại.
  const legacy = problem.supported_languages.length === 0;

  return (
    <div className="space-y-5">
      {header({ languageLabel })}

      {/* ─── Stats ─────────────────────────────────────────────────────── */}
      <div className="grid gap-4 sm:grid-cols-4">
        <Stat
          icon={<Clock />}
          label={t("student.assignment.stat.runtime")}
          value={`${problem.time_limit_seconds}s`}
        />
        <Stat
          icon={<FlaskConical />}
          label={t("student.assignment.stat.testcases")}
          value={String(problem.total_number_testcase)}
        />
        <Stat icon={<FileCode2 />} label={t("student.assignment.stat.level")} value={LEVEL_KEYS[problem.level] ? t(LEVEL_KEYS[problem.level]) : problem.level} />
        <Stat icon={<FileCode2 />} label={t("student.assignment.stat.language")} value={languageLabel} />
      </div>

      {/* ─── Đề bài + Editor: hai khung ngang nhau, cao bằng nhau ─────────
          Đề dài thì chỉ khung đề cuộn, trang và khung code đứng yên. */}
      <div className="grid gap-5 lg:h-[calc(100vh-14rem)] lg:min-h-[600px] lg:grid-cols-2">
        <article
          aria-label={t("student.assignment.section.statement")}
          className="max-h-[70vh] min-h-0 space-y-5 overflow-y-auto rounded-2xl border bg-card p-6 lg:max-h-none"
        >
          <Section title={t("student.assignment.section.statement")}>
            <p className="whitespace-pre-wrap text-sm leading-7">{problem.description}</p>
          </Section>

          <Section title={t("student.assignment.section.constraints")}>
            <pre className="whitespace-pre-wrap rounded-lg bg-indigo-50 p-4 text-sm dark:bg-indigo-500/10">
              {problem.constraints || "—"}
            </pre>
          </Section>

          {problem.hint && (
            <Section title={t("student.assignment.section.hint")}>
              {collapseHint && (
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  aria-expanded={hintOpen}
                  onClick={() => setHintOpen((open) => !open)}
                >
                  {t(hintOpen ? "practice.hint.hide" : "practice.hint.show")}
                </Button>
              )}
              {(!collapseHint || hintOpen) && (
                <p className="whitespace-pre-wrap text-sm">{problem.hint}</p>
              )}
            </Section>
          )}

          <Section title={t("student.assignment.section.samples")}>
            {sample.length ? (
              <div className="space-y-3">
                {sample.map((testcase, index) => (
                  <div key={testcase.id} className="rounded-lg border bg-indigo-50/60 p-3 text-sm dark:bg-indigo-500/10">
                    <strong>Test #{index + 1}</strong>
                    <pre className="mt-2 whitespace-pre-wrap">
                      {t("student.assignment.sampleInput")}: {formatSampleValue(testcase.input)}
                      {"\n"}
                      {t("student.assignment.sampleOutput")}: {formatSampleValue(testcase.expected_output)}
                    </pre>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-sm text-muted-foreground">{t("student.assignment.noSamples")}</p>
            )}
          </Section>

          {statementExtra}
        </article>

        <div className="h-[560px] min-h-0 lg:h-full">
          <CodeEditor
            value={code}
            onChange={setCode}
            starterCodes={problem.starter_codes}
            language={language}
            onLanguageChange={setLanguage}
            supportedLanguages={problem.supported_languages}
            disabled={isGrading || legacy}
          />
        </div>
      </div>

      {legacy && (
        <p role="alert" className="rounded-lg bg-amber-50 p-3 text-sm text-amber-800 dark:bg-amber-500/10 dark:text-amber-200">
          {t("student.assignment.legacyProblem")}
        </p>
      )}

      <div className="flex flex-wrap items-center justify-end gap-3">
        {isGrading && (
          <p className="text-xs text-muted-foreground">
            {t("student.assignment.gradingWait")}
          </p>
        )}
        {/* "Chạy thử": chạy testcase mẫu, không tạo bài nộp. */}
        <Button
          size="lg"
          variant="outline"
          onClick={handleCheckAnswer}
          disabled={isGrading || legacy || runMutation.isPending}
          className="font-semibold"
        >
          <PlayCircle className="size-4" />
          {runMutation.isPending
            ? t("student.assignment.checking")
            : t("student.assignment.checkAnswer")}
        </Button>
        <Button
          size="lg"
          onClick={handleSubmit}
          disabled={isGrading || legacy}
          className="bg-[#352078] font-semibold text-white hover:bg-[#2b1a63]"
        >
          <Send className="size-4" />
          {submitMutation.isPending ? t("student.assignment.submitting") : t("student.assignment.submit")}
        </Button>
      </div>

      {/* ─── Kết quả chạy thử (testcase mẫu) ───────────────── */}
      {checkResult && (
        <section className="space-y-3">
          <CheckAnswerPanel result={checkResult} />
        </section>
      )}

      {/* ─── Kết quả chấm ──────────────────────────────────────────────── */}
      {submittedId !== null && resultQuery.data && (
        <section className="space-y-3">
          <h2 className="text-lg font-bold text-[#2f226b] dark:text-indigo-300">{t("student.assignment.resultTitle")}</h2>
          <GradingResultPanel
            submission={resultQuery.data}
          />
          {renderResultActions?.(resultQuery.data)}
          {/* Chỉ hiện khi lần nộp này pass hết testcase. `key` theo id bài nộp
              để nộp lại thì review của lần trước bị xoá. */}
          <AiReviewSection
            key={submittedId}
            submission={{ ...resultQuery.data, id: submittedId }}
          />
        </section>
      )}
    </div>
  );
}

/* ─── Helpers ─────────────────────────────────────────────────────────────── */

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="space-y-2">
      <h2 className="font-bold text-[#2f226b] dark:text-indigo-300">{title}</h2>
      {children}
    </section>
  );
}

function Stat({ icon, label, value }: { icon: React.ReactNode; label: string; value: string }) {
  return (
    <div className="rounded-xl border bg-card p-4">
      <div className="flex items-center gap-2 text-indigo-700 dark:text-indigo-300">
        {icon}
        <span className="text-xs text-muted-foreground">{label}</span>
      </div>
      <strong className="mt-2 block">{value}</strong>
    </div>
  );
}

/** Khung chờ khi đang tải đề. */
export function ProblemWorkspaceSkeleton() {
  return (
    <div className="space-y-5">
      <Skeleton className="h-16 w-full rounded-xl" />
      <div className="grid gap-4 sm:grid-cols-4">
        {[1, 2, 3, 4].map((item) => (
          <Skeleton key={item} className="h-24 rounded-xl" />
        ))}
      </div>
      <Skeleton className="h-[600px] w-full rounded-2xl" />
    </div>
  );
}
