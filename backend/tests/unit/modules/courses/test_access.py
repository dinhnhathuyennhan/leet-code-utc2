"""B2: direct permission and ownership matrix for course resources."""

import pytest

from app.core.exceptions import ForbiddenError, NotFoundError
from app.modules.courses.access import (
    get_lesson_in_course,
    get_manageable_course,
    get_problem_in_lesson,
    get_viewable_course,
)
from tests.support.fixtures.builders import make_course, make_lesson, make_problem

pytest_plugins = (
    "tests.support.fixtures.db_fixtures",
    "tests.support.fixtures.course_fixtures",
    "tests.support.fixtures.user_fixtures",
)


@pytest.mark.parametrize(
    ("role_fixture", "owner", "allowed"),
    [
        ("admin", False, True),
        ("owner_teacher", True, True),
        ("other_teacher", False, False),
        ("student", False, False),
    ],
)
def test_viewable_course_uses_role_and_course_owner(
    session, course, role_fixture, owner, allowed, request
):
    user = request.getfixturevalue(role_fixture)
    if role_fixture == "student":
        # A student can view only after enrollment; the fixture intentionally has none.
        allowed = False
    if allowed:
        assert get_viewable_course(session, course.course_id, user) is course
    else:
        with pytest.raises(ForbiddenError):
            get_viewable_course(session, course.course_id, user)


def test_student_can_view_enrolled_course(session, course, student):
    from tests.support.fixtures.builders import make_enrollment

    make_enrollment(session, course, student)
    session.commit()
    assert get_viewable_course(session, course.course_id, student) is course


@pytest.mark.parametrize("role_fixture", ["admin", "other_teacher", "student"])
def test_only_owner_teacher_can_manage_course(session, course, role_fixture, request):
    user = request.getfixturevalue(role_fixture)
    with pytest.raises(ForbiddenError):
        get_manageable_course(course.course_id, session, user, "forbidden")


def test_resource_helpers_reject_cross_course_resources(
    session, course, owner_teacher, other_teacher
):
    other_course = make_course(session, other_teacher, "CS202")
    other_lesson = make_lesson(session, other_course)
    other_problem = make_problem(session, other_lesson)
    session.commit()

    with pytest.raises(NotFoundError):
        get_lesson_in_course(session, course.course_id, other_lesson.lesson_id)
    with pytest.raises(NotFoundError):
        get_problem_in_lesson(session, other_lesson, make_problem(session, make_lesson(session, course)).problem_id)
    with pytest.raises(NotFoundError):
        get_problem_in_lesson(session, other_lesson, other_problem.problem_id + 999)
