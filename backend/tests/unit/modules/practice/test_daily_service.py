"""Chọn và giữ bài hôm nay (docs/proposals/practice-roadmap.md, mục 5).

Gọi thẳng ``get_today`` với thời điểm cố định; trạng thái lửa thuộc test của ``streak``.
"""

from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import event
from sqlalchemy.dialects import postgresql
from sqlmodel import select

from app.core.dependencies import Role
from app.core.utils.datetime_utils import VN_TZ
from app.models import DailyProblem, Exam, ProblemSolve, RoadmapItem, StudentStage, Testcase
from app.modules.practice import daily_service, progress, streak
from tests.support.fixtures.builders import (
    make_course,
    make_daily_problem,
    make_enrollment,
    make_lesson,
    make_problem,
    make_solve,
    make_stage,
    make_stage_item,
    make_submission,
    make_testcase,
    make_user,
)
from tests.support.query_counter import count_queries

TODAY = date(2026, 3, 15)
NOON = datetime(2026, 3, 15, 12, tzinfo=VN_TZ)
LAST_NIGHT = datetime(2026, 3, 14, 23, 59, tzinfo=VN_TZ)
THIS_MORNING = datetime(2026, 3, 15, 8, tzinfo=VN_TZ)


@pytest.fixture
def student(session):
    user = make_user(session, "6451000001", Role.STUDENT)
    session.commit()
    return user


@pytest.fixture
def today(session, student, monkeypatch):
    """Gọi ``get_today`` tại ``now``, trả về bài hôm nay."""

    def call(now=NOON, user=student):
        session.commit()
        monkeypatch.setattr(daily_service, "now_utc", lambda: now)
        return daily_service.get_today(session, user).problem

    return call


def _bank(session, title="Bank", **overrides):
    problem = make_problem(session, title=title, **overrides)
    make_testcase(session, problem)
    return problem


def _stage(session, position, *sections, student=None, passed=False, **overrides):
    """Chặng có mỗi phần một bài; ``student``: ghi sẵn là đã mở (và đã qua)."""
    stage = make_stage(session, position, **overrides)
    problems = [_bank(session, f"S{position} {section}") for section in sections]
    for index, (section, problem) in enumerate(zip(sections, problems, strict=True)):
        make_stage_item(session, stage, problem, section, index)
    if student is not None:
        session.add(StudentStage(
            student_id=student.user_id, stage_id=stage.stage_id, unlocked_at=LAST_NIGHT,
            passed_at=LAST_NIGHT if passed else None, passed_via="completed" if passed else None,
        ))
        session.flush()
    return stage, problems


def _class_copy(session, source, *, end, student=None, course_id="C1"):
    teacher = make_user(session, f"GV{course_id}", Role.TEACHER)
    course = make_course(session, teacher, course_id)
    if student is not None:
        make_enrollment(session, course, student)
    return make_problem(
        session, make_lesson(session, course), title=source.title,
        source_problem_id=source.problem_id, end_datetime=end,
    )


def _exam_copy(session, source, opens, closes, *, student=None):
    """Bài của bài kiểm tra; ``source=None`` là bài tạo thẳng trong đề."""
    course = make_course(session, make_user(session, "GVE", Role.TEACHER), "E1")
    if student is not None:
        make_enrollment(session, course, student)
    exam = Exam(
        course_id="E1", title="Giữa kỳ", duration_minutes=30, open_at=opens, close_at=closes,
        created_at=NOON,
    )
    session.add(exam)
    session.flush()
    problem = make_problem(
        session, title=source.title if source else "Exam only", exam_id=exam.exam_id,
        source_problem_id=source.problem_id if source else None,
        start_datetime=opens, end_datetime=closes, total_number_testcase=1,
    )
    make_testcase(session, problem)
    return problem


def _rows(session):
    return [
        (row.day, row.problem_id, row.source)
        for row in session.exec(select(DailyProblem).order_by(DailyProblem.day))
    ]


# ─── Nguồn 1: chặng đang học ──────────────────────────────────────────────────


