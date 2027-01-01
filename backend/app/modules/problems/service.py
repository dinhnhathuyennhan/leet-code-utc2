from datetime import datetime

from sqlalchemy import case, false, insert
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, and_, delete, func, select, or_, update

from app.core.utils.datetime_utils import as_utc, now_utc, vn_day_end, vn_day_start
from app.core.exceptions import ConflictError, ForbiddenError, InvalidFormatError, NotFoundError
from app.core.dependencies import Role
from app.modules.testcases.testcase_format import (
    decode_testcase_value,
    encode_json,
    signature_testcase_to_storage,
    testcase_to_storage,
    testcase_to_api_values,
)
from app.modules.problems.schemas import AdminTestcaseMutation, ProblemDetailResponse, ProblemUpdateRequest, ProblemCreateRequest, \
    ProblemImportPreviewResponse, ProblemImportResponse, ProblemListResponse, validate_problem_schedule
from app.modules.problems.deduplication import duplicate_problem_pairs, problem_content_identity
from app.modules.problems.schemas import (
    MAX_PROBLEM_TESTCASES,
    MIN_PROBLEM_TESTCASES,
    SignaturePreviewRequest,
    SignaturePreviewResponse,
    validate_signature_testcases,
    validate_testcase_coverage,
)
from app.modules.problems.importer import ProblemImportInspection
from app.modules.courses.access import (
    get_lesson_in_course, get_manageable_course, get_problem_in_lesson, get_viewable_course,
)
from app.models import (
    Course, Exam, Lesson, Problem, ProblemSolve, ProblemTag, RoadmapItem, RoadmapStage,
    Submission, Testcase, User,
)
from app.modules.problems.bank import BANK_PROBLEM_FILTER, is_bank_problem
from app.modules.submissions.judge0.service import ACTIVE_STATUSES
from app.modules.submissions.judge0.signature import parse_signature, validate_testcase
from app.modules.submissions.judge0.signature.problem import (
    LEGACY_PROBLEM_MESSAGE,
    problem_languages,
    problem_starter_codes,
    require_problem_signature,
    signature_languages,
    signature_starter_codes,
)
from app.modules.tags import service as tag_service

TESTCASES_LOCKED_MESSAGE = "Bài đã có bài nộp, không thể thay đổi testcase"


def preview_signature(data: SignaturePreviewRequest) -> SignaturePreviewResponse:
    """Starter code sinh từ chữ ký (không ghi DB) để FE xem trước khi soạn đề."""
    signature = parse_signature(data.signature)
    return SignaturePreviewResponse(
        supported_languages=signature_languages(signature),
        starter_codes=signature_starter_codes(signature),
    )


def assert_can_copy_problems(
    session: Session, problem_ids: list[int], current_user: User, target_lesson_id: int | None = None
) -> None:
    """Bank problems are shared; attached problems stay scoped to their course owner."""
    if not problem_ids:
        return
    lesson_course = Lesson.__table__.alias("lesson_src")
    exam_course = Exam.__table__.alias("exam_src")
    rows = session.exec(
        select(
            Problem.problem_id, Problem.lesson_id, Problem.exam_id,
            lesson_course.c.course_id, exam_course.c.course_id,
        )
        .outerjoin(lesson_course, lesson_course.c.lesson_id == Problem.lesson_id)
        .outerjoin(exam_course, exam_course.c.exam_id == Problem.exam_id)
        .where(Problem.problem_id.in_(problem_ids))
    ).all()
    if {row[0] for row in rows} != set(problem_ids):
        raise NotFoundError("Một hoặc nhiều bài tập không tồn tại")
    course_ids = {row[3] or row[4] for row in rows if row[3] or row[4]}
    owners = dict(session.exec(
        select(Course.course_id, Course.created_by).where(Course.course_id.in_(course_ids))
    ).all()) if course_ids else {}
    for _pid, source_lesson_id, source_exam_id, lesson_course_id, exam_course_id in rows:
        if source_lesson_id is None and source_exam_id is None:
            continue
        already_in_target = target_lesson_id is not None and source_lesson_id == target_lesson_id
        source_owner = owners.get(lesson_course_id or exam_course_id)
        if not already_in_target and source_owner != current_user.user_id:
            raise ForbiddenError("Bạn không có quyền sao chép bài tập này")


def refresh_assignment_count(session: Session, lesson: Lesson) -> None:
    session.flush()
    lesson.total_number_assignment = session.exec(
        select(func.count()).select_from(Problem).where(Problem.lesson_id == lesson.lesson_id)
    ).one()
    session.add(lesson)


def create_bank_problem(
    session: Session, data: ProblemCreateRequest
) -> ProblemDetailResponse:
    problem = _insert_bank_problem(session, data)
    session.commit()
    session.refresh(problem)
    return _build_problem_detail_response(session, problem, course_id=None)


def create_lesson_problem(
    session: Session, course_id: str, lesson_id: int, data: ProblemCreateRequest, current_user: User
) -> ProblemDetailResponse:
    """Teacher tạo bài mới thẳng trong buổi học, không đi qua ngân hàng chung.

    Ngân hàng chỉ Admin quản lý; trước đây FE tạo bài ở bank rồi sao chép vào buổi
    nên mỗi bài mới đều để lại một bản trong bank. Lịch bài lấy theo buổi học,
    bỏ qua start/end_datetime trong body.
    """
    get_manageable_course(course_id, session, current_user, "Bạn không có quyền sửa buổi học")
    lesson = get_lesson_in_course(session, course_id, lesson_id)
    problem = _insert_bank_problem(session, data, lesson)
    refresh_assignment_count(session, lesson)
    session.commit()
    session.refresh(problem)
    return _build_problem_detail_response(session, problem, course_id=course_id)


