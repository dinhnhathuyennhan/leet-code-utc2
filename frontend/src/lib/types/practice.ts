import type { ProblemTag } from "@/lib/types/problem";
import type {
  StudentSubmissionStatus,
  StudentSubmissionTestcase,
  TestcaseResult,
} from "@/lib/types/submission";

// Khớp `backend/app/modules/practice/schemas.py`.

export type StageStatus = "locked" | "unlocked" | "passed";
export type StageSection = "practice" | "apply" | "challenge";

/** Ba nhóm bài theo đúng thứ tự hiển thị trong một chặng. */
export const STAGE_SECTIONS = ["practice", "apply", "challenge"] as const satisfies readonly StageSection[];

// ─── Sinh viên: lộ trình ─────────────────────────────────────────────────────

export interface RoadmapStageSummary {
  stage_id: number;
  position: number;
  title_vi: string;
  title_en: string;
  summary_vi: string;
  summary_en: string;
  status: StageStatus;
  /** `null` khi chưa qua chặng. */
  passed_via: "completed" | "skipped" | null;
  required_total: number;
  required_solved: number;
  apply_solved: number;
}

export interface Roadmap {
  /** Chỉ gồm chặng đang công bố; rỗng khi chưa công bố chặng nào. */
  stages: RoadmapStageSummary[];
  current_stage_id: number | null;
}

export interface StageProblem {
  problem_id: number;
  title: string;
  level: string;
  section: StageSection;
  solved: boolean;
  tags: ProblemTag[];
}

export interface StageDetail extends RoadmapStageSummary {
  /** Markdown. */
  reading_vi: string;
  reading_en: string;
  problems: StageProblem[];
}

// ─── Sinh viên: làm bài ──────────────────────────────────────────────────────

export interface PracticeTestcase {
  id: number;
  input: unknown;
  expected_output: unknown;
  is_sample: boolean;
  input_type: string;
  expected_output_type: string;
}

export interface PracticeProblem {
  id: number;
  title: string;
  description: string;
  constraints: string;
  level: string;
  hint: string | null;
  /** `null` tới khi sinh viên đã giải bài. */
  complexity: string | null;
  time_limit_seconds: number;
  total_number_testcase: number;
  tags: ProblemTag[];
  starter_codes: Record<string, string>;
  supported_languages: string[];
  /** Chỉ gồm testcase mẫu. */
  testcases: PracticeTestcase[];
  /** `null` khi bài không thuộc chặng nào. */
  stage_id: number | null;
  solved: boolean;
}

export interface PracticeSubmissionItem {
  id: number;
  problem_id: number;
  problem_title: string;
  language: string;
  status: StudentSubmissionStatus;
  passed_count: number;
  total_testcases: number;
  submitted_datetime: string;
}

export interface PracticeSubmissionList {
  items: PracticeSubmissionItem[];
  total: number;
  page: number;
  page_size: number;
}

export interface PracticeSubmissionDetail extends PracticeSubmissionItem {
  submitted_code: string;
  compile_output: string | null;
  /** Chỉ gồm testcase mẫu. */
  testcases: StudentSubmissionTestcase[];
  testcase_results: TestcaseResult[];
  /** true: testcase của đề đã đổi sau khi nộp, chỉ còn tổng số đạt là đáng tin. */
  testcases_changed: boolean;
}

export interface PracticeSubmissionParams {
  problem_id?: number;
  page?: number;
  /** Tối đa 100, mặc định 20. */
  page_size?: number;
}

/** Trả về khi nộp hoặc chấm lại (202): bài mới vào hàng đợi, chưa có kết quả. */
export interface SubmitAccepted {
  submission_id: number;
  status: string;
}

// ─── Sinh viên: lửa cá nhân và bài hôm nay ───────────────────────────────────

/** Lý do bài được chọn: chặng đang học, bài thêm ở chặng đã mở, ngân hàng đề, ôn lại. */
export type DailySource = "stage" | "extra" | "bank" | "review";
export type CalendarStatus = "lit" | "frozen" | "pending" | "none";

export interface DailyProblem {
  problem_id: number;
  title: string;
  level: string;
  source: DailySource;
  done: boolean;
}

export interface CalendarDay {
  /** "YYYY-MM-DD" theo giờ Việt Nam. */
  day: string;
  status: CalendarStatus;
}

export interface Streak {
  current: number;
  longest: number;
  freezes_left: number;
  freezes_per_month: number;
  lit_today: boolean;
  /** Đúng 30 ngày, cũ → mới, phần tử cuối là hôm nay. */
  calendar: CalendarDay[];
  /** Bài hôm qua hoặc hôm nay chưa có kết quả; có cả hai thì là "grading". */
  waiting: "grading" | "failed" | null;
}

export interface Today {
  /** "YYYY-MM-DD" theo giờ Việt Nam. */
  date: string;
  /** `null` khi không còn bài nào để giao. */
  problem: DailyProblem | null;
  streak: Streak;
}

// ─── Admin: quản lý lộ trình ─────────────────────────────────────────────────

export interface StageCreatePayload {
  title_vi: string;
  title_en: string;
  summary_vi?: string;
  summary_en?: string;
  reading_vi?: string;
  reading_en?: string;
}

/** Field không gửi thì giữ nguyên. */
export type StageUpdatePayload = Partial<StageCreatePayload>;

export interface StageItemInput {
  problem_id: number;
  section: StageSection;
}

export type PublishIssueCode =
  | "MISSING_PRACTICE"
  | "MISSING_APPLY"
  | "MISSING_READING_VI"
  | "MISSING_READING_EN"
  | "PROBLEM_DISABLED"
  | "PROBLEM_NO_TESTCASE";

export interface PublishIssue {
  code: PublishIssueCode;
  current: number | null;
  required: number | null;
  problem_id: number | null;
}

export interface AdminStageItem {
  problem_id: number;
  title: string;
  level: string;
  section: StageSection;
  practice_enabled: boolean;
  total_number_testcase: number;
}

export interface AdminStage {
  stage_id: number;
  position: number;
  title_vi: string;
  title_en: string;
  summary_vi: string;
  summary_en: string;
  reading_vi: string;
  reading_en: string;
  status: "draft" | "published";
  items: AdminStageItem[];
  /** Rỗng = công bố được. */
  publish_issues: PublishIssue[];
}

export interface StageHealth {
  stage_id: number;
  title_vi: string;
  title_en: string;
  publish_issues: PublishIssue[];
}

export interface RoadmapHealth {
  stages: StageHealth[];
  /** Số sinh viên còn dưới 7 bài mới. */
  low_problem_students: number;
  eligible_problems: number;
}

export interface RejudgeResult {
  queued: number;
}
