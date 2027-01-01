"""Quản lý lộ trình luyện tập (Admin).

Chỉ đụng tới chặng và danh sách bài của chặng; không hàm nào sửa ``problem_solve`` hay
``student_stage``, nên đổi lộ trình không làm sinh viên mất tiến độ.
"""

from collections import defaultdict
from collections.abc import Iterable

from sqlalchemy import delete, func
from sqlmodel import Session, col, select

from app.core.exceptions import ConflictError, InvalidFormatError, NotFoundError
from app.models import Problem, ProblemSolve, RoadmapItem, RoadmapStage, StudentStage
from app.modules.practice.schemas import (
    AdminStageItem,
    AdminStageResponse,
    PublishIssue,
    RoadmapHealthResponse,
    StageCreateRequest,
    StageHealth,
    StageItemsRequest,
    StageReorderRequest,
    StageUpdateRequest,
)
from app.modules.problems.bank import BANK_PROBLEM_FILTER

MIN_PRACTICE_PROBLEMS = 3
MIN_APPLY_PROBLEMS = 3
# Sinh viên còn ít bài mới hơn mức này thì ngân hàng đề sắp cạn với họ
LOW_PROBLEM_THRESHOLD = 7

_ISSUE_MESSAGES = {
    "MISSING_PRACTICE": "cần ít nhất {required} bài luyện tay (hiện có {current})",
    "MISSING_APPLY": "cần ít nhất {required} bài vận dụng (hiện có {current})",
    "MISSING_READING_VI": "thiếu bài đọc tiếng Việt",
    "MISSING_READING_EN": "thiếu bài đọc tiếng Anh",
    "PROBLEM_DISABLED": "bài '{title}' đang tắt luyện tập",
    "PROBLEM_NO_TESTCASE": "bài '{title}' chưa có testcase",
}


# ─── Đọc và khoá dữ liệu ──────────────────────────────────────────────────────


def _lock_roadmap(session: Session) -> None:
    """Khoá mọi chặng để các thao tác sửa lộ trình chạy lần lượt.

    Phải gọi trước khi đọc dữ liệu dùng để kiểm tra: ở READ COMMITTED, câu đọc sau khi có
    khoá mới thấy thay đổi của request vừa chạy xong. ``FOR NO KEY UPDATE`` không xung đột với
    ``FOR KEY SHARE`` mà khoá ngoại lấy khi chèn ``student_stage``, nên sinh viên vẫn mở được
    chặng trong lúc Admin sửa. SQLite bỏ qua mệnh đề khoá.
    """
    session.exec(
        select(RoadmapStage.stage_id)
        .order_by(col(RoadmapStage.stage_id))
        .with_for_update(key_share=True)
    ).all()


def _ordered_stages(session: Session) -> list[RoadmapStage]:
    return list(session.exec(
        select(RoadmapStage).order_by(col(RoadmapStage.position), col(RoadmapStage.stage_id))
    ).all())


def _locked_stage(session: Session, stage_id: int) -> RoadmapStage:
    _lock_roadmap(session)
    stage = session.get(RoadmapStage, stage_id)
    if stage is None:
        raise NotFoundError("Không tìm thấy chặng")
    return stage


def _lock_problems(session: Session, *conditions) -> list[Problem]:
    """Khoá ``FOR SHARE`` để bài không bị xoá hoặc sửa cho tới khi lưu xong.

    Chỉ gọi sau khi đã khoá chặng (thứ tự chung: chặng rồi tới bài, theo ``problem_id``).
    ``populate_existing`` nạp lại bài đã có sẵn trong session, nếu không sẽ kiểm tra trên giá
    trị đọc từ trước khi có khoá.
    """
    return list(session.exec(
        select(Problem)
        .where(*conditions)
        .order_by(col(Problem.problem_id))
        .with_for_update(read=True)
        .execution_options(populate_existing=True)
    ).all())


