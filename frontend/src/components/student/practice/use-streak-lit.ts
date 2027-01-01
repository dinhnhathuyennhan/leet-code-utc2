"use client";

import { useState } from "react";

import { useToday } from "@/lib/hooks/use-practice";

/**
 * Phát hiện sinh viên vừa thắp lửa nhờ một lần nộp hoặc chấm lại, cùng cách với `useStagePass`.
 *
 * Mốc là ngày đang chưa có lửa trước khi có kết quả; `litDays` là số ngày của chuỗi khi đúng
 * ngày đó chuyển sang đã thắp. Mốc được ghi khi gọi `track(submit)` thay cho `submit`, hoặc khi
 * trang mở ra lúc bài đang chấm (`grading`).
 *
 * Mốc chỉ lấy từ dữ liệu tải mới từ khi mở trang: cache cũ có thể còn ghi "chưa thắp" cho ngày
 * đã thắp từ trước. Không lấy được mốc thì không báo. Bài chấm xong sau nửa đêm thì ngày mới
 * vẫn chưa có lửa, và mốc của ngày cũ không dùng cho ngày mới.
 */
export function useStreakLit({ grading = false }: { grading?: boolean } = {}) {
  const { data: today, isFetchedAfterMount, isError, refetch } = useToday();
  // `null`: đã nộp nhưng chưa có mốc, lấy ngay khi có dữ liệu mới chưa thắp.
  const [unlitDay, setUnlitDay] = useState<string | null>();

  const fresh = today && isFetchedAfterMount && !isError ? today : null;
  const unlitNow = fresh && !fresh.streak.lit_today ? fresh.date : null;
  if (unlitNow && (unlitDay === null || (grading && !unlitDay))) setUnlitDay(unlitNow);

  async function track<Result>(action: () => Promise<Result>): Promise<Result> {
    // Tải song song, không để lửa làm chậm kết quả nộp.
    if (!fresh) void refetch({ cancelRefetch: false });
    const result = await action();
    setUnlitDay(unlitNow);
    return result;
  }

  const litDays = today?.streak.lit_today && today.date === unlitDay ? today.streak.current : undefined;

  return { track, litDays };
}
