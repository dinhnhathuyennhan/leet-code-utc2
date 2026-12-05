/**
 * Luồng E2E 1 (docs/testing-strategy.md mục 5.2): sinh viên đăng nhập bằng mật khẩu tạm
 * → bắt buộc đổi mật khẩu → làm bài sai → làm bài đúng → xem kết quả và lịch sử nộp bài.
 *
 * Cần: backend, frontend, Judge0 đang chạy và biến E2E_ADMIN_EMAIL / E2E_ADMIN_PASSWORD.
 * Dữ liệu (giảng viên, sinh viên, lớp, bài) do kịch bản tự tạo.
 */

import { expect, test } from "@playwright/test";

import { collectPageErrors, editorOf, firstLogin, submitOnPage } from "./_support/student-ui";
import { createWorld, sumTwoFunctionProblem, type World } from "./_support/world";

test.describe.configure({ mode: "serial" });

let world: World;

test.beforeAll(async () => {
  world = await createWorld({ problems: [sumTwoFunctionProblem("luong-1")] });
});

test("sinh viên mới đổi mật khẩu, làm bài sai rồi đúng và xem kết quả", async ({ page }) => {
  test.setTimeout(6 * 60_000);
  const errors = collectPageErrors(page);
  const [student] = world.students;
  const problem = world.problems.sumFunction;

  await test.step("đăng nhập bằng mật khẩu tạm bị buộc đổi mật khẩu", async () => {
    await firstLogin(page, student);
  });

  await test.step("thấy lớp và bài tập vừa được giao", async () => {
    await page.goto("/student/classes");
    await expect(page.getByText(world.courseName).first()).toBeVisible();

    await page.locator(`a[href="/student/classes/${world.courseId}"]`).first().click();
    await expect(page).toHaveURL(new RegExp(`/student/classes/${world.courseId}`));
    await expect(page.getByText(problem.title).first()).toBeVisible();

    await page.locator(`a[href="/student/classes/${world.courseId}/assignments/${problem.id}"]`).first().click();
    await expect(page).toHaveURL(new RegExp(`/assignments/${problem.id}`));
    await expect(page.getByText("Testcase mẫu").first()).toBeVisible();
    await expect(editorOf(page)).toHaveValue(/def sum_two/);
  });

  // submission_id của từng lần nộp, để đối chiếu đúng dòng trong lịch sử.
  const submitted: { id: number; status: string }[] = [];

  await test.step("làm sai: Sai kết quả, không đạt điểm tối đa", async () => {
    submitted.push({ id: await submitOnPage(page, "def sum_two(a, b):\n    return a - b\n"), status: "Sai kết quả" });
    await expect(page.getByText("Sai kết quả", { exact: true }).first()).toBeVisible();
    await expect(page.getByText("10/10")).toHaveCount(0);
  });

  await test.step("lỗi cú pháp: Lỗi biên dịch", async () => {
    submitted.push({ id: await submitOnPage(page, "def sum_two(a, b)\n    return a + b\n"), status: "Lỗi biên dịch" });
    await expect(page.getByText("Lỗi biên dịch", { exact: true }).first()).toBeVisible();
  });

  await test.step("làm đúng: Đạt, qua 10/10 testcase", async () => {
    submitted.push({ id: await submitOnPage(page, "def sum_two(a, b):\n    return a + b\n"), status: "Đạt" });
    await expect(page.getByText("Đạt", { exact: true }).first()).toBeVisible();
    await expect(page.getByText("10/10").first()).toBeVisible();
  });

  await test.step("lịch sử nộp bài có đủ ba lần nộp", async () => {
    await page.goto("/student/history");
    // Trang luôn có nút lọc "Đạt" / "Sai kết quả" / "Lỗi biên dịch": phải kiểm tra trong
    // đúng dòng của từng bài nộp, không tìm chữ trên cả trang.
    const rows = page.locator('a[href^="/student/submissions/"]').filter({ hasText: problem.title });
    await expect(rows).toHaveCount(3);
    for (const { id, status } of submitted) {
      const row = page.locator(`a[href="/student/submissions/${id}"]`);
      await expect(row).toContainText(problem.title);
      await expect(row.getByText(status, { exact: true })).toBeVisible();
    }
  });

  expect(errors, "trang không có lỗi runtime").toEqual([]);
});
