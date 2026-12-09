import type { ProblemTag } from "@/lib/types/problem";

/** Danh sách tag cố định như migration backend seed (một phần, đủ cho test). */
export const mockTags: ProblemTag[] = [
  { slug: "array", name_vi: "Mảng", name_en: "Array" },
  { slug: "string", name_vi: "Chuỗi", name_en: "String" },
  { slug: "hash-table", name_vi: "Bảng băm", name_en: "Hash Table" },
  { slug: "math", name_vi: "Toán", name_en: "Math" },
];

export const ALL_LANGUAGES = ["python", "javascript", "c", "cpp", "java"];
