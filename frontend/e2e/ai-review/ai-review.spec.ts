/**
 * - Chỉ bài nộp Đạt mới có nút "Review code"; chưa bấm thì không gọi AI.
 * - Bấm thì gọi đúng một lần, request không mang code; nộp lại bài sai thì kết quả cũ biến mất.
 * - AI lỗi (503 AI_BUSY) thì hiện thẻ lỗi + Thử lại, lượt lỗi không bị trừ.
 * - Hết lượt (AI_REVIEW_MAX_PER_PROBLEM, mặc định 3) thì bị chặn: API 429, nút bị khoá.
 * - API chặn bài chưa Đạt (409), bài của người khác (404), không đăng nhập (401).
 *
 * Cần thêm Ollama: backend gọi được Ollama và có model (admin GET /ai/test-connection),
 * nếu không kịch bản bị bỏ qua.
 */

import { expect, test, type Page, type Request } from "@playwright/test";

import { collectPageErrors, loginWithNewPassword, submitOnPage } from "../student/_support/student-ui";
import {
  activateStudent,
  aiServerReady,
  ApiClient,
  createWorld,
  sumTwoFunctionProblem,
  type World,
} from "../student/_support/world";

const AI_TIMEOUT_MS = 200_000;
const REVIEW_LIMIT = Number(process.env.E2E_AI_REVIEW_LIMIT ?? 3);
const CORRECT_CODE = "def sum_two(a, b):\n    return a + b\n";
const WRONG_CODE = "def sum_two(a, b):\n    return 0\n";

test.describe.configure({ mode: "serial" });

// beforeAll chỉ giữ dữ liệu + token; test gọi API qua fixture `request` của nó
// (context dùng chung qua nhiều test làm hỏng trace, xem createWorld).
let world: World;
const studentTokens: string[] = [];

test.beforeAll(async () => {
  test.skip(!(await aiServerReady()), "Backend không gọi được Ollama hoặc thiếu model: bỏ qua luồng AI review");
  world = await createWorld({ problems: [sumTwoFunctionProblem("luong-6")], studentCount: 2 });
  for (const account of world.students) studentTokens.push(await activateStudent(account));
});

const reviewButton = (page: Page) => page.getByRole("button", { name: "Review code" });
const resultCard = (page: Page) => page.getByTestId("ai-review-result");

/** Ghi lại mọi request gọi AI review của trang. */
function recordAiRequests(page: Page): Request[] {
  const requests: Request[] = [];
  page.on("request", (request) => {
    if (/\/ai\/review\/\d+$/.test(request.url())) requests.push(request);
  });
  return requests;
}

