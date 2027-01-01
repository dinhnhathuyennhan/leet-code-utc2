"""Chấm lời giải tham khảo của lộ trình luyện tập (content/roadmap) bằng Judge0 thật.

Chạy từ backend/, với JUDGE0_URL và JUDGE0_AUTH_TOKEN đặt sẵn trong môi trường:

    python -m tools.roadmap_judge_check                               # mọi chặng, mọi ngôn ngữ
    python -m tools.roadmap_judge_check --stage 2 --language cpp      # một phần
    python -m tools.roadmap_judge_check --stage 2 --problem 4 --source slow.cpp --expect time_limit_exceeded

Python lấy từ ``solutions.json``, ngôn ngữ khác từ ``reference/NN.{js,c,cpp,java}`` (NN theo thứ
tự trong ``problems.json``). Bài đi qua đúng hàm chấm bài nộp của backend (``_grade_in_chunks``):
ghép driver, chia lượt chạy, giới hạn CPU/wall/bộ nhớ, chạy lại riêng và so kết quả đều là code
thật. Không đọc ``.env`` (file đó có thể trỏ tới máy chấm khác) và không dùng DB.

Mã thoát: 0 = mọi ca như mong đợi, 1 = có ca khác mong đợi hoặc lời giải thừa, 2 = sai tham số hoặc cấu hình.
"""
import argparse
import json
import os
import sys
from collections.abc import Callable, Iterable, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_BACKEND_DIR))


def _isolate_environment() -> None:
    """Gọi trước khi import app: chặn mọi ``load_dotenv`` và trỏ DB vào địa chỉ không tồn tại.

    ``app.core.database`` tự gọi ``load_dotenv()`` lúc import và cần DB_* để tạo engine.
    """
    import dotenv

    dotenv.load_dotenv = lambda *args, **kwargs: False
    os.environ.update(
        DB_SERVER="127.0.0.1", DB_PORT="1", DB_USER="unused", DB_PASSWORD="unused", DB_NAME="unused",
    )


if __name__ == "__main__":  # test import module này thì giữ nguyên môi trường của pytest
    _isolate_environment()

import httpx  # noqa: E402

from app.core import config  # noqa: E402
from app.core.exceptions import AppError  # noqa: E402
from app.models import Problem, Testcase  # noqa: E402
from app.modules.problems.importer import parse_problem_import  # noqa: E402
from app.modules.problems.schemas import ProblemCreateRequest  # noqa: E402
from app.modules.submissions.judge0 import service as judge_service  # noqa: E402
from app.modules.submissions.judge0.judge0_client import compute_limits  # noqa: E402
from app.modules.submissions.judge0.schemas import CodeRequest  # noqa: E402
from app.modules.submissions.judge0.signature import ALL_LANGUAGES, parse_signature  # noqa: E402
from app.modules.submissions.judge0.signature.result import new_result_marker  # noqa: E402
from app.modules.testcases.testcase_format import signature_testcase_to_storage  # noqa: E402

DEFAULT_CONTENT_DIR = _BACKEND_DIR.parent / "content" / "roadmap"
LOCAL_HOSTS = ("localhost", "127.0.0.1")
EXTENSIONS = {"javascript": ".js", "c": ".c", "cpp": ".cpp", "java": ".java"}
SOURCE_LANGUAGES = {".py": "python", **{suffix: name for name, suffix in EXTENSIONS.items()}}
# Không có internal_error: máy chấm hỏng thì không bao giờ là kết quả mong đợi.
EXPECTABLE = ("accepted", "wrong_answer", "time_limit_exceeded", "runtime_error", "compile_error")
MISSING_SOURCE = "missing_source"
SLOW_RATIO = 0.5
MESSAGE_LENGTH = 400


class CheckError(Exception):
    """Sai tham số, cấu hình hoặc nội dung chặng: dừng với mã 2."""


@dataclass(frozen=True)
class Target:
    """Một bài bằng một ngôn ngữ cần chấm. ``code`` là None khi chưa có lời giải."""

    stage: str
    number: int
    title: str
    language: str
    problem: Problem
    testcases: list[Testcase]
    code: str | None

    @property
    def label(self) -> str:
        return f"{self.stage}/{self.number:02d}"


