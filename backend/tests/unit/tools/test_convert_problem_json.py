"""tools/convert_problem_json.py: đổi file JSON đề cũ sang format có ``signature``.

File ra phải import được bằng đúng parser của backend (``parse_problem_import``).
"""
import json
from pathlib import Path
from typing import Any

import pytest

from app.modules.problems.importer import parse_problem_import
from tools.convert_problem_json import (
    _infer_from_values,
    _value_type,
    convert_payload,
    convert_problem,
    main,
)


def old_problem(
    *,
    function_name: str | None = "two_sum",
    python: str | None = (
        "class Solution:\n"
        "    def two_sum(self, nums: List[int], target: int) -> List[int]:\n"
        "        pass\n"
    ),
    cases: list[tuple[Any, Any]] | None = None,
    **overrides: Any,
) -> dict:
    """Đề theo format import cũ: function_name + starter_codes, không có signature/tags."""
    if cases is None:
        cases = [([[index, 9 - index], 9], [0, 1]) for index in range(10)]
    starter_codes = {"python": python, "javascript": "function two_sum(nums, target) {}"} if python else {}
    item = {
        "report": "ARR-001",
        "title": "Two Sum",
        "function_name": function_name,
        "description": "Tìm hai chỉ số.",
        "constraints": "2 <= n",
        "level": "easy",
        "time_limit_seconds": 1,
        "starter_codes": starter_codes,
        "start_datetime": "2026-01-01T00:00:00+07:00",
        "end_datetime": "2026-12-31T23:59:59+07:00",
        "hint": None,
        "complexity": None,
        "testcases": [
            {"input": args, "expected_output": expected, "is_sample": index < 3}
            for index, (args, expected) in enumerate(cases)
        ],
    }
    item.update(overrides)
    return item


def test_class_solution_starter_gives_signature_and_drops_legacy_fields() -> None:
    result = convert_problem(1, old_problem())

    assert result.errors == []
    assert result.converted["signature"] == {
        "function_name": "two_sum",
        "params": [{"name": "nums", "type": "int[]"}, {"name": "target", "type": "int"}],
        "return_type": "int[]",
    }
    assert result.converted["tags"] == []
    assert "function_name" not in result.converted
    assert "starter_codes" not in result.converted
    assert result.converted["report"] == "ARR-001"
    assert len(result.converted["testcases"]) == 10


def test_top_level_function_with_builtin_generics() -> None:
    item = old_problem(
        function_name="transpose",
        python="def transpose(matrix: list[list[int]]) -> list[list[int]]:\n    pass\n",
        cases=[([[[index, 1]]], [[index], [1]]) for index in range(10)],
    )

    result = convert_problem(1, item)

    assert result.converted["signature"]["params"] == [{"name": "matrix", "type": "int[][]"}]
    assert result.converted["signature"]["return_type"] == "int[][]"


def test_int_hint_becomes_long_when_testcase_exceeds_32_bit() -> None:
    item = old_problem(
        function_name="add",
        python="def add(a: int, b: int) -> int:\n    pass\n",
        cases=[([2**31 + index, 1], 2**31 + index + 1) for index in range(10)],
    )

    result = convert_problem(1, item)

    signature = result.converted["signature"]
    assert [param["type"] for param in signature["params"]] == ["long", "int"]
    assert signature["return_type"] == "long"
    assert any("vượt 32-bit" in note for note in result.notes)


def test_dict_hint_becomes_any_and_is_limited_to_python_javascript() -> None:
    item = old_problem(
        function_name="check_dict_case",
        python="from typing import Dict\ndef check_dict_case(d: Dict[str, str]) -> bool:\n    pass\n",
        cases=[([{"a": "x"}], True) for _ in range(10)],
    )

    result = convert_problem(1, item)

    assert result.converted["signature"]["params"] == [{"name": "d", "type": "any"}]
    assert result.converted["signature"]["return_type"] == "bool"
    assert any("python, javascript" in note for note in result.notes)


def test_without_python_starter_types_and_names_come_from_testcases() -> None:
    cases = [([[1, 2.5], [], "ab"], index % 2 == 0) for index in range(10)]
    item = old_problem(function_name="mix", python=None, cases=cases)

    result = convert_problem(1, item)

    signature = result.converted["signature"]
    assert signature["params"] == [
        {"name": "arg1", "type": "double[]"},
        {"name": "arg2", "type": "any[]"},
        {"name": "arg3", "type": "string"},
    ]
    assert signature["return_type"] == "bool"
    assert any("suy từ testcase" in note for note in result.notes)


