/**
 * Tạo dữ liệu riêng cho từng kịch bản E2E phía sinh viên qua API thật
 * (docs/testing-strategy.md mục 5.2): không phụ thuộc tài khoản do seed tạo.
 *
 * Chỉ cần sẵn MỘT tài khoản admin (biến môi trường E2E_ADMIN_EMAIL / E2E_ADMIN_PASSWORD,
 * tạo theo README mục "Tài khoản đầu tiên"). Từ admin, kịch bản tự tạo:
 *   lớp hành chính → giảng viên (đổi mật khẩu tạm) → sinh viên → lớp học phần
 *   → ghi danh → buổi học → bài tập (có function harness hoặc stdin/stdout).
 * Mỗi lần chạy dùng mã ngẫu nhiên nên chạy lại hoặc chạy song song không đụng nhau.
 */

import { request, type APIRequestContext } from "@playwright/test";

export const API_URL = process.env.E2E_API_URL ?? "http://localhost:8000";
const ADMIN_EMAIL = process.env.E2E_ADMIN_EMAIL ?? "";
const ADMIN_PASSWORD = process.env.E2E_ADMIN_PASSWORD ?? "";
/** Lớp hành chính dùng chung cho sinh viên E2E; tạo nếu chưa có. */
const CLASS = { type: "TEST", course_number: 99, department: "E2E" } as const;
const CLASS_ID = `${CLASS.type}.${CLASS.course_number}.${CLASS.department}`;
/** Mật khẩu mới sau khi đổi mật khẩu tạm: đủ 8 ký tự, có chữ hoa, chữ thường, số, ký tự đặc biệt. */
export const NEW_PASSWORD = "E2eNew@2026";

export function requireAdminEnv(): void {
  if (!ADMIN_EMAIL || !ADMIN_PASSWORD) {
    throw new Error(
      "Thiếu E2E_ADMIN_EMAIL / E2E_ADMIN_PASSWORD: E2E cần một tài khoản admin để tự tạo dữ liệu.",
    );
  }
}

/** Chuỗi số ngẫu nhiên, đủ khác nhau giữa các lần chạy và giữa các worker. */
function randomDigits(length: number): string {
  let digits = Date.now().toString().slice(-6);
  while (digits.length < length + 6) digits += Math.floor(Math.random() * 10).toString();
  return digits.slice(-length);
}

const isoDaysFromNow = (days: number) => new Date(Date.now() + days * 86_400_000).toISOString();
/** Ngày theo giờ Việt Nam (backend tính lịch buổi theo +07:00). */
const vnDate = (days: number) =>
  new Date(Date.now() + days * 86_400_000 + 7 * 3_600_000).toISOString().slice(0, 10);

/** Gọi API với access token, ném lỗi kèm body khi status không như mong đợi. */
export class ApiClient {
  constructor(
    private readonly context: APIRequestContext,
    readonly token: string | null = null,
  ) {}

  private headers() {
    return this.token ? { Authorization: `Bearer ${this.token}` } : undefined;
  }

  async call(method: "GET" | "POST" | "PATCH" | "PUT", path: string, data?: unknown) {
    const response = await this.context.fetch(`${API_URL}${path}`, {
      method,
      headers: this.headers(),
      data,
    });
    let body: unknown = null;
    try {
      body = await response.json();
    } catch {
      // body rỗng (204) hoặc không phải JSON
    }
    return { status: response.status(), body: body as Record<string, unknown> & unknown[] };
  }

  async expect<T = Record<string, unknown>>(
    method: "GET" | "POST" | "PATCH" | "PUT",
    path: string,
    data: unknown,
    accepted: number[],
  ): Promise<T> {
    const { status, body } = await this.call(method, path, data);
    if (!accepted.includes(status)) {
      throw new Error(`${method} ${path} -> ${status}: ${JSON.stringify(body)}`);
    }
    return body as T;
  }

  withToken(token: string) {
    return new ApiClient(this.context, token);
  }
}

/** Context gọi API riêng, KHÔNG dùng chung cookie với trình duyệt (tránh xoay vòng refresh cookie của trang). */
export async function newApiContext() {
  return request.newContext();
}

export async function login(api: ApiClient, email: string, password: string): Promise<ApiClient> {
  const body = await api.expect<{ access_token: string }>("POST", "/auth/login", { email, password }, [200]);
  return api.withToken(body.access_token);
}

/** Đăng nhập bằng mật khẩu tạm rồi đổi mật khẩu (backend chặn mọi API khác cho tới khi đổi). */
async function loginAndChangePassword(api: ApiClient, email: string, temporary: string): Promise<ApiClient> {
  const first = await login(api, email, temporary);
  const changed = await first.expect<{ access_token: string }>(
    "POST",
    "/auth/change-password",
    { current_password: temporary, new_password: NEW_PASSWORD, confirm_password: NEW_PASSWORD },
    [200],
  );
  return api.withToken(changed.access_token);
}

