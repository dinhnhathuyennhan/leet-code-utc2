from datetime import datetime, timedelta
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.core import config
from app.core.exceptions import EmptyFieldError, InvalidFormatError
from app.core.utils.datetime_utils import require_offset
from app.modules.submissions.judge0.schemas import CodeRequest
from app.modules.tags.schemas import TagResponse

MAX_DURATION_MINUTES = 600
MAX_ATTEMPTS = 20
MAX_DRAFT_ITEMS = 50

# Lý do kết thúc lượt mà client được gửi; "server_expired" chỉ server ghi
ClientEndReason = Literal["manual", "timeout", "fullscreen_exit", "tab_hidden", "window_blur", "page_leave"]


def _clean_title(value: str | None) -> str | None:
    if value is None:
        return None
    if not value.strip():
        raise EmptyFieldError("title không được để trống")
    return value.strip()


def assert_valid_window(open_at: datetime, close_at: datetime, duration_minutes: int) -> None:
    """Giờ mở trước giờ đóng và khung giờ đủ dài cho một lượt làm trọn thời lượng."""
    if open_at >= close_at:
        raise InvalidFormatError("open_at phải trước close_at")
    if timedelta(minutes=duration_minutes) > close_at - open_at:
        raise InvalidFormatError("Thời lượng làm bài không được dài hơn khung giờ mở đề")


class ExamCreateRequest(BaseModel):
    title: str = Field(..., max_length=255)
    description: str | None = Field(default=None, max_length=10000)
    duration_minutes: int = Field(..., ge=1, le=MAX_DURATION_MINUTES)
    open_at: datetime
    close_at: datetime
    max_attempts: int = Field(default=1, ge=1, le=MAX_ATTEMPTS)

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: str) -> str:
        return _clean_title(v)

    @field_validator("open_at", "close_at")
    @classmethod
    def validate_datetime(cls, v: datetime, info) -> datetime:
        return require_offset(v, info.field_name)

    @model_validator(mode="after")
    def validate_window(self) -> "ExamCreateRequest":
        assert_valid_window(self.open_at, self.close_at, self.duration_minutes)
        return self


class ExamUpdateRequest(BaseModel):
    """PATCH: field không gửi hoặc null thì giữ nguyên (riêng description gửi null là xoá)."""

    title: str | None = Field(default=None, max_length=255)
    description: str | None = Field(default=None, max_length=10000)
    duration_minutes: int | None = Field(default=None, ge=1, le=MAX_DURATION_MINUTES)
    open_at: datetime | None = None
    close_at: datetime | None = None
    max_attempts: int | None = Field(default=None, ge=1, le=MAX_ATTEMPTS)

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: str | None) -> str | None:
        return _clean_title(v)

    @field_validator("open_at", "close_at")
    @classmethod
    def validate_datetime(cls, v: datetime | None, info) -> datetime | None:
        return None if v is None else require_offset(v, info.field_name)


class ExamProblemAttachRequest(BaseModel):
    problem_ids: list[int] = Field(..., min_length=1, max_length=MAX_DRAFT_ITEMS)


class ExamAllowanceRequest(BaseModel):
    """Số lượt cộng thêm vào tổng hiện tại của sinh viên."""

    additional_attempts: int = Field(..., ge=1, le=MAX_ATTEMPTS)


class ExamProblemSummary(BaseModel):
    id: int
    code: str | None
    title: str
    level: str
    total_number_testcase: int
    tags: list[TagResponse] = Field(default_factory=list)


class ExamResponse(BaseModel):
    exam_id: int
    course_id: str
    title: str
    description: str | None
    duration_minutes: int
    open_at: datetime
    close_at: datetime
    max_attempts: int
    # upcoming / open / closed theo open_at, close_at
    status: str
    problem_count: int
    # Số lượt đã bắt đầu (mọi sinh viên); > 0 thì không sửa được danh sách bài
    attempt_count: int = 0
    problems: list[ExamProblemSummary] = Field(default_factory=list)


class AttemptSummary(BaseModel):
    attempt_id: int
    attempt_no: int
    started_at: datetime
    deadline_at: datetime
    submitted_at: datetime | None
    status: str
    end_reason: str | None
    score: float | None = None
    # Còn bài của lượt đang chờ chấm
    grading: bool = False


