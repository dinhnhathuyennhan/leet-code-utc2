"""best_grade_scores: chọn bài nộp tốt nhất mỗi (sinh viên, bài) ngay trong SQL."""

from datetime import datetime
from types import SimpleNamespace

import pytest
from sqlmodel import Session

from app.core.dependencies import Role
from app.core.utils.datetime_utils import VN_TZ
from app.models.entities import Lesson, Problem, Submission, User
from app.modules.courses import grade_service
from tests.support.fixtures.builders import (
    make_course,
    make_enrollment,
    make_lesson,
    make_problem,
    make_submission,
    make_user,
)
from tests.support.query_counter import count_queries


@pytest.fixture
def teacher(session: Session) -> User:
    return make_user(session, "GV001", Role.TEACHER)


@pytest.fixture
def student_a(session: Session) -> User:
    return make_user(session, "6451000001", Role.STUDENT)


@pytest.fixture
def student_b(session: Session) -> User:
    return make_user(session, "6451000002", Role.STUDENT)


@pytest.fixture
def problems(session: Session, teacher: User) -> tuple[Problem, Problem]:
    lesson = make_lesson(session, make_course(session, teacher, "CS101"))
    return make_problem(session, lesson, title="P1"), make_problem(session, lesson, title="P2")


def _submit(session, problem, student, *, passed=0, day=10, manual=None, feedback=None, **kwargs) -> Submission:
    submission = make_submission(session, problem, student, passed_count=passed, **kwargs)
    submission.submitted_datetime = datetime(2026, 1, day, tzinfo=VN_TZ)
    submission.manual_score = manual
    submission.feedback = feedback
    session.flush()
    return submission


