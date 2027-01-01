"""tools/roadmap_judge_check.py với Judge0 giả: đi qua đường chấm thật, chỉ thay client."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import httpx
import pytest

from app.core import config
from app.modules.submissions.judge0 import service as judge_service
from app.modules.submissions.judge0.judge0_client import Judge0Client, Judge0Error, Judge0Result
from tools import roadmap_judge_check as tool

MARKER = re.compile(r"@@CHAM_CODE_RESULT_V2_[0-9a-f]+@@")
ENV = {"JUDGE0_URL": "http://localhost:2358", "JUDGE0_AUTH_TOKEN": "test-token"}
PROCESSING, ACCEPTED, TLE, COMPILE_ERROR, NZEC, INTERNAL_ERROR = 2, 3, 5, 6, 11, 13


def _problem(number: int, title: str) -> dict:
    return {
        "title": title, "report": f"RM01-{number:02d}", "level": "easy", "tags": ["math"],
        "signature": {"function_name": "twice", "params": [{"name": "value", "type": "int"}], "return_type": "int"},
        "description": f"Nhân đôi, bài {title}", "constraints": "0 ≤ value", "time_limit_seconds": 1,
        "start_datetime": "2026-01-01T00:00:00+07:00", "end_datetime": "2099-12-31T23:59:59+07:00",
        "testcases": [
            {"input": [i * 10 + number], "expected_output": 2 * (i * 10 + number), "is_sample": i < 3}
            for i in range(12)
        ],
    }


@pytest.fixture
def content(tmp_path: Path) -> Path:
    """Chặng 01 đủ lời giải cho 2 bài, chặng 02 mới có bài đọc."""
    stage = tmp_path / "01-warm-up"
    (stage / "reference").mkdir(parents=True)
    titles = ["Bài A", "Bài B"]
    problems = [_problem(number, title) for number, title in enumerate(titles, start=1)]
    (stage / "problems.json").write_text(json.dumps({"problems": problems}), encoding="utf-8")
    (stage / "solutions.json").write_text(json.dumps({t: f"# python {t}" for t in titles}), encoding="utf-8")
    for number in (1, 2):
        for suffix in tool.EXTENSIONS.values():
            (stage / "reference" / f"{number:02d}{suffix}").write_text(f"// ref {number}{suffix}", encoding="utf-8")
    reading = tmp_path / "02-arrays"
    reading.mkdir()
    (reading / "reading.vi.md").write_text("bài đọc", encoding="utf-8")
    return tmp_path


class FakeJudge:
    """Trả lời đúng mọi testcase theo định dạng driver; test đổi thuộc tính để tạo lỗi."""

    def __init__(self):
        self.status = ACCEPTED
        self.wrong_value: int | None = None
        self.seconds = 0.01
        self.error: Exception | None = None
        self.language_ids = [item.judge0_id for item in config.LANGUAGES.values()]
        self.batches: list[dict] = []
        self.results: dict[str, Judge0Result] = {}

    def __call__(self):
        return self

    @property
    def _http(self):
        languages = [{"id": value} for value in self.language_ids]
        return httpx.Client(
            base_url="http://localhost", transport=httpx.MockTransport(lambda _: httpx.Response(200, json=languages)),
        )

    def create_batch(self, source, language, stdins, time_limit_seconds, limits=None):
        if self.error:
            raise self.error
        self.batches.append({"source": source, "language": language, "stdins": stdins, "limits": limits})
        marker = "\n" + MARKER.search(source).group()
        tokens = []
        for stdin in stdins:
            token = f"t{len(self.results)}"
            tokens.append(token)
            stdout = "".join(
                f"{marker}{index}:{self.seconds:.6f}:{0 if value == self.wrong_value else value * 2}"
                for index, [value] in enumerate(json.loads(stdin))
            )
            self.results[token] = Judge0Result(
                token=token, status_id=self.status, stdout=stdout if self.status == ACCEPTED else None,
                stderr=None, compile_output="solution.c:1: error: x\n  boom" if self.status == COMPILE_ERROR else None,
                message=None, time=self.seconds, memory=2048,
            )
        return tokens

    def wait_for_results(self, tokens, timeout, heartbeat=None):
        return [self.results[token] for token in tokens]

    def close(self):
        pass


@pytest.fixture
def judge(monkeypatch) -> FakeJudge:
    fake = FakeJudge()
    monkeypatch.setattr(judge_service, "Judge0Client", fake)
    monkeypatch.setattr(config, "JUDGE_BATCH_TESTCASES", True)
    return fake


def _run(content: Path, *argv: str, env=ENV) -> tuple[int, str]:
    lines: list[str] = []
    code = tool.run(tool.parse_args(["--content-dir", str(content), *argv]), env, lines.append)
    return code, "\n".join(lines)


# ===== Chọn máy chấm =====
@pytest.mark.parametrize("missing", ["JUDGE0_URL", "JUDGE0_AUTH_TOKEN"])
@pytest.mark.parametrize("value", [None, "", "  "])
def test_missing_environment_is_reported_by_name(missing, value):
    env = {**ENV, missing: value} if value is not None else {k: v for k, v in ENV.items() if k != missing}
    with pytest.raises(tool.CheckError, match=missing):
        tool.require_judge_url(env)


@pytest.mark.parametrize("url", ["http://localhost:2358", "http://127.0.0.1:2359/", "http://LOCALHOST"])
def test_local_hosts_are_allowed(url):
    assert tool.require_judge_url({**ENV, "JUDGE0_URL": url}) == url


@pytest.mark.parametrize("url", [
    "https://judge.example.com", "http://localhost@judge.example.com", "http://localhost.example.com",
    "http://127.0.0.1.example.com:2358", "http://192.168.1.5:2358",
])
def test_remote_host_needs_explicit_flag(url):
    env = {**ENV, "JUDGE0_URL": url}
    with pytest.raises(tool.CheckError, match="--allow-remote"):
        tool.require_judge_url(env)
    assert tool.require_judge_url(env, allow_remote=True) == url


@pytest.mark.parametrize("url", ["localhost:2358", "ftp://localhost", "http://", "http://localhost:abc"])
def test_malformed_url_is_rejected_even_with_flag(url):
    with pytest.raises(tool.CheckError):
        tool.require_judge_url({**ENV, "JUDGE0_URL": url}, allow_remote=True)


def test_isolation_blocks_dotenv_and_points_db_nowhere(monkeypatch, tmp_path):
    import dotenv

    name = "ROADMAP_CHECK_FROM_DOTENV"
    monkeypatch.setenv(name, "")  # để monkeypatch dọn biến này kể cả khi test fail
    monkeypatch.delenv(name)
    env_file = tmp_path / ".env"
    env_file.write_text(f"{name}=leaked\n", encoding="utf-8")
    monkeypatch.setattr(dotenv, "load_dotenv", dotenv.load_dotenv)
    for db_name in ("DB_SERVER", "DB_PORT", "DB_USER", "DB_PASSWORD", "DB_NAME"):
        monkeypatch.setenv(db_name, "real")
    tool._isolate_environment()
    dotenv.load_dotenv(env_file)
    assert name not in os.environ
    assert (os.environ["DB_SERVER"], os.environ["DB_PORT"]) == ("127.0.0.1", "1")


def test_command_line_without_environment_exits_2():
    env = {k: v for k, v in os.environ.items() if not k.startswith(("JUDGE0_", "DB_"))}
    done = subprocess.run(
        [sys.executable, "-m", "tools.roadmap_judge_check"], cwd=tool._BACKEND_DIR, env=env,
        capture_output=True, text=True, encoding="utf-8", timeout=120,
    )
    assert done.returncode == 2, done.stderr
    assert "JUDGE0_URL, JUDGE0_AUTH_TOKEN" in done.stderr


# ===== Ghép file =====
def test_sources_follow_problem_order(content):
    targets = tool.load_targets(tool.select_stages(content, None), list(tool.ALL_LANGUAGES))
    codes = {(t.number, t.language): t.code for t in targets}
    assert len(targets) == 10
    assert codes[1, "python"] == "# python Bài A"
    assert codes[2, "python"] == "# python Bài B"
    assert codes[2, "javascript"] == "// ref 2.js"
    assert codes[1, "cpp"] == "// ref 1.cpp"
    assert targets[0].testcases[1].input == "[11]"
    assert targets[0].testcases[1].expected_output == "22"


@pytest.mark.parametrize("name", ["1", "01", "01-warm-up"])
def test_stage_can_be_number_or_folder(content, name):
    assert [path.name for path in tool.select_stages(content, [name, "1"])] == ["01-warm-up"]


@pytest.mark.parametrize(("name", "message"), [("9", "Không có chặng"), ("2", "chưa có problems.json")])
def test_unknown_or_unwritten_stage_is_an_error(content, name, message):
    with pytest.raises(tool.CheckError, match=message):
        tool.select_stages(content, [name])


def test_content_dir_problems(content, tmp_path):
    with pytest.raises(tool.CheckError, match="Không tìm thấy"):
        tool.select_stages(tmp_path / "khong-co", None)
    with pytest.raises(tool.CheckError, match=r"Không có problems\.json"):
        tool.select_stages(content / "02-arrays", None)


@pytest.mark.parametrize("problem", ["2", "02", "RM01-02"])
def test_problem_can_be_number_or_report(content, problem):
    [target] = tool.load_targets(tool.select_stages(content, None), ["c"], problem)
    assert target.label == "01-warm-up/02"


def test_unknown_problem_is_an_error(content):
    with pytest.raises(tool.CheckError, match="Không có bài"):
        tool.load_targets(tool.select_stages(content, None), ["c"], "9")


@pytest.mark.parametrize("name", ["problems.json", "solutions.json"])
def test_broken_content_file_is_an_error(content, name):
    (content / "01-warm-up" / name).write_text("{", encoding="utf-8")
    with pytest.raises(tool.CheckError, match=re.escape(name)):
        tool.load_targets(tool.select_stages(content, None), ["python"])


# ===== Chấm và mã thoát =====
def test_all_accepted_returns_0(content, judge):
    code, output = _run(content)
    assert code == 0
    assert "10/10 ca như mong đợi, 0 cảnh báo" in output
    assert {batch["language"] for batch in judge.batches} == set(tool.ALL_LANGUAGES)


def test_uses_real_run_splitting_and_limits(content, judge, monkeypatch):
    monkeypatch.setattr(config, "JUDGE_CASES_PER_RUN", 5)
    _run(content, "--problem", "1", "--language", "cpp")
    [batch] = judge.batches
    assert [len(json.loads(stdin)) for stdin in batch["stdins"]] == [5, 5, 2]
    assert [cpu for cpu, _ in batch["limits"]] == [5, 5, 2]


def test_big_testcases_are_split_by_bytes(content, judge, monkeypatch):
    monkeypatch.setattr(config, "JUDGE_RUN_MAX_BYTES", 1)
    _run(content, "--problem", "1", "--language", "c")
    assert len(judge.batches[0]["stdins"]) == 12


def test_one_wrong_testcase_returns_1_and_is_located(content, judge):
    judge.wrong_value = 11
    code, output = _run(content, "--language", "java")
    assert code == 1
    assert "wrong_answer" in output
    assert " 11/12 " in output
    assert "test 2: wrong_answer | cần 22, nhận 0" in output
    assert "1/2 ca như mong đợi" in output


def test_compile_error_message_is_shortened(content, judge, monkeypatch):
    monkeypatch.setattr(tool, "MESSAGE_LENGTH", 25)
    judge.status = COMPILE_ERROR
    code, output = _run(content, "--problem", "1", "--language", "c")
    assert code == 1
    assert "compile_error" in output
    assert "solution.c:1: error: x | ..." in output


def test_runtime_error_returns_1(content, judge):
    judge.status = NZEC
    code, output = _run(content, "--problem", "1", "--language", "c")
    assert code == 1
    assert "runtime_error" in output


def test_missing_reference_is_a_failure(content, judge):
    (content / "01-warm-up" / "reference" / "02.c").unlink()
    code, output = _run(content, "--language", "c")
    assert code == 1
    assert "missing_source" in output
    assert "1/2 ca như mong đợi" in output


def test_judge_failure_in_one_case_does_not_stop_the_table(content, judge):
    judge.error = Judge0Error("Máy chấm bận")
    code, output = _run(content, "--language", "c")
    assert code == 1
    assert output.count("internal_error") == 2
    assert "Máy chấm bận" in output


def test_unexpected_exception_is_a_failure_of_that_case(content, judge):
    judge.error = RuntimeError("hỏng bất ngờ")
    code, output = _run(content, "--language", "c")
    assert code == 1
    assert output.count("RuntimeError: hỏng bất ngờ") == 2


@pytest.mark.parametrize("status", [INTERNAL_ERROR, PROCESSING])
def test_judge_internal_error_or_unfinished_run_is_a_failure(content, judge, status):
    judge.status = status
    code, output = _run(content, "--problem", "1", "--language", "c")
    assert code == 1
    assert "FAIL" in output
    assert "internal_error" in output


def test_run_rejects_remote_host_before_any_request(content, judge, monkeypatch):
    monkeypatch.setattr(tool, "check_judge_ready", lambda languages: pytest.fail("đã gọi Judge0"))
    with pytest.raises(tool.CheckError, match="--allow-remote"):
        _run(content, env={**ENV, "JUDGE0_URL": "https://judge.example.com"})
    assert judge.batches == []


def _use_transport(monkeypatch, handler):
    monkeypatch.setattr(
        judge_service, "Judge0Client", lambda: Judge0Client(transport=httpx.MockTransport(handler)),
    )


@pytest.mark.parametrize(("status", "message"), [
    (401, "từ chối token.*401.*JUDGE0_AUTH_TOKEN"), (403, "từ chối token.*403"), (500, "HTTP 500"),
])
def test_http_error_from_judge_is_named(content, monkeypatch, status, message):
    _use_transport(monkeypatch, lambda request: httpx.Response(status))
    with pytest.raises(tool.CheckError, match=message):
        _run(content)


def test_connection_error_and_non_judge_server_are_named(content, monkeypatch):
    def refuse(request):
        raise httpx.ConnectError("từ chối")

    _use_transport(monkeypatch, refuse)
    with pytest.raises(tool.CheckError, match="Không kết nối được"):
        _run(content)
    _use_transport(monkeypatch, lambda request: httpx.Response(200, text="<html>"))
    with pytest.raises(tool.CheckError, match="danh sách ngôn ngữ"):
        _run(content)


def test_skipped_stages_are_listed_only_when_running_all(content, judge):
    line = "Bỏ qua chặng chưa có problems.json: 02-arrays"
    code, output = _run(content, "--language", "c")
    assert code == 0
    assert line in output
    assert line not in _run(content, "--stage", "1", "--language", "c")[1]


@pytest.mark.parametrize("name", ["03.c", "1.c", "01.py"])
def test_extra_reference_file_is_a_failure(content, judge, tmp_path, name):
    (content / "01-warm-up" / "reference" / name).write_text("x", encoding="utf-8")
    report = tmp_path / "ket-qua.json"
    code, output = _run(content, "--language", "c", "--json", str(report))
    assert code == 1
    assert "2/2 ca như mong đợi" in output
    assert f"01-warm-up/reference/{name}" in output
    payload = json.loads(report.read_text(encoding="utf-8"))
    assert payload["ok"] is False
    assert payload["extras"] == [f"01-warm-up/reference/{name}"]


def test_extra_title_in_solutions_is_a_failure(content, judge, slow_file):
    path = content / "01-warm-up" / "solutions.json"
    solutions = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps({**solutions, "Bài cũ": "x"}), encoding="utf-8")
    code, output = _run(content, "--language", "python")
    assert code == 1
    assert "01-warm-up/solutions.json: 'Bài cũ'" in output
    assert _run(content, "--problem", "1", "--source", str(slow_file))[0] == 0


@pytest.mark.parametrize(("seconds", "warned"), [(0.5, False), (0.51, True)])
def test_warns_above_half_of_the_time_limit(content, judge, seconds, warned):
    judge.seconds = seconds
    code, output = _run(content, "--problem", "1", "--language", "cpp")
    assert code == 0  # chỉ cảnh báo
    assert ("CẢNH BÁO" in output) is warned


def test_half_limit_uses_language_factor(content, judge):
    judge.seconds = 0.9  # Python có giới hạn 2 giây
    assert "CẢNH BÁO" not in _run(content, "--problem", "1", "--language", "python")[1]


def test_missing_language_on_judge_is_reported_before_grading(content, judge):
    judge.language_ids = [config.LANGUAGES["python"].judge0_id]
    with pytest.raises(tool.CheckError, match="java"):
        _run(content, "--language", "java")
    assert judge.batches == []


def test_exit_code_of_no_results_is_failure():
    assert tool.exit_code([]) == 1


# ===== --source / --expect =====
@pytest.fixture
def slow_file(tmp_path) -> Path:
    path = tmp_path / "slow.cpp"
    path.write_text("// cách chậm", encoding="utf-8")
    return path


def test_slow_source_is_expected_to_time_out(content, judge, slow_file):
    judge.status = TLE
    argv = ["--stage", "1", "--problem", "1", "--source", str(slow_file)]
    code, output = _run(content, *argv, "--expect", "time_limit_exceeded")
    assert code == 0
    assert ">=1.000/1s" in output
    assert "// cách chậm" in judge.batches[0]["source"]
    assert _run(content, *argv)[0] == 1


def test_slow_source_that_passes_is_a_failure(content, judge, slow_file):
    code, output = _run(content, "--problem", "1", "--source", str(slow_file), "--expect", "time_limit_exceeded")
    assert code == 1
    assert "(cần time_limit_exceeded)" in output


def test_source_needs_exactly_one_problem(content, judge, slow_file):
    with pytest.raises(tool.CheckError, match="đúng một bài"):
        _run(content, "--source", str(slow_file))


@pytest.mark.parametrize("argv", [
    ["--expect", "time_limit_exceeded"],
    ["--source", __file__, "--expect", "internal_error"],
    ["--source", "khong-co.cpp"],
    ["--source", "bai.txt"],
    ["--jobs", "0"],
    ["--language", "go"],
])
def test_invalid_arguments_exit_2(argv):
    with pytest.raises(SystemExit) as error:
        tool.parse_args(argv)
    assert error.value.code == 2


def test_source_language_mismatch_exits_2(slow_file):
    with pytest.raises(SystemExit):
        tool.parse_args(["--source", str(slow_file), "--language", "java"])


# ===== --json =====
def test_json_report_has_every_testcase_and_no_token(content, judge, tmp_path):
    judge.wrong_value = 11
    report = tmp_path / "ket-qua.json"
    assert _run(content, "--problem", "1", "--language", "c", "--json", str(report))[0] == 1
    text = report.read_text(encoding="utf-8")
    payload = json.loads(text)
    [result] = payload["results"]
    assert payload["ok"] is False
    assert (result["verdict"], result["passed"], result["total"]) == ("wrong_answer", 11, 12)
    assert result["memory_kb"] == 2048
    assert [case["status"] for case in result["cases"]].count("wrong_answer") == 1
    assert ENV["JUDGE0_AUTH_TOKEN"] not in text
