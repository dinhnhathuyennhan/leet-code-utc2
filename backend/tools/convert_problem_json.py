"""Đổi file JSON đề theo format cũ sang format mới có ``signature`` (chấm theo chữ ký hàm).

Script chạy offline: chỉ đọc file JSON cũ và ghi ra file JSON mới + báo cáo, không đụng DB.
Xem docs/problem-data-reset-guide.md và docs/proposals/unified-function-signature.md (mục 6).

Cách suy chữ ký cho mỗi đề:
- ``function_name`` lấy từ field cũ. Đề không có ``function_name`` là đề stdin/stdout: không
  chuyển được, ghi vào báo cáo để nhóm viết lại thành dạng hàm hoặc bỏ.
- Tên và kiểu tham số, kiểu trả về lấy từ type hint của hàm trong starter Python (hàm thường
  hoặc method của ``class Solution``), đọc bằng ``ast``: ``int`` ⇒ int (long nếu testcase có
  giá trị vượt 32-bit), ``float`` ⇒ double, ``str`` ⇒ string, ``bool`` ⇒ bool, ``List[X]`` ⇒
  ``X[]``. Thiếu type hint thì suy từ giá trị testcase.
- ``Dict``, ``Tuple``, ``Any``, ``Union``, ``Optional``, kiểu lẫn lộn giữa các testcase hoặc
  mảng quá 2 chiều ⇒ ``any``: đề vẫn chuyển nhưng chỉ còn Python/JavaScript (có trong báo cáo).
- Hàm trả về ``None`` (void) có tham số: không tự chuyển. Format mới so tham số đầu sau khi
  gọi (giống LeetCode), còn ``expected_output`` cũ là ``null``.
- Sau khi suy, toàn bộ đề được validate lại bằng đúng schema import của backend
  (``ProblemCreateRequest``): đề nào không qua thì ghi lỗi vào báo cáo, không ghi ra file mới.

``tags`` của đề mới để rỗng (format cũ không có tag); nhóm tự gắn trong file trước khi import
hoặc gắn sau trên giao diện.

Usage (trong ``backend/``)::

    python -m tools.convert_problem_json de-cu.json -o de-moi.json [--report bao-cao.md]

Mã thoát: 0 khi mọi đề đều chuyển được, 1 khi có đề bị bỏ qua, 2 khi file vào không đọc được.
"""
import argparse
import ast
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from app.core.exceptions import AppError
from app.modules.problems.schemas import ProblemCreateRequest
from app.modules.submissions.judge0.signature.types import (
    INT_MAX,
    INT_MIN,
    LONG_LIMIT,
    MAX_DIMS,
    parse_signature,
    supported_languages,
)

# Field giữ nguyên từ đề cũ sang đề mới (theo ProblemCreateRequest).
_COPIED_FIELDS = (
    "report", "title", "description", "constraints", "level", "time_limit_seconds",
    "start_datetime", "end_datetime", "hint", "complexity",
)

ANY = "any"

_SCALAR_HINTS = {"int": "int", "float": "double", "str": "string", "bool": "bool"}
_LIST_HINTS = {"List", "list", "Sequence", "MutableSequence"}


class ConversionError(Exception):
    """Đề không tự chuyển được; message ghi vào báo cáo."""


@dataclass
class ProblemReport:
    index: int
    title: str
    report: str | None
    converted: dict | None = None
    errors: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def label(self) -> str:
        code = f"{self.report} " if self.report else ""
        return f"#{self.index} {code}{self.title}".strip()


# ---------------------------------------------------------------- kiểu ----------

def _type_str(base: str, dims: int) -> str:
    return base + "[]" * dims


def _split(type_text: str) -> tuple[str, int]:
    dims = type_text.count("[]")
    return type_text.replace("[]", ""), dims


