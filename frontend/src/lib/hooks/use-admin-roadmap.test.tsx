import type { ReactNode } from "react";
import { describe, expect, it } from "vitest";
import { act, renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { http, HttpResponse } from "msw";

import {
  useAdminStage,
  useAdminStages,
  useDeleteStage,
  useReorderStages,
  useSetPracticeEnabled,
  useUpdateStage,
} from "./use-admin-roadmap";
import { mockAdminStages } from "@/test/fixtures/practice";
import { server } from "@/test/mocks/server";

const API = "http://localhost:8000";

function wrapper({ children }: { children: ReactNode }) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

describe("useAdminStage", () => {
  it("lấy chặng từ danh sách; không có thì trả null", async () => {
    const { result } = renderHook(() => ({ found: useAdminStage(2), missing: useAdminStage(99) }), { wrapper });
    await waitFor(() => expect(result.current.found.data?.title_vi).toBe("Mảng và chuỗi"));
    expect(result.current.missing.data).toBeNull();
  });
});

describe("mutation của Admin", () => {
  it("sửa, đổi thứ tự và xoá đều cập nhật danh sách theo server", async () => {
    let stages = mockAdminStages;
    server.use(
      http.get(`${API}/admin/roadmap/stages`, () => HttpResponse.json(stages)),
      http.patch(`${API}/admin/roadmap/stages/2`, () => {
        stages = [stages[0], { ...stages[1], title_vi: "Tên mới" }];
        return HttpResponse.json(stages[1]);
      }),
      http.patch(`${API}/admin/roadmap/stages/reorder`, () => {
        stages = [stages[1], stages[0]];
        return HttpResponse.json(stages);
      }),
      http.delete(`${API}/admin/roadmap/stages/2`, () => {
        stages = stages.filter((stage) => stage.stage_id !== 2);
        return new HttpResponse(null, { status: 204 });
      }),
    );
    const { result } = renderHook(
      () => ({ list: useAdminStages(), update: useUpdateStage(), reorder: useReorderStages(), remove: useDeleteStage() }),
      { wrapper },
    );
    const titles = () => result.current.list.data?.map((stage) => stage.title_vi);
    await waitFor(() => expect(titles()).toEqual(["Khởi động", "Mảng và chuỗi"]));

    await act(() => result.current.update.mutateAsync({ stageId: 2, data: { title_vi: "Tên mới" } }));
    await waitFor(() => expect(titles()).toEqual(["Khởi động", "Tên mới"]));
    await act(() => result.current.reorder.mutateAsync([2, 1]));
    await waitFor(() => expect(titles()).toEqual(["Tên mới", "Khởi động"]));
    await act(() => result.current.remove.mutateAsync(2));
    await waitFor(() => expect(titles()).toEqual(["Khởi động"]));
  });

  it("bật/tắt luyện tập chỉ gửi practice_enabled", async () => {
    let body: unknown;
    server.use(
      http.patch(`${API}/problems/5`, async ({ request }) => {
        body = await request.json();
        return HttpResponse.json({ id: 5, practice_enabled: false });
      }),
    );
    const { result } = renderHook(() => useSetPracticeEnabled(5), { wrapper });
    await act(() => result.current.mutateAsync(false));
    expect(body).toEqual({ practice_enabled: false });
  });
});
