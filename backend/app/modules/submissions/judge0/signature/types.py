"""Hệ kiểu chung của chữ ký hàm (signature) và kiểm tra testcase theo kiểu.

Một Problem lưu chữ ký không phụ thuộc ngôn ngữ, ví dụ::

    {"function_name": "twoSum",
     "params": [{"name": "nums", "type": "int[]"}, {"name": "target", "type": "int"}],
     "return_type": "int[]"}

Từ đó hệ thống sinh starter code và driver cho từng ngôn ngữ (giống LeetCode). Xem
docs/api-design-problem.md, mục "Chữ ký hàm".
"""
import json
import keyword
import math
import re
from dataclasses import dataclass
from typing import Any

from app.core.exceptions import InvalidFormatError

ALL_LANGUAGES = ("python", "javascript", "c", "cpp", "java")

SCALAR_TYPES = ("int", "long", "double", "bool", "char", "string", "any")
VOID = "void"
MAX_DIMS = 2
MAX_PARAMS = 10
MAX_FUNCTION_NAME_LENGTH = 100
MAX_PARAM_NAME_LENGTH = 50

INT_MIN, INT_MAX = -(2**31), 2**31 - 1
# number của JavaScript chỉ chính xác tới 2^53, nên long bị giới hạn để đề chạy đúng trên
# mọi ngôn ngữ.
LONG_LIMIT = 2**53

# Kiểu nào chỉ chạy được trên một số ngôn ngữ. Kiểu không có trong bảng: đủ 5 ngôn ngữ.
_TYPE_LANGUAGES: dict[str, tuple[str, ...]] = {
    "any": ("python", "javascript"),
}

_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_TYPE_PATTERN = re.compile(r"^(?P<base>[a-z]+)(?P<dims>(?:\[\])*)$")

# Từ khoá/tên dành riêng của Python, JavaScript, C, C++, Java mà không được dùng làm tên
# hàm hay tên tham số trong code sinh ra.
_RESERVED_WORDS = frozenset(keyword.kwlist) | frozenset({
    # C / C++
    "alignas", "alignof", "and", "and_eq", "asm", "auto", "bitand", "bitor", "bool", "break",
    "case", "catch", "char", "char8_t", "char16_t", "char32_t", "class", "compl", "concept",
    "const", "consteval", "constexpr", "constinit", "const_cast", "continue", "co_await",
    "co_return", "co_yield", "decltype", "default", "delete", "do", "double", "dynamic_cast",
    "else", "enum", "explicit", "export", "extern", "false", "float", "for", "friend", "goto",
    "if", "inline", "int", "long", "mutable", "namespace", "new", "noexcept", "not", "not_eq",
    "nullptr", "operator", "or", "or_eq", "private", "protected", "public", "register",
    "reinterpret_cast", "requires", "restrict", "return", "short", "signed", "sizeof", "static",
    "static_assert", "static_cast", "struct", "switch", "template", "this", "thread_local",
    "throw", "true", "try", "typedef", "typeid", "typename", "union", "unsigned", "using",
    "virtual", "void", "volatile", "wchar_t", "while", "xor", "xor_eq", "_Bool", "_Complex",
    "_Imaginary", "NULL",
    # Java
    "abstract", "assert", "boolean", "byte", "extends", "final", "finally", "implements",
    "import", "instanceof", "interface", "native", "package", "permits", "record", "sealed",
    "strictfp", "super", "synchronized", "throws", "transient", "var", "yield", "null", "_",
    # JavaScript
    "arguments", "await", "debugger", "eval", "function", "in", "let", "of", "typeof",
    "undefined", "with", "NaN", "Infinity",
})

# Tên kiểu/lớp mà code sinh ra dùng tới: đặt trùng sẽ làm hỏng starter hoặc driver.
_RESERVED_NAMES = frozenset({
    "main", "Main", "Solution", "self", "std", "string", "vector", "map", "set", "String",
    "List", "Integer", "Long", "Double", "Boolean", "Character", "Object", "Math", "System",
    "Arrays", "Any", "Optional", "printf", "returnSize", "returnColumnSizes",
})

# Hàm thư viện C có trong các header driver C nạp sẵn: hàm của sinh viên trùng tên sẽ lỗi
# biên dịch ở C (C không có class bọc ngoài như các ngôn ngữ khác).
_C_LIBRARY_NAMES = frozenset({
    "abs", "labs", "llabs", "div", "exit", "free", "malloc", "calloc", "realloc", "qsort",
    "bsearch", "rand", "srand", "atoi", "atol", "atoll", "atof", "strtol", "strtoll", "strtod",
    "strlen", "strcpy", "strncpy", "strcat", "strncat", "strcmp", "strncmp", "strchr", "strrchr",
    "strstr", "strtok", "strdup", "memcpy", "memset", "memmove", "memcmp", "memchr", "puts",
    "putchar", "getchar", "scanf", "sprintf", "snprintf", "fprintf", "sin", "cos", "tan", "asin",
    "acos", "atan", "atan2", "sinh", "cosh", "tanh", "sqrt", "cbrt", "pow", "exp", "exp2", "log",
    "log2", "log10", "floor", "ceil", "round", "lround", "trunc", "fabs", "fmax", "fmin", "fmod",
    "hypot", "remainder", "isnan", "isinf", "isalpha", "isdigit", "isalnum", "isspace",
    "isupper", "islower", "ispunct", "toupper", "tolower",
})


