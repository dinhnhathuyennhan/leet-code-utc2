"use client";

import Link from "next/link";
import { useState, type ReactNode } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { ArrowLeft } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { ErrorState } from "@/components/shared/page-state";
import { ApiError } from "@/lib/api/error";
import { getErrorMessage } from "@/lib/helpers/error-message";
import {
  getAdminBankProblem,
  updateAdminBankProblem,
  deleteAdminBankProblem,
} from "@/lib/api/endpoints/admin-management";
import { adminKeys } from "@/lib/hooks/use-admin";
import { adminRoadmapKeys } from "@/lib/hooks/use-admin-roadmap";
import type { AdminProblem, AdminProblemPayload } from "@/lib/types/admin";
import { sameSignature } from "@/components/shared/problem-signature-editor";
import { ProblemLanguageBadges, ProblemTagBadges } from "@/components/shared/problem-tags";
import { AdminProblemEditor } from "./admin-problem-editor";
import { AdminProblemTestcases } from "./admin-problem-testcases";
import { AdminProblemPreview } from "./admin-problem-preview";
import { ProblemPracticeCard } from "./roadmap/problem-practice-card";
import {
  AdminConfirm,
  AdminHeading,
  AdminLoading,
  ADMIN_PRIMARY,
  ADMIN_SELECT,
} from "./admin-ui";
import { useLocale } from "@/lib/i18n";

function changedFields(
  problem: AdminProblem,
  payload: AdminProblemPayload,
): Partial<AdminProblemPayload> {
  const existingTests = problem.testcases.map(
    ({ input, expected_output, is_sample }) => ({
      input,
      expected_output,
      is_sample,
    }),
  );
  return {
    ...(payload.title !== problem.title && { title: payload.title }),
    ...(payload.report !== problem.code && { report: payload.report }),
    ...(payload.description !== problem.description && {
      description: payload.description,
    }),
    ...(payload.constraints !== problem.constraints && {
      constraints: payload.constraints,
    }),
    ...(payload.level !== problem.level && { level: payload.level }),
    ...(payload.time_limit_seconds !== problem.time_limit_seconds && {
      time_limit_seconds: payload.time_limit_seconds,
    }),
    ...(payload.hint !== problem.hint && { hint: payload.hint }),
    ...(payload.complexity !== problem.complexity && {
      complexity: payload.complexity,
    }),
    ...(new Date(payload.start_datetime).getTime() !==
      new Date(problem.start_datetime).getTime() && {
      start_datetime: payload.start_datetime,
    }),
    ...(new Date(payload.end_datetime).getTime() !==
      new Date(problem.end_datetime).getTime() && {
      end_datetime: payload.end_datetime,
    }),
    ...(!sameSignature(payload.signature, problem.signature) && {
      signature: payload.signature,
    }),
    ...(JSON.stringify(payload.tags) !==
      JSON.stringify(problem.tags.map((tag) => tag.slug)) && {
      tags: payload.tags,
    }),
    ...(JSON.stringify(payload.testcases) !== JSON.stringify(existingTests) && {
      testcases: payload.testcases,
    }),
  };
}

function problemPreviewKey(problem: AdminProblem): string {
  const gradingData = JSON.stringify([
    problem.id,
    problem.signature,
    problem.time_limit_seconds,
    problem.testcases.map(({ input, expected_output, is_sample }) => [
      input,
      expected_output,
      is_sample,
    ]),
  ]);
  let hash = 2166136261;
  for (let index = 0; index < gradingData.length; index++) {
    hash = Math.imul(hash ^ gradingData.charCodeAt(index), 16777619);
  }
  return `${problem.id}-${gradingData.length}-${(hash >>> 0).toString(36)}`;
}

