// ─── Ngôn ngữ lập trình hỗ trợ cho sinh viên nộp bài ──────────────────────────

export interface LanguageOption {
  /** Khóa gửi lên backend (đồng thời là key trong `starter_codes`). */
  value: string;
  label: string;
  /** Đuôi file hiển thị trên tab editor. */
  extension: string;
  /** Màu nhấn của tab / badge. */
  tone: string;
}

/**
 * Danh sách ngôn ngữ mà backend + Judge0 hỗ trợ.
 * Phải khớp với `_DEFAULT_LANGUAGES` trong `backend/app/core/config.py`.
 */
export const LANGUAGE_OPTIONS: LanguageOption[] = [
  { value: "python", label: "Python 3.8", extension: "py", tone: "bg-sky-500" },
  { value: "cpp", label: "C++ (GCC 9.2)", extension: "cpp", tone: "bg-blue-600" },
  { value: "java", label: "Java 13", extension: "java", tone: "bg-orange-500" },
  { value: "c", label: "C (GCC 9.2)", extension: "c", tone: "bg-slate-600" },
  { value: "javascript", label: "JavaScript (Node 12)", extension: "js", tone: "bg-amber-500" },
];

/** Tìm option theo khóa ngôn ngữ. */
export function findLanguageOption(value: string): LanguageOption | undefined {
  return LANGUAGE_OPTIONS.find((option) => option.value === value);
}
