import type { ReactNode } from "react";
import { describe, expect, it } from "vitest";
import { act, renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { http, HttpResponse } from "msw";

import {
  usePracticeProblem,
  usePracticeStage,
  usePracticeSubmission,
  useRegradePracticeSubmission,
  useRoadmap,
  useSubmitPracticeCode,
} from "./use-practice";
import { mockPracticeProblem, mockPracticeSubmissionDetail, mockRoadmap, mockStageDetail } from "@/test/fixtures/practice";
import { server } from "@/test/mocks/server";

const API = "http://localhost:8000";
const CODE = { code: "print(1)", language: "python" };

function wrapper({ children }: { children: ReactNode }) {
  // staleTime dài: dữ liệu chỉ được tải lại khi hook chủ động làm mới.
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: Infinity } } });
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

/** Đếm số lần tải lộ trình/chặng; kết quả chấm trả lần lượt theo `statuses`. */
function mockApi(statuses: string[]) {
  const counts = { roadmap: 0, stage: 0, result: 0 };
  server.use(
    http.get(`${API}/practice/roadmap`, () => { counts.roadmap += 1; return HttpResponse.json(mockRoadmap); }),
    http.get(`${API}/practice/stages/2`, () => { counts.stage += 1; return HttpResponse.json(mockStageDetail); }),
    http.post(`${API}/practice/problems/102/submissions`, () =>
      HttpResponse.json({ submission_id: 77, status: "pending" }, { status: 202 })),
    http.post(`${API}/practice/submissions/77/regrade`, () =>
      HttpResponse.json({ submission_id: 77, status: "pending" }, { status: 202 })),
    http.get(`${API}/submissions/77/result`, () => {
      const status = statuses[Math.min(counts.result, statuses.length - 1)];
      counts.result += 1;
      return HttpResponse.json({ submission_id: 77, status, passed_count: 0, total_testcases: 10, compile_output: null });
    }),
  );
  return counts;
}

function renderPracticeHooks() {
  return renderHook(
    () => ({
      roadmap: useRoadmap(),
      stage: usePracticeStage(2),
      submit: useSubmitPracticeCode(102),
      regrade: useRegradePracticeSubmission(),
    }),
    { wrapper: wrapper },
  );
}

describe("useSubmitPracticeCode", () => {
  it("chỉ làm mới lộ trình và chặng khi có kết quả cuối", async () => {
    const counts = mockApi(["pending", "accepted"]);
    const { result } = renderPracticeHooks();
    await waitFor(() => expect(result.current.stage.isSuccess && result.current.roadmap.isSuccess).toBe(true));

    await act(() => result.current.submit.mutateAsync(CODE));
    await waitFor(() => expect(counts.result).toBe(1));
    expect(counts).toMatchObject({ roadmap: 1, stage: 1 });

    await waitFor(() => expect(counts).toEqual({ roadmap: 2, stage: 2, result: 2 }), { timeout: 4000 });
  });

  it("chấm lại bài internal_error: theo dõi tiếp và làm mới khi chấm xong", async () => {
    const counts = mockApi(["internal_error", "pending", "accepted"]);
    const { result } = renderPracticeHooks();
    await waitFor(() => expect(result.current.stage.isSuccess && result.current.roadmap.isSuccess).toBe(true));
    await act(() => result.current.submit.mutateAsync(CODE));
    await waitFor(() => expect(counts.roadmap).toBe(2));

    await act(() => result.current.regrade.mutateAsync(77));

    await waitFor(() => expect(counts).toEqual({ roadmap: 3, stage: 3, result: 3 }), { timeout: 4000 });
  });

  it("nộp bị từ chối thì không theo dõi kết quả", async () => {
    const counts = mockApi(["accepted"]);
    server.use(
      http.post(`${API}/practice/problems/102/submissions`, () =>
        HttpResponse.json({ error_code: "CONFLICT", message: "Đang có bài chờ chấm" }, { status: 409 })),
    );
    const { result } = renderPracticeHooks();

    await act(() => expect(result.current.submit.mutateAsync(CODE)).rejects.toMatchObject({ status: 409 }));
    expect(counts.result).toBe(0);
  });
});

describe("usePracticeSubmission", () => {
  it("tự tải lại khi đang chấm và dừng khi có kết quả cuối", async () => {
    let calls = 0;
    server.use(
      http.get(`${API}/practice/submissions/77`, () => {
        calls += 1;
        return HttpResponse.json({ ...mockPracticeSubmissionDetail, id: 77, status: calls === 1 ? "processing" : "accepted" });
      }),
    );
    const { result } = renderHook(() => usePracticeSubmission(77), { wrapper });

    await waitFor(() => expect(result.current.data?.status).toBe("processing"));
    await waitFor(() => expect(result.current.data?.status).toBe("accepted"), { timeout: 4000 });
  });

  it("chưa có id thì không gọi API", () => {
    const { result } = renderHook(() => usePracticeSubmission(undefined), { wrapper });
    expect(result.current.fetchStatus).toBe("idle");
  });
});

describe("usePracticeProblem", () => {
  it("mở lại trang thì tải lại đề dù cache còn mới", async () => {
    let calls = 0;
    server.use(
      http.get(`${API}/practice/problems/102`, () => {
        calls += 1;
        return HttpResponse.json({ ...mockPracticeProblem, solved: calls > 1 });
      }),
    );
    const client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: Infinity } } });
    const shared = ({ children }: { children: ReactNode }) => <QueryClientProvider client={client}>{children}</QueryClientProvider>;
    const first = renderHook(() => usePracticeProblem(102), { wrapper: shared });
    await waitFor(() => expect(first.result.current.data?.solved).toBe(false));
    first.unmount();

    const second = renderHook(() => usePracticeProblem(102), { wrapper: shared });
    await waitFor(() => expect(second.result.current.data?.solved).toBe(true));
  });
});