@dataclass
class Outcome:
    stage: str
    number: int
    title: str
    language: str
    verdict: str
    expected: str
    passed: int = 0
    total: int = 0
    cpu_seconds: float | None = None  # testcase quá giờ tính bằng đúng giới hạn
    cpu_limit_seconds: float | None = None
    memory_kb: int | None = None  # của cả lượt chạy, một lượt có thể gồm nhiều testcase
    message: str | None = None
    cases: list[dict] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.verdict == self.expected

    @property
    def slow(self) -> bool:
        """Đạt nhưng dùng quá nửa giới hạn: dễ quá giờ khi máy chấm bận."""
        return (
            self.verdict == "accepted"
            and self.cpu_seconds is not None
            and self.cpu_limit_seconds is not None
            and self.cpu_seconds > SLOW_RATIO * self.cpu_limit_seconds
        )


# ===== Cấu hình =====
def require_judge_url(env: Mapping[str, str], allow_remote: bool = False) -> str:
    """JUDGE0_URL trong môi trường, sau khi kiểm tra đủ biến và đúng máy local."""
    missing = [name for name in ("JUDGE0_URL", "JUDGE0_AUTH_TOKEN") if not env.get(name, "").strip()]
    if missing:
        raise CheckError(
            f"Thiếu biến môi trường {', '.join(missing)}. Công cụ này không đọc .env, hãy đặt trực tiếp trong terminal."
        )
    url = env["JUDGE0_URL"]
    try:
        parsed = httpx.URL(url)  # cùng bộ phân tích URL với Judge0Client
    except httpx.InvalidURL as error:
        raise CheckError(f"JUDGE0_URL không hợp lệ: {error}") from error
    if parsed.scheme not in ("http", "https") or not parsed.host:
        raise CheckError("JUDGE0_URL phải có dạng http://máy:cổng")
    if parsed.host not in LOCAL_HOSTS and not allow_remote:
        raise CheckError(
            f"JUDGE0_URL trỏ tới {parsed.host}, không phải máy này. Thêm --allow-remote nếu đúng là muốn vậy."
        )
    return url


def check_judge_ready(languages: Iterable[str]) -> None:
    """Gọi Judge0 một lần để báo sớm lỗi kết nối, sai token hoặc image thiếu ngôn ngữ."""
    client = judge_service.Judge0Client()
    try:
        # Không dùng ``client._send``: nó gộp mọi lỗi HTTP, kể cả 401, thành "đang bận".
        response = client._http.get("/languages")
    except httpx.TransportError as error:
        raise CheckError(f"Không kết nối được tới Judge0 ({type(error).__name__}); kiểm tra JUDGE0_URL") from error
    finally:
        client.close()
    if response.status_code in (401, 403):
        raise CheckError(
            f"Judge0 từ chối token (HTTP {response.status_code}): JUDGE0_AUTH_TOKEN phải khớp AUTHN_TOKEN trong judge0.conf"
        )
    if response.status_code != 200:
        raise CheckError(f"Judge0 trả HTTP {response.status_code} cho /languages")
    try:
        available = {item["id"] for item in response.json()}
    except (KeyError, TypeError, ValueError) as error:
        raise CheckError("JUDGE0_URL không trả về danh sách ngôn ngữ của Judge0") from error
    missing = [
        f"{name} (id {config.LANGUAGES[name].judge0_id})"
        for name in languages
        if name in config.LANGUAGES and config.LANGUAGES[name].judge0_id not in available
    ]
    if missing:
        raise CheckError(f"Judge0 không có ngôn ngữ {', '.join(missing)}; xem docs/judge0-setup.md")