def _hint_type(node: ast.expr | None) -> str | None:
    """Type hint Python ⇒ kiểu trong hệ kiểu; None khi không có hint."""
    if node is None:
        return None
    if isinstance(node, ast.Constant) and node.value is None:
        return "void"
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        # Hint dạng chuỗi (forward reference), vd "List[int]"
        try:
            return _hint_type(ast.parse(node.value, mode="eval").body)
        except SyntaxError:
            return ANY
    name = node.attr if isinstance(node, ast.Attribute) else getattr(node, "id", None)
    if name in _SCALAR_HINTS:
        return _SCALAR_HINTS[name]
    if isinstance(node, ast.Subscript):
        container = node.value.attr if isinstance(node.value, ast.Attribute) else getattr(node.value, "id", None)
        if container in _LIST_HINTS:
            element = _hint_type(node.slice)
            return _array_of(ANY if element in (None, "void") else element)
    # Dict, Tuple, Any, Union, Optional, X | Y, lớp tự định nghĩa...
    return ANY


def _array_of(element: str) -> str:
    """Mảng của ``element``; quá ``MAX_DIMS`` chiều thì cả mảng thành any."""
    base, dims = _split(element)
    return _type_str(base, dims + 1) if dims + 1 <= MAX_DIMS else ANY


# "?" là kiểu phần tử chưa biết của mảng rỗng, vd [] ⇒ "?[]", [[]] ⇒ "?[][]".
_UNKNOWN = "?"


def _merge(left: str | None, right: str | None) -> str | None:
    """Gộp kiểu suy từ hai giá trị; None = chưa có giá trị nào."""
    if left is None:
        return right
    if right is None or left == right:
        return left
    left_base, left_dims = _split(left)
    right_base, right_dims = _split(right)
    # Mảng rỗng khớp mọi mảng có ít nhất từng ấy chiều
    if left_base == _UNKNOWN and left_dims <= right_dims:
        return right
    if right_base == _UNKNOWN and right_dims <= left_dims:
        return left
    if left_dims != right_dims:
        return ANY
    numeric = ("int", "long", "double")
    if left_base in numeric and right_base in numeric:
        widest = max(left_base, right_base, key=numeric.index)
        return _type_str(widest, left_dims)
    return ANY


def _value_type(value: Any) -> str | None:
    """Kiểu nhỏ nhất biểu diễn được giá trị JSON; None khi chưa đủ thông tin (mảng rỗng)."""
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int):
        if INT_MIN <= value <= INT_MAX:
            return "int"
        return "long" if abs(value) <= LONG_LIMIT else ANY
    if isinstance(value, float):
        return "double"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        element: str | None = None
        for item in value:
            element = _merge(element, _value_type(item))
        return _array_of(_UNKNOWN if element is None else element)
    # null, object
    return ANY


def _infer_from_values(values: list[Any]) -> str | None:
    inferred: str | None = None
    for value in values:
        inferred = _merge(inferred, _value_type(value))
    if inferred is None:
        return None
    base, dims = _split(inferred)
    # Chỉ thấy mảng rỗng: không biết kiểu phần tử
    return _type_str(ANY, dims) if base == _UNKNOWN else inferred


def _widen_int(hint: str, values: list[Any]) -> str:
    """Hint int nhưng testcase có số vượt 32-bit ⇒ long (cùng số chiều)."""
    base, dims = _split(hint)
    if base != "int":
        return hint
    observed = _infer_from_values(values)
    if observed is not None and _split(observed) == ("long", dims):
        return _type_str("long", dims)
    return hint


# ------------------------------------------------------------ chữ ký -----------

def _find_python_function(source: str, function_name: str) -> ast.FunctionDef | None:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None
    candidates: list[ast.FunctionDef] = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == function_name:
            candidates.append(node)
        elif isinstance(node, ast.ClassDef):
            candidates.extend(
                item for item in node.body
                if isinstance(item, ast.FunctionDef) and item.name == function_name
            )
    return candidates[0] if candidates else None


def _python_params(function: ast.FunctionDef) -> list[tuple[str, ast.expr | None]]:
    args = list(function.args.posonlyargs) + list(function.args.args)
    if args and args[0].arg in ("self", "cls"):
        args = args[1:]
    if function.args.vararg or function.args.kwarg or function.args.kwonlyargs:
        raise ConversionError(
            "Hàm trong starter Python có *args, **kwargs hoặc tham số keyword-only, không đổi được"
        )
    return [(arg.arg, arg.annotation) for arg in args]


