import uuid
from datetime import date, datetime

from sqlalchemy import JSON, Index, UniqueConstraint, false, true
from sqlmodel import Field, Relationship, SQLModel

from app.core.utils.datetime_utils import UTCDateTime


# ==================== CLASS ====================
class Class(SQLModel, table=True):
    class_id: str = Field(primary_key=True, max_length=50)
    type: str
    course_number: int
    department: str

    students: list["User"] = Relationship(back_populates="class_")


# ==================== USER ====================
class User(SQLModel, table=True):
    user_id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    # MSSV (nếu có)
    student_code: str | None = Field(default=None, unique=True, index=True, max_length=20)
    full_name: str
    avt_link: str | None = Field(default=None, max_length=2048)
    email: str = Field(unique=True, index=True, max_length=255)
    hashed_password: str
    must_change_password: bool = Field(default=False)
    role_id: int  # 1: admin, 2: teacher, 3: student (tùy quy ước của bạn)
    token_version: int = Field(default=0)
    is_active: bool = Field(default=True, sa_column_kwargs={"server_default": true()})
    # Người đã khoá tài khoản (NULL khi đang hoạt động). Dùng để chặn Giáo viên mở
    # khoá tài khoản do Admin khoá.
    locked_by: uuid.UUID | None = Field(
        default=None, foreign_key="user.user_id", ondelete="SET NULL"
    )
    class_id: str | None = Field(
        default=None, foreign_key="class.class_id", max_length=50
    )

    class_: Class | None = Relationship(back_populates="students")
    # Quan hệ: 1 giáo viên "create" nhiều course
    created_courses: list["Course"] = Relationship(back_populates="creator")
    # Quan hệ: 1 sinh viên "participate" nhiều enrollment
    enrollments: list["Enrollment"] = Relationship(back_populates="student")
    # Quan hệ: 1 sinh viên "submit" nhiều submission
    submissions: list["Submission"] = Relationship(back_populates="student")


# ==================== COURSE ====================
class Course(SQLModel, table=True):
    course_id: str = Field(primary_key=True, max_length=50)
    course_name: str
    avt_link: str | None = Field(default=None, max_length=2048)
    created_by: uuid.UUID = Field(foreign_key="user.user_id", index=True)
    term: str
    start_date: datetime = Field(sa_type=UTCDateTime)
    end_date: datetime = Field(sa_type=UTCDateTime)
    total_number_student: int = Field(default=0)
    # Trọng số (%) của điểm bài kiểm tra trong điểm tổng; 0 = điểm tổng chỉ tính các buổi học.
    exam_weight_percent: int = Field(default=0, sa_column_kwargs={"server_default": "0"})

    creator: User | None = Relationship(back_populates="created_courses")
    enrollments: list["Enrollment"] = Relationship(back_populates="course")
    lessons: list["Lesson"] = Relationship(back_populates="course")


# ==================== ENROLLMENT ====================
class Enrollment(SQLModel, table=True):
    # unique(course_id, student_id) => không thể thêm cùng một sinh viên vào cùng một khóa học
    # lớp ràng buộc cuối cùng tại db
    __table_args__ = (
        UniqueConstraint(
            "course_id", "student_id", name="uq_enrollment_course_student"
        ),
    )
    enrollment_id: int | None = Field(default=None, primary_key=True)
    course_id: str = Field(foreign_key="course.course_id", max_length=50)
    student_id: uuid.UUID = Field(foreign_key="user.user_id", index=True)

    course: Course | None = Relationship(back_populates="enrollments")
    student: User | None = Relationship(back_populates="enrollments")


# ==================== LESSON ====================
class Lesson(SQLModel, table=True):
    lesson_id: int | None = Field(default=None, primary_key=True)
    lesson_number: int
    lesson_name: str
    course_id: str = Field(foreign_key="course.course_id", max_length=50, index=True)
    total_number_assignment: int = Field(default=0)
    total_number_student_finished: int = Field(default=0)
    start_date: date
    end_date: date

    course: Course | None = Relationship(back_populates="lessons")
    problems: list["Problem"] = Relationship(back_populates="lesson")


