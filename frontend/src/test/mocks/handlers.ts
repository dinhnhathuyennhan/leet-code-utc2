import { http, HttpResponse } from "msw";
import { mockCoursesRaw } from "../fixtures/courses";
import {
  mockAdminStages,
  mockPracticeProblem,
  mockPracticeSubmissionDetail,
  mockPracticeSubmissions,
  mockRoadmap,
  mockRoadmapHealth,
  mockStageDetail,
  mockToday,
} from "../fixtures/practice";
import { mockTags } from "../fixtures/problems";

const API = "http://localhost:8000";

let accessTokenCounter = 0;

function makeMockJwt(payload: Record<string, unknown>): string {
  const header = btoa(JSON.stringify({ alg: "HS256", typ: "JWT" })).replace(/=+$/, "");
  const body = btoa(JSON.stringify(payload))
    .replace(/=+$/, "")
    .replace(/\+/g, "-")
    .replace(/\//g, "_");
  return `${header}.${body}.mock-sig`;
}

function makeAccessToken(userId: string, role: number): string {
  accessTokenCounter += 1;
  const now = Math.floor(Date.now() / 1000);
  return makeMockJwt({
    sub: userId,
    role,
    tv: accessTokenCounter,
    type: "access",
    iat: now,
    exp: now + 3600,
  });
}

const MOCK_USER = {
  user_id: "stu-001",
  role_id: 3,
  full_name: "Sinh viên Test",
  email: "student@utc2.edu.vn",
  must_change_password: false,
};

function notFound() {
  return HttpResponse.json({ error_code: "NOT_FOUND", message: "Không tìm thấy" }, { status: 404 });
}

function adminStageResponse(stageId: unknown, changes: object) {
  const stage = mockAdminStages.find((item) => item.stage_id === Number(stageId));
  return stage ? HttpResponse.json({ ...stage, ...changes }) : notFound();
}

export const handlers = [
  // ─── Auth ───────────────────────────────────────────
  http.post(`${API}/auth/login`, async ({ request }) => {
    const body = (await request.json()) as { email: string; password: string };
    if (!body.email || !body.password) {
      return HttpResponse.json({ detail: "Email and password required" }, { status: 400 });
    }
    return HttpResponse.json({
      access_token: makeAccessToken(MOCK_USER.user_id, MOCK_USER.role_id),
      user: { ...MOCK_USER, email: body.email },
    });
  }),

  http.post(`${API}/auth/refresh-access-token`, () => {
    return HttpResponse.json({
      access_token: makeAccessToken(MOCK_USER.user_id, MOCK_USER.role_id),
    });
  }),

  http.post(`${API}/auth/logout`, () => {
    return new HttpResponse(null, { status: 204 });
  }),

  // ─── Student dashboard ──────────────────────────────
  /**
   * BE trả về `courses: CourseResponseRaw[]` — FE sẽ gọi `toCourseSummary` để
   * map sang `CourseSummary`. Mock này phải trả RAW shape (course_id, course_name).
   */
  http.get(`${API}/students/:studentId/dashboard`, () => {
    return HttpResponse.json({
      total_classes: mockCoursesRaw.length,
      completed_problems: 12,
      total_problems: 30,
      average_score: 8.4,
      courses: mockCoursesRaw, // raw shape — FE tự transform
    });
  }),

  http.get(`${API}/api/v1/student/overview`, () => {
    return HttpResponse.json({
      total_classes: mockCoursesRaw.length,
      completed_problems: 12,
      total_problems: 30,
      average_score: 8.4,
      courses: mockCoursesRaw,
    });
  }),

  http.get(`${API}/api/v1/student/courses`, () => {
    return HttpResponse.json(mockCoursesRaw);
  }),

  http.get(`${API}/api/v1/courses/:id`, ({ params }) => {
    const course = mockCoursesRaw.find((c) => c.course_id === params.id);
    if (!course) {
      return HttpResponse.json({ detail: "Not found" }, { status: 404 });
    }
    return HttpResponse.json(course);
  }),

  // ─── Problem ────────────────────────────────────────
  http.get(`${API}/tags`, () => HttpResponse.json(mockTags)),

  // Số lượt AI review mặc định: còn đủ lượt. Test cần trạng thái khác thì server.use().
  http.get(`${API}/ai/review/:id/usage`, () =>
    HttpResponse.json({ limit: 3, used: 0, remaining: 3 }),
  ),

  // ─── Luyện tập (sinh viên) ──────────────────────────
  // Dữ liệu cố định, không lưu thay đổi. Test cần trạng thái khác thì server.use().
  http.get(`${API}/practice/roadmap`, () => HttpResponse.json(mockRoadmap)),
  http.get(`${API}/practice/today`, () => HttpResponse.json(mockToday)),
  http.get(`${API}/practice/stages/:stageId`, ({ params }) => {
    const stage = mockRoadmap.stages.find((item) => item.stage_id === Number(params.stageId));
    if (!stage) return notFound();
    if (stage.status === "locked") {
      return HttpResponse.json({ error_code: "STAGE_LOCKED", message: "Chặng này chưa mở" }, { status: 403 });
    }
    return HttpResponse.json({ ...mockStageDetail, ...stage });
  }),
  http.get(`${API}/practice/problems/:problemId`, ({ params }) =>
    HttpResponse.json({ ...mockPracticeProblem, id: Number(params.problemId) }),
  ),
  http.post(`${API}/practice/problems/:problemId/run`, () =>
    HttpResponse.json({ status: "accepted", compile_output: null, cases: [], review_token: null }),
  ),
  http.post(`${API}/practice/problems/:problemId/submissions`, () =>
    HttpResponse.json({ submission_id: 903, status: "pending" }, { status: 202 }),
  ),
  http.get(`${API}/submissions/903/result`, () =>
    HttpResponse.json({ submission_id: 903, status: "accepted", passed_count: 10, total_testcases: 10, compile_output: null }),
  ),
  http.get(`${API}/practice/submissions`, ({ request }) => {
    const query = new URL(request.url).searchParams;
    const page = Number(query.get("page") ?? 1);
    const pageSize = Number(query.get("page_size") ?? 20);
    const problemId = query.get("problem_id");
    const matched = mockPracticeSubmissions.filter((item) => !problemId || item.problem_id === Number(problemId));
    return HttpResponse.json({
      items: matched.slice((page - 1) * pageSize, page * pageSize), total: matched.length, page, page_size: pageSize,
    });
  }),
  http.get(`${API}/practice/submissions/:submissionId`, ({ params }) => {
    const item = mockPracticeSubmissions.find((submission) => submission.id === Number(params.submissionId));
    return item ? HttpResponse.json({ ...mockPracticeSubmissionDetail, ...item }) : notFound();
  }),
  http.post(`${API}/practice/submissions/:submissionId/regrade`, ({ params }) =>
    HttpResponse.json({ submission_id: Number(params.submissionId), status: "pending" }, { status: 202 }),
  ),

  // ─── Lộ trình (Admin) ───────────────────────────────
  http.get(`${API}/admin/roadmap/stages`, () => HttpResponse.json(mockAdminStages)),
  http.post(`${API}/admin/roadmap/stages`, async ({ request }) => {
    const data = (await request.json()) as object;
    return HttpResponse.json(
      { ...mockAdminStages[1], items: [], stage_id: 3, position: 3, ...data },
      { status: 201 },
    );
  }),
  // Khai báo trước `/:stageId` như backend.
  http.patch(`${API}/admin/roadmap/stages/reorder`, async ({ request }) => {
    const { order } = (await request.json()) as { order: number[] };
    return HttpResponse.json(
      order.map((id, index) => ({ ...mockAdminStages.find((stage) => stage.stage_id === id), position: index + 1 })),
    );
  }),
  http.patch(`${API}/admin/roadmap/stages/:stageId`, async ({ params, request }) =>
    adminStageResponse(params.stageId, (await request.json()) as object),
  ),
  http.delete(`${API}/admin/roadmap/stages/:stageId`, () => new HttpResponse(null, { status: 204 })),
  http.put(`${API}/admin/roadmap/stages/:stageId/items`, async ({ params, request }) => {
    const { items } = (await request.json()) as { items: { problem_id: number; section: string }[] };
    return adminStageResponse(params.stageId, {
      items: items.map((item) => ({
        title: `Bài ${item.problem_id}`, level: "easy", practice_enabled: true, total_number_testcase: 10, ...item,
      })),
    });
  }),
  http.post(`${API}/admin/roadmap/stages/:stageId/publish`, ({ params }) =>
    adminStageResponse(params.stageId, { status: "published" }),
  ),
  http.post(`${API}/admin/roadmap/stages/:stageId/unpublish`, ({ params }) =>
    adminStageResponse(params.stageId, { status: "draft" }),
  ),
  http.get(`${API}/admin/roadmap/health`, () => HttpResponse.json(mockRoadmapHealth)),
  http.post(`${API}/admin/practice/problems/:problemId/rejudge`, () => HttpResponse.json({ queued: 3 })),
];