def _infer_signature(item: dict, testcases: list[dict], notes: list[str]) -> dict:
    function_name = item.get("function_name")
    if not isinstance(function_name, str) or not function_name.strip():
        raise ConversionError(
            "Đề chấm stdin/stdout (không có function_name): cần viết lại thành dạng hàm hoặc bỏ"
        )
    function_name = function_name.strip()

    inputs = [testcase.get("input") for testcase in testcases]
    if not all(isinstance(value, list) for value in inputs):
        raise ConversionError("Có testcase có input không phải mảng đối số JSON")
    arg_counts = {len(value) for value in inputs}
    if len(arg_counts) != 1:
        raise ConversionError(f"Các testcase có số đối số khác nhau: {sorted(arg_counts)}")
    arg_count = arg_counts.pop()
    expected = [testcase.get("expected_output") for testcase in testcases]

    starter_codes = item.get("starter_codes") or {}
    python_starter = starter_codes.get("python") if isinstance(starter_codes, dict) else None
    function = _find_python_function(python_starter, function_name) if isinstance(python_starter, str) else None

    if function is not None:
        python_params = _python_params(function)
        if len(python_params) != arg_count:
            raise ConversionError(
                f"Hàm {function_name} trong starter Python có {len(python_params)} tham số "
                f"nhưng testcase truyền {arg_count} đối số"
            )
        names = [name for name, _ in python_params]
        hints = [_hint_type(annotation) for _, annotation in python_params]
        return_hint = _hint_type(function.returns)
    else:
        notes.append("Không tìm thấy hàm trong starter Python: tên và kiểu tham số suy từ testcase")
        names = [f"arg{position}" for position in range(1, arg_count + 1)]
        hints = [None] * arg_count
        return_hint = None

    params = []
    for position, (name, hint) in enumerate(zip(names, hints, strict=True)):
        values = [value[position] for value in inputs]
        if hint is None:
            type_text = _infer_from_values(values) or ANY
            if function is not None:
                notes.append(f"Tham số {name} không có type hint, suy từ testcase: {type_text}")
        elif hint == "void":
            raise ConversionError(f"Tham số {name} có type hint None")
        else:
            type_text = _widen_int(hint, values)
            if type_text != hint:
                notes.append(f"Tham số {name}: {hint} ⇒ {type_text} vì testcase có giá trị vượt 32-bit")
        params.append({"name": name, "type": type_text})

    if return_hint == "void" or (return_hint is None and all(value is None for value in expected)):
        if params:
            raise ConversionError(
                "Hàm không trả về giá trị (None): format mới so tham số đầu tiên sau khi gọi "
                "(giống LeetCode) nên expected_output cũ (null) không còn đúng; cần sửa tay"
            )
        return_type = "void"
    elif return_hint is None:
        return_type = _infer_from_values(expected) or ANY
        if function is not None:
            notes.append(f"Hàm không có type hint kiểu trả về, suy từ testcase: {return_type}")
    else:
        return_type = _widen_int(return_hint, expected)
        if return_type != return_hint:
            notes.append(f"Kiểu trả về: {return_hint} ⇒ {return_type} vì testcase có giá trị vượt 32-bit")

    return {"function_name": function_name, "params": params, "return_type": return_type}


# ------------------------------------------------------------ chuyển đề ----------

def _validation_message(error: Exception) -> str:
    if isinstance(error, AppError):
        return error.message
    if isinstance(error, ValidationError):
        first = error.errors()[0]
        location = ".".join(str(part) for part in first["loc"])
        message = first["msg"].removeprefix("Value error, ")
        return f"{location}: {message}" if location else message
    return str(error)