# ===== Đọc nội dung chặng =====
def select_stages(content_dir: Path, wanted: list[str] | None) -> list[Path]:
    """Thư mục chặng có ``problems.json``. ``wanted``: số ("2", "02") hoặc tên thư mục."""
    if not content_dir.is_dir():
        raise CheckError(f"Không tìm thấy thư mục {content_dir}")
    stages = sorted(path for path in content_dir.iterdir() if path.is_dir())
    if wanted:
        chosen = []
        for name in wanted:
            matches = [
                path for path in stages
                if path.name == name or (name.isdigit() and path.name.split("-")[0].lstrip("0") == name.lstrip("0"))
            ]
            if not matches:
                raise CheckError(f"Không có chặng '{name}' trong {content_dir}")
            chosen += matches
        stages = sorted(set(chosen))
        empty = [path.name for path in stages if not (path / "problems.json").is_file()]
        if empty:
            raise CheckError(f"Chặng chưa có problems.json: {', '.join(empty)}")
    stages = [path for path in stages if (path / "problems.json").is_file()]
    if not stages:
        raise CheckError(f"Không có problems.json nào trong {content_dir}")
    return stages


def unwritten_stages(content_dir: Path) -> list[str]:
    return sorted(
        path.name for path in content_dir.iterdir() if path.is_dir() and not (path / "problems.json").is_file()
    )


def find_extras(stage: Path) -> list[str]:
    """File reference và lời giải không ứng với bài nào: thường do đổi tên, đổi thứ tự hoặc xoá bài."""
    problems = _read_problems(stage)
    titles = {item.title for item in problems}
    names = {f"{number:02d}{suffix}" for number in range(1, len(problems) + 1) for suffix in EXTENSIONS.values()}
    extras = [f"{stage.name}/solutions.json: '{title}'" for title in _read_solutions(stage) if title not in titles]
    reference = stage / "reference"
    if reference.is_dir():
        extras += [
            f"{stage.name}/reference/{path.name}" for path in sorted(reference.iterdir())
            if path.name not in names and not path.name.startswith(".")
        ]
    return extras


def _read_problems(stage: Path) -> list[ProblemCreateRequest]:
    path = stage / "problems.json"
    try:
        return parse_problem_import(path.name, path.read_bytes())
    except AppError as error:
        raise CheckError(f"{path}: {error.message}") from error


def _read_solutions(stage: Path) -> dict[str, str]:
    path = stage / "solutions.json"
    if not path.is_file():
        return {}
    try:
        solutions = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as error:
        raise CheckError(f"{path}: không phải JSON hợp lệ ({error})") from error
    if not isinstance(solutions, dict):
        raise CheckError(f"{path}: phải là object tên bài -> lời giải")
    return solutions


def _problem_matches(wanted: str | None, number: int, report: str | None) -> bool:
    if wanted is None:
        return True
    return int(wanted) == number if wanted.isdigit() else wanted == report


def load_targets(
    stages: list[Path], languages: list[str], problem: str | None = None, source: Path | None = None,
) -> list[Target]:
    """Ghép bài, testcase và lời giải. ``source`` thay cho lời giải tham khảo."""
    targets = []
    for stage in stages:
        solutions = _read_solutions(stage)
        for number, item in enumerate(_read_problems(stage), start=1):
            if not _problem_matches(problem, number, item.report):
                continue
            signature = parse_signature(item.signature)
            row = Problem(
                title=item.title, signature=item.signature, time_limit_seconds=item.time_limit_seconds,
                total_number_testcase=len(item.testcases),
            )
            testcases = [
                Testcase(testcase_id=index, **signature_testcase_to_storage(case.model_dump(), signature, f"Testcase #{index}"))
                for index, case in enumerate(item.testcases, start=1)
            ]
            for language in languages:
                if source is not None:
                    code = source.read_text(encoding="utf-8")
                elif language == "python":
                    code = solutions.get(item.title)
                else:
                    reference = stage / "reference" / f"{number:02d}{EXTENSIONS[language]}"
                    code = reference.read_text(encoding="utf-8") if reference.is_file() else None
                targets.append(Target(stage.name, number, item.title, language, row, testcases, code))
    if not targets:
        raise CheckError("Không có bài nào khớp --stage/--problem")
    return targets


# ===== Chấm và tổng hợp =====
def _shorten(text: str | None) -> str | None:
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    joined = " | ".join(lines)
    if len(joined) > MESSAGE_LENGTH:
        joined = joined[:MESSAGE_LENGTH] + "..."
    return joined or None


