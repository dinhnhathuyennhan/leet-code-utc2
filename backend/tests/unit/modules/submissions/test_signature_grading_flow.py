"""Luồng chấm theo chữ ký qua ``judge0.service``: dựng source bằng driver của đề, gửi đi,
đọc kết quả theo dấu mốc và so với testcase đã lưu.

Judge0 được thay bằng toolchain trên máy (``LocalProgram``) nên kiểm tra được cả source
thật sinh ra từ ``problem.signature``. Ngôn ngữ thiếu toolchain được skip.
"""
from datetime import timedelta
from typing import ClassVar

import pytest

from app.core import config
from app.core.exceptions import ConflictError
from app.core.utils.datetime_utils import now_utc
from app.modules.submissions.judge0 import service as judge_service
from app.modules.submissions.judge0.judge0_client import STATUS_ACCEPTED, Judge0Result
from app.modules.submissions.judge0.schemas import CodeRequest
from tests.support.fixtures.builders import make_enrollment, make_testcase
from tests.support.local_judge import CompileError, LocalProgram, toolchain_available

pytest_plugins = ("tests.support.fixtures.submission_fixtures",)

STATUS_COMPILE_ERROR = 6
STATUS_RUNTIME_ERROR = 11

SOLUTIONS = {
    "python": (
        "class Solution:\n"
        "    def two_sum(self, nums: List[int], target: int) -> List[int]:\n"
        "        seen = {}\n"
        "        for i, x in enumerate(nums):\n"
        "            if target - x in seen:\n"
        "                return [seen[target - x], i]\n"
        "            seen[x] = i\n"
    ),
    "javascript": (
        "var two_sum = function(nums, target) {\n"
        "    const seen = new Map();\n"
        "    for (let i = 0; i < nums.length; i++) {\n"
        "        if (seen.has(target - nums[i])) return [seen.get(target - nums[i]), i];\n"
        "        seen.set(nums[i], i);\n"
        "    }\n"
        "};\n"
    ),
    "c": (
        "int* two_sum(int* nums, int numsSize, int target, int* returnSize) {\n"
        "    int* r = malloc(2 * sizeof(int)); *returnSize = 2;\n"
        "    for (int i = 0; i < numsSize; i++)\n"
        "        for (int j = i + 1; j < numsSize; j++)\n"
        "            if (nums[i] + nums[j] == target) { r[0] = i; r[1] = j; return r; }\n"
        "    return r;\n"
        "}\n"
    ),
    "cpp": (
        "class Solution {\n"
        "public:\n"
        "    vector<int> two_sum(vector<int>& nums, int target) {\n"
        "        unordered_map<int, int> seen;\n"
        "        for (int i = 0; i < (int)nums.size(); i++) {\n"
        "            if (seen.count(target - nums[i])) return {seen[target - nums[i]], i};\n"
        "            seen[nums[i]] = i;\n"
        "        }\n"
        "        return {};\n"
        "    }\n"
        "};\n"
    ),
    "java": (
        "class Solution {\n"
        "    public int[] two_sum(int[] nums, int target) {\n"
        "        Map<Integer, Integer> seen = new HashMap<>();\n"
        "        for (int i = 0; i < nums.length; i++) {\n"
        "            if (seen.containsKey(target - nums[i])) return new int[]{seen.get(target - nums[i]), i};\n"
        "            seen.put(nums[i], i);\n"
        "        }\n"
        "        return new int[0];\n"
        "    }\n"
        "}\n"
    ),
}


class LocalJudge0Client:
    """Thay ``Judge0Client``: biên dịch source một lần, chạy từng stdin bằng toolchain trên máy."""

    sources: ClassVar[list[tuple[str, str]]] = []

    def create_batch(self, source_code, language, stdins, time_limit_seconds, limits=None):
        LocalJudge0Client.sources.append((language, source_code))
        try:
            program = LocalProgram(language, source_code)
        except CompileError as error:
            self._results = [
                Judge0Result(
                    token=str(index), status_id=STATUS_COMPILE_ERROR, stdout=None, stderr=None,
                    compile_output=str(error), message=None, time=None, memory=None,
                )
                for index in range(len(stdins))
            ]
            return [str(index) for index in range(len(stdins))]
        try:
            self._results = []
            for index, stdin in enumerate(stdins):
                run = program.run(stdin)
                self._results.append(Judge0Result(
                    token=str(index),
                    status_id=STATUS_ACCEPTED if run.exit_code == 0 else STATUS_RUNTIME_ERROR,
                    stdout=run.stdout, stderr=run.stderr or None, compile_output=None,
                    message=None, time=0.01, memory=1000,
                ))
        finally:
            program.close()
        return [str(index) for index in range(len(stdins))]

    def wait_for_results(self, tokens, timeout_seconds, heartbeat=None):
        return self._results

    def close(self):
        pass


@pytest.fixture(autouse=True)
def local_judge(monkeypatch):
    LocalJudge0Client.sources = []
    monkeypatch.setattr(judge_service, "Judge0Client", LocalJudge0Client)
    return LocalJudge0Client


