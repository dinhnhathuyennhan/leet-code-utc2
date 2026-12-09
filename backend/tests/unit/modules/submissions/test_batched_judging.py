"""Chạy nhiều testcase trong một lần chạy Judge0 (``JUDGE_BATCH_TESTCASES``).

Kết luận phải giống chạy riêng từng testcase: testcase nào lần chạy chung không kết luận
được (chương trình dừng giữa chừng, output hỏng, dùng quá giới hạn CPU riêng) thì được
chạy lại riêng.
"""
import time
from types import SimpleNamespace

import pytest

from app.core import config
from app.modules.submissions.judge0 import service as judge_service
from app.modules.submissions.judge0.judge0_client import STATUS_ACCEPTED, Judge0Result
from app.modules.submissions.judge0.schemas import CodeRequest
from app.modules.submissions.judge0.signature.result import new_result_marker

STATUS_COMPILE_ERROR = 6
STATUS_RUNTIME_ERROR = 11  # NZEC
MARKER = new_result_marker()
CODE = CodeRequest(language="python", code="def f(a): return a")


def _testcase(i: int, expected: str | None = None, size: int = 0) -> SimpleNamespace:
    return SimpleNamespace(
        testcase_id=i, input=f"[{i}]" + " " * size, expected_output=expected or str(i), is_sample=False,
    )


def _case(index: int, value, seconds: float = 0.01) -> str:
    return f"{MARKER}{index}:{seconds:.6f}:{value}"


def _result(stdout: str | None, status: int = STATUS_ACCEPTED, stderr: str | None = None) -> Judge0Result:
    return Judge0Result(
        token="t", status_id=status, stdout=stdout, stderr=stderr,
        compile_output="lỗi biên dịch" if status == STATUS_COMPILE_ERROR else None,
        message=None, time=0.5, memory=4096,
    )


class FakeClient:
    """Judge0 giả: mỗi vòng chạy chung trả danh sách kết quả dựng sẵn tiếp theo, ghi lại
    stdin và giới hạn."""

    def __init__(self, rounds):
        self.rounds = list(rounds)
        self.stdins: list[str] = []
        self.limits = None

    def __call__(self):
        return self

    def create_batch(self, source, language, stdins, time_limit_seconds, limits=None):
        self.stdins += stdins
        self.limits = limits
        return [f"t{i}" for i in range(len(stdins))]

    def wait_for_results(self, tokens, timeout, heartbeat=None):
        results = self.rounds.pop(0)
        assert len(results) == len(tokens)
        return results

    def close(self):
        pass


@pytest.fixture
def problem():
    return SimpleNamespace(time_limit_seconds=1, signature={
        "function_name": "f", "params": [{"name": "a", "type": "int"}], "return_type": "int",
    })


@pytest.fixture(autouse=True)
def _source(monkeypatch):
    monkeypatch.setattr(judge_service, "_build_source", lambda *a, **k: "source")
    monkeypatch.setattr(config, "JUDGE_CASES_PER_RUN", 20)
    monkeypatch.setattr(config, "JUDGE_RUN_MAX_BYTES", 256 * 1024)


def _judge(monkeypatch, problem, testcases, *rounds, rerun_status="runtime_error"):
    client = FakeClient(rounds)
    monkeypatch.setattr(judge_service, "Judge0Client", client)
    reruns: list[list[int]] = []

    def rerun(cases):
        reruns.append([tc.testcase_id for tc in cases])
        return [(None, rerun_status, None) for _ in cases]

    judged = judge_service._run_batched(problem, CODE, testcases, 30, rerun, marker=MARKER)
    return judged, client, reruns


def test_all_testcases_are_judged_from_one_run(monkeypatch, problem):
    testcases = [_testcase(1), _testcase(2), _testcase(3, expected="99")]
    stdout = _case(0, 1) + _case(1, 2, seconds=0.25) + _case(2, 3)

    judged, client, reruns = _judge(
        monkeypatch, problem, testcases, [_result(stdout, stderr=f"in 1{MARKER}{MARKER}in 3")]
    )

    assert client.stdins == ["[[1],[2],[3]]"]
    assert [status for _, status, _ in judged] == ["accepted", "accepted", "wrong_answer"]
    assert [actual for _, _, actual in judged] == [1, 2, 3]
    assert [result.time for result, _, _ in judged] == [0.01, 0.25, 0.01]
    assert [result.stderr for result, _, _ in judged] == ["in 1", None, "in 3"]
    assert reruns == []