class TestStageSource:
    def test_practice_before_apply_then_position_then_item(self, session, student, today):
        stage = make_stage(session, 1)
        names = ["apply first", "practice late", "practice tie a", "practice tie b", "challenge"]
        problems = {name: _bank(session, name) for name in names}
        make_stage_item(session, stage, problems["challenge"], "challenge", 0)
        make_stage_item(session, stage, problems["apply first"], "apply", 0)
        make_stage_item(session, stage, problems["practice late"], "practice", 5)
        # Cùng position: item thêm trước đứng trước, dù id bài lớn hơn
        make_stage_item(session, stage, problems["practice tie b"], "practice", 1)
        make_stage_item(session, stage, problems["practice tie a"], "practice", 1)

        order = []
        for offset in range(4):
            daily = today(NOON + timedelta(days=offset))
            assert daily.source == "stage"
            order.append(daily.title)
            make_solve(session, student, problems[daily.title], NOON + timedelta(days=offset))

        assert order == ["practice tie b", "practice tie a", "practice late", "apply first"]

    def test_item_order_is_explicit_in_sql(self, session, today):
        """SQLite thường tự trả đúng thứ tự item_id, nên phải kiểm câu lệnh."""
        _stage(session, 1, "practice")
        statements = []

        def record(state):
            if state.is_select:
                statements.append(str(state.statement))

        event.listen(session, "do_orm_execute", record)
        try:
            today()
        finally:
            event.remove(session, "do_orm_execute", record)

        [items] = [
            sql for sql in statements if sql.startswith("SELECT roadmap_item.stage_id") and "ORDER BY" in sql
        ]
        assert items.endswith("ORDER BY roadmap_item.position, roadmap_item.item_id")

    def test_furthest_unpassed_open_stage(self, session, student, today):
        _stage(session, 1, "practice", student=student)
        _, [second] = _stage(session, 2, "practice", student=student)
        _stage(session, 3, "practice", student=student, passed=True)

        daily = today()

        assert (daily.problem_id, daily.source, daily.done) == (second.problem_id, "stage", False)

    def test_unopened_stage_is_opened_by_sync_first(self, session, today):
        """Sinh viên mới tinh, chưa từng vào lộ trình."""
        _, [first] = _stage(session, 1, "practice")
        _stage(session, 2, "practice")

        assert today().problem_id == first.problem_id

    @pytest.mark.parametrize("broken", ["disabled", "no_testcase"])
    def test_unusable_problem_is_skipped(self, session, today, broken):
        _, [first, second] = _stage(session, 1, "practice", "practice")
        if broken == "disabled":
            first.practice_enabled = False
        else:
            session.delete(session.exec(
                select(Testcase).where(Testcase.problem_id == first.problem_id)
            ).one())
            first.total_number_testcase = 3  # con số đếm sẵn không được tin

        assert today().problem_id == second.problem_id


# ─── Nguồn 2: phần còn lại của các chặng đã mở ────────────────────────────────


class TestExtraSource:
    def test_all_challenges_then_leftovers_in_stage_order(self, session, student, today):
        # Tạo ngược để id không trùng thứ tự chặng
        _, [c2, p2] = _stage(session, 2, "challenge", "practice", student=student, passed=True)
        _, [a1, p1, c1] = _stage(
            session, 1, "apply", "practice", "challenge", student=student, passed=True
        )

        order = []
        problems = {problem.problem_id: problem for problem in (c1, c2, p1, a1, p2)}
        for offset in range(5):
            daily = today(NOON + timedelta(days=offset))
            assert daily.source == "extra"
            order.append(daily.problem_id)
            make_solve(
                session, student, problems[daily.problem_id], NOON + timedelta(days=offset)
            )

        assert order == [problem.problem_id for problem in (c1, c2, p1, a1, p2)]

    def test_current_stage_without_required_left(self, session, student, today):
        """Chặng xa nhất hết bài bắt buộc thì sang nguồn 2, không lùi về chặng chưa qua khác."""
        _stage(session, 1, "practice", student=student)
        _, [solved, challenge] = _stage(session, 2, "practice", "challenge", student=student)
        make_solve(session, student, solved)

        daily = today()

        assert (daily.problem_id, daily.source) == (challenge.problem_id, "extra")

    def test_draft_and_locked_stages_are_ignored_even_by_bank(self, session, student, today):
        _, [solved] = _stage(session, 1, "practice", student=student)
        make_solve(session, student, solved)
        _stage(session, 2, "practice", "challenge")  # chặng 1 chưa qua nên còn khoá
        _stage(session, 3, "practice", "challenge", status="draft", student=student)

        daily = today()

        assert (daily.problem_id, daily.source) == (solved.problem_id, "review")


# ─── Nguồn 3: ngân hàng ───────────────────────────────────────────────────────