@pytest.fixture
def two_sum_problem(session, submission_problem, submission_course, submission_student):
    """Đề two_sum đang mở: 2 testcase mẫu, 1 ẩn; sinh viên đã ghi danh."""
    submission_problem.start_datetime = now_utc() - timedelta(days=1)
    submission_problem.end_datetime = now_utc() + timedelta(days=1)
    make_testcase(session, submission_problem, is_sample=True)  # [[2,7,11,15],9] -> [0,1]
    make_testcase(session, submission_problem, input_value="[[3,2,4],6]", expected_output="[1,2]", is_sample=True)
    make_testcase(session, submission_problem, input_value="[[3,3],6]", expected_output="[0,1]")
    submission_problem.total_number_testcase = 3
    make_enrollment(session, submission_course, submission_student)
    session.commit()
    return submission_problem


def _run(session, problem, student, language, code):
    return judge_service.run(
        session, "CS101", problem.lesson_id, problem.problem_id,
        CodeRequest(language=language, code=code), student,
    )


@pytest.mark.parametrize("language", list(SOLUTIONS))
def test_run_with_correct_solution_is_accepted_in_every_language(
    session, two_sum_problem, submission_student, language
):
    if not toolchain_available(language):
        pytest.skip(f"Máy không có toolchain cho {language}")

    response = _run(session, two_sum_problem, submission_student, language, SOLUTIONS[language])

    assert response.status == "accepted", response
    assert [case.actual_output for case in response.cases] == [[0, 1], [1, 2]]
    assert [case.expected_output for case in response.cases] == [[0, 1], [1, 2]]
    assert response.cases[0].input == [[2, 7, 11, 15], 9]


def test_wrong_answer_and_student_prints_are_reported(session, two_sum_problem, submission_student):
    code = (
        "class Solution:\n"
        "    def two_sum(self, nums, target):\n"
        "        print('debug', nums)\n"
        "        return [0, 1]\n"
    )
    response = _run(session, two_sum_problem, submission_student, "python", code)

    assert response.status == "wrong_answer"
    assert [case.status for case in response.cases] == ["accepted", "wrong_answer"]
    assert response.cases[1].actual_output == [0, 1]


def test_compile_error_is_reported_with_student_line_numbers(
    session, two_sum_problem, submission_student
):
    if not toolchain_available("cpp"):
        pytest.skip("Máy không có toolchain cho cpp")
    code = "class Solution {\npublic:\n    vector<int> two_sum(vector<int>& nums, int target) {\n        return nope;\n    }\n};\n"

    response = _run(session, two_sum_problem, submission_student, "cpp", code)

    assert response.status == "compile_error"
    assert "solution.cpp:4:" in response.compile_output


def test_source_sent_to_judge_is_built_from_the_problem_signature(
    session, two_sum_problem, submission_student, local_judge
):
    _run(session, two_sum_problem, submission_student, "python", SOLUTIONS["python"])

    [(language, source)] = local_judge.sources
    assert language == "python"
    assert "two_sum" in source and "class Solution:" in source


def test_language_disabled_on_server_is_rejected(
    session, two_sum_problem, submission_student, monkeypatch
):
    # Request tạo trước khi gỡ ngôn ngữ (CodeRequest cũng tự chặn ngôn ngữ đang tắt);
    # driver vẫn phải tự kiểm tra vì bài nộp cũ có thể được chấm lại sau khi gỡ.
    request = CodeRequest(language="java", code=SOLUTIONS["java"])
    monkeypatch.setattr(config, "LANGUAGES", {k: v for k, v in config.LANGUAGES.items() if k != "java"})

    with pytest.raises(judge_service.UnsupportedLanguageError):
        judge_service.run(
            session, "CS101", two_sum_problem.lesson_id, two_sum_problem.problem_id,
            request, submission_student,
        )


def test_run_on_legacy_problem_needs_reimport(session, two_sum_problem, submission_student, local_judge):
    two_sum_problem.signature = None
    session.add(two_sum_problem)
    session.commit()

    with pytest.raises(ConflictError, match="import lại"):
        _run(session, two_sum_problem, submission_student, "python", SOLUTIONS["python"])
    assert local_judge.sources == []


def test_submission_is_graded_with_all_testcases(session, two_sum_problem, submission_student, engine, monkeypatch):
    monkeypatch.setattr(judge_service, "engine", engine)
    submission = judge_service.submit(
        session, "CS101", two_sum_problem.lesson_id, two_sum_problem.problem_id,
        CodeRequest(language="python", code=SOLUTIONS["python"]), submission_student,
    )

    judge_service.grade_submission(submission.submission_id)

    session.expire_all()
    graded = session.get(type(submission), submission.submission_id)
    assert graded.status == "accepted"
    assert graded.passed_count == 3
    assert [result["status"] for result in graded.testcase_results] == ["accepted"] * 3
