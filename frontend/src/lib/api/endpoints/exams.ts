import { wrapAxiosError } from "@/lib/api/client";
import { ApiError } from "@/lib/api/error";
import type { ProblemCreateRequest } from "@/lib/api/endpoints/courses";
import type { RunCodeResponse } from "@/lib/api/endpoints/submissions";
import { getAccessToken } from "@/lib/auth/token-store";
import axiosInstance from "@/lib/axios";
import type { ProblemDetailData } from "@/lib/types/course";
import type {
  AttemptResult,
  AttemptStartResponse,
  ClientEndReason,
  DraftItem,
  Exam,
  ExamAttempts,
  ProblemSubmitResponse,
  ExamMutationRequest,
  StudentExam,
  TeacherAttemptDetail,
} from "@/lib/types/exam";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const course = (courseId: string) => `/courses/${encodeURIComponent(courseId)}/exams`;
const studentCourse = (courseId: string) => `/student${course(courseId)}`;

async function call<T>(request: () => Promise<{ data: T }>): Promise<T> {
  try {
    return (await request()).data;
  } catch (error) {
    throw wrapAxiosError(error);
  }
}

// ─── Giáo viên / Admin ──────────────────────────────────────────────────────

export const listExams = (courseId: string) =>
  call(() => axiosInstance.get<Exam[]>(course(courseId)));

export const getExam = (courseId: string, examId: number) =>
  call(() => axiosInstance.get<Exam>(`${course(courseId)}/${examId}`));

export const createExam = (courseId: string, data: ExamMutationRequest) =>
  call(() => axiosInstance.post<Exam>(course(courseId), data));

export const updateExam = (courseId: string, examId: number, data: Partial<ExamMutationRequest>) =>
  call(() => axiosInstance.patch<Exam>(`${course(courseId)}/${examId}`, data));

export const deleteExam = (courseId: string, examId: number) =>
  call(() => axiosInstance.delete<void>(`${course(courseId)}/${examId}`));

export const addExamProblems = (courseId: string, examId: number, problemIds: number[]) =>
  call(() => axiosInstance.post<Exam>(`${course(courseId)}/${examId}/problems`, { problem_ids: problemIds }));

export const createExamProblem = (courseId: string, examId: number, data: ProblemCreateRequest) =>
  call(() => axiosInstance.post<ProblemDetailData>(`${course(courseId)}/${examId}/problems/new`, data));

export const deleteExamProblem = (courseId: string, examId: number, problemId: number) =>
  call(() => axiosInstance.delete<void>(`${course(courseId)}/${examId}/problems/${problemId}`));

/** Đề đầy đủ của một bài trong bài kiểm tra (kể cả testcase ẩn, chỉ GV/Admin). */
export const getExamProblem = (courseId: string, examId: number, problemId: number) =>
  call(() => axiosInstance.get<ProblemDetailData>(`${course(courseId)}/${examId}/problems/${problemId}`));

export const getExamAttempts = (courseId: string, examId: number) =>
  call(() => axiosInstance.get<ExamAttempts>(`${course(courseId)}/${examId}/attempts`));

export const getTeacherAttemptDetail = (courseId: string, examId: number, attemptId: number) =>
  call(() => axiosInstance.get<TeacherAttemptDetail>(`${course(courseId)}/${examId}/attempts/${attemptId}`));

/** Cộng thêm `additionalAttempts` lượt vào tổng hiện tại của sinh viên. */
export const grantExamAttempts = (courseId: string, examId: number, studentId: string, additionalAttempts: number) =>
  call(() =>
    axiosInstance.post<ExamAttempts>(`${course(courseId)}/${examId}/students/${studentId}/allowance`, {
      additional_attempts: additionalAttempts,
    }),
  );

// ─── Sinh viên ──────────────────────────────────────────────────────────────

export const listStudentExams = (courseId: string) =>
  call(() => axiosInstance.get<StudentExam[]>(studentCourse(courseId)));

export const getStudentExam = (courseId: string, examId: number) =>
  call(() => axiosInstance.get<StudentExam>(`${studentCourse(courseId)}/${examId}`));

export const startExamAttempt = (courseId: string, examId: number) =>
  call(() => axiosInstance.post<AttemptStartResponse>(`${studentCourse(courseId)}/${examId}/attempts`));

export const saveExamDrafts = (attemptId: number, items: DraftItem[]) =>
  call(() => axiosInstance.put<void>(`/exam-attempts/${attemptId}/drafts`, { items }));

export const runExamCode = (attemptId: number, problemId: number, language: string, code: string) =>
  call(() =>
    axiosInstance.post<RunCodeResponse>(
      `/exam-attempts/${attemptId}/run`,
      { problem_id: problemId, language, code },
      // Chạy thử chờ Judge0, lâu hơn timeout mặc định của axios
      { timeout: 60_000 },
    ),
  );

/** Nộp một bài để chấm bằng mọi testcase, không kết thúc lượt. */
export const submitExamProblem = (attemptId: number, problemId: number, language: string, code: string) =>
  call(() =>
    axiosInstance.post<ProblemSubmitResponse>(`/exam-attempts/${attemptId}/problems/${problemId}/submit`, {
      language,
      code,
    }),
  );

export const submitExamAttempt = (attemptId: number, reason: ClientEndReason, items?: DraftItem[]) =>
  call(() => axiosInstance.post<AttemptResult>(`/exam-attempts/${attemptId}/submit`, { reason, items }));

export const getAttemptResult = (attemptId: number) =>
  call(() => axiosInstance.get<AttemptResult>(`/exam-attempts/${attemptId}/result`));

/** Lượt đã nộp hoặc hết giờ ở phía server; các 409 khác (vd đang có lượt chạy thử) không phải mã này. */
export const isAttemptEndedError = (error: unknown) =>
  error instanceof ApiError && error.code === "EXAM_ATTEMPT_ENDED";

/** Trình duyệt giới hạn tổng body của request `keepalive` khoảng 64KB. */
const KEEPALIVE_BODY_LIMIT = 60_000;

/**
 * Nộp bài khi trang sắp bị đóng/ẩn (chuyển tab, đóng tab, tải lại).
 *
 * Dùng `fetch(..., { keepalive: true })` để request vẫn đi tiếp sau khi trang bị huỷ
 * (axios/XHR bị huỷ theo trang). Trả `true` khi server nhận (2xx).
 *
 * Body quá giới hạn keepalive: trang sắp bị huỷ (`pageDying`) thì bỏ `items`, server nộp bản
 * nháp đã tự lưu gần nhất; trang còn sống (chuyển tab) thì không gửi và trả `false` để nơi gọi
 * nộp bằng request thường kèm đủ code.
 */
export async function submitExamAttemptKeepalive(
  attemptId: number,
  reason: ClientEndReason,
  items: DraftItem[],
  { pageDying = false }: { pageDying?: boolean } = {},
): Promise<boolean> {
  let body = JSON.stringify({ reason, items });
  if (new Blob([body]).size > KEEPALIVE_BODY_LIMIT) {
    if (!pageDying) return false;
    body = JSON.stringify({ reason });
  }
  const token = getAccessToken();
  try {
    const response = await fetch(`${API_URL}/exam-attempts/${attemptId}/submit`, {
      method: "POST",
      keepalive: true,
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body,
    });
    return response.ok;
  } catch {
    return false;
  }
}
