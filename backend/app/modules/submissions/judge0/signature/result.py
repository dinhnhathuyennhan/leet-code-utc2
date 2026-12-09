"""Đọc và so kết quả mà driver in ra sau dấu mốc.

Driver của mọi ngôn ngữ (``signature/drivers``) đọc danh sách testcase, gọi hàm của sinh
viên cho từng testcase rồi in ``marker`` + ``<giây CPU>:<JSON kết quả>`` ra stdout. Dấu mốc
sinh ngẫu nhiên cho mỗi lần chấm để code sinh viên không in giả được kết quả. Chuyển từ ``harness.py`` cũ khi bỏ chế độ stdin/stdout.
"""
import json
import math
import secrets
from dataclasses import dataclass

# Phần kết quả sau dấu mốc lớn hơn mức này coi như không hợp lệ (Judge0 mặc định cũng
# chỉ cho stdout khoảng 1 MB).
MAX_RESULT_BYTES = 1024 * 1024

# Tiền tố dấu mốc của driver hiện tại (output ``<thứ tự>:<giây>:<JSON>``). Đổi định dạng
# output thì đổi tiền tố để không đọc nhầm token chấm dở của driver đời trước.
MARKER_PREFIX = "\n@@CHAM_CODE_RESULT_V2_"

FLOAT_REL_TOL = 1e-9
FLOAT_ABS_TOL = 1e-9


def new_result_marker() -> str:
    """Dấu mốc ngẫu nhiên cho một lần chấm, để code sinh viên không in giả được kết quả.

    Chỉ gồm chữ, số, ``@``, ``_`` và ký tự xuống dòng nên nhúng thẳng được vào literal
    của mọi ngôn ngữ. Sinh viên vẫn có thể đọc chính file nguồn để lấy dấu mốc: cách
    này nâng mức khó chứ không chặn tuyệt đối.
    """
    return f"{MARKER_PREFIX}{secrets.token_hex(16)}@@"


@dataclass(frozen=True)
class CaseOutput:
    """Kết quả một testcase driver in ra: JSON giá trị trả về và thời gian CPU (giây)."""

    json: str
    seconds: float
    # Driver dừng testcase vì vượt giới hạn riêng (cao hơn giới hạn thật): chắc chắn quá giờ.
    timed_out: bool = False


def _parse_case(part: str, index: int) -> CaseOutput | None:
    """``part`` là phần sau một dấu mốc: ``<thứ tự>:<giây>:<JSON>`` hoặc ``<thứ tự>:TLE``;
    thứ tự phải là ``index``."""
    index_text, sep, rest = part.partition(":")
    if not sep or index_text != str(index):
        return None
    if rest == "TLE":
        return CaseOutput("", math.inf, timed_out=True)
    seconds_text, sep, result = rest.partition(":")
    if not sep or len(result.encode("utf-8")) > MAX_RESULT_BYTES:
        return None
    try:
        seconds = float(seconds_text)
        json.loads(result)
    except ValueError:
        return None
    if not math.isfinite(seconds) or seconds < 0:
        return None
    return CaseOutput(result, seconds)


def extract_result(stdout: str | None, marker: str) -> str | None:
    """Lấy JSON kết quả của lần chạy một testcase; None nếu output không hợp lệ.

    Driver in ``marker`` + ``<thứ tự>:<giây>:<JSON>`` cho mỗi testcase. Không hợp lệ khi: không có
    dấu mốc, dấu mốc xuất hiện nhiều lần (code sinh viên tự in thêm), phần sau dấu mốc
    lớn hơn ``MAX_RESULT_BYTES``, hoặc không phải đúng một giá trị JSON (có rác in thêm
    phía sau). Mọi trường hợp đều được chấm Wrong Answer thay vì làm hỏng luồng chấm.
    """
    if not stdout or stdout.count(marker) != 1:
        return None
    case = _parse_case(stdout.split(marker, 1)[1], 0)
    return case.json if case and not case.timed_out else None


def extract_case_outputs(stdout: str | None, marker: str, expected: int) -> list[CaseOutput]:
    """Kết quả các testcase của một lần chạy nhiều testcase, theo thứ tự.

    Chỉ trả về đoạn đầu hợp lệ: dừng ở testcase đầu tiên thiếu hoặc hỏng (chương trình
    chết giữa chừng, sinh viên in rác vào stdout...). Các testcase còn lại phải chạy lại
    riêng từng cái để biết đúng lỗi. Nhiều kết quả hơn ``expected`` thì không tin kết quả nào.
    """
    if not stdout:
        return []
    parts = stdout.split(marker)[1:]
    if len(parts) > expected:
        return []
    outputs: list[CaseOutput] = []
    for index, part in enumerate(parts):
        case = _parse_case(part, index)
        if case is None:
            break
        outputs.append(case)
    return outputs


def split_case_stderr(stderr: str | None, marker: str) -> list[str | None]:
    """Driver in ``marker`` ra stderr trước mỗi testcase từ testcase thứ hai: tách stderr
    (print của sinh viên) theo testcase. Phần tử 0 gồm cả output trước testcase đầu."""
    if not stderr:
        return []
    return [part or None for part in stderr.split(marker)]


def _values_match(expected, actual) -> bool:
    if isinstance(expected, (int, float)) and isinstance(actual, (int, float)):
        if isinstance(expected, int) and isinstance(actual, int):
            return expected == actual
        return math.isclose(expected, actual, rel_tol=FLOAT_REL_TOL, abs_tol=FLOAT_ABS_TOL)
    if isinstance(expected, list) and isinstance(actual, list):
        return len(expected) == len(actual) and all(map(_values_match, expected, actual))
    if isinstance(expected, dict) and isinstance(actual, dict):
        return expected.keys() == actual.keys() and all(
            _values_match(value, actual[key]) for key, value in expected.items()
        )
    return type(expected) is type(actual) and expected == actual


def json_outputs_match(expected_json: str, actual_json: str | None) -> bool:
    """So kết quả JSON: số thực có dung sai, phần còn lại so chính xác (api-design-testcase.md)."""
    if actual_json is None:
        return False
    try:
        return _values_match(json.loads(expected_json), json.loads(actual_json))
    except ValueError:
        return False