class StudentExamResponse(BaseModel):
    exam_id: int
    course_id: str
    title: str
    description: str | None
    duration_minutes: int
    open_at: datetime
    close_at: datetime
    status: str
    problem_count: int
    attempts_allowed: int
    attempts_used: int
    best_score: float | None
    attempts: list[AttemptSummary] = Field(default_factory=list)
    # Giờ server lúc trả lời, để client tính thời gian còn lại mà không phụ thuộc giờ máy
    server_now: datetime


class ExamSampleResponse(BaseModel):
    input: Any
    expected_output: Any


class ExamProblemForStudent(BaseModel):
    """Đề trong lúc thi: không có hint, chỉ testcase mẫu."""

    id: int
    code: str | None
    title: str
    description: str
    constraints: str
    level: str
    time_limit_seconds: int
    tags: list[TagResponse] = Field(default_factory=list)
    samples: list[ExamSampleResponse]
    starter_codes: dict[str, str]
    supported_languages: list[str]


class AttemptStartResponse(BaseModel):
    attempt: AttemptSummary
    server_now: datetime
    problems: list[ExamProblemForStudent]
    # Lượt dở trước đó vừa bị chốt (trang cũ bị đóng mà chưa kịp nộp)
    closed_previous_attempt: bool = False


class DraftItem(BaseModel):
    problem_id: int
    language: str
    # Cho phép rỗng: sinh viên chưa gõ gì; bài rỗng không được nộp
    code: str = ""

    @field_validator("language")
    @classmethod
    def validate_language(cls, v: str) -> str:
        language = v.strip()
        if language not in config.LANGUAGES:
            supported = ", ".join(config.LANGUAGES)
            raise InvalidFormatError(f"language không được hỗ trợ, chọn một trong: {supported}")
        return language

    @field_validator("code")
    @classmethod
    def validate_code(cls, v: str) -> str:
        if len(v.encode("utf-8")) > config.MAX_CODE_BYTES:
            raise InvalidFormatError(f"Code vượt quá {config.MAX_CODE_BYTES // 1024}KB")
        return v


class DraftSaveRequest(BaseModel):
    items: list[DraftItem] = Field(..., max_length=MAX_DRAFT_ITEMS)


class SubmitItem(BaseModel):
    """Code gửi kèm khi nộp bài. Không validate chặt như ``DraftItem``: mục sai (ngôn ngữ lạ,
    code quá dài) bị service bỏ qua để không chặn việc chốt lượt, nhất là khi nộp tự động."""

    problem_id: int
    language: str
    code: str = ""


class AttemptSubmitRequest(BaseModel):
    reason: ClientEndReason = "manual"
    items: list[SubmitItem] | None = Field(default=None, max_length=MAX_DRAFT_ITEMS)


class ExamRunRequest(CodeRequest):
    problem_id: int


class ProblemSubmitResponse(BaseModel):
    """Đã nhận bài nộp của một bài trong lượt; kết quả chấm xem ở ``/result``."""

    submission_id: int
    status: str
    # Phải chờ từng này giây (và chấm xong) mới được nộp lại bài này
    cooldown_seconds: int


class AttemptSubmission(BaseModel):
    """Một lần nộp của một bài trong lượt."""

    submission_id: int
    submitted_datetime: datetime
    language: str
    status: str
    passed_count: int
    score: float | None
    compile_output: str | None = None
    # Chỉ có trong response của giáo viên
    submitted_code: str | None = None


class AttemptProblemResult(BaseModel):
    """Kết quả một bài; các field của bài nộp là của lần nộp được tính điểm."""

    problem_id: int
    code: str | None
    title: str
    submitted: bool
    submission_id: int | None = None
    language: str | None = None
    status: str | None = None
    passed_count: int = 0
    total_testcases: int
    score: float | None = None
    compile_output: str | None = None
    # Chỉ có trong response của giáo viên
    submitted_code: str | None = None
    # Mọi lần nộp trong lượt, cũ trước mới sau
    submissions: list[AttemptSubmission] = Field(default_factory=list)


class AttemptResultResponse(BaseModel):
    exam_id: int
    attempt: AttemptSummary
    problems: list[AttemptProblemResult]


class ExamStudentRow(BaseModel):
    student_id: str
    student_code: str | None
    full_name: str
    class_id: str | None
    attempts_allowed: int
    extra_attempts: int
    best_score: float | None
    attempts: list[AttemptSummary]


class ExamAttemptsResponse(BaseModel):
    exam_id: int
    students: list[ExamStudentRow]


class TeacherAttemptDetailResponse(AttemptResultResponse):
    student_id: str
    student_code: str | None
    full_name: str