class TestBankSource:
    @pytest.mark.parametrize(
        ("solved", "expected"),
        [
            ({}, ["easy", "medium", "hard"]),
            ({"easy": 3, "medium": 2}, ["easy", "medium", "hard"]),
            ({"medium": 3}, ["medium", "hard", "easy"]),
            ({"easy": 5, "hard": 3}, ["hard", "medium", "easy"]),
        ],
    )
    def test_level_order(self, session, student, today, solved, expected):
        """Đếm cả bài chỉ có trên lớp: các bài đã giải ở đây đều thuộc một buổi học."""
        teacher = make_user(session, "GV1", Role.TEACHER)
        lesson = make_lesson(session, make_course(session, teacher, "C0"))
        for level, count in solved.items():
            for _ in range(count):
                make_solve(session, student, make_problem(session, lesson, level=level))
        bank = {level: _bank(session, level, level=level) for level in ("hard", "medium", "easy")}

        order = []
        for offset in range(3):
            daily = today(NOON + timedelta(days=offset))
            assert daily.source == "bank"
            order.append(daily.level)
            bank[daily.level].practice_enabled = False  # hết bài ở level này mà không đổi số đếm

        assert order == expected

    def test_same_level_takes_smallest_id(self, session, today):
        first = _bank(session, "Z")
        _bank(session, "A")

        assert today().problem_id == first.problem_id

    @pytest.mark.parametrize(
        ("end", "enrolled", "skipped"),
        [
            (NOON + timedelta(days=1), True, True),
            (NOON, True, True),  # đúng giờ hết hạn vẫn còn hạn
            (NOON - timedelta(seconds=1), True, False),
            (NOON + timedelta(days=1), False, False),
        ],
    )
    def test_open_class_copy(self, session, student, today, end, enrolled, skipped):
        copied = _bank(session, "Copied")
        other = _bank(session, "Other")
        _class_copy(session, copied, end=end, student=student if enrolled else None)

        assert today().problem_id == (other if skipped else copied).problem_id

    @pytest.mark.parametrize(
        ("opens", "closes", "enrolled", "skipped"),
        [
            (NOON + timedelta(days=7), NOON + timedelta(days=8), True, True),  # sắp thi
            (NOON - timedelta(hours=1), NOON + timedelta(hours=1), True, True),  # đang thi
            (NOON - timedelta(days=2), NOON - timedelta(days=1), True, False),  # đã đóng
            (NOON + timedelta(days=7), NOON + timedelta(days=8), False, False),  # lớp khác
        ],
    )
    def test_problem_of_unfinished_exam_is_not_given_away(
        self, session, student, today, opens, closes, enrolled, skipped
    ):
        copied, other = _bank(session, "Copied"), _bank(session, "Other")
        _exam_copy(session, copied, opens, closes, student=student if enrolled else None)

        assert today().problem_id == (other if skipped else copied).problem_id

    @pytest.mark.parametrize("source", ["stage", "review"])
    def test_every_source_skips_problems_of_unfinished_exams(self, session, student, today, source):
        if source == "stage":
            _, [copied, other] = _stage(session, 1, "practice", "apply", student=student)
        else:
            copied, other = _bank(session, "Copied"), _bank(session, "Other")
            make_solve(session, student, copied, NOON - timedelta(days=50))
            make_solve(session, student, other, NOON - timedelta(days=40))
        _exam_copy(
            session, copied, NOON - timedelta(hours=1), NOON + timedelta(hours=1), student=student
        )

        chosen = today()
        assert (chosen.problem_id, chosen.source) == (other.problem_id, source)

    def test_problem_already_assigned_is_kept_when_added_to_an_exam(self, session, student, today):
        copied = _bank(session, "Copied")
        _bank(session, "Other")
        assert today().problem_id == copied.problem_id

        _exam_copy(
            session, copied, NOON + timedelta(days=1), NOON + timedelta(days=2), student=student
        )
        assert today().problem_id == copied.problem_id

    def test_exam_problem_is_never_chosen(self, session, student, today):
        solved = _exam_copy(
            session, None, NOON - timedelta(days=90), NOON - timedelta(days=89), student=student
        )
        make_solve(session, student, solved, NOON - timedelta(days=60))

        assert today() is None

    def test_class_problem_is_never_chosen(self, session, student, today):
        teacher = make_user(session, "GV1", Role.TEACHER)
        course = make_course(session, teacher, "C0")
        make_enrollment(session, course, student)
        own = make_problem(session, make_lesson(session, course))
        make_testcase(session, own)
        make_solve(session, student, own)

        assert today() is None
        assert _rows(session) == []


# ─── Nguồn 4: ôn lại ──────────────────────────────────────────────────────────


