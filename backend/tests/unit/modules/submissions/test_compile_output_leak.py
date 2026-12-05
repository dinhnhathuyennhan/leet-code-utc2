"""
`compile_output` của bài nộp được trả về cho sinh viên, nên không được chứa dữ liệu của
testcase ẩn.

Với Python/JS, "lỗi biên dịch" được nhận diện qua stderr (chứa `SyntaxError`), mà stderr do
chính code sinh viên điều khiển: `raise SyntaxError(sys.stdin.read())` sẽ in input của
testcase ẩn ra stderr. Vì vậy stderr chỉ được dùng làm `compile_output` khi lấy từ testcase
mẫu (input sinh viên vốn đã biết). Lỗi biên dịch thật của Judge0 (status 6, C/C++/Java)
không phụ thuộc input nên vẫn hiển thị nguyên văn.
"""

from app.models import Testcase
from app.modules.submissions.judge0 import service as judge_service
from app.modules.submissions.judge0.judge0_client import Judge0Result

HIDDEN_INPUT = "100 250"
LEAK_STDERR = (
    "Traceback (most recent call last):\n"
    '  File "script.py", line 7, in <module>\n'
    f"SyntaxError: LEAK:'{HIDDEN_INPUT}'\n"
)
REAL_SYNTAX_STDERR = '  File "script.py", line 1\n    def broken(:\n               ^\nSyntaxError: invalid syntax\n'


def _tc(testcase_id: int, *, sample: bool) -> Testcase:
    return Testcase(testcase_id=testcase_id, problem_id=1, input="x", expected_output="y", is_sample=sample)


def _result(status_id: int, *, stderr: str | None = None, compile_output: str | None = None) -> Judge0Result:
    return Judge0Result("t", status_id, None, stderr, compile_output, None, 0.01, 1)


def _judged(result: Judge0Result) -> tuple[Judge0Result, str, None]:
    return (result, result.system_status, None)


def test_stderr_syntax_error_on_hidden_testcase_is_not_exposed():
    testcases = [_tc(1, sample=True), _tc(2, sample=True), _tc(3, sample=False)]
    judged = [
        _judged(_result(3)),
        _judged(_result(3)),
        _judged(_result(11, stderr=LEAK_STDERR)),
    ]
    assert judged[2][1] == "compile_error"

    output = judge_service._compile_output_of(judged, testcases)

    assert output is not None
    assert HIDDEN_INPUT not in output
    assert "LEAK" not in output


def test_real_syntax_error_on_sample_testcase_is_shown():
    testcases = [_tc(1, sample=True), _tc(2, sample=False)]
    judged = [
        _judged(_result(11, stderr=REAL_SYNTAX_STDERR)),
        _judged(_result(11, stderr=REAL_SYNTAX_STDERR)),
    ]

    assert judge_service._compile_output_of(judged, testcases) == REAL_SYNTAX_STDERR


def test_sample_output_is_preferred_when_hidden_testcase_errors_first():
    testcases = [_tc(1, sample=False), _tc(2, sample=True)]
    judged = [
        _judged(_result(11, stderr=LEAK_STDERR)),
        _judged(_result(11, stderr=REAL_SYNTAX_STDERR)),
    ]

    assert judge_service._compile_output_of(judged, testcases) == REAL_SYNTAX_STDERR


def test_judge0_compile_error_is_shown_even_on_hidden_testcase():
    """Status 6 là lỗi của trình biên dịch, không phụ thuộc input nên không lộ testcase."""
    gcc_error = "main.c:1:1: error: expected ';' before '}' token"
    testcases = [_tc(1, sample=False)]
    judged = [_judged(_result(6, compile_output=gcc_error))]

    assert judge_service._compile_output_of(judged, testcases) == gcc_error


def test_compile_error_placeholder_without_result_on_hidden_testcase():
    """Testcase được điền `compile_error` mà không chạy (result None) không làm lỗi hàm."""
    testcases = [_tc(1, sample=False), _tc(2, sample=False)]
    judged = [
        _judged(_result(11, stderr=LEAK_STDERR)),
        (None, "compile_error", None),
    ]

    output = judge_service._compile_output_of(judged, testcases)

    assert output is not None
    assert HIDDEN_INPUT not in output
