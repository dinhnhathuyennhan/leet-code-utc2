"use client";

import Link from "next/link";
import { ClipboardCheck } from "lucide-react";

import { EmptyState, ErrorState } from "@/components/shared/page-state";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { formatDateTime } from "@/lib/helpers/datetime";
import { useStudentExams } from "@/lib/hooks/use-exams";
import { useLocale } from "@/lib/i18n";
import { ExamStatusBadge, formatScore } from "./exam-shared";

/** Tab "Bài kiểm tra" trong trang lớp học của sinh viên. */
export function StudentExamList({ courseId, enabled = true }: { courseId: string; enabled?: boolean }) {
  const { t } = useLocale();
  const query = useStudentExams(courseId, enabled);

  if (query.isPending) return <Skeleton className="h-40 w-full rounded-xl" />;
  if (query.error) return <ErrorState error={query.error} onRetry={() => void query.refetch()} />;
  if (!query.data?.length) {
    return <EmptyState icon={ClipboardCheck} title={t("exam.empty")} description={t("exam.student.emptyDesc")} />;
  }

  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[720px] text-sm">
        <thead>
          <tr className="border-b text-left text-muted-foreground">
            <th className="py-2">{t("exam.col.title")}</th>
            <th className="py-2">{t("exam.field.window")}</th>
            <th className="py-2">{t("exam.field.duration")}</th>
            <th className="py-2">{t("exam.col.attempts")}</th>
            <th className="py-2">{t("exam.col.best")}</th>
            <th className="py-2">{t("exam.col.status")}</th>
            <th className="py-2" />
          </tr>
        </thead>
        <tbody>
          {query.data.map((exam) => (
            <tr key={exam.exam_id} className="border-b">
              <td className="py-3 font-semibold">{exam.title}</td>
              <td className="py-3">{formatDateTime(exam.open_at)} → {formatDateTime(exam.close_at)}</td>
              <td className="py-3">{t("exam.minutes", { n: exam.duration_minutes })}</td>
              <td className="py-3">{exam.attempts_used}/{exam.attempts_allowed}</td>
              <td className="py-3 font-semibold">{formatScore(exam.best_score)}</td>
              <td className="py-3"><ExamStatusBadge status={exam.status} /></td>
              <td className="py-3 text-right">
                <Button asChild size="sm" variant="outline">
                  <Link href={`/student/classes/${encodeURIComponent(courseId)}/exams/${exam.exam_id}`}>
                    {t("exam.student.open")}
                  </Link>
                </Button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