def _days_ago(days, hour=12):
    return datetime(2026, 3, 15, hour, tzinfo=VN_TZ) - timedelta(days=days)


class TestReviewSource:
    def test_solved_thirty_days_ago_first(self, session, student, today):
        recent, old = _bank(session, "29"), _bank(session, "30")
        make_solve(session, student, recent, _days_ago(29, hour=0))
        make_solve(session, student, old, _days_ago(30, hour=23))
        # Đã ôn rồi vẫn đứng trước nhóm mới giải
        make_daily_problem(session, student, old, TODAY - timedelta(days=1), "review")

        daily = today()

        assert (daily.problem_id, daily.source, daily.done) == (old.problem_id, "review", False)

    def test_never_reviewed_then_least_recently_then_oldest_solve(self, session, student, today):
        reviewed_late, reviewed_early, newer, older = (
            _bank(session, name) for name in ("late", "early", "newer", "older")
        )
        make_solve(session, student, reviewed_late, _days_ago(300))
        make_solve(session, student, reviewed_early, _days_ago(200))
        make_solve(session, student, newer, _days_ago(40))
        make_solve(session, student, older, _days_ago(50))
        make_daily_problem(session, student, reviewed_late, TODAY - timedelta(days=5), "review")
        make_daily_problem(session, student, reviewed_early, TODAY - timedelta(days=9), "review")
        # Được giao như bài mới thì không tính là đã giao ôn
        make_daily_problem(session, student, older, TODAY - timedelta(days=50), "bank")

        order = [today(NOON + timedelta(days=offset)).problem_id for offset in range(4)]

        assert order == [
            problem.problem_id for problem in (older, newer, reviewed_early, reviewed_late)
        ]

    def test_ties_take_smallest_id_and_ignore_other_students(self, session, student, today):
        other = make_user(session, "6451000002", Role.STUDENT)
        first, second = _bank(session, "1"), _bank(session, "2")
        for problem in (second, first):
            make_solve(session, student, problem)
        make_daily_problem(session, other, first, TODAY - timedelta(days=1), "review")

        assert today().problem_id == first.problem_id

    def test_problem_in_locked_stage_can_be_reviewed(self, session, student, today):
        _stage(session, 1, "practice", student=student)[1][0].practice_enabled = False
        _, [solved] = _stage(session, 2, "practice")
        make_solve(session, student, solved)

        assert today().problem_id == solved.problem_id

    def test_disabled_problem_is_not_reviewed(self, session, student, today):
        make_solve(session, student, _bank(session, practice_enabled=False))

        assert today() is None

    def test_done_needs_practice_submission_from_midnight(self, session, student, today):
        problem = _bank(session)
        make_solve(session, student, problem, _days_ago(40))
        copy = _class_copy(session, problem, end=NOON + timedelta(days=9), student=student)
        midnight = datetime(2026, 3, 15, tzinfo=VN_TZ)
        for target, status, at in [
            (problem, "accepted", midnight - timedelta(seconds=1)),
            (problem, "wrong_answer", THIS_MORNING),
            (copy, "accepted", THIS_MORNING),
        ]:
            make_submission(session, target, student, status=status, submitted_datetime=at)
        make_submission(
            session, problem, student, status="accepted",
            submitted_datetime=midnight + timedelta(days=1),
        )
        assert (today().source, today().done) == ("review", False)

        make_submission(
            session, problem, student, status="accepted", submitted_datetime=midnight
        )
        assert (today().source, today().done) == ("review", True)


# ─── Bài đang chờ kết quả từ hôm trước ────────────────────────────────────────