def _items_by_stage(
    session: Session, stage_ids: Iterable[int | None]
) -> dict[int, list[AdminStageItem]]:
    rows = session.exec(
        select(
            RoadmapItem.stage_id,
            RoadmapItem.section,
            Problem.problem_id,
            Problem.title,
            Problem.level,
            Problem.practice_enabled,
            Problem.total_number_testcase,
        )
        .join(Problem, col(Problem.problem_id) == col(RoadmapItem.problem_id))
        .where(col(RoadmapItem.stage_id).in_(list(stage_ids)))
        .order_by(col(RoadmapItem.position), col(RoadmapItem.item_id))
    ).all()
    items: dict[int, list[AdminStageItem]] = defaultdict(list)
    for row in rows:
        items[row.stage_id].append(AdminStageItem(
            problem_id=row.problem_id,
            title=row.title,
            level=row.level,
            section=row.section,
            practice_enabled=row.practice_enabled,
            total_number_testcase=row.total_number_testcase,
        ))
    return items


# ─── Điều kiện công bố ────────────────────────────────────────────────────────


def _reading_issues(reading_vi: str, reading_en: str) -> list[PublishIssue]:
    issues = []
    if not reading_vi.strip():
        issues.append(PublishIssue(code="MISSING_READING_VI"))
    if not reading_en.strip():
        issues.append(PublishIssue(code="MISSING_READING_EN"))
    return issues


def _publish_issues(stage: RoadmapStage, items: list[AdminStageItem]) -> list[PublishIssue]:
    issues = []
    practice = sum(item.section == "practice" for item in items)
    apply = sum(item.section == "apply" for item in items)
    if practice < MIN_PRACTICE_PROBLEMS:
        issues.append(PublishIssue(
            code="MISSING_PRACTICE", current=practice, required=MIN_PRACTICE_PROBLEMS
        ))
    if apply < MIN_APPLY_PROBLEMS:
        issues.append(PublishIssue(
            code="MISSING_APPLY", current=apply, required=MIN_APPLY_PROBLEMS
        ))
    issues.extend(_reading_issues(stage.reading_vi, stage.reading_en))
    for item in items:
        if not item.practice_enabled:
            issues.append(PublishIssue(code="PROBLEM_DISABLED", problem_id=item.problem_id))
        if not item.total_number_testcase:
            issues.append(PublishIssue(code="PROBLEM_NO_TESTCASE", problem_id=item.problem_id))
    return issues


def _issues_error(
    prefix: str, issues: list[PublishIssue], items: Iterable[AdminStageItem] = ()
) -> ConflictError:
    """Lỗi 409 kể đủ các điều kiện còn thiếu (``ErrorResponse`` chỉ có ``message``)."""
    titles = {item.problem_id: item.title for item in items}
    reasons = "; ".join(
        _ISSUE_MESSAGES[issue.code].format(
            current=issue.current, required=issue.required, title=titles.get(issue.problem_id)
        )
        for issue in issues
    )
    return ConflictError(f"{prefix}: {reasons}")


# ─── Dựng response ────────────────────────────────────────────────────────────


def _to_response(stage: RoadmapStage, items: list[AdminStageItem]) -> AdminStageResponse:
    return AdminStageResponse(
        **stage.model_dump(), items=items, publish_issues=_publish_issues(stage, items)
    )


def _stage_response(session: Session, stage: RoadmapStage) -> AdminStageResponse:
    session.refresh(stage)
    return _to_response(stage, _items_by_stage(session, [stage.stage_id])[stage.stage_id])


# ─── Chặng ────────────────────────────────────────────────────────────────────


def list_stages(session: Session) -> list[AdminStageResponse]:
    """Mọi chặng theo thứ tự, luôn hai câu truy vấn dù có bao nhiêu chặng."""
    stages = _ordered_stages(session)
    items = _items_by_stage(session, [stage.stage_id for stage in stages])
    return [_to_response(stage, items[stage.stage_id]) for stage in stages]


def create_stage(session: Session, data: StageCreateRequest) -> AdminStageResponse:
    """Tạo chặng nháp ở cuối lộ trình."""
    _lock_roadmap(session)
    last_position = session.exec(select(func.max(RoadmapStage.position))).one() or 0
    stage = RoadmapStage(**data.model_dump(), position=last_position + 1)
    session.add(stage)
    session.commit()
    return _stage_response(session, stage)


