"use client";

import { useParams } from "next/navigation";

import { StudentExamPage } from "@/components/student/exam/student-exam-page";

export default function StudentExamRoutePage() {
  const { id, examId } = useParams<{ id: string; examId: string }>();
  const courseId = Array.isArray(id) ? id[0] : id;
  return <StudentExamPage courseId={courseId} examId={Number(examId)} />;
}