class TestWaitingFromEarlierDay:
    @pytest.mark.parametrize(
        ("status", "submitted_at", "skipped"),
        [
            ("pending", LAST_NIGHT, True),
            ("processing", LAST_NIGHT, True),
            ("pending", LAST_NIGHT - timedelta(days=9), True),
            ("internal_error", LAST_NIGHT, True),
            ("internal_error", LAST_NIGHT - timedelta(days=1), False),
            ("wrong_answer", LAST_NIGHT, False),
            ("pending", THIS_MORNING, False),
        ],
    )
    def test_unsolved_problem(self, session, student, today, status, submitted_at, skipped):
        first, second = _bank(session, "1"), _bank(session, "2")
        make_submission(session, first, student, status=status, submitted_datetime=submitted_at)

        assert today().problem_id == (second if skipped else first).problem_id

    def test_pending_class_copy_counts(self, session, student, today):
        first, second = _bank(session, "1"), _bank(session, "2")
        copy = _class_copy(session, first, end=NOON - timedelta(hours=1), student=student)
        make_submission(session, copy, student, status="pending", submitted_datetime=LAST_NIGHT)

        assert today().problem_id == second.problem_id

    @pytest.mark.parametrize("source", ["stage", "extra", "bank"])
    @pytest.mark.parametrize("on_copy", [False, True], ids=["practice", "class copy"])
    @pytest.mark.parametrize(("submitted_at", "skipped"), [(LAST_NIGHT, True), (THIS_MORNING, False)])
    def test_accepted_between_sync_and_choosing(
        self, session, student, today, monkeypatch, source, on_copy, submitted_at, skipped
    ):
        """Bài vừa chấm đúng sau lần bù tiến độ thì chưa có trong ``problem_solve``."""
        if source == "bank":
            first, second = _bank(session, "1"), _bank(session, "2")
        else:
            section = "practice" if source == "stage" else "challenge"
            _, [first, second] = _stage(session, 1, section, section, student=student)
        target = first
        if on_copy:
            target = _class_copy(session, first, end=LAST_NIGHT, student=student)
        make_submission(
            session, target, student, status="accepted", submitted_datetime=submitted_at
        )
        monkeypatch.setattr(progress, "sync_progress", lambda *args: None)

        daily = today()

        assert (daily.problem_id, daily.source) == (
            (second if skipped else first).problem_id, source
        )

    def test_other_students_submission_does_not_count(self, session, today):
        first = _bank(session)
        other = make_user(session, "6451000002", Role.STUDENT)
        make_submission(session, first, other, status="pending", submitted_datetime=LAST_NIGHT)

        assert today().problem_id == first.problem_id

    @pytest.mark.parametrize(("status", "offered"), [("pending", False), ("internal_error", True)])
    def test_only_review_problem(self, session, student, today, status, offered):
        """Máy chấm lỗi hôm qua không được làm sinh viên hết bài ôn hôm nay."""
        problem = _bank(session)
        make_solve(session, student, problem)
        make_submission(session, problem, student, status=status, submitted_datetime=LAST_NIGHT)

        assert (today() is not None) is offered

    def test_submitted_before_midnight_graded_after_opening(self, session, student, today):
        """Nộp 23:59, mở trang 00:01, chấm xong 00:02: bài hôm nay không tự thành "xong"."""
        first, second = _bank(session, "1"), _bank(session, "2")
        make_daily_problem(session, student, first, TODAY - timedelta(days=1))
        submission = make_submission(
            session, first, student, status="pending", submitted_datetime=LAST_NIGHT
        )
        opened = datetime(2026, 3, 15, 0, 1, tzinfo=VN_TZ)
        assert today(opened).problem_id == second.problem_id

        submission.status = "accepted"
        session.add(submission)
        daily = today(opened + timedelta(minutes=1))

        assert (daily.problem_id, daily.done) == (second.problem_id, False)

    def test_already_assigned_problem_turns_out_solved_yesterday(self, session, student, today):
        first, second = _bank(session, "1"), _bank(session, "2")
        assert today().problem_id == first.problem_id
        make_submission(
            session, first, student, status="accepted", submitted_datetime=LAST_NIGHT
        )

        daily = today()

        assert (daily.problem_id, daily.done) == (second.problem_id, False)
        assert _rows(session) == [(TODAY, second.problem_id, "bank")]

    def test_solved_yesterday_and_nothing_else_becomes_review(self, session, student, today):
        only = _bank(session)
        today()
        make_submission(session, only, student, status="accepted", submitted_datetime=LAST_NIGHT)

        daily = today()

        assert (daily.problem_id, daily.source, daily.done) == (only.problem_id, "review", False)


# ─── Giữ hoặc đổi bài trong ngày ──────────────────────────────────────────────


