// Chữ ký hàm chung của một Problem (mirror `problem.signature` phía backend).
// Starter code của mọi ngôn ngữ được backend sinh từ chữ ký, không nhập tay.

/** Kiểu cơ bản; thêm `[]` hoặc `[][]` để có mảng 1D/2D. `any` chỉ Python/JavaScript chấm được. */
export const SIGNATURE_BASE_TYPES = ["int", "long", "double", "bool", "char", "string", "any"] as const;
export type SignatureBaseType = (typeof SIGNATURE_BASE_TYPES)[number];

export interface SignatureParam {
  name: string;
  type: string;
}

export interface ProblemSignature {
  function_name: string;
  params: SignatureParam[];
  /** Kiểu tham số hoặc `void` (chấm theo tham số đầu tiên sau khi gọi, như LeetCode). */
  return_type: string;
}

export interface ProblemTag {
  slug: string;
  name_vi: string;
  name_en: string;
}

export interface SignaturePreviewResponse {
  supported_languages: string[];
  starter_codes: Record<string, string>;
}

/** Số tag tối đa cho một bài (khớp `MAX_TAGS_PER_PROBLEM` backend). */
export const MAX_PROBLEM_TAGS = 5;