def convert_problem(index: int, item: Any) -> ProblemReport:
    if not isinstance(item, dict):
        return ProblemReport(index, "(không đọc được)", None, errors=["Phần tử không phải object JSON"])
    title = str(item.get("title") or "(không có tiêu đề)")
    report_code = item.get("report") if isinstance(item.get("report"), str) else None
    result = ProblemReport(index, title, report_code)

    testcases = item.get("testcases")
    if not isinstance(testcases, list) or not all(isinstance(tc, dict) for tc in testcases):
        result.errors.append("testcases phải là mảng object")
        return result
    if not testcases:
        result.errors.append("Đề không có testcase")
        return result

    if "signature" in item:
        signature = item["signature"]
        result.notes.append("Đề đã có signature, giữ nguyên")
    else:
        try:
            signature = _infer_signature(item, testcases, result.notes)
        except ConversionError as error:
            result.errors.append(str(error))
            return result

    converted: dict[str, Any] = {key: item[key] for key in _COPIED_FIELDS if key in item}
    converted["signature"] = signature
    tags = item.get("tags")
    converted["tags"] = tags if isinstance(tags, list) else []
    converted["testcases"] = [
        {
            "input": testcase.get("input"),
            "expected_output": testcase.get("expected_output"),
            "is_sample": bool(testcase.get("is_sample", False)),
        }
        for testcase in testcases
    ]

    try:
        ProblemCreateRequest.model_validate(converted)
    except (AppError, ValidationError, TypeError, ValueError) as error:
        result.errors.append(f"Không qua validate của backend: {_validation_message(error)}")
        return result

    languages = supported_languages(parse_signature(signature))
    if len(languages) < 5:
        result.notes.append(
            "Chữ ký có kiểu any nên đề chỉ còn: " + ", ".join(languages)
            + ". Đổi sang kiểu cụ thể nếu muốn đủ 5 ngôn ngữ"
        )
    result.converted = converted
    return result


def _problem_items(payload: Any) -> list[Any]:
    if isinstance(payload, dict) and "problems" in payload:
        items = payload["problems"]
    elif isinstance(payload, list):
        items = payload
    elif isinstance(payload, dict):
        items = [payload]
    else:
        raise ValueError("File JSON phải là một problem, một mảng problem hoặc object có field problems")
    if not isinstance(items, list):
        raise ValueError("Field problems phải là mảng")
    return items


def convert_payload(payload: Any) -> list[ProblemReport]:
    return [convert_problem(index, item) for index, item in enumerate(_problem_items(payload), start=1)]


def render_report(source: str, reports: list[ProblemReport]) -> str:
    converted = [report for report in reports if report.converted is not None]
    skipped = [report for report in reports if report.converted is None]
    limited = [
        report for report in converted
        if any(note.startswith("Chữ ký có kiểu any") for note in report.notes)
    ]
    lines = [
        f"# Báo cáo chuyển đề: {source}",
        "",
        f"- Tổng số đề: {len(reports)}",
        f"- Chuyển được: {len(converted)} (trong đó {len(limited)} đề chỉ còn Python/JavaScript)",
        f"- Không chuyển được (cần xử lý tay): {len(skipped)}",
        "",
    ]
    if skipped:
        lines += ["## Không chuyển được", ""]
        for report in skipped:
            lines.append(f"- **{report.label}**: " + "; ".join(report.errors))
        lines.append("")
    if converted:
        lines += ["## Đã chuyển", ""]
        for report in converted:
            signature = report.converted["signature"]
            params = ", ".join(f"{param['name']}: {param['type']}" for param in signature["params"])
            lines.append(f"- **{report.label}**: `{signature['function_name']}({params}) -> {signature['return_type']}`")
            lines.extend(f"  - {note}" for note in report.notes)
        lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Đổi file JSON đề cũ sang format có signature")
    parser.add_argument("input", type=Path, help="File JSON đề theo format cũ")
    parser.add_argument("-o", "--output", type=Path, help="File JSON mới (mặc định <input>.v2.json)")
    parser.add_argument("--report", type=Path, help="File báo cáo Markdown (mặc định <output>.report.md)")
    args = parser.parse_args(argv)

    output = args.output or args.input.with_suffix(".v2.json")
    report_path = args.report or output.with_suffix(".report.md")
    if output.resolve() == args.input.resolve():
        print("File ra không được trùng file vào", file=sys.stderr)
        return 2
    try:
        payload = json.loads(args.input.read_text(encoding="utf-8-sig"))
        reports = convert_payload(payload)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        print(f"Không đọc được {args.input}: {error}", file=sys.stderr)
        return 2

    problems = [report.converted for report in reports if report.converted is not None]
    output.write_text(json.dumps({"problems": problems}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report_path.write_text(render_report(args.input.name, reports), encoding="utf-8")

    skipped = len(reports) - len(problems)
    print(f"Đã chuyển {len(problems)}/{len(reports)} đề ⇒ {output}")
    print(f"Báo cáo ⇒ {report_path}")
    if skipped:
        print(f"{skipped} đề không chuyển được, xem phần 'Không chuyển được' trong báo cáo")
    return 1 if skipped else 0


if __name__ == "__main__":
    sys.exit(main())
