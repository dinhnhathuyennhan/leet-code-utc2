import { translate } from "@/lib/i18n";

/**
 * Lấy message tiếng Việt hiển thị cho UI từ lỗi bất kỳ.
 * ApiError (do wrapAxiosError tạo) đã mang sẵn message tiếng Việt.
 */
export function getErrorMessage(error: unknown): string {
  if (typeof error === "object" && error !== null && "status" in error && (error as { status?: unknown }).status === 500) {
    return translate("error.server");
  }
  if (error instanceof Error && error.message) return error.message;
  return translate("error.generic");
}
