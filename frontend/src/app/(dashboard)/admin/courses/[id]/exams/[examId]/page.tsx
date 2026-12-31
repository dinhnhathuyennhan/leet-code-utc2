"use client";

import { useParams } from "next/navigation";

import { TeacherExamDetailPage } from "@/components/teacher/exam-detail-page";

/** Admin chỉ xem bài kiểm tra: thống kê, lượt làm, code và đề; không có thao tác sửa. */
export default function AdminExamRoutePage() {
  const { id, examId } = useParams<{ id: string; examId: string }>();
  const courseId = Array.isArray(id) ? id[0] : id;
  return (
    <TeacherExamDetailPage
      courseId={courseId}
      examId={Number(examId)}
      readOnly
      backHref={`/admin/courses/${encodeURIComponent(courseId)}?tab=exams`}
    />
  );
}