# ==================== PROBLEM ====================
class Problem(SQLModel, table=True):
    problem_id: int | None = Field(default=None, primary_key=True)
    # NULL = bài nằm trong ngân hàng đề, chưa gắn buổi học nào
    lesson_id: int | None = Field(
        default=None, foreign_key="lesson.lesson_id", index=True
    )
    # Bài thuộc một bài kiểm tra (bản sao riêng). Bài ngân hàng: lesson_id và exam_id đều NULL.
    exam_id: int | None = Field(default=None, foreign_key="exam.exam_id", index=True)
    title: str = Field(max_length=255)
    # Luôn bằng signature.function_name (service ghi), giữ để chống trùng đề và cho response.
    function_name: str | None = Field(default=None, max_length=100)
    # Chữ ký hàm chung {"function_name", "params": [{"name", "type"}], "return_type"}; starter
    # code và driver của từng ngôn ngữ sinh từ đây (docs/api-design-problem.md).
    signature: dict = Field(sa_type=JSON)
    description: str
    time_limit_seconds: int
    constraints: str
    level: str
    hint: str | None = None
    complexity: str | None = None
    start_datetime: datetime = Field(sa_type=UTCDateTime)
    end_datetime: datetime = Field(sa_type=UTCDateTime)
    total_number_testcase: int = Field(default=0)
    report: str | None = Field(default=None, max_length=255)
    # Bài ngân hàng mà bản sao trong lớp được chép ra; NULL với bài ngân hàng và bài tạo
    # thẳng trong lớp. Giải bản sao được tính là đã giải bài nguồn ở khu luyện tập.
    source_problem_id: int | None = Field(
        default=None, foreign_key="problem.problem_id", ondelete="SET NULL", index=True
    )
    # Admin tắt để giữ kín bài, không cho luyện tập (chỉ có nghĩa với bài ngân hàng).
    practice_enabled: bool = Field(default=True, sa_column_kwargs={"server_default": true()})
    # Lần gần nhất sửa testcase; bài nộp trước mốc này không hiện kết quả từng testcase.
    testcases_updated_at: datetime | None = Field(default=None, sa_type=UTCDateTime)

    lesson: Lesson | None = Relationship(back_populates="problems")
    testcases: list["Testcase"] = Relationship(back_populates="problem")
    submissions: list["Submission"] = Relationship(back_populates="problem")


# ==================== TAG ====================
class Tag(SQLModel, table=True):
    """Chủ đề của bài tập (danh sách cố định, nạp bằng migration)."""

    tag_id: int | None = Field(default=None, primary_key=True)
    # Dùng trong API và file import, vd "array", "linked-list"
    slug: str = Field(max_length=50, sa_column_kwargs={"unique": True})
    name_vi: str = Field(max_length=100)
    name_en: str = Field(max_length=100)
    sort_order: int


class ProblemTag(SQLModel, table=True):
    __tablename__ = "problem_tag"

    problem_id: int = Field(
        foreign_key="problem.problem_id", primary_key=True, ondelete="CASCADE"
    )
    tag_id: int = Field(foreign_key="tag.tag_id", primary_key=True, index=True)


# ==================== TESTCASE ====================
class Testcase(SQLModel, table=True):
    testcase_id: int | None = Field(default=None, primary_key=True)
    problem_id: int = Field(foreign_key="problem.problem_id", index=True)
    input: str
    expected_output: str
    # input: mảng đối số JSON; expected_output: giá trị JSON (testcase_format.py)
    is_sample: bool = Field(default=False)

    problem: Problem | None = Relationship(back_populates="testcases")


# ==================== SUBMISSION ====================
class Submission(SQLModel, table=True):
    __table_args__ = (
        Index("ix_submission_problem_student", "problem_id", "student_id"),
        Index(
            "ix_submission_student_submitted",
            "student_id",
            "submitted_datetime",
            "submission_id",
        ),
    )
    submission_id: int | None = Field(default=None, primary_key=True)
    problem_id: int = Field(foreign_key="problem.problem_id")
    student_id: uuid.UUID = Field(foreign_key="user.user_id")
    language: str
    submitted_code: str
    status: str  # pending / accepted / wrong_answer / compile_error...
    compile_output: str | None = None
    feedback: str | None = None
    manual_score: float | None = None
    passed_count: int = Field(default=0)
    submitted_datetime: datetime = Field(sa_type=UTCDateTime)
    judge_tokens: list[str] | None = Field(default=None, sa_type=JSON)
    # Dấu mốc kết quả của driver đã nhúng vào source lúc tạo judge_tokens; cần để chấm
    # tiếp token cũ sau khi backend khởi động lại. NULL: chưa gửi Judge0 (hoặc token cũ
    # trước khi có cột này, khi đó chấm lại từ đầu).
    result_marker: str | None = Field(default=None, max_length=64)
    # Kết quả từng testcase: [{"testcase_id", "status", "time"}]; NULL với bài chấm trước
    # khi có cột này (khi đó chỉ biết tổng passed_count).
    testcase_results: list[dict] | None = Field(default=None, sa_type=JSON)
    # Lease của worker đang chấm bài (status processing); NULL khi không ai giữ quyền chấm.
    grading_claimed_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
    # Tổng testcase lúc chấm; NULL với bài chấm trước khi có cột này (dùng tổng của đề).
    total_testcases: int | None = None
    # Lần gần nhất vào hàng đợi chấm; submitted_datetime giữ nguyên khi chấm lại.
    queued_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
    # Lượt thi tạo ra bài nộp này; NULL với bài nộp của buổi học.
    exam_attempt_id: int | None = Field(
        default=None, foreign_key="exam_attempt.attempt_id", index=True
    )

    problem: Problem | None = Relationship(back_populates="submissions")
    student: User | None = Relationship(back_populates="submissions")


