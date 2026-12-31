"""Sửa/xoá bài ngân hàng đua với công bố chặng, thêm bài vào chặng và nộp bài.

Chỉ chạy ở job PostgreSQL của CI: SQLite bỏ qua ``FOR UPDATE`` nên không kiểm được khoá dòng.
Mỗi test giữ một transaction chưa commit, chạy service ở luồng khác, xác nhận service phải chờ,
rồi commit và xác nhận service thấy dữ liệu mới và trả 409.
"""

import os
import threading
import uuid
from collections.abc import Callable, Iterator

import pytest
from sqlmodel import Session, delete, select

from app.core.database import engine
from app.core.dependencies import Role
from app.core.exceptions import ConflictError
from app.models import Course, Lesson, Problem, RoadmapItem, RoadmapStage, Submission, User
from app.models import Testcase as CaseRow
from app.modules.problems import service as problem_service
from app.modules.problems.schemas import AdminTestcaseMutation, ProblemUpdateRequest
from tests.support.fixtures.builders import (
    SOLVE_SIGNATURE,
    make_course,
    make_lesson,
    make_problem,
    make_stage,
    make_stage_item,
    make_submission,
    make_testcase,
    make_user,
)


@pytest.fixture()
def ids() -> Iterator[dict]:
    if os.getenv("RUN_POSTGRES_TESTS") != "1":
        pytest.skip("PostgreSQL integration tests require RUN_POSTGRES_TESTS=1")
    with Session(engine) as session:
        student = make_user(session, str(uuid.uuid4()), Role.STUDENT)
        problem = make_problem(session, total_number_testcase=2)
        make_testcase(session, problem, is_sample=True)
        make_testcase(session, problem)
        stage = make_stage(session, 9000, status="draft")
        session.commit()
        created = {
            "student": student.user_id, "problem": problem.problem_id, "stage": stage.stage_id,
        }
    yield created
    with Session(engine) as session:
        session.exec(delete(RoadmapStage).where(RoadmapStage.stage_id == created["stage"]))
        for model in (Submission, CaseRow, Problem):
            session.exec(delete(model).where(model.problem_id == created["problem"]))
        session.exec(delete(User).where(User.user_id == created["student"]))
        session.commit()


def _run_against(blocker: Session, action: Callable[[Session], object]) -> Exception | None:
    """Chạy ``action`` khi ``blocker`` còn giữ khoá; trả lỗi mà ``action`` ném ra."""
    errors: list[Exception] = []

    def target() -> None:
        try:
            with Session(engine) as session:
                action(session)
        except Exception as exc:
            errors.append(exc)

    thread = threading.Thread(target=target, daemon=True)
    thread.start()
    thread.join(1)
    assert thread.is_alive(), f"service không chờ khoá: {errors}"
    blocker.commit()
    thread.join(10)
    assert not thread.is_alive()
    return errors[0] if errors else None


def test_disable_waits_for_stage_being_published(ids: dict) -> None:
    with Session(engine) as admin:
        problem = admin.get(Problem, ids["problem"])
        make_stage_item(admin, admin.get(RoadmapStage, ids["stage"]), problem, "practice")
        admin.commit()
        admin.get(RoadmapStage, ids["stage"], with_for_update=True).status = "published"
        admin.flush()
        error = _run_against(admin, lambda session: problem_service.update_bank_problem(
            session, ids["problem"], ProblemUpdateRequest(practice_enabled=False)))

    assert isinstance(error, ConflictError)
    with Session(engine) as session:
        assert session.get(Problem, ids["problem"]).practice_enabled is True


def test_delete_waits_for_problem_being_added_to_stage(ids: dict) -> None:
    with Session(engine) as admin:
        admin.add(RoadmapItem(
            stage_id=ids["stage"], problem_id=ids["problem"], section="practice", position=0))
        admin.flush()
        error = _run_against(
            admin, lambda session: problem_service.delete_bank_problem(session, ids["problem"]))

    assert isinstance(error, ConflictError)
    with Session(engine) as session:
        assert session.get(Problem, ids["problem"]) is not None


def test_testcase_edit_waits_for_submission_being_created(ids: dict) -> None:
    with Session(engine) as student_session:
        make_submission(
            student_session, student_session.get(Problem, ids["problem"]),
            student_session.get(User, ids["student"]), status="pending",
        )
        mutation = AdminTestcaseMutation(input=[[1, 2], 3], expected_output=[0, 1])
        error = _run_against(student_session, lambda session: problem_service.add_admin_testcase(
            session, ids["problem"], mutation, None))

    assert isinstance(error, ConflictError)


@pytest.fixture()
def classroom(ids: dict) -> Iterator[dict]:
    """Buổi học có sẵn một bản sao còn nối với bài ngân hàng, và một buổi trống để chép vào."""
    with Session(engine) as session:
        teacher = make_user(session, str(uuid.uuid4()), Role.TEACHER)
        course = make_course(session, teacher, f"PG{uuid.uuid4().hex[:10]}")
        source = make_lesson(session, course)
        target = make_lesson(session, course, lesson_name="L2", lesson_number=2)
        copy = make_problem(
            session, source, total_number_testcase=1, source_problem_id=ids["problem"])
        make_testcase(session, copy)
        session.commit()
        created = {
            "teacher": teacher.user_id, "course": course.course_id,
            "lessons": [source.lesson_id, target.lesson_id], "copy": copy.problem_id,
        }
    yield created
    with Session(engine) as session:
        copies = select(Problem.problem_id).where(Problem.lesson_id.in_(created["lessons"]))
        session.exec(delete(CaseRow).where(CaseRow.problem_id.in_(copies)))
        session.exec(delete(Problem).where(Problem.lesson_id.in_(created["lessons"])))
        session.exec(delete(Lesson).where(Lesson.lesson_id.in_(created["lessons"])))
        session.exec(delete(Course).where(Course.course_id == created["course"]))
        session.exec(delete(User).where(User.user_id == created["teacher"]))
        session.commit()


@pytest.mark.parametrize("from_bank", [True, False], ids=["bank-problem", "lesson-copy"])
def test_copy_waits_for_bank_signature_change(ids: dict, classroom: dict, from_bank: bool) -> None:
    source_id = ids["problem"] if from_bank else classroom["copy"]
    target_id = classroom["lessons"][1]

    def copy(session: Session) -> None:
        problem_service.copy_problems_to_lesson(
            session, [source_id], session.get(Lesson, target_id),
            session.get(User, classroom["teacher"]),
        )
        session.commit()

    with Session(engine) as admin:
        bank = problem_service._get_bank_problem_for_update(admin, ids["problem"])
        bank.signature = dict(SOLVE_SIGNATURE)
        problem_service._unlink_copies(admin, ids["problem"])
        admin.flush()
        error = _run_against(admin, copy)

    assert error is None
    with Session(engine) as session:
        clone = session.exec(select(Problem).where(Problem.lesson_id == target_id)).one()
        if from_bank:
            assert (clone.source_problem_id, clone.signature) == (ids["problem"], SOLVE_SIGNATURE)
        else:
            assert clone.source_problem_id is None
