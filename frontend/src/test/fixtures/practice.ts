import type {
  AdminStage,
  CalendarDay,
  CalendarStatus,
  DailyProblem,
  DailySource,
  PracticeProblem,
  PracticeSubmissionDetail,
  PracticeSubmissionItem,
  Roadmap,
  RoadmapHealth,
  RoadmapStageSummary,
  StageDetail,
  Streak,
  Today,
} from "@/lib/types/practice";
import { mockTags } from "./problems";

const [ARRAY, STRING] = mockTags;

/** Ba chặng, đủ ba trạng thái: đã qua, đang mở (chặng hiện tại), còn khoá. */
export const mockRoadmapStages: RoadmapStageSummary[] = [
  {
    stage_id: 1, position: 1, title_vi: "Khởi động", title_en: "Warm-up",
    summary_vi: "Vòng lặp và điều kiện", summary_en: "Loops and conditions",
    status: "passed", passed_via: "completed", required_total: 6, required_solved: 5, apply_solved: 2,
  },
  {
    stage_id: 2, position: 2, title_vi: "Mảng và chuỗi", title_en: "Arrays and strings",
    summary_vi: "Duyệt, đếm, biến đổi tại chỗ", summary_en: "Traverse, count, transform in place",
    status: "unlocked", passed_via: null, required_total: 6, required_solved: 1, apply_solved: 0,
  },
  {
    stage_id: 3, position: 3, title_vi: "Bảng băm", title_en: "Hash tables",
    summary_vi: "", summary_en: "",
    status: "locked", passed_via: null, required_total: 6, required_solved: 0, apply_solved: 0,
  },
];

export const mockRoadmap: Roadmap = { stages: mockRoadmapStages, current_stage_id: 2 };

export const mockStageDetail: StageDetail = {
  ...mockRoadmapStages[1],
  reading_vi: "## Khi nào dùng\n\nMảng lưu nhiều giá trị theo **thứ tự**.",
  reading_en: "## When to use it\n\nArrays keep values in **order**.",
  problems: [
    { problem_id: 101, title: "Tổng mảng", level: "easy", section: "practice", solved: true, tags: [ARRAY] },
    { problem_id: 102, title: "Đếm nguyên âm", level: "easy", section: "practice", solved: false, tags: [STRING] },
    { problem_id: 103, title: "Đảo ngược chuỗi", level: "easy", section: "practice", solved: false, tags: [STRING] },
    { problem_id: 104, title: "Xoay mảng", level: "medium", section: "apply", solved: false, tags: [ARRAY] },
    { problem_id: 105, title: "Chuỗi con chung", level: "medium", section: "apply", solved: false, tags: [ARRAY, STRING] },
    { problem_id: 106, title: "Dồn số 0", level: "medium", section: "apply", solved: false, tags: [] },
    { problem_id: 107, title: "Hứng nước mưa", level: "hard", section: "challenge", solved: false, tags: [ARRAY] },
  ],
};

/** Bài chưa giải: `complexity` là null. */
export const mockPracticeProblem: PracticeProblem = {
  id: 102,
  title: "Đếm nguyên âm",
  description: "Đếm số nguyên âm trong chuỗi s.",
  constraints: "1 <= s.length <= 1000",
  level: "easy",
  hint: "Duyệt từng ký tự.",
  complexity: null,
  time_limit_seconds: 2,
  total_number_testcase: 10,
  tags: [STRING],
  starter_codes: { python: "def count_vowels(s):\n    pass\n", javascript: "var count_vowels = function(s) {\n};\n" },
  supported_languages: ["python", "javascript"],
  testcases: [
    { id: 1, input: ["banana"], expected_output: 3, is_sample: true, input_type: "json_args", expected_output_type: "json" },
    { id: 2, input: ["xyz"], expected_output: 0, is_sample: true, input_type: "json_args", expected_output_type: "json" },
  ],
  stage_id: 2,
  solved: false,
};

export const mockPracticeSubmissions: PracticeSubmissionItem[] = [
  {
    id: 902, problem_id: 102, problem_title: "Đếm nguyên âm", language: "python", status: "wrong_answer",
    passed_count: 4, total_testcases: 10, submitted_datetime: "2026-12-30T20:15:00+07:00",
  },
  {
    id: 901, problem_id: 101, problem_title: "Tổng mảng", language: "python", status: "accepted",
    passed_count: 10, total_testcases: 10, submitted_datetime: "2026-12-29T09:00:00+07:00",
  },
];

export const mockPracticeSubmissionDetail: PracticeSubmissionDetail = {
  ...mockPracticeSubmissions[0],
  submitted_code: "def count_vowels(s):\n    return 0\n",
  compile_output: null,
  testcases: [
    { id: 1, input: ["banana"], expected_output: 3, is_sample: true, status: "wrong_answer", time: 0.01 },
  ],
  testcase_results: [
    { index: 1, is_sample: true, status: "wrong_answer", time: 0.01 },
    { index: 2, is_sample: false, status: "accepted", time: null },
  ],
  testcases_changed: false,
};

