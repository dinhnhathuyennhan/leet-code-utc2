import type { AxiosRequestConfig } from "axios";

import { wrapAxiosError } from "@/lib/api/client";
import axiosInstance from "@/lib/axios";
import type {
  AdminStage,
  RejudgeResult,
  RoadmapHealth,
  StageCreatePayload,
  StageItemInput,
  StageUpdatePayload,
} from "@/lib/types/practice";

const STAGES_URL = "/admin/roadmap/stages";

async function request<T>(config: AxiosRequestConfig): Promise<T> {
  try {
    return (await axiosInstance.request<T>(config)).data;
  } catch (error) {
    throw wrapAxiosError(error);
  }
}

export const getAdminStages = () => request<AdminStage[]>({ url: STAGES_URL });

export const createStage = (data: StageCreatePayload) =>
  request<AdminStage>({ method: "POST", url: STAGES_URL, data });

export const updateStage = (stageId: number, data: StageUpdatePayload) =>
  request<AdminStage>({ method: "PATCH", url: `${STAGES_URL}/${stageId}`, data });

export const deleteStage = (stageId: number) =>
  request<void>({ method: "DELETE", url: `${STAGES_URL}/${stageId}` });

/** Ghi lại TOÀN BỘ bài của chặng; thứ tự trong mảng là thứ tự hiển thị. */
export const replaceStageItems = (stageId: number, items: StageItemInput[]) =>
  request<AdminStage>({ method: "PUT", url: `${STAGES_URL}/${stageId}/items`, data: { items } });

/** `order` phải gồm id của mọi chặng, theo thứ tự mới. */
export const reorderStages = (order: number[]) =>
  request<AdminStage[]>({ method: "PATCH", url: `${STAGES_URL}/reorder`, data: { order } });

export const publishStage = (stageId: number) =>
  request<AdminStage>({ method: "POST", url: `${STAGES_URL}/${stageId}/publish` });

export const unpublishStage = (stageId: number) =>
  request<AdminStage>({ method: "POST", url: `${STAGES_URL}/${stageId}/unpublish` });

export const getRoadmapHealth = () => request<RoadmapHealth>({ url: "/admin/roadmap/health" });

/** Chấm lại các bài nộp luyện tập chưa đạt của một bài. */
export const rejudgeProblem = (problemId: number) =>
  request<RejudgeResult>({ method: "POST", url: `/admin/practice/problems/${problemId}/rejudge` });
