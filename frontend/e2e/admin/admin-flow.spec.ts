import { expect, test } from "@playwright/test";

/** B4 / luồng 4: admin smoke test cho tài khoản và khóa phiên. */
test("admin can open account management", async ({ page }) => {
  test.skip(!process.env.E2E_ADMIN_EMAIL || !process.env.E2E_ADMIN_PASSWORD,
    "Set E2E_ADMIN_EMAIL and E2E_ADMIN_PASSWORD for the admin E2E environment");
  await page.goto("/login");
  await page.getByLabel(/email/i).fill(process.env.E2E_ADMIN_EMAIL!);
  await page.getByLabel(/mật khẩu|password/i).fill(process.env.E2E_ADMIN_PASSWORD!);
  await page.getByRole("button", { name: /đăng nhập|login/i }).click();
  await expect(page).toHaveURL(/\/admin\//);
  await page.goto("/admin/accounts");
  await expect(page.getByRole("heading").first()).toBeVisible();
});
