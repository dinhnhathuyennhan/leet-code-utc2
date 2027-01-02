import axiosInstance from "@/lib/axios";
import { wrapAxiosError } from "@/lib/api/client";
import type { ProblemSignature, ProblemTag, SignaturePreviewResponse } from "@/lib/types/problem";

const PROBLEM_IMPORT_TIMEOUT_MS = 180_000;

export interface ProblemListItem {
  id: number;
  code: string | null;
  title: string;
  level: string;
  lesson_id: number | null;
  total_number_testcase: number;
  tags: ProblemTag[];
  /** Rỗng với đề cũ chưa có chữ ký (cần import lại). */
  supported_languages: string[];
  /** Đang bật cho khu luyện tập; `null` với Sinh viên. */
  practice_enabled: boolean | null;
  /** `true` khi bài thuộc chặng ĐÃ công bố, tính cả bản sao trên lớp còn liên kết với bài đó; `null` với Sinh viên. */
  in_roadmap: boolean | null;
}
export interface ProblemListResponse { items: ProblemListItem[]; total: number; page: number; page_size: number; }
export interface ProblemListParams {
  q?: string;
  level?: "easy" | "medium" | "hard";
  /** Lọc đề có ít nhất một tag trong danh sách (slug). */
  tag?: string[];
  course_id?: string;
  /** Chỉ lấy bài trong ngân hàng (chưa gắn buổi học). */
  bank_only?: boolean;
  /** Chỉ lấy bài đã có ít nhất một testcase. */
  has_testcases?: boolean;
  page?: number;
  page_size?: number;
}
export interface ProblemImportResponse {
  created_count: number;
  problems: Array<{ id: number; code: string | null; title: string; total_number_testcase: number }>;
}
export interface ProblemImportPreviewResponse {
  valid: boolean;
  problem_count: number;
  ready_problem_count: number;
  testcase_count: number;
  sample_testcase_count: number;
  hidden_testcase_count: number;
  issues: Array<{ index: number | null; code: string | null; message: string }>;
}

/** Backend nhận `?tag=a&tag=b` (không có `[]`), nên tự dựng query cho mảng. */
export function problemListQuery(params: ProblemListParams): URLSearchParams {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") continue;
    for (const item of Array.isArray(value) ? value : [value]) query.append(key, String(item));
  }
  return query;
}

export async function getProblems(params: ProblemListParams = {}): Promise<ProblemListResponse> {
  try { return (await axiosInstance.get<ProblemListResponse>("/problems", { params: problemListQuery(params) })).data; } catch (error) { throw wrapAxiosError(error); }
}

export async function getTags(): Promise<ProblemTag[]> {
  try { return (await axiosInstance.get<ProblemTag[]>("/tags")).data; } catch (error) { throw wrapAxiosError(error); }
}

/** Starter code sinh từ chữ ký (không ghi DB); lỗi chữ ký trả 422 kèm vị trí. */
export async function previewSignature(signature: ProblemSignature): Promise<SignaturePreviewResponse> {
  try { return (await axiosInstance.post<SignaturePreviewResponse>("/problems/signature/preview", { signature })).data; } catch (error) { throw wrapAxiosError(error); }
}

export async function importProblems(file: File): Promise<ProblemImportResponse> {
  const data = new FormData();
  data.append("file", file);
  try {
    return (await axiosInstance.post<ProblemImportResponse>("/problems/import", data, {
      headers: { "Content-Type": "multipart/form-data" },
      timeout: PROBLEM_IMPORT_TIMEOUT_MS,
    })).data;
  } catch (error) { throw wrapAxiosError(error); }
}

export async function previewProblemImport(file: File): Promise<ProblemImportPreviewResponse> {
  const data = new FormData();
  data.append("file", file);
  try {
    return (await axiosInstance.post<ProblemImportPreviewResponse>("/problems/import/preview", data, {
      headers: { "Content-Type": "multipart/form-data" },
      timeout: PROBLEM_IMPORT_TIMEOUT_MS,
    })).data;
  } catch (error) { throw wrapAxiosError(error); }
}