class TestKeepOrReplace:
    def test_same_problem_all_day_even_after_done(self, session, student, today):
        first, second = _bank(session, "1"), _bank(session, "2")
        assert today(datetime(2026, 3, 15, tzinfo=VN_TZ)).problem_id == first.problem_id
        make_submission(
            session, first, student, status="accepted", submitted_datetime=THIS_MORNING
        )

        end_of_day = datetime(2026, 3, 15, 23, 59, 59, tzinfo=VN_TZ)
        daily = today(end_of_day)
        assert (daily.problem_id, daily.done) == (first.problem_id, True)

        tomorrow = today(end_of_day + timedelta(seconds=1))
        assert (tomorrow.problem_id, tomorrow.done) == (second.problem_id, False)
        assert _rows(session) == [
            (TODAY, first.problem_id, "bank"),
            (TODAY + timedelta(days=1), second.problem_id, "bank"),
        ]

    def test_done_through_class_copy(self, session, student, today):
        problem = _bank(session)
        today()
        copy = _class_copy(session, problem, end=NOON + timedelta(days=1), student=student)
        make_submission(session, copy, student, status="accepted", submitted_datetime=THIS_MORNING)

        daily = today()

        assert (daily.problem_id, daily.done) == (problem.problem_id, True)

    def test_solved_from_next_midnight_is_not_done_today(self, session, student, today):
        problem = _bank(session)
        make_daily_problem(session, student, problem, TODAY)
        make_solve(session, student, problem, datetime(2026, 3, 16, tzinfo=VN_TZ))

        daily = today(datetime(2026, 3, 15, 23, 59, 59, tzinfo=VN_TZ))

        assert (daily.problem_id, daily.done) == (problem.problem_id, False)

    def test_each_student_has_own_problem(self, session, student, today):
        first, second = _bank(session, "1"), _bank(session, "2")
        other = make_user(session, "6451000002", Role.STUDENT)
        make_solve(session, other, first)

        assert today().problem_id == first.problem_id
        assert today(user=other).problem_id == second.problem_id

    def _break(self, session, problem, how):
        if how == "disabled":
            problem.practice_enabled = False
            session.add(problem)
        else:
            for testcase in session.exec(
                select(Testcase).where(Testcase.problem_id == problem.problem_id)
            ):
                session.delete(testcase)
        session.flush()

    @pytest.mark.parametrize("how", ["disabled", "no_testcase"])
    @pytest.mark.parametrize(
        ("status", "submitted_at", "kept"),
        [
            (None, None, False),
            ("wrong_answer", THIS_MORNING, False),
            ("pending", THIS_MORNING, True),
            ("processing", THIS_MORNING, True),
            # Chấm lại đúng vẫn có lửa nên không cần giữ; bài ôn thì khác, xem test bên dưới
            ("internal_error", THIS_MORNING, False),
            ("accepted", THIS_MORNING, True),
            ("pending", LAST_NIGHT, False),
        ],
    )
    def test_problem_becomes_unusable(
        self, session, student, today, how, status, submitted_at, kept
    ):
        first, second = _bank(session, "1"), _bank(session, "2")
        make_daily_problem(session, student, first, TODAY)
        if status is not None:
            make_submission(
                session, first, student, status=status, submitted_datetime=submitted_at
            )
        self._break(session, first, how)

        daily = today()

        assert daily.problem_id == (first if kept else second).problem_id
        assert daily.done is (status == "accepted")

    def test_disabled_while_class_copy_is_grading(self, session, student, today):
        first, _second = _bank(session, "1"), _bank(session, "2")
        make_daily_problem(session, student, first, TODAY)
        copy = _class_copy(session, first, end=NOON, student=student)
        make_submission(session, copy, student, status="pending", submitted_datetime=THIS_MORNING)
        self._break(session, first, "disabled")

        assert today().problem_id == first.problem_id

    @pytest.mark.parametrize(
        ("on_copy", "kept"), [(False, True), (True, False)], ids=["practice", "class copy"]
    )
    def test_disabled_review_waiting_for_result(self, session, student, today, on_copy, kept):
        """Mất dòng bài ôn thì bài nộp đang chờ không còn cho lửa nữa, nên phải giữ lại."""
        first, second = _bank(session, "1"), _bank(session, "2")
        make_solve(session, student, first)
        make_daily_problem(session, student, first, TODAY, "review")
        target = first
        if on_copy:
            target = _class_copy(session, first, end=NOON, student=student)
        make_submission(
            session, target, student, status="internal_error", submitted_datetime=THIS_MORNING
        )
        self._break(session, first, "disabled")

        assert today().problem_id == (first if kept else second).problem_id

    def test_unusable_without_replacement(self, session, student, today):
        problem = _bank(session, practice_enabled=False)
        make_daily_problem(session, student, problem, TODAY)

        assert today() is None

    def test_deleted_problem_is_replaced(self, session, today):
        """Khoá ngoại CASCADE xoá dòng bài hôm nay cùng với bài (SQLite trong test không bật)."""
        first, second = _bank(session, "1"), _bank(session, "2")
        today()
        session.delete(session.exec(select(DailyProblem)).one())
        self._break(session, first, "no_testcase")
        session.delete(first)

        assert today().problem_id == second.problem_id

    def test_removed_from_stage_is_kept(self, session, today):
        _, [first, _second] = _stage(session, 1, "practice", "practice")
        assert today().problem_id == first.problem_id
        session.delete(session.exec(
            select(RoadmapItem).where(RoadmapItem.problem_id == first.problem_id)
        ).one())

        daily = today()

        assert (daily.problem_id, daily.source) == (first.problem_id, "stage")