class TestBestGradeScores:
    def test_manual_score_beats_higher_passed_count(self, session, problems, student_a):
        p1, _ = problems
        _submit(session, p1, student_a, passed=9, day=12)
        graded = _submit(session, p1, student_a, passed=1, day=5, manual=0.0, feedback="ok")

        best = grade_service.best_grade_scores(session, [p1.problem_id])

        row = best[(student_a.user_id, p1.problem_id)]
        assert row.submission_id == graded.submission_id
        assert row.manual_score == 0.0
        assert row.feedback == "ok"

    def test_higher_passed_count_wins_over_later_submission(self, session, problems, student_a):
        p1, _ = problems
        better = _submit(session, p1, student_a, passed=5, day=2)
        _submit(session, p1, student_a, passed=3, day=20)

        best = grade_service.best_grade_scores(session, [p1.problem_id])

        assert best[(student_a.user_id, p1.problem_id)].submission_id == better.submission_id

    def test_equal_passed_count_later_datetime_wins(self, session, problems, student_a):
        p1, _ = problems
        _submit(session, p1, student_a, passed=4, day=3)
        later = _submit(session, p1, student_a, passed=4, day=8)
        _submit(session, p1, student_a, passed=4, day=1)

        best = grade_service.best_grade_scores(session, [p1.problem_id])

        assert best[(student_a.user_id, p1.problem_id)].submission_id == later.submission_id

    def test_equal_passed_count_and_datetime_higher_id_wins(self, session, problems, student_a):
        p1, _ = problems
        _submit(session, p1, student_a, passed=4, day=3)
        newest = _submit(session, p1, student_a, passed=4, day=3)

        best = grade_service.best_grade_scores(session, [p1.problem_id])

        assert best[(student_a.user_id, p1.problem_id)].submission_id == newest.submission_id

    def test_among_manual_scores_higher_passed_count_wins(self, session, problems, student_a):
        p1, _ = problems
        _submit(session, p1, student_a, passed=1, day=9, manual=5.0)
        winner = _submit(session, p1, student_a, passed=3, day=1, manual=2.0)

        best = grade_service.best_grade_scores(session, [p1.problem_id])

        assert best[(student_a.user_id, p1.problem_id)].submission_id == winner.submission_id

    def test_exposes_attributes_read_by_build_grade_rows(self, session, problems, student_a):
        p1, _ = problems
        sub = _submit(session, p1, student_a, passed=2, status="accepted")

        row = grade_service.best_grade_scores(session, [p1.problem_id])[(student_a.user_id, p1.problem_id)]

        assert row.submission_id == sub.submission_id
        assert row.passed_count == 2
        assert row.manual_score is None
        assert row.feedback is None
        assert row.status == "accepted"
        assert row.submitted_datetime == datetime(2026, 1, 10, tzinfo=VN_TZ)

    def test_several_pairs_at_once(self, session, problems, student_a, student_b):
        p1, p2 = problems
        a1 = _submit(session, p1, student_a, passed=2)
        _submit(session, p1, student_a, passed=1)
        a2 = _submit(session, p2, student_a, passed=3)
        b1 = _submit(session, p1, student_b, passed=1)

        best = grade_service.best_grade_scores(session, [p1.problem_id, p2.problem_id])

        assert {k: v.submission_id for k, v in best.items()} == {
            (student_a.user_id, p1.problem_id): a1.submission_id,
            (student_a.user_id, p2.problem_id): a2.submission_id,
            (student_b.user_id, p1.problem_id): b1.submission_id,
        }

    def test_problem_filter_excludes_other_problems(self, session, problems, student_a):
        p1, p2 = problems
        _submit(session, p1, student_a, passed=2)
        _submit(session, p2, student_a, passed=2)

        best = grade_service.best_grade_scores(session, [p2.problem_id])

        assert list(best) == [(student_a.user_id, p2.problem_id)]

    def test_student_filter_none_vs_subset(self, session, problems, student_a, student_b):
        p1, _ = problems
        _submit(session, p1, student_a, passed=2)
        _submit(session, p1, student_b, passed=1)

        everyone = grade_service.best_grade_scores(session, [p1.problem_id], None)
        only_b = grade_service.best_grade_scores(session, [p1.problem_id], [student_b.user_id])

        assert {sid for sid, _ in everyone} == {student_a.user_id, student_b.user_id}
        assert list(only_b) == [(student_b.user_id, p1.problem_id)]

    def test_empty_student_ids_returns_empty_without_query(self, engine, session, problems, student_a):
        p1, _ = problems
        _submit(session, p1, student_a, passed=2)
        session.commit()
        problem_id = p1.problem_id

        with count_queries(engine) as queries:
            assert grade_service.best_grade_scores(session, [problem_id], []) == {}

        assert queries.count == 0

    def test_empty_problem_ids_returns_empty_without_query(self, engine, session, student_a):
        with count_queries(engine) as queries:
            assert grade_service.best_grade_scores(session, [], [student_a.user_id]) == {}
            assert grade_service.best_grade_scores(session, []) == {}

        assert queries.count == 0

    def test_no_submissions_returns_empty(self, session, problems):
        p1, _ = problems

        assert grade_service.best_grade_scores(session, [p1.problem_id]) == {}

    def test_single_statement_without_heavy_columns(self, engine, session, problems, student_a):
        p1, _ = problems
        _submit(session, p1, student_a, passed=2)
        session.commit()
        problem_id = p1.problem_id

        with count_queries(engine) as queries:
            grade_service.best_grade_scores(session, [problem_id])

        assert queries.count == 1
        assert "submitted_code" not in queries.statements[0]
        assert "testcase_results" not in queries.statements[0]

    def test_attempts_counts_every_submission_of_the_pair(self, session, problems, student_a, student_b):
        p1, p2 = problems
        for passed in (0, 3, 1):
            _submit(session, p1, student_a, passed=passed)
        _submit(session, p2, student_a, passed=1)
        _submit(session, p1, student_b, passed=0, manual=4.0)

        best = grade_service.best_grade_scores(session, [p1.problem_id, p2.problem_id])

        assert best[(student_a.user_id, p1.problem_id)].attempts == 3
        assert best[(student_a.user_id, p2.problem_id)].attempts == 1
        assert best[(student_b.user_id, p1.problem_id)].attempts == 1


