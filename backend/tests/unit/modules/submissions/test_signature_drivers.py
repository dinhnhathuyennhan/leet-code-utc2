"""Driver chấm theo chữ ký: biên dịch và chạy THẬT bằng toolchain trên máy.

Mỗi đề trong ``tools/signature_suite.py`` có lời giải đúng cho mọi ngôn ngữ chữ ký hỗ trợ;
test dựng source bằng driver, chạy từng testcase riêng (như khi chạy lại) lẫn mọi testcase
trong một lần chạy (như khi chấm), lấy kết quả bằng ``extract_result``/``extract_case_outputs``
và so bằng ``json_outputs_match`` giống luồng chấm thật. Ngôn ngữ thiếu toolchain được skip.
Judge0 thật được kiểm tra riêng bằng ``python -m tools.live_judge_check``.
"""
import json
import os

import pytest

from app.modules.submissions.judge0.signature.result import (
    extract_case_outputs,
    extract_result,
    json_outputs_match,
    new_result_marker,
)
from app.modules.submissions.judge0.signature import (
    generate_starter,
    parse_signature,
    supported_languages,
    validate_testcase,
)
from app.modules.submissions.judge0.signature.drivers import build_source, cases_stdin
from tests.support.local_judge import CompileError, LocalProgram, toolchain_available
from tools.signature_suite import PROBLEMS

CASES = [
    pytest.param(problem, language, id=f"{problem.name}-{language}")
    for problem in PROBLEMS
    for language in supported_languages(parse_signature(problem.signature))
]


def _require(language: str) -> None:
    if not toolchain_available(language):
        pytest.skip(f"Máy không có toolchain cho {language}")


def _args(args) -> str:
    return json.dumps(args, ensure_ascii=False, separators=(",", ":"))


def _run(language: str, signature, code: str, cases):
    """Dựng source, chạy riêng từng testcase; trả list (RunResult, actual JSON hoặc None)."""
    marker = new_result_marker()
    program = LocalProgram(language, build_source(signature, language, code, marker))
    try:
        outputs = []
        for args, _expected in cases:
            result = program.run(cases_stdin([_args(args)]))
            outputs.append((result, extract_result(result.stdout, marker)))
        return outputs
    finally:
        program.close()


def _run_together(language: str, signature, code: str, cases):
    """Chạy mọi testcase trong một lần chạy; trả (RunResult, list CaseOutput)."""
    marker = new_result_marker()
    program = LocalProgram(language, build_source(signature, language, code, marker, 2))
    try:
        result = program.run(cases_stdin([_args(args) for args, _ in cases]))
    finally:
        program.close()
    return result, extract_case_outputs(result.stdout, marker, len(cases))


def test_suite_covers_every_language_and_valid_testcases():
    languages = set()
    for problem in PROBLEMS:
        signature = parse_signature(problem.signature)
        assert set(problem.solutions) == set(supported_languages(signature)), problem.name
        languages |= set(problem.solutions)
        for index, (args, expected) in enumerate(problem.cases, start=1):
            validate_testcase(signature, args, expected, f"{problem.name} #{index}")
    assert languages == {"python", "javascript", "c", "cpp", "java"}


@pytest.mark.parametrize("problem, language", CASES)
def test_correct_solution_is_accepted(problem, language):
    _require(language)
    signature = parse_signature(problem.signature)
    for (args, expected), (result, actual) in zip(
        problem.cases, _run(language, signature, problem.solutions[language], problem.cases), strict=True
    ):
        assert result.exit_code == 0, result.stderr
        assert actual is not None, f"output không hợp lệ: {result.stdout!r} / {result.stderr}"
        assert json_outputs_match(json.dumps(expected), actual), (args, expected, actual)


@pytest.mark.parametrize("problem, language", CASES)
def test_all_testcases_in_one_run_are_accepted(problem, language):
    _require(language)
    signature = parse_signature(problem.signature)
    result, outputs = _run_together(language, signature, problem.solutions[language], problem.cases)
    assert result.exit_code == 0, result.stderr
    assert len(outputs) == len(problem.cases), (result.stdout, result.stderr)
    for (args, expected), output in zip(problem.cases, outputs, strict=True):
        assert json_outputs_match(json.dumps(expected), output.json), (args, expected, output)
        assert 0 <= output.seconds < 5