def _insert_bank_problem(
    session: Session, data: ProblemCreateRequest, lesson: Lesson | None = None,
    exam: Exam | None = None,
) -> Problem:
    """Tạo bài mới: trong ngân hàng, trong buổi học (``lesson``) hoặc trong bài kiểm tra (``exam``)."""
    signature = parse_signature(data.signature)
    tags = tag_service.resolve_tags(session, data.tags)
    if lesson is not None:
        start_datetime, end_datetime = lesson_problem_window(lesson)
    elif exam is not None:
        start_datetime, end_datetime = exam.open_at, exam.close_at
    else:
        start_datetime, end_datetime = data.start_datetime, data.end_datetime
    problem = Problem(
        lesson_id=lesson.lesson_id if lesson is not None else None,
        exam_id=exam.exam_id if exam is not None else None,
        title=data.title,
        report=data.report,
        signature=data.signature,
        function_name=signature.function_name,
        description=data.description,
        constraints=data.constraints,
        level=data.level,
        time_limit_seconds=data.time_limit_seconds,
        start_datetime=start_datetime,
        end_datetime=end_datetime,
        hint=data.hint,
        complexity=data.complexity,
        total_number_testcase=len(data.testcases),
    )
    session.add(problem)
    session.flush()
    tag_service.set_problem_tags(session, problem.problem_id, tags)
    for index, testcase in enumerate(data.testcases, start=1):
        session.add(Testcase(
            problem_id=problem.problem_id,
            **signature_testcase_to_storage(testcase.model_dump(), signature, f"Testcase #{index}"),
        ))
    return problem


def _unknown_tag_issues(
    session: Session, items: list[ProblemCreateRequest]
) -> list[tuple[int, list[str]]]:
    """(vị trí 1-based, slug lạ) của các problem dùng tag không tồn tại."""
    unknown = set(tag_service.unknown_tag_slugs(session, (slug for item in items for slug in item.tags)))
    return [
        (index, [slug for slug in item.tags if slug in unknown])
        for index, item in enumerate(items, start=1)
        if unknown.intersection(item.tags)
    ]


def import_bank_problems(
    session: Session, items: list[ProblemCreateRequest]
) -> ProblemImportResponse:
    duplicates = duplicate_problem_pairs(items)
    if duplicates:
        duplicate_index, first_index = duplicates[0]
        raise InvalidFormatError(
            f"Nội dung problem #{duplicate_index} trùng với problem #{first_index} trong file"
        )
    unknown_tags = _unknown_tag_issues(session, items)
    if unknown_tags:
        problem_index, slugs = unknown_tags[0]
        raise InvalidFormatError(f"Problem #{problem_index}: tag không tồn tại: {', '.join(slugs)}")
    existing_duplicates = _existing_bank_content_duplicates(session, items)
    if existing_duplicates:
        problem_index, existing_problem_id, existing_title = existing_duplicates[0]
        raise InvalidFormatError(
            f"Nội dung problem #{problem_index} trùng với bài nguồn hiện có "
            f"(ID {existing_problem_id}: \"{existing_title}\")"
        )
    created: list[Problem] = []
    try:
        for item in items:
            created.append(_insert_bank_problem(session, item))
        response = ProblemImportResponse(
            created_count=len(created),
            problems=[
                {
                    "id": problem.problem_id,
                    "code": problem.report,
                    "title": problem.title,
                    "total_number_testcase": problem.total_number_testcase,
                }
                for problem in created
            ],
        )
        session.commit()
    except Exception:
        session.rollback()
        raise
    return response


def _existing_bank_content_duplicates(
    session: Session, items: list[ProblemCreateRequest]
) -> list[tuple[int, int, str]]:
    existing_problems = session.exec(
        select(Problem).where(*BANK_PROBLEM_FILTER)
    ).all()
    existing_by_identity: dict[str, tuple[int, str]] = {}
    for problem in existing_problems:
        if problem.problem_id is not None:
            existing_by_identity.setdefault(
                problem_content_identity(problem), (problem.problem_id, problem.title)
            )

    duplicates: list[tuple[int, int, str]] = []
    for index, item in enumerate(items, start=1):
        existing = existing_by_identity.get(problem_content_identity(item))
        if existing is not None:
            existing_id, existing_title = existing
            duplicates.append((index, existing_id, existing_title))
    return duplicates


def preview_bank_problem_import(
    session: Session, inspection: ProblemImportInspection,
) -> ProblemImportPreviewResponse:
    from app.modules.problems.schemas import ProblemImportIssueResponse

    issues = [
        ProblemImportIssueResponse(index=issue.index, code=issue.code, message=issue.message)
        for issue in inspection.issues
    ]
    for problem_index, existing_problem_id, existing_title in _existing_bank_content_duplicates(
        session, inspection.problems
    ):
        file_index = (
            inspection.problem_indices[problem_index - 1]
            if len(inspection.problem_indices) == len(inspection.problems)
            else problem_index
        )
        issues.append(ProblemImportIssueResponse(
            index=file_index,
            message=(
                f"Nội dung problem #{file_index} trùng với bài nguồn hiện có "
                f"(ID {existing_problem_id}: \"{existing_title}\")"
            ),
        ))
    for problem_index, slugs in _unknown_tag_issues(session, inspection.problems):
        file_index = (
            inspection.problem_indices[problem_index - 1]
            if len(inspection.problem_indices) == len(inspection.problems)
            else problem_index
        )
        issues.append(ProblemImportIssueResponse(
            index=file_index,
            code=inspection.problems[problem_index - 1].report,
            message=f"Problem #{file_index}: tag không tồn tại: {', '.join(slugs)}",
        ))
    testcases = [testcase for item in inspection.problems for testcase in item.testcases]
    sample_count = sum(testcase.is_sample for testcase in testcases)
    return ProblemImportPreviewResponse(
        valid=not issues and inspection.problem_count > 0,
        problem_count=inspection.problem_count,
        ready_problem_count=len(inspection.problems),
        testcase_count=len(testcases),
        sample_testcase_count=sample_count,
        hidden_testcase_count=len(testcases) - sample_count,
        issues=issues,
    )

