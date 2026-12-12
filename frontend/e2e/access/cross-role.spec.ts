import { expect, test } from "@playwright/test";

/** B4 / luồng 5: xác nhận route guard không để user chưa đăng nhập vào dashboard. */
test("anonymous user is redirected away from teacher and admin dashboards", async ({ page }) => {
  await page.goto("/teacher/courses");
  await expect(page).toHaveURL(/\/login/);
  await page.goto("/admin/accounts");
  await expect(page).toHaveURL(/\/login/);
});
