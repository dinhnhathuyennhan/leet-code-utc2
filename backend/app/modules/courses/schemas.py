
from datetime import datetime

from pydantic import BaseModel, Field, field_validator, model_validator

from app.core.utils.datetime_utils import require_offset
from app.core.exceptions import EmptyFieldError, InvalidFormatError

# SỬA: Giữ riêng trạng thái đã nộp để phân biệt điểm 0 với bài chưa làm.
# Không thêm cột vào models.py; đây chỉ là contract tổng hợp cho màn hình bảng điểm.
class GradeScoreResponse(BaseModel):
    value: float | None
    submitted: bool = False
    manual_score: float | None = None
    is_overridden: bool = False
    feedback: str | None = None
    submission_id: int | None = None


class CourseGradeRowResponse(BaseModel):
    student_id: str                     # UUID của user (User.user_id)
    student_code: str | None = None     # MSSV (User.student_code)
    full_name: str
    class_id: str | None
    # Điểm tổng (grade_service.overall_score): TB các buổi có bài, gộp điểm kiểm tra theo
    # Course.exam_weight_percent khi trọng số > 0
    overall_score: float | None
    session_scores: dict[str, list[GradeScoreResponse]]
    # lesson_id -> điểm buổi (TB các bài, chưa nộp = 0); None nếu buổi chưa có bài
    session_totals: dict[str, float | None] = Field(default_factory=dict)
    # exam_id -> điểm bài kiểm tra (lượt cao nhất); None nếu chưa có lượt nào đã nộp
    exam_scores: dict[str, float | None] = Field(default_factory=dict)
    # TB các bài kiểm tra (chưa làm = 0); None nếu khoá chưa có bài kiểm tra nào có bài
    exam_total: float | None = None


class CourseExamColumnResponse(BaseModel):
    """Cột bài kiểm tra trong bảng điểm."""

    id: int
    title: str


# ----- hằng số giới hạn độ dài (khớp với column max_length trong models.py) -----
COURSE_ID_MAX_LEN = 50
AVT_LINK_MAX_LEN = 2048
SHORT_STR_MAX_LEN = 255


def _required_str(value: str | None, field_name: str) -> str:
    """Chuẩn hoá trường string bắt buộc: trim và reject rỗng."""
    if value is None or not str(value).strip():
        raise EmptyFieldError(f"{field_name} không được để trống")
    return str(value).strip()


def _required_datetime(value: datetime | None, field_name: str) -> datetime:
    if value is None:
        raise EmptyFieldError(f"{field_name} không được để trống")
    return require_offset(value, field_name)


def _optional_datetime(value: datetime | None, field_name: str) -> datetime | None:
    return None if value is None else require_offset(value, field_name)


class CourseProblemResponse(BaseModel):
    id: int
    title: str
    report: str | None
    level: str
    start_datetime: datetime
    end_datetime: datetime
    total_number_testcase: int


class CourseLessonResponse(BaseModel):
    id: int
    order: int
    title: str
    status: str
    opens_at: datetime | None
    deadline: datetime
    problems: list[CourseProblemResponse]
    participant_count: int | None



class StudentEnrollmentResponse(BaseModel):
    """Response cho `GET /students/{student_id}/enrollments` (Lỗi 8).

    Trả về thông tin enrollment kèm thông tin lớp tương ứng,
    để client hiển thị "Sinh viên X đã đăng ký lớp Y".
    """

    enrollment_id: int
    course_id: str
    course_name: str
    term: str
    start_date: datetime
    end_date: datetime
    total_number_student: int


