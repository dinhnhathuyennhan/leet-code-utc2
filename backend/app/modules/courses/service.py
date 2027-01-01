import logging
import re
from io import BytesIO
from datetime import timedelta
from uuid import UUID
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import load_only, selectinload
from sqlmodel import Session, delete, func, or_, select
from openpyxl import Workbook

from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    InvalidFormatError,
    NotFoundError,
)
from app.core.dependencies import Role
from app.core.utils.datetime_utils import as_utc, now_utc, today_vn
from app.modules.courses.schemas import (
    CourseResponse,
    CourseTermsResponse,
    CreateCourseRequest,
    StudentDashboardResponse,
    StudentEnrollmentResponse,
    UpdateCourseRequest,
)
from app.modules.courses.access import (
    get_manageable_course,
    get_viewable_course,
)
from app.modules.courses import grade_service
from app.modules.courses.view import build_course_response, graded_exams
from app.models import (
    AIReviewUsage,
    Course,
    Enrollment,
    Exam,
    ExamAllowance,
    ExamAttempt,
    ExamDraft,
    Lesson,
    Problem,
    Submission,
    Testcase,
    User,
)

logger = logging.getLogger(__name__)


def _excel_text(value: object) -> object:
    """Keep text cells safe from Excel formula injection."""
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@")):
        return f"'{value}"
    return value


def export_course_grades(session: Session, course_id: str, current_user: User) -> bytes:
    """Build the teacher/admin grade view as a real XLSX without schema changes.

    Chỉ đọc: Admin xem được mọi lớp, Teacher chỉ lớp của mình (route chặn Student).
    """
    get_viewable_course(session, course_id, current_user)
    lessons = session.exec(
        select(Lesson).where(Lesson.course_id == course_id).order_by(Lesson.lesson_number)
    ).all()
    lesson_ids = [lesson.lesson_id for lesson in lessons]
    problems = session.exec(
        select(Problem).where(Problem.lesson_id.in_(lesson_ids)).order_by(Problem.problem_id)
    ).all() if lesson_ids else []
    problems_by_lesson = {lesson_id: [] for lesson_id in lesson_ids}
    for problem in problems:
        problems_by_lesson[problem.lesson_id].append(problem)
    enrollments = session.exec(
        select(Enrollment, User).join(User, Enrollment.student_id == User.user_id).where(
            Enrollment.course_id == course_id
        ).order_by(User.student_code, User.full_name)
    ).all()
    best = grade_service.best_grade_scores(
        session, [problem.problem_id for problem in problems], [student.user_id for _, student in enrollments]
    )
    exams, problems_by_exam = graded_exams(session, course_id)
    exam_best = grade_service.best_exam_scores(
        session, exams, problems_by_exam, [student.user_id for _, student in enrollments]
    )
    course = session.get(Course, course_id)
    rows = grade_service.build_grade_rows(
        lessons, problems_by_lesson, enrollments, best,
        exams=exams, exam_best=exam_best, exam_weight_percent=course.exam_weight_percent or 0,
    )

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Bảng điểm"
    columns = ["STT", "MSSV", "Họ tên", "Lớp"]
    for lesson in lessons:
        columns.extend([f"Buổi {lesson.lesson_number}: {problem.report or problem.title}" for problem in problems_by_lesson[lesson.lesson_id]])
        columns.append(f"Buổi {lesson.lesson_number}: TỔNG")
    columns.extend(f"Kiểm tra: {exam.title}" for exam in exams)
    if exams:
        columns.append("KIỂM TRA: TỔNG")
    columns.append("ĐIỂM TỔNG")
    sheet.append([_excel_text(value) for value in columns])

    for index, row in enumerate(rows, start=1):
        values: list[object] = [index, _excel_text(row["student_code"] or ""), _excel_text(row["full_name"]), _excel_text(row["class_id"] or "")]
        # Điểm buổi/điểm tổng lấy nguyên từ grade_service (cùng số với bảng điểm trên web).
        for lesson in lessons:
            key = str(lesson.lesson_id)
            for score in row["session_scores"][key]:
                values.append(round(float(score["value"] or 0.0), 1))
            values.append(row["session_totals"][key])
        for exam in exams:
            score = row["exam_scores"][str(exam.exam_id)]
            values.append(round(float(score or 0.0), 1))
        if exams:
            values.append(row["exam_total"])
        values.append(row["overall_score"])
        sheet.append(values)

    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    for cell in sheet[1]:
        cell.font = cell.font.copy(bold=True)
    for column in sheet.columns:
        width = min(max(max(len(str(cell.value or "")) for cell in column) + 2, 10), 32)
        sheet.column_dimensions[column[0].column_letter].width = width
    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def get_course(session: Session, course_id: str, current_user: User) -> CourseResponse:
    course = get_viewable_course(session, course_id, current_user)
    only_student_id = current_user.user_id if current_user.role_id == Role.STUDENT else None
    return build_course_response(course, session, only_student_id=only_student_id)


