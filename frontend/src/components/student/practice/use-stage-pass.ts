"use client";

import { useState } from "react";

import { useRoadmap } from "@/lib/hooks/use-practice";
import type { Roadmap } from "@/lib/types/practice";

const openStageIds = (roadmap: Roadmap) =>
  roadmap.stages.filter((stage) => stage.status === "unlocked").map((stage) => stage.stage_id);

/**
 * Phát hiện chặng vừa qua nhờ một lần nộp hoặc chấm lại.
 *
 * Mốc so sánh là các chặng đang mở trước khi có kết quả; `passedStageId` là chặng trong mốc đã
 * chuyển sang "đã qua". Mốc được ghi khi gọi `track(submit)` thay cho `submit`, hoặc khi trang
 * mở ra lúc bài đang chấm (`grading`).
 *
 * Mốc chỉ lấy từ lộ trình tải mới từ khi mở trang: cache cũ có thể còn ghi "đang mở" cho chặng
 * đã qua từ trước. Không lấy được mốc thì không báo, thà bỏ sót còn hơn báo nhầm.
 */
export function useStagePass({ grading = false }: { grading?: boolean } = {}) {
  const { data: roadmap, isFetchedAfterMount, isError, refetch } = useRoadmap();
  // `null`: đã nộp nhưng chưa có mốc, lấy ngay khi lộ trình mới về.
  const [openBefore, setOpenBefore] = useState<number[] | null>();

  const openNow = roadmap && isFetchedAfterMount && !isError ? openStageIds(roadmap) : null;
  if (openNow && (openBefore === null || (grading && !openBefore))) setOpenBefore(openNow);

  async function track<Result>(action: () => Promise<Result>): Promise<Result> {
    // Tải song song, không để lộ trình chậm làm chậm kết quả nộp.
    if (!openNow) void refetch({ cancelRefetch: false });
    const result = await action();
    // Nộp bị từ chối thì không tới đây: giữ nguyên thông báo của lần nộp trước.
    setOpenBefore(openNow);
    return result;
  }

  const passedStageId = roadmap?.stages.find(
    (stage) => stage.status === "passed" && openBefore?.includes(stage.stage_id),
  )?.stage_id;

  return { roadmap, track, passedStageId };
}
