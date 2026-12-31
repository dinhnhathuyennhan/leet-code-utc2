import type { CourseApiRecord } from "@/lib/types/course";
import type { ProblemSignature, ProblemTag } from "@/lib/types/problem";

export interface AdminClass {
  class_id: string;
  type: string;
  course_number: number;
  department: string;
  student_count: number;
}

export interface AdminEnrollment {
  enrollment_id: number;
  /** UUID `user_id` — chỉ dùng để gọi API, không hiển thị. */
  student_id: string;
  /** MSSV hiển thị cho người dùng. */
  student_code: string | null;
  full_name: string;
  email: string;
}

export interface AdminTestcase {
  id: number;
  input: unknown;
  expected_output: unknown;
  is_sample: boolean;
  /** Luôn là JSON: mảng đối số + giá trị kết quả (chế độ stdin/stdout đã bỏ). */
  input_type: "json_args";
  expected_output_type: "json";
  /** Chỉ có trong chi tiết bài nộp: kết quả chấm thật của test này. */
  status?: string | null;
  time?: number | null;
}

export interface AdminTestcasePayload {
  input: unknown[];
  expected_output: unknown;
  is_sample: boolean;
  input_type: "json_args";
  expected_output_type: "json";
}

export interface AdminPreviewResult {
  status: string;
  compile_output: string | null;
  review_token?: string | null;
  cases: Array<{
    index: number;
    status: string;
    input: unknown;
    expected_output: unknown;
    actual_output: unknown | null;
    stderr: string | null;
    time: number | null;
  }>;
}

export interface AdminAIReview {
  time_complexity: string;
  space_complexity: string;
  complexity_explanation: string;
  issues: string[];
  optimization: {
    is_optimizable: boolean;
    suggestion: string;
    expected_time_complexity: string;
    expected_space_complexity: string;
  };
  summary: string;
}

export interface AdminAIConnection {
  connected: boolean;
  model: string;
  model_available: boolean;
}

export interface AdminProblem {
  id: number;
  lesson_id: number | null;
  course_id: string | null;
  code: string | null;
  title: string;
  /** `null` với đề cũ tạo trước khi chuyển sang chữ ký: không Run/Submit được cho tới khi import lại. */
  signature: ProblemSignature | null;
  /** Luôn bằng `signature.function_name`. */
  function_name: string | null;
  tags: ProblemTag[];
  description: string;
  constraints: string;
  level: string;
  hint: string | null;
  complexity: string | null;
  time_limit_seconds: number;
  total_number_testcase: number;
  start_datetime: string;
  end_datetime: string;
  /** Sinh từ chữ ký (Python); chỉ đọc. */
  starter_code: string;
  /** Sinh từ chữ ký cho từng ngôn ngữ hỗ trợ; chỉ đọc. */
  starter_codes: Record<string, string>;
  testcases: AdminTestcase[];
  supported_languages: string[];
  /** Đang bật cho khu luyện tập; `null` với Sinh viên. */
  practice_enabled: boolean | null;
  /** `true` khi bài thuộc chặng ĐÃ công bố, tính cả bản sao trên lớp còn liên kết với bài đó; `null` với Sinh viên. */
  in_roadmap: boolean | null;
}

export interface AdminProblemItem {
  id: number;
  code: string | null;
  title: string;
  level: string;
  lesson_id: number | null;
  total_number_testcase: number;
  tags: ProblemTag[];
  supported_languages: string[];
  /** Đang bật cho khu luyện tập; `null` với Sinh viên. */
  practice_enabled: boolean | null;
  /** `true` khi bài thuộc chặng ĐÃ công bố, tính cả bản sao trên lớp còn liên kết với bài đó; `null` với Sinh viên. */
  in_roadmap: boolean | null;
}

export interface AdminProblemList {
  items: AdminProblemItem[];
  total: number;
  page: number;
  page_size: number;
}

export interface AdminProblemPayload {
  title: string;
  report: string | null;
  signature: ProblemSignature;
  tags: string[];
  description: string;
  constraints: string;
  level: "easy" | "medium" | "hard";
  time_limit_seconds: number;
  start_datetime: string;
  end_datetime: string;
  hint: string | null;
  complexity: string | null;
  testcases: Array<{ input: unknown; expected_output: unknown; is_sample: boolean }>;
}

/** Body PATCH bài ngân hàng: chỉ gửi field thay đổi. */
export type AdminProblemUpdate = Partial<AdminProblemPayload> & { practice_enabled?: boolean };

export interface AdminLesson {
  id: number;
  order: number;
  title: string;
  course_code: string;
  course_name: string;
  start_date: string;
  end_date: string;
  deadline_notice: string;
  submitted_students: number | null;
  total_students: number | null;
  stats: { submission_rate: number; completed_students: number; avg_score: number } | null;
  exercises: Array<Omit<AdminProblem, "lesson_id" | "course_id" | "code" | "start_datetime" | "end_datetime" | "practice_enabled" | "in_roadmap"> & {
    order: number; report: string | null; submitted_count: number | null;
  }>;
}

export interface JudgeResult {
  stdout: string | null;
  stderr: string | null;
  compile_output: string | null;
  status: { id: number; description: string } | null;
  time?: string | null;
  memory?: number | null;
}

export type AdminCourse = CourseApiRecord;
