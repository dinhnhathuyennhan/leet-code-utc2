"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft, Clock, TriangleAlert } from "lucide-react";

import { ProblemWorkspace, ProblemWorkspaceSkeleton } from "@/components/student/problem-workspace";
import { useBreadcrumbLabel } from "@/components/shared/breadcrumb-context";
import { EmptyState, ErrorState } from "@/components/shared/page-state";
import { ProblemTagBadges } from "@/components/shared/problem-tags";
import { Badge } from "@/components/ui/badge";
import { formatDeadline } from "@/lib/helpers/datetime";
import { useLocale } from "@/lib/i18n";
import {
  useCourseWithProblem,
  useProblemDetail,
  useRunCode,
  useSubmitAssignment,
} from "@/lib/hooks/use-submissions";

/**
 * Trang chi tiết bài tập của sinh viên: tải lớp và đề, còn soạn code, nộp bài và
 * theo dõi kết quả chấm nằm ở `ProblemWorkspace`.
 */
export default function StudentAssignmentDetailPage() {
  const { id, assignmentId } = useParams<{ id: string; assignmentId: string }>();
  const courseId = Array.isArray(id) ? id[0] : id;
  const problemId = Number(assignmentId);

  const courseQuery = useCourseWithProblem(courseId, assignmentId);
  const lessonId = courseQuery.data?.session?.id;
  const problemQuery = useProblemDetail({ course: courseId, lessonId, problemId });

  const submitMutation = useSubmitAssignment(courseId, lessonId, problemId);
  const runMutation = useRunCode(courseId, lessonId, problemId);
  const { t } = useLocale();

  useBreadcrumbLabel(problemQuery.data?.title ?? "nav.assignments");

  if (courseQuery.isPending) return <ProblemWorkspaceSkeleton />;

  // Chỉ báo lỗi khi chưa có dữ liệu: tải lại ngầm bị lỗi mà gỡ trang thì mất code đang soạn.
  if (courseQuery.error && !courseQuery.data) {
    return <ErrorState error={courseQuery.error} onRetry={() => void courseQuery.refetch()} />;
  }

  // Không tìm thấy buổi học chứa bài này -> báo rõ ràng thay vì treo ở skeleton
  // (problemQuery bị disable khi thiếu lessonId nên isPending sẽ không bao giờ hết).
  if (!courseQuery.data?.session) {
    return (
      <EmptyState
        icon={TriangleAlert}
        title={t("student.assignment.notFound")}
        description={t("student.assignment.notFoundDesc")}
      />
    );
  }

  if (problemQuery.isPending) return <ProblemWorkspaceSkeleton />;

  if (problemQuery.error && !problemQuery.data) {
    return <ErrorState error={problemQuery.error} onRetry={() => void problemQuery.refetch()} />;
  }

  const course = courseQuery.data?.course;
  const problem = problemQuery.data;
  const session = courseQuery.data?.session;

  if (!course || !problem) {
    return (
      <EmptyState
        icon={TriangleAlert}
        title={t("student.assignment.notFound")}
        description={t("student.assignment.notFoundDesc2")}
      />
    );
  }

  return (
    <ProblemWorkspace
      problem={problem}
      onRun={runMutation.mutateAsync}
      onSubmit={submitMutation.mutateAsync}
      header={({ languageLabel }) => (
        <header className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <Link
              href={`/student/classes/${encodeURIComponent(courseId)}`}
              className="inline-flex items-center gap-1 text-sm text-indigo-700 hover:underline"
            >
              <ArrowLeft className="size-4" /> {t("student.assignment.backToClass")}
            </Link>
            <h1 className="mt-2 text-2xl font-bold">
              {problem.code ?? `${t("history.problemFallback")} ${problem.id}`}: {problem.title}
            </h1>
            <p className="mt-1 text-sm text-muted-foreground">{course.name}</p>
            <ProblemTagBadges tags={problem.tags} className="mt-2" />
          </div>
          <div className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
            <Badge className="bg-indigo-50 text-indigo-700 dark:bg-indigo-500/15 dark:text-indigo-300">
              {languageLabel}
            </Badge>
            <span className="inline-flex items-center gap-1">
              <Clock className="size-4" />
              {t("student.assignment.due")} {session?.deadline ? formatDeadline(session.deadline) : "—"}
            </span>
          </div>
        </header>
      )}
    />
  );
}
