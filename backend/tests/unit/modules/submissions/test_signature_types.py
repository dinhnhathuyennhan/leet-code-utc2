"""Hệ kiểu chữ ký hàm: parse chữ ký, ngôn ngữ hỗ trợ, kiểm tra testcase theo kiểu."""
import pytest

from app.core.exceptions import InvalidFormatError
from app.modules.submissions.judge0.signature import (
    TypeSpec,
    parse_signature,
    parse_type,
    supported_languages,
    validate_testcase,
    validate_value,
)


def sig(params=(), return_type="int", name="solve"):
    return {
        "function_name": name,
        "params": [{"name": n, "type": t} for n, t in params],
        "return_type": return_type,
    }


# ---------- parse_type ----------

@pytest.mark.parametrize("text, expected", [
    ("int", TypeSpec("int", 0)),
    ("long", TypeSpec("long", 0)),
    ("double[]", TypeSpec("double", 1)),
    ("string[][]", TypeSpec("string", 2)),
    ("char []", TypeSpec("char", 1)),
    ("any[]", TypeSpec("any", 1)),
])
def test_parse_type_accepts_supported_types(text, expected):
    assert parse_type(text, "f") == expected


@pytest.mark.parametrize("text", ["int[][][]", "float", "Int", "vector<int>", "int[", "", "list", 5, None])
def test_parse_type_rejects_unsupported(text):
    with pytest.raises(InvalidFormatError):
        parse_type(text, "f")


def test_void_only_allowed_for_return_type():
    assert parse_type("void", "f", allow_void=True) is None
    with pytest.raises(InvalidFormatError, match="void"):
        parse_type("void", "f")


# ---------- parse_signature ----------

def test_parse_signature_normalizes_and_round_trips():
    raw = sig([("nums", "int [ ]"), ("target", "int")], "int[]", name=" twoSum ")
    parsed = parse_signature(raw)
    assert parsed.function_name == "twoSum"
    assert parsed.to_dict() == {
        "function_name": "twoSum",
        "params": [{"name": "nums", "type": "int[]"}, {"name": "target", "type": "int"}],
        "return_type": "int[]",
    }
    assert parse_signature(parsed.to_dict()) == parsed


def test_parse_signature_allows_no_params_and_void():
    parsed = parse_signature(sig([], "void"))
    assert parsed.params == () and parsed.return_type is None
    assert parsed.to_dict()["return_type"] == "void"


@pytest.mark.parametrize("name", [
    "class", "def", "function", "int", "boolean", "abstract", "var", "let", "None", "null",
    "main", "Main", "Solution", "1abc", "has space", "tên", "__cham_x", "_", "sqrt", "free",
    "a" * 101,
])
def test_parse_signature_rejects_bad_function_names(name):
    with pytest.raises(InvalidFormatError):
        parse_signature(sig(name=name))


@pytest.mark.parametrize("params, message", [
    ([("nums", "int"), ("nums", "int")], "trùng"),
    ([("solve", "int")], "function_name"),
    ([("numsSize", "int")], "Size"),
    ([("returnSize", "int")], "Size"),
    ([("self", "int")], "hệ thống"),
    ([("string", "int")], "hệ thống"),
    ([("x", "map<int,int>")], "không được hỗ trợ"),
    ([("x", "void")], "void"),
])
def test_parse_signature_rejects_bad_params(params, message):
    with pytest.raises(InvalidFormatError, match=message):
        parse_signature(sig(params))


def test_parse_signature_rejects_too_many_params_and_bad_shapes():
    with pytest.raises(InvalidFormatError, match="tối đa"):
        parse_signature(sig([(f"p{i}", "int") for i in range(11)]))
    with pytest.raises(InvalidFormatError):
        parse_signature("twoSum")
    with pytest.raises(InvalidFormatError, match="không hỗ trợ"):
        parse_signature({**sig(), "extra": 1})
    with pytest.raises(InvalidFormatError, match="return_type"):
        parse_signature({"function_name": "f", "params": []})
    with pytest.raises(InvalidFormatError):
        parse_signature({"function_name": "f", "params": [["x", "int"]], "return_type": "int"})


def test_error_message_points_to_field():
    with pytest.raises(InvalidFormatError, match=r"signature\.params\[1\]\.type"):
        parse_signature(sig([("a", "int"), ("b", "int[][][]")]))


# ---------- supported_languages ----------

def test_basic_types_support_all_five_languages():
    parsed = parse_signature(sig([("a", "int[][]"), ("s", "string"), ("c", "char[]")], "double[]"))
    assert supported_languages(parsed) == ["python", "javascript", "c", "cpp", "java"]


@pytest.mark.parametrize("params, return_type", [
    ([("d", "any")], "bool"),
    ([("xs", "int[]")], "any[]"),
    ([("m", "any[][]")], "void"),
])
def test_any_limits_languages_to_python_and_javascript(params, return_type):
    assert supported_languages(parse_signature(sig(params, return_type))) == ["python", "javascript"]


