"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ChevronRight, ClipboardCheck, Plus } from "lucide-react";

import { ExamStatusBadge } from "@/components/student/exam/exam-shared";
import { EmptyState, ErrorState } from "@/components/shared/page-state";
import { Button, buttonVariants } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { formatDateTime } from "@/lib/helpers/datetime";
import { useExams } from "@/lib/hooks/use-exams";
import { useLocale } from "@/lib/i18n";
import { ExamFormDialog } from "./exam-form-dialog";

/**
 * Tab "Bài kiểm tra" trong trang lớp học. `readOnly` (Admin) ẩn nút tạo nhưng vẫn mở được
 * trang chi tiết; `basePath` là đường dẫn tới danh sách bài kiểm tra của lớp theo vai trò.
 */
export function ExamList({
  courseId,
  enabled = true,
  readOnly = false,
  basePath,
}: {
  courseId: string;
  enabled?: boolean;
  readOnly?: boolean;
  basePath?: string;
}) {
  const { t } = useLocale();
  const router = useRouter();
  const query = useExams(courseId, enabled);
  const [creating, setCreating] = useState(false);
  const base = basePath ?? `/teacher/courses/${encodeURIComponent(courseId)}/exams`;

  return (
    <section className="space-y-4">
      {!readOnly && (
        <div className="flex justify-end">
          <Button onClick={() => setCreating(true)} className="bg-[#2f226b] text-white">
            <Plus className="size-4" /> {t("exam.teacher.create")}
          </Button>
        </div>
      )}
      {query.isPending ? (
        <Skeleton className="h-40 w-full rounded-xl" />
      ) : query.error ? (
        <ErrorState error={query.error} onRetry={() => void query.refetch()} />
      ) : !query.data?.length ? (
        <EmptyState icon={ClipboardCheck} title={t("exam.empty")} description={t("exam.teacher.emptyDesc")} />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[760px] text-sm">
            <thead>
              <tr className="border-b text-left text-muted-foreground">
                <th className="py-2">{t("exam.col.title")}</th>
                <th className="py-2">{t("exam.field.window")}</th>
                <th className="py-2">{t("exam.field.duration")}</th>
                <th className="py-2">{t("exam.field.maxAttempts")}</th>
                <th className="py-2">{t("exam.col.problems")}</th>
                <th className="py-2">{t("exam.col.startedAttempts")}</th>
                <th className="py-2">{t("exam.col.status")}</th>
                <th className="py-2" />
              </tr>
            </thead>
            <tbody>
              {query.data.map((exam) => (
                <tr
                  key={exam.exam_id}
                  // Bấm vào cả dòng để mở chi tiết (link ở tiêu đề vẫn giữ cho bàn phím, mở tab mới)
                  onClick={() => router.push(`${base}/${exam.exam_id}`)}
                  className="cursor-pointer border-b hover:bg-muted/50"
                >
                  <td className="py-3 font-semibold">
                    <Link href={`${base}/${exam.exam_id}`} onClick={(event) => event.stopPropagation()} className="text-indigo-700 hover:underline">{exam.title}</Link>
                  </td>
                  <td className="py-3">{formatDateTime(exam.open_at)} → {formatDateTime(exam.close_at)}</td>
                  <td className="py-3">{t("exam.minutes", { n: exam.duration_minutes })}</td>
                  <td className="py-3">{exam.max_attempts}</td>
                  <td className="py-3">{exam.problem_count}</td>
                  <td className="py-3">{exam.attempt_count}</td>
                  <td className="py-3"><ExamStatusBadge status={exam.status} /></td>
                  <td className="py-3 text-right">
                      <Link
                        href={`${base}/${exam.exam_id}`}
                        onClick={(event) => event.stopPropagation()}
                        className={buttonVariants({ variant: "outline", size: "sm" })}
                      >
                        {t("exam.teacher.viewDetail")} <ChevronRight className="size-4" />
                      </Link>
                    </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {!readOnly && (
        <ExamFormDialog
          key={String(creating)}
          courseId={courseId}
          exam={null}
          open={creating}
          onOpenChange={setCreating}
          onSaved={(exam) => router.push(`${base}/${exam.exam_id}`)}
        />
      )}
    </section>
  );
}