def _failure_message(testcases: list[Testcase], judged: list[judge_service.Judged]) -> str | None:
    """Thông báo biên dịch, hoặc mô tả testcase đầu tiên không đạt."""
    compile_output = judge_service._compile_output_of(judged)
    if compile_output:
        return _shorten(compile_output)
    for index, (testcase, (result, status, actual)) in enumerate(zip(testcases, judged, strict=True), start=1):
        if status in ("accepted", judge_service.SKIPPED_STATUS):
            continue
        parts = [f"test {index}: {status}"]
        if status == "wrong_answer":
            parts.append(f"cần {testcase.expected_output[:80]}, nhận {json.dumps(actual, ensure_ascii=False)[:80]}")
        if result is not None and (result.stderr or result.message):
            parts.append(result.stderr or result.message or "")
        return _shorten("\n".join(parts))
    return None


def summarize(target: Target, judged: list[judge_service.Judged], expected: str) -> Outcome:
    cpu_limit, _ = compute_limits(target.problem.time_limit_seconds, target.language)
    cases = []
    for testcase, (result, status, _) in zip(target.testcases, judged, strict=True):
        seconds = result.time if result is not None else None
        if status == "time_limit_exceeded":
            seconds = cpu_limit
        cases.append({
            "index": testcase.testcase_id,
            "status": status,
            "cpu_seconds": seconds,
            "memory_kb": result.memory if result is not None else None,
        })
    statuses = [case["status"] for case in cases]
    return Outcome(
        stage=target.stage, number=target.number, title=target.title, language=target.language,
        verdict=judge_service._overall_status(statuses), expected=expected,
        passed=statuses.count("accepted"), total=len(cases),
        cpu_seconds=max((c["cpu_seconds"] for c in cases if c["cpu_seconds"] is not None), default=None),
        cpu_limit_seconds=cpu_limit,
        memory_kb=max((c["memory_kb"] for c in cases if c["memory_kb"] is not None), default=None),
        message=_failure_message(target.testcases, judged),
        cases=cases,
    )


def grade(target: Target, expected: str = "accepted") -> Outcome:
    """Chấm như một bài nộp. Lỗi của một ca thành kết quả của ca đó, không dừng các ca khác."""
    def failed(verdict: str, message: str) -> Outcome:
        return Outcome(
            target.stage, target.number, target.title, target.language, verdict, expected,
            total=len(target.testcases), message=_shorten(message),
        )

    if target.code is None:
        return failed(MISSING_SOURCE, "Chưa có lời giải cho ngôn ngữ này")
    try:
        judged = judge_service._grade_in_chunks(
            target.problem,
            CodeRequest(language=target.language, code=target.code),
            target.testcases,
            None,
            lambda tokens: None,
            marker=new_result_marker(),
        )
    except AppError as error:
        return failed("internal_error", error.message)
    except Exception as error:
        return failed("internal_error", f"{type(error).__name__}: {error}")
    return summarize(target, judged, expected)


def exit_code(outcomes: list[Outcome], extras: Iterable[str] = ()) -> int:
    return 0 if outcomes and all(outcome.ok for outcome in outcomes) and not list(extras) else 1


# ===== In kết quả =====
def format_row(outcome: Outcome) -> str:
    cpu = "-"
    if outcome.cpu_seconds is not None:
        over = ">=" if any(c["status"] == "time_limit_exceeded" for c in outcome.cases) else ""
        cpu = f"{over}{outcome.cpu_seconds:.3f}/{outcome.cpu_limit_seconds:g}s"
    memory = "-" if outcome.memory_kb is None else f"{outcome.memory_kb / 1024:.1f}MB"
    mark = "OK  " if outcome.ok else "FAIL"
    label = f"{outcome.stage}/{outcome.number:02d}"
    row = (
        f"{mark} {label:32} {outcome.language:10} {outcome.verdict:20} "
        f"{outcome.passed:>3}/{outcome.total:<3} {cpu:>14} {memory:>9}"
    )
    if outcome.slow:
        row += f"  CẢNH BÁO: quá {SLOW_RATIO:.0%} giới hạn thời gian"
    if not outcome.ok:
        row += f"  (cần {outcome.expected})"
    if outcome.message:
        row += f"\n       {outcome.message}"
    return row