def update_stage(
    session: Session, stage_id: int, data: StageUpdateRequest
) -> AdminStageResponse:
    """Sửa các field được gửi; ``null`` là giữ nguyên. Chặng công bố không được mất bài đọc."""
    stage = _locked_stage(session, stage_id)
    changes = data.model_dump(exclude_none=True)
    if stage.status == "published":
        issues = _reading_issues(
            changes.get("reading_vi", stage.reading_vi), changes.get("reading_en", stage.reading_en)
        )
        if issues:
            raise _issues_error("Không thể sửa chặng đang công bố", issues)
    stage.sqlmodel_update(changes)
    session.add(stage)
    session.commit()
    return _stage_response(session, stage)


def delete_stage(session: Session, stage_id: int) -> None:
    """Xoá chặng nháp chưa sinh viên nào mở, rồi dồn lại vị trí các chặng còn lại."""
    stage = _locked_stage(session, stage_id)
    if stage.status == "published":
        raise ConflictError("Không thể xoá chặng đang công bố, hãy gỡ chặng trước")
    # FOR UPDATE chặn việc chèn student_stage và chờ các lần chèn đang dở, nên kết quả kiểm tra
    # dưới đây còn đúng tới lúc xoá; thiếu nó thì CASCADE có thể xoá mất tiến độ vừa ghi.
    session.exec(
        select(RoadmapStage.stage_id).where(RoadmapStage.stage_id == stage_id).with_for_update()
    ).one()
    opened = session.exec(
        select(StudentStage.stage_id).where(StudentStage.stage_id == stage_id).limit(1)
    ).first()
    if opened is not None:
        raise ConflictError("Không thể xoá chặng đã có sinh viên mở")
    session.delete(stage)
    session.flush()
    for position, remaining in enumerate(_ordered_stages(session), start=1):
        remaining.position = position
    session.commit()


def reorder_stages(session: Session, data: StageReorderRequest) -> list[AdminStageResponse]:
    """Đặt lại thứ tự; ``order`` phải chứa mỗi chặng hiện có đúng một lần."""
    _lock_roadmap(session)
    stages = {stage.stage_id: stage for stage in _ordered_stages(session)}
    if len(set(data.order)) != len(data.order):
        raise InvalidFormatError("Thứ tự chặng có chặng bị lặp lại")
    if set(data.order) != stages.keys():
        raise InvalidFormatError("Thứ tự phải gồm đủ và đúng mọi chặng hiện có")
    for position, stage_id in enumerate(data.order, start=1):
        stages[stage_id].position = position
    session.commit()
    return list_stages(session)


# ─── Bài trong chặng ──────────────────────────────────────────────────────────


def _load_bank_items(session: Session, data: StageItemsRequest) -> list[AdminStageItem]:
    """Đổi danh sách gửi lên thành item kèm thông tin bài; 404 nếu có bài ngoài ngân hàng."""
    problem_ids = [item.problem_id for item in data.items]
    problems = {
        problem.problem_id: problem
        for problem in _lock_problems(
            session, col(Problem.problem_id).in_(problem_ids), *BANK_PROBLEM_FILTER
        )
    }
    missing = [str(problem_id) for problem_id in problem_ids if problem_id not in problems]
    if missing:
        raise NotFoundError(f"Không tìm thấy bài trong ngân hàng đề: {', '.join(missing)}")
    return [
        AdminStageItem(
            problem_id=item.problem_id,
            section=item.section,
            **problems[item.problem_id].model_dump(
                include={"title", "level", "practice_enabled", "total_number_testcase"}
            ),
        )
        for item in data.items
    ]


def _ensure_not_in_other_stage(
    session: Session, stage_id: int, items: list[AdminStageItem]
) -> None:
    taken = session.exec(
        select(Problem.title, RoadmapStage.title_vi)
        .select_from(RoadmapItem)
        .join(Problem, col(Problem.problem_id) == col(RoadmapItem.problem_id))
        .join(RoadmapStage, col(RoadmapStage.stage_id) == col(RoadmapItem.stage_id))
        .where(
            col(RoadmapItem.problem_id).in_([item.problem_id for item in items]),
            RoadmapItem.stage_id != stage_id,
        )
        .order_by(col(RoadmapStage.position), col(RoadmapItem.position))
    ).all()
    if taken:
        details = "; ".join(f"bài '{title}' ở chặng '{stage}'" for title, stage in taken)
        raise ConflictError(f"Mỗi bài chỉ thuộc một chặng: {details}")


