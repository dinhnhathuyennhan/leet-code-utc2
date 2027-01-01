import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { act, renderHook, waitFor } from "@testing-library/react";
import { focusManager, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { http, HttpResponse } from "msw";

import { practiceKeys, useToday } from "./use-practice";
import { mockToday, mockTodayFailed, mockTodayGrading, mockTodayLit } from "@/test/fixtures/practice";
import { server } from "@/test/mocks/server";
import type { Today } from "@/lib/types/practice";

const API = "http://localhost:8000";

/** Trả lần lượt từng phần tử của `responses` (hết thì lặp phần tử cuối), đếm số lần gọi. */
function mockTodayApi(responses: Today[]) {
  const calls = { count: 0 };
  server.use(
    http.get(`${API}/practice/today`, () => {
      const today = responses[Math.min(calls.count, responses.length - 1)];
      calls.count += 1;
      return HttpResponse.json(today);
    }),
  );
  return calls;
}

function renderToday() {
  // staleTime dài và không tải lại khi focus: chỉ hook mới quyết định việc tải lại.
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, staleTime: Infinity, refetchOnWindowFocus: false } },
  });
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>{children}</QueryClientProvider>
  );
  return { client, ...renderHook(() => useToday(), { wrapper }) };
}

describe("useToday", () => {
  afterEach(() => {
    vi.useRealTimers();
    focusManager.setFocused(undefined);
  });

  it("đang chấm thì tải lại mỗi 5 giây, có kết quả thì dừng", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const calls = mockTodayApi([mockTodayGrading, mockTodayLit]);
    const { result } = renderToday();
    await waitFor(() => expect(result.current.data?.streak.waiting).toBe("grading"));

    await act(() => vi.advanceTimersByTimeAsync(4_000));
    expect(calls.count).toBe(1);
    await act(() => vi.advanceTimersByTimeAsync(1_500));
    await waitFor(() => expect(result.current.data?.streak.lit_today).toBe(true));

    await act(() => vi.advanceTimersByTimeAsync(15_000));
    expect(calls.count).toBe(2);
  });

  it.each([
    ["máy chấm lỗi", mockTodayFailed],
    ["không có bài chờ", mockToday],
  ])("%s thì không tự tải lại", async (_name, today) => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const calls = mockTodayApi([today]);
    const { result } = renderToday();
    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    await act(() => vi.advanceTimersByTimeAsync(15_000));
    expect(calls.count).toBe(1);
  });

  it("quay lại tab thì tải lại, qua nửa đêm hiện đúng ngày mới", async () => {
    const calls = mockTodayApi([mockToday, { ...mockToday, date: "2027-01-16" }]);
    const { result } = renderToday();
    await waitFor(() => expect(result.current.data?.date).toBe(mockToday.date));

    act(() => {
      focusManager.setFocused(false);
      focusManager.setFocused(true);
    });

    await waitFor(() => expect(result.current.data?.date).toBe("2027-01-16"));
    expect(calls.count).toBe(2);
  });

  it("mở lại trang thì tải lại dù cache còn mới", async () => {
    const calls = mockTodayApi([mockToday, mockTodayLit]);
    const { client, result, unmount } = renderToday();
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    unmount();

    const wrapper = ({ children }: { children: ReactNode }) => (
      <QueryClientProvider client={client}>{children}</QueryClientProvider>
    );
    const second = renderHook(() => useToday(), { wrapper });
    await waitFor(() => expect(second.result.current.data?.streak.lit_today).toBe(true));
    expect(calls.count).toBe(2);
  });

  it("được làm mới cùng mọi dữ liệu luyện tập", async () => {
    const calls = mockTodayApi([mockToday, mockTodayLit]);
    const { client, result } = renderToday();
    await waitFor(() => expect(result.current.data?.streak.lit_today).toBe(false));

    await act(() => client.invalidateQueries({ queryKey: practiceKeys.all }));

    await waitFor(() => expect(result.current.data?.streak.lit_today).toBe(true));
    expect(calls.count).toBe(2);
    expect(practiceKeys.today()).toEqual(["practice", "today"]);
  });

  it("tải lỗi thì trả error", async () => {
    server.use(http.get(`${API}/practice/today`, () => HttpResponse.json({}, { status: 500 })));
    const { result } = renderToday();
    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(result.current.error).toMatchObject({ status: 500 });
  });
});
