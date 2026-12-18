/** Thao tác giao diện dùng chung cho các kịch bản E2E phía sinh viên. */

import { expect, type Page } from "@playwright/test";

import { NEW_PASSWORD, type StudentAccount } from "./world";

/** Đăng nhập lần đầu bằng mật khẩu tạm (= MSSV), bị buộc đổi mật khẩu, đổi xong vào trang sinh viên. */
export async function firstLogin(page: Page, student: StudentAccount) {
  await page.goto("/login");
  await page.locator('input[type="email"]').fill(student.email);
  await page.locator('input[type="password"]').fill(student.temporaryPassword);
  await page.locator('button[type="submit"]').click();

  await expect(page).toHaveURL(/\/change-password/);
  const fields = page.locator('input[type="password"]');
  await expect(fields).toHaveCount(3);
  await fields.nth(0).fill(student.temporaryPassword);
  await fields.nth(1).fill(NEW_PASSWORD);
  await fields.nth(2).fill(NEW_PASSWORD);
  await page.locator('button[type="submit"]').click();
  await expect(page).toHaveURL(/\/student\//);
}

/** Đăng nhập tài khoản đã đổi mật khẩu. */
export async function loginWithNewPassword(page: Page, student: StudentAccount) {
  await page.goto("/login");
  await page.locator('input[type="email"]').fill(student.email);
  await page.locator('input[type="password"]').fill(NEW_PASSWORD);
  await page.locator('button[type="submit"]').click();
  await expect(page).toHaveURL(/\/student\//);
}

export const editorOf = (page: Page) => page.getByRole("textbox", { name: /Mã nguồn bài nộp|Submission source code/i });

/**
 * Nộp bài trên trang làm bài và chờ CHÍNH lần nộp này chấm xong.
 * Panel kết quả của lần nộp trước vẫn còn trên trang, nên phải lấy submission_id
 * từ response POST rồi chờ response /result của đúng id đó có trạng thái cuối.
 */
export async function submitOnPage(page: Page, code: string): Promise<number> {
  await editorOf(page).fill(code);
  const [submitResponse] = await Promise.all([
    page.waitForResponse(
      (response) => response.request().method() === "POST" && /\/problems\/\d+\/submissions$/.test(response.url()),
    ),
    page.getByRole("button", { name: /^(Nộp bài|Submit)$/ }).click(),
  ]);
  expect(submitResponse.status()).toBe(202);
  const { submission_id: submissionId } = (await submitResponse.json()) as { submission_id: number };

  await page.waitForResponse(
    async (response) => {
      if (!response.url().endsWith(`/submissions/${submissionId}/result`) || response.status() !== 200) return false;
      const body = (await response.json().catch(() => ({}))) as { status?: string };
      return Boolean(body.status) && !["pending", "processing"].includes(body.status as string);
    },
    { timeout: 120_000 },
  );
  await expect(page.getByText(/Đang chấm bài, vui lòng chờ\.\.\.|Grading your submission, please wait\.\.\./)).toHaveCount(0);
  return submissionId;
}

/** Ghi lại lỗi runtime của trang (bỏ qua 4xx do kịch bản cố ý gây ra). */
export function collectPageErrors(page: Page): string[] {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(`pageerror: ${error.message}`));
  page.on("console", (message) => {
    if (message.type() !== "error") return;
    const text = message.text();
    if (!text.includes("Failed to load resource") && !/\b(401|404|409|429|503)\b/.test(text)) errors.push(text);
  });
  return errors;
}