export type StudentAccount = {
  userId: string;
  code: string;
  email: string;
  /** Mật khẩu tạm = MSSV; sinh viên chưa đăng nhập lần nào. */
  temporaryPassword: string;
};

export type LessonProblem = { id: number; title: string };

export type World = {
  courseId: string;
  courseName: string;
  lessonId: number;
  lessonName: string;
  problems: Record<string, LessonProblem>;
  students: StudentAccount[];
};

/** Đề bài thêm vào buổi học. `function_name` = null là bài stdin/stdout. */
export type ProblemSpec = {
  key: string;
  title: string;
  function_name: string | null;
  description: string;
  starter_codes: Record<string, string>;
  testcases: { input: unknown; expected_output: unknown; is_sample?: boolean }[];
};

/** Backend bắt buộc bài có ít nhất 3 testcase mẫu (MIN_SAMPLE_TESTCASES ở problems/schemas.py). */
const MIN_SAMPLE_TESTCASES = 3;

/** Bài function harness: sum_two(a, b) = a + b. Java không hỗ trợ function mode. */
export function sumTwoFunctionProblem(suffix: string): ProblemSpec {
  const pairs: [number, number][] = [
    [1, 2], [10, -4], [0, 0], [123456, 654321], [-5, -7],
    [999, 1], [42, 58], [-1000000, 1000000], [7, 8], [314, 159],
  ];
  return {
    key: "sumFunction",
    title: `E2E Tổng hai số (hàm) ${suffix}`,
    function_name: "sum_two",
    description: "Viết hàm sum_two(a, b) trả về tổng của hai số nguyên a và b.",
    starter_codes: {
      python: "def sum_two(a, b):\n    pass\n",
      javascript: "function sum_two(a, b) {\n}\n",
      c: "int sum_two(int a, int b) {\n    return 0;\n}\n",
      cpp: "int sum_two(int a, int b) {\n    return 0;\n}\n",
    },
    testcases: pairs.map(([a, b], index) => ({
      input: [a, b],
      expected_output: a + b,
      is_sample: index < MIN_SAMPLE_TESTCASES,
    })),
  };
}

/** Bài stdin/stdout: đọc hai số trên một dòng, in tổng. Mọi ngôn ngữ (kể cả Java) đều nộp được. */
export function sumTwoStdinProblem(suffix: string): ProblemSpec {
  const pairs: [number, number][] = [
    [3, 4], [10, 20], [0, 0], [-1, 1], [100, 200],
    [5, 5], [-9, -9], [12345, 54321], [1, 1000], [77, 23],
  ];
  return {
    key: "sumStdin",
    title: `E2E Tổng hai số (stdin) ${suffix}`,
    function_name: null,
    description: "Đọc hai số nguyên a, b trên một dòng và in ra a + b.",
    starter_codes: {},
    testcases: pairs.map(([a, b], index) => ({
      input: `${a} ${b}\n`,
      expected_output: `${a + b}\n`,
      is_sample: index < MIN_SAMPLE_TESTCASES,
    })),
  };
}

async function ensureClass(admin: ApiClient) {
  const { status, body } = await admin.call("POST", "/classes", CLASS);
  // 409: lớp đã có từ lần chạy trước.
  if (status !== 201 && status !== 409) {
    throw new Error(`POST /classes -> ${status}: ${JSON.stringify(body)}`);
  }
}

/**
 * Tạo trọn một "thế giới" cho kịch bản: giảng viên, `studentCount` sinh viên mới (chưa
 * đăng nhập lần nào), một lớp học phần đang mở, một buổi học đang mở chứa các bài `problems`.
 */
export async function createWorld(options: {
  problems: ProblemSpec[];
  studentCount?: number;
}): Promise<World> {
  requireAdminEnv();
  // Context chỉ sống trong lúc dựng dữ liệu. Không giữ context tạo ở beforeAll qua nhiều
  // test: với trace "retain-on-failure", Playwright ghi request của context đó vào trace
  // của test đang chạy rồi xoá file khi test pass, test sau dùng lại context sẽ lỗi ENOENT.
  const context = await newApiContext();
  try {
    return await buildWorld(new ApiClient(context), options);
  } finally {
    await context.dispose();
  }
}

async function buildWorld(
  anonymous: ApiClient,
  options: { problems: ProblemSpec[]; studentCount?: number },
): Promise<World> {
  const admin = await login(anonymous, ADMIN_EMAIL, ADMIN_PASSWORD);
  await ensureClass(admin);

  const suffix = randomDigits(8);

  // Giảng viên mới: mật khẩu tạm là email.
  const teacherEmail = `gv.e2e.${suffix}@st.utc2.edu.vn`;
  await admin.expect("POST", "/teachers", { full_name: `Giảng viên E2E ${suffix}`, email: teacherEmail }, [201]);
  const teacher = await loginAndChangePassword(anonymous, teacherEmail, teacherEmail);

  const students: StudentAccount[] = [];
  for (let index = 0; index < (options.studentCount ?? 1); index += 1) {
    const code = `9${randomDigits(9)}`;
    const email = `${code}@st.utc2.edu.vn`;
    const created = await teacher.expect<{ user_id: string }>(
      "POST",
      "/students",
      { student_code: code, full_name: `Sinh viên E2E ${code}`, email, class_id: CLASS_ID },
      [201],
    );
    students.push({ userId: created.user_id, code, email, temporaryPassword: code });
  }

  const courseId = `E2E${suffix}`;
  const courseName = `Lớp E2E ${suffix}`;
  await teacher.expect(
    "POST",
    "/courses",
    {
      course_id: courseId,
      course_name: courseName,
      term: "HK1-2026",
      start_date: isoDaysFromNow(-1),
      end_date: isoDaysFromNow(60),
    },
    [201],
  );
  for (const student of students) {
    await teacher.expect("POST", `/courses/${courseId}/enrollments`, { student_id: student.userId }, [200, 201]);
  }

  const lessonName = `Buổi E2E ${suffix}`;
  const course = await teacher.expect<{ sessions: { id: number; title: string }[] }>(
    "POST",
    `/courses/${courseId}/lessons`,
    { lesson_name: lessonName, start_date: vnDate(-1), end_date: vnDate(14), problem_ids: [] },
    [201],
  );
  const lesson = course.sessions.find((item) => item.title === lessonName);
  if (!lesson) throw new Error(`Không thấy buổi học vừa tạo: ${JSON.stringify(course)}`);

  const problems: Record<string, LessonProblem> = {};
  for (const spec of options.problems) {
    // Lịch của bài trong buổi luôn theo buổi; start/end trong body bị bỏ qua nhưng vẫn bắt buộc.
    const created = await teacher.expect<{ id: number; title: string }>(
      "POST",
      `/courses/${courseId}/lessons/${lesson.id}/problems/new`,
      {
        title: spec.title,
        function_name: spec.function_name,
        description: spec.description,
        constraints: "-10^9 <= a, b <= 10^9",
        level: "easy",
        time_limit_seconds: 2,
        starter_codes: spec.starter_codes,
        start_datetime: isoDaysFromNow(-1),
        end_datetime: isoDaysFromNow(14),
        testcases: spec.testcases,
      },
      [201],
    );
    problems[spec.key] = { id: created.id, title: created.title };
  }

  return {
    courseId,
    courseName,
    lessonId: lesson.id,
    lessonName,
    problems,
    students,
  };
}

export type SubmissionResult = {
  submission_id: number;
  status: string;
  passed_count: number;
  total_testcases: number;
  compile_output: string | null;
};

const FINAL_STATUSES_EXCLUDED = new Set(["pending", "processing"]);

/** Nộp bài qua API rồi chờ chấm xong; trả về kết quả cuối (status, score, ...). */
export async function submitAndWait(
  student: ApiClient,
  world: Pick<World, "courseId" | "lessonId">,
  problemId: number,
  language: string,
  code: string,
  timeoutMs = 120_000,
): Promise<SubmissionResult> {
  const submitted = await student.expect<{ submission_id: number }>(
    "POST",
    `/courses/${world.courseId}/lessons/${world.lessonId}/problems/${problemId}/submissions`,
    { language, code },
    [202],
  );
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const result = await student.expect<SubmissionResult>(
      "GET",
      `/submissions/${submitted.submission_id}/result`,
      undefined,
      [200],
    );
    if (!FINAL_STATUSES_EXCLUDED.has(result.status)) {
      return result;
    }
    await new Promise((resolve) => setTimeout(resolve, 1000));
  }
  throw new Error(`Bài nộp #${submitted.submission_id} chưa chấm xong sau ${timeoutMs / 1000}s`);
}

/** Backend có gọi được Ollama và có sẵn model không (admin `GET /ai/test-connection`). */
export async function aiServerReady(): Promise<boolean> {
  requireAdminEnv();
  const context = await newApiContext();
  try {
    const admin = await login(new ApiClient(context), ADMIN_EMAIL, ADMIN_PASSWORD);
    const { status, body } = await admin.call("GET", "/ai/test-connection");
    return status === 200 && body.model_available === true;
  } finally {
    await context.dispose();
  }
}

/**
 * Sinh viên mới: đăng nhập lần đầu và đổi mật khẩu qua API (dùng khi kịch bản không test
 * luồng đổi mật khẩu). Trả về access token; mỗi test tự dựng client từ fixture `request`
 * của nó: `new ApiClient(request, token)`.
 */
export async function activateStudent(student: StudentAccount): Promise<string> {
  const context = await newApiContext();
  try {
    const api = await loginAndChangePassword(new ApiClient(context), student.email, student.temporaryPassword);
    return api.token!;
  } finally {
    await context.dispose();
  }
}