# ─── Trình tự và ghi dữ liệu ──────────────────────────────────────────────────


class TestFlow:
    def test_waiting_is_read_before_sync_and_streak_last(
        self, session, student, today, monkeypatch
    ):
        _bank(session)
        student_id = student.user_id
        calls = []

        def spy(module, name):
            real = getattr(module, name)

            def wrapper(*args):
                calls.append((name, *args[1:]))
                return real(*args)

            monkeypatch.setattr(module, name, wrapper)

        spy(streak, "waiting_days")
        spy(progress, "sync_progress")
        spy(streak, "get_streak")
        today()

        waiting = streak.WaitingDays(days=frozenset(), reason=None)
        assert calls == [
            ("waiting_days", student_id, NOON),
            ("sync_progress", student_id),
            ("get_streak", student_id, TODAY, waiting),
        ]

    @pytest.mark.parametrize(
        ("source", "assigned", "redone", "expected"),
        [
            # (hàm, số dòng daily_problem đã ghi lúc gọi)
            ("review", False, True, [("sync_progress", 0), ("sync_progress", 1), ("get_streak", 1)]),
            ("review", False, False, [("sync_progress", 0), ("sync_progress", 1), ("get_streak", 1)]),
            ("review", True, True, [("sync_progress", 1), ("get_streak", 1)]),
            ("bank", False, False, [("sync_progress", 0), ("get_streak", 1)]),
        ],
        ids=["new and done", "new not done", "already assigned", "not review"],
    )
    def test_sync_again_when_review_is_newly_assigned(
        self, session, student, today, monkeypatch, source, assigned, redone, expected
    ):
        """Làm lại bài cũ trước khi mở trang: bài ôn vừa giao đã xong thì lửa phải có ngay."""
        problem = _bank(session)
        if source == "review":
            make_solve(session, student, problem)
        if assigned:
            make_daily_problem(session, student, problem, TODAY, source)
        if redone:
            make_submission(
                session, problem, student, status="accepted", submitted_datetime=THIS_MORNING
            )
        calls = []
        for module, name in ((progress, "sync_progress"), (streak, "get_streak")):
            def spy(*args, name=name, real=getattr(module, name)):
                calls.append((name, len(_rows(session))))
                return real(*args)

            monkeypatch.setattr(module, name, spy)

        daily = today()

        assert (daily.source, daily.done) == (source, redone)
        assert calls == expected

    def test_new_review_with_pending_submission_is_waiting(
        self, session, student, today, monkeypatch
    ):
        """Nộp lại bài cũ, còn đang chấm, rồi mới mở trang: lần đầu đã phải báo đang chấm."""
        problem = _bank(session)
        make_solve(session, student, problem)
        make_submission(
            session, problem, student, status="pending", submitted_datetime=THIS_MORNING
        )
        seen = []
        real = streak.get_streak
        monkeypatch.setattr(
            streak, "get_streak", lambda *args: seen.append(args[-1]) or real(*args)
        )

        daily = today()

        assert (daily.source, daily.done) == ("review", False)
        assert seen == [streak.WaitingDays(days=frozenset({TODAY}), reason="grading")]

    def test_yesterday_graded_while_assigning_review_keeps_streak(
        self, session, student, today, monkeypatch
    ):
        """Bài hôm qua chấm xong giữa hai lần đọc chờ: hôm qua phải có lửa, không bị tính là lỡ."""
        make_solve(session, student, _bank(session, title="Cũ"))
        late = make_submission(
            session, _bank(session, title="Mới"), student, status="pending",
            submitted_datetime=NOON - timedelta(days=1),
        )
        real_waiting, real_streak = streak.waiting_days, streak.get_streak
        calls, seen = [], []

        def waiting_days(*args):
            calls.append(args)
            if len(calls) == 2:
                late.status = "accepted"
                session.add(late)
                session.commit()
            return real_waiting(*args)

        def get_streak(*args):
            seen.append(real_streak(*args))
            return seen[-1]

        monkeypatch.setattr(streak, "waiting_days", waiting_days)
        monkeypatch.setattr(streak, "get_streak", get_streak)

        assert today().source == "review"
        assert (seen[0].current, seen[0].freezes_left) == (1, 2)

    def test_reads_again_after_lock(self, session, student, today, monkeypatch):
        """Request khác vừa giao bài trong lúc chờ khoá: giữ bài đó, không chọn lại."""
        _first, second = _bank(session, "1"), _bank(session, "2")
        make_daily_problem(session, student, second, TODAY)
        real = daily_service._read_daily
        reads = []

        def read(*args):
            reads.append(args)
            return None if len(reads) == 1 else real(*args)

        monkeypatch.setattr(daily_service, "_read_daily", read)

        assert today().problem_id == second.problem_id
        assert len(reads) == 2
        assert _rows(session) == [(TODAY, second.problem_id, "bank")]

    def test_problem_vanishing_while_choosing(self, session, today, monkeypatch):
        """Admin tắt bài giữa lúc chọn và lúc khoá: chọn lại bài khác."""
        first, second = _bank(session, "1"), _bank(session, "2")
        first_id, second_id = first.problem_id, second.problem_id
        real = daily_service._choose
        chosen = []

        def choose(*args):
            choice = real(*args)
            if not chosen:
                first.practice_enabled = False
                session.add(first)
                session.flush()
            chosen.append(choice)
            return choice

        monkeypatch.setattr(daily_service, "_choose", choose)

        assert today().problem_id == second_id
        assert chosen == [(first_id, "bank"), (second_id, "bank")]

    def test_gives_up_after_three_attempts(self, session, today, monkeypatch):
        _bank(session)
        gone = _bank(session, practice_enabled=False).problem_id
        attempts = []

        def choose(*args):
            attempts.append(args)
            return gone, "bank"

        monkeypatch.setattr(daily_service, "_choose", choose)

        assert today() is None
        assert len(attempts) == 3
        assert _rows(session) == []

    def test_lock_order_and_read_only_second_call(self, session, engine, today):
        _bank(session)
        session.commit()
        locks = []

        def record(state):
            if state.is_select and state.statement._for_update_arg is not None:
                sql = str(state.statement.compile(dialect=postgresql.dialect()))
                locks.append((sql.split("FROM ")[1].split()[0], sql.split(" FOR ")[1].strip()))

        event.listen(session, "do_orm_execute", record)
        try:
            today()
            assert locks == [('"user"', "NO KEY UPDATE"), ("problem", "KEY SHARE")]
            locks.clear()
            with count_queries(engine) as queries:
                today()
        finally:
            event.remove(session, "do_orm_execute", record)

        assert locks == []
        assert not [s for s in queries.statements if not s.lstrip().startswith("SELECT")]

    def test_query_count_does_not_grow(self, session, engine, student, today):
        """Đi hết cả bốn nguồn: mọi bài trong chặng và ngân hàng đều đã giải."""
        counts = []
        for size in (1, 5):
            for _ in range(size):
                _, problems = _stage(session, 1, "practice", "challenge")
                for problem in (*problems, _bank(session)):
                    make_solve(session, student, problem)
            progress.sync_progress(session, student.user_id)  # chỉ đo phần chọn bài
            session.expire_all()
            with count_queries(engine) as queries:
                daily = today(NOON + timedelta(days=size))
            assert daily.source == "review"
            counts.append(queries.count)

        assert counts[0] == counts[1]

    def test_late_recorded_solve_is_used(self, session, student, today):
        """Tiến độ chưa kịp ghi lúc chấm vẫn được bù trước khi chọn bài."""
        first, second = _bank(session, "1"), _bank(session, "2")
        make_submission(session, first, student, status="accepted", submitted_datetime=LAST_NIGHT)

        assert today().problem_id == second.problem_id
        assert session.exec(select(ProblemSolve.problem_id)).all() == [first.problem_id]


# ─── Quyền "bài hôm nay" ──────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("offset", "enabled", "expected"),
    [(0, True, True), (1, True, True), (2, True, False), (-1, True, False),
     (0, False, False), (1, False, False)],
)
def test_is_daily_problem(session, student, offset, enabled, expected):
    problem = _bank(session, practice_enabled=enabled)
    other = make_user(session, "6451000002", Role.STUDENT)
    make_daily_problem(session, student, problem, TODAY - timedelta(days=offset))

    def check(user, problem_id):
        return daily_service.is_daily_problem(session, problem_id, user.user_id, TODAY)

    assert check(student, problem.problem_id) is expected
    assert check(other, problem.problem_id) is False
    assert check(student, problem.problem_id + 1) is False