def create_course(
    data: CreateCourseRequest,
    session: Session,
    current_user: User,
) -> CourseResponse:
    """Tạo lớp học mới.

    Quy tắc nghiệp vụ (theo api-design-course.md):
    - `created_by` luôn lấy từ `current_user.user_id`, KHÔNG nhận từ client.
    - `total_number_student` luôn khởi tạo = 0.
    - `course_id` phải duy nhất — nếu trùng raise `ConflictError`.
    - Quyền: Admin hoặc Teacher (đã được `require_role` chặn ở router).
    """
    if session.get(Course, data.course_id):
        raise ConflictError("Mã lớp học đã tồn tại")

    course = Course(
        course_id=data.course_id,
        course_name=data.course_name,
        term=data.term,
        start_date=data.start_date,
        end_date=data.end_date,
        avt_link=data.avt_link,
        created_by=current_user.user_id,
        total_number_student=0,
    )
    session.add(course)
    session.commit()
    session.refresh(course)
    return build_course_response(course)


def update_course(
    course_id: str,
    data: UpdateCourseRequest,
    session: Session,
    current_user: User,
) -> CourseResponse:
    """Cập nhật 1 phần thông tin lớp học.

    Quy tắc nghiệp vụ (theo api-design-course.md):
    - Không cho sửa `course_id`, `created_by`, `total_number_student`.
    - Chỉ field nào client gửi (và không null) mới được cập nhật.
    - Nếu thay đổi ngày, phải bảo đảm `start_date < end_date` khi đối chiếu
      với giá trị đang lưu trong DB (kể cả khi client chỉ gửi một trong hai).
    - Quyền: chỉ Teacher là chủ lớp (`created_by`). Admin chỉ xem, không sửa lớp.
    """
    course = get_manageable_course(
        course_id,
        session,
        current_user,
        "Bạn không có quyền thực hiện hành động này",
    )

    # `exclude_unset=True` chỉ chứa các field client thực sự gửi trong body.
    # Tuy nhiên nếu client gửi field=null thì key vẫn xuất hiện trong dict
    # với giá trị None — ta phải loại None để tránh ghi đè cột NOT NULL.
    update_fields = {
        key: value
        for key, value in data.model_dump(exclude_unset=True).items()
        if value is not None
    }

    if not update_fields:
        # Body trống hoặc toàn null → no-op, trả về trạng thái hiện tại.
        return build_course_response(course)

    # Validate khoảng ngày khi có thay đổi, đối chiếu với giá trị đang lưu
    # trong DB để bắt cả trường hợp client chỉ gửi một trong hai ngày.
    # Cả hai phía đều có múi giờ (DB qua UTCDateTime, input qua require_offset) nên so sánh trực tiếp.
    new_start = update_fields.get("start_date", course.start_date)
    new_end = update_fields.get("end_date", course.end_date)
    if new_start >= new_end:
        raise InvalidFormatError("start_date phải trước end_date")

    for field, value in update_fields.items():
        setattr(course, field, value)

    session.add(course)
    session.commit()
    session.refresh(course)
    return build_course_response(course)


class CourseHasSubmissionsError(ConflictError):
    """Lớp học đã có bài nộp của sinh viên nên không xoá thường được (409)."""

    error_code = "COURSE_HAS_SUBMISSIONS"


def _count_submissions(session: Session, problem_ids: list[int]) -> int:
    if not problem_ids:
        return 0
    return session.exec(
        select(func.count()).select_from(Submission).where(Submission.problem_id.in_(problem_ids))
    ).one()