/** Chặng 1 đã công bố; chặng 2 là nháp, còn thiếu nhiều điều kiện công bố. */
export const mockAdminStages: AdminStage[] = [
  {
    stage_id: 1, position: 1, title_vi: "Khởi động", title_en: "Warm-up",
    summary_vi: "Vòng lặp", summary_en: "Loops", reading_vi: "## Bài đọc", reading_en: "## Reading",
    status: "published",
    items: [101, 102, 103, 104, 105, 106].map((problem_id, index) => ({
      problem_id, title: `Bài ${problem_id}`, level: index < 3 ? "easy" : "medium",
      section: index < 3 ? ("practice" as const) : ("apply" as const),
      practice_enabled: true, total_number_testcase: 10,
    })),
    publish_issues: [],
  },
  {
    stage_id: 2, position: 2, title_vi: "Mảng và chuỗi", title_en: "Arrays and strings",
    summary_vi: "", summary_en: "", reading_vi: "", reading_en: "",
    status: "draft",
    items: [
      { problem_id: 201, title: "Bài 201", level: "easy", section: "practice", practice_enabled: false, total_number_testcase: 0 },
    ],
    publish_issues: [
      { code: "MISSING_PRACTICE", current: 1, required: 3, problem_id: null },
      { code: "MISSING_APPLY", current: 0, required: 3, problem_id: null },
      { code: "MISSING_READING_VI", current: null, required: null, problem_id: null },
      { code: "MISSING_READING_EN", current: null, required: null, problem_id: null },
      { code: "PROBLEM_DISABLED", current: null, required: null, problem_id: 201 },
      { code: "PROBLEM_NO_TESTCASE", current: null, required: null, problem_id: 201 },
    ],
  },
];

export const mockRoadmapHealth: RoadmapHealth = {
  stages: mockAdminStages.map(({ stage_id, title_vi, title_en, publish_issues }) => ({
    stage_id, title_vi, title_en, publish_issues,
  })),
  low_problem_students: 4,
  eligible_problems: 42,
};

// ─── Lửa cá nhân và bài hôm nay ─────────────────────────────────────────────

/** "Hôm nay" của mọi fixture bên dưới; giữa tháng để lịch và lượt đóng băng không vắt qua tháng. */
const TODAY = "2027-01-15";

/**
 * Lịch 30 ngày kết thúc ở `TODAY`. Khoá của `marks` là số ngày trước hôm nay (0 = hôm nay);
 * ngày không ghi là "none".
 */
export function makeCalendar(marks: Record<number, CalendarStatus> = {}): CalendarDay[] {
  return Array.from({ length: 30 }, (_, index) => {
    const ago = 29 - index;
    const day = new Date(`${TODAY}T00:00:00Z`);
    day.setUTCDate(day.getUTCDate() - ago);
    return { day: day.toISOString().slice(0, 10), status: marks[ago] ?? "none" };
  });
}

/** Mỗi lý do chọn bài một bài. */
export const mockDailyProblems: Record<DailySource, DailyProblem> = {
  stage: { problem_id: 102, title: "Đếm nguyên âm", level: "easy", source: "stage", done: false },
  extra: { problem_id: 107, title: "Hứng nước mưa", level: "hard", source: "extra", done: false },
  bank: { problem_id: 301, title: "Số đối xứng", level: "medium", source: "bank", done: false },
  review: { problem_id: 101, title: "Tổng mảng", level: "easy", source: "review", done: false },
};

/** Chuỗi 3 ngày, hôm nay chưa thắp; đã dùng 1 lượt đóng băng trong tháng. */
const unlitStreak: Streak = {
  current: 3,
  longest: 9,
  freezes_left: 1,
  freezes_per_month: 2,
  lit_today: false,
  calendar: makeCalendar({ 1: "lit", 2: "frozen", 3: "lit", 4: "lit" }),
  waiting: null,
};

/** Chưa thắp (mặc định của MSW). */
export const mockToday: Today = { date: TODAY, problem: mockDailyProblems.stage, streak: unlitStreak };

/** Đã thắp nhờ một bài khác; bài hôm nay vẫn chưa làm. */
export const mockTodayLit: Today = {
  ...mockToday,
  streak: {
    ...unlitStreak,
    current: 4,
    lit_today: true,
    calendar: makeCalendar({ 0: "lit", 1: "lit", 2: "frozen", 3: "lit", 4: "lit" }),
  },
};

/** Bài hôm nay đã xong (nên cũng đã thắp). */
export const mockTodayDone: Today = { ...mockTodayLit, problem: { ...mockDailyProblems.stage, done: true } };

/** Bài nộp hôm nay đang chấm. */
export const mockTodayGrading: Today = {
  ...mockToday,
  streak: {
    ...unlitStreak,
    calendar: makeCalendar({ 0: "pending", 1: "lit", 2: "frozen", 3: "lit", 4: "lit" }),
    waiting: "grading",
  },
};

/** Bài hôm qua bị máy chấm lỗi: hôm qua trung tính, lửa được giữ tạm. */
export const mockTodayFailed: Today = {
  ...mockToday,
  streak: {
    ...unlitStreak,
    calendar: makeCalendar({ 1: "pending", 2: "frozen", 3: "lit", 4: "lit", 5: "lit" }),
    waiting: "failed",
  },
};

/** Người mới: chuỗi 0, chưa có ngày nào có lửa. */
export const mockTodayNoStreak: Today = {
  ...mockToday,
  streak: { ...unlitStreak, current: 0, longest: 0, freezes_left: 2, calendar: makeCalendar() },
};

/** Không còn bài để giao; lửa vẫn hiện. */
export const mockTodayNoProblem: Today = { ...mockToday, problem: null };