class TestGradedScore:
    def _problem(self, total):
        return Problem(title="P", lesson_id=1, total_number_testcase=total)

    def _row(self, passed, manual=None):
        return SimpleNamespace(passed_count=passed, manual_score=manual)

    def test_none_when_not_submitted(self):
        assert grade_service.graded_score(self._problem(4), None) is None

    def test_scaled_passed_count(self):
        assert grade_service.graded_score(self._problem(4), self._row(3)) == 7.5

    def test_manual_score_overrides_passed_count(self):
        assert grade_service.graded_score(self._problem(4), self._row(4, manual=1.0)) == 1.0

    def test_manual_zero_is_kept(self):
        assert grade_service.graded_score(self._problem(4), self._row(4, manual=0.0)) == 0.0

    def test_problem_without_testcases(self):
        assert grade_service.graded_score(self._problem(0), self._row(0)) is None
        assert grade_service.graded_score(self._problem(0), self._row(0, manual=6.0)) == 6.0


class TestParticipantsByLesson:
    def test_counts_only_students_enrolled_in_the_lesson_course(
        self, session, teacher, problems, student_a, student_b
    ):
        p1, p2 = problems
        lesson_id = p1.lesson_id
        course = session.get(Lesson, lesson_id).course
        make_enrollment(session, course, student_a)
        outsider_elsewhere = make_user(session, "6451000003", Role.STUDENT)
        make_enrollment(session, make_course(session, teacher, "CS202"), outsider_elsewhere)
        _submit(session, p1, student_a)
        _submit(session, p2, student_a)  # cùng sinh viên, bài khác: vẫn đếm 1
        _submit(session, p1, student_b)  # không ghi danh khoá nào
        _submit(session, p1, outsider_elsewhere)  # ghi danh khoá khác
        session.commit()

        assert grade_service.participants_by_lesson(session, [lesson_id]) == {lesson_id: 1}

    def test_lesson_without_enrolled_submitters_is_absent(self, session, problems, student_b):
        p1, _ = problems
        _submit(session, p1, student_b)
        session.commit()

        assert grade_service.participants_by_lesson(session, [p1.lesson_id]) == {}

    def test_counts_per_lesson(self, session, teacher, problems, student_a, student_b):
        p1, _ = problems
        course = session.get(Lesson, p1.lesson_id).course
        other_lesson = make_lesson(session, course, lesson_name="Lesson 2", lesson_number=2)
        p3 = make_problem(session, other_lesson, title="P3")
        make_enrollment(session, course, student_a)
        make_enrollment(session, course, student_b)
        _submit(session, p1, student_a)
        _submit(session, p1, student_b)
        _submit(session, p3, student_b)
        session.commit()

        assert grade_service.participants_by_lesson(
            session, [p1.lesson_id, other_lesson.lesson_id]
        ) == {p1.lesson_id: 2, other_lesson.lesson_id: 1}

    def test_empty_lesson_ids_returns_empty_without_query(self, engine, session):
        with count_queries(engine) as queries:
            assert grade_service.participants_by_lesson(session, []) == {}
        assert queries.count == 0