def delete_course(
    course_id: str, session: Session, current_user: User, force: bool = False
) -> None:
    """Xoá lớp học phần cùng buổi học, bài tập (bản sao trong lớp), testcase và ghi danh.

    - Quyền: Admin mọi lớp, hoặc Teacher là chủ lớp.
    - Lớp đã có bài nộp: mặc định KHÔNG xoá (giữ lịch sử chấm của sinh viên),
      raise `CourseHasSubmissionsError` kèm số bài nộp.
    - `force=True` (chỉ Admin): xoá vĩnh viễn cả bài nộp của lớp đó. Teacher
      hay role khác dùng `force` đều bị `ForbiddenError`, kiểm tra trước mọi truy vấn.
    - Nếu có bài nộp mới chen vào sau lúc kiểm tra (đường không force), FK chặn
      xoá -> rollback và báo `CourseHasSubmissionsError` để thử lại.
    - Bài kiểm tra của lớp (bài, lượt thi, bản nháp, lượt cấp thêm) xoá theo cùng quy tắc:
      bài nộp của bài kiểm tra cũng tính là bài nộp của lớp, và lượt làm chưa có bài nộp
      (đang làm, nộp trống) cũng chặn xoá như bài nộp.
    - Đề nguồn trong ngân hàng (problem.lesson_id = NULL) và tài khoản sinh
      viên không bị ảnh hưởng.
    """
    if force and current_user.role_id != Role.ADMIN:
        raise ForbiddenError("Chỉ Admin mới được xoá lớp học đã có bài nộp")
    if current_user.role_id == Role.ADMIN:
        # Admin không sửa lớp nhưng vẫn được xoá (kể cả xoá cưỡng bức) mọi lớp
        course = session.get(Course, course_id)
        if course is None:
            raise NotFoundError("Không tìm thấy lớp học")
    else:
        course = get_manageable_course(
            course_id, session, current_user, "Bạn không có quyền xoá lớp học này"
        )
    lesson_ids = list(session.exec(select(Lesson.lesson_id).where(Lesson.course_id == course_id)).all())
    problem_ids = (
        list(session.exec(select(Problem.problem_id).where(Problem.lesson_id.in_(lesson_ids))).all())
        if lesson_ids
        else []
    )
    # Khoá các bài kiểm tra: không sinh viên nào bắt đầu lượt mới giữa bước kiểm tra và bước xoá
    exam_ids = list(session.exec(
        select(Exam.exam_id).where(Exam.course_id == course_id)
        .order_by(Exam.exam_id).with_for_update()
    ).all())
    attempt_count = 0
    if exam_ids:
        problem_ids += list(session.exec(
            select(Problem.problem_id).where(Problem.exam_id.in_(exam_ids))
        ).all())
        attempt_count = session.exec(
            select(func.count()).select_from(ExamAttempt).where(ExamAttempt.exam_id.in_(exam_ids))
        ).one()
    submission_count = _count_submissions(session, problem_ids)
    # Lượt đang làm hoặc nộp trống chưa có bài nộp nào nhưng vẫn là lịch sử thi của sinh viên
    if attempt_count and not submission_count and not force:
        raise CourseHasSubmissionsError(
            f"Không thể xoá lớp học đã có sinh viên làm bài kiểm tra ({attempt_count} lượt)"
        )
    if submission_count and not force:
        raise CourseHasSubmissionsError(
            f"Không thể xoá lớp học đã có bài nộp của sinh viên ({submission_count} bài nộp)"
        )

    try:
        if force and problem_ids:
            # Lượt AI review trỏ tới Submission/Problem nên phải xoá trước
            session.exec(delete(AIReviewUsage).where(AIReviewUsage.problem_id.in_(problem_ids)))
            session.exec(delete(Submission).where(Submission.problem_id.in_(problem_ids)))
        if exam_ids:
            attempt_ids = select(ExamAttempt.attempt_id).where(ExamAttempt.exam_id.in_(exam_ids))
            session.exec(delete(ExamDraft).where(ExamDraft.attempt_id.in_(attempt_ids)))
            session.exec(delete(ExamAttempt).where(ExamAttempt.exam_id.in_(exam_ids)))
            session.exec(delete(ExamAllowance).where(ExamAllowance.exam_id.in_(exam_ids)))
            session.flush()
        for model, column, ids in (
            (Testcase, Testcase.problem_id, problem_ids),
            (Problem, Problem.problem_id, problem_ids),
            (Lesson, Lesson.lesson_id, lesson_ids),
            (Exam, Exam.exam_id, exam_ids),
        ):
            if ids:
                for row in session.exec(select(model).where(column.in_(ids))).all():
                    session.delete(row)
                session.flush()
        for enrollment in session.exec(select(Enrollment).where(Enrollment.course_id == course_id)).all():
            session.delete(enrollment)
        session.flush()
        session.delete(course)
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise CourseHasSubmissionsError(
            "Lớp học vừa có bài nộp mới của sinh viên, vui lòng thử lại"
        ) from exc
    if force:
        logger.info(
            "Admin %s đã xoá cưỡng bức lớp %s cùng %s bài nộp",
            current_user.user_id,
            course_id,
            submission_count,
        )


