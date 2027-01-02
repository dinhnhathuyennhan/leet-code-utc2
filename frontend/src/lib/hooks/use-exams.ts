"use client";

import { useQuery } from "@tanstack/react-query";

import {
  getAttemptResult,
  getExam,
  getExamAttempts,
  getExamProblem,
  getStudentExam,
  getTeacherAttemptDetail,
  listExams,
  listStudentExams,
} from "@/lib/api/endpoints/exams";
import type { Exam, ExamAttempts } from "@/lib/types/exam";

export const examKeys = {
  all: ["exams"] as const,
  list: (courseId: string) => [...examKeys.all, "list", courseId] as const,
  detail: (courseId: string, examId: number) => [...examKeys.all, "detail", courseId, examId] as const,
  attempts: (courseId: string, examId: number) => [...examKeys.all, "attempts", courseId, examId] as const,
  problem: (courseId: string, examId: number, problemId: number) =>
    [...examKeys.all, "problem", courseId, examId, problemId] as const,
  attemptDetail: (attemptId: number) => [...examKeys.all, "attempt-detail", attemptId] as const,
  studentList: (courseId: string) => [...examKeys.all, "student-list", courseId] as const,
  studentDetail: (courseId: string, examId: number) =>
    [...examKeys.all, "student-detail", courseId, examId] as const,
  roomResult: (attemptId: number) => [...examKeys.all, "room-result", attemptId] as const,
  result: (attemptId: number) => [...examKeys.all, "result", attemptId] as const,
};

/** Poll mỗi 2s khi còn bài đang chấm. */
const GRADING_POLL_MS = 2_000;
/** GV theo dõi lớp đang thi: cập nhật mỗi 15s. */
const IN_PROGRESS_POLL_MS = 15_000;

/** Mở trang từ trước giờ thi: kiểm tra lại ít nhất mỗi giờ để biết đề đã mở chưa. */
const MAX_WAIT_OPEN_MS = 3_600_000;

/**
 * Bao lâu thì tải lại danh sách lượt làm; `false` là dừng. Đề đang mở thì luôn theo dõi, kể cả
 * khi chưa ai làm. Đề đã đóng thì chỉ tiếp tục khi còn lượt đang làm hoặc đang chấm.
 */
function attemptsPollMs(
  data: ExamAttempts | undefined,
  exam: Pick<Exam, "open_at" | "close_at"> | undefined,
): number | false {
  const attempts = data?.students.flatMap((row) => row.attempts) ?? [];
  if (attempts.some((a) => a.grading)) return GRADING_POLL_MS;
  if (attempts.some((a) => a.status === "in_progress")) return IN_PROGRESS_POLL_MS;
  if (!exam) return false;
  const now = Date.now();
  if (now >= new Date(exam.close_at).getTime()) return false;
  const untilOpen = new Date(exam.open_at).getTime() - now;
  return Math.min(Math.max(untilOpen, IN_PROGRESS_POLL_MS), MAX_WAIT_OPEN_MS);
}

export function useExams(courseId: string | undefined, enabled = true) {
  return useQuery({
    queryKey: examKeys.list(courseId ?? ""),
    queryFn: () => listExams(courseId as string),
    enabled: enabled && Boolean(courseId),
  });
}

export function useExam(courseId: string, examId: number) {
  return useQuery({
    queryKey: examKeys.detail(courseId, examId),
    queryFn: () => getExam(courseId, examId),
    enabled: Boolean(courseId) && Number.isFinite(examId),
  });
}

/** `exam` cho biết khung giờ mở đề để tự cập nhật trong suốt thời gian thi. */
export function useExamAttempts(
  courseId: string,
  examId: number,
  exam: Pick<Exam, "open_at" | "close_at"> | undefined,
) {
  return useQuery({
    queryKey: examKeys.attempts(courseId, examId),
    queryFn: () => getExamAttempts(courseId, examId),
    staleTime: 0, // sửa điểm ở trang bài nộp rồi quay lại phải thấy điểm mới
    enabled: Boolean(courseId) && Number.isFinite(examId),
    refetchInterval: (query) => attemptsPollMs(query.state.data, exam),
  });
}

export function useExamProblem(courseId: string, examId: number, problemId: number | null) {
  return useQuery({
    queryKey: examKeys.problem(courseId, examId, problemId ?? 0),
    queryFn: () => getExamProblem(courseId, examId, problemId as number),
    enabled: problemId !== null,
  });
}

export function useTeacherAttemptDetail(courseId: string, examId: number, attemptId: number | null) {
  return useQuery({
    queryKey: examKeys.attemptDetail(attemptId ?? 0),
    queryFn: () => getTeacherAttemptDetail(courseId, examId, attemptId as number),
    staleTime: 0, // sửa điểm ở trang bài nộp rồi quay lại phải thấy điểm mới
    enabled: attemptId !== null,
    refetchInterval: (query) => (query.state.data?.attempt.grading ? GRADING_POLL_MS : false),
  });
}

export function useStudentExams(courseId: string | undefined, enabled = true) {
  return useQuery({
    queryKey: examKeys.studentList(courseId ?? ""),
    queryFn: () => listStudentExams(courseId as string),
    enabled: enabled && Boolean(courseId),
  });
}

/**
 * Chi tiết bài kiểm tra cho sinh viên. Không refetch khi focus lại cửa sổ: trang này
 * cũng là nơi làm bài, mọi lần tải lại đều do trang chủ động gọi.
 * `poll = false` (đang bắt đầu lượt hoặc đang thi) ngừng poll trạng thái chấm của lượt trước.
 */
export function useStudentExam(courseId: string, examId: number, poll = true) {
  return useQuery({
    queryKey: examKeys.studentDetail(courseId, examId),
    queryFn: () => getStudentExam(courseId, examId),
    enabled: Boolean(courseId) && Number.isFinite(examId),
    refetchOnWindowFocus: false,
    refetchInterval: (query) =>
      poll && query.state.data?.attempts.some((attempt) => attempt.grading) ? GRADING_POLL_MS : false,
  });
}

const isGrading = (status: string) => status === "pending" || status === "processing";

/**
 * Kết quả các bài đã nộp riêng trong lúc thi. `latestIds`: lần nộp mới nhất của từng bài đã nộp;
 * poll tới khi mọi lần đó đều có kết quả chấm. Key riêng để trang kết quả sau khi kết thúc lượt
 * không dùng lại dữ liệu lúc lượt còn đang làm.
 */
export function useExamRoomResult(attemptId: number, latestIds: number[], enabled: boolean) {
  return useQuery({
    queryKey: examKeys.roomResult(attemptId),
    queryFn: () => getAttemptResult(attemptId),
    enabled: enabled && latestIds.length > 0,
    staleTime: 0,
    refetchInterval: (query) => {
      const done = new Set(
        query.state.data?.problems
          .flatMap((problem) => problem.submissions)
          .filter((item) => !isGrading(item.status))
          .map((item) => item.submission_id),
      );
      return latestIds.every((id) => done.has(id)) ? false : GRADING_POLL_MS;
    },
  });
}

export function useAttemptResult(attemptId: number | null) {
  return useQuery({
    queryKey: examKeys.result(attemptId ?? 0),
    queryFn: () => getAttemptResult(attemptId as number),
    enabled: attemptId !== null,
    refetchInterval: (query) => (query.state.data?.attempt.grading ? GRADING_POLL_MS : false),
  });
}
