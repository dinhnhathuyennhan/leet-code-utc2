"""Ghép code sinh viên với driver chấm theo chữ ký cho từng ngôn ngữ.

Mọi driver đọc từ stdin danh sách testcase (mỗi phần tử là mảng đối số JSON), gọi hàm của
sinh viên cho từng testcase rồi in ``marker`` + ``<thứ tự>:<giây CPU>:<JSON kết quả>`` ra
stdout (lấy lại bằng ``result.extract_case_outputs``/``extract_result``). Trước mỗi testcase
từ testcase thứ hai, driver in ``marker`` ra stderr để tách print của sinh viên theo testcase.
C, C++, Python chạy mỗi testcase trong một tiến trình con (fork) nên biến toàn cục không
lẫn giữa các testcase; JavaScript và Java chạy chung tiến trình như LeetCode. Output sinh viên in ra
trong lúc hàm chạy không làm hỏng kết quả. Hàm ``void`` trả về giá trị tham số đầu tiên
sau khi gọi (hàm sửa tại chỗ, như LeetCode).
"""
from collections.abc import Callable

from app.modules.submissions.judge0.signature.drivers.c import build_c_source
from app.modules.submissions.judge0.signature.drivers.cpp import build_cpp_source
from app.modules.submissions.judge0.signature.drivers.java import build_java_source
from app.modules.submissions.judge0.signature.drivers.javascript import build_javascript_source
from app.modules.submissions.judge0.signature.drivers.python import build_python_source
from app.modules.submissions.judge0.signature.types import Signature, supported_languages

_BUILDERS: dict[str, Callable[..., str]] = {
    "python": build_python_source,
    "javascript": build_javascript_source,
    "c": build_c_source,
    "cpp": build_cpp_source,
    "java": build_java_source,
}


def build_source(
    signature: Signature,
    language: str,
    student_code: str,
    marker: str,
    case_cpu_seconds: float | None = None,
) -> str:
    """``case_cpu_seconds``: giới hạn CPU một testcase, để driver dừng sớm testcase chạy quá
    lâu thay vì để nó ăn hết thời gian của cả lần chạy (không đặt = không dừng sớm)."""
    if language not in supported_languages(signature):
        raise ValueError(f"Chữ ký này không hỗ trợ ngôn ngữ {language}")
    return _BUILDERS[language](signature, student_code, marker, case_cpu_seconds)


def cases_stdin(inputs: list[str]) -> str:
    """Stdin cho một lần chạy: danh sách mảng đối số JSON (``testcase.input``) của các testcase."""
    return "[" + ",".join(inputs) + "]"