@pytest.mark.parametrize("problem, language", CASES)
def test_generated_starter_compiles_or_parses(problem, language):
    """Starter (thân hàm rỗng) phải dựng được source; Python/JS chạy và trả null."""
    _require(language)
    signature = parse_signature(problem.signature)
    starter = generate_starter(signature, language)
    if language in ("c", "cpp", "java"):
        # Thân hàm rỗng có kiểu trả về khác void: Java báo "missing return", C/C++ chỉ cảnh
        # báo. Chỉ cần lỗi (nếu có) không nằm ở phần driver.
        try:
            LocalProgram(language, build_source(signature, language, starter, new_result_marker())).close()
        except CompileError as error:
            assert language == "java" and "missing return statement" in str(error), str(error)
            assert "Main.java" in str(error)
        return
    [(result, _actual)] = _run(language, signature, starter, problem.cases[:1])
    if result.exit_code != 0:
        # Thân hàm rỗng như LeetCode: Python báo IndentationError, đúng dòng của starter.
        assert language == "python" and "IndentationError" in result.stderr, result.stderr
        assert 'File "solution.py"' in result.stderr


TWO_SUM = parse_signature(PROBLEMS[0].signature)
TWO_SUM_CASE = [([[2, 7, 11, 15], 9], [0, 1])]

NOISY = {
    "python": """import sys
print("debug", file=sys.stdout)
class Solution:
    def twoSum(self, nums, target):
        print("trong hàm")
        sys.stdout.write("@@CHAM_CODE_RESULT@@[9,9]")
        return [0, 1]
""",
    "javascript": """var twoSum = function(nums, target) {
    console.log("trong hàm", nums);
    return [0, 1];
};
""",
    "c": """int* twoSum(int* nums, int numsSize, int target, int* returnSize) {
    printf("debug không xuống dòng");
    int* r = malloc(8); r[0] = 0; r[1] = 1; *returnSize = 2; return r;
}
""",
    "cpp": """class Solution {
public:
    vector<int> twoSum(vector<int>& nums, int target) {
        ios::sync_with_stdio(false);
        cout << "debug cout ";
        printf("debug printf ");
        return {0, 1};
    }
};
""",
    "java": """// Bài làm có comment tiếng Việt: chú thích ở đây.
package com.student;
import java.util.HashMap;
import java.util.Map;

public class Solution {
    public int[] twoSum(int[] nums, int target) {
        System.out.println("gỡ lỗi " + nums.length);
        Map<Integer, Integer> m = new HashMap<>();
        return new int[]{0, 1};
    }
}
""",
}


@pytest.mark.parametrize("language", list(NOISY))
def test_student_output_does_not_break_result(language):
    _require(language)
    [(result, actual)] = _run(language, TWO_SUM, NOISY[language], TWO_SUM_CASE)
    assert result.exit_code == 0, result.stderr
    assert actual is not None and json.loads(actual) == [0, 1], result.stdout


RUNTIME_ERROR = {
    "python": "class Solution:\n    def twoSum(self, nums, target):\n        return nums[100]\n",
    "javascript": "var twoSum = function(nums, target) {\n    return nums.missing.x;\n};\n",
    "c": "int* twoSum(int* nums, int numsSize, int target, int* returnSize) {\n    abort();\n}\n",
    "cpp": "class Solution {\npublic:\n    vector<int> twoSum(vector<int>& nums, int target) { throw runtime_error(\"boom\"); }\n};\n",
    "java": "class Solution {\n    public int[] twoSum(int[] nums, int target) { return new int[]{nums[100]}; }\n}\n",
}


@pytest.mark.parametrize("language", list(NOISY))
def test_student_output_is_kept_out_of_every_result_in_one_run(language):
    _require(language)
    result, outputs = _run_together(language, TWO_SUM, NOISY[language], TWO_SUM_CASE * 3)
    assert result.exit_code == 0, result.stderr
    assert [json.loads(output.json) for output in outputs] == [[0, 1]] * 3, result.stdout


