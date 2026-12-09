"""Kiểm thử LIVE: gọi trực tiếp Judge0 client của backend với Judge0 thật.

Chạy: python -m tools.live_judge_check
Tiêu chí:
- mỗi ngôn ngữ trong config.LANGUAGES phải chạy được trên instance Judge0 local
- mỗi verdict (accepted / wrong_answer / compile_error / runtime_error /
  time_limit_exceeded) phải được chuẩn hoá đúng
- base64 encode/decode phải khớp byte-for-byte với giá trị gốc
- bộ đề ``tools/signature_suite.py`` chấm theo chữ ký hàm đúng ở mọi ngôn ngữ

Phần SAMPLES gửi chương trình đọc stdin THẲNG lên Judge0 (không qua driver) chỉ để kiểm
tra Judge0 và việc chuẩn hoá verdict của client; backend không còn chấm theo stdin/stdout.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv

# File .env nằm ở gốc repo (không có backend/.env). Đọc trước khi import app.core.config
# để lấy đúng JUDGE0_URL / JUDGE0_AUTH_TOKEN, nếu không Judge0 có bật auth sẽ trả 401.
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
load_dotenv(os.path.join(_REPO_ROOT, ".env"))

from app.core import config  # noqa: E402
import json  # noqa: E402
import time  # noqa: E402

from app.modules.submissions.judge0.signature.result import (  # noqa: E402
    extract_result,
    json_outputs_match,
    new_result_marker,
)
from app.modules.submissions.judge0.signature import parse_signature, supported_languages  # noqa: E402
from app.modules.submissions.judge0.signature.drivers import build_source, cases_stdin  # noqa: E402
from tools.signature_suite import PROBLEMS  # noqa: E402
from app.modules.submissions.judge0.judge0_client import (  # noqa: E402
    Judge0Client,
    Judge0Error,
)

# Code cho từng ngôn ngữ: (source_code, stdin, expected, language)
SAMPLES = [
    (
        "python/accepted",
        "python",
        "a, b = map(int, input().split())\nprint(a + b)\n",
        "3 4\n",
        "7\n",
        "accepted",
    ),
    (
        "python/wrong_answer",
        "python",
        "a, b = map(int, input().split())\nprint(a + b + 1)\n",
        "3 4\n",
        "7\n",
        "wrong_answer",
    ),
    (
        "python/compile_error",
        "python",
        "def broken(:\n    pass\n",
        "",
        "",
        "compile_error",
    ),
    (
        "python/runtime_error",
        "python",
        "print(1 / 0)\n",
        "",
        "",
        "runtime_error",
    ),
    (
        "cpp/accepted",
        "cpp",
        "#include <iostream>\n"
        "int main(){int a,b;std::cin>>a>>b;std::cout<<a+b<<std::endl;return 0;}\n",
        "3 4\n",
        "7\n",
        "accepted",
    ),
    (
        "cpp/compile_error",
        "cpp",
        "#include <iostream>\nint main(){ this is not c++ }\n",
        "",
        "",
        "compile_error",
    ),
    (
        "cpp/runtime_error",
        "cpp",
        "#include <iostream>\nint main(){ int* p = nullptr; std::cout << *p; return 0; }\n",
        "",
        "",
        "runtime_error",
    ),
    (
        "c/accepted",
        "c",
        "#include <stdio.h>\nint main(){int a,b;scanf(\"%d %d\",&a,&b);printf(\"%d\\n\",a+b);return 0;}\n",
        "3 4\n",
        "7\n",
        "accepted",
    ),
    (
        "java/accepted",
        "java",
        "import java.util.Scanner;\n"
        "public class Main {\n"
        "  public static void main(String[] a) {\n"
        "    Scanner s = new Scanner(System.in);\n"
        "    int x = s.nextInt(), y = s.nextInt();\n"
        "    System.out.println(x + y);\n"
        "  }\n"
        "}\n",
        "3 4\n",
        "7\n",
        "accepted",
    ),
    (
        "java/compile_error",
        "java",
        "public class Main { public static void main(String[] a) { int x = ; } }\n",
        "",
        "",
        "compile_error",
    ),
    (
        "javascript/accepted",
        "javascript",
        "const fs = require('fs');\n"
        "const d = fs.readFileSync(0, 'utf8').trim().split(/\\s+/);\n"
        "console.log(Number(d[0]) + Number(d[1]));\n",
        "3 4\n",
        "7\n",
        "accepted",
    ),
    (
        "javascript/wrong_answer",
        "javascript",
        "console.log('nope');\n",
        "",
        "7\n",
        "wrong_answer",
    ),
]


def text_outputs_match(expected: str, actual: str | None) -> bool:
    """So stdout của các mẫu stdin (bỏ khoảng trắng hai đầu)."""
    return (actual or "").strip() == expected.strip()


def _judge(client: Judge0Client, source: str, language: str, stdin: str, expected: str):
    """Chạy một testcase và trả về (status_chuẩn_hoá, stdout, result_thô).

    Không truyền `expected_output` cho Judge0: backend tự so sánh output ở tầng
    Python (xem `_judge_case` trong judge0/service.py) nên Judge0 chỉ cần
    chạy code và trả stdout. Nếu gửi kèm, Judge0 tự kết luận Wrong Answer
    và che mất lỗi biên dịch/runtime thật.
    """
    tokens = client.create_batch(source, language, [stdin], 3)
    results = client.wait_for_results(tokens, 30)
    result = results[0]
    if result.status_id != 3:  # chưa Accepted -> lấy status hệ thống
        return result.system_status, result.stdout, result
    matched = text_outputs_match(expected, result.stdout)
    return ("accepted" if matched else "wrong_answer"), result.stdout, result


def _is_syntax_error(result) -> bool:
    """Python không có bước biên dịch nên SyntaxError bị Judge0 báo thành runtime error.

    Với sinh viên, "lỗi biên dịch" mô tả đúng hơn "lỗi runtime" cho trường hợp này.
    """
    stderr = result.stderr or ""
    return "SyntaxError" in stderr or "IndentationError" in stderr


def _check_signature_suite(client: Judge0Client) -> tuple[int, int]:
    """Chạy bộ đề ``tools/signature_suite.py`` bằng driver chấm theo chữ ký trên Judge0 thật.

    Mỗi (đề, ngôn ngữ) gửi một batch gồm mọi testcase của đề; PASS khi mọi testcase
    Accepted và kết quả khớp theo ``json_outputs_match`` (giống ``_judge_case`` của backend).
    """
    passed = failed = 0
    elapsed: dict[str, list[float]] = {}
    for problem in PROBLEMS:
        signature = parse_signature(problem.signature)
        for language in supported_languages(signature):
            name = f"sig/{problem.name}/{language}"
            if language not in config.LANGUAGES:
                print(f"SKIP {name:40} ngôn ngữ không được cấu hình")
                continue
            marker = new_result_marker()
            source = build_source(signature, language, problem.solutions[language], marker)
            # Mỗi testcase một lần chạy (như khi backend chạy lại riêng từng testcase); chạy
            # chung nhiều testcase được kiểm tra bằng ``python -m tools.bench_grading``.
            stdins = [
                cases_stdin([json.dumps(args, ensure_ascii=False, separators=(",", ":"))])
                for args, _ in problem.cases
            ]
            started = time.monotonic()
            try:
                tokens = client.create_batch(source, language, stdins, 2)
                results = client.wait_for_results(tokens, 120)
            except Exception as error:
                print(f"FAIL {name:40} {type(error).__name__}: {error}")
                failed += 1
                continue
            elapsed.setdefault(language, []).append(time.monotonic() - started)
            problems = []
            for (args, expected), result in zip(problem.cases, results, strict=True):
                if result.status_id != 3:
                    problems.append(
                        f"{args!r}: {result.system_status} stderr={(result.stderr or '')[:200]!r} "
                        f"compile={(result.compile_output or '')[:300]!r}"
                    )
                    continue
                actual = extract_result(result.stdout, marker)
                if not json_outputs_match(json.dumps(expected), actual):
                    problems.append(f"{args!r}: expected {expected!r}, got {actual!r}")
            cpu = max((r.time or 0) for r in results)
            memory = max((r.memory or 0) for r in results)
            if problems:
                print(f"FAIL {name:40} " + " | ".join(problems))
                failed += 1
            else:
                print(f"PASS {name:40} tests={len(results)} max_time={cpu}s max_mem={memory}KB")
                passed += 1
    for language, values in elapsed.items():
        print(f"     {language:10} thời gian trung bình mỗi batch (gồm chờ hàng đợi): {sum(values) / len(values):.2f}s")
    return passed, failed


def _check_signature_compile_errors(client: Judge0Client) -> tuple[int, int]:
    """Lỗi biên dịch trong code sinh viên phải ra compile_error, đúng tên file/dòng."""
    signature = parse_signature(PROBLEMS[0].signature)
    broken = {
        "python": ("class Solution:\n    def twoSum(self, nums, target)\n        return []\n", "line 2"),
        "c": (
            "int* twoSum(int* nums, int numsSize, int target, int* returnSize) {\n    int x = ;\n}\n",
            "solution.c:2",
        ),
        "cpp": (
            "class Solution {\npublic:\n    vector<int> twoSum(vector<int>& nums, int target) {\n"
            "        return nope;\n    }\n};\n",
            "solution.cpp:4",
        ),
        "java": (
            "class Solution {\n    public int[] twoSum(int[] nums, int target) {\n        return nope;\n    }\n}\n",
            "Main.java:3",
        ),
    }
    passed = failed = 0
    for language, (code, location) in broken.items():
        name = f"sig/compile_error/{language}"
        try:
            tokens = client.create_batch(build_source(signature, language, code, new_result_marker()), language, ["[[[1],1]]"], 2)
            [result] = client.wait_for_results(tokens, 60)
        except Exception as error:
            print(f"FAIL {name:40} {type(error).__name__}: {error}")
            failed += 1
            continue
        output = (result.compile_output or "") + (result.stderr or "")
        ok = result.system_status == "compile_error" and location in output
        print(f"{'PASS' if ok else 'FAIL'} {name:40} status={result.system_status} output={output[:160]!r}")
        passed += ok
        failed += not ok
    return passed, failed


def main() -> int:
    print("=" * 74)
    print("LIVE JUDGE0 CHECK  ->", os.getenv("JUDGE0_URL", "<unset>"))
    print("=" * 74)

    passed = 0
    failed = 0
    client = Judge0Client()
    try:
        for name, language, source, stdin, expected, want_status in SAMPLES:
            if language not in config.LANGUAGES:
                print(f"SKIP {name:32} ngôn ngữ không được cấu hình")
                continue
            try:
                status, stdout, result = _judge(client, source, language, stdin, expected)
                # Python báo SyntaxError ở bước chạy -> đổi thành compile_error
                # cho đúng nghĩa (giống logic trong judge0/service.py).
                if status == "runtime_error" and _is_syntax_error(result):
                    status = "compile_error"
            except Judge0Error as error:
                print(f"FAIL {name:32} Judge0Error: {error}")
                failed += 1
                continue
            except Exception as error:
                print(f"FAIL {name:32} exception: {type(error).__name__}: {error}")
                failed += 1
                continue

            ok = status == want_status
            marker = "PASS" if ok else "FAIL"
            detail = f"status={status:22} time={result.time} mem={result.memory}"
            if not ok:
                detail += f"  (expected {want_status})"
                detail += f"  stdout={stdout!r} stderr={(result.stderr or '')[:120]!r}"
                detail += f"  compile={(result.compile_output or '')[:120]!r}"
            print(f"{marker} {name:32} {detail}")
            if ok:
                passed += 1
            else:
                failed += 1

        # --- Kiểm tra base64 round-trip với ký tự đặc biệt ---
        # Dùng chr() để tránh escape qua shell: "héllo" + dấu nháy + xuống dòng + tab.
        print("-" * 74)
        unicode_text = "héllo ✓ " + '"' + "\n" + "\t"
        tricky = f"print({unicode_text!r})\n"
        try:
            status, stdout, _ = _judge(client, tricky, "python", "", unicode_text + "\n")
            # stdout phải giống byte-for-byte với chuỗi đã gửi (kể cả dấu xuống dòng, tab).
            ok = status == "accepted" and stdout == unicode_text + "\n"
            print(
                f"{'PASS' if ok else 'FAIL'} {'base64/unicode round-trip':32} "
                f"status={status} stdout={stdout!r}"
            )
            passed += 1 if ok else 0
            failed += 0 if ok else 1
        except Exception as error:
            print(f"FAIL {'base64/unicode round-trip':32} {error}")
            failed += 1

        # --- Nhiều testcase: 1 fail giữa -> vẫn wrong_answer, đếm đúng số đạt ---
        print("-" * 74)
        try:
            # Judge0 chỉ chạy code, không so sánh output -> script tự so sánh
            # giống hệt `_judge_case` của backend.
            expected_list = ["1\n", "999\n", "3\n"]
            tokens = client.create_batch(
                "print(int(input()))\n", "python", ["1\n", "2\n", "3\n"], 3
            )
            results = client.wait_for_results(tokens, 30)
            statuses = []
            for result, expected in zip(results, expected_list, strict=True):
                if result.status_id != 3:
                    statuses.append(result.system_status)
                elif text_outputs_match(expected, result.stdout):
                    statuses.append("accepted")
                else:
                    statuses.append("wrong_answer")
            overall = next((s for s in statuses if s != "accepted"), "accepted")
            passed_count = statuses.count("accepted")
            ok = (
                overall == "wrong_answer"
                and passed_count == 2
                and len(results) == 3
                and statuses[0] == "accepted"
                and statuses[1] == "wrong_answer"
                and statuses[2] == "accepted"
            )
            print(
                f"{'PASS' if ok else 'FAIL'} {'multi-testcase aggregation':32} "
                f"status={overall} passed={passed_count}/3 per_tc={statuses}"
            )
            passed += 1 if ok else 0
            failed += 0 if ok else 1
        except Exception as error:
            print(f"FAIL {'multi-testcase aggregation':32} {error}")
            failed += 1

        # --- Chấm theo chữ ký hàm: bộ đề phủ mọi kiểu, đủ 5 ngôn ngữ ---
        print("-" * 74)
        for ok, bad in (_check_signature_suite(client), _check_signature_compile_errors(client)):
            passed += ok
            failed += bad

        # --- Code rỗng phải bị từ chối ---
        print("-" * 74)
        try:
            client.create_batch("   \n  ", "python", [""], 3)
            print(f"FAIL {'empty source rejected':32} không ném lỗi")
            failed += 1
        except Exception:
            print(f"PASS {'empty source rejected':32} ném lỗi đúng")
            passed += 1
    finally:
        client.close()

    print("=" * 74)
    print(f"RESULT: {passed} passed, {failed} failed")
    print("=" * 74)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