class TestBuildGradeRows:
    """Backend là nơi duy nhất tính điểm buổi và điểm tổng (bảng điểm và file xlsx dùng chung).

    Điểm buổi = TB điểm các bài của buổi (bài chưa nộp = 0).
    Điểm tổng = TB điểm các buổi có bài tập. Buổi chưa có bài không bị tính là 0.
    """

    def _lesson(self, lesson_id):
        return SimpleNamespace(lesson_id=lesson_id)

    def _problem(self, problem_id, lesson_id, total=10):
        return SimpleNamespace(problem_id=problem_id, lesson_id=lesson_id, total_number_testcase=total)

    def _sub(self, passed, manual=None):
        return SimpleNamespace(
            passed_count=passed,
            manual_score=manual,
            feedback=None,
            submission_id=1,
            status="accepted",
            submitted_datetime=None,
        )

    def _rows(self, lessons, problems, best):
        student = SimpleNamespace(user_id="u1", student_code="6451000001", full_name="A", class_id="CQ")
        problems_by_lesson = {lesson.lesson_id: [] for lesson in lessons}
        for problem in problems:
            problems_by_lesson[problem.lesson_id].append(problem)
        return grade_service.build_grade_rows(lessons, problems_by_lesson, [(None, student)], best)

    def test_overall_is_average_of_session_averages(self):
        lessons = [self._lesson(1), self._lesson(2)]
        # Buổi 1 có 2 bài, buổi 2 có 1 bài: TB của TB buổi, không phải TB mọi bài.
        problems = [self._problem(11, 1), self._problem(12, 1), self._problem(21, 2)]
        best = {("u1", 11): self._sub(10), ("u1", 12): self._sub(0), ("u1", 21): self._sub(10)}

        row = self._rows(lessons, problems, best)[0]

        assert row["session_totals"] == {"1": 5.0, "2": 10.0}
        assert row["overall_score"] == 7.5

    def test_missing_submission_counts_as_zero(self):
        lessons = [self._lesson(1)]
        problems = [self._problem(11, 1), self._problem(12, 1)]

        row = self._rows(lessons, problems, {("u1", 11): self._sub(8)})[0]

        assert row["session_totals"] == {"1": 4.0}
        assert row["overall_score"] == 4.0

    def test_manual_score_is_used(self):
        lessons = [self._lesson(1)]
        problems = [self._problem(11, 1)]

        row = self._rows(lessons, problems, {("u1", 11): self._sub(2, manual=9.5)})[0]

        assert row["overall_score"] == 9.5

    def test_session_without_problems_is_excluded(self):
        lessons = [self._lesson(1), self._lesson(2)]
        problems = [self._problem(11, 1)]

        row = self._rows(lessons, problems, {("u1", 11): self._sub(6)})[0]

        assert row["session_totals"] == {"1": 6.0, "2": None}
        assert row["overall_score"] == 6.0

    def test_no_problems_at_all_gives_none(self):
        row = self._rows([self._lesson(1)], [], {})[0]

        assert row["session_totals"] == {"1": None}
        assert row["overall_score"] is None

    def test_student_without_submissions_scores_zero(self):
        row = self._rows([self._lesson(1)], [self._problem(11, 1)], {})[0]

        assert row["overall_score"] == 0.0

    def test_rounds_to_one_decimal(self):
        lessons = [self._lesson(1)]
        problems = [self._problem(11, 1), self._problem(12, 1), self._problem(13, 1)]
        best = {("u1", 11): self._sub(10), ("u1", 12): self._sub(10), ("u1", 13): self._sub(0)}

        row = self._rows(lessons, problems, best)[0]

        assert row["session_totals"] == {"1": 6.7}
        assert row["overall_score"] == 6.7


class TestExportMatchesGradeTable:
    def test_xlsx_totals_equal_api_totals(self, session, teacher, student_a):
        from io import BytesIO

        from openpyxl import load_workbook

        from app.modules.courses.service import export_course_grades, get_course

        course = make_course(session, teacher, "CS201")
        lesson_1 = make_lesson(session, course, "L1", lesson_number=1)
        lesson_2 = make_lesson(session, course, "L2", lesson_number=2)
        make_lesson(session, course, "L3 (chưa có bài)", lesson_number=3)
        p11 = make_problem(session, lesson_1, title="P11")
        p12 = make_problem(session, lesson_1, title="P12")
        p21 = make_problem(session, lesson_2, title="P21")
        for problem in (p11, p12, p21):
            problem.total_number_testcase = 3
        make_enrollment(session, course, student_a)
        _submit(session, p11, student_a, passed=3)
        _submit(session, p12, student_a, passed=1)
        _submit(session, p21, student_a, passed=2, manual=9.0)
        session.commit()

        row = get_course(session, "CS201", teacher).grades[0]
        sheet = load_workbook(BytesIO(export_course_grades(session, "CS201", teacher))).active
        excel = [cell.value for cell in sheet[2]]

        assert row.overall_score == excel[-1]
        assert row.session_totals[str(lesson_1.lesson_id)] == excel[6]
        assert row.session_totals[str(lesson_2.lesson_id)] == excel[8]
        # L1: (10 + 3.3) / 2 = 6.65 -> 6.7; L2: điểm tay 9.0; L3 chưa có bài nên không tính.
        assert row.session_totals[str(lesson_1.lesson_id)] == 6.7
        assert row.session_totals[str(lesson_2.lesson_id)] == 9.0