# ==================== EXAM ====================
class Exam(SQLModel, table=True):
    """Bài kiểm tra của một khoá học: gồm nhiều bài (Problem.exam_id), làm có giờ."""

    exam_id: int | None = Field(default=None, primary_key=True)
    course_id: str = Field(foreign_key="course.course_id", max_length=50, index=True)
    title: str = Field(max_length=255)
    description: str | None = None
    # Thời lượng mỗi lượt, tính từ lúc sinh viên bấm bắt đầu
    duration_minutes: int
    # Khung giờ được bắt đầu lượt; lượt không kéo dài quá close_at
    open_at: datetime = Field(sa_type=UTCDateTime)
    close_at: datetime = Field(sa_type=UTCDateTime)
    max_attempts: int = Field(default=1)
    created_at: datetime = Field(sa_type=UTCDateTime)


class ExamAttempt(SQLModel, table=True):
    """Một lượt làm bài kiểm tra của sinh viên."""

    __tablename__ = "exam_attempt"
    __table_args__ = (
        UniqueConstraint("exam_id", "student_id", "attempt_no", name="uq_exam_attempt_no"),
    )
    attempt_id: int | None = Field(default=None, primary_key=True)
    exam_id: int = Field(foreign_key="exam.exam_id", index=True)
    student_id: uuid.UUID = Field(foreign_key="user.user_id", index=True)
    attempt_no: int
    started_at: datetime = Field(sa_type=UTCDateTime)
    # min(started_at + duration, close_at)
    deadline_at: datetime = Field(sa_type=UTCDateTime)
    submitted_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
    status: str = Field(default="in_progress", max_length=20)  # in_progress / submitted
    # manual / timeout / fullscreen_exit / tab_hidden / window_blur / page_leave / server_expired
    end_reason: str | None = Field(default=None, max_length=30)


class ExamDraft(SQLModel, table=True):
    """Bản nháp code của sinh viên trong một lượt, tự lưu định kỳ; nộp lúc chốt lượt."""

    __tablename__ = "exam_draft"
    attempt_id: int = Field(foreign_key="exam_attempt.attempt_id", primary_key=True)
    problem_id: int = Field(foreign_key="problem.problem_id", primary_key=True)
    language: str = Field(max_length=30)
    code: str
    updated_at: datetime = Field(sa_type=UTCDateTime)


class ExamAllowance(SQLModel, table=True):
    """Số lượt giáo viên cấp thêm cho một sinh viên (ngoài max_attempts)."""

    __tablename__ = "exam_allowance"
    exam_id: int = Field(foreign_key="exam.exam_id", primary_key=True)
    student_id: uuid.UUID = Field(foreign_key="user.user_id", primary_key=True)
    extra_attempts: int = Field(default=0)


# ==================== LOGIN ATTEMPT ====================
class LoginAttempt(SQLModel, table=True):
    """Đếm số lần đăng nhập sai theo email để chống dò mật khẩu.

    Không gắn khoá ngoại tới ``user``: email chưa tồn tại cũng bị đếm và bị chặn
    giống hệt, để kẻ dò không phân biệt được email nào có tài khoản.
    """

    __tablename__ = "login_attempt"
    # Email sau khi strip, giữ nguyên hoa/thường như lúc login tìm tài khoản
    email: str = Field(primary_key=True, max_length=255)
    failed_count: int = Field(default=0)
    window_started_at: datetime = Field(sa_type=UTCDateTime)
    locked_until: datetime | None = Field(default=None, sa_type=UTCDateTime)


