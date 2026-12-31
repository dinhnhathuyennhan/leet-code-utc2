import { describe, expect, it } from "vitest";
import { http, HttpResponse } from "msw";

import { ApiError } from "@/lib/api/error";
import {
  getPracticeProblem,
  getPracticeStage,
  getPracticeSubmission,
  getPracticeSubmissions,
  getRoadmap,
  regradePracticeSubmission,
  runPracticeCode,
  submitPracticeCode,
} from "./practice";
import { mockPracticeProblem, mockRoadmapStages } from "@/test/fixtures/practice";
import { server } from "@/test/mocks/server";

const API = "http://localhost:8000";
const CODE = { code: "print(1)", language: "python" };

describe("practice API", () => {
  it("giữ nguyên các field null của lộ trình và đề bài", async () => {
    server.use(
      http.get(`${API}/practice/roadmap`, () =>
        HttpResponse.json({ stages: [{ ...mockRoadmapStages[1], passed_via: null }], current_stage_id: null })),
      http.get(`${API}/practice/problems/102`, () =>
        HttpResponse.json({ ...mockPracticeProblem, hint: null, complexity: null, stage_id: null })),
    );

    const roadmap = await getRoadmap();
    expect(roadmap.current_stage_id).toBeNull();
    expect(roadmap.stages[0].passed_via).toBeNull();
    expect(await getPracticeProblem(102)).toMatchObject({ hint: null, complexity: null, stage_id: null });
  });

  it("gọi đúng đường dẫn và body khi chạy thử, nộp, chấm lại", async () => {
    const calls: { path: string; body: string }[] = [];
    const record = async (request: Request) => {
      calls.push({ path: new URL(request.url).pathname, body: await request.text() });
    };
    server.use(
      http.post(`${API}/practice/problems/102/run`, async ({ request }) => {
        await record(request);
        return HttpResponse.json({ status: "accepted", compile_output: null, cases: [], review_token: null });
      }),
      http.post(`${API}/practice/problems/102/submissions`, async ({ request }) => {
        await record(request);
        return HttpResponse.json({ submission_id: 7, status: "pending" }, { status: 202 });
      }),
      http.post(`${API}/practice/submissions/7/regrade`, async ({ request }) => {
        await record(request);
        return HttpResponse.json({ submission_id: 7, status: "pending" }, { status: 202 });
      }),
    );

    await runPracticeCode(102, CODE);
    expect(await submitPracticeCode(102, CODE)).toEqual({ submission_id: 7, status: "pending" });
    expect(await regradePracticeSubmission(7)).toEqual({ submission_id: 7, status: "pending" });
    expect(calls.map((call) => call.path)).toEqual([
      "/practice/problems/102/run",
      "/practice/problems/102/submissions",
      "/practice/submissions/7/regrade",
    ]);
    expect(JSON.parse(calls[1].body)).toEqual(CODE);
  });

  it("lịch sử chỉ gửi tham số có giá trị", async () => {
    const queries: string[] = [];
    server.use(
      http.get(`${API}/practice/submissions`, ({ request }) => {
        queries.push(new URL(request.url).search);
        return HttpResponse.json({ items: [], total: 0, page: 1, page_size: 20 });
      }),
    );

    await getPracticeSubmissions();
    await getPracticeSubmissions({ problem_id: 102, page: 2, page_size: 10 });
    expect(queries).toEqual(["", "?problem_id=102&page=2&page_size=10"]);
  });

  it("chi tiết bài nộp giữ compile_output và time null", async () => {
    const detail = await getPracticeSubmission(902);
    expect(detail.compile_output).toBeNull();
    expect(detail.testcase_results[1].time).toBeNull();
  });

  it("chặng còn khoá: ApiError 403 kèm thông báo của backend", async () => {
    server.use(
      http.get(`${API}/practice/stages/3`, () =>
        HttpResponse.json({ error_code: "FORBIDDEN", message: "Chặng này chưa mở" }, { status: 403 })),
    );

    const error = await getPracticeStage(3).catch((reason: unknown) => reason);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 403, detail: "Chặng này chưa mở" });
  });
});
