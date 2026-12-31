"""Lộ trình luyện tập dành cho sinh viên.

Cả hai hàm gọi ``sync_progress`` trước tiên, nên tiến độ bị ghi thiếu lúc chấm bài và chặng
vừa được công bố đều được cập nhật ngay khi sinh viên mở trang. ``sync_progress`` commit và làm
hết hạn các đối tượng trong session, vì vậy phải lấy ``user_id`` ra trước.
"""

from collections.abc import Iterable
from uuid import UUID

from sqlalchemy import and_
from sqlmodel import Session, select

from app.core.exceptions import ForbiddenError, NotFoundError
from app.models import Problem, RoadmapItem, RoadmapStage, StudentStage, User
from app.modules.practice.progress import (
    _REQUIRED_SECTIONS,
    solved_problem_ids,
    sync_progress,
)
from app.modules.practice.schemas import (
    RoadmapResponse,
    RoadmapStageSummary,
    StageDetailResponse,
    StageProblem,
    StageStatus,
)
from app.modules.tags import service as tag_service

# Thứ tự học trong một chặng, không phải thứ tự chữ cái
_SECTION_ORDER = {"practice": 0, "apply": 1, "challenge": 2}


class StageLockedError(ForbiddenError):
    """Chặng đang công bố nhưng sinh viên chưa mở được."""

    error_code = "STAGE_LOCKED"


def get_roadmap(session: Session, current_user: User) -> RoadmapResponse:
    """Các chặng đang công bố kèm trạng thái và tiến độ của sinh viên.

    Số truy vấn cố định, không tăng theo số chặng.
    """
    student_id = current_user.user_id
    sync_progress(session, student_id)

    # Chỉ lấy cột cần dùng: bài đọc dài và không hiện ở trang này
    stages = session.exec(
        select(
            RoadmapStage.stage_id, RoadmapStage.position,
            RoadmapStage.title_vi, RoadmapStage.title_en,
            RoadmapStage.summary_vi, RoadmapStage.summary_en,
            StudentStage,
        )
        .outerjoin(StudentStage, _opened_by(student_id))
        .where(RoadmapStage.status == "published")
        .order_by(RoadmapStage.position, RoadmapStage.stage_id)
    ).all()
    items: dict[int, list[tuple[str, int]]] = {stage.stage_id: [] for stage in stages}
    for stage_id, section, problem_id in session.exec(
        select(RoadmapItem.stage_id, RoadmapItem.section, RoadmapItem.problem_id)
        .where(RoadmapItem.stage_id.in_(items))
    ):
        items[stage_id].append((section, problem_id))
    solved_ids = solved_problem_ids(session, student_id)

    summaries = [
        RoadmapStageSummary(
            stage_id=stage.stage_id,
            position=stage.position,
            title_vi=stage.title_vi,
            title_en=stage.title_en,
            summary_vi=stage.summary_vi,
            summary_en=stage.summary_en,
            **_progress_fields(stage.StudentStage, items[stage.stage_id], solved_ids),
        )
        for stage in stages
    ]
    unlocked = [summary.stage_id for summary in summaries if summary.status == "unlocked"]
    return RoadmapResponse(stages=summaries, current_stage_id=unlocked[-1] if unlocked else None)


def get_stage(session: Session, stage_id: int, current_user: User) -> StageDetailResponse:
    """Bài đọc và danh sách bài của một chặng.

    Chặng nháp hoặc không tồn tại thì 404, chặng còn khoá thì 403 ``STAGE_LOCKED``.
    """
    student_id = current_user.user_id
    sync_progress(session, student_id)

    row = session.exec(
        select(RoadmapStage, StudentStage)
        .outerjoin(StudentStage, _opened_by(student_id))
        .where(RoadmapStage.stage_id == stage_id, RoadmapStage.status == "published")
    ).first()
    if row is None:
        raise NotFoundError("Không tìm thấy chặng")
    stage, opened = row
    if opened is None:
        raise StageLockedError("Bạn cần qua chặng trước để mở chặng này")

    # Chỉ lấy cột được phép hiện: gợi ý và độ phức tạp chỉ có ở trang làm bài
    items = sorted(
        session.exec(
            select(RoadmapItem.section, Problem.problem_id, Problem.title, Problem.level)
            .join(Problem, Problem.problem_id == RoadmapItem.problem_id)
            .where(RoadmapItem.stage_id == stage_id)
            .order_by(RoadmapItem.position, RoadmapItem.item_id)
        ),
        key=lambda item: _SECTION_ORDER[item.section],
    )
    solved_ids = solved_problem_ids(session, student_id)
    tags = tag_service.tags_by_problem(session, [item.problem_id for item in items])

    return StageDetailResponse(
        stage_id=stage.stage_id,
        position=stage.position,
        title_vi=stage.title_vi,
        title_en=stage.title_en,
        summary_vi=stage.summary_vi,
        summary_en=stage.summary_en,
        reading_vi=stage.reading_vi,
        reading_en=stage.reading_en,
        problems=[
            StageProblem(
                problem_id=item.problem_id,
                title=item.title,
                level=item.level,
                section=item.section,
                solved=item.problem_id in solved_ids,
                tags=tags[item.problem_id],
            )
            for item in items
        ],
        **_progress_fields(
            opened, [(item.section, item.problem_id) for item in items], solved_ids
        ),
    )


def _opened_by(student_id: UUID):
    """Điều kiện nối chặng với dòng tiến độ của đúng sinh viên này."""
    return and_(
        StudentStage.stage_id == RoadmapStage.stage_id, StudentStage.student_id == student_id
    )


def _progress_fields(
    opened: StudentStage | None, items: Iterable[tuple[str, int]], solved_ids: set[int]
) -> dict:
    """Trạng thái và số đếm của một chặng; ``items`` là các cặp (phần, bài).

    Đếm giống luật qua chặng trong ``progress.py``: bỏ bài thử thách, tính cả bài đã tắt luyện tập.
    """
    status: StageStatus = "locked"
    if opened is not None:
        status = "unlocked" if opened.passed_at is None else "passed"
    required = [
        (section, problem_id in solved_ids)
        for section, problem_id in items if section in _REQUIRED_SECTIONS
    ]
    return {
        "status": status,
        "passed_via": opened.passed_via if opened is not None else None,
        "required_total": len(required),
        "required_solved": sum(solved for _, solved in required),
        "apply_solved": sum(solved for section, solved in required if section == "apply"),
    }