@pytest.mark.parametrize("language", list(RUNTIME_ERROR))
def test_runtime_error_stops_the_run_before_later_testcases(language):
    """Testcase lỗi thì dừng: backend chạy lại riêng các testcase từ đó để biết đúng lỗi."""
    _require(language)
    good = TWO_SUM_CASE[0]
    bad = ([[1, 2], 3], [0, 1])
    code = {
        "python": "class Solution:\n    def twoSum(self, nums, target):\n        return [0, 1] if len(nums) > 2 else nums[100]\n",
        "javascript": "var twoSum = function(nums, target) {\n    if (nums.length > 2) return [0, 1];\n    return nums.missing.x;\n};\n",
        "c": "int* twoSum(int* nums, int numsSize, int target, int* returnSize) {\n    if (numsSize <= 2) abort();\n    int* r = malloc(8); r[0] = 0; r[1] = 1; *returnSize = 2; return r;\n}\n",
        "cpp": "class Solution {\npublic:\n    vector<int> twoSum(vector<int>& nums, int target) { if (nums.size() <= 2) throw runtime_error(\"boom\"); return {0, 1}; }\n};\n",
        "java": "class Solution {\n    public int[] twoSum(int[] nums, int target) { if (nums.length <= 2) return new int[]{nums[100]}; return new int[]{0, 1}; }\n}\n",
    }[language]
    result, outputs = _run_together(language, TWO_SUM, code, [good, bad, good])
    assert result.exit_code != 0
    assert [json.loads(output.json) for output in outputs] == [[0, 1]]


@pytest.mark.parametrize("language, code", [
    ("javascript", "var twoSum = function(nums, target) {\n    while (nums.length < 3) {}\n    return [0, 1];\n};\n"),
    ("java", (
        "class Solution {\n    public int[] twoSum(int[] nums, int target) {\n        long spin = 0;\n"
        "        while (nums.length < 3) spin++;\n        return new int[]{0, 1};\n    }\n}\n"
    )),
])
def test_endless_testcase_is_stopped_and_reported_as_time_limit(language, code):
    """JS (vm timeout) và Java (thread) dừng testcase chạy quá thời gian chờ và báo TLE."""
    _require(language)
    marker = new_result_marker()
    program = LocalProgram(language, build_source(TWO_SUM, language, code, marker, 0.5))
    try:
        result = program.run(cases_stdin(["[[2,7,11],9]", "[[1,2],3]", "[[2,7,11],9]"]))
    finally:
        program.close()
    outputs = extract_case_outputs(result.stdout, marker, 3)
    assert result.exit_code != 0
    assert [o.timed_out for o in outputs] == [False, True]


@pytest.mark.skipif(not hasattr(os, "fork"), reason="Cần fork (Linux, như Judge0)")
@pytest.mark.parametrize("language, code", [
    ("python", "seen = []\nclass Solution:\n    def twoSum(self, nums, target):\n        seen.append(1)\n        return [len(seen), 0]\n"),
    ("c", "static int seen = 0;\nint* twoSum(int* nums, int numsSize, int target, int* returnSize) {\n    int* r = malloc(8); r[0] = ++seen; r[1] = 0; *returnSize = 2; return r;\n}\n"),
    ("cpp", "int seen = 0;\nclass Solution {\npublic:\n    vector<int> twoSum(vector<int>& nums, int target) { return {++seen, 0}; }\n};\n"),
])
def test_global_state_does_not_leak_between_testcases(language, code):
    """C, C++, Python chạy mỗi testcase trong một tiến trình con: biến toàn cục bắt đầu lại."""
    _require(language)
    result, outputs = _run_together(language, TWO_SUM, code, TWO_SUM_CASE * 3)
    assert result.exit_code == 0, result.stderr
    assert [json.loads(output.json) for output in outputs] == [[1, 0]] * 3


@pytest.mark.parametrize("language", list(RUNTIME_ERROR))
def test_runtime_error_exits_non_zero_without_result(language):
    _require(language)
    [(result, actual)] = _run(language, TWO_SUM, RUNTIME_ERROR[language], TWO_SUM_CASE)
    assert result.exit_code != 0
    assert actual is None


def test_python_runtime_error_traceback_shows_only_student_lines():
    [(result, _)] = _run("python", TWO_SUM, RUNTIME_ERROR["python"], TWO_SUM_CASE)
    assert 'File "solution.py", line 3, in twoSum' in result.stderr
    assert "IndexError" in result.stderr
    assert "_cham" not in result.stderr


def test_python_syntax_error_reports_student_line():
    _require("python")
    [(result, actual)] = _run("python", TWO_SUM, "class Solution:\n    def twoSum(self, nums, target)\n        return []\n", TWO_SUM_CASE)
    assert actual is None and result.exit_code != 0
    assert 'File "solution.py", line 2' in result.stderr
    assert "SyntaxError" in result.stderr


def test_python_main_block_and_free_function_are_supported():
    _require("python")
    code = "def twoSum(nums, target):\n    return [0, 1]\n\nif __name__ == '__main__':\n    print(twoSum([1], 2))\n    raise SystemExit(5)\n"
    [(result, actual)] = _run("python", TWO_SUM, code, TWO_SUM_CASE)
    assert result.exit_code == 0 and json.loads(actual) == [0, 1]


