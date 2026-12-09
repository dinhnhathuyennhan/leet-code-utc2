// Schema kiểm tra định dạng dữ liệu phía client (use-case Đăng nhập, bước 4).
// Tách riêng khỏi component để tái dùng được và viết unit test được.

import { z } from "zod";

/** Sinh viên: @st.utc2.edu.vn — Giáo viên/Admin: @utc2.edu.vn */
const UTC2_EMAIL_PATTERN = /^[a-zA-Z0-9._%+-]+@(st|ad|tc)\.utc2\.edu\.vn$/;

/** Message là key i18n: form hiển thị qua `translateMaybe`. */
export const EMAIL_DOMAIN_MESSAGE = "validation.emailDomain";

export const loginSchema = z.object({
  email: z
    .string()
    .min(1, { message: "validation.emailRequired" })
    .regex(UTC2_EMAIL_PATTERN, { message: EMAIL_DOMAIN_MESSAGE }),
  password: z.string().min(1, { message: "validation.passwordRequired" }),
  rememberMe: z.boolean().default(false),
});

export const changePasswordSchema = z
  .object({
    currentPassword: z
      .string()
      .min(1, { message: "validation.currentPasswordRequired" }),
    newPassword: z
      .string()
      .min(8, { message: "validation.passwordMin" })
      .regex(/[A-Z]/, { message: "validation.passwordUpper" })
      .regex(/[0-9]/, { message: "validation.passwordDigit" })
      // Khớp backend: mọi ký tự không phải chữ, số hay khoảng trắng đều tính là ký tự đặc biệt
      .regex(/[^\p{L}\p{N}\s]/u, { message: "validation.passwordSpecial" }),
    confirmPassword: z
      .string()
      .min(1, { message: "validation.confirmRequired" }),
    logoutOtherDevices: z.boolean(),
  })
  .refine((data) => data.newPassword !== data.currentPassword, {
    message: "validation.passwordSame",
    path: ["newPassword"],
  })
  .refine((data) => data.newPassword === data.confirmPassword, {
    message: "validation.passwordMismatch",
    path: ["confirmPassword"],
  });

/**
 * Khớp backend (auth/service._ensure_not_personal): mật khẩu chứa MSSV hoặc phần trước @
 * của email (chỉ xét chuỗi >= 4 ký tự, không phân biệt hoa thường). MSSV không phải lúc
 * nào cũng trùng phần trước @ của email, nên phải kiểm tra cả hai.
 */
export function containsPersonalInfo(
  password: string,
  email?: string | null,
  studentCode?: string | null,
): boolean {
  const lowered = password.toLowerCase();
  const personal = [studentCode ?? "", (email ?? "").split("@")[0]];
  return personal.some((item) => item.length >= 4 && lowered.includes(item.toLowerCase()));
}

export type ChangePasswordFormValues = z.infer<typeof changePasswordSchema>;
export type LoginFormValues = z.infer<typeof loginSchema>;