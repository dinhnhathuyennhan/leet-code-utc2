import { describe, expect, it } from "vitest";
import { http, HttpResponse } from "msw";

import {
  createStage,
  deleteStage,
  getAdminStages,
  getRoadmapHealth,
  publishStage,
  rejudgeProblem,
  reorderStages,
  replaceStageItems,
  unpublishStage,
  updateStage,
} from "./admin-roadmap";
import { mockAdminStages } from "@/test/fixtures/practice";
import { server } from "@/test/mocks/server";

const API = "http://localhost:8000";

describe("admin roadmap API", () => {
  it("giữ nguyên các field null của publish_issues", async () => {
    const stages = await getAdminStages();
    expect(stages[1].publish_issues[2]).toEqual({
      code: "MISSING_READING_VI", current: null, required: null, problem_id: null,
    });
    expect((await getRoadmapHealth()).stages[1].publish_issues).toHaveLength(6);
  });

  it("gọi đúng method, đường dẫn và body", async () => {
    const calls: [string, string, unknown][] = [];
    server.use(
      http.all(`${API}/admin/*`, async ({ request }) => {
        const text = await request.text();
        calls.push([request.method, new URL(request.url).pathname, text ? JSON.parse(text) : null]);
        if (request.method === "DELETE") return new HttpResponse(null, { status: 204 });
        return HttpResponse.json(mockAdminStages[0]);
      }),
    );
    const items = [{ problem_id: 5, section: "apply" as const }];

    await createStage({ title_vi: "A", title_en: "B" });
    await updateStage(2, { summary_vi: "" });
    await deleteStage(2);
    await replaceStageItems(2, items);
    await reorderStages([2, 1]);
    await publishStage(2);
    await unpublishStage(2);
    await rejudgeProblem(9);

    expect(calls).toEqual([
      ["POST", "/admin/roadmap/stages", { title_vi: "A", title_en: "B" }],
      ["PATCH", "/admin/roadmap/stages/2", { summary_vi: "" }],
      ["DELETE", "/admin/roadmap/stages/2", null],
      ["PUT", "/admin/roadmap/stages/2/items", { items }],
      ["PATCH", "/admin/roadmap/stages/reorder", { order: [2, 1] }],
      ["POST", "/admin/roadmap/stages/2/publish", null],
      ["POST", "/admin/roadmap/stages/2/unpublish", null],
      ["POST", "/admin/practice/problems/9/rejudge", null],
    ]);
  });

  it("409 khi công bố: giữ thông báo của backend", async () => {
    server.use(
      http.post(`${API}/admin/roadmap/stages/2/publish`, () =>
        HttpResponse.json({ error_code: "CONFLICT", message: "Chặng chưa đủ điều kiện công bố" }, { status: 409 })),
    );
    await expect(publishStage(2)).rejects.toMatchObject({ status: 409, detail: "Chặng chưa đủ điều kiện công bố" });
  });
});
