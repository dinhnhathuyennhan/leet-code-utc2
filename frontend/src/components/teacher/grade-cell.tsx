import type { GradeScoreValue } from "@/lib/types/course";

export function normalizeGradeScore(score: GradeScoreValue | undefined): number | null {
  if (score == null) return null;
  return typeof score === "number" ? score : score.value;
}

export function isOverriddenGrade(score: GradeScoreValue | undefined): boolean {
  return typeof score === "object" && score !== null
    && (score.is_overridden === true || score.manual_score !== null && score.manual_score !== undefined);
}