def _parse_term(term: str) -> tuple[int, str]:
    """Tách học kỳ + năm học từ chuỗi term như 'HK1 - 2024'."""
    match = re.match(r"^HK(\d)\s*[- ]\s*(.+)$", term, re.IGNORECASE)
    if match is None:
        return 1, term
    return int(match.group(1)), match.group(2).strip()


def _visible_courses(session: Session, current_user: User) -> list[Course]:
    """Lấy danh sách course mà user được phép xem, theo role."""
    if current_user.role_id == Role.ADMIN:
        statement = select(Course)
    elif current_user.role_id == Role.TEACHER:
        statement = select(Course).where(Course.created_by == current_user.user_id)
    elif current_user.role_id == Role.STUDENT:
        statement = (
            select(Course)
            .join(Enrollment, Enrollment.course_id == Course.course_id)
            .where(Enrollment.student_id == current_user.user_id)
            .distinct()
        )
    else:
        raise ForbiddenError("Bạn không có quyền thực hiện hành động này")
    return list(session.exec(statement.order_by(Course.course_id)).all())


# def get_course(session: Session, course_id: str, current_user: User) -> CourseResponse:
#     course = get_viewable_course(session, course_id, current_user)
#     only_student_id = current_user.user_id if current_user.role_id == Role.STUDENT else None  # MỚI
#     return build_course_response(course, session, only_student_id=only_student_id)


def get_courses(
    session: Session,
    current_user: User,
    *,
    term: str | None = None,
    search: str | None = None,
) -> list[CourseResponse]:
    """Lấy danh sách lớp theo role, kèm filter server-side.

    Filter:
        - ``term``: LIKE %%term%% trên cột ``Course.term``.
        - ``search``: LIKE %%search%% trên ``course_id`` HOẶC ``course_name``.
    """
    statement = select(Course).options(selectinload(Course.creator))

    if current_user.role_id == Role.ADMIN:
        pass
    elif current_user.role_id == Role.TEACHER:
        statement = statement.where(Course.created_by == current_user.user_id)
    elif current_user.role_id == Role.STUDENT:
        statement = (
            statement
            .join(Enrollment, Enrollment.course_id == Course.course_id)
            .where(Enrollment.student_id == current_user.user_id)
            .distinct()
        )
    else:
        raise ForbiddenError("Bạn không có quyền thực hiện hành động này")

    if term:
        statement = statement.where(Course.term.contains(term, autoescape=True))

    if search:
        statement = statement.where(
            or_(
                Course.course_id.contains(search, autoescape=True),
                Course.course_name.contains(search, autoescape=True),
            )
        )

    only_student_id = current_user.user_id if current_user.role_id == Role.STUDENT else None
    courses = session.exec(statement.order_by(Course.course_id)).all()
    return [
        build_course_response(course, session, only_student_id=only_student_id)
        for course in courses
    ]


def get_course_terms(session: Session, current_user: User) -> CourseTermsResponse:
    """Trả các học kỳ/năm học có trong các lớp người dùng được phép xem."""
    courses = _visible_courses(session, current_user)
    terms = [_parse_term(course.term) for course in courses if course.term]
    academic_years = sorted({year for _, year in terms}, reverse=True)
    semesters = sorted({semester for semester, _ in terms})
    return CourseTermsResponse(academic_years=academic_years, semesters=semesters)


# ─── Helpers dùng chung cho 2 endpoint mới (Lỗi 7 + Lỗi 8) ──────────────


def _student_uuid(student_id: str) -> UUID:
    try:
        return UUID(str(student_id))
    except (TypeError, ValueError, AttributeError):
        raise NotFoundError("Không tìm thấy sinh viên") from None


