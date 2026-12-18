import { expect, test } from "@playwright/test";

/** Luồng E2E cho admin: lớp hành chính, cấp tài khoản, khoá/mở khoá phiên và danh sách lớp học phần. */
test("admin can manage classes, provision and lock/unlock accounts, and view courses", async ({ page }) => {
  test.skip(
    !process.env.E2E_ADMIN_EMAIL || !process.env.E2E_ADMIN_PASSWORD,
    "Set E2E_ADMIN_EMAIL and E2E_ADMIN_PASSWORD for the admin E2E environment",
  );

  const suffix6 = Date.now().toString().slice(-6);
  const suffix4 = suffix6.slice(-4);
  const department = `E2E${suffix4}`;
  const classCode = `CQ.99.${department}`;
  const studentCode = `6551${suffix6}`;
  const studentName = `Nguyễn E2E ${suffix6}`;
  const studentEmail = `e2e-sv-${suffix6}@st.utc2.edu.vn`;

  // 1. Đăng nhập và kiểm tra trang tổng quan admin
  await page.goto("/login");
  await page.getByLabel(/email/i).fill(process.env.E2E_ADMIN_EMAIL!);
  await page.getByRole("textbox", { name: /mật khẩu|password/i }).fill(process.env.E2E_ADMIN_PASSWORD!);
  await page.getByRole("button", { name: /đăng nhập|login|sign in/i }).click();
  await expect(page).toHaveURL(/\/admin\//);
  await expect(page.getByRole("heading").first()).toBeVisible();
  await expect(page).not.toHaveTitle(/Application error/i);

  // 2. Tạo lớp hành chính mới tại /admin/classes
  await page.goto("/admin/classes");
  await expect(page.getByRole("heading").first()).toBeVisible();
  await page.getByRole("button", { name: /tạo lớp hành chính|create administrative class/i }).click();

  const classDialog = page.getByRole("dialog");
  await expect(classDialog).toBeVisible();
  await classDialog.getByLabel(/hệ đào tạo|training program/i).fill("CQ");
  await classDialog.getByLabel(/khóa|cohort/i).fill("99");
  await classDialog.getByLabel(/ngành|major/i).fill(department);
  await classDialog.getByRole("button", { name: /^tạo lớp$|^create class$/i }).click();
  await expect(classDialog).toBeHidden();

  await expect(page.getByRole("cell", { name: classCode })).toBeVisible();

  // 3. Cấp phát tài khoản sinh viên mới tại /admin/accounts
  await page.goto("/admin/accounts");
  await expect(page.getByRole("heading").first()).toBeVisible();
  await page.getByRole("button", { name: /cấp tài khoản|create account/i }).click();

  const accountDialog = page.getByRole("dialog");
  await expect(accountDialog).toBeVisible();
  await accountDialog.getByLabel(/mã sinh viên|student id/i).fill(studentCode);
  await accountDialog.getByLabel(/họ và tên|full name/i).fill(studentName);
  await accountDialog.getByLabel(/email utc2/i).fill(studentEmail);
  await accountDialog.getByLabel(/mã lớp hành chính|administrative class code/i).fill(classCode);
  await accountDialog.getByRole("button", { name: /cấp phát tài khoản|create account/i }).click();

  await expect(accountDialog.locator("code")).toHaveText(studentCode);
  await accountDialog.getByRole("button", { name: /đóng|close/i }).last().click();
  await expect(accountDialog).toBeHidden();

  // 4. Tìm kiếm, khoá và mở khoá tài khoản vừa tạo (tìm qua các trang nếu DB đã có nhiều tài khoản)
  const row = page.locator("tbody tr", { hasText: studentEmail });
  const nextPageBtn = page.getByRole("button", { name: /^sau$|^next$/i });
  while (!(await row.isVisible())) {
    if (await nextPageBtn.isDisabled()) break;
    await Promise.all([
      page.waitForResponse((res) => res.url().includes("/users") && res.request().method() === "GET" && res.status() === 200),
      nextPageBtn.click(),
    ]);
  }
  await page.getByRole("textbox", { name: /tìm|search/i }).fill(studentEmail);
  await expect(row).toBeVisible();

  await row.getByRole("button", { name: /khoá|lock/i }).click();
  const lockAlert = page.getByRole("alertdialog");
  await expect(lockAlert).toBeVisible();
  await lockAlert.getByRole("button", { name: /khoá|lock/i }).last().click();
  await expect(lockAlert).toBeHidden();
  await expect(row.getByText(/đã khoá|locked/i)).toBeVisible();

  await row.getByRole("button", { name: /mở khoá|unlock/i }).click();
  const unlockAlert = page.getByRole("alertdialog");
  await expect(unlockAlert).toBeVisible();
  await unlockAlert.getByRole("button", { name: /mở khoá|unlock/i }).last().click();
  await expect(unlockAlert).toBeHidden();
  await expect(row.getByText(/đã khoá|locked/i)).toBeHidden();

  // 5. Kiểm tra trang danh sách lớp học phần của admin
  await page.goto("/admin/courses");
  await expect(page.getByRole("heading").first()).toBeVisible();
  await expect(page).not.toHaveTitle(/Application error/i);
});