@dataclass(frozen=True)
class TypeSpec:
    """Một kiểu trong hệ kiểu: kiểu cơ sở + số chiều mảng (0, 1 hoặc 2)."""

    base: str
    dims: int = 0

    def __str__(self) -> str:
        return self.base + "[]" * self.dims

    @property
    def element(self) -> "TypeSpec":
        if self.dims == 0:
            raise ValueError("Kiểu vô hướng không có phần tử")
        return TypeSpec(self.base, self.dims - 1)

    @property
    def languages(self) -> tuple[str, ...]:
        return _TYPE_LANGUAGES.get(self.base, ALL_LANGUAGES)


@dataclass(frozen=True)
class Param:
    name: str
    type: TypeSpec


@dataclass(frozen=True)
class Signature:
    function_name: str
    params: tuple[Param, ...]
    # None = void
    return_type: TypeSpec | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "function_name": self.function_name,
            "params": [{"name": param.name, "type": str(param.type)} for param in self.params],
            "return_type": str(self.return_type) if self.return_type is not None else VOID,
        }

    @property
    def result_type(self) -> TypeSpec | None:
        """Kiểu của giá trị được so với expected_output.

        Giống LeetCode: hàm void là hàm sửa tại chỗ (vd reverseString, moveZeroes), kết quả
        so là giá trị tham số đầu tiên sau khi gọi. Hàm void không có tham số ⇒ null.
        """
        if self.return_type is not None:
            return self.return_type
        return self.params[0].type if self.params else None

    @property
    def types(self) -> list[TypeSpec]:
        types = [param.type for param in self.params]
        if self.return_type is not None:
            types.append(self.return_type)
        return types


def parse_type(text: Any, field: str, allow_void: bool = False) -> TypeSpec | None:
    """Chuỗi kiểu (vd ``"int[][]"``) ⇒ ``TypeSpec``; ``"void"`` ⇒ None nếu được phép."""
    if not isinstance(text, str):
        raise InvalidFormatError(f"{field}: kiểu phải là chuỗi, ví dụ \"int\" hoặc \"int[]\"")
    compact = text.replace(" ", "")
    if compact == VOID:
        if allow_void:
            return None
        raise InvalidFormatError(f"{field}: void chỉ dùng được cho kiểu trả về")
    match = _TYPE_PATTERN.fullmatch(compact)
    dims = len(match.group("dims")) // 2 if match else 0
    if match is None or match.group("base") not in SCALAR_TYPES or dims > MAX_DIMS:
        supported = ", ".join(SCALAR_TYPES)
        raise InvalidFormatError(
            f"{field}: kiểu \"{text}\" không được hỗ trợ. Kiểu hợp lệ: {supported}, "
            "kèm tối đa 2 chiều mảng (vd int[], string[][])"
        )
    return TypeSpec(match.group("base"), dims)


def _check_identifier(name: Any, field: str, max_length: int) -> str:
    if not isinstance(name, str) or not _IDENTIFIER.fullmatch(name.strip()):
        raise InvalidFormatError(
            f"{field} phải là identifier ASCII (chữ, số, dấu _, không bắt đầu bằng số)"
        )
    name = name.strip()
    if len(name) > max_length:
        raise InvalidFormatError(f"{field} tối đa {max_length} ký tự")
    if name in _RESERVED_WORDS:
        raise InvalidFormatError(
            f"{field} '{name}' là từ khoá của Python, JavaScript, C, C++ hoặc Java"
        )
    if name in _RESERVED_NAMES or name.startswith("__cham"):
        raise InvalidFormatError(f"{field} '{name}' trùng tên hệ thống dùng trong code sinh ra")
    return name


