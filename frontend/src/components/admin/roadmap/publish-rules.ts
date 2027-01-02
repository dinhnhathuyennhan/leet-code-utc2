import { STAGE_SECTIONS, type AdminStage, type AdminStageItem, type PublishIssue } from "@/lib/types/practice";

// Khớp `_publish_issues` ở `backend/app/modules/practice/admin_service.py`.
const MIN_PROBLEMS = 3;

const issue = (code: PublishIssue["code"], extra: Partial<PublishIssue> = {}): PublishIssue => ({
  code, current: null, required: null, problem_id: null, ...extra,
});

/** Chặng đang công bố không được mất bài đọc. */
export function readingIssues({ reading_vi, reading_en }: Pick<AdminStage, "reading_vi" | "reading_en">): PublishIssue[] {
  return [
    ...(reading_vi.trim() ? [] : [issue("MISSING_READING_VI")]),
    ...(reading_en.trim() ? [] : [issue("MISSING_READING_EN")]),
  ];
}

/** Điều kiện công bố còn thiếu của một chặng, tính được cả với nội dung chưa lưu. */
export function publishIssues(stage: Pick<AdminStage, "reading_vi" | "reading_en" | "items">): PublishIssue[] {
  const count = (section: AdminStageItem["section"]) => stage.items.filter((item) => item.section === section).length;
  const practice = count("practice");
  const apply = count("apply");
  return [
    ...(practice < MIN_PROBLEMS ? [issue("MISSING_PRACTICE", { current: practice, required: MIN_PROBLEMS })] : []),
    ...(apply < MIN_PROBLEMS ? [issue("MISSING_APPLY", { current: apply, required: MIN_PROBLEMS })] : []),
    ...readingIssues(stage),
    ...stage.items.flatMap(({ problem_id, practice_enabled, total_number_testcase }) => [
      ...(practice_enabled ? [] : [issue("PROBLEM_DISABLED", { problem_id })]),
      ...(total_number_testcase ? [] : [issue("PROBLEM_NO_TESTCASE", { problem_id })]),
    ]),
  ];
}

/** Xếp bài theo ba nhóm, giữ thứ tự trong từng nhóm: đúng thứ tự đang hiển thị và sẽ được lưu. */
export const sortBySection = (items: AdminStageItem[]): AdminStageItem[] =>
  STAGE_SECTIONS.flatMap((section) => items.filter((item) => item.section === section));