def test_missing_function_is_reported():
    _require("python")
    [(result, actual)] = _run("python", TWO_SUM, "class Solution:\n    pass\n", TWO_SUM_CASE)
    assert actual is None and "twoSum" in result.stderr


@pytest.mark.parametrize("language, code, line", [
    ("c", "int* twoSum(int* nums, int numsSize, int target, int* returnSize) {\n    int x = ;\n}\n", 2),
    ("cpp", "class Solution {\npublic:\n    vector<int> twoSum(vector<int>& nums, int target) {\n        return nope;\n    }\n};\n", 4),
    ("java", "import java.util.*;\nclass Solution {\n    public int[] twoSum(int[] nums, int target) {\n        return nope;\n    }\n}\n", 4),
])
def test_compile_error_line_numbers_match_student_code(language, code, line):
    _require(language)
    with pytest.raises(CompileError) as error:
        LocalProgram(language, build_source(TWO_SUM, language, code, new_result_marker()))
    message = str(error.value)
    expected = {"c": f"solution.c:{line}:", "cpp": f"solution.cpp:{line}:", "java": f"Main.java:{line}:"}[language]
    assert expected in message, message


def test_wrong_answer_is_detected():
    _require("cpp")
    code = "class Solution {\npublic:\n    vector<int> twoSum(vector<int>& nums, int target) { return {1, 0}; }\n};\n"
    [(result, actual)] = _run("cpp", TWO_SUM, code, TWO_SUM_CASE)
    assert result.exit_code == 0
    assert not json_outputs_match("[0,1]", actual)


def test_c_null_array_with_positive_size_is_runtime_error():
    _require("c")
    code = "int* twoSum(int* nums, int numsSize, int target, int* returnSize) {\n    *returnSize = 2;\n    return NULL;\n}\n"
    [(result, actual)] = _run("c", TWO_SUM, code, TWO_SUM_CASE)
    assert result.exit_code != 0 and actual is None


COUNT_CHARS = parse_signature(
    {"function_name": "countChars", "params": [{"name": "words", "type": "string[]"}], "return_type": "int"}
)
COUNT_CHARS_C = """int countChars(char** words, int wordsSize) {
    int total = 0;
    for (int i = 0; i < wordsSize; ++i) total += (int)strlen(words[i]);
    return total;
}
"""


@pytest.mark.skipif(os.name == "nt", reason="Cần ulimit để giới hạn bộ nhớ như Judge0")
def test_c_large_string_array_fits_in_judge0_memory_limit():
    """Bộ nhớ đọc input tăng theo tổng độ dài chuỗi, không theo bình phương."""
    _require("c")
    words = [f"SV{index:05d}" for index in range(40_000)]
    program = LocalProgram("c", build_source(COUNT_CHARS, "c", COUNT_CHARS_C, marker := new_result_marker()))
    try:
        # 128000 KB: MEMORY_LIMIT mặc định của Judge0, giới hạn bằng rlimit
        program.run_command = ["sh", "-c", 'ulimit -v 128000 && exec "$0"', *program.run_command]
        result = program.run(cases_stdin([_args([words])]))
    finally:
        program.close()
    assert result.exit_code == 0, result.stderr
    assert json.loads(extract_result(result.stdout, marker)) == 7 * len(words)


def test_c_strings_with_escapes_are_read_completely():
    _require("c")
    # Hai chuỗi dài có escape ở đầu: vùng đệm mà dừng ở escape thì tràn hẳn, không lọt vào phần dư
    words = ['"', "\\", '\\"', "a\nb", "", "Đ", "😀", '"' + "x" * 1000, "\\" + "y" * 1000]
    marker = new_result_marker()
    program = LocalProgram("c", build_source(COUNT_CHARS, "c", COUNT_CHARS_C, marker))
    try:
        # ensure_ascii=True đi qua nhánh \\uXXXX và cặp surrogate
        for ensure_ascii in (False, True):
            result = program.run(cases_stdin([json.dumps([words], ensure_ascii=ensure_ascii)]))
            assert result.exit_code == 0, result.stderr
            total = json.loads(extract_result(result.stdout, marker))
            assert total == sum(len(word.encode("utf-8")) for word in words)
    finally:
        program.close()


def test_build_source_rejects_unsupported_language():
    signature = parse_signature({"function_name": "f", "params": [{"name": "d", "type": "any"}], "return_type": "int"})
    with pytest.raises(ValueError):
        build_source(signature, "java", "", new_result_marker())
