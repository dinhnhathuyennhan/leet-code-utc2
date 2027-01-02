/** Kiểu dữ liệu bài kiểm tra (khớp docs/api-design-exam.md). */
import type { ProblemTag } from "@/lib/types/problem";

export type ExamStatus = "upcoming" | "open" | "closed";
export type AttemptStatus = "in_progress" | "submitted";
/** Lý do kết thúc lượt; `server_expired` chỉ server ghi (hết giờ mà client không nộp). */
export type AttemptEndReason =
  | "manual"
  | "timeout"
  | "fullscreen_exit"
  | "tab_hidden"
  | "window_blur"
  | "page_leave"
  | "server_expired";
export type ClientEndReason = Exclude<AttemptEndReason, "server_expired">;

export interface ExamProblemSummary {
  id: number;
  code: string | null;
  title: string;
  level: string;
  total_number_testcase: number;
  tags: ProblemTag[];
}

export interface Exam {
  exam_id: number;
  course_id: string;
  title: string;
  description: string | null;
  duration_minutes: number;
  open_at: string;
  close_at: string;
  max_attempts: number;
  status: ExamStatus;
  problem_count: number;
  attempt_count: number;
  problems: ExamProblemSummary[];
}

export interface ExamMutationRequest {
  title: string;
  description?: string | null;
  duration_minutes: number;
  open_at: string;
  close_at: string;
  max_attempts: number;
}

export interface AttemptSummary {
  attempt_id: number;
  attempt_no: number;
  started_at: string;
  deadline_at: string;
  submitted_at: string | null;
  status: AttemptStatus;
  end_reason: AttemptEndReason | null;
  score: number | null;
  grading: boolean;
}

export interface StudentExam {
  exam_id: number;
  course_id: string;
  title: string;
  description: string | null;
  duration_minutes: number;
  open_at: string;
  close_at: string;
  status: ExamStatus;
  problem_count: number;
  attempts_allowed: number;
  attempts_used: number;
  best_score: number | null;
  attempts: AttemptSummary[];
  /** Giờ server lúc trả lời; client tính thời gian còn lại theo giờ này. */
  server_now: string;
}

export interface ExamProblemForStudent {
  id: number;
  code: string | null;
  title: string;
  description: string;
  constraints: string;
  level: string;
  time_limit_seconds: number;
  tags: ProblemTag[];
  samples: Array<{ input: unknown; expected_output: unknown }>;
  starter_codes: Record<string, string>;
  supported_languages: string[];
}

export interface AttemptStartResponse {
  attempt: AttemptSummary;
  server_now: string;
  problems: ExamProblemForStudent[];
  closed_previous_attempt: boolean;
}

export interface DraftItem {
  problem_id: number;
  language: string;
  code: string;
}

/** Một lần nộp của một bài trong lượt. */
export interface AttemptSubmission {
  submission_id: number;
  submitted_datetime: string;
  language: string;
  status: string;
  passed_count: number;
  score: number | null;
  compile_output: string | null;
  /** Chỉ giáo viên thấy. */
  submitted_code: string | null;
}

export interface ProblemSubmitResponse {
  submission_id: number;
  status: string;
  /** Phải chờ từng này giây (và chấm xong) mới được nộp lại bài này. */
  cooldown_seconds: number;
}

/** Kết quả một bài; các field của bài nộp là của lần nộp được tính điểm. */
export interface AttemptProblemResult {
  problem_id: number;
  code: string | null;
  title: string;
  submitted: boolean;
  submission_id: number | null;
  language: string | null;
  status: string | null;
  passed_count: number;
  total_testcases: number;
  score: number | null;
  compile_output: string | null;
  submitted_code: string | null;
  /** Mọi lần nộp trong lượt, cũ trước mới sau. */
  submissions: AttemptSubmission[];
}

export interface AttemptResult {
  exam_id: number;
  attempt: AttemptSummary;
  problems: AttemptProblemResult[];
}

export interface TeacherAttemptDetail extends AttemptResult {
  student_id: string;
  student_code: string | null;
  full_name: string;
}

export interface ExamStudentRow {
  student_id: string;
  student_code: string | null;
  full_name: string;
  class_id: string | null;
  attempts_allowed: number;
  extra_attempts: number;
  best_score: number | null;
  attempts: AttemptSummary[];
}

export interface ExamAttempts {
  exam_id: number;
  students: ExamStudentRow[];
}
