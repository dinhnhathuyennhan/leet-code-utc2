/**
 * Luồng E2E 3 (docs/testing-strategy.md mục 5.2): máy chấm chấm đủ các ngôn ngữ trên
 * Judge0 thật, đi trọn đường HTTP: nộp bài → hàng đợi chấm → Judge0 → kết quả.
 *
 * - Bài stdin/stdout: cả 5 ngôn ngữ (Python, JavaScript, C, C++, Java) đều Đạt.
 * - Bài function harness: 4 ngôn ngữ có harness (Java không hỗ trợ function mode).
 * - Các verdict chính được chuẩn hoá đúng: sai kết quả, lỗi biên dịch, lỗi runtime.
 *
 * Chỉ gọi API (không mở trình duyệt). `tools/live_judge_check.py` vẫn giữ để kiểm tra
 * riêng Judge0 client ở mức thấp hơn.
 */

import { expect, test } from "@playwright/test";

import {
  activateStudent,
  createWorld,
  submitAndWait,
  sumTwoFunctionProblem,
  sumTwoStdinProblem,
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
  world = await createWorld({ problems: [sumTwoStdinProblem("luong-3"), sumTwoFunctionProblem("luong-3")] });
  studentToken = await activateStudent(world.students[0]);
});

const STDIN_SOLUTIONS: Record<string, string> = {
  python: "a, b = map(int, input().split())\nprint(a + b)\n",
  javascript:
    "const [a, b] = require('fs').readFileSync(0, 'utf8').trim().split(/\\s+/).map(Number);\nconsole.log(a + b);\n",
  c: '#include <stdio.h>\nint main(void) {\n    long long a, b;\n    scanf("%lld %lld", &a, &b);\n    printf("%lld\\n", a + b);\n    return 0;\n}\n',
  cpp: "#include <iostream>\nint main() {\n    long long a, b;\n    std::cin >> a >> b;\n    std::cout << a + b << std::endl;\n    return 0;\n}\n",
  java:
    "import java.util.Scanner;\n\npublic class Main {\n    public static void main(String[] args) {\n        Scanner in = new Scanner(System.in);\n        long a = in.nextLong(), b = in.nextLong();\n        System.out.println(a + b);\n    }\n}\n",
};

const FUNCTION_SOLUTIONS: Record<string, string> = {
  python: "def sum_two(a, b):\n    return a + b\n",
  javascript: "function sum_two(a, b) {\n    return a + b;\n}\n",
  c: "int sum_two(int a, int b) {\n    return a + b;\n}\n",
  cpp: "int sum_two(int a, int b) {\n    return a + b;\n}\n",
};

for (const [language, code] of Object.entries(STDIN_SOLUTIONS)) {
  test(`stdin/stdout: ${language} đúng thì Đạt`, async ({ request }) => {
    test.setTimeout(3 * 60_000);
    const student = new ApiClient(request, studentToken);
    const result = await submitAndWait(student, world, world.problems.sumStdin.id, language, code);
    expect(result.status, JSON.stringify(result)).toBe("accepted");
    expect(result.passed_count).toBe(result.total_testcases);
  });
}

for (const [language, code] of Object.entries(FUNCTION_SOLUTIONS)) {
  test(`function harness: ${language} đúng thì Đạt`, async ({ request }) => {
    test.setTimeout(3 * 60_000);
    const student = new ApiClient(request, studentToken);
    const result = await submitAndWait(student, world, world.problems.sumFunction.id, language, code);
    expect(result.status, JSON.stringify(result)).toBe("accepted");
    expect(result.passed_count).toBe(10);
  });
}

test("verdict: sai kết quả, lỗi biên dịch C, lỗi runtime", async ({ request }) => {
  test.setTimeout(5 * 60_000);
  const student = new ApiClient(request, studentToken);
  const stdinId = world.problems.sumStdin.id;

  const wrong = await submitAndWait(student, world, stdinId, "python", "a, b = map(int, input().split())\nprint(a + b + 1)\n");
  expect(wrong.status).toBe("wrong_answer");
  expect(wrong.passed_count).toBe(0);

  const compileError = await submitAndWait(student, world, stdinId, "c", "int main(void) { return 0 }\n");
  expect(compileError.status).toBe("compile_error");
  expect(compileError.compile_output ?? "").toContain("error");

  const runtime = await submitAndWait(student, world, stdinId, "python", "print(1 // 0)\n");
  expect(runtime.status).toBe("runtime_error");
});
