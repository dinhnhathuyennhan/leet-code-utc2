"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { updateAdminBankProblem } from "@/lib/api/endpoints/admin-management";
import {
  createStage,
  deleteStage,
  getAdminStages,
  getRoadmapHealth,
  publishStage,
  rejudgeProblem,
  reorderStages,
  replaceStageItems,
  unpublishStage,
  updateStage,
} from "@/lib/api/endpoints/admin-roadmap";
import { adminKeys } from "@/lib/hooks/use-admin";
import type { AdminStage, StageItemInput, StageUpdatePayload } from "@/lib/types/practice";

export const adminRoadmapKeys = {
  all: [...adminKeys.all, "roadmap"] as const,
  stages: () => [...adminRoadmapKeys.all, "stages"] as const,
  health: () => [...adminRoadmapKeys.all, "health"] as const,
};

export function useAdminStages() {
  return useQuery({ queryKey: adminRoadmapKeys.stages(), queryFn: getAdminStages });
}

/** Một chặng, lấy từ danh sách vì backend không có endpoint riêng. `data` là `null` khi không tồn tại. */
export function useAdminStage(stageId: number) {
  return useQuery({
    queryKey: adminRoadmapKeys.stages(),
    queryFn: getAdminStages,
    select: (stages) => stages.find((stage) => stage.stage_id === stageId) ?? null,
  });
}

export function useRoadmapHealth() {
  return useQuery({ queryKey: adminRoadmapKeys.health(), queryFn: getRoadmapHealth });
}

/** Thao tác trả về một chặng: ghi chặng đó vào danh sách ngay (chặng mới thì thêm vào cuối), rồi tải lại phần còn lại. */
function useStageMutation<TVariables>(mutationFn: (variables: TVariables) => Promise<AdminStage>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn,
    onSuccess: (stage) => {
      queryClient.setQueryData<AdminStage[]>(adminRoadmapKeys.stages(), (old) =>
        old?.some((item) => item.stage_id === stage.stage_id)
          ? old.map((item) => (item.stage_id === stage.stage_id ? stage : item))
          : old && [...old, stage],
      );
      void queryClient.invalidateQueries({ queryKey: adminRoadmapKeys.all });
      // `in_roadmap` của bài ngân hàng đổi theo danh sách bài và trạng thái công bố của chặng.
      void queryClient.invalidateQueries({ queryKey: adminKeys.problems });
    },
  });
}

export const useCreateStage = () => useStageMutation(createStage);

export const useUpdateStage = () =>
  useStageMutation(({ stageId, data }: { stageId: number; data: StageUpdatePayload }) => updateStage(stageId, data));

/** Ghi lại toàn bộ bài của chặng, theo đúng thứ tự trong `items`. */
export const useReplaceStageItems = () =>
  useStageMutation(({ stageId, items }: { stageId: number; items: StageItemInput[] }) =>
    replaceStageItems(stageId, items),
  );

export const usePublishStage = () => useStageMutation((stageId: number) => publishStage(stageId));
export const useUnpublishStage = () => useStageMutation((stageId: number) => unpublishStage(stageId));

/** `mutate(order)`: id của mọi chặng theo thứ tự mới. */
export function useReorderStages() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (order: number[]) => reorderStages(order),
    onSuccess: (stages) => {
      queryClient.setQueryData(adminRoadmapKeys.stages(), stages);
      void queryClient.invalidateQueries({ queryKey: adminRoadmapKeys.health() });
    },
  });
}

export function useDeleteStage() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (stageId: number) => deleteStage(stageId),
    onSuccess: (_, stageId) => {
      // Bỏ khỏi cache ngay để chặng đã xoá không còn hiện nếu lần tải lại chậm hoặc lỗi;
      // đánh lại số thứ tự như backend.
      queryClient.setQueryData<AdminStage[]>(adminRoadmapKeys.stages(), (old) =>
        old
          ?.filter((stage) => stage.stage_id !== stageId)
          .map((stage, index) => ({ ...stage, position: index + 1 })),
      );
      void queryClient.invalidateQueries({ queryKey: adminRoadmapKeys.all });
      void queryClient.invalidateQueries({ queryKey: adminKeys.problems });
    },
  });
}

/** Bật/tắt luyện tập cho một bài ngân hàng. `mutate(true | false)`. */
export function useSetPracticeEnabled(problemId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (enabled: boolean) => updateAdminBankProblem(problemId, { practice_enabled: enabled }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: adminKeys.problems });
      void queryClient.invalidateQueries({ queryKey: adminRoadmapKeys.all });
    },
  });
}

/** Chấm lại các bài nộp luyện tập chưa đạt của một bài; `data.queued` là số bài đã vào hàng đợi. */
export function useRejudgeProblem() {
  return useMutation({ mutationFn: (problemId: number) => rejudgeProblem(problemId) });
}