def get_bank_problem(session: Session, problem_id: int, current_user: User) -> ProblemDetailResponse:
    problem = session.get(Problem, problem_id)
    if problem is None or problem.exam_id is not None:
        raise NotFoundError("Không tìm thấy bài tập nguồn")
    if problem.lesson_id is not None:
        lesson = session.get(Lesson, problem.lesson_id)
        if lesson is None:
            raise NotFoundError("Không tìm thấy buổi học của bài tập")
        return get_problem_detail(session, lesson.course_id, lesson.lesson_id, problem_id, current_user)
    return _build_problem_detail_response(session, problem, course_id=None)


def _roadmap_problem_id(problem: Problem) -> int:
    """Id dùng để tra ``in_roadmap``: bản sao trong lớp tính theo bài ngân hàng còn liên kết.

    Chỉ để hiển thị. Luật chặn tắt/xoá bài trong chặng vẫn xét theo id của chính bài đó.
    """
    return problem.source_problem_id or problem.problem_id


def _is_in_stage(session: Session, problem_id: int) -> bool:
    """Bài nằm trong một chặng bất kỳ, kể cả chặng nháp."""
    return session.exec(
        select(RoadmapItem.item_id).where(RoadmapItem.problem_id == problem_id).limit(1)
    ).first() is not None


def _published_problem_ids(session: Session, problem_ids: list[int]) -> set[int]:
    """Các bài (trong ``problem_ids``) thuộc chặng đang công bố; luôn một truy vấn."""
    return set(session.exec(
        select(RoadmapItem.problem_id)
        .join(RoadmapStage, RoadmapStage.stage_id == RoadmapItem.stage_id)
        .where(RoadmapItem.problem_id.in_(problem_ids), RoadmapStage.status == "published")
    ).all())


def _get_bank_problem_for_update(
    session: Session, problem_id: int, *, lock_stage: bool = True
) -> Problem:
    """Bài ngân hàng, đã khoá dòng tới hết transaction (SQLite bỏ qua ``FOR UPDATE``).

    - ``roadmap_stage`` chứa bài: để không đua với lúc Admin công bố chặng. Dùng ``FOR NO KEY
      UPDATE`` để không chặn sinh viên mở chặng (khoá FK của ``student_stage``). Luôn khoá chặng
      trước, bài sau, cùng thứ tự với API quản lý chặng, để không deadlock.
    - ``problem``: thêm bài nộp hoặc thêm bài vào chặng phải giữ khoá trên dòng này nên phải chờ.

    Bài có thể vừa vào chặng giữa hai lần khoá, nên nơi gọi phải đọc bài đang ở chặng nào SAU
    hàm này, và không khoá thêm chặng nữa.
    """
    if lock_stage:
        session.exec(
            select(RoadmapStage.stage_id)
            .join(RoadmapItem, RoadmapItem.stage_id == RoadmapStage.stage_id)
            .where(RoadmapItem.problem_id == problem_id)
            .with_for_update(key_share=True, of=RoadmapStage)
        ).first()
    problem = session.get(Problem, problem_id, with_for_update=True, populate_existing=True)
    if problem is None or not is_bank_problem(problem):
        raise NotFoundError("Không tìm thấy bài tập nguồn")
    return problem


def update_bank_problem(session: Session, problem_id: int, data: ProblemUpdateRequest) -> ProblemDetailResponse:
    problem = _get_bank_problem_for_update(
        session, problem_id,
        lock_stage=data.practice_enabled is False or data.testcases is not None,
    )
    _apply_problem_update(session, problem, data, keep_schedule=False)
    session.add(problem)
    session.commit()
    session.refresh(problem)
    return _build_problem_detail_response(session, problem, course_id=None)

def delete_bank_problem(session: Session, problem_id: int) -> None:
    problem = _get_bank_problem_for_update(session, problem_id)
    if _has_submissions(session, problem_id):
        raise ConflictError("Bài đã có bài nộp, không thể xoá")
    if _is_in_stage(session, problem_id):
        raise ConflictError("Bài đang nằm trong một chặng của lộ trình, hãy gỡ khỏi chặng trước khi xoá")
    try:
        # Trước khi xoá: CASCADE làm mất problem_solve, sync ghi lại sẽ tính lửa cho bài giải cũ
        _unlink_copies(session, problem_id)
        for testcase in session.exec(select(Testcase).where(Testcase.problem_id == problem_id)).all():
            session.delete(testcase)
        tag_service.delete_problem_tags(session, problem_id)
        session.delete(problem)
        session.commit()
    except IntegrityError as exc:
        # Chặng hoặc bài nộp mới chen vào sau lúc kiểm tra: khoá ngoại chặn xoá
        session.rollback()
        raise ConflictError(
            "Bài vừa được thêm vào chặng hoặc vừa có bài nộp, vui lòng tải lại rồi thử lại"
        ) from exc


