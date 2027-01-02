import json
import re
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.core.exceptions import EmptyFieldError, InvalidFormatError
from app.core.utils.datetime_utils import require_offset
from app.modules.submissions.judge0.signature import Signature, parse_signature, validate_testcase
from app.modules.tags.schemas import MAX_TAGS_PER_PROBLEM, TagResponse

MIN_SAMPLE_TESTCASES = 3
MIN_HIDDEN_TESTCASES = 5
MIN_PROBLEM_TESTCASES = 10
MAX_PROBLEM_TESTCASES = 50
# Field của chế độ chấm cũ: starter code giờ sinh từ signature, tên hàm nằm trong signature.
LEGACY_PROBLEM_FIELDS = ("function_name", "starter_code", "starter_codes")
_TAG_SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def validate_problem_schedule(start_datetime: datetime, end_datetime: datetime) -> None:
    if start_datetime >= end_datetime:
        raise InvalidFormatError("start_datetime phải trước end_datetime.")


def validate_datetime_offset(value: datetime, field_name: str) -> datetime:
    return require_offset(value, field_name)

def validate_json_value(value: Any) -> Any:
    try:
        json.dumps(value, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as error:
        raise InvalidFormatError("Testcase phải chứa giá trị JSON hợp lệ") from error
    return value


def validate_testcase_coverage(testcases: list[Any]) -> list[Any]:
    if len(testcases) < MIN_PROBLEM_TESTCASES:
        raise InvalidFormatError(
            f"Problem cần ít nhất {MIN_PROBLEM_TESTCASES} testcase tổng cộng"
        )
    if len(testcases) > MAX_PROBLEM_TESTCASES:
        raise InvalidFormatError(
            f"Problem chỉ được có tối đa {MAX_PROBLEM_TESTCASES} testcase"
        )
    sample_count = sum(
        bool(testcase.get("is_sample", False) if isinstance(testcase, dict) else testcase.is_sample)
        for testcase in testcases
    )
    hidden_count = len(testcases) - sample_count
    if sample_count < MIN_SAMPLE_TESTCASES:
        raise InvalidFormatError(
            f"Problem cần ít nhất {MIN_SAMPLE_TESTCASES} testcase mẫu (is_sample=true)"
        )
    if hidden_count < MIN_HIDDEN_TESTCASES:
        raise InvalidFormatError(
            f"Problem cần ít nhất {MIN_HIDDEN_TESTCASES} hidden testcase (is_sample=false)"
        )
    return testcases


def reject_legacy_problem_fields(data: Any) -> Any:
    """Gửi field cũ thì 422, để client không tưởng là đã lưu."""
    if isinstance(data, dict):
        legacy = [field for field in LEGACY_PROBLEM_FIELDS if field in data]
        if legacy:
            raise InvalidFormatError(
                f"Field {', '.join(legacy)} không còn được hỗ trợ: tên hàm và starter code"
                " được sinh từ signature"
            )
    return data


def normalize_signature(value: Any) -> dict:
    """Kiểm tra chữ ký và trả về dạng chuẩn hoá để lưu."""
    return parse_signature(value).to_dict()


def validate_tag_slugs(value: list[str]) -> list[str]:
    if len(value) > MAX_TAGS_PER_PROBLEM:
        raise InvalidFormatError(f"Mỗi bài tập có tối đa {MAX_TAGS_PER_PROBLEM} tag")
    slugs = []
    for slug in value:
        if not isinstance(slug, str) or not _TAG_SLUG.fullmatch(slug):
            raise InvalidFormatError(f"Tag không hợp lệ: {slug!r}")
        if slug in slugs:
            raise InvalidFormatError(f"Tag '{slug}' bị trùng")
        slugs.append(slug)
    return slugs


def validate_signature_testcases(testcases: list[Any], signature: Signature) -> None:
    """Từng testcase phải khớp chữ ký; lỗi có vị trí, vd ``Testcase #3, tham số target: ...``."""
    for index, testcase in enumerate(testcases, start=1):
        validate_json_value(testcase.input)
        validate_json_value(testcase.expected_output)
        validate_testcase(signature, testcase.input, testcase.expected_output, f"Testcase #{index}")


class ProblemTestcaseResponse(BaseModel):
    id: int
    input: Any
    expected_output: Any
    is_sample: bool
    input_type: str
    expected_output_type: str


# Contract chi tiết bài tập để nút "Xem chi tiết" mở được dữ liệu thật.
class ProblemDetailResponse(BaseModel):
    id: int
    lesson_id: int | None
    course_id: str | None
    code: str | None            # giá trị của Problem.report (mã tùy chọn)
    title: str
    # NULL chỉ với đề cũ tạo trước khi chuyển sang chữ ký (cần import lại)
    signature: dict | None = None
    function_name: str | None
    tags: list[TagResponse] = Field(default_factory=list)
    description: str
    constraints: str
    level: str
    hint: str | None
    complexity: str | None
    time_limit_seconds: int
    total_number_testcase: int
    start_datetime: datetime
    end_datetime: datetime
    # Starter code sinh từ signature; starter_code là bản Python, giữ cho client cũ.
    starter_code: str
    starter_codes: dict[str, str] = Field(default_factory=dict)
    # None với Sinh viên: số bài nộp chỉ dành cho Giáo viên/Admin.
    submitted_count: int | None = None
    testcases: list[ProblemTestcaseResponse]
    supported_languages: list[str] = Field(default_factory=list)
    # Trạng thái ở khu luyện tập; None với Sinh viên.
    practice_enabled: bool | None = None
    in_roadmap: bool | None = None


# Contract cập nhật nội dung bài tập theo đúng các thuộc tính đang có trong models.py.
# Không thêm trường điểm tối đa vì database hiện không có cột tương ứng.
class ProblemTestcaseUpdate(BaseModel):
    input: Any
    expected_output: Any
    is_sample: bool = False


class AdminTestcaseMutation(BaseModel):
    input: Any
    expected_output: Any
    is_sample: bool = False
    # Chỉ còn testcase JSON; hai field giữ để file/client cũ gửi kèm vẫn hợp lệ.
    input_type: Literal["json_args"] = "json_args"
    expected_output_type: Literal["json"] = "json"

    @model_validator(mode="after")
    def validate_format(self) -> "AdminTestcaseMutation":
        if not isinstance(self.input, list):
            raise ValueError("Input testcase JSON phải là mảng đối số")
        validate_json_value(self.input)
        validate_json_value(self.expected_output)
        return self


class ProblemCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    report: str | None = Field(default=None, max_length=255)
    signature: dict[str, Any]
    tags: list[str] = Field(default_factory=list)
    description: str
    constraints: str
    level: Literal["easy", "medium", "hard"]
    time_limit_seconds: int = Field(ge=1)
    start_datetime: datetime
    end_datetime: datetime
    hint: str | None = None
    complexity: str | None = None
    testcases: list[ProblemTestcaseUpdate] = Field(
        min_length=MIN_PROBLEM_TESTCASES, max_length=MAX_PROBLEM_TESTCASES
    )

    @model_validator(mode="before")
    @classmethod
    def reject_legacy_fields(cls, data: Any) -> Any:
        return reject_legacy_problem_fields(data)

    @field_validator("signature", mode="before")
    @classmethod
    def validate_signature(cls, value: Any) -> dict:
        return normalize_signature(value)

    @field_validator("tags")
    @classmethod
    def validate_tags(cls, value: list[str]) -> list[str]:
        return validate_tag_slugs(value)

    @property
    def function_name(self) -> str:
        return self.signature["function_name"]

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise EmptyFieldError("title không được để trống")
        return value

    @field_validator("report")
    @classmethod
    def normalize_report(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @field_validator("description", "constraints")
    @classmethod
    def validate_required_text(cls, value: str, info) -> str:
        value = value.strip()
        if not value:
            raise EmptyFieldError(f"{info.field_name} không được để trống")
        return value

    @field_validator("level", mode="before")
    @classmethod
    def validate_level(cls, value: object) -> object:
        if value not in ("easy", "medium", "hard"):
            raise InvalidFormatError("level chỉ được nhận một trong các giá trị: easy, medium, hard")
        return value

    @field_validator("start_datetime", "end_datetime")
    @classmethod
    def validate_local_schedule_datetime(cls, value: datetime, info) -> datetime:
        return validate_datetime_offset(value, info.field_name)

    @model_validator(mode="after")
    def validate_datetime_range(self) -> "ProblemCreateRequest":
        validate_problem_schedule(self.start_datetime, self.end_datetime)
        validate_signature_testcases(self.testcases, parse_signature(self.signature))
        validate_testcase_coverage(self.testcases)
        return self


class ProblemListItemResponse(BaseModel):
    id: int
    code: str | None
    title: str
    level: str
    lesson_id: int | None
    total_number_testcase: int
    tags: list[TagResponse] = Field(default_factory=list)
    supported_languages: list[str] = Field(default_factory=list)
    # Trạng thái ở khu luyện tập; None với Sinh viên.
    practice_enabled: bool | None = None
    in_roadmap: bool | None = None


class ProblemListResponse(BaseModel):
    items: list[ProblemListItemResponse]
    total: int
    page: int
    page_size: int


class ProblemImportItemResponse(BaseModel):
    id: int
    code: str | None = None
    title: str
    total_number_testcase: int


class ProblemImportResponse(BaseModel):
    created_count: int
    problems: list[ProblemImportItemResponse]


class ProblemImportIssueResponse(BaseModel):
    index: int | None = None
    code: str | None = None
    message: str


class ProblemImportPreviewResponse(BaseModel):
    valid: bool
    problem_count: int
    ready_problem_count: int
    testcase_count: int
    sample_testcase_count: int
    hidden_testcase_count: int
    issues: list[ProblemImportIssueResponse]



class ProblemUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    # Chữ ký mới; testcase (gửi kèm hoặc đang lưu) phải khớp chữ ký mới. Null: giữ nguyên.
    signature: dict[str, Any] | None = None
    # Thay toàn bộ tag; [] xoá hết tag; null: giữ nguyên.
    tags: list[str] | None = None
    description: str | None = None
    constraints: str | None = None
    level: str | None = None
    hint: str | None = None
    complexity: str | None = None
    report: str | None = Field(default=None, max_length=255)
    time_limit_seconds: int | None = Field(default=None, ge=1)
    start_datetime: datetime | None = None
    end_datetime: datetime | None = None
    testcases: list[ProblemTestcaseUpdate] | None = Field(
        default=None, min_length=MIN_PROBLEM_TESTCASES, max_length=MAX_PROBLEM_TESTCASES
    )
    # Cho phép luyện tập bài này; null: giữ nguyên.
    practice_enabled: bool | None = None

    @model_validator(mode="before")
    @classmethod
    def reject_legacy_fields(cls, data: Any) -> Any:
        return reject_legacy_problem_fields(data)

    @field_validator("signature", mode="before")
    @classmethod
    def validate_optional_signature(cls, value: Any) -> dict | None:
        return None if value is None else normalize_signature(value)

    @field_validator("tags")
    @classmethod
    def validate_optional_tags(cls, value: list[str] | None) -> list[str] | None:
        return None if value is None else validate_tag_slugs(value)

    @field_validator("title")
    @classmethod
    def validate_optional_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise EmptyFieldError("title không được để trống")
        return value

    @field_validator("report")
    @classmethod
    def normalize_optional_report(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @field_validator("description", "constraints")
    @classmethod
    def validate_optional_required_text(cls, value: str | None, info) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise EmptyFieldError(f"{info.field_name} không được để trống")
        return value

    @field_validator("level", mode="before")
    @classmethod
    def validate_optional_level(cls, value: object) -> object:
        if value is None:
            return None
        if value not in ("easy", "medium", "hard"):
            raise InvalidFormatError("level chỉ được nhận một trong các giá trị: easy, medium, hard")
        return value

    @field_validator("start_datetime", "end_datetime")
    @classmethod
    def validate_optional_local_schedule_datetime(cls, value: datetime | None, info) -> datetime | None:
        return None if value is None else validate_datetime_offset(value, info.field_name)

class ProblemBankUpdateRequest(ProblemUpdateRequest):
    """Update contract for a source problem that is not attached to a lesson."""
    pass


class SignaturePreviewRequest(BaseModel):
    signature: dict[str, Any]

    @field_validator("signature", mode="before")
    @classmethod
    def validate_signature(cls, value: Any) -> dict:
        return normalize_signature(value)


class SignaturePreviewResponse(BaseModel):
    supported_languages: list[str]
    starter_codes: dict[str, str]