def parse_signature(raw: Any) -> Signature:
    """Kiểm tra và chuẩn hoá chữ ký; raise ``InvalidFormatError`` với vị trí lỗi cụ thể."""
    if not isinstance(raw, dict):
        raise InvalidFormatError("signature phải là object gồm function_name, params, return_type")
    unknown = set(raw) - {"function_name", "params", "return_type"}
    if unknown:
        raise InvalidFormatError(f"signature có field không hỗ trợ: {', '.join(sorted(unknown))}")
    function_name = _check_identifier(
        raw.get("function_name"), "signature.function_name", MAX_FUNCTION_NAME_LENGTH
    )
    if function_name in _C_LIBRARY_NAMES:
        raise InvalidFormatError(
            f"signature.function_name '{function_name}' trùng hàm thư viện C, hãy đặt tên khác "
            "(vd my_" + function_name + ")"
        )
    raw_params = raw.get("params", [])
    if not isinstance(raw_params, list):
        raise InvalidFormatError("signature.params phải là mảng")
    if len(raw_params) > MAX_PARAMS:
        raise InvalidFormatError(f"signature.params tối đa {MAX_PARAMS} tham số")
    params: list[Param] = []
    seen: set[str] = set()
    for index, raw_param in enumerate(raw_params):
        field = f"signature.params[{index}]"
        if not isinstance(raw_param, dict) or set(raw_param) - {"name", "type"}:
            raise InvalidFormatError(f"{field} phải là object {{\"name\", \"type\"}}")
        name = _check_identifier(raw_param.get("name"), f"{field}.name", MAX_PARAM_NAME_LENGTH)
        if name == function_name:
            raise InvalidFormatError(f"{field}.name không được trùng function_name")
        if name in seen:
            raise InvalidFormatError(f"{field}.name '{name}' bị trùng")
        if name.endswith("Size"):
            raise InvalidFormatError(
                f"{field}.name không được kết thúc bằng 'Size' (C dùng hậu tố này cho độ dài mảng)"
            )
        seen.add(name)
        params.append(Param(name, parse_type(raw_param.get("type"), f"{field}.type")))
    if "return_type" not in raw:
        raise InvalidFormatError("signature.return_type là bắt buộc (dùng \"void\" nếu không trả về)")
    return_type = parse_type(raw["return_type"], "signature.return_type", allow_void=True)
    signature = Signature(function_name, tuple(params), return_type)
    if not supported_languages(signature):
        raise InvalidFormatError("Chữ ký không chạy được trên ngôn ngữ nào")
    return signature


def supported_languages(signature: Signature) -> list[str]:
    """Ngôn ngữ biểu diễn được mọi kiểu trong chữ ký, theo thứ tự ``ALL_LANGUAGES``."""
    allowed = set(ALL_LANGUAGES)
    for type_spec in signature.types:
        allowed &= set(type_spec.languages)
    return [language for language in ALL_LANGUAGES if language in allowed]


def _preview(value: Any) -> str:
    text = json.dumps(value, ensure_ascii=False)
    return text if len(text) <= 60 else text[:57] + "..."


def _is_integer(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _type_error(path: str, type_spec: TypeSpec | str, value: Any, reason: str = "") -> InvalidFormatError:
    detail = f" ({reason})" if reason else ""
    return InvalidFormatError(f"{path}: cần {type_spec}{detail}, nhận {_preview(value)}")


def validate_value(value: Any, type_spec: TypeSpec | None, path: str) -> None:
    """Kiểm tra một giá trị JSON có đúng kiểu; ``type_spec`` None nghĩa là void (phải null)."""
    if type_spec is None:
        if value is not None:
            raise _type_error(path, "null", value, "hàm void không có tham số")
        return
    if type_spec.dims > 0:
        if not isinstance(value, list):
            raise _type_error(path, type_spec, value)
        for index, item in enumerate(value):
            validate_value(item, type_spec.element, f"{path}[{index}]")
        return
    base = type_spec.base
    if base == "any":
        try:
            json.dumps(value, allow_nan=False)
        except (TypeError, ValueError) as error:
            raise _type_error(path, type_spec, value, "phải là giá trị JSON") from error
        return
    if base == "int":
        if not _is_integer(value) or not INT_MIN <= value <= INT_MAX:
            raise _type_error(path, type_spec, value, "số nguyên 32-bit; số lớn hơn hãy dùng long")
    elif base == "long":
        if not _is_integer(value) or abs(value) > LONG_LIMIT:
            raise _type_error(path, type_spec, value, "số nguyên, |x| <= 2^53")
    elif base == "double":
        if isinstance(value, bool) or not isinstance(value, (int, float)) or (
            isinstance(value, float) and not math.isfinite(value)
        ):
            raise _type_error(path, type_spec, value)
        if isinstance(value, int) and abs(value) > LONG_LIMIT:
            raise _type_error(path, type_spec, value, "|x| <= 2^53")
    elif base == "bool":
        if not isinstance(value, bool):
            raise _type_error(path, type_spec, value)
    elif base == "char":
        if not isinstance(value, str) or len(value) != 1 or not 0 < ord(value) < 128:
            raise _type_error(path, type_spec, value, "chuỗi đúng 1 ký tự ASCII")
    elif base == "string":
        if not isinstance(value, str):
            raise _type_error(path, type_spec, value)
        if "\x00" in value:
            raise _type_error(path, type_spec, value, "không chứa ký tự NUL")


def validate_testcase(signature: Signature, input_value: Any, expected_output: Any, label: str) -> None:
    """Kiểm tra một testcase theo chữ ký. ``label`` vd ``"Testcase #3"``."""
    if not isinstance(input_value, list):
        raise InvalidFormatError(f"{label}: input phải là mảng đối số JSON")
    if len(input_value) != len(signature.params):
        raise InvalidFormatError(
            f"{label}: input cần {len(signature.params)} đối số theo chữ ký, nhận {len(input_value)}"
        )
    for param, value in zip(signature.params, input_value, strict=True):
        validate_value(value, param.type, f"{label}, tham số {param.name}")
    validate_value(expected_output, signature.result_type, f"{label}, expected_output")