# ---------- validate_value ----------

@pytest.mark.parametrize("type_text, value", [
    ("int", 0), ("int", -(2**31)), ("int", 2**31 - 1),
    ("long", 2**53), ("long", -(2**53)),
    ("double", 1), ("double", -2.5), ("double", 0.0),
    ("bool", True), ("bool", False),
    ("char", "a"), ("char", " "),
    ("string", ""), ("string", "xin chào 😀"),
    ("int[]", []), ("int[][]", [[], [1, 2], [3]]),
    ("string[]", ["a", "b"]), ("char[][]", [["a", "."], ["#", "b"]]),
    ("any", {"a": [1, None]}), ("any", None), ("any[]", [1, "a", None]),
])
def test_validate_value_accepts(type_text, value):
    validate_value(value, parse_type(type_text, "t"), "x")


@pytest.mark.parametrize("type_text, value", [
    ("int", 2**31), ("int", 1.0), ("int", True), ("int", "5"), ("int", None),
    ("long", 2**53 + 1), ("long", 1.5),
    ("double", True), ("double", "1.0"), ("double", None),
    ("bool", 1), ("bool", "true"),
    ("char", ""), ("char", "ab"), ("char", "é"), ("char", 65),
    ("string", 5), ("string", None), ("string", "a\x00b"),
    ("int[]", 5), ("int[]", [1, "2"]), ("int[]", None),
    ("int[][]", [1, 2]), ("int[][]", [[1], 2]),
])
def test_validate_value_rejects(type_text, value):
    with pytest.raises(InvalidFormatError):
        validate_value(value, parse_type(type_text, "t"), "x")


def test_void_expects_null():
    validate_value(None, None, "x")
    with pytest.raises(InvalidFormatError, match="null"):
        validate_value(0, None, "x")


# ---------- validate_testcase ----------

TWO_SUM = parse_signature(sig([("nums", "int[]"), ("target", "int")], "int[]", name="twoSum"))


def test_validate_testcase_accepts_valid_case():
    validate_testcase(TWO_SUM, [[2, 7, 11, 15], 9], [0, 1], "Testcase #1")


def test_validate_testcase_reports_argument_count():
    with pytest.raises(InvalidFormatError, match=r"Testcase #2: input cần 2 đối số.*nhận 1"):
        validate_testcase(TWO_SUM, [[1, 2]], [0, 1], "Testcase #2")
    with pytest.raises(InvalidFormatError, match="mảng"):
        validate_testcase(TWO_SUM, "[1,2] 3", [0, 1], "Testcase #2")


def test_validate_testcase_reports_exact_position():
    with pytest.raises(InvalidFormatError, match=r'Testcase #4, tham số target: cần int.*nhận "5"'):
        validate_testcase(TWO_SUM, [[1, 2], "5"], [0, 1], "Testcase #4")
    with pytest.raises(InvalidFormatError, match=r"Testcase #4, tham số nums\[1\]: cần int"):
        validate_testcase(TWO_SUM, [[1, 2.5], 3], [0, 1], "Testcase #4")
    with pytest.raises(InvalidFormatError, match=r"Testcase #4, expected_output\[0\]"):
        validate_testcase(TWO_SUM, [[1, 2], 3], ["0", 1], "Testcase #4")


# ---------- hàm void: kết quả là tham số đầu tiên sau khi gọi (như LeetCode) ----------

def test_result_type_is_return_type_when_not_void():
    parsed = parse_signature(sig([("nums", "int[]")], "string"))
    assert parsed.result_type == parse_type("string", "t")


def test_result_type_of_void_is_first_param():
    parsed = parse_signature(sig([("grid", "char[][]"), ("k", "int")], "void"))
    assert parsed.result_type == parse_type("char[][]", "t")


def test_result_type_of_void_without_params_is_none():
    assert parse_signature(sig([], "void")).result_type is None


def test_validate_testcase_void_checks_expected_against_first_param():
    signature = parse_signature(sig([("s", "char[]")], "void", name="reverseString"))
    validate_testcase(signature, [["h", "i"]], ["i", "h"], "Testcase #1")
    with pytest.raises(InvalidFormatError, match="expected_output"):
        validate_testcase(signature, [["h", "i"]], None, "Testcase #1")
    with pytest.raises(InvalidFormatError, match="expected_output"):
        validate_testcase(signature, [["h", "i"]], "ih", "Testcase #1")


def test_validate_testcase_void_without_params_expects_null():
    signature = parse_signature(sig([], "void"))
    validate_testcase(signature, [], None, "Testcase #1")
    with pytest.raises(InvalidFormatError, match="null"):
        validate_testcase(signature, [], 0, "Testcase #1")
