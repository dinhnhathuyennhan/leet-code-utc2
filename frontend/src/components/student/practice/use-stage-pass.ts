"use client";

import { useState } from "react";

import { useRoadmap } from "@/lib/hooks/use-practice";

/**
 * Phát hiện chặng vừa qua nhờ một lần nộp hoặc chấm lại.
 *
 * Gọi `track(submit)` thay cho `submit`: các chặng đang mở lúc bấm nộp được ghi lại, và
 * `passedStageId` là chặng trong số đó đã chuyển sang "đã qua" khi lộ trình được tải lại sau
 * khi chấm. Chỉ so với lộ trình tải mới từ khi mở trang: cache cũ có thể còn ghi "đang mở"
 * cho chặng đã qua từ trước.
 */
export function useStagePass() {
  const { data: roadmap, isFetchedAfterMount, isError } = useRoadmap();
  const [openBefore, setOpenBefore] = useState<number[]>([]);

  async function track<Result>(action: () => Promise<Result>): Promise<Result> {
    const open = isFetchedAfterMount && !isError
      ? (roadmap?.stages ?? []).filter((stage) => stage.status === "unlocked").map((stage) => stage.stage_id)
      : [];
    const result = await action();
    // Nộp bị từ chối thì giữ nguyên thông báo của lần nộp trước.
    setOpenBefore(open);
    return result;
  }

  const passedStageId = roadmap?.stages.find(
    (stage) => stage.status === "passed" && openBefore.includes(stage.stage_id),
  )?.stage_id;

  return { roadmap, track, passedStageId };
}