def test_crashing_testcase_is_rerun_alone_and_later_ones_run_together_again(monkeypatch, problem):
    testcases = [_testcase(i) for i in range(1, 6)]

    judged, client, reruns = _judge(
        monkeypatch, problem, testcases,
        [_result(_case(0, 1) + _case(1, 2), status=STATUS_RUNTIME_ERROR, stderr="Traceback")],
        [_result(_case(0, 4) + _case(1, 5))],
    )

    assert reruns == [[3]]
    assert client.stdins == ["[[1],[2],[3],[4],[5]]", "[[4],[5]]"]
    assert [status for _, status, _ in judged] == [
        "accepted", "accepted", "runtime_error", "accepted", "accepted",
    ]


def test_time_limit_in_rerun_skips_testcases_not_run_yet(monkeypatch, problem):
    """Như cách cũ: testcase chạy riêng bị TLE thì không chạy tiếp các testcase còn lại."""
    testcases = [_testcase(i) for i in range(1, 5)]

    judged, client, reruns = _judge(
        monkeypatch, problem, testcases,
        [_result(_case(0, 1), status=STATUS_RUNTIME_ERROR)],
        rerun_status="time_limit_exceeded",
    )

    assert reruns == [[2]]
    assert len(client.stdins) == 1
    assert [status for _, status, _ in judged] == [
        "accepted", "time_limit_exceeded", "skipped", "skipped",
    ]


def test_after_the_last_round_remaining_testcases_run_one_by_one(monkeypatch, problem):
    testcases = [_testcase(i) for i in range(1, 6)]
    crash = _result(None, status=STATUS_RUNTIME_ERROR)

    judged, client, reruns = _judge(monkeypatch, problem, testcases, [crash], [crash], [crash])

    assert len(client.stdins) == judge_service.BATCH_ROUNDS == 3
    assert reruns == [[1], [2], [3], [4, 5]]
    assert [status for _, status, _ in judged] == ["runtime_error"] * 5


def test_testcase_over_its_own_cpu_limit_is_rerun(monkeypatch, problem):
    """Python có hệ số thời gian 2: đề 1 giây cho mỗi testcase 2 giây CPU."""
    testcases = [_testcase(1), _testcase(2), _testcase(3)]
    stdout = _case(0, 1) + _case(1, 2, seconds=2.5) + _case(2, 3)

    judged, _, reruns = _judge(monkeypatch, problem, testcases, [_result(stdout)])

    assert reruns == [[2]]
    assert [status for _, status, _ in judged] == ["accepted", "runtime_error", "accepted"]


def test_broken_output_is_rerun_from_that_testcase(monkeypatch, problem):
    testcases = [_testcase(1), _testcase(2), _testcase(3)]
    stdout = _case(0, 1) + _case(1, "2 rác") + _case(2, 3)

    judged, client, reruns = _judge(
        monkeypatch, problem, testcases, [_result(stdout)], [_result(_case(0, 3))],
    )

    assert reruns == [[2]]
    assert client.stdins[-1] == "[[3]]"
    assert judged[2][1] == "accepted"


def test_failure_after_printing_every_result_reruns_all(monkeypatch, problem):
    """Lỗi lúc thoát (sau khi in đủ kết quả): chạy riêng cũng sẽ lỗi, nên không tin kết quả
    nào của lần chạy đó."""
    testcases = [_testcase(1), _testcase(2)]
    failed = _result(_case(0, 1) + _case(1, 2), status=STATUS_RUNTIME_ERROR)

    _, _, reruns = _judge(monkeypatch, problem, testcases, [failed], [_result(None, status=STATUS_RUNTIME_ERROR)])

    assert reruns == [[1], [2]]


def test_compile_error_applies_to_every_testcase_without_rerun(monkeypatch, problem):
    monkeypatch.setattr(config, "JUDGE_CASES_PER_RUN", 2)
    testcases = [_testcase(i) for i in range(1, 6)]
    failed = _result(None, status=STATUS_COMPILE_ERROR)

    judged, _, reruns = _judge(monkeypatch, problem, testcases, [failed, failed, failed])

    assert [status for _, status, _ in judged] == ["compile_error"] * 5
    assert judged[0][0].compile_output == "lỗi biên dịch"
    assert reruns == []


