import type { ProblemSignature, ProblemTag } from "@/lib/types/problem";

export type CourseLanguage = "java" | "python" | "javascript" | "c" | "cpp";

export type CourseStatus = "ongoing" | "upcoming" | "closed";

export type SessionStatus = "upcoming" | "open" | "closed";

export type CourseView = "grid" | "list";

export interface CourseApiRecord {
  course_id: string;
  course_name: string;
  avt_link: string | null;
  /** UUID người tạo — không hiển thị, dùng `created_by_name`. */
  created_by: string;
  /** Tên người tạo lớp (giảng viên); `created_by` là UUID, không dùng để hiển thị. */
  teacher_name?: string | null;
  term: string;
  start_date: string;
  end_date: string;
  updated_at?: string | null;
  total_number_student: number;
  sessions?: CourseSession[];
  grades?: GradeRow[];
}

export interface CourseTermsResponse {
  academic_years: string[];
  semesters: number[];
}

export interface LessonApiRecord {
  lesson_id: number;
  lesson_number: number;
  lesson_name: string;
  course_id: string;
  total_number_assignment: number;
  total_number_student_finished: number;
  start_date: string;
  end_date: string;
}

export interface ProblemApiRecord {
  problem_id: number;
  lesson_id: number;
  title: string;
  description: string;
  time_limit_seconds: number;
  start_format_code: string;
  constraints: string;
  level: string;
  hint: string | null;
  complexity: string | null;
  start_datetime?: string;
  end_datetime?: string;
  total_number_testcase: number;
  report: string | null;
}

export interface CourseSummary {
  id: string | number;
  code: string;
  name: string;
  language: CourseLanguage;
  status: CourseStatus;
  teacher_name: string;
  semester: number;
  academic_year: string;
  group: number;
  start_date: string;
  sessions?: CourseSession[];
}

export interface CourseListParams {
  search?: string;
  semester?: number;
  academic_year?: string;
}

export interface CourseListStats {
  course_count: number;
  active_course_count: number;
  upcoming_courses: number;
  due_this_week: number;
}

export interface CourseListResponse {
  items: CourseSummary[];
  stats: CourseListStats;
}

export interface ProblemRow {
  id: number;
  order: number;
  title: string;
  report: string | null;
  level: "easy" | "medium" | "hard";
  time_limit_seconds: number;
  total_number_testcase: number;
  submitted_count: number;
  accepted_rate: number;
}

export interface SessionProgress {
  students_submitted: number;
  completed_count: number;
  compile_error_count: number;
}

export interface CourseSession {
  id: number;
  order: number;
  title: string;
  status: SessionStatus;
  opens_at: string | null;
  deadline: string;
  problems: ProblemRow[];
  participant_count: number | null;
  progress?: SessionProgress;
}

export interface CourseDetail extends CourseSummary {
  room: string;
  start_date: string;
  end_date: string;
  student_count: number;
  updated_at: string | null;
  sessions: CourseSession[];
  grades?: GradeRow[];
  /** Trọng số (%) điểm kiểm tra trong điểm tổng. */
  exam_weight_percent?: number;
  /** Bài kiểm tra có bài, theo thứ tự cột trong bảng điểm. */
  exams?: GradeExamColumn[];
}

export interface GradeExamColumn {
  id: number;
  title: string;
}

export interface LessonMutationRequest {
  lesson_name: string;
  start_date: string;
  end_date: string;
  problem_ids: number[];
}

export interface StudentSearchResult {
  /** UUID `user_id` — chỉ dùng làm khoá/gọi API, không hiển thị. */
  user_id: string;
  /** MSSV hiển thị cho người dùng. */
  student_code: string | null;
  full_name: string;
  email: string;
  class_id: string | null;
}

export interface ClassApiRecord {
  class_id: string;
  type: string;
  course_number: number;
  department: string;
}

export interface GradeSessionColumn {
  id: number | string;
  order: number;
  title: string;
  status: SessionStatus;
  problems: Array<{ id: number | string; code: string; title: string }>;
}

export interface CourseStudent {
  enrollment_id: number;
  /** UUID `user_id` — chỉ dùng làm khoá/gọi API, không hiển thị. */
  student_id: string;
  /** MSSV hiển thị cho người dùng (mã sinh viên 10 chữ số). */
  student_code: string | null;
  full_name: string;
  email: string;
  submitted_lessons: number;
  accepted_problems: number;
  total_lessons: number;
  progress_percent: number;
  submission_history: CourseStudentSubmission[];
  class_id?: string | null;
  /** Trạng thái khoá tài khoản; chỉ Admin/Giáo viên nhận được, Sinh viên nhận `null`. */
  is_active?: boolean | null;
}