function LegacyProblemEditor({
  problem,
  onSave,
  onUnchanged,
}: {
  problem: AdminProblem;
  onSave: (data: Partial<AdminProblemPayload>) => Promise<void>;
  /** Bấm lưu khi không có gì thay đổi. */
  onUnchanged: () => void;
}) {
  const { t } = useLocale();
  const [title, setTitle] = useState(problem.title);
  const [report, setReport] = useState(problem.code ?? "");
  const [description, setDescription] = useState(problem.description);
  const [constraints, setConstraints] = useState(problem.constraints);
  const [level, setLevel] = useState(problem.level);
  const [hint, setHint] = useState(problem.hint ?? "");
  const [complexity, setComplexity] = useState(problem.complexity ?? "");
  const [busy, setBusy] = useState(false);
  async function submit(event: React.FormEvent) {
    event.preventDefault();
    const data: Partial<AdminProblemPayload> = {
      ...(title.trim() !== problem.title && { title: title.trim() }),
      ...((report.trim() || null) !== problem.code && {
        report: report.trim() || null,
      }),
      ...(description !== problem.description && { description }),
      ...(constraints !== problem.constraints && { constraints }),
      ...(level !== problem.level && {
        level: level as AdminProblemPayload["level"],
      }),
      ...((hint.trim() || null) !== problem.hint && {
        hint: hint.trim() || null,
      }),
      ...((complexity.trim() || null) !== problem.complexity && {
        complexity: complexity.trim() || null,
      }),
    };
    if (!Object.keys(data).length) {
      onUnchanged();
      toast.info(t("admin.adminBankProblemDetail.noChanges"));
      return;
    }
    setBusy(true);
    try {
      await onSave(data);
    } catch (error) {
      toast.error(getErrorMessage(error));
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="space-y-5 rounded-2xl border bg-card p-4 shadow-sm sm:p-6">
      <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-800">
        {t("admin.adminBankProblemDetail.legacy1")}
        {" "}{t("admin.adminBankProblemDetail.legacy2")} <code>signature</code>{t("admin.adminBankProblemDetail.legacy3")}
        {" "}{t("admin.adminBankProblemDetail.legacy4")}
      </p>
      <form onSubmit={(event) => void submit(event)} className="space-y-4">
        <fieldset disabled={busy} className="space-y-4">
          <label className="block space-y-2 text-sm font-medium">
            {t("admin.adminBankProblemDetail.name")}
            <Input
              value={title}
              onChange={(event) => setTitle(event.target.value)}
              required
              maxLength={255}
            />
          </label>
          <label className="block space-y-2 text-sm font-medium">
            {t("admin.adminProblemEditor.codeOptional")}
            <Input
              value={report}
              onChange={(event) => setReport(event.target.value)}
              maxLength={255}
            />
          </label>
          <label className="block space-y-2 text-sm font-medium">
            {t("admin.adminBankProblemDetail.description")}
            <Textarea
              value={description}
              onChange={(event) => setDescription(event.target.value)}
              rows={5}
            />
          </label>
          <label className="block space-y-2 text-sm font-medium">
            {t("student.assignment.section.constraints")}
            <Textarea
              value={constraints}
              onChange={(event) => setConstraints(event.target.value)}
              rows={3}
            />
          </label>
          <label className="block space-y-2 text-sm font-medium">
            {t("admin.adminBankProblemDetail.difficulty")}
            <select
              value={level}
              onChange={(event) => setLevel(event.target.value)}
              className={`${ADMIN_SELECT} w-full`}
            >
              <option value="easy">{t("level.easy")}</option>
              <option value="medium">{t("level.medium")}</option>
              <option value="hard">{t("level.hard")}</option>
            </select>
          </label>
          <label className="block space-y-2 text-sm font-medium">
            {t("student.assignment.section.hint")}
            <Textarea
              value={hint}
              onChange={(event) => setHint(event.target.value)}
            />
          </label>
          <label className="block space-y-2 text-sm font-medium">
            {t("teacher.sessionsProblems.complexity")}
            <Input
              value={complexity}
              onChange={(event) => setComplexity(event.target.value)}
            />
          </label>
        </fieldset>
        <Button type="submit" disabled={busy} className={ADMIN_PRIMARY}>
          {busy ? t("action.saving") : t("admin.adminBankProblemDetail.saveContent")}
        </Button>
      </form>
    </section>
  );
}

/**
 * Giữ nguyên form trong lúc Admin đang sửa, kể cả khi bài được tải lại (bật/tắt luyện tập, sửa testcase...).
 *
 * Chưa đụng vào form thì form dựng lại theo dữ liệu mới. Đã đụng vào thì `baseline` là bài tại lúc bắt đầu
 * sửa: phải so thay đổi với bản này, nếu so với bản mới thì field cũ trong form sẽ bị gửi lên và ghi đè.
 * Tính cả focus và click vì tag và chữ ký sửa bằng nút, không phát sinh sự kiện `change`.
 */
function KeepDraft({
  problem,
  version,
  children,
}: {
  problem: AdminProblem;
  version: number;
  children: (baseline: AdminProblem, key: number, release: () => void) => ReactNode;
}) {
  const [held, setHeld] = useState<{ problem: AdminProblem; version: number } | null>(null);
  const hold = () => setHeld((current) => current ?? { problem, version });
  const baseline = held ?? { problem, version };
  return (
    <div onFocusCapture={hold} onChangeCapture={hold} onClickCapture={hold}>
      {children(baseline.problem, baseline.version, () => setHeld(null))}
    </div>
  );
}

export function AdminBankProblemDetail({ id }: { id: number }) {
  const { t } = useLocale();
  const client = useQueryClient();
  const router = useRouter();
  const detailKey = [...adminKeys.problems, "detail", id];
  // Dùng ngay bài server vừa trả về, để lần tải lại chậm hoặc lỗi không làm form hiện nội dung cũ.
  const showSaved = (saved: AdminProblem) => client.setQueryData(detailKey, saved);
  // Lộ trình hiện tên, mức độ và số testcase của bài nên phải làm mới cùng.
  const refresh = () =>
    Promise.all([
      client.invalidateQueries({ queryKey: adminKeys.problems }),
      client.invalidateQueries({ queryKey: adminRoadmapKeys.all }),
    ]);
  const query = useQuery({
    queryKey: detailKey,
    queryFn: () => getAdminBankProblem(id),
    retry: (count, error) =>
      !(error instanceof ApiError && [403, 404].includes(error.status)) &&
      count < 3,
  });
  if (query.isPending) return <AdminLoading />;
  // Tải lại ngầm bị lỗi thì vẫn giữ trang, nếu không nội dung đang sửa sẽ mất.
  if (!query.data)
    return (
      <ErrorState error={query.error} onRetry={() => void query.refetch()} />
    );
  const problem = query.data;
  const attached = problem.lesson_id !== null && problem.course_id !== null;
  const legacy = problem.signature === null;
  const lessonId = String(problem.lesson_id);
  const courseId = problem.course_id ?? "";
  return (
    <div className="space-y-6">
      <Link
        href="/admin/problem-bank"
        className="inline-flex items-center gap-2 text-sm text-indigo-700 dark:text-indigo-300"
      >
        <ArrowLeft className="size-4" />
        {t("teacher.teacherBankProblemDetail.back")}
      </Link>
      <AdminHeading
        title={problem.title}
        description={
          attached
            ? t("admin.adminBankProblemDetail.copyTitle", { id, courseId, lessonId })
            : t("admin.adminBankProblemDetail.sourceTitle", { id })
        }
        actions={
          <>
            {attached && (
              <Button asChild variant="outline">
                <Link
                  href={`/admin/courses/${encodeURIComponent(courseId)}/sessions/${lessonId}`}
                >
                  {t("admin.adminBankProblemDetail.viewSession")}
                </Link>
              </Button>
            )}
            {!attached && (
              <AdminConfirm
                label={t("admin.adminBankProblemDetail.delete")}
                title={t("admin.adminBankProblemDetail.deleteTitle")}
                description={t("admin.adminBankProblemDetail.deleteDesc")}
                onConfirm={async () => {
                  await deleteAdminBankProblem(id);
                  await client.invalidateQueries({ queryKey: adminKeys.all });
                  toast.success(t("teacher.sessionProblemEditor.deleted"));
                  router.push("/admin/problem-bank");
                }}
              />
            )}
          </>
        }
      />
      <section className="space-y-2 rounded-2xl border bg-card p-4 shadow-sm sm:p-6">
        <h2 className="font-semibold">{t("admin.adminProblemEditor.statement")}</h2>
        <p className="whitespace-pre-wrap text-sm leading-6">
          {problem.description}
        </p>
        {problem.constraints && (
          <>
            <h3 className="pt-2 text-sm font-semibold">{t("student.assignment.section.constraints")}</h3>
            <p className="whitespace-pre-wrap text-sm">{problem.constraints}</p>
          </>
        )}
        <p className="text-xs text-muted-foreground">
          {problem.total_number_testcase} testcase · {problem.level} {t("admin.adminBankProblemDetail.limitSep")}{" "}
          {problem.time_limit_seconds} {t("admin.adminBankProblemDetail.seconds")}
        </p>
        <div className="flex flex-wrap items-center gap-2">
          <ProblemLanguageBadges languages={problem.supported_languages} />
          <ProblemTagBadges tags={problem.tags} />
        </div>
      </section>
      {attached ? (
        <p className="rounded-xl border border-dashed bg-muted/40 p-4 text-sm text-muted-foreground">
          {t("admin.adminBankProblemDetail.copyNote1")}
          {" "}{t("admin.adminBankProblemDetail.copyNote2")}
        </p>
      ) : (
        <>
          <ProblemPracticeCard problem={problem} onUpdated={showSaved} />
          <KeepDraft problem={problem} version={query.dataUpdatedAt}>
            {(baseline, key, release) =>
              legacy ? (
                <LegacyProblemEditor
                  key={`legacy-editor-${key}`}
                  problem={baseline}
                  onUnchanged={release}
                  onSave={async (data) => {
                    showSaved(await updateAdminBankProblem(id, data));
                    release();
                    void refresh();
                    toast.success(t("admin.adminBankProblemDetail.contentSaved"));
                  }}
                />
              ) : (
                <section className="rounded-2xl border bg-card p-4 shadow-sm sm:p-6">
                  <AdminProblemEditor
                    key={`problem-editor-${key}`}
                    problem={baseline}
                    hideTestcases
                    onSave={async (payload) => {
                      const changes = changedFields(baseline, payload);
                      if (!Object.keys(changes).length) {
                        release();
                        toast.info(t("admin.adminBankProblemDetail.noChanges"));
                        return;
                      }
                      showSaved(await updateAdminBankProblem(id, changes));
                      release();
                      void refresh();
                      toast.success(t("admin.adminBankProblemDetail.saved"));
                    }}
                  />
                </section>
              )
            }
          </KeepDraft>
        </>
      )}
      {!attached && (
        <AdminProblemTestcases
          problem={problem}
          onChanged={async () => {
            await refresh();
          }}
        />
      )}
      <AdminProblemPreview key={problemPreviewKey(problem)} problem={problem} />
    </div>
  );
}
