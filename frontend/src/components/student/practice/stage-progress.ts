import type { Roadmap, RoadmapStageSummary } from "@/lib/types/practice";

// Luật qua chặng, khớp `_pass_via` ở `backend/app/modules/practice/progress.py`.
export const COMPLETE_MIN_APPLY = 2;
export const SKIP_MIN_APPLY = 3;

/** Số bài bắt buộc phải đúng để hoàn thành chặng: 80%, làm tròn lên. */
export function requiredToComplete(requiredTotal: number): number {
  return Math.ceil((requiredTotal * 4) / 5);
}

/**
 * Số bài còn thiếu để qua chặng: `required` bài bắt buộc (trong đó ít nhất `apply` bài
 * Vận dụng) để hoàn thành, hoặc `skip` bài Vận dụng để vượt chặng.
 */
export function remainingToPass(stage: RoadmapStageSummary) {
  const apply = Math.max(0, COMPLETE_MIN_APPLY - stage.apply_solved);
  const required = requiredToComplete(stage.required_total) - stage.required_solved;
  return { required: Math.max(0, required, apply), apply, skip: Math.max(0, SKIP_MIN_APPLY - stage.apply_solved) };
}

/** Một chặng kèm số thứ tự hiển thị (vị trí trong danh sách, bắt đầu từ 1). */
export interface NumberedStage {
  number: number;
  stage: RoadmapStageSummary;
}

/**
 * Tìm chặng theo id. Số thứ tự lấy theo vị trí trong danh sách vì `position` bị hở số khi
 * có chặng nháp nằm giữa.
 */
export function findStage(roadmap: Roadmap | undefined, stageId: number | null | undefined): NumberedStage | undefined {
  const index = roadmap?.stages.findIndex((stage) => stage.stage_id === stageId) ?? -1;
  return roadmap && index >= 0 ? { number: index + 1, stage: roadmap.stages[index] } : undefined;
}

/** Chặng nên học sau khi qua `stageId`: chặng liền sau nếu đang mở, không thì chặng hiện tại. */
export function nextStageAfter(roadmap: Roadmap, stageId: number): RoadmapStageSummary | undefined {
  const following = roadmap.stages[roadmap.stages.findIndex((stage) => stage.stage_id === stageId) + 1];
  return following?.status === "unlocked" ? following : findStage(roadmap, roadmap.current_stage_id)?.stage;
}