def test_unfinished_run_is_internal_error(monkeypatch, problem):
    unfinished = Judge0Result(
        token="t", status_id=2, stdout=None, stderr=None, compile_output=None,
        message=None, time=None, memory=None,
    )

    judged, _, reruns = _judge(monkeypatch, problem, [_testcase(1), _testcase(2)], [unfinished])

    assert [status for _, status, _ in judged] == ["internal_error", "internal_error"]
    assert reruns == []


def test_runs_are_split_by_count_and_size(monkeypatch, problem):
    monkeypatch.setattr(config, "JUDGE_CASES_PER_RUN", 3)
    monkeypatch.setattr(config, "JUDGE_RUN_MAX_BYTES", 100)
    testcases = [_testcase(i) for i in range(1, 8)] + [_testcase(8, size=200), _testcase(9)]

    runs = judge_service._plan_runs(testcases)

    assert [[tc.testcase_id for tc in run] for run in runs] == [[1, 2, 3], [4, 5, 6], [7], [8], [9]]


def test_each_run_gets_limits_for_all_its_testcases(monkeypatch, problem):
    monkeypatch.setattr(config, "JUDGE_CASES_PER_RUN", 2)
    monkeypatch.setattr(config, "JUDGE0_MAX_CPU_TIME_SECONDS", 15)
    testcases = [_testcase(i) for i in range(1, 4)]
    results = [_result(_case(0, 1) + _case(1, 2)), _result(_case(0, 3))]

    judged, client, _ = _judge(monkeypatch, problem, testcases, results)

    assert client.stdins == ["[[1],[2]]", "[[3]]"]
    # Python: 2 giây CPU mỗi testcase; wall = CPU * 2 + 1
    assert client.limits == [(4, 9), (2, 5)]
    assert [status for _, status, _ in judged] == ["accepted"] * 3


def test_run_limits_are_capped(problem, monkeypatch):
    monkeypatch.setattr(config, "JUDGE0_MAX_CPU_TIME_SECONDS", 15)
    monkeypatch.setattr(config, "JUDGE0_MAX_WALL_TIME_SECONDS", 20)

    assert judge_service._run_limits(problem, "python", 50) == (15, 20)


def test_batching_can_be_turned_off(monkeypatch, problem):
    monkeypatch.setattr(config, "JUDGE_BATCH_TESTCASES", False)
    calls = []

    def run_judge(problem, data, testcases, timeout, *args, **kwargs):
        calls.append(len(testcases))
        return [(None, "accepted", None) for _ in testcases]

    monkeypatch.setattr(judge_service, "_run_judge", run_judge)

    judge_service._judge_testcases(problem, CODE, [_testcase(1), _testcase(2)], 10)

    assert calls == [2]


def test_time_limit_reported_by_driver_needs_no_rerun(monkeypatch, problem):
    """Driver dừng testcase vượt giới hạn riêng (cao hơn giới hạn thật) và báo quá giờ: kết
    luận TLE luôn, các testcase chưa chạy là skipped như cách cũ."""
    testcases = [_testcase(i) for i in range(1, 5)]
    stdout = _case(0, 1) + f"{MARKER}1:TLE"

    judged, client, reruns = _judge(
        monkeypatch, problem, testcases, [_result(stdout, status=STATUS_RUNTIME_ERROR)],
    )

    assert reruns == []
    assert len(client.stdins) == 1
    assert [status for _, status, _ in judged] == [
        "accepted", "time_limit_exceeded", "skipped", "skipped",
    ]


def test_time_limit_as_last_testcase_keeps_earlier_results(monkeypatch, problem):
    testcases = [_testcase(1), _testcase(2)]
    stdout = _case(0, 1) + f"{MARKER}1:TLE"

    judged, _, reruns = _judge(
        monkeypatch, problem, testcases, [_result(stdout, status=STATUS_RUNTIME_ERROR)],
    )

    assert reruns == []
    assert [status for _, status, _ in judged] == ["accepted", "time_limit_exceeded"]


