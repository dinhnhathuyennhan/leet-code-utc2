"""Vòng đời bài tập: tạo bài thẳng trong buổi học, xoá bài ngân hàng, đồng bộ lịch theo buổi.

Bổ sung cho test_problem_service.py, tập trung vào các hàm chưa có test trực tiếp:
``create_lesson_problem``, ``delete_bank_problem``, ``sync_problem_schedule``,
``update_bank_problem`` (đổi tên hàm qua signature, chặn sửa tay starter code).
"""

from datetime import date, datetime

import pytest
from sqlmodel import select

from app.core.exceptions import ConflictError, ForbiddenError, InvalidFormatError, NotFoundError
from app.core.utils.datetime_utils import VN_TZ, as_utc
from app.models.entities import Lesson, Problem, Testcase as CaseModel
from app.modules.problems import service as problem_service
from app.modules.problems.schemas import ProblemUpdateRequest

pytest_plugins = ("tests.support.fixtures.problem_fixtures",)


def _testcase_count(session, problem_id: int) -> int:
    return len(session.exec(select(CaseModel).where(CaseModel.problem_id == problem_id)).all())


class TestCreateLessonProblem:
    def test_problem_takes_lesson_schedule_and_updates_assignment_count(
        self, session, problem_teacher, problem_course, problem_lesson, problem_create_request_factory
    ):
        # Body gửi lịch riêng; bài trong buổi phải lấy lịch theo buổi học.
        data = problem_create_request_factory(
            start_datetime=datetime(2030, 5, 1, tzinfo=VN_TZ),
            end_datetime=datetime(2030, 6, 1, tzinfo=VN_TZ),
        )

        detail = problem_service.create_lesson_problem(
            session, problem_course.course_id, problem_lesson.lesson_id, data, problem_teacher
        )

        start, end = problem_service.lesson_problem_window(problem_lesson)
        assert detail.lesson_id == problem_lesson.lesson_id
        assert detail.course_id == problem_course.course_id
        assert as_utc(detail.start_datetime) == as_utc(start)
        assert as_utc(detail.end_datetime) == as_utc(end)
        assert detail.total_number_testcase == 10
        assert _testcase_count(session, detail.id) == 10
        assert session.get(Lesson, problem_lesson.lesson_id).total_number_assignment == 1

    def test_other_teacher_cannot_create_problem_in_course(
        self, session, problem_other_teacher, problem_course, problem_lesson,
        problem_create_request_factory,
    ):
        with pytest.raises(ForbiddenError):
            problem_service.create_lesson_problem(
                session, problem_course.course_id, problem_lesson.lesson_id,
                problem_create_request_factory(), problem_other_teacher,
            )
        assert session.exec(select(Problem)).all() == []

    def test_lesson_of_another_course_is_not_found(
        self, session, problem_teacher, problem_course, problem_other_lesson,
        problem_create_request_factory,
    ):
        with pytest.raises(NotFoundError):
            problem_service.create_lesson_problem(
                session, problem_course.course_id, problem_other_lesson.lesson_id,
                problem_create_request_factory(), problem_teacher,
            )


class TestDeleteBankProblem:
    def test_deletes_problem_and_its_testcases(
        self, session, problem_bank_problem, problem_testcase_factory
    ):
        problem_testcase_factory(problem_bank_problem)
        problem_testcase_factory(problem_bank_problem, is_sample=True)
        problem_id = problem_bank_problem.problem_id

        problem_service.delete_bank_problem(session, problem_id)

        assert session.get(Problem, problem_id) is None
        assert _testcase_count(session, problem_id) == 0

    def test_problem_with_submission_is_kept(
        self, session, problem_bank_problem, problem_testcase_factory,
        problem_submission_factory, problem_student,
    ):
        problem_testcase_factory(problem_bank_problem)
        problem_submission_factory(problem_bank_problem, problem_student)

        with pytest.raises(ConflictError):
            problem_service.delete_bank_problem(session, problem_bank_problem.problem_id)

        assert session.get(Problem, problem_bank_problem.problem_id) is not None
        assert _testcase_count(session, problem_bank_problem.problem_id) == 1

    def test_attached_or_missing_problem_is_not_a_bank_problem(self, session, problem_record):
        # Bản sao đã gắn vào buổi học do giảng viên quản lý, không xoá qua ngân hàng.
        with pytest.raises(NotFoundError):
            problem_service.delete_bank_problem(session, problem_record.problem_id)
        with pytest.raises(NotFoundError):
            problem_service.delete_bank_problem(session, 999_999)


class TestSyncProblemSchedule:
    def test_moves_every_problem_of_the_lesson_and_leaves_other_lessons(
        self, session, problem_lesson, problem_other_lesson, problem_factory
    ):
        first = problem_factory(problem_lesson, title="A")
        second = problem_factory(problem_lesson, title="B")
        other = problem_factory(problem_other_lesson, title="C")
        other_start = as_utc(other.start_datetime)

        problem_lesson.start_date = date(2026, 3, 2)
        problem_lesson.end_date = date(2026, 3, 9)
        problem_service.sync_problem_schedule(session, problem_lesson)
        session.flush()

        start, end = problem_service.lesson_problem_window(problem_lesson)
        for problem in (first, second):
            session.refresh(problem)
            assert as_utc(problem.start_datetime) == as_utc(start)
            assert as_utc(problem.end_datetime) == as_utc(end)
        session.refresh(other)
        assert as_utc(other.start_datetime) == other_start


class TestUpdateBankProblemGuards:
    def test_function_name_is_changed_only_through_signature(self, session, problem_bank_problem):
        with pytest.raises(InvalidFormatError, match="Field function_name không còn được hỗ trợ"):
            ProblemUpdateRequest(function_name="other_name")

        renamed = {**problem_bank_problem.signature, "function_name": "other_name"}
        result = problem_service.update_bank_problem(
            session, problem_bank_problem.problem_id, ProblemUpdateRequest(signature=renamed),
        )
        session.refresh(problem_bank_problem)
        assert problem_bank_problem.function_name == "other_name"
        assert result.signature["function_name"] == "other_name"
        assert "def other_name(self" in result.starter_codes["python"]

    def test_starter_code_cannot_be_edited_by_hand(self, session, problem_bank_problem):
        with pytest.raises(InvalidFormatError, match="Field starter_codes không còn được hỗ trợ"):
            ProblemUpdateRequest(starter_codes={"cpp": "int another_name() { return 0; }"})
        # Starter luôn sinh từ chữ ký
        detail = problem_service.get_bank_problem(session, problem_bank_problem.problem_id, None)
        assert "vector<int> two_sum(vector<int>& nums, int target)" in detail.starter_codes["cpp"]