# ==================== AI REVIEW USAGE ====================
class AIReviewUsage(SQLModel, table=True):
    """Một lượt AI review của sinh viên cho một bài tập (đang chạy hoặc đã thành công).

    Mỗi sinh viên có tối đa ``AI_REVIEW_MAX_PER_PROBLEM`` lượt cho mỗi problem, cố định
    (nộp lại bài không được thêm lượt). Unique (student_id, problem_id, attempt_no) với
    attempt_no trong 1..giới hạn chặn vượt lượt kể cả khi nhiều request chạy đồng thời.
    Lượt gọi AI bị lỗi được xoá đi (hoàn lượt).
    """

    __tablename__ = "ai_review_usage"
    __table_args__ = (
        UniqueConstraint(
            "student_id", "problem_id", "attempt_no", name="uq_ai_review_usage_slot"
        ),
    )
    usage_id: int | None = Field(default=None, primary_key=True)
    student_id: uuid.UUID = Field(foreign_key="user.user_id", index=True)
    problem_id: int = Field(foreign_key="problem.problem_id", index=True)
    submission_id: int = Field(foreign_key="submission.submission_id")
    attempt_no: int
    created_at: datetime = Field(sa_type=UTCDateTime)


# ==================== PRACTICE ROADMAP ====================
class RoadmapStage(SQLModel, table=True):
    """Một chặng của lộ trình luyện tập (docs/proposals/practice-roadmap.md)."""

    __tablename__ = "roadmap_stage"

    stage_id: int | None = Field(default=None, primary_key=True)
    position: int
    title_vi: str = Field(max_length=255)
    title_en: str = Field(max_length=255)
    summary_vi: str = Field(default="")
    summary_en: str = Field(default="")
    # Bài đọc dạng markdown
    reading_vi: str = Field(default="")
    reading_en: str = Field(default="")
    status: str = Field(default="draft", max_length=20)  # draft | published


class RoadmapItem(SQLModel, table=True):
    """Bài ngân hàng nằm trong một chặng; mỗi bài chỉ thuộc một chặng."""

    __tablename__ = "roadmap_item"
    __table_args__ = (UniqueConstraint("problem_id", name="uq_roadmap_item_problem"),)

    item_id: int | None = Field(default=None, primary_key=True)
    stage_id: int = Field(
        foreign_key="roadmap_stage.stage_id", ondelete="CASCADE", index=True
    )
    # RESTRICT: không xoá được bài đang nằm trong chặng
    problem_id: int = Field(foreign_key="problem.problem_id", ondelete="RESTRICT")
    section: str = Field(max_length=20)  # practice | apply | challenge
    position: int


class ProblemSolve(SQLModel, table=True):
    """Sinh viên đã giải một bài; bản sao trong lớp được ghi theo bài nguồn (nếu có)."""

    __tablename__ = "problem_solve"

    student_id: uuid.UUID = Field(foreign_key="user.user_id", primary_key=True)
    # CASCADE là bắt buộc: thiếu nó thì xoá cưỡng bức khoá học có bài đã giải luôn thất bại
    problem_id: int = Field(
        foreign_key="problem.problem_id", primary_key=True, ondelete="CASCADE", index=True
    )
    # Giờ nộp (không phải giờ chấm xong) của bài nộp accepted sớm nhất
    first_solved_at: datetime = Field(sa_type=UTCDateTime)
    counts_for_streak: bool = Field(default=True)


class StudentStage(SQLModel, table=True):
    """Chặng đã mở với một sinh viên; đã mở hoặc đã qua thì không khoá lại."""

    __tablename__ = "student_stage"

    student_id: uuid.UUID = Field(foreign_key="user.user_id", primary_key=True)
    stage_id: int = Field(
        foreign_key="roadmap_stage.stage_id", primary_key=True, ondelete="CASCADE", index=True
    )
    unlocked_at: datetime = Field(sa_type=UTCDateTime)
    passed_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
    passed_via: str | None = Field(default=None, max_length=20)  # completed | skipped


class StreakDay(SQLModel, table=True):
    """Ngày sinh viên có lửa. Dòng đã ghi không bao giờ bị xoá, kể cả khi bài bị xoá."""

    __tablename__ = "streak_day"

    student_id: uuid.UUID = Field(foreign_key="user.user_id", primary_key=True)
    day: date = Field(primary_key=True)  # ngày theo giờ VN của giờ nộp
    kind: str = Field(max_length=20)  # solved | review
    # True: ghi khi ngày đó đã trước hôm qua; không được làm chuỗi ngắn đi
    late: bool = Field(default=False, sa_column_kwargs={"server_default": false()})


class DailyProblem(SQLModel, table=True):
    """Bài được giao cho sinh viên trong một ngày (giờ VN)."""

    __tablename__ = "daily_problem"

    student_id: uuid.UUID = Field(foreign_key="user.user_id", primary_key=True)
    day: date = Field(primary_key=True)
    problem_id: int = Field(foreign_key="problem.problem_id", ondelete="CASCADE", index=True)
    source: str = Field(max_length=20)  # stage | extra | bank | review