def test_python_syntax_error_raised_while_running_keeps_earlier_results(monkeypatch, problem):
    """SyntaxError do code raise lúc chạy (Judge0 báo runtime error): không coi cả lần chạy là
    lỗi biên dịch. Test trước đó giữ kết quả, test làm dừng chạy lại riêng, test sau như cách
    chạy riêng (lỗi biên dịch thì phần còn lại là compile_error)."""
    testcases = [_testcase(1), _testcase(2), _testcase(3)]
    stderr = f"in 1{MARKER}Traceback ...\nSyntaxError: bad literal"
    crashed = _result(_case(0, 1), status=STATUS_RUNTIME_ERROR, stderr=stderr)
    assert crashed.system_status == "compile_error"

    judged, client, reruns = _judge(
        monkeypatch, problem, testcases, [crashed], rerun_status="compile_error",
    )

    assert len(client.stdins) == 1
    assert reruns == [[2]]
    assert [status for _, status, _ in judged] == ["accepted", "compile_error", "compile_error"]


def test_hidden_stderr_of_batched_run_is_not_exposed_as_compile_output(monkeypatch, problem):
    """compile_output chỉ lấy từ lần chạy riêng của testcase làm dừng, không phải stderr của
    cả lần chạy chung (chứa print của testcase ẩn)."""
    sample = SimpleNamespace(testcase_id=1, input="[1]", expected_output="1", is_sample=True)
    hidden = SimpleNamespace(testcase_id=2, input="[42]", expected_output="42", is_sample=False)
    batch_stderr = f"sample 1{MARKER}secret 42\nSyntaxError: x"
    crashed = _result(_case(0, 1), status=STATUS_RUNTIME_ERROR, stderr=batch_stderr)
    monkeypatch.setattr(judge_service, "Judge0Client", FakeClient([[crashed]]))
    alone = _result(None, status=STATUS_RUNTIME_ERROR, stderr="secret 42\nSyntaxError: x")

    judged = judge_service._run_batched(
        problem, CODE, [sample, hidden], 30,
        lambda cases: [(alone, "compile_error", None) for _ in cases], marker=MARKER,
    )

    output = judge_service._compile_output_of(judged, [sample, hidden])
    assert output == judge_service.HIDDEN_COMPILE_ERROR_NOTE


def test_expired_deadline_sends_nothing_more_to_judge0(monkeypatch, problem):
    client = FakeClient([])
    monkeypatch.setattr(judge_service, "Judge0Client", client)
    reruns = []

    judged = judge_service._run_batched(
        problem, CODE, [_testcase(1), _testcase(2)], 30,
        lambda cases: reruns.append(cases) or [], marker=MARKER,
        deadline=time.monotonic() - 1,
    )

    assert [status for _, status, _ in judged] == ["internal_error", "internal_error"]
    assert client.stdins == []
    assert reruns == []


def test_run_shares_one_deadline_across_rounds_and_reruns(monkeypatch, problem):
    """Run: mọi lần chờ Judge0 (vòng chạy chung + chạy lại riêng) dùng chung ``timeout``."""
    clock = {"now": 100.0}
    monkeypatch.setattr(judge_service.time, "monotonic", lambda: clock["now"])
    waits: list[float] = []

    class SlowClient(FakeClient):
        def wait_for_results(self, tokens, timeout, heartbeat=None):
            waits.append(timeout)
            clock["now"] += 6
            return super().wait_for_results(tokens, timeout, heartbeat)

    testcases = [_testcase(1), _testcase(2)]
    crashed = _result(None, status=STATUS_RUNTIME_ERROR, stderr="boom")
    monkeypatch.setattr(judge_service, "Judge0Client", SlowClient([[crashed]]))

    def run_judge(problem, data, cases, timeout, *args, **kwargs):
        waits.append(timeout)
        clock["now"] += 6
        return [(None, "runtime_error", None) for _ in cases]

    monkeypatch.setattr(judge_service, "_run_judge", run_judge)

    judged = judge_service._judge_testcases(problem, CODE, testcases, 10)

    assert waits == [10, 4]  # lần chạy lại riêng chỉ còn 10 - 6 giây
    # Hết hạn sau lần chạy lại: không gửi vòng sau, test còn lại là lỗi hệ thống
    assert [status for _, status, _ in judged] == ["runtime_error", "internal_error"]
