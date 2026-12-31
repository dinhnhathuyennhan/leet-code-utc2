import { describe, expect, it } from "vitest";

import { nextStageAfter, remainingToPass, requiredToComplete } from "./stage-progress";
import { mockRoadmapStages } from "@/test/fixtures/practice";
import type { RoadmapStageSummary } from "@/lib/types/practice";

const stage = (required_total: number, required_solved: number, apply_solved: number): RoadmapStageSummary => ({
  ...mockRoadmapStages[1], required_total, required_solved, apply_solved,
});

describe("requiredToComplete", () => {
  it.each([[6, 5], [5, 4], [7, 6], [10, 8], [0, 0]])("chặng có %i bài bắt buộc thì cần đúng %i bài", (total, needed) => {
    expect(requiredToComplete(total)).toBe(needed);
  });
});

describe("remainingToPass", () => {
  it("đếm số bài còn thiếu cho từng cách qua chặng", () => {
    expect(remainingToPass(stage(6, 1, 0))).toEqual({ required: 4, apply: 2, skip: 3 });
    expect(remainingToPass(stage(6, 4, 2))).toEqual({ required: 1, apply: 0, skip: 1 });
  });

  it("đủ 80% nhưng thiếu bài Vận dụng thì vẫn còn thiếu", () => {
    expect(remainingToPass(stage(10, 8, 0))).toEqual({ required: 2, apply: 2, skip: 3 });
  });

  it("không trả số âm khi đã vượt mức", () => {
    expect(remainingToPass(stage(6, 6, 3))).toEqual({ required: 0, apply: 0, skip: 0 });
  });
});

describe("nextStageAfter", () => {
  const [first, second, third] = mockRoadmapStages;

  it("là chặng liền sau khi chặng đó đang mở", () => {
    expect(nextStageAfter({ stages: [first, second, third], current_stage_id: 2 }, 1)).toBe(second);
  });

  it("chặng liền sau cũng đã qua thì tới chặng hiện tại", () => {
    const stages = [first, { ...second, status: "passed" as const }, { ...third, status: "unlocked" as const }];
    expect(nextStageAfter({ stages, current_stage_id: 3 }, 1)).toBe(stages[2]);
  });

  it("đã qua hết thì không còn chặng kế", () => {
    expect(nextStageAfter({ stages: [first], current_stage_id: null }, 1)).toBeUndefined();
  });
});
