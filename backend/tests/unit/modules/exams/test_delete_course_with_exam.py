"""Xoá khoá học xoá cả bài kiểm tra; bài nộp của bài kiểm tra chặn xoá thường."""

from datetime import timedelta

import pytest
from sqlmodel import select

from app.core.dependencies import Role
from app.core.utils.datetime_utils import now_utc
from app.models import Course, Exam, ExamAttempt, ExamDraft, Problem, Submission
from app.modules.courses.service import CourseHasSubmissionsError, delete_course
from tests.support.fixtures.builders import make_course, make_problem, make_user


def _exam_with_attempt(session, with_submission):
    teacher = make_user(session, "t-del", Role.TEACHER)
    student = make_user(session, "6751071009", Role.STUDENT)
    course = make_course(session, teacher, "DEL-EXAM")
    now = now_utc()
    exam = Exam(course_id=course.course_id, title="KT", duration_minutes=10,
                open_at=now, close_at=now + timedelta(hours=1), created_at=now)
    session.add(exam)
    session.flush()
    problem = make_problem(session, exam_id=exam.exam_id, total_number_testcase=1)
    attempt = ExamAttempt(exam_id=exam.exam_id, student_id=student.user_id, attempt_no=1,
                          started_at=now, deadline_at=now + timedelta(minutes=10))
    session.add(attempt)
    session.flush()
    session.add(ExamDraft(attempt_id=attempt.attempt_id, problem_id=problem.problem_id,
                          language="python", code="x", updated_at=now))
    if with_submission:
        session.add(Submission(problem_id=problem.problem_id, student_id=student.user_id,
                               language="python", submitted_code="x", status="accepted",
                               submitted_datetime=now, exam_attempt_id=attempt.attempt_id))
    session.commit()
    return teacher, course


@pytest.mark.parametrize("with_submission", [False, True])
def test_force_delete_removes_exam_data(session, with_submission):
    _, course = _exam_with_attempt(session, with_submission=with_submission)
    admin = make_user(session, "admin-del", Role.ADMIN)
    delete_course(course.course_id, session, admin, force=True)
    assert session.get(Course, "DEL-EXAM") is None
    assert session.exec(select(Exam)).all() == []
    assert session.exec(select(Problem)).all() == []
    assert session.exec(select(ExamAttempt)).all() == []


@pytest.mark.parametrize("with_submission", [False, True])
def test_exam_attempt_blocks_normal_delete(session, with_submission):
    """Lượt đang làm chưa có bài nộp nào cũng chặn xoá, không mất lượt thi của sinh viên."""
    teacher, course = _exam_with_attempt(session, with_submission=with_submission)
    with pytest.raises(CourseHasSubmissionsError):
        delete_course(course.course_id, session, teacher)
    assert session.exec(select(ExamAttempt)).all()