def test_stdin_problem_is_reported_not_converted() -> None:
    item = old_problem(function_name=None, python=None, cases=[("1 2\n", "3\n")] * 10)

    result = convert_problem(1, item)

    assert result.converted is None
    assert "stdin/stdout" in result.errors[0]


def test_void_function_with_params_needs_manual_fix() -> None:
    item = old_problem(
        function_name="reverse",
        python="def reverse(nums: List[int]) -> None:\n    pass\n",
        cases=[([[1, 2]], None)] * 10,
    )

    result = convert_problem(1, item)

    assert result.converted is None
    assert "tham số đầu tiên" in result.errors[0]


def test_mismatched_argument_counts_are_reported() -> None:
    cases = [([1, 2], 3)] * 9 + [([1], 1)]
    result = convert_problem(1, old_problem(function_name="f", python=None, cases=cases))

    assert result.converted is None
    assert "số đối số khác nhau" in result.errors[0]


def test_hint_that_contradicts_testcases_fails_backend_validation() -> None:
    item = old_problem(
        function_name="f",
        python="def f(x: int) -> int:\n    pass\n",
        cases=[(["5"], 5)] * 10,
    )

    result = convert_problem(1, item)

    assert result.converted is None
    assert "Không qua validate" in result.errors[0]
    assert "tham số x" in result.errors[0]


def test_python_param_count_must_match_testcases() -> None:
    item = old_problem(python="def two_sum(nums: List[int]) -> List[int]:\n    pass\n")

    result = convert_problem(1, item)

    assert result.converted is None
    assert "1 tham số" in result.errors[0]


def test_problem_that_already_has_signature_is_kept() -> None:
    item = old_problem()
    del item["function_name"], item["starter_codes"]
    item["signature"] = {"function_name": "two_sum", "params": [
        {"name": "nums", "type": "int[]"}, {"name": "target", "type": "int"}], "return_type": "int[]"}
    item["tags"] = ["array"]

    result = convert_problem(1, item)

    assert result.converted["signature"] == item["signature"]
    assert result.converted["tags"] == ["array"]


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (1, "int"),
        (2**40, "long"),
        (2**60, "any"),
        (1.5, "double"),
        (True, "bool"),
        ("x", "string"),
        (None, "any"),
        ({"a": 1}, "any"),
        ([], "?[]"),
        ([[1], []], "int[][]"),
        ([[], [1.5]], "double[][]"),
        ([1, 2.0], "double[]"),
        ([1, "a"], "any[]"),
        ([[[1]]], "any"),
    ],
)
def test_value_type(value: Any, expected: str) -> None:
    assert _value_type(value) == expected


def test_only_empty_arrays_give_any_elements() -> None:
    assert _infer_from_values([[], []]) == "any[]"
    assert _infer_from_values([[], [3]]) == "int[]"


def test_cli_writes_importable_file_and_report(tmp_path: Path, capsys) -> None:
    source = tmp_path / "old.json"
    source.write_text(json.dumps({"problems": [
        old_problem(),
        old_problem(function_name=None, python=None, cases=[("1\n", "1\n")] * 10, title="Stdin"),
    ]}, ensure_ascii=False), encoding="utf-8")
    output = tmp_path / "new.json"

    exit_code = main([str(source), "-o", str(output)])

    assert exit_code == 1  # có đề bị bỏ qua
    problems = parse_problem_import(output.name, output.read_bytes())
    assert [problem.title for problem in problems] == ["Two Sum"]
    report = (tmp_path / "new.report.md").read_text(encoding="utf-8")
    assert "Chuyển được: 1" in report
    assert "#2 ARR-001 Stdin" in report
    assert "`two_sum(nums: int[], target: int) -> int[]`" in report
    assert "Đã chuyển 1/2 đề" in capsys.readouterr().out


def test_cli_all_converted_exits_zero(tmp_path: Path) -> None:
    source = tmp_path / "old.json"
    source.write_text(json.dumps([old_problem()]), encoding="utf-8")

    assert main([str(source)]) == 0
    assert (tmp_path / "old.v2.json").exists()
    assert (tmp_path / "old.v2.report.md").exists()


def test_cli_rejects_unreadable_input_and_same_output(tmp_path: Path) -> None:
    broken = tmp_path / "broken.json"
    broken.write_text("{not json", encoding="utf-8")

    assert main([str(broken), "-o", str(tmp_path / "out.json")]) == 2
    assert main([str(broken), "-o", str(broken)]) == 2


def test_convert_payload_accepts_list_object_and_single_problem() -> None:
    assert len(convert_payload([old_problem()])) == 1
    assert len(convert_payload({"problems": [old_problem(), old_problem()]})) == 2
    assert len(convert_payload(old_problem())) == 1
    with pytest.raises(ValueError):
        convert_payload("text")
