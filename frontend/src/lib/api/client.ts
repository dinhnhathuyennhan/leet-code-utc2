import { refreshAccessToken, setSessionExpiredHandler } from "@/lib/axios";
import { ApiError, readErrorCode } from "@/lib/api/error";
import type { AxiosError } from "axios";
import { DICTIONARY, getLocaleSnapshot, translate, type TranslationKey } from "@/lib/i18n";

export { setSessionExpiredHandler, refreshAccessToken };

// ─── Helper parse body lỗi từ FastAPI ────────────────────────────────────────

function extractErrorDetail(data: unknown, status: number): string {
  // Không đưa stack trace/chi tiết kỹ thuật của lỗi máy chủ lên UI.
  if (status >= 500) return translate("error.server");
  if (typeof data === "object" && data !== null) {
    const record = data as Record<string, unknown>;

    // 1. Dạng { "detail": "Email hoặc mật khẩu không đúng" }
    if (typeof record.detail === "string" && record.detail.trim() !== "") {
      return record.detail;
    }

    // 2. Dạng { "message": "Mật khẩu hiện tại không đúng" }
    if (typeof record.message === "string" && record.message.trim() !== "") {
      return record.message;
    }

    // 3. Dạng { "error": "Phiên đăng nhập đã hết hạn" }
    if (typeof record.error === "string" && record.error.trim() !== "") {
      return record.error;
    }

    // 4. Backend ErrorResponse: { "error_code": "...", "message": "..." }
    // (message is checked above; keep error_code as a useful fallback.)
    if (typeof record.error_code === "string" && record.error_code.trim() !== "") {
      return record.error_code;
    }

    // 5. Dạng AppError lồng nhau: { "detail": { "message": "..." } }
    if (typeof record.detail === "object" && record.detail !== null) {
      const nested = record.detail as Record<string, unknown>;
      if (typeof nested.message === "string" && nested.message.trim() !== "") {
        return nested.message;
      }
      if (typeof nested.error === "string" && nested.error.trim() !== "") {
        return nested.error;
      }
    }

    // 6. Dạng FastAPI 422 validation errors: { "detail": [{ "msg": "..." }] }
    if (Array.isArray(record.detail)) {
      const items = record.detail as Array<{ msg?: string }>;
      const messages = items
        .map((item) => item.msg)
        .filter((msg): msg is string => Boolean(msg));
      if (messages.length > 0) {
        return messages.join("; ");
      }
    }
  }

  // 7. Thông báo mặc định theo mã HTTP status khi Backend không gửi body lỗi
  if (status === 401) {
    return translate("error.invalidCredentials");
  }
  if (status === 403) {
    return translate("error.forbidden");
  }
  return translate("error.requestFailed", { status });
}

/**
 * Mã lỗi dùng chung cho nhiều tình huống: message backend mới cho biết sai ở đâu (vd
 * "Testcase #3, tham số target: ..."), nên bản dịch chung không được thay mất nó.
 */
const DETAIL_CARRYING_CODES = new Set([
  "VALIDATION_ERROR",
  "INVALID_FORMAT",
  "EMPTY_FIELD",
  "CONFLICT",
  "NOT_FOUND",
  "FORBIDDEN",
  "INVALID_EXCEL_FORMAT",
  "FIELD_NOT_EDITABLE",
]);

/**
 * Lỗi 503 người dùng cần biết để tự thử lại. Chỉ hiện bản dịch có sẵn, không lấy message của server;
 * mọi lỗi 5xx khác vẫn dùng câu chung.
 */
const JUDGE_CODES = new Set(["JUDGE_BUSY", "JUDGE_UNAVAILABLE"]);

/**
 * Backend luôn trả message tiếng Việt. Khi giao diện đang ở tiếng Anh và có `error_code`
 * đã khai báo (`apiError.<CODE>`), hiển thị bản dịch tiếng Anh; ngược lại giữ message gốc.
 * Với mã lỗi dùng chung (`DETAIL_CARRYING_CODES`) thì giữ kèm message gốc sau bản dịch.
 */
export function localizeErrorDetail(code: string | null, detail: string, status: number): string {
  if (status === 503 && code && JUDGE_CODES.has(code)) return translate(`apiError.${code}` as TranslationKey);
  if (status >= 500 || !code || getLocaleSnapshot() !== "en") return detail;
  const key = `apiError.${code}`;
  if (!(key in DICTIONARY)) return detail;
  const translated = translate(key as TranslationKey);
  if (!DETAIL_CARRYING_CODES.has(code) || !detail.trim()) return translated;
  return `${translated} (${detail.trim()})`;
}

// ─── wrapAxiosError ───────────────────────────────────────────────────────────

/**
 * Dùng trong catch() của mỗi endpoint function.
 * Convert AxiosError → ApiError với message tiếng Việt sẵn dùng cho UI.
 */
export function wrapAxiosError(error: unknown): never {
  const axiosErr = error as AxiosError;

  // Không có response → network error (offline, timeout, CORS, DNS fail)
  if (!axiosErr.response) {
    throw new ApiError({
      status: 0,
      detail: translate("error.connectionLost"),
      isNetworkError: true,
    });
  }

  const { status, data } = axiosErr.response;
  const code = readErrorCode(data);
  throw new ApiError({
    status,
    detail: localizeErrorDetail(code, extractErrorDetail(data, status), status),
    code,
  });
}
