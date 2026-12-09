/**
 * Luồng E2E 3 (docs/testing-strategy.md mục 5.2): máy chấm chấm đủ các ngôn ngữ trên
 * Judge0 thật, đi trọn đường HTTP: nộp bài → hàng đợi chấm → Judge0 → kết quả.
 *
 * - Bài chấm theo chữ ký `sum_two(a: int, b: int) -> int`: cả 5 ngôn ngữ đều Đạt, viết
 *   theo starter kiểu LeetCode (class Solution / var f = function / hàm C).
 * - Bài void `reverse_in_place(nums: int[])`: chấm theo tham số đầu sau khi gọi.
 * - Các verdict chính được chuẩn hoá đúng: sai kết quả, lỗi biên dịch, lỗi runtime.
 *
 * Chỉ gọi API (không mở trình duyệt). `tools/live_judge_check.py` vẫn giữ để kiểm tra
 * riêng Judge0 client ở mức thấp hơn.
 */

import { expect, test } from "@playwright/test";

import {
  activateStudent,
  createWorld,
  reverseInPlaceProblem,
  submitAndWait,
  sumTwoFunctionProblem,
  ApiClient,
  type World,
} from "./_support/world";

// Không dùng mode "serial": mỗi ngôn ngữ độc lập, một ngôn ngữ fail không được làm
// các ngôn ngữ còn lại bị skip. Khi một test fail, Playwright dựng worker mới và
// beforeAll tạo lại dữ liệu.

// beforeAll chỉ giữ dữ liệu + token; mỗi test gọi API qua fixture `request` riêng của nó
// (context dùng chung qua nhiều test làm hỏng trace, xem createWorld).
let world: World;
let studentToken: string;

test.beforeAll(async () => {
  world = await createWorld({ problems: [sumTwoFunctionProblem("luong-3"), reverseInPlaceProblem("luong-3")] });
  studentToken = await activateStudent(world.students[0]);
});

const SUM_SOLUTIONS: Record<string, string> = {
  python: "class Solution:\n    def sum_two(self, a: int, b: int) -> int:\n        return a + b\n",
  javascript: "var sum_two = function(a, b) {\n    return a + b;\n};\n",
  c: "int sum_two(int a, int b) {\n    return a + b;\n}\n",
  cpp: "class Solution {\npublic:\n    int sum_two(int a, int b) {\n        return a + b;\n    }\n};\n",
  java: "class Solution {\n    public int sum_two(int a, int b) {\n        return a + b;\n    }\n}\n",
};

const REVERSE_SOLUTIONS: Record<string, string> = {
  python: "class Solution:\n    def reverse_in_place(self, nums: List[int]) -> None:\n        nums.reverse()\n",
  javascript: "var reverse_in_place = function(nums) {\n    nums.reverse();\n};\n",
  c: "void reverse_in_place(int* nums, int numsSize) {\n    for (int i = 0, j = numsSize - 1; i < j; i++, j--) { int t = nums[i]; nums[i] = nums[j]; nums[j] = t; }\n}\n",
  cpp: "class Solution {\npublic:\n    void reverse_in_place(vector<int>& nums) {\n        reverse(nums.begin(), nums.end());\n    }\n};\n",
  java: "class Solution {\n    public void reverse_in_place(int[] nums) {\n        for (int i = 0, j = nums.length - 1; i < j; i++, j--) { int t = nums[i]; nums[i] = nums[j]; nums[j] = t; }\n    }\n}\n",
};

for (const [language, code] of Object.entries(SUM_SOLUTIONS)) {
  test(`chữ ký sum_two: ${language} đúng thì Đạt`, async ({ request }) => {
    test.setTimeout(3 * 60_000);
    const student = new ApiClient(request, studentToken);
    const result = await submitAndWait(student, world, world.problems.sumFunction.id, language, code);
    expect(result.status, JSON.stringify(result)).toBe("accepted");
    expect(result.passed_count).toBe(10);
  });
}

for (const [language, code] of Object.entries(REVERSE_SOLUTIONS)) {
  test(`hàm void: ${language} sửa tại chỗ thì Đạt`, async ({ request }) => {
    test.setTimeout(3 * 60_000);
    const student = new ApiClient(request, studentToken);
    const result = await submitAndWait(student, world, world.problems.reverseVoid.id, language, code);
    expect(result.status, JSON.stringify(result)).toBe("accepted");
    expect(result.passed_count).toBe(10);
  });
}

test("verdict: sai kết quả, lỗi biên dịch C++, lỗi runtime", async ({ request }) => {
  test.setTimeout(5 * 60_000);
  const student = new ApiClient(request, studentToken);
  const sumId = world.problems.sumFunction.id;

  const wrong = await submitAndWait(student, world, sumId, "python", "class Solution:\n    def sum_two(self, a, b):\n        return a + b + 1\n");
  expect(wrong.status).toBe("wrong_answer");
  expect(wrong.passed_count).toBe(0);

  const compileError = await submitAndWait(student, world, sumId, "cpp", "class Solution {\npublic:\n    int sum_two(int a, int b) { return a + b }\n};\n");
  expect(compileError.status).toBe("compile_error");
  expect(compileError.compile_output ?? "").toContain("error");

  const runtime = await submitAndWait(student, world, sumId, "python", "class Solution:\n    def sum_two(self, a, b):\n        return 1 // 0\n");
  expect(runtime.status).toBe("runtime_error");

  // Hàm void trả mảng mới mà không sửa tham số: kết quả là tham số đầu đã không đổi.
  const notInPlace = await submitAndWait(
    student, world, world.problems.reverseVoid.id, "python",
    "class Solution:\n    def reverse_in_place(self, nums):\n        return nums[::-1]\n",
  );
  expect(notInPlace.status).toBe("wrong_answer");
});
