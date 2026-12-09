// ─── Ngôn ngữ lập trình hỗ trợ cho sinh viên nộp bài ──────────────────────────

export interface LanguageOption {
  /** Khóa gửi lên backend (đồng thời là key trong `starter_codes`). */
  value: string;
  label: string;
  /** Màu nhấn của badge. */
  tone: string;
}

/**
 * Danh sách ngôn ngữ mà backend + Judge0 hỗ trợ.
 * Phải khớp với `_DEFAULT_LANGUAGES` trong `backend/app/core/config.py`. Nhãn không ghi phiên
 * bản (phiên bản Judge0 đang dùng ghi trong docs/judge0-setup.md).
 */
export const LANGUAGE_OPTIONS: LanguageOption[] = [
  { value: "python", label: "Python", tone: "bg-sky-500" },
  { value: "cpp", label: "C++", tone: "bg-blue-600" },
  { value: "java", label: "Java", tone: "bg-orange-500" },
  { value: "c", label: "C", tone: "bg-slate-600" },
  { value: "javascript", label: "JavaScript", tone: "bg-amber-500" },
];

/** Tìm option theo khóa ngôn ngữ. */
export function findLanguageOption(value: string): LanguageOption | undefined {
  return LANGUAGE_OPTIONS.find((option) => option.value === value);
}