def list_problems(
    session: Session,
    current_user: User,
    *,
    q: str | None,
    level: str | None,
    course_id: str | None,
    page: int,
    page_size: int,
    bank_only: bool = False,
    has_testcases: bool = False,
    tags: list[str] | None = None,
) -> ProblemListResponse:
    filters = []
    if current_user.role_id == Role.TEACHER:
        own_course_lesson_ids = select(Lesson.lesson_id).join(
            Course, Course.course_id == Lesson.course_id
        ).where(Course.created_by == current_user.user_id)
        filters.append(
            or_(
                and_(*BANK_PROBLEM_FILTER),
                Problem.lesson_id.in_(own_course_lesson_ids),
            )
        )
    else:
        # Bài trong bài kiểm tra chỉ xem qua trang bài kiểm tra
        filters.append(Problem.exam_id.is_(None))
    if q and q.strip():
        keyword = f"%{q.strip()}%"
        # Tìm theo cả tên bài lẫn mã bài (report, trả ra dưới tên `code`)
        filters.append(or_(Problem.title.ilike(keyword), Problem.report.ilike(keyword)))
    if level is not None:
        filters.append(Problem.level == level)
    if tags:
        # Đề có ít nhất một tag trong danh sách; slug lạ thì 422
        tag_ids = [tag.tag_id for tag in tag_service.resolve_tags(session, dict.fromkeys(tags))]
        filters.append(Problem.problem_id.in_(
            select(ProblemTag.problem_id).where(ProblemTag.tag_id.in_(tag_ids))
        ))
    if course_id is not None:
        filters.append(
            Problem.lesson_id.in_(
                select(Lesson.lesson_id).where(Lesson.course_id == course_id)
            )
        )
    # Lọc ở DB (không lọc phía client) để phân trang/total khớp với danh sách hiển thị
    if bank_only:
        filters.extend(BANK_PROBLEM_FILTER)
    if has_testcases:
        filters.append(Problem.total_number_testcase > 0)

    total = session.exec(
        select(func.count())
        .select_from(Problem)
        .where(*filters)
    ).one()
    rows = session.exec(
        select(Problem)
        .where(*filters)
        .order_by(Problem.problem_id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    problem_ids = [problem.problem_id for problem in rows]
    tags_of = tag_service.tags_by_problem(session, problem_ids)
    # Trạng thái luyện tập chỉ dành cho người quản lý đề
    show_practice = current_user.role_id in (Role.ADMIN, Role.TEACHER)
    in_roadmap = (
        _published_problem_ids(session, [_roadmap_problem_id(problem) for problem in rows])
        if show_practice else set()
    )
    return ProblemListResponse(
        items=[
            {
                "id": problem.problem_id,
                "code": problem.report,
                "title": problem.title,
                "level": problem.level,
                "lesson_id": problem.lesson_id,
                "total_number_testcase": problem.total_number_testcase,
                "tags": tags_of[problem.problem_id],
                "supported_languages": problem_languages(problem),
                "practice_enabled": problem.practice_enabled if show_practice else None,
                "in_roadmap": _roadmap_problem_id(problem) in in_roadmap if show_practice else None,
            }
            for problem in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


def lesson_problem_window(lesson: Lesson) -> tuple[datetime, datetime]:
    """Lịch của bài trong buổi luôn theo buổi: 00:00 ngày bắt đầu -> 23:59:59 ngày kết thúc (giờ VN)."""
    return vn_day_start(lesson.start_date), vn_day_end(lesson.end_date)


def sync_problem_schedule(session: Session, lesson: Lesson) -> None:
    """Đồng bộ một chiều Lesson -> Problem. Không commit: để hàm gọi commit chung một transaction."""
    start_dt, end_dt = lesson_problem_window(lesson)
    for problem in session.exec(select(Problem).where(Problem.lesson_id == lesson.lesson_id)).all():
        problem.start_datetime = start_dt
        problem.end_datetime = end_dt
        session.add(problem)


def _lock_bank_sources(session: Session, problem_ids: list[int]) -> list[int]:
    """Khoá các bài ngân hàng liên quan tới việc sao chép, trả id theo thứ tự khoá.

    Gồm bài ngân hàng được chọn và bài nguồn của các bản sao được chọn (đổi chữ ký ở ngân hàng
    cắt liên kết của bản sao). ``FOR KEY SHARE`` chờ Admin đang sửa/xoá bài nhưng không chặn sinh
    viên nộp bài. Không khoá bài của lớp, để không chờ chéo với lúc xoá lớp học.

    Tắt autoflush: Admin khoá bài ngân hàng rồi mới ghi bản sao, nên thay đổi đang chờ trên bài
    của buổi học (vd lịch mới) phải ghi sau khoá này, nếu không sẽ deadlock.
    """
    sources = select(Problem.source_problem_id).where(
        Problem.problem_id.in_(problem_ids), Problem.source_problem_id.is_not(None)
    )
    with session.no_autoflush:
        return list(session.exec(
            select(Problem.problem_id)
            .where(
                *BANK_PROBLEM_FILTER,
                or_(Problem.problem_id.in_(problem_ids), Problem.problem_id.in_(sources)),
            )
            .order_by(Problem.problem_id)
            .with_for_update(read=True, key_share=True)
        ).all())


def copy_problems_to_lesson(
    session: Session, problem_ids: list[int], lesson: Lesson, current_user: User
) -> list[Problem]:
    """Gắn bài vào buổi: bài đã ở buổi này giữ nguyên, bài ở buổi khác được SAO CHÉP
    (problem_id mới, Submission cũ không đi theo).

    ``source_problem_id`` của bản sao luôn trỏ tới bài ngân hàng: chính bài gốc nếu nó ở ngân
    hàng, còn không thì lấy nguồn của bài gốc (rỗng nếu bài gốc không còn nối với bài nào).
    """
    problem_ids = list(dict.fromkeys(problem_ids))   # bỏ id trùng, giữ thứ tự
    if not problem_ids:
        return []
    # Khoá trước rồi mới đọc: bài và testcase luôn cùng một phiên bản
    _lock_bank_sources(session, problem_ids)
    assert_can_copy_problems(session, problem_ids, current_user, lesson.lesson_id)

    sources, testcases_by_source = load_copy_sources(session, problem_ids)

    start_dt, end_dt = lesson_problem_window(lesson)
    result: list[Problem] = []
    for pid in problem_ids:
        src = sources[pid]
        if src.lesson_id == lesson.lesson_id:
            result.append(src)
            continue
        result.append(clone_problem(
            session, src, testcases_by_source[pid], start_dt, end_dt, lesson_id=lesson.lesson_id,
        ))
    return result


def load_copy_sources(
    session: Session, problem_ids: list[int]
) -> tuple[dict[int, Problem], dict[int, list[Testcase]]]:
    """Bài nguồn và testcase của chúng; báo lỗi nếu có bài chưa có testcase.

    Nơi gọi khoá bằng ``_lock_bank_sources`` trước khi kiểm tra quyền sao chép.
    """
    sources = {p.problem_id: p for p in session.exec(
        select(Problem).where(Problem.problem_id.in_(problem_ids))
        .execution_options(populate_existing=True)
    ).all()}
    testcases_by_source: dict[int, list[Testcase]] = {pid: [] for pid in problem_ids}
    for tc in session.exec(
        select(Testcase).where(Testcase.problem_id.in_(problem_ids)).order_by(Testcase.testcase_id)
    ).all():
        testcases_by_source[tc.problem_id].append(tc)
    if any(not testcases_by_source[pid] for pid in problem_ids):
        raise InvalidFormatError("Problem phải có ít nhất một testcase trước khi gắn vào Lesson")
    return sources, testcases_by_source


def clone_problem(
    session: Session, src: Problem, testcases: list[Testcase],
    start_dt: datetime, end_dt: datetime, *,
    lesson_id: int | None = None, exam_id: int | None = None,
) -> Problem:
    """Sao chép một bài (kèm tag, testcase) sang buổi học hoặc bài kiểm tra. Không commit."""
    clone = Problem(
        lesson_id=lesson_id, exam_id=exam_id, title=src.title, function_name=src.function_name,
        signature=src.signature, description=src.description,
        time_limit_seconds=src.time_limit_seconds,
        constraints=src.constraints, level=src.level, hint=src.hint,
        complexity=src.complexity, start_datetime=start_dt, end_datetime=end_dt,
        total_number_testcase=len(testcases), report=src.report,
        source_problem_id=src.problem_id if is_bank_problem(src) else src.source_problem_id,
    )
    session.add(clone)
    session.flush()
    tag_service.copy_problem_tags(session, src.problem_id, clone.problem_id)
    for tc in testcases:
        session.add(Testcase(
            problem_id=clone.problem_id, input=tc.input, expected_output=tc.expected_output,
            is_sample=tc.is_sample,
        ))
    return clone


def _build_problem_detail_response(
    session: Session,
    problem: Problem,
    course_id: str | None,
    is_student: bool = False,
) -> ProblemDetailResponse:
    testcases = session.exec(
        select(Testcase)
        .where(Testcase.problem_id == problem.problem_id)
        .order_by(Testcase.testcase_id)
    ).all()
    if is_student:
        testcases = [t for t in testcases if t.is_sample]

    submitted_count = None if is_student else session.exec(
        select(func.count(Submission.submission_id))
        .where(Submission.problem_id == problem.problem_id)
    ).one()

    starters = problem_starter_codes(problem)

    return ProblemDetailResponse(
        id=problem.problem_id, lesson_id=problem.lesson_id, course_id=course_id,
        code=problem.report, title=problem.title, signature=problem.signature,
        function_name=problem.function_name,
        tags=tag_service.tags_by_problem(session, [problem.problem_id])[problem.problem_id],
        description=problem.description,
        constraints=problem.constraints, level=problem.level, hint=problem.hint,
        complexity=problem.complexity, time_limit_seconds=problem.time_limit_seconds,
        total_number_testcase=problem.total_number_testcase,
        start_datetime=problem.start_datetime, end_datetime=problem.end_datetime,
        starter_code=starters.get("python", ""),
        starter_codes=starters,
        submitted_count=submitted_count,
        testcases=[
            {"id": t.testcase_id, **testcase_to_api_values(t), "is_sample": t.is_sample}
            for t in testcases
        ],
        supported_languages=problem_languages(problem),
        practice_enabled=None if is_student else problem.practice_enabled,
        in_roadmap=(
            None if is_student
            else bool(_published_problem_ids(session, [_roadmap_problem_id(problem)]))
        ),
    )


def get_problem_detail(
    session: Session, course_id: str, lesson_id: int, problem_id: int, current_user: User
) -> ProblemDetailResponse:
    get_viewable_course(session, course_id, current_user)
    lesson = get_lesson_in_course(session, course_id, lesson_id)
    problem = get_problem_in_lesson(session, lesson, problem_id)

    is_student = current_user.role_id == Role.STUDENT
    if is_student and as_utc(problem.start_datetime) > now_utc():
        raise NotFoundError("Không tìm thấy bài tập trong buổi học")
    return _build_problem_detail_response(session, problem, course_id, is_student)


def _has_submissions(session: Session, problem_id: int) -> bool:
    return session.exec(select(Submission.submission_id).where(Submission.problem_id == problem_id).limit(1)).first() is not None


def _assert_grading_editable(session: Session, problem: Problem, locked_message: str) -> None:
    """Chặn sửa testcase / giới hạn thời gian khi việc đó làm sai lệch kết quả chấm.

    - Bài trong buổi học: khoá hẳn khi đã có bài nộp (``locked_message``), để điểm không lệch.
    - Bài ngân hàng: chỉ khoá khi còn bài đang chấm; bài đã chấm xong lưu tổng testcase riêng.
    """
    if not is_bank_problem(problem):
        if _has_submissions(session, problem.problem_id):
            raise ConflictError(locked_message)
        return
    active = session.exec(
        select(Submission.submission_id)
        .where(
            Submission.problem_id == problem.problem_id,
            Submission.status.in_(ACTIVE_STATUSES),
        )
        .limit(1)
    ).first()
    if active is not None:
        raise ConflictError("Bài còn bài nộp đang chấm, vui lòng thử lại sau khi chấm xong")


def testcase_content(testcase: Testcase) -> tuple[str, str]:
    """Nội dung chấm của testcase ở dạng JSON chuẩn hoá, không gồm ``is_sample`` và id."""
    return (
        encode_json(decode_testcase_value(testcase.input)),
        encode_json(decode_testcase_value(testcase.expected_output)),
    )


def mark_testcases_changed(problem: Problem, *, content_changed: bool = True) -> None:
    """Gọi mỗi khi testcase của bài thực sự đổi. Không commit.

    - Bài ngân hàng: ghi mốc sửa, kể cả khi chỉ đổi ``is_sample``.
    - Bài trong buổi học: đổi nội dung thì đã là bài khác, nên cắt liên kết với bài nguồn;
      chỉ đổi ``is_sample`` (``content_changed=False``) thì giữ liên kết.
    """
    if is_bank_problem(problem):
        problem.testcases_updated_at = now_utc()
    elif content_changed:
        problem.source_problem_id = None


def _get_admin_testcase_problem(session: Session, problem_id: int) -> Problem:
    """Đề nguồn trong ngân hàng (Admin). Bản sao đã gắn vào buổi học do giảng viên chủ lớp quản lý."""
    problem = _get_bank_problem_for_update(session, problem_id)
    _assert_grading_editable(session, problem, TESTCASES_LOCKED_MESSAGE)
    return problem


def _refresh_problem_testcase_count(session: Session, problem: Problem) -> None:
    session.flush()
    problem.total_number_testcase = session.exec(
        select(func.count()).select_from(Testcase).where(Testcase.problem_id == problem.problem_id)
    ).one()
    session.add(problem)


def _admin_testcase_to_storage(problem: Problem, data: AdminTestcaseMutation) -> dict:
    signature = require_problem_signature(problem)
    return signature_testcase_to_storage(data.model_dump(), signature)


def add_admin_testcase(
    session: Session, problem_id: int, data: AdminTestcaseMutation, current_user: User,
) -> ProblemDetailResponse:
    problem = _get_admin_testcase_problem(session, problem_id)
    stored = _admin_testcase_to_storage(problem, data)
    testcase_count = session.exec(
        select(func.count()).select_from(Testcase).where(Testcase.problem_id == problem_id)
    ).one()
    if testcase_count >= MAX_PROBLEM_TESTCASES:
        raise ConflictError(f"Problem chỉ được có tối đa {MAX_PROBLEM_TESTCASES} testcase")
    session.add(Testcase(problem_id=problem_id, **stored))
    mark_testcases_changed(problem)
    _refresh_problem_testcase_count(session, problem)
    session.commit()
    return get_bank_problem(session, problem_id, current_user)


def update_admin_testcase(
    session: Session, problem_id: int, testcase_id: int,
    data: AdminTestcaseMutation, current_user: User,
) -> ProblemDetailResponse:
    problem = _get_admin_testcase_problem(session, problem_id)
    stored = _admin_testcase_to_storage(problem, data)
    testcase = session.get(Testcase, testcase_id)
    if testcase is None or testcase.problem_id != problem_id:
        raise NotFoundError("Không tìm thấy testcase trong bài tập")
    current_testcases = session.exec(
        select(Testcase).where(Testcase.problem_id == problem_id)
    ).all()
    if len(current_testcases) >= MIN_PROBLEM_TESTCASES:
        validate_testcase_coverage([
            {"is_sample": data.is_sample if item.testcase_id == testcase_id else item.is_sample}
            for item in current_testcases
        ])
    before = (*testcase_content(testcase), testcase.is_sample)
    for field, value in stored.items():
        setattr(testcase, field, value)
    if (*testcase_content(testcase), testcase.is_sample) != before:
        mark_testcases_changed(problem)
    session.add(testcase)
    session.commit()
    return get_bank_problem(session, problem_id, current_user)


def delete_admin_testcase(session: Session, problem_id: int, testcase_id: int) -> None:
    problem = _get_admin_testcase_problem(session, problem_id)
    testcase = session.get(Testcase, testcase_id)
    if testcase is None or testcase.problem_id != problem_id:
        raise NotFoundError("Không tìm thấy testcase trong bài tập")
    current_testcases = session.exec(
        select(Testcase).where(Testcase.problem_id == problem_id)
    ).all()
    if len(current_testcases) >= MIN_PROBLEM_TESTCASES:
        validate_testcase_coverage(
            [item for item in current_testcases if item.testcase_id != testcase_id]
        )
    elif len(current_testcases) <= 1:
        # Áp dụng cho mọi bài, nên bài ở chặng công bố cũng không bao giờ còn 0 testcase
        raise ConflictError("Bài tập phải có ít nhất một testcase")
    session.delete(testcase)
    mark_testcases_changed(problem)
    _refresh_problem_testcase_count(session, problem)
    session.commit()


def _replace_testcases(session: Session, problem: Problem, items: list[dict]) -> None:
    _assert_grading_editable(session, problem, TESTCASES_LOCKED_MESSAGE)
    validate_testcase_coverage(items)
    current = session.exec(
        select(Testcase)
        .where(Testcase.problem_id == problem.problem_id)
        .order_by(Testcase.testcase_id)
    ).all()
    replacements = [Testcase(problem_id=problem.problem_id, **item) for item in items]
    # So theo nội dung và thứ tự: thay bằng đúng bộ cũ thì bản sao vẫn là bài nguồn
    mark_testcases_changed(problem, content_changed=(
        [testcase_content(tc) for tc in current] != [testcase_content(tc) for tc in replacements]
    ))
    for tc in current:
        session.delete(tc)
    session.flush()
    session.add_all(replacements)
    problem.total_number_testcase = len(items)
    session.add(problem)


def _testcases_changed(session: Session, problem: Problem, items: list) -> bool:
    """So khớp bộ testcase gửi lên với bộ đang lưu, theo đúng thứ tự."""
    current = session.exec(
        select(Testcase)
        .where(Testcase.problem_id == problem.problem_id)
        .order_by(Testcase.testcase_id)
    ).all()
    if len(current) != len(items):
        return True
    for stored, incoming in zip(current, items, strict=True):
        new = testcase_to_storage(incoming.model_dump())
        if (
            stored.input != new["input"]
            or stored.expected_output != new["expected_output"]
            or stored.is_sample != new["is_sample"]
        ):
            return True
    return False


def _validate_stored_testcases(session: Session, problem: Problem, signature) -> None:
    """Đổi chữ ký mà không gửi testcase mới: testcase đang lưu phải khớp chữ ký mới."""
    stored = session.exec(
        select(Testcase)
        .where(Testcase.problem_id == problem.problem_id)
        .order_by(Testcase.testcase_id)
    ).all()
    for index, testcase in enumerate(stored, start=1):
        validate_testcase(
            signature,
            decode_testcase_value(testcase.input),
            decode_testcase_value(testcase.expected_output),
            f"Testcase #{index}",
        )


_NULLABLE_UPDATE_FIELDS = {"hint", "complexity", "report"}
GRADING_LOCKED_MESSAGE = "Bài đã có bài nộp, không thể sửa thông tin ảnh hưởng đến chấm"
LEGACY_CONVERSION_MESSAGE = "Bài tập cũ cần gửi kèm testcases JSON khi thêm signature"


def _unlink_copies(session: Session, bank_problem_id: int) -> None:
    """Cắt mọi bản sao trên lớp khỏi bài ngân hàng sắp bị xoá hoặc vừa đổi chữ ký. Không commit.

    Cả hai trường hợp chỉ xảy ra khi chưa ai nộp trực tiếp, nên mọi ``problem_solve`` của bài
    ngân hàng đều đến từ bản sao: chuyển sang id bản sao. Không xoá rồi chờ ``sync_progress``
    ghi lại, vì dòng ghi lại luôn có ``counts_for_streak = true``, làm bài giải cũ được tính lửa.

    Bài gốc chỉ là một lần giải, nên chỉ bản sao có giờ nộp bằng ``first_solved_at`` của nó giữ
    nguyên cờ, bản sao còn lại là ``false``: giải hai bản sao ở hai ngày không thêm ngày lửa.
    """
    # So sánh ngay trong SQL: hai cột cùng kiểu UTCDateTime nên đúng cả trên SQLite lẫn PostgreSQL
    first_solved_at = func.min(Submission.submitted_datetime)
    solved_copies = (
        select(
            Submission.student_id,
            Submission.problem_id,
            first_solved_at,
            case(
                (first_solved_at == ProblemSolve.first_solved_at, ProblemSolve.counts_for_streak),
                else_=false(),
            ),
        )
        .join(Problem, Problem.problem_id == Submission.problem_id)
        .join(ProblemSolve, ProblemSolve.student_id == Submission.student_id)
        .where(
            Problem.source_problem_id == bank_problem_id,
            ProblemSolve.problem_id == bank_problem_id,
            Submission.status == "accepted",
        )
        .group_by(
            Submission.student_id, Submission.problem_id,
            ProblemSolve.first_solved_at, ProblemSolve.counts_for_streak,
        )
    )
    session.exec(insert(ProblemSolve).from_select(
        ["student_id", "problem_id", "first_solved_at", "counts_for_streak"], solved_copies
    ))
    session.exec(delete(ProblemSolve).where(ProblemSolve.problem_id == bank_problem_id))
    session.exec(
        update(Problem)
        .where(Problem.source_problem_id == bank_problem_id)
        .values(source_problem_id=None)
    )


def _apply_problem_update(
    session: Session, problem: Problem, data: ProblemUpdateRequest, *, keep_schedule: bool,
) -> None:
    """Áp dụng PATCH cho bài bank hoặc bài trong Lesson. Không commit.

    ``keep_schedule``: bài trong Lesson lấy lịch theo Lesson, bỏ qua lịch gửi lên.
    Chỉ chặn (409) khi chữ ký, testcase hoặc giới hạn thời gian thực sự khác giá trị đang lưu:
    client gửi lại nguyên trạng các field này trong mọi lần lưu. Chữ ký luôn khoá khi đã có bài
    nộp; testcase và giới hạn thời gian theo ``_assert_grading_editable``.
    """
    in_bank = is_bank_problem(problem)
    excluded = {"testcases", "signature", "tags"}
    if keep_schedule:
        excluded |= {"start_datetime", "end_datetime"}
    if not in_bank:
        excluded.add("practice_enabled")  # chỉ có nghĩa với bài ngân hàng
    updates = data.model_dump(exclude_unset=True, exclude=excluded)

    signature_changed = data.signature is not None and data.signature != problem.signature
    target_signature = data.signature if data.signature is not None else problem.signature
    if data.testcases is not None or signature_changed:
        if target_signature is None:
            raise ConflictError(LEGACY_PROBLEM_MESSAGE)
        if problem.signature is None and data.testcases is None:
            # Testcase của đề cũ là stdin/stdout, không thể khớp chữ ký nào
            raise ConflictError(LEGACY_CONVERSION_MESSAGE)
        signature = parse_signature(target_signature)
        if data.testcases is not None:
            validate_signature_testcases(data.testcases, signature)
        else:
            _validate_stored_testcases(session, problem, signature)
    testcases_changed = data.testcases is not None and _testcases_changed(session, problem, data.testcases)
    time_limit_changed = (
        updates.get("time_limit_seconds") is not None
        and updates["time_limit_seconds"] != problem.time_limit_seconds
    )
    if signature_changed and _has_submissions(session, problem.problem_id):
        raise ConflictError(GRADING_LOCKED_MESSAGE)
    if testcases_changed or time_limit_changed:
        _assert_grading_editable(session, problem, GRADING_LOCKED_MESSAGE)
    if (
        updates.get("practice_enabled") is False
        and problem.practice_enabled
        and _published_problem_ids(session, [problem.problem_id])
    ):
        raise ConflictError("Bài đang nằm trong chặng đã công bố, không thể tắt luyện tập")
    if not keep_schedule and (
        updates.get("start_datetime") is not None or updates.get("end_datetime") is not None
    ):
        validate_problem_schedule(
            updates.get("start_datetime") or problem.start_datetime,
            updates.get("end_datetime") or problem.end_datetime,
        )
    tags = tag_service.resolve_tags(session, data.tags) if data.tags is not None else None

    for field, value in updates.items():
        if value is not None or field in _NULLABLE_UPDATE_FIELDS:
            setattr(problem, field, value)
    if signature_changed:
        problem.signature = data.signature
        problem.function_name = signature.function_name
        # Chữ ký khác thì bản sao và bài nguồn không còn là một bài
        if in_bank:
            _unlink_copies(session, problem.problem_id)
        else:
            problem.source_problem_id = None
    # Gửi lại đúng bộ testcase đang có thì không cần ghi lại.
    if testcases_changed:
        _replace_testcases(session, problem, [
            signature_testcase_to_storage(t.model_dump(), signature, f"Testcase #{index}")
            for index, t in enumerate(data.testcases, start=1)
        ])
    if tags is not None:
        tag_service.set_problem_tags(session, problem.problem_id, tags)


def update_problem(
    session: Session, course_id: str, lesson_id: int, problem_id: int,
    data: ProblemUpdateRequest, current_user: User,
) -> ProblemDetailResponse:
    get_manageable_course(course_id, session, current_user, "Bạn không có quyền sửa bài tập")
    lesson = get_lesson_in_course(session, course_id, lesson_id)
    problem = get_problem_in_lesson(session, lesson, problem_id)
    _apply_problem_update(session, problem, data, keep_schedule=True)
    session.add(problem)
    session.commit()
    session.refresh(problem)
    return get_problem_detail(session, course_id, lesson_id, problem_id, current_user)


def replace_testcases(
    session: Session, course_id: str, lesson_id: int, problem_id: int,
    items: list[dict], current_user: User,
) -> ProblemDetailResponse:
    get_manageable_course(course_id, session, current_user, "Bạn không có quyền sửa testcase")
    lesson = get_lesson_in_course(session, course_id, lesson_id)
    problem = get_problem_in_lesson(session, lesson, problem_id)
    if _has_submissions(session, problem.problem_id):
        raise ConflictError(TESTCASES_LOCKED_MESSAGE)
    signature = require_problem_signature(problem)
    _replace_testcases(session, problem, [
        signature_testcase_to_storage(item, signature, f"Testcase #{index}")
        for index, item in enumerate(items, start=1)
    ])
    session.commit()
    session.refresh(problem)
    return get_problem_detail(session, course_id, lesson_id, problem_id, current_user)


def delete_problem(
    session: Session, course_id: str, lesson_id: int, problem_id: int, current_user: User
) -> None:
    get_manageable_course(course_id, session, current_user, "Bạn không có quyền xoá bài tập")
    lesson = get_lesson_in_course(session, course_id, lesson_id)
    problem = get_problem_in_lesson(session, lesson, problem_id)
    if _has_submissions(session, problem_id):
        raise ConflictError("Bài đã có bài nộp, không thể xoá")
    # Attached problems are lesson-specific clones. Remove the clone and its
    # testcases; the source bank/course problem remains untouched.
    for testcase in session.exec(
        select(Testcase).where(Testcase.problem_id == problem.problem_id)
    ).all():
        session.delete(testcase)
    tag_service.delete_problem_tags(session, problem.problem_id)
    session.flush()
    session.delete(problem)
    refresh_assignment_count(session, lesson)
    session.commit()
