"use client";

import { useEffect, useRef, useState } from "react";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  getPracticeProblem,
  getPracticeStage,
  getPracticeSubmission,
  getPracticeSubmissions,
  getRoadmap,
  getToday,
  regradePracticeSubmission,
  runPracticeCode,
  submitPracticeCode,
} from "@/lib/api/endpoints/practice";
import { isGradingStatus } from "@/lib/helpers/submission-status";
import { submissionKeys, useSubmissionResult } from "@/lib/hooks/use-submissions";
import type { PracticeSubmissionDetail, PracticeSubmissionParams } from "@/lib/types/practice";
import type { StudentSubmissionStatus, SubmissionResult, SubmitCodePayload } from "@/lib/types/submission";

const POLL_MS = 1_500;
const TODAY_POLL_MS = 5_000;

export const practiceKeys = {
  all: ["practice"] as const,
  roadmap: () => [...practiceKeys.all, "roadmap"] as const,
  today: () => [...practiceKeys.all, "today"] as const,
  stage: (stageId: number | undefined) => [...practiceKeys.all, "stage", stageId] as const,
  problem: (problemId: number | undefined) => [...practiceKeys.all, "problem", problemId] as const,
  submissions: () => [...practiceKeys.all, "submissions"] as const,
  submissionList: (params: PracticeSubmissionParams) => [...practiceKeys.submissions(), "list", params] as const,
  submission: (submissionId: number | undefined) => [...practiceKeys.submissions(), "detail", submissionId] as const,
};

/**
 * Các chặng đang công bố và tiến độ. `staleTime: 0` để mỗi lần mở trang đều tải lại:
 * tiến độ còn đổi do bài giải trên lớp hoặc bài chấm xong sau khi rời trang làm bài.
 */
export function useRoadmap() {
  return useQuery({ queryKey: practiceKeys.roadmap(), queryFn: getRoadmap, staleTime: 0 });
}

/**
 * Lửa cá nhân và bài hôm nay. Tải lại khi mở trang và khi quay lại tab (tab để qua nửa đêm
 * phải hiện ngày mới); còn bài đang chấm thì tự tải lại mỗi 5 giây.
 */
export function useToday() {
  return useQuery({
    queryKey: practiceKeys.today(),
    queryFn: getToday,
    staleTime: 0,
    refetchOnWindowFocus: "always",
    refetchInterval: (query) => (query.state.data?.streak.waiting === "grading" ? TODAY_POLL_MS : false),
  });
}

/** Một chặng kèm bài đọc và danh sách bài. Chặng còn khoá: `error` là ApiError 403. */
export function usePracticeStage(stageId: number | undefined) {
  return useQuery({
    queryKey: practiceKeys.stage(stageId),
    queryFn: () => getPracticeStage(stageId as number),
    enabled: stageId !== undefined,
    staleTime: 0,
  });
}

/**
 * Đề luyện tập. Luôn tải lại khi mở trang vì `solved` và `complexity` đổi theo kết quả chấm;
 * `ProblemWorkspace` giữ code đang soạn khi đề được tải lại.
 */
export function usePracticeProblem(problemId: number | undefined) {
  return useQuery({
    queryKey: practiceKeys.problem(problemId),
    queryFn: () => getPracticeProblem(problemId as number),
    enabled: problemId !== undefined,
    staleTime: 0,
  });
}

/** Lịch sử luyện tập có phân trang; tự tải lại khi còn bài đang chấm. */
export function usePracticeSubmissions(params: PracticeSubmissionParams = {}) {
  return useQuery({
    queryKey: practiceKeys.submissionList(params),
    queryFn: () => getPracticeSubmissions(params),
    placeholderData: keepPreviousData,
    refetchInterval: (query) =>
      query.state.data?.items.some((item) => isGradingStatus(item.status)) ? POLL_MS : false,
  });
}

/** Chi tiết một bài nộp luyện tập; tự tải lại khi bài đang chấm. */
export function usePracticeSubmission(submissionId: number | undefined) {
  const query = useQuery({
    queryKey: practiceKeys.submission(submissionId),
    queryFn: () => getPracticeSubmission(submissionId as number),
    enabled: submissionId !== undefined,
    refetchInterval: (current) => (isGradingStatus(current.state.data?.status) ? POLL_MS : false),
  });
  useRefreshWhenGraded(query.data?.status);
  return query;
}

/** Làm mới mọi dữ liệu luyện tập khi trạng thái chuyển từ đang chấm sang kết quả cuối. */
function useRefreshWhenGraded(status: string | undefined) {
  const queryClient = useQueryClient();
  const wasGrading = useRef(false);
  useEffect(() => {
    if (status === undefined) return;
    if (isGradingStatus(status)) {
      wasGrading.current = true;
    } else if (wasGrading.current) {
      wasGrading.current = false;
      void queryClient.invalidateQueries({ queryKey: practiceKeys.all });
    }
  }, [queryClient, status]);
}

/** Chạy thử với testcase mẫu. Truyền `mutateAsync` vào `onRun` của `ProblemWorkspace`. */
export function useRunPracticeCode(problemId: number) {
  return useMutation({ mutationFn: (payload: SubmitCodePayload) => runPracticeCode(problemId, payload) });
}

/**
 * Nộp bài luyện tập. Truyền `mutateAsync` vào `onSubmit` của `ProblemWorkspace`.
 *
 * Hook tự theo dõi kết quả của bài vừa nộp (dùng chung cache với `ProblemWorkspace` nên
 * không gọi API hai lần) và làm mới lộ trình, chặng, đề bài khi có kết quả cuối, kể cả
 * kết quả của lần chấm lại.
 */
export function useSubmitPracticeCode(problemId: number) {
  const queryClient = useQueryClient();
  const [submissionId, setSubmissionId] = useState<number>();
  const result = useSubmissionResult(submissionId);
  useRefreshWhenGraded(submissionId === undefined ? undefined : (result.data?.status ?? "pending"));

  return useMutation({
    mutationFn: (payload: SubmitCodePayload) => submitPracticeCode(problemId, payload),
    onSuccess: (data) => {
      setSubmissionId(data.submission_id);
      void queryClient.invalidateQueries({ queryKey: practiceKeys.submissions() });
    },
  });
}

/** Chấm lại bài `internal_error` của chính mình. `mutate(submissionId)`. */
export function useRegradePracticeSubmission() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (submissionId: number) => regradePracticeSubmission(submissionId),
    onSuccess: ({ submission_id: id, status }) => {
      // Đưa cache về "đang chấm" ngay để nơi đang hiện kết quả này theo dõi tiếp.
      const reset = { status: status as StudentSubmissionStatus, passed_count: 0, compile_output: null };
      queryClient.setQueryData<SubmissionResult>(submissionKeys.result(id), (old) => old && { ...old, ...reset });
      queryClient.setQueryData<PracticeSubmissionDetail>(
        practiceKeys.submission(id),
        (old) => old && { ...old, ...reset, testcase_results: [] },
      );
      void queryClient.invalidateQueries({ queryKey: submissionKeys.result(id) });
      void queryClient.invalidateQueries({ queryKey: practiceKeys.submissions() });
    },
    onError: (_error, id) => {
      // Bị từ chối (409) thường vì trạng thái đã đổi ở nơi khác: tải lại để không hiện trạng thái cũ.
      void queryClient.invalidateQueries({ queryKey: submissionKeys.result(id) });
      void queryClient.invalidateQueries({ queryKey: practiceKeys.all });
    },
  });
}
