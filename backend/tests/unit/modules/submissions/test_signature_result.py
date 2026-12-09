"""LCUTC2-73: đọc và so kết quả driver, chống output giả mạo hoặc hỏng.

- Dấu mốc kết quả ngẫu nhiên cho mỗi lần chấm; dấu mốc cố định cũ không được nhận.
- Output không hợp lệ (thiếu mốc, mốc xuất hiện nhiều lần, JSON hỏng, có rác phía sau,
  quá lớn) chấm Wrong Answer kèm ghi chú, không làm hỏng luồng chấm.
- Bài nộp lưu dấu mốc cùng ``judge_tokens`` để chấm tiếp sau khi backend khởi động lại.

Chuyển từ ``test_harness*.py`` khi bỏ ``harness.py`` (Task 7, chấm theo chữ ký hàm).
"""

import json

import pytest
from sqlmodel import Session

from app.models.entities import Submission, Testcase
from app.modules.submissions.judge0 import service as judge_service
from app.modules.submissions.judge0.judge0_client import STATUS_ACCEPTED, Judge0Result
from app.modules.submissions.judge0.signature import parse_signature, result as result_module
from app.modules.submissions.judge0.signature.drivers import build_source
from app.modules.submissions.judge0.signature.result import (
    MARKER_PREFIX,
    extract_case_outputs,
    extract_result,
    json_outputs_match,
    new_result_marker,
    split_case_stderr,
)
from tests.support.fixtures.builders import make_submission
from tests.support.local_judge import LocalProgram, toolchain_available

pytest_plugins = ("tests.support.fixtures.submission_fixtures",)

MARKER = new_result_marker()
# Dấu mốc cố định của harness cũ: ai đọc code đều biết, không được nhận làm kết quả.
LEGACY_FIXED_MARKER = "\n@@CHAM_CODE_RESULT@@"
ADD = parse_signature({
    "function_name": "add",
    "params": [{"name": "a", "type": "int"}, {"name": "b", "type": "int"}],
    "return_type": "int",
})


def _result(stdout: str | None, stderr: str | None = None) -> Judge0Result:
    return Judge0Result(
        token="t", status_id=STATUS_ACCEPTED, stdout=stdout, stderr=stderr,
        compile_output=None, message=None, time=0.01, memory=1000,
    )


def _testcase(expected: str = "3") -> Testcase:
    return Testcase(problem_id=1, input="[1,2]", expected_output=expected)


def _run(language: str, code: str, stdin: str = "[[1,2]]") -> str:
    if not toolchain_available(language):
        pytest.skip(f"Máy không có toolchain cho {language}")
    program = LocalProgram(language, build_source(ADD, language, code, MARKER))
    try:
        return program.run(stdin).stdout
    finally:
        program.close()


# ------------------------------------------------------------------ marker
def test_each_marker_is_random_and_embeddable():
    first, second = new_result_marker(), new_result_marker()

    assert first != second
    assert first.startswith("\n@@CHAM_CODE_RESULT_") and first.endswith("@@")
    assert first != LEGACY_FIXED_MARKER
    assert len(first) <= 64  # vừa cột submission.result_marker


@pytest.mark.parametrize("language", ["python", "javascript", "c", "cpp", "java"])
def test_build_source_embeds_the_given_marker(language):
    source = build_source(ADD, language, "", MARKER)

    assert MARKER.strip() in source
    assert LEGACY_FIXED_MARKER.strip() not in source


# -------------------------------------------------------------- extract_result
@pytest.mark.parametrize("stdout", [
    None,
    "",
    "3",  # không có dấu mốc
    LEGACY_FIXED_MARKER + "3",
    f"{MARKER}999{MARKER}0:0.5:3",  # dấu mốc xuất hiện hai lần
    f"{MARKER}abc",  # không phải JSON
    f"{MARKER}0:0.01:3 trailing",  # có rác in thêm phía sau
    f"{MARKER}3",  # thiếu thứ tự và thời gian
    f"{MARKER}1:0.01:3",  # sai thứ tự testcase
    f"{MARKER}0:abc:3",  # thời gian không phải số
    f"{MARKER}0:0.01:3{MARKER[:-1]}",
    f"{MARKER}",
])
def test_invalid_driver_output_is_rejected(stdout):
    assert extract_result(stdout, MARKER) is None


def test_result_larger_than_limit_is_rejected(monkeypatch):
    monkeypatch.setattr(result_module, "MAX_RESULT_BYTES", 10)

    assert extract_result(f"{MARKER}0:0.1:[1,2,3]", MARKER) == "[1,2,3]"
    assert extract_result(f"{MARKER}0:0.1:[1,2,3,4,5]", MARKER) is None


def test_output_printed_before_the_marker_is_ignored():
    assert extract_result(f"debug\n{LEGACY_FIXED_MARKER}9{MARKER}0:0.5:3\n", MARKER) == "3\n"
    assert json.loads(extract_result("x" + MARKER + "0:0:5", MARKER)) == 5


