/** Theo dõi kết quả chấm khi chưa lấy được kết quả lần nào. */
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, renderHook } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

import { getSubmissionResult } from "@/lib/api/endpoints/submissions";
import { ApiError } from "@/lib/api/error";
import { MAX_RESULT_ERRORS, useSubmissionResult } from "./use-submissions";

vi.mock("@/lib/api/endpoints/submissions", async (original) => ({
  ...(await original<typeof import("@/lib/api/endpoints/submissions")>()),
  getSubmissionResult: vi.fn(),
}));

const fetchResult = vi.mocked(getSubmissionResult);
const ACCEPTED = { submission_id: 7, status: "accepted" as const, passed_count: 1, total_testcases: 1, compile_output: null };
const failure = (status: number) => new ApiError({ status, detail: "lỗi", isNetworkError: status === 0 });

function wrapper({ children }: { children: ReactNode }) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

const advance = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));

beforeEach(() => {
  vi.useFakeTimers();
  fetchResult.mockReset();
});
afterEach(() => vi.useRealTimers());

describe("useSubmissionResult khi chưa có dữ liệu", () => {
  it.each([0, 500, 503])("lỗi tạm thời (status %i): thử lại tới khi có kết quả rồi dừng", async (status) => {
    fetchResult.mockRejectedValueOnce(failure(status)).mockRejectedValueOnce(failure(status)).mockResolvedValue(ACCEPTED);
    const { result } = renderHook(() => useSubmissionResult(7), { wrapper });

    await advance(10_000);

    expect(result.current.data).toEqual(ACCEPTED);
    expect(fetchResult).toHaveBeenCalledTimes(3);
  });

  it.each([403, 404])("lỗi %i: dừng ngay", async (status) => {
    fetchResult.mockRejectedValue(failure(status));
    renderHook(() => useSubmissionResult(7), { wrapper });

    await advance(10_000);

    expect(fetchResult).toHaveBeenCalledTimes(1);
  });

  it("backend hỏng hẳn: dừng sau số lần giới hạn", async () => {
    fetchResult.mockRejectedValue(failure(500));
    renderHook(() => useSubmissionResult(7), { wrapper });

    await advance(10 * 60_000);

    expect(fetchResult).toHaveBeenCalledTimes(MAX_RESULT_ERRORS);
  });
});