test("AI review: chỉ bài Đạt có nút, gọi đúng một lần, lỗi thì thử lại, hết lượt thì bị chặn", async ({ page, request }) => {
  test.setTimeout(15 * 60_000);
  const errors = collectPageErrors(page);
  const aiRequests = recordAiRequests(page);
  const [owner, other] = studentTokens.map((token) => new ApiClient(request, token));
  const problem = world.problems.sumFunction;

  await loginWithNewPassword(page, world.students[0]);
  await page.goto(`/student/classes/${world.courseId}/assignments/${problem.id}`);

  let wrongId = 0;
  let acceptedId = 0;

  await test.step("nộp sai: không có nút Review code", async () => {
    await expect(reviewButton(page)).toHaveCount(0);
    wrongId = await submitOnPage(page, WRONG_CODE);
    await expect(page.getByText("Sai kết quả").first()).toBeVisible();
    await expect(reviewButton(page)).toHaveCount(0);
  });

  await test.step("nộp đúng: có nút, chưa bấm thì không gọi AI", async () => {
    acceptedId = await submitOnPage(page, CORRECT_CODE);
    await expect(reviewButton(page)).toBeVisible();
    await expect(page.getByText("Bài đã pass toàn bộ testcase", { exact: false })).toBeVisible();
    await expect(page.getByTestId("ai-review-usage")).toContainText(`Còn ${REVIEW_LIMIT}/${REVIEW_LIMIT}`);
    await page.waitForTimeout(1500);
    expect(aiRequests).toHaveLength(0);
  });

  await test.step("bấm Review code: gọi đúng một lần, không gửi code, hiện kết quả", async () => {
    await reviewButton(page).click();
    await expect(page.getByRole("button", { name: /Đang review/ })).toBeDisabled();
    await expect(page.getByTestId("ai-review-loading")).toBeVisible();

    await expect(resultCard(page)).toBeVisible({ timeout: AI_TIMEOUT_MS });
    expect(aiRequests).toHaveLength(1);
    expect(aiRequests[0].method()).toBe("POST");
    expect(aiRequests[0].url()).toMatch(new RegExp(`/ai/review/${acceptedId}$`));
    expect(aiRequests[0].postData() ?? "").not.toContain("return a + b");

    await expect(page.getByTestId("ai-review-time")).toHaveCount(1);
    await expect(page.getByTestId("ai-review-space")).toHaveCount(1);
    await expect(resultCard(page)).toContainText("O(");
    await expect(resultCard(page)).toContainText("Không ảnh hưởng tới điểm");
  });

  await test.step("nộp lại bài sai: kết quả review cũ và nút biến mất", async () => {
    await submitOnPage(page, WRONG_CODE);
    await expect(resultCard(page)).toHaveCount(0);
    await expect(reviewButton(page)).toHaveCount(0);
  });

  await test.step("trang chi tiết bài nộp: bài sai không có nút, bài đúng có nút", async () => {
    await page.goto(`/student/submissions/${wrongId}`);
    await expect(page.getByText("Sai kết quả").first()).toBeVisible();
    await expect(reviewButton(page)).toHaveCount(0);

    aiRequests.length = 0;
    await page.goto(`/student/submissions/${acceptedId}`);
    await expect(reviewButton(page)).toBeVisible();
    await expect(page.getByTestId("ai-review-usage")).toContainText(`Còn ${REVIEW_LIMIT - 1}/${REVIEW_LIMIT}`);
    expect(aiRequests).toHaveLength(0);
  });

  await test.step("AI bận (503 AI_BUSY): thẻ lỗi + Thử lại, lượt lỗi không bị trừ", async () => {
    let failOnce = true;
    await page.route(/\/ai\/review\/\d+$/, async (route) => {
      if (failOnce && route.request().method() === "POST") {
        failOnce = false;
        await route.fulfill({
          status: 503,
          contentType: "application/json",
          body: JSON.stringify({ error_code: "AI_BUSY", message: "AI đang phân tích bài khác, vui lòng thử lại sau" }),
        });
        return;
      }
      await route.continue();
    });

    await reviewButton(page).click();
    // Chỉ tìm trong section AI: Next.js có route announcer cũng mang role="alert".
    const alert = page.getByTestId("ai-review-section").getByRole("alert");
    await expect(alert).toContainText("AI đang phân tích bài khác");
    await alert.getByRole("button", { name: /Thử lại/ }).click();
    await expect(resultCard(page)).toBeVisible({ timeout: AI_TIMEOUT_MS });
    await expect(page.getByTestId("ai-review-section").getByRole("alert")).toHaveCount(0);
    await page.unroute(/\/ai\/review\/\d+$/);
  });

  await test.step("dùng hết lượt: API trả 429, trang báo hết lượt và khoá nút", async () => {
    const usage = await owner.expect<{ used: number; remaining: number }>(
      "GET", `/ai/review/${acceptedId}/usage`, undefined, [200],
    );
    // Lượt lỗi giả lập ở bước trước không bị trừ: mới dùng 2 lượt thật.
    expect(usage.used).toBe(2);

    for (let index = 0; index < usage.remaining; index += 1) {
      await owner.expect("POST", `/ai/review/${acceptedId}`, { locale: "vi" }, [200]);
    }
    const exhausted = await owner.call("POST", `/ai/review/${acceptedId}`, { locale: "vi" });
    expect(exhausted.status).toBe(429);
    expect(exhausted.body.error_code).toBe("AI_REVIEW_LIMIT_REACHED");

    await page.goto(`/student/submissions/${acceptedId}`);
    await expect(page.getByTestId("ai-review-usage")).toContainText(`Bạn đã dùng hết ${REVIEW_LIMIT} lượt`);
    await expect(reviewButton(page)).toBeDisabled();
  });

  await test.step("API chặn bài chưa Đạt, bài của người khác và request không đăng nhập", async () => {
    const notAccepted = await owner.call("POST", `/ai/review/${wrongId}`, { locale: "vi" });
    expect(notAccepted.status).toBe(409);
    expect(notAccepted.body.error_code).toBe("SUBMISSION_NOT_ACCEPTED");

    const foreign = await other.call("POST", `/ai/review/${acceptedId}`, { locale: "vi" });
    expect(foreign.status).toBe(404);

    const anonymous = await new ApiClient(request).call("POST", `/ai/review/${acceptedId}`, { locale: "vi" });
    expect(anonymous.status).toBe(401);
  });

  expect(errors, "trang không có lỗi runtime").toEqual([]);
});
