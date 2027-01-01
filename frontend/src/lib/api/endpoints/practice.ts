import type { AxiosRequestConfig } from "axios";

import { wrapAxiosError } from "@/lib/api/client";
import type { RunCodeResponse } from "@/lib/api/endpoints/submissions";
import axiosInstance from "@/lib/axios";
import type {
  PracticeProblem,
  PracticeSubmissionDetail,
  PracticeSubmissionList,
  PracticeSubmissionParams,
  Roadmap,
  StageDetail,
  SubmitAccepted,
  Today,
} from "@/lib/types/practice";
import type { SubmitCodePayload } from "@/lib/types/submission";

async function request<T>(config: AxiosRequestConfig): Promise<T> {
  try {
    return (await axiosInstance.request<T>(config)).data;
  } catch (error) {
    throw wrapAxiosError(error);
  }
}

export const getRoadmap = () => request<Roadmap>({ url: "/practice/roadmap" });

/** Lửa cá nhân và bài hôm nay. Lần gọi đầu trong ngày, backend chọn và ghi lại bài. */
export const getToday = () => request<Today>({ url: "/practice/today" });

/** Bài đọc và danh sách bài của chặng; 403 nếu chặng còn khoá. */
export const getPracticeStage = (stageId: number) =>
  request<StageDetail>({ url: `/practice/stages/${stageId}` });

export const getPracticeProblem = (problemId: number) =>
  request<PracticeProblem>({ url: `/practice/problems/${problemId}` });

/** Chạy thử với testcase mẫu, không tạo bài nộp. */
export const runPracticeCode = (problemId: number, data: SubmitCodePayload) =>
  // Judge0 có thể mất vài giây cho mỗi testcase nên nới timeout như bài trên lớp.
  request<RunCodeResponse>({ method: "POST", url: `/practice/problems/${problemId}/run`, data, timeout: 60_000 });

/** Nộp bài luyện tập. Backend chấm nền; theo dõi kết quả bằng `getSubmissionResult`. */
export const submitPracticeCode = (problemId: number, data: SubmitCodePayload) =>
  request<SubmitAccepted>({ method: "POST", url: `/practice/problems/${problemId}/submissions`, data });

export const getPracticeSubmissions = (params: PracticeSubmissionParams = {}) =>
  request<PracticeSubmissionList>({ url: "/practice/submissions", params });

export const getPracticeSubmission = (submissionId: number) =>
  request<PracticeSubmissionDetail>({ url: `/practice/submissions/${submissionId}` });

/** Chấm lại bài của chính mình khi hệ thống chấm lỗi (`internal_error`). */
export const regradePracticeSubmission = (submissionId: number) =>
  request<SubmitAccepted>({ method: "POST", url: `/practice/submissions/${submissionId}/regrade` });
