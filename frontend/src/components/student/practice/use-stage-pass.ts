"use client";

import { useRef, useState } from "react";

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
  const { data: roadmap, isFetchedAfterMount, isError, dataUpdatedAt, refetch } = useRoadmap();
  const [openBefore, setOpenBefore] = useState<number[]>();
  const attempt = useRef(0);

  const openNow = roadmap && isFetchedAfterMount && !isError ? openStageIds(roadmap) : undefined;
  if (grading && openNow && !openBefore) setOpenBefore(openNow);

  async function track<Result>(action: () => Promise<Result>): Promise<Result> {
    // Chưa có lộ trình mới thì tải song song, không để lộ trình chậm làm chậm kết quả nộp.
    const loading = openNow ? undefined : refetch({ cancelRefetch: false });
    const result = await action();
    // Nộp bị từ chối thì không tới đây: giữ nguyên thông báo của lần nộp trước.
    attempt.current += 1;
    const current = attempt.current;
    setOpenBefore(openNow);
    void loading?.then((loaded) => {
      // Lần tải bị huỷ giữa chừng vẫn trả về cache cũ, nên phải chắc dữ liệu mới hơn lúc bấm.
      const isNew = loaded.isSuccess && loaded.dataUpdatedAt > dataUpdatedAt;
      if (isNew && attempt.current === current) setOpenBefore(openStageIds(loaded.data));
    });
    return result;
  }

  const passedStageId = roadmap?.stages.find(
    (stage) => stage.status === "passed" && openBefore?.includes(stage.stage_id),
  )?.stage_id;

  return { roadmap, track, passedStageId };
}
