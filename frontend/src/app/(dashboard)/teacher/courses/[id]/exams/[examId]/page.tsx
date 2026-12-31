"use client";

import { useParams } from "next/navigation";

import { TeacherExamDetailPage } from "@/components/teacher/exam-detail-page";

export default function TeacherExamRoutePage() {
  const { id, examId } = useParams<{ id: string; examId: string }>();
  const courseId = Array.isArray(id) ? id[0] : id;
  return <TeacherExamDetailPage courseId={courseId} examId={Number(examId)} />;
}