# ---------------------------------------------- nhiều testcase trong một lần chạy
def test_case_outputs_are_read_in_order():
    stdout = f"rác{MARKER}0:0.010000:[0,1]{MARKER}1:0.500000:true{MARKER}2:0:null"

    outputs = extract_case_outputs(stdout, MARKER, 3)

    assert [(o.json, o.seconds) for o in outputs] == [("[0,1]", 0.01), ("true", 0.5), ("null", 0.0)]


@pytest.mark.parametrize("stdout, count", [
    (f"{MARKER}0:0.1:1{MARKER}1:0.1:2", 2),  # chương trình dừng trước testcase cuối
    (f"{MARKER}0:0.1:1{MARKER}1:0.1:2 rác{MARKER}2:0.1:3", 1),  # output hỏng giữa chừng
    (f"{MARKER}0:0.1:1{MARKER}2:0.1:3", 1),  # thiếu testcase (lệch thứ tự)
    ("", 0),
])
def test_case_outputs_stop_at_first_missing_or_broken_case(stdout, count):
    assert len(extract_case_outputs(stdout, MARKER, 3)) == count


def test_time_limit_reported_by_driver():
    outputs = extract_case_outputs(f"{MARKER}0:0.1:1{MARKER}1:TLE", MARKER, 3)

    assert [o.timed_out for o in outputs] == [False, True]
    assert extract_result(f"{MARKER}0:TLE", MARKER) is None


def test_more_results_than_testcases_trusts_none():
    stdout = "".join(f"{MARKER}{i}:0:1" for i in range(4))

    assert extract_case_outputs(stdout, MARKER, 3) == []


def test_stderr_is_split_per_testcase():
    assert split_case_stderr(f"a\n{MARKER}{MARKER}c", MARKER) == ["a\n", None, "c"]
    assert split_case_stderr(None, MARKER) == []


# ---------------------------------------------------------- json_outputs_match
def test_json_matcher_basic():
    assert json_outputs_match("[1,2]", "[1, 2]")
    assert not json_outputs_match("[1,2]", None)


def test_json_matcher_float_tolerance():
    assert json_outputs_match("0.3", "0.30000000000000004")
    assert json_outputs_match("[0.0,1.0]", "[0.0,1.0000000001]")
    assert json_outputs_match("2.0", "2")
    assert json_outputs_match('{"a":1.0,"b":[2]}', '{"b":[2],"a":1.0}')
    assert not json_outputs_match("0.3", "0.31")
    assert not json_outputs_match("[1.0]", "[1.0,2.0]")
    assert not json_outputs_match("[1,2]", "[2,1]")
    assert not json_outputs_match('{"a":1.0}', '{"b":1.0}')


def test_json_matcher_keeps_exact_for_non_floats():
    big = 10**30
    assert json_outputs_match(str(big), str(big))
    assert not json_outputs_match(str(big), str(big + 1))
    assert not json_outputs_match("1", "2")
    assert not json_outputs_match('"1.0"', "1.0")
    assert not json_outputs_match("null", "0")
    assert not json_outputs_match("[", "[")


# ----------------------------------------------------------------- _judge_case
def test_garbage_after_marker_is_wrong_answer_not_a_crash():
    result, status, actual = judge_service._judge_case(
        _result(f"{MARKER}0:0.01:abc"), _testcase(), MARKER
    )

    assert (status, actual) == ("wrong_answer", None)
    assert result.stderr == judge_service.INVALID_RESULT_NOTE


def test_invalid_output_note_is_appended_to_existing_stderr():
    result, status, _ = judge_service._judge_case(
        _result("3", stderr="debug line\n"), _testcase(), MARKER
    )

    assert status == "wrong_answer"
    assert result.stderr == f"debug line\n{judge_service.INVALID_RESULT_NOTE}"


def test_valid_output_keeps_result_untouched():
    original = _result(f"{MARKER}0:0.01:3", stderr="debug")
    result, status, actual = judge_service._judge_case(original, _testcase(), MARKER)

    assert (status, actual) == ("accepted", 3)
    assert result is original


def test_plain_stdout_without_marker_is_never_accepted():
    """Chế độ stdin/stdout đã bỏ: in đúng đáp án mà không qua driver vẫn là Wrong Answer."""
    _, status, actual = judge_service._judge_case(_result("3\n"), _testcase(), MARKER)

    assert (status, actual) == ("wrong_answer", None)


# ------------------------------------------------ tấn công thật trên driver
def test_python_student_cannot_fake_result_with_fixed_marker():
    """Sinh viên in dấu mốc cố định cũ rồi thoát sớm: không được tính là kết quả."""
    code = (
        "import os\n"
        "def add(a, b):\n"
        f"    os.write(1, {LEGACY_FIXED_MARKER!r}.encode() + b'3')\n"
        "    os._exit(0)\n"
    )
    stdout = _run("python", code)

    assert LEGACY_FIXED_MARKER in stdout
    assert extract_result(stdout, MARKER) is None


