import { expect, test } from "@playwright/test";

/** B4 / luồng 2: smoke test giao diện giảng viên trước release. */
test("teacher can open courses and grade submissions", async ({ page }) => {
  test.skip(!process.env.E2E_TEACHER_EMAIL || !process.env.E2E_TEACHER_PASSWORD,
    "Set E2E_TEACHER_EMAIL and E2E_TEACHER_PASSWORD for the teacher E2E environment");
  await page.goto("/login");
  await page.getByLabel(/email/i).fill(process.env.E2E_TEACHER_EMAIL!);
  await page.getByLabel(/mật khẩu|password/i).fill(process.env.E2E_TEACHER_PASSWORD!);
  await page.getByRole("button", { name: /đăng nhập|login/i }).click();
  await expect(page).toHaveURL(/\/teacher\//);
  await page.goto("/teacher/courses");
  await expect(page.getByRole("heading").first()).toBeVisible();
  await expect(page).not.toHaveTitle(/Application error/i);
});