def _check_can_view_student_courses(
    session: Session, current_user: User, target_student_id: UUID
) -> None:
    """Check quyền xem lớp/enrollments của 1 sinh viên.

    Quy tắc (theo role của current_user):
        - ADMIN: xem được mọi SV.
        - TEACHER: chỉ xem SV đang enroll ít nhất 1 lớp do mình tạo.
        - STUDENT: chỉ xem của chính mình.
    """
    if current_user.role_id == Role.STUDENT:
        if current_user.user_id != target_student_id:
            raise ForbiddenError("Bạn không có quyền xem thông tin sinh viên này")
        target = session.get(User, target_student_id)
        if target is None or target.role_id != Role.STUDENT:
            raise NotFoundError("Không tìm thấy sinh viên")
        return

    if current_user.role_id == Role.TEACHER:
        overlap = session.exec(
            select(Enrollment)
            .join(Course, Course.course_id == Enrollment.course_id)
            .where(
                Enrollment.student_id == target_student_id,
                Course.created_by == current_user.user_id,
            )
        ).first()
        if overlap is None:
            raise ForbiddenError("Bạn không có quyền xem thông tin sinh viên này")
        return

    if current_user.role_id == Role.ADMIN:
        target = session.get(User, target_student_id)
        if target is None or target.role_id != Role.STUDENT:
            raise NotFoundError("Không tìm thấy sinh viên")
        return

    raise ForbiddenError("Bạn không có quyền thực hiện hành động này")


def get_student_courses(
    session: Session, student_id: str, current_user: User
) -> list[CourseResponse]:
    """Lấy danh sách lớp mà 1 sinh viên đang học (Lỗi 7)."""
    student_uuid = _student_uuid(student_id)
    _check_can_view_student_courses(session, current_user, student_uuid)

    statement = (
        select(Course)
        .options(selectinload(Course.creator))
        .join(Enrollment, Enrollment.course_id == Course.course_id)
        .where(Enrollment.student_id == student_uuid)
        .distinct()
    )
    if current_user.role_id == Role.TEACHER:
        statement = statement.where(Course.created_by == current_user.user_id)

    only_student_id = student_uuid if current_user.role_id == Role.STUDENT else None
    courses = session.exec(statement.order_by(Course.course_id)).all()
    return [
        build_course_response(course, session, only_student_id=only_student_id)
        for course in courses
    ]


def get_student_enrollments(
    session: Session, student_id: str, current_user: User
) -> list[StudentEnrollmentResponse]:
    """Lấy danh sách enrollment (kèm thông tin lớp) của 1 sinh viên (Lỗi 8)."""
    student_uuid = _student_uuid(student_id)
    _check_can_view_student_courses(session, current_user, student_uuid)

    statement = (
        select(Enrollment, Course)
        .join(Course, Course.course_id == Enrollment.course_id)
        .where(Enrollment.student_id == student_uuid)
    )
    if current_user.role_id == Role.TEACHER:
        statement = statement.where(Course.created_by == current_user.user_id)
    statement = statement.order_by(Enrollment.enrollment_id.desc())

    rows = session.exec(statement).all()

    return [
        StudentEnrollmentResponse(
            enrollment_id=enrollment.enrollment_id,
            course_id=course.course_id,
            course_name=course.course_name,
            term=course.term,
            start_date=course.start_date,
            end_date=course.end_date,
            total_number_student=course.total_number_student,
        )
        for enrollment, course in rows
    ]