def test_python_student_atexit_output_cannot_follow_the_result():
    """Driver thoát bằng ``os._exit`` nên hook ``atexit`` của sinh viên không chạy: không in
    thêm được gì sau kết quả. (Nếu in được thì phần sau dấu mốc không còn là JSON hợp lệ
    và bị chấm Wrong Answer, xem ``test_invalid_driver_output_is_rejected``.)
    """
    code = (
        "import atexit, os\n"
        "atexit.register(lambda: os.write(1, b' extra'))\n"
        "def add(a, b):\n"
        "    return a + b\n"
    )
    stdout = _run("python", code)

    assert "extra" not in stdout
    assert extract_result(stdout, MARKER) == "3"


def test_python_correct_solution_is_accepted_with_random_marker():
    stdout = _run("python", "def add(a, b):\n    return a + b\n")

    assert json_outputs_match("3", extract_result(stdout, MARKER))


def test_js_student_cannot_fake_result_with_fixed_marker():
    code = (
        "var add = function(a, b) {\n"
        f"  process.stdout.write({json.dumps(LEGACY_FIXED_MARKER)} + '3');\n"
        "  process.exit(0);\n"
        "};\n"
    )
    stdout = _run("javascript", code)

    assert extract_result(stdout, MARKER) is None


# ------------------------------------------------- lưu dấu mốc khi chấm bài nộp
@pytest.fixture
def grading(monkeypatch, engine):
    monkeypatch.setattr(judge_service, "engine", engine)
    monkeypatch.setattr(judge_service.grading_queue, "enqueue", lambda *a, **k: None)
    monkeypatch.setattr(judge_service, "_testcase_results", lambda *a, **k: [])
    monkeypatch.setattr(judge_service, "_compile_output_of", lambda *a, **k: None)
    seen: list[tuple[list[str] | None, str]] = []

    def grade(problem, data, testcases, tokens, save_tokens, heartbeat=None, marker=None):
        seen.append((tokens, marker))
        if not tokens:
            save_tokens(["token-1"])
        return [(None, "accepted", None)]

    monkeypatch.setattr(judge_service, "_grade_in_chunks", grade)
    return seen


def _pending(session: Session, problem, student, *, tokens=None, marker=None) -> Submission:
    submission = make_submission(session, problem, student, status="pending")
    submission.grading_claimed_at = None
    submission.judge_tokens = tokens
    submission.result_marker = marker
    session.add(submission)
    session.commit()
    return submission


def _row(session: Session, submission_id: int) -> Submission:
    session.expire_all()
    return session.get(Submission, submission_id)


def test_new_grading_saves_random_marker_with_tokens(
    session, grading, submission_problem, submission_student
):
    submission = _pending(session, submission_problem, submission_student)

    judge_service.grade_submission(submission.submission_id)

    row = _row(session, submission.submission_id)
    assert row.judge_tokens == ["token-1"]
    assert row.result_marker == grading[0][1]
    assert row.result_marker.startswith("\n@@CHAM_CODE_RESULT_")


def test_resumed_grading_reuses_saved_tokens_and_marker(
    session, grading, submission_problem, submission_student
):
    submission = _pending(
        session, submission_problem, submission_student, tokens=["old"], marker=MARKER
    )

    judge_service.grade_submission(submission.submission_id)

    assert grading == [(["old"], MARKER)]
    assert _row(session, submission.submission_id).result_marker == MARKER


def test_tokens_without_marker_are_regraded_from_scratch(
    session, grading, submission_problem, submission_student
):
    """Token tạo trước khi có cột result_marker dùng dấu mốc cố định cũ mà driver không
    còn nhận, nên bỏ token và chấm lại từ đầu với dấu mốc mới."""
    submission = _pending(session, submission_problem, submission_student, tokens=["old"])

    judge_service.grade_submission(submission.submission_id)

    [(tokens, marker)] = grading
    assert tokens is None
    assert marker.startswith("\n@@CHAM_CODE_RESULT_")
    row = _row(session, submission.submission_id)
    assert (row.judge_tokens, row.result_marker) == (["token-1"], marker)


def test_tokens_from_previous_driver_format_are_regraded_from_scratch(
    session, grading, submission_problem, submission_student
):
    """Token của driver đời trước (dấu mốc không có tiền tố hiện tại, output khác định dạng)
    không đọc được bằng driver mới: bỏ token, chấm lại từ đầu."""
    old_marker = "\n@@CHAM_CODE_RESULT_" + "ab" * 16 + "@@"
    submission = _pending(
        session, submission_problem, submission_student, tokens=["old"], marker=old_marker
    )

    judge_service.grade_submission(submission.submission_id)

    [(tokens, marker)] = grading
    assert tokens is None and marker.startswith(MARKER_PREFIX)


def test_regrade_without_tokens_gets_a_fresh_marker(
    session, grading, submission_problem, submission_student
):
    """Chấm lại từ đầu (token đã bị xoá) thì dấu mốc cũ còn sót trong cột bị thay mới."""
    submission = _pending(session, submission_problem, submission_student, marker=MARKER)

    judge_service.grade_submission(submission.submission_id)

    row = _row(session, submission.submission_id)
    assert grading[0][1] != MARKER
    assert row.result_marker == grading[0][1]
