import { expect, test } from "@playwright/test";

/** Luồng E2E cho giảng viên (không phụ thuộc Judge0 / AI review). */
test("teacher can manage courses, sessions, and view submissions", async ({ page }) => {
  test.skip(
    !process.env.E2E_TEACHER_EMAIL || !process.env.E2E_TEACHER_PASSWORD,
    "Set E2E_TEACHER_EMAIL and E2E_TEACHER_PASSWORD for the teacher E2E environment",
  );

  const suffix = Date.now().toString().slice(-6);
  const courseCode = `E2EPY${suffix}`;
  const courseName = `Lập trình Python E2E ${suffix}`;
  const sessionTitle = `Buổi 1: Nhập môn ${suffix}`;

  // 1. Đăng nhập và vào trang tổng quan giảng viên (/teacher)
  await page.goto("/login");
  await page.getByLabel(/email/i).fill(process.env.E2E_TEACHER_EMAIL!);
  await page.getByRole("textbox", { name: /mật khẩu|password/i }).fill(process.env.E2E_TEACHER_PASSWORD!);
  await page.getByRole("button", { name: /đăng nhập|login|sign in/i }).click();
  await expect(page).toHaveURL(/\/teacher(\/|$)/);
  await expect(page.getByRole("heading").first()).toBeVisible();
  await expect(page).not.toHaveTitle(/Application error/i);

  // 2. Tạo lớp học phần mới tại /teacher/courses
  await page.goto("/teacher/courses");
  await expect(page.getByRole("heading").first()).toBeVisible();
  await page.getByRole("button", { name: /tạo khóa học|create course/i }).click();

  const createDialog = page.getByRole("dialog");
  await expect(createDialog).toBeVisible();
  await createDialog.getByLabel(/mã khóa học|course code/i).fill(courseCode);
  await createDialog.getByLabel(/tên khóa học|course name/i).fill(courseName);
  await createDialog.getByLabel(/ngày bắt đầu|start date/i).fill("2026-09-01");
  await createDialog.getByLabel(/ngày kết thúc|end date/i).fill("2026-12-31");
  await createDialog.getByRole("button", { name: /tạo khóa học|create course/i }).click();
  await expect(createDialog).toBeHidden();

  // 3. Mở chi tiết lớp học phần vừa tạo và tạo buổi học
  await page.goto(`/teacher/courses/${courseCode}`);
  await expect(page.getByRole("heading", { name: new RegExp(courseCode) })).toBeVisible();

  await page.getByRole("button", { name: /tạo buổi học|create session/i }).click();
  const sessionDialog = page.getByRole("dialog");
  await expect(sessionDialog).toBeVisible();
  await sessionDialog.getByLabel(/tiêu đề buổi học|session title/i).fill(sessionTitle);
  await sessionDialog.getByLabel(/thời gian mở|opening time/i).fill("2026-09-05");
  await sessionDialog.getByLabel(/hạn nộp bài|submission deadline/i).fill("2026-09-12");
  await sessionDialog.getByRole("button", { name: /công bố buổi học|publish session/i }).click();
  await expect(sessionDialog).toBeHidden();

  await expect(page.getByText(sessionTitle)).toBeVisible();

  // 4. Kiểm tra các tab Sinh viên / Bảng điểm
  await page.getByRole("tab", { name: /sinh viên|student/i }).click();
  await expect(page).toHaveURL(/tab=students/);
  await page.getByRole("tab", { name: /bảng điểm|grades/i }).click();
  await expect(page).toHaveURL(/tab=grades/);

  // 5. Dọn dẹp: xóa lớp học phần vừa tạo
  await page.getByRole("button", { name: /xoá lớp|delete course/i }).click();
  const confirmDialog = page.getByRole("alertdialog");
  await expect(confirmDialog).toBeVisible();
  await confirmDialog.getByRole("button", { name: /xoá lớp|delete course/i }).click();
  await expect(page).toHaveURL(/\/teacher\/courses$/);

  // 6. Kiểm tra trang danh sách bài nộp
  await page.goto("/teacher/submissions");
  await expect(page.getByRole("heading").first()).toBeVisible();
  await expect(page).not.toHaveTitle(/Application error/i);
});