def get_student_dashboard(
    session: Session, student_id: str, current_user: User
) -> StudentDashboardResponse:
    """Lấy thống kê tổng quan cho trang Student Dashboard."""
    student_uuid = _student_uuid(student_id)
    _check_can_view_student_courses(session, current_user, student_uuid)

    course_statement = (
        select(Course)
        .options(selectinload(Course.creator))
        .join(Enrollment, Enrollment.course_id == Course.course_id)
        .where(Enrollment.student_id == student_uuid)
        .distinct()
    )
    if current_user.role_id == Role.TEACHER:
        course_statement = course_statement.where(
            Course.created_by == current_user.user_id
        )
    courses = session.exec(course_statement.order_by(Course.course_id)).all()

    only_student_id = student_uuid if current_user.role_id == Role.STUDENT else None
    course_responses = [
        build_course_response(course, session, only_student_id=only_student_id)
        for course in courses
    ]

    total_classes = len(course_responses)
    if total_classes == 0:
        return StudentDashboardResponse(
            total_classes=0,
            completed_problems=0,
            total_problems=0,
            average_score=None,
            courses=[],
        )

    problem_count_statement = (
        select(func.count(Problem.problem_id))
        .join(Lesson, Lesson.lesson_id == Problem.lesson_id)
        .join(Course, Course.course_id == Lesson.course_id)
        .join(Enrollment, Enrollment.course_id == Course.course_id)
        .where(Enrollment.student_id == student_uuid)
    )
    if current_user.role_id == Role.TEACHER:
        problem_count_statement = problem_count_statement.where(
            Course.created_by == current_user.user_id
        )
    total_problems = session.exec(problem_count_statement).one() or 0

    # Đếm số BÀI TẬP khác nhau đã đạt (distinct problem_id), không phải số lượt
    # nộp accepted — nếu không, nộp lại nhiều lần một bài sẽ đẩy tử số vượt
    # mẫu số (VD: "36/11"). Phạm vi khoá học phải khớp với `total_problems`
    # để tử số không bao giờ lớn hơn mẫu số.
    completed_statement = (
        select(func.count(func.distinct(Submission.problem_id)))
        .join(Problem, Problem.problem_id == Submission.problem_id)
        .join(Lesson, Lesson.lesson_id == Problem.lesson_id)
        .join(Course, Course.course_id == Lesson.course_id)
        .join(Enrollment, Enrollment.course_id == Course.course_id)
        .where(
            Enrollment.student_id == student_uuid,
            Submission.student_id == student_uuid,
            Submission.status == "accepted",
        )
    )
    if current_user.role_id == Role.TEACHER:
        completed_statement = completed_statement.where(
            Course.created_by == current_user.user_id
        )
    completed_problems = session.exec(completed_statement).one() or 0

    average_score = _student_average_score(session, student_uuid, current_user)

    return StudentDashboardResponse(
        total_classes=total_classes,
        completed_problems=int(completed_problems),
        total_problems=int(total_problems),
        average_score=average_score,
        due_this_week=_count_due_this_week(session, student_uuid, current_user),
        courses=course_responses,
    )


def _student_average_score(
    session: Session, student_uuid: UUID, current_user: User
) -> float | None:
    """Điểm trung bình (thang 10) trên các bài sinh viên đã nộp, cùng phạm vi khoá học với
    ``total_problems`` (khoá đang ghi danh; giáo viên chỉ thấy khoá mình tạo).

    Mỗi bài lấy bài nộp được chấm điểm như bảng điểm (``grade_service.best_grade_scores``):
    điểm tay ưu tiên, sau đó passed_count cao nhất. ``None`` khi chưa có bài nào có điểm.
    """
    problem_statement = (
        select(Problem)
        .options(load_only(Problem.problem_id, Problem.total_number_testcase, raiseload=True))
        .join(Lesson, Lesson.lesson_id == Problem.lesson_id)
        .join(Course, Course.course_id == Lesson.course_id)
        .join(Enrollment, Enrollment.course_id == Course.course_id)
        .where(Enrollment.student_id == student_uuid)
        .distinct()
    )
    if current_user.role_id == Role.TEACHER:
        problem_statement = problem_statement.where(Course.created_by == current_user.user_id)
    problems = {problem.problem_id: problem for problem in session.exec(problem_statement).all()}
    best = grade_service.best_grade_scores(session, list(problems), [student_uuid])
    scores = [
        score
        for (_student_id, problem_id), row in best.items()
        if (score := grade_service.graded_score(problems[problem_id], row)) is not None
    ]
    return round(sum(scores) / len(scores), 2) if scores else None


def _count_due_this_week(session: Session, student_uuid: UUID, current_user: User) -> int:
    """Đếm bài đang mở có hạn nộp trong 7 ngày tới mà sinh viên chưa nộp đạt."""
    today = today_vn()
    now = now_utc()
    statement = (
        select(Problem)
        .join(Lesson, Lesson.lesson_id == Problem.lesson_id)
        .join(Enrollment, Enrollment.course_id == Lesson.course_id)
        .join(Course, Course.course_id == Lesson.course_id)
        .where(
            Enrollment.student_id == student_uuid,
            Lesson.start_date <= today,
            Lesson.end_date >= today,
            Lesson.end_date <= today + timedelta(days=6),
        )
    )
    if current_user.role_id == Role.TEACHER:
        statement = statement.where(Course.created_by == current_user.user_id)
    problems = [p for p in session.exec(statement).all() if as_utc(p.start_datetime) <= now]
    if not problems:
        return 0
    solved = set(session.exec(
        select(Submission.problem_id).where(
            Submission.student_id == student_uuid,
            Submission.status == "accepted",
            Submission.problem_id.in_([p.problem_id for p in problems]),
        ).distinct()
    ).all())
    return sum(1 for p in problems if p.problem_id not in solved)
