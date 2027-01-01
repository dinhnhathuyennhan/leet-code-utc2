"""Hợp đồng API của khu luyện tập (sinh viên) và trang quản lý lộ trình (Admin)."""

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator

from app.core.exceptions import EmptyFieldError, InvalidFormatError
from app.core.schemas import MAX_DB_INT, MIN_DB_INT
from app.modules.problems.schemas import ProblemTestcaseResponse
from app.modules.submissions.schemas import (
    StudentSubmissionTestcaseResponse,
    TestcaseResultResponse,
)
from app.modules.tags.schemas import TagResponse

StageStatus = Literal["locked", "unlocked", "passed"]
StageSection = Literal["practice", "apply", "challenge"]
PublishStatus = Literal["draft", "published"]


def _validate_title(value: str | None, info) -> str:
    title = (value or "").strip()
    if not title:
        raise EmptyFieldError(f"{info.field_name} không được để trống")
    return title


# ─── Sinh viên: lộ trình ──────────────────────────────────────────────────────


class RoadmapStageSummary(BaseModel):
    stage_id: int
    position: int
    title_vi: str
    title_en: str
    summary_vi: str
    summary_en: str
    status: StageStatus
    passed_via: str | None  # completed | skipped; None khi chưa qua
    required_total: int
    required_solved: int
    apply_solved: int


class RoadmapResponse(BaseModel):
    stages: list[RoadmapStageSummary]
    current_stage_id: int | None


class StageProblem(BaseModel):
    problem_id: int
    title: str
    level: str
    section: StageSection
    solved: bool
    tags: list[TagResponse]


class StageDetailResponse(RoadmapStageSummary):
    reading_vi: str
    reading_en: str
    problems: list[StageProblem]


# ─── Sinh viên: làm bài ───────────────────────────────────────────────────────


class PracticeProblemResponse(BaseModel):
    """Đề luyện tập. ``testcases`` chỉ gồm testcase mẫu."""

    id: int
    title: str
    description: str
    constraints: str
    level: str
    hint: str | None
    complexity: str | None  # None tới khi sinh viên đã giải
    time_limit_seconds: int
    total_number_testcase: int
    tags: list[TagResponse]
    starter_codes: dict[str, str]
    supported_languages: list[str]
    testcases: list[ProblemTestcaseResponse]
    stage_id: int | None
    solved: bool


class PracticeSubmissionItem(BaseModel):
    id: int
    problem_id: int
    problem_title: str
    language: str
    status: str
    passed_count: int
    total_testcases: int
    submitted_datetime: datetime


class PracticeSubmissionListResponse(BaseModel):
    items: list[PracticeSubmissionItem]
    total: int
    page: int
    page_size: int


class PracticeSubmissionDetailResponse(PracticeSubmissionItem):
    """Chi tiết bài nộp. ``testcases`` chỉ gồm testcase mẫu."""

    submitted_code: str
    compile_output: str | None
    testcases: list[StudentSubmissionTestcaseResponse]
    testcase_results: list[TestcaseResultResponse]
    # True: testcase của đề đã đổi sau khi nộp, chỉ còn tổng số đạt là đáng tin
    testcases_changed: bool


# ─── Sinh viên: bài hôm nay và lửa ────────────────────────────────────────────


DailySource = Literal["stage", "extra", "bank", "review"]
CalendarStatus = Literal["lit", "frozen", "pending", "none"]


class DailyProblemResponse(BaseModel):
    problem_id: int
    title: str
    level: str
    source: DailySource
    done: bool


class CalendarDay(BaseModel):
    day: date
    status: CalendarStatus


class StreakResponse(BaseModel):
    current: int
    longest: int
    freezes_left: int
    freezes_per_month: int
    lit_today: bool
    calendar: list[CalendarDay]  # đúng 30 ngày, cũ → mới, cuối là hôm nay
    waiting: Literal["grading", "failed"] | None  # có cả hai thì "grading"


class TodayResponse(BaseModel):
    date: date
    problem: DailyProblemResponse | None
    streak: StreakResponse


# ─── Admin: quản lý lộ trình ──────────────────────────────────────────────────


class StageCreateRequest(BaseModel):
    title_vi: str = Field(min_length=1, max_length=255)
    title_en: str = Field(min_length=1, max_length=255)
    summary_vi: str = ""
    summary_en: str = ""
    reading_vi: str = ""
    reading_en: str = ""

    @field_validator("title_vi", "title_en")
    @classmethod
    def validate_title(cls, value: str, info) -> str:
        return _validate_title(value, info)


class StageUpdateRequest(BaseModel):
    """Field không gửi thì giữ nguyên. Tiêu đề gửi ``null`` thì 422; các field còn lại gửi
    ``null`` cũng là giữ nguyên (cột trong DB là NOT NULL)."""

    title_vi: str | None = Field(default=None, min_length=1, max_length=255)
    title_en: str | None = Field(default=None, min_length=1, max_length=255)
    summary_vi: str | None = None
    summary_en: str | None = None
    reading_vi: str | None = None
    reading_en: str | None = None

    # Validator không chạy với giá trị mặc định, nên bỏ trống field vẫn hợp lệ.
    @field_validator("title_vi", "title_en")
    @classmethod
    def validate_title(cls, value: str | None, info) -> str:
        return _validate_title(value, info)


class StageItemInput(BaseModel):
    problem_id: int = Field(ge=MIN_DB_INT, le=MAX_DB_INT)
    section: StageSection


class StageItemsRequest(BaseModel):
    """Toàn bộ bài của chặng; thứ tự trong danh sách là ``position``."""

    items: list[StageItemInput]

    @field_validator("items")
    @classmethod
    def validate_unique_problems(cls, value: list[StageItemInput]) -> list[StageItemInput]:
        problem_ids = [item.problem_id for item in value]
        if len(set(problem_ids)) != len(problem_ids):
            raise InvalidFormatError("Mỗi bài tập chỉ được xuất hiện một lần trong chặng")
        return value


class StageReorderRequest(BaseModel):
    order: list[Annotated[int, Field(le=MAX_DB_INT)]]


class PublishIssue(BaseModel):
    """Lý do chặng chưa công bố được; giao diện tự dịch theo ``code``."""

    code: Literal[
        "MISSING_PRACTICE",
        "MISSING_APPLY",
        "MISSING_READING_VI",
        "MISSING_READING_EN",
        "PROBLEM_DISABLED",
        "PROBLEM_NO_TESTCASE",
    ]
    current: int | None = None
    required: int | None = None
    problem_id: int | None = None


class AdminStageItem(BaseModel):
    problem_id: int
    title: str
    level: str
    section: StageSection
    practice_enabled: bool
    total_number_testcase: int


class AdminStageResponse(BaseModel):
    stage_id: int
    position: int
    title_vi: str
    title_en: str
    summary_vi: str
    summary_en: str
    reading_vi: str
    reading_en: str
    status: PublishStatus
    items: list[AdminStageItem]
    publish_issues: list[PublishIssue]  # rỗng = công bố được


class StageHealth(BaseModel):
    stage_id: int
    title_vi: str
    title_en: str
    publish_issues: list[PublishIssue]


class RoadmapHealthResponse(BaseModel):
    stages: list[StageHealth]
    low_problem_students: int  # số sinh viên còn dưới 7 bài mới
    eligible_problems: int


class RejudgeResponse(BaseModel):
    queued: int