def replace_items(
    session: Session, stage_id: int, data: StageItemsRequest
) -> AdminStageResponse:
    """Thay toàn bộ bài của chặng. Mọi kiểm tra chạy trước khi xoá danh sách cũ."""
    stage = _locked_stage(session, stage_id)
    items = _load_bank_items(session, data)
    _ensure_not_in_other_stage(session, stage_id, items)
    if stage.status == "published":
        issues = _publish_issues(stage, items)
        if issues:
            raise _issues_error("Không thể sửa chặng đang công bố", issues, items)

    # Xoá xong mới thêm, nếu không bài có ở cả hai danh sách sẽ đụng unique problem_id
    session.exec(delete(RoadmapItem).where(col(RoadmapItem.stage_id) == stage_id))
    session.flush()
    session.add_all(
        RoadmapItem(
            stage_id=stage_id, problem_id=item.problem_id, section=item.section, position=position
        )
        for position, item in enumerate(items, start=1)
    )
    session.commit()
    return _stage_response(session, stage)


# ─── Công bố ──────────────────────────────────────────────────────────────────


def publish_stage(session: Session, stage_id: int) -> AdminStageResponse:
    """Công bố chặng đủ điều kiện; chặng đã công bố thì giữ nguyên."""
    stage = _locked_stage(session, stage_id)
    if stage.status != "published":
        # Chờ request đang tắt hoặc sửa bài của chặng xong rồi mới xét điều kiện công bố
        _lock_problems(session, col(Problem.problem_id).in_(
            select(RoadmapItem.problem_id).where(RoadmapItem.stage_id == stage_id)
        ))
        items = _items_by_stage(session, [stage_id])[stage_id]
        issues = _publish_issues(stage, items)
        if issues:
            raise _issues_error("Chặng chưa đủ điều kiện công bố", issues, items)
        stage.status = "published"
        session.commit()
    return _stage_response(session, stage)


def unpublish_stage(session: Session, stage_id: int) -> AdminStageResponse:
    """Đưa chặng về nháp; tiến độ của sinh viên ở chặng này được giữ lại."""
    stage = _locked_stage(session, stage_id)
    if stage.status != "draft":
        stage.status = "draft"
        session.commit()
    return _stage_response(session, stage)


# ─── Tình trạng lộ trình ──────────────────────────────────────────────────────


def get_health(session: Session) -> RoadmapHealthResponse:
    """Chặng còn thiếu gì, và bao nhiêu sinh viên trong lộ trình sắp hết bài mới."""
    eligible = (
        *BANK_PROBLEM_FILTER,
        col(Problem.practice_enabled).is_(True),
        col(Problem.total_number_testcase) > 0,
    )
    eligible_problems = session.exec(
        select(func.count()).select_from(Problem).where(*eligible)
    ).one()
    solved = (
        select(ProblemSolve.student_id, func.count().label("solved_count"))
        .join(Problem, col(Problem.problem_id) == col(ProblemSolve.problem_id))
        .where(*eligible)
        .group_by(col(ProblemSolve.student_id))
        .subquery()
    )
    # LEFT JOIN để tính cả sinh viên chưa giải bài nào; DISTINCT vì mỗi sinh viên có thể đã
    # mở nhiều chặng
    low_problem_students = session.exec(
        select(func.count(func.distinct(StudentStage.student_id)))
        .select_from(StudentStage)
        .outerjoin(solved, solved.c.student_id == StudentStage.student_id)
        .where(
            eligible_problems - func.coalesce(solved.c.solved_count, 0) < LOW_PROBLEM_THRESHOLD
        )
    ).one()
    return RoadmapHealthResponse(
        stages=[
            StageHealth(**stage.model_dump(include=set(StageHealth.model_fields)))
            for stage in list_stages(session)
        ],
        low_problem_students=low_problem_students,
        eligible_problems=eligible_problems,
    )