def write_json(path: Path, outcomes: list[Outcome], extras: list[str]) -> None:
    payload = {
        "ok": exit_code(outcomes, extras) == 0,
        "extras": extras,
        "results": [{**asdict(o), "ok": o.ok, "slow": o.slow} for o in outcomes],
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _positive_int(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("phải từ 1 trở lên")
    return value


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Chấm lời giải tham khảo của lộ trình bằng Judge0 thật.")
    parser.add_argument("--stage", action="append", help="số hoặc tên thư mục chặng, lặp được (mặc định: mọi chặng)")
    parser.add_argument("--problem", help="số thứ tự bài trong chặng (4, 04) hoặc mã report (RM02-04)")
    parser.add_argument("--language", action="append", choices=ALL_LANGUAGES, help="lặp được (mặc định: cả 5)")
    parser.add_argument("--content-dir", type=Path, default=DEFAULT_CONTENT_DIR)
    parser.add_argument("--jobs", type=_positive_int, default=2, help="số ca chấm cùng lúc (mặc định 2)")
    parser.add_argument("--source", type=Path, help="chấm file này cho đúng một bài, ngôn ngữ theo đuôi file")
    parser.add_argument("--expect", choices=EXPECTABLE, default="accepted", help="kết quả mong đợi của --source")
    parser.add_argument("--json", type=Path, metavar="FILE", help="ghi kết quả chi tiết ra file JSON")
    parser.add_argument("--allow-remote", action="store_true", help="cho phép JUDGE0_URL không phải máy này")
    args = parser.parse_args(argv)
    if args.source is None:
        if args.expect != "accepted":
            parser.error("--expect chỉ dùng cùng --source")
        args.language = list(dict.fromkeys(args.language or ALL_LANGUAGES))
        return args
    language = SOURCE_LANGUAGES.get(args.source.suffix.lower())
    if language is None:
        parser.error(f"không biết ngôn ngữ của {args.source.name} (nhận {', '.join(SOURCE_LANGUAGES)})")
    if not args.source.is_file():
        parser.error(f"không tìm thấy file {args.source}")
    if args.language and set(args.language) != {language}:
        parser.error(f"--language không khớp đuôi file {args.source.name}")
    args.language = [language]
    return args


def run(args: argparse.Namespace, env: Mapping[str, str], emit: Callable[[str], None] = print) -> int:
    url = require_judge_url(env, args.allow_remote)
    stages = select_stages(args.content_dir, args.stage)
    targets = load_targets(stages, args.language, args.problem, args.source)
    # --source chỉ đo một file, không xét lời giải tham khảo.
    extras = [] if args.source is not None else [extra for stage in stages for extra in find_extras(stage)]
    if args.source is not None and len(targets) != 1:
        raise CheckError("--source cần đúng một bài: thêm --stage và --problem")
    check_judge_ready(args.language)

    emit(f"Judge0: {url}  |  {len(targets)} ca, {args.jobs} ca cùng lúc")
    skipped = [] if args.stage else unwritten_stages(args.content_dir)
    if skipped:
        emit(f"Bỏ qua chặng chưa có problems.json: {', '.join(skipped)}")
    emit(f"{'':4} {'Bài':32} {'Ngôn ngữ':10} {'Kết quả':20} {'Đạt':>7} {'CPU/giới hạn':>14} {'Bộ nhớ':>9}")
    outcomes = []
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        for outcome in pool.map(lambda target: grade(target, args.expect), targets):
            outcomes.append(outcome)
            emit(format_row(outcome))
    for extra in extras:
        emit(f"FAIL lời giải thừa, không ứng với bài nào: {extra}")
    good = sum(outcome.ok for outcome in outcomes)
    emit(f"Tổng: {good}/{len(outcomes)} ca như mong đợi, {sum(o.slow for o in outcomes)} cảnh báo thời gian")
    if args.json is not None:
        write_json(args.json, outcomes, extras)
    return exit_code(outcomes, extras)


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")  # console Windows mặc định không in được tiếng Việt
    args = parse_args(argv)
    try:
        return run(args, os.environ)
    except CheckError as error:
        print(f"Lỗi: {error}", file=sys.stderr)
    except AppError as error:
        print(f"Lỗi Judge0: {error.message}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
