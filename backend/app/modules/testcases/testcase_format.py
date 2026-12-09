"""Serialize JSON function arguments in the existing text testcase columns."""
import json
from typing import Any

from app.core.exceptions import InvalidFormatError
from app.modules.submissions.judge0.signature import Signature, validate_testcase

# Mọi testcase đều là mảng đối số JSON + giá trị kết quả JSON. Hai hằng số này vẫn có trong
# response và file export (api-design-testcase.md) dù DB không còn cột lưu chúng.
JSON_ARGUMENTS = "json_args"
JSON_VALUE = "json"


def encode_json(value: Any) -> str:
    try:
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError) as error:
        raise InvalidFormatError("Testcase phải chứa giá trị JSON hợp lệ") from error


def decode_testcase_value(value: str) -> Any:
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        # Dữ liệu JSON format hỏng vẫn có thể được xem và sửa qua API.
        return value


def testcase_to_storage(item: dict[str, Any]) -> dict[str, Any]:
    """Testcase JSON (mảng đối số + giá trị kết quả) sang dạng lưu ở cột text.

    Chế độ stdin/stdout đã bị bỏ: request gửi ``input_type``/``expected_output_type`` khác
    ``json_args``/``json`` bị từ chối.
    """
    input_type = item.get("input_type") or JSON_ARGUMENTS
    output_type = item.get("expected_output_type") or JSON_VALUE
    if (input_type, output_type) != (JSON_ARGUMENTS, JSON_VALUE):
        raise InvalidFormatError(
            "Chỉ hỗ trợ testcase JSON (input_type=json_args, expected_output_type=json);"
            " chế độ stdin/stdout đã bị bỏ"
        )
    if not isinstance(item["input"], list):
        raise InvalidFormatError("Testcase JSON phải có input là mảng các đối số của hàm")
    return {
        "input": encode_json(item["input"]),
        "expected_output": encode_json(item["expected_output"]),
        "is_sample": item.get("is_sample", False),
    }


def signature_testcase_to_storage(
    item: dict[str, Any], signature: Signature, label: str = "Testcase",
) -> dict[str, Any]:
    """Kiểm tra testcase theo chữ ký (số đối số, kiểu từng đối số, kiểu kết quả) rồi chuyển
    sang dạng lưu. ``label`` đứng đầu thông báo lỗi, vd ``"Testcase #3"``."""
    stored = testcase_to_storage(item)
    validate_testcase(signature, item["input"], item["expected_output"], label)
    return stored


def testcase_to_api_values(testcase: Any) -> dict[str, Any]:
    return {
        "input": decode_testcase_value(testcase.input),
        "expected_output": decode_testcase_value(testcase.expected_output),
        "input_type": JSON_ARGUMENTS,
        "expected_output_type": JSON_VALUE,
    }