/**
 * Lịch sử nộp bài rút gọn ở góc nhìn giáo viên (dùng trong bảng sinh viên).
 *
 * Tên cố ý KHÁC `StudentSubmission` trong `@/lib/types/submission` — đó là shape
 * đầy đủ của API sinh viên (`/submissions/mine`). Hai shape này khác nhau nên
 * phải tách tên để không nhập nhằng khi import.
 */
export interface CourseStudentSubmission {
  id: number;
  session: string;
  problem: string;
  status: "accepted" | "wrong_answer" | "compile_error";
  submitted_at: string;
  score: string;
}

export interface GradeRow {
  /** UUID `user_id` — chỉ dùng làm khoá/gọi API, không hiển thị. */
  student_id: string;
  /** MSSV hiển thị cho người dùng. */
  student_code?: string | null;
  full_name: string;
  class_id: string | null;
  problem_scores: Array<number | null>;
  /** Điểm tổng = TB điểm các buổi có bài tập (backend tính). null khi khoá chưa có bài. */
  overall_score: number | null;
  session_scores?: Record<string, GradeScoreValue[]>;
  /** lesson_id -> điểm buổi (TB các bài, chưa nộp = 0), backend tính; null khi buổi chưa có bài. */
  session_totals?: Record<string, number | null>;
  /** exam_id -> điểm bài kiểm tra (lượt cao nhất); null khi chưa có lượt nào đã nộp. */
  exam_scores?: Record<string, number | null>;
  /** TB các bài kiểm tra (chưa làm = 0); null khi khoá chưa có bài kiểm tra. */
  exam_total?: number | null;
}

export interface GradeScore {
  value: number | null;
  submitted?: boolean;
  is_overridden?: boolean;
  submission_id?: number | null;
  feedback?: string | null;
  status?: string | null;
  submitted_datetime?: string | null;
  manual_score?: number | null;
}

export type GradeScoreValue = number | null | GradeScore;

export interface SessionExercise {
  id: number;
  order: number;
  title: string;
  /** `null` với đề cũ chưa import lại theo chữ ký. */
  signature: ProblemSignature | null;
  function_name: string | null;
  tags: ProblemTag[];
  supported_languages: string[];
  report: string | null;
  level: "easy" | "medium" | "hard";
  description: string;
  time_limit_seconds: number;
  total_number_testcase: number;
  submitted_count: number;
  constraints: string;
  hint: string | null;
  complexity: string | null;
  /** Starter sinh từ chữ ký; chỉ đọc. */
  starter_code: string;
  starter_codes: Record<string, string>;
  start_datetime: string;
  end_datetime: string;
  testcases: Array<{ id: number; input: unknown; expected_output: unknown; is_sample: boolean }>;
}

export interface SessionDetailData {
  id: number;
  order: number;
  title: string;
  course_code: string;
  course_name: string;
  start_date: string;
  end_date: string;
  deadline_notice: string;
  submitted_students: number;
  total_students: number;
  stats: {
    submission_rate: number;
    /** Số sinh viên đạt điểm tối đa ở mọi bài của buổi. */
    completed_students: number;
    avg_score: number | null;
  };
  alert?: {
    problem_code: string;
    missing_students: number;
    problem_name: string;
    deadline_text: string;
  };
  exercises: SessionExercise[];
}

// SỬA: Payload dùng chung cho form chỉnh nội dung bài tập và testcase.
export interface ProblemUpdateRequest {
  title?: string;
  description?: string;
  constraints?: string;
  level?: string;
  hint?: string | null;
  complexity?: string | null;
  time_limit_seconds?: number;
  start_datetime?: string;
  end_datetime?: string;
  /** Đổi chữ ký: testcase đang lưu (hoặc `testcases` gửi kèm) phải khớp chữ ký mới. */
  signature?: ProblemSignature;
  /** Slug tag; `[]` xoá hết, bỏ trống thì giữ nguyên. */
  tags?: string[];
  testcases?: Array<{ input: unknown; expected_output: unknown; is_sample: boolean }>;
}

export interface ProblemDetailData {
  id: number;
  lesson_id: number | null;
  course_id: string | null;
  code: string | null;
  title: string;
  signature: ProblemSignature | null;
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
  starter_code: string;
  /** Mã mẫu sinh từ chữ ký, theo ngôn ngữ hỗ trợ. */
  starter_codes: Record<string, string>;
  supported_languages: string[];
  /** Đang bật cho khu luyện tập; `null` với Sinh viên. */
  practice_enabled: boolean | null;
  /** `true` khi bài thuộc chặng ĐÃ công bố, tính cả bản sao trên lớp còn liên kết với bài đó; `null` với Sinh viên. */
  in_roadmap: boolean | null;
  testcases: Array<{ id: number; input: unknown; expected_output: unknown; is_sample: boolean }>;
  submitted_count?: number;
}