class StudentDashboardResponse(BaseModel):
    """Response cho `GET /students/{student_id}/dashboard`.

    Trả về các thống kê tổng quan của sinh viên để hiển thị trang
    "Tổng quan" (Student Dashboard).

    - ``total_classes``: số lớp đang học (đã enroll).
    - ``completed_problems``: số bài tập đã nộp và đạt (status = "accepted").
    - ``total_problems``: tổng số bài tập của tất cả các lớp đang học.
    - ``average_score``: điểm trung bình (0-10) trên các bài đã nộp; mỗi bài lấy điểm như bảng
      điểm (điểm tay ưu tiên, sau đó passed_count / total_number_testcase cao nhất), cùng phạm
      vi khoá học với ``total_problems``. Trả về ``None`` nếu chưa có bài nào có điểm.
    - ``due_this_week``: số bài đang mở, hạn nộp trong 7 ngày tới (tính cả hôm nay)
      mà sinh viên chưa nộp đạt.
    - ``courses``: danh sách các lớp đang học (kèm thông tin cơ bản) để FE dựng grid card.
    """

    total_classes: int
    completed_problems: int
    total_problems: int
    average_score: float | None
    due_this_week: int = 0
    courses: list["CourseResponse"]

class CourseResponse(BaseModel):
    """Response chuẩn cho mọi endpoint thuộc module Course (cùng shape với `POST /courses`)."""

    course_id: str
    course_name: str
    term: str
    start_date: datetime
    end_date: datetime
    avt_link: str | None
    created_by: str
    # Tên hiển thị của người tạo lớp; `created_by` là UUID nên không dùng để hiển thị.
    teacher_name: str | None = None
    total_number_student: int
    # Trọng số (%) điểm kiểm tra trong điểm tổng
    exam_weight_percent: int = 0
    sessions: list[CourseLessonResponse] = Field(default_factory=list)
    # Các bài kiểm tra có bài, theo thứ tự cột trong bảng điểm
    exams: list[CourseExamColumnResponse] = Field(default_factory=list)
    grades: list[CourseGradeRowResponse] = Field(default_factory=list)


class CourseTermsResponse(BaseModel):
    academic_years: list[str]
    semesters: list[int]


class CreateCourseRequest(BaseModel):
    """Body cho `POST /courses` — tạo lớp học mới.

    `created_by` và `total_number_student` KHÔNG nhận từ client (server tự set).
    """

    course_id: str = Field(..., min_length=1, max_length=COURSE_ID_MAX_LEN)
    course_name: str = Field(..., min_length=1, max_length=SHORT_STR_MAX_LEN)
    term: str = Field(..., min_length=1, max_length=SHORT_STR_MAX_LEN)
    start_date: datetime
    end_date: datetime
    avt_link: str | None = Field(default=None, max_length=AVT_LINK_MAX_LEN)

    @field_validator("course_id", "course_name", "term")
    @classmethod
    def validate_required_str(cls, v: str | None, info) -> str:
        return _required_str(v, info.field_name)

    @field_validator("start_date", "end_date")
    @classmethod
    def validate_required_datetime(cls, v: datetime | None, info) -> datetime:
        return _required_datetime(v, info.field_name)

    @model_validator(mode="after")
    def validate_date_range(self) -> "CreateCourseRequest":
        if self.start_date >= self.end_date:
            raise InvalidFormatError("start_date phải trước end_date")
        return self


class UpdateCourseRequest(BaseModel):
    """Body cho `PATCH /courses/{course_id}` — partial update (field null bị bỏ qua)."""

    course_name: str | None = Field(default=None, max_length=SHORT_STR_MAX_LEN)
    term: str | None = Field(default=None, max_length=SHORT_STR_MAX_LEN)
    start_date: datetime | None = None
    end_date: datetime | None = None
    avt_link: str | None = Field(default=None, max_length=AVT_LINK_MAX_LEN)
    exam_weight_percent: int | None = Field(default=None, ge=0, le=100)

    @field_validator("course_name", "term")
    @classmethod
    def validate_optional_str(cls, v: str | None, info) -> str | None:
        if v is None:
            return None
        if not v.strip():
            raise EmptyFieldError(f"{info.field_name} không được để trống")
        return v.strip()

    @field_validator("start_date", "end_date")
    @classmethod
    def validate_optional_datetime(cls, v: datetime | None, info) -> datetime | None:
        return _optional_datetime(v, info.field_name)

    @model_validator(mode="after")
    def validate_date_range(self) -> "UpdateCourseRequest":
        if (
            self.start_date is not None
            and self.end_date is not None
            and self.start_date >= self.end_date
        ):
            raise InvalidFormatError("start_date phải trước end_date")
        return self
