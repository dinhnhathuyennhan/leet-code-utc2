"""Luật ngân hàng đề khi bài được dùng ở khu luyện tập, và phần bài trong buổi học giữ nguyên."""

from datetime import datetime

import pytest
from sqlalchemy import event, insert, update
from sqlalchemy.dialects import postgresql
from sqlmodel import Session, select

from app.core.dependencies import Role
from app.core.exceptions import ConflictError, InvalidFormatError
from app.core.utils.datetime_utils import VN_TZ, as_utc, now_utc
from app.models import Lesson, Problem, ProblemSolve, RoadmapItem, StudentStage, Submission
from app.models import Testcase as CaseRow
from app.modules.lessons import service as lesson_service
from app.modules.lessons.schemas import LessonDuplicateRequest, LessonUpdateRequest
from app.modules.practice import progress
from app.modules.problems import service as problem_service
from app.modules.problems.schemas import (
    AdminTestcaseMutation,
    ProblemTestcaseUpdate,
    ProblemUpdateRequest,
)
from app.modules.testcases import service as testcase_service
from app.modules.testcases.schemas import TestcaseBatchRequest as BatchRequest
from app.modules.testcases.schemas import TestcaseUpdateRequest as CaseUpdateRequest
from tests.support.fixtures.builders import (
    SOLVE_SIGNATURE,
    make_course,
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

pytest_plugins = ("tests.support.fixtures.db_fixtures",)

FINISHED = ("accepted", "wrong_answer", "compile_error", "internal_error")
ACTIVE = ("pending", "processing")
OLD_UPDATE = datetime(2026, 1, 5, tzinfo=VN_TZ)
RENAMED_SIGNATURE = {**SOLVE_SIGNATURE, "function_name": "add"}


# Câu đọc cả dòng problem; câu kiểm tra quyền sao chép chỉ lấy vài cột đầu
READ_PROBLEM = "SELECT problem.problem_id, problem.lesson_id, problem.exam_id, problem.title"


@pytest.fixture
def admin(session: Session):
    return make_user(session, "AD001", Role.ADMIN)


@pytest.fixture
def teacher(session: Session):
    return make_user(session, "GV001", Role.TEACHER)


@pytest.fixture
def student(session: Session):
    return make_user(session, "6451000001", Role.STUDENT)


@pytest.fixture
def course(session: Session, teacher):
    return make_course(session, teacher, "CS101")


@pytest.fixture
def lesson(session: Session, course):
    return make_lesson(session, course)


def _problem(session: Session, lesson=None, **overrides) -> Problem:
    """Đề ``solve(a, b)`` với 11 testcase (4 mẫu, 7 ẩn): còn thừa một để thử xoá."""
    problem = make_problem(
        session, lesson,
        **{"signature": dict(SOLVE_SIGNATURE), "function_name": "solve",
           "total_number_testcase": 11, **overrides},
    )
    for i in range(11):
        make_testcase(
            session, problem, input_value=f"[{i},{i + 1}]",
            expected_output=str(2 * i + 1), is_sample=i < 4,
        )
    return problem


@pytest.fixture
def bank(session: Session) -> Problem:
    return _problem(session)


@pytest.fixture
def linked(session: Session, lesson, bank) -> Problem:
    """Bản sao trong buổi học, còn nối với bài ngân hàng."""
    return _problem(session, lesson, source_problem_id=bank.problem_id)


def _cases(session: Session, problem: Problem) -> list[CaseRow]:
    return list(session.exec(
        select(CaseRow).where(CaseRow.problem_id == problem.problem_id).order_by(CaseRow.testcase_id)
    ).all())


def _items(count: int = 11, samples: int = 4) -> list[dict]:
    return [
        {"input": [i, i + 1], "expected_output": 2 * i + 1, "is_sample": i < samples}
        for i in range(count)
    ]


def _patch(items: list[dict] | None = None, **fields) -> ProblemUpdateRequest:
    if items is not None:
        fields["testcases"] = [ProblemTestcaseUpdate(**item) for item in items]
    return ProblemUpdateRequest(**fields)


def _mutation(a: int = 50, b: int = 1, is_sample: bool = False) -> AdminTestcaseMutation:
    return AdminTestcaseMutation(input=[a, b], expected_output=a + b, is_sample=is_sample)


# ---------- Liên kết bản sao -> bài nguồn ----------


class TestCopyKeepsSource:
    def _copy(self, session, problem, lesson, user) -> Problem:
        return problem_service.copy_problems_to_lesson(
            session, [problem.problem_id], lesson, user
        )[0]

    def test_copy_of_bank_problem_points_to_it(self, session, bank, lesson, teacher):
        assert self._copy(session, bank, lesson, teacher).source_problem_id == bank.problem_id

    def test_copy_of_a_copy_points_to_the_bank_problem(self, session, bank, linked, course, teacher):
        target = make_lesson(session, course, lesson_name="L2", lesson_number=2)

        clone = self._copy(session, linked, target, teacher)

        assert clone.problem_id != linked.problem_id
        assert clone.source_problem_id == bank.problem_id

    def test_copy_of_unlinked_lesson_problem_has_no_source(self, session, lesson, course, teacher):
        own = _problem(session, lesson)
        target = make_lesson(session, course, lesson_name="L2", lesson_number=2)

        assert self._copy(session, own, target, teacher).source_problem_id is None

    def test_duplicated_lesson_keeps_source(self, session, bank, linked, lesson, course, teacher):
        lesson_service.duplicate_lesson(
            session, course.course_id, lesson.lesson_id,
            LessonDuplicateRequest(new_start_date="2026-02-01", new_end_date="2026-02-10"), teacher,
        )

        copies = session.exec(select(Problem).where(Problem.lesson_id.is_not(None))).all()
        assert len(copies) == 2
        assert {copy.source_problem_id for copy in copies} == {bank.problem_id}


# ---------- Bài trong buổi học: đổi nội dung chấm thì cắt liên kết ----------


class TestLessonProblemUnlinksOnChange:
    @pytest.fixture
    def path(self, course, lesson, linked):
        return course.course_id, lesson.lesson_id, linked.problem_id

    def _source(self, session, problem) -> int | None:
        session.expire_all()
        return session.get(Problem, problem.problem_id).source_problem_id

    def test_patch_signature(self, session, path, linked, teacher):
        renamed = {**SOLVE_SIGNATURE, "function_name": "add"}
        problem_service.update_problem(session, *path, _patch(signature=renamed), teacher)
        assert self._source(session, linked) is None

    def test_patch_testcase_content(self, session, path, linked, teacher):
        items = _items()
        items[0] = {"input": [70, 1], "expected_output": 71, "is_sample": True}
        problem_service.update_problem(session, *path, _patch(items), teacher)
        assert self._source(session, linked) is None

    def test_patch_testcase_order(self, session, path, linked, teacher):
        items = _items()
        items[0], items[1] = items[1], items[0]
        problem_service.update_problem(session, *path, _patch(items), teacher)
        assert self._source(session, linked) is None

    @pytest.mark.parametrize(
        "data",
        [
            _patch(_items()),
            _patch(_items(samples=3)),
            _patch(signature=dict(SOLVE_SIGNATURE)),
            _patch(title="Tên khác", time_limit_seconds=5),
        ],
        ids=["same-set", "only-is-sample", "same-signature", "other-fields"],
    )
    def test_patch_without_content_change_keeps_source(
        self, session, path, linked, bank, teacher, data
    ):
        problem_service.update_problem(session, *path, data, teacher)
        assert self._source(session, linked) == bank.problem_id

    def test_upload_new_set(self, session, path, linked, teacher):
        problem_service.replace_testcases(session, *path, _items(count=10), teacher)
        assert self._source(session, linked) is None

    @pytest.mark.parametrize("samples", [4, 3], ids=["same-set", "only-is-sample"])
    def test_upload_same_content_keeps_source(self, session, path, linked, bank, teacher, samples):
        problem_service.replace_testcases(session, *path, _items(samples=samples), teacher)
        assert self._source(session, linked) == bank.problem_id

    def test_rejected_upload_keeps_source(self, session, path, linked, bank, teacher):
        session.commit()
        with pytest.raises(InvalidFormatError):
            problem_service.replace_testcases(session, *path, _items(count=9), teacher)
        session.rollback()
        assert self._source(session, linked) == bank.problem_id
        assert len(_cases(session, linked)) == 11

    def test_add_testcase(self, session, path, linked, teacher):
        testcase_service.add_testcase(
            session, *path, ProblemTestcaseUpdate(input=[9, 9], expected_output=18), teacher
        )
        assert self._source(session, linked) is None

    def test_update_testcase_content(self, session, path, linked, teacher):
        case = _cases(session, linked)[0]
        testcase_service.update_testcase(
            session, *path, case.testcase_id, CaseUpdateRequest(expected_output=99), teacher
        )
        assert self._source(session, linked) is None

    @pytest.mark.parametrize(
        "data",
        [CaseUpdateRequest(is_sample=False),
         CaseUpdateRequest(input=[0, 1], expected_output=1, is_sample=True)],
        ids=["only-is-sample", "same-values"],
    )
    def test_update_testcase_without_content_change_keeps_source(
        self, session, path, linked, bank, teacher, data
    ):
        case = _cases(session, linked)[0]
        testcase_service.update_testcase(session, *path, case.testcase_id, data, teacher)
        assert self._source(session, linked) == bank.problem_id

    def test_delete_testcase(self, session, path, linked, teacher):
        case = _cases(session, linked)[-1]
        testcase_service.delete_testcase(session, *path, case.testcase_id, teacher)
        assert self._source(session, linked) is None

    def test_batch_is_sample_keeps_source(self, session, path, linked, bank, teacher):
        case = _cases(session, linked)[0]
        testcase_service.batch_update_sample(
            session, *path, BatchRequest(testcase_ids=[case.testcase_id], is_sample=False), teacher
        )
        assert self._source(session, linked) == bank.problem_id


# ---------- Bài trong buổi học: vẫn khoá khi đã có bài nộp ----------


class TestLessonProblemStaysLocked:
    @pytest.fixture
    def path(self, session, course, lesson, linked, student):
        make_submission(session, linked, student, status="accepted", passed_count=11)
        session.commit()
        return course.course_id, lesson.lesson_id, linked.problem_id

    def test_patch_testcases_and_time_limit(self, session, path, teacher):
        for data in (_patch(_items(count=10)), _patch(_items(samples=3)), _patch(time_limit_seconds=9)):
            with pytest.raises(ConflictError, match="đã có bài nộp"):
                problem_service.update_problem(session, *path, data, teacher)

    def test_upload(self, session, path, teacher):
        with pytest.raises(ConflictError, match="đã có bài nộp"):
            problem_service.replace_testcases(session, *path, _items(), teacher)

    def test_single_testcase_api(self, session, path, linked, teacher):
        case_id = _cases(session, linked)[0].testcase_id
        calls = (
            lambda: testcase_service.add_testcase(
                session, *path, ProblemTestcaseUpdate(input=[9, 9], expected_output=18), teacher),
            lambda: testcase_service.update_testcase(
                session, *path, case_id, CaseUpdateRequest(expected_output=5), teacher),
            lambda: testcase_service.delete_testcase(session, *path, case_id, teacher),
            lambda: testcase_service.batch_update_sample(
                session, *path, BatchRequest(testcase_ids=[case_id], is_sample=False), teacher),
        )
        for call in calls:
            with pytest.raises(ConflictError, match="đã có bài nộp"):
                call()
        assert len(_cases(session, linked)) == 11


# ---------- Bài ngân hàng: sửa được khi không còn bài đang chấm ----------


class TestBankProblemEdits:
    @pytest.fixture
    def edits(self, session, bank, admin):
        """Mọi đường đổi testcase của bài ngân hàng; mỗi test chỉ gọi một đường."""
        problem_id = bank.problem_id
        case_id = _cases(session, bank)[-1].testcase_id
        return {
            "patch": lambda: problem_service.update_bank_problem(
                session, problem_id, _patch(_items(count=10))),
            "patch_is_sample": lambda: problem_service.update_bank_problem(
                session, problem_id, _patch(_items(samples=3))),
            "add": lambda: problem_service.add_admin_testcase(session, problem_id, _mutation(), admin),
            "update": lambda: problem_service.update_admin_testcase(
                session, problem_id, case_id, _mutation(), admin),
            "update_is_sample": lambda: problem_service.update_admin_testcase(
                session, problem_id, case_id, _mutation(10, 11, True), admin),
            "delete": lambda: problem_service.delete_admin_testcase(session, problem_id, case_id),
        }

    EDITS = ("patch", "patch_is_sample", "add", "update", "update_is_sample", "delete")

    @pytest.mark.parametrize("edit", EDITS)
    def test_testcases_editable_after_grading_and_stamped(self, session, bank, student, edits, edit):
        for status in FINISHED:
            make_submission(session, bank, student, status=status)
        bank.testcases_updated_at = OLD_UPDATE
        session.commit()
        before = now_utc()

        edits[edit]()

        session.refresh(bank)
        assert as_utc(bank.testcases_updated_at) >= before
        assert bank.total_number_testcase == len(_cases(session, bank))

    @pytest.mark.parametrize("status", ACTIVE)
    @pytest.mark.parametrize("edit", EDITS)
    def test_testcases_locked_while_grading(self, session, bank, student, edits, edit, status):
        make_submission(session, bank, student, status="accepted")
        make_submission(session, bank, student, status=status)
        session.commit()

        with pytest.raises(ConflictError, match="đang chấm"):
            edits[edit]()

        session.rollback()
        session.refresh(bank)
        assert bank.testcases_updated_at is None
        assert len(_cases(session, bank)) == 11

    def test_time_limit(self, session, bank, student):
        submission = make_submission(session, bank, student, status="pending")
        session.commit()
        with pytest.raises(ConflictError, match="đang chấm"):
            problem_service.update_bank_problem(session, bank.problem_id, _patch(time_limit_seconds=9))
        submission.status = "accepted"
        session.commit()

        result = problem_service.update_bank_problem(
            session, bank.problem_id, _patch(time_limit_seconds=9))

        assert result.time_limit_seconds == 9
        assert bank.testcases_updated_at is None

    def test_signature_stays_locked_after_any_submission(self, session, bank, student):
        make_submission(session, bank, student, status="accepted")
        session.commit()
        renamed = {**SOLVE_SIGNATURE, "function_name": "add"}
        with pytest.raises(ConflictError, match="đã có bài nộp"):
            problem_service.update_bank_problem(session, bank.problem_id, _patch(signature=renamed))

    def test_resending_same_values_while_grading_is_allowed(self, session, bank, student):
        make_submission(session, bank, student, status="pending")
        session.commit()

        result = problem_service.update_bank_problem(session, bank.problem_id, _patch(
            _items(), title="Tên mới", signature=dict(SOLVE_SIGNATURE), time_limit_seconds=2))

        assert result.title == "Tên mới"
        assert bank.testcases_updated_at is None

    def test_admin_update_with_same_values_is_not_stamped(self, session, bank, admin):
        case = _cases(session, bank)[-1]
        problem_service.update_admin_testcase(
            session, bank.problem_id, case.testcase_id, _mutation(10, 11), admin)
        assert bank.testcases_updated_at is None


# ---------- practice_enabled và in_roadmap ----------


class TestPracticeEnabled:
    def _set(self, session, problem, value):
        return problem_service.update_bank_problem(
            session, problem.problem_id, ProblemUpdateRequest(practice_enabled=value))

    @pytest.mark.parametrize("current", [True, False])
    def test_null_or_missing_keeps_value(self, session, current):
        problem = _problem(session, practice_enabled=current)
        assert self._set(session, problem, None).practice_enabled is current
        result = problem_service.update_bank_problem(
            session, problem.problem_id, ProblemUpdateRequest(title="Tên mới"))
        assert result.practice_enabled is current

    def test_admin_turns_it_off_and_on(self, session, bank):
        assert self._set(session, bank, False).practice_enabled is False
        assert self._set(session, bank, True).practice_enabled is True

    def test_cannot_turn_off_in_published_stage(self, session, bank):
        make_stage_item(session, make_stage(session, 1), bank, "practice")
        session.commit()

        with pytest.raises(ConflictError, match="chặng"):
            problem_service.update_bank_problem(
                session, bank.problem_id, ProblemUpdateRequest(title="Đổi", practice_enabled=False))

        session.refresh(bank)
        assert bank.practice_enabled is True
        assert bank.title == "Two Sum"

    def test_published_stage_accepts_unchanged_or_enabling_value(self, session, bank):
        off = _problem(session, title="Off", practice_enabled=False)
        stage = make_stage(session, 1)
        make_stage_item(session, stage, bank, "practice")
        make_stage_item(session, stage, off, "practice", 1)
        assert self._set(session, bank, True).practice_enabled is True
        assert self._set(session, off, False).practice_enabled is False
        assert self._set(session, off, True).practice_enabled is True

    def test_can_turn_off_in_draft_stage(self, session, bank):
        make_stage_item(session, make_stage(session, 1, status="draft"), bank, "practice")
        assert self._set(session, bank, False).practice_enabled is False

    def test_lesson_problem_ignores_the_field(self, session, course, lesson, linked, teacher):
        result = problem_service.update_problem(
            session, course.course_id, lesson.lesson_id, linked.problem_id,
            ProblemUpdateRequest(title="Tên mới", practice_enabled=False), teacher,
        )
        assert result.title == "Tên mới"
        session.refresh(linked)
        assert linked.practice_enabled is True


class TestPracticeFieldsInResponses:
    def _list(self, session, user, **kwargs):
        return problem_service.list_problems(
            session, user, q=None, level=None, course_id=None, page=1, page_size=100, **kwargs)

    def test_only_published_stage_counts_as_in_roadmap(self, session, bank, admin, teacher):
        draft = _problem(session, title="Draft", practice_enabled=False)
        free = _problem(session, title="Free")
        make_stage_item(session, make_stage(session, 1), bank, "practice")
        make_stage_item(session, make_stage(session, 2, status="draft"), draft, "practice")
        expected = {
            bank.problem_id: (True, True), draft.problem_id: (False, False),
            free.problem_id: (True, False),
        }

        for user in (admin, teacher):
            items = self._list(session, user).items
            assert {i.id: (i.practice_enabled, i.in_roadmap) for i in items} == expected
            for problem_id, values in expected.items():
                detail = problem_service.get_bank_problem(session, problem_id, user)
                assert (detail.practice_enabled, detail.in_roadmap) == values

    def test_student_gets_null(self, session, course, lesson, linked, bank, teacher, student):
        make_enrollment(session, course, student)
        make_stage_item(session, make_stage(session, 1), bank, "practice")
        args = (session, course.course_id, lesson.lesson_id, linked.problem_id)

        detail = problem_service.get_problem_detail(*args, student)
        assert (detail.practice_enabled, detail.in_roadmap) == (None, None)
        assert all(
            (i.practice_enabled, i.in_roadmap) == (None, None)
            for i in self._list(session, student).items
        )
        detail = problem_service.get_problem_detail(*args, teacher)
        assert (detail.practice_enabled, detail.in_roadmap) == (True, True)

    @pytest.mark.parametrize(("status", "expected"), [("published", True), ("draft", False)])
    def test_copy_follows_its_source_until_unlinked(
        self, session, course, lesson, linked, bank, teacher, status, expected
    ):
        make_stage_item(session, make_stage(session, 1, status=status), bank, "practice")
        unlinked = _problem(session, lesson, title="Đã đổi testcase")

        in_roadmap = {i.id: i.in_roadmap for i in self._list(session, teacher).items}

        assert in_roadmap == {
            bank.problem_id: expected, linked.problem_id: expected, unlinked.problem_id: False,
        }
        for problem_id, value in in_roadmap.items():
            detail = problem_service.get_bank_problem(session, problem_id, teacher)
            assert detail.in_roadmap is value

    def test_list_query_count_does_not_depend_on_items(
        self, engine, session, admin, lesson, bank
    ):
        stage = make_stage(session, 1)
        make_stage_item(session, stage, bank, "practice")
        session.commit()
        _ = admin.role_id
        with count_queries(engine) as one:
            self._list(session, admin)
        for i in range(5):
            source = _problem(session, title=f"P{i}")
            make_stage_item(session, stage, source, "practice", i + 1)
            _problem(session, lesson, title=f"P{i}", source_problem_id=source.problem_id)
        session.commit()
        _ = admin.role_id
        with count_queries(engine) as many:
            items = self._list(session, admin).items
        assert [item.in_roadmap for item in items] == [True] * 11
        assert many.count == one.count

    def test_empty_list(self, session, admin):
        assert self._list(session, admin).items == []


# ---------- Xoá bài ngân hàng (khoá ngoại bật như PostgreSQL) ----------


class TestDeleteBankProblem:
    @pytest.mark.parametrize("status", ["draft", "published"])
    def test_problem_in_any_stage_is_kept(self, fk_session, status):
        problem = _problem(fk_session)
        make_stage_item(fk_session, make_stage(fk_session, 1, status=status), problem, "practice")
        fk_session.commit()

        with pytest.raises(ConflictError, match="chặng"):
            problem_service.delete_bank_problem(fk_session, problem.problem_id)

        assert len(_cases(fk_session, problem)) == 11

    def test_stage_item_added_right_after_the_check(self, fk_session, monkeypatch):
        """Chặng thêm bài sau khi kiểm tra: khoá ngoại chặn, phải ra 409 chứ không phải 500."""
        problem = _problem(fk_session)
        stage = make_stage(fk_session, 1)
        fk_session.commit()
        problem_id = problem.problem_id
        original = problem_service._is_in_stage

        def check_then_add(session, checked_id, **kwargs):
            result = original(session, checked_id, **kwargs)
            make_stage_item(session, stage, problem, "practice")
            return result

        monkeypatch.setattr(problem_service, "_is_in_stage", check_then_add)
        with pytest.raises(ConflictError, match="vừa được"):
            problem_service.delete_bank_problem(fk_session, problem_id)

        # Đã rollback: session dùng tiếp được, bài và testcase còn nguyên
        assert fk_session.get(Problem, problem_id) is not None
        assert len(_cases(fk_session, problem)) == 11
        assert fk_session.exec(select(RoadmapItem)).all() == []

    def test_free_problem_is_deleted_and_copies_are_unlinked(self, fk_session):
        teacher = make_user(fk_session, "GV001", Role.TEACHER)
        student = make_user(fk_session, "6451000001", Role.STUDENT)
        lesson = make_lesson(fk_session, make_course(fk_session, teacher, "CS101"))
        problem = _problem(fk_session)
        copy = _problem(fk_session, lesson, source_problem_id=problem.problem_id)
        make_solve(fk_session, student, problem)
        fk_session.commit()
        problem_id = problem.problem_id

        problem_service.delete_bank_problem(fk_session, problem_id)

        fk_session.expire_all()
        assert fk_session.get(Problem, problem_id) is None
        assert fk_session.get(Problem, copy.problem_id).source_problem_id is None
        assert fk_session.exec(select(ProblemSolve)).all() == []

    @pytest.fixture
    def two_copies(self, fk_session):
        """Bài ngân hàng có hai bản sao; sinh viên giải chúng ở hai ngày khác nhau."""
        teacher = make_user(fk_session, "GV001", Role.TEACHER)
        student = make_user(fk_session, "6451000001", Role.STUDENT)
        course = make_course(fk_session, teacher, "CS101")
        bank = _problem(fk_session)
        copies = []
        for number, day in ((1, 10), (2, 20)):
            lesson = make_lesson(fk_session, course, lesson_name=f"L{number}", lesson_number=number)
            copy = _problem(fk_session, lesson, source_problem_id=bank.problem_id)
            make_submission(
                fk_session, copy, student, status="accepted",
                submitted_datetime=datetime(2026, 1, day, 23, 59, 59, 123456, tzinfo=VN_TZ),
            )
            copies.append(copy)
        fk_session.commit()
        progress.sync_progress(fk_session, student.user_id)
        return student, bank, copies

    @pytest.mark.parametrize("counts", [True, False])
    def test_solved_copies_keep_streak_flag(self, fk_session, two_copies, counts):
        """Chỉ bản sao giải sớm nhất giữ cờ; xoá bài không được thêm ngày lửa."""
        student, bank, (first, second) = two_copies
        fk_session.get(ProblemSolve, (student.user_id, bank.problem_id)).counts_for_streak = counts
        fk_session.commit()

        problem_service.delete_bank_problem(fk_session, bank.problem_id)
        progress.sync_progress(fk_session, student.user_id)

        flags = {
            solve.problem_id: solve.counts_for_streak
            for solve in fk_session.exec(select(ProblemSolve)).all()
        }
        assert flags == {first.problem_id: counts, second.problem_id: False}

    def test_failed_delete_keeps_copies_linked(self, fk_session, two_copies, monkeypatch):
        """Khoá ngoại chặn xoá ở bước cuối: việc cắt bản sao cũng phải được rollback."""
        student, bank, copies = two_copies
        stage = make_stage(fk_session, 1)
        fk_session.commit()
        bank_id = bank.problem_id
        original = problem_service._is_in_stage

        def check_then_add(session, checked_id, **kwargs):
            result = original(session, checked_id, **kwargs)
            make_stage_item(session, stage, bank, "practice")
            return result

        monkeypatch.setattr(problem_service, "_is_in_stage", check_then_add)
        with pytest.raises(ConflictError, match="vừa được"):
            problem_service.delete_bank_problem(fk_session, bank_id)

        assert [copy.source_problem_id for copy in copies] == [bank_id, bank_id]
        assert progress.solved_problem_ids(fk_session, student.user_id) == {bank_id}

    def test_problem_with_submission_is_kept(self, fk_session):
        student = make_user(fk_session, "6451000001", Role.STUDENT)
        problem = _problem(fk_session)
        make_submission(fk_session, problem, student)
        fk_session.commit()
        with pytest.raises(ConflictError, match="đã có bài nộp"):
            problem_service.delete_bank_problem(fk_session, problem.problem_id)
        assert len(fk_session.exec(select(Submission)).all()) == 1


# ---------- Khoá dòng: chặng trước, bài sau ----------


class TestStageLocking:
    @pytest.fixture
    def locks(self, session) -> list[str]:
        """Bảng bị khoá dòng theo thứ tự, đọc từ SQL biên dịch cho PostgreSQL."""
        seen: list[str] = []

        def record(state):
            sql = str(state.statement.compile(dialect=postgresql.dialect()))
            if "FOR NO KEY UPDATE OF roadmap_stage" in sql:
                seen.append("roadmap_stage")
            elif "FOR UPDATE" in sql:
                seen.append("problem")

        event.listen(session, "do_orm_execute", record)
        yield seen
        event.remove(session, "do_orm_execute", record)

    @pytest.mark.parametrize(
        "name", ["disable", "patch_testcases", "add", "update", "delete_testcase", "delete"]
    )
    def test_stage_is_locked_before_problem(self, session, bank, admin, locks, name):
        case_id = _cases(session, bank)[-1].testcase_id
        problem_id = bank.problem_id
        {
            "disable": lambda: problem_service.update_bank_problem(
                session, problem_id, ProblemUpdateRequest(practice_enabled=False)),
            "patch_testcases": lambda: problem_service.update_bank_problem(
                session, problem_id, _patch(_items(count=10))),
            "add": lambda: problem_service.add_admin_testcase(session, problem_id, _mutation(), admin),
            "update": lambda: problem_service.update_admin_testcase(
                session, problem_id, case_id, _mutation(), admin),
            "delete_testcase": lambda: problem_service.delete_admin_testcase(
                session, problem_id, case_id),
            "delete": lambda: problem_service.delete_bank_problem(session, problem_id),
        }[name]()
        assert locks == ["roadmap_stage", "problem"]

    def test_signature_change_locks_only_the_problem(self, session, bank, linked, locks):
        renamed = {**SOLVE_SIGNATURE, "function_name": "add"}
        problem_service.update_bank_problem(session, bank.problem_id, _patch(signature=renamed))
        assert locks == ["problem"]

    def test_plain_edit_locks_only_the_problem(self, session, bank, locks):
        problem_service.update_bank_problem(session, bank.problem_id, _patch(title="Tên mới"))
        assert locks == ["problem"]

    @pytest.mark.parametrize("action", ["disable", "delete"])
    def test_problem_added_to_published_stage_between_the_two_locks(self, session, bank, action):
        """Chặng được đọc lại sau khi khoá bài, nên thấy cả chặng vừa thêm bài."""
        stage = make_stage(session, 1)
        session.commit()
        problem_id, stage_id = bank.problem_id, stage.stage_id

        def add_after_stage_lock(state):
            sql = str(state.statement.compile(dialect=postgresql.dialect()))
            if "FOR NO KEY UPDATE" in sql:
                result = state.invoke_statement().freeze()
                session.connection().execute(insert(RoadmapItem).values(
                    stage_id=stage_id, problem_id=problem_id, section="practice", position=0))
                return result()
            return None

        event.listen(session, "do_orm_execute", add_after_stage_lock)
        with pytest.raises(ConflictError, match="chặng"):
            if action == "disable":
                problem_service.update_bank_problem(
                    session, problem_id, ProblemUpdateRequest(practice_enabled=False))
            else:
                problem_service.delete_bank_problem(session, problem_id)
        assert session.get(Problem, problem_id).practice_enabled is True

    @pytest.mark.parametrize("status", ["published", "draft", None])
    def test_last_testcase_is_never_deleted(self, session, status):
        problem = make_problem(session, total_number_testcase=1)
        case = make_testcase(session, problem)
        if status:
            make_stage_item(session, make_stage(session, 1, status=status), problem, "practice")
        session.commit()
        with pytest.raises(ConflictError, match="ít nhất một testcase"):
            problem_service.delete_admin_testcase(session, problem.problem_id, case.testcase_id)
        assert len(_cases(session, problem)) == 1


# ---------- Đổi chữ ký bài ngân hàng: bản sao chữ ký cũ không còn là bài này ----------


class TestBankSignatureChange:
    @pytest.fixture
    def solved(self, session, linked, bank, student):
        """Sinh viên đã giải bản sao, tiến độ ghi cho bài ngân hàng."""
        make_submission(session, linked, student, status="accepted", passed_count=11)
        session.commit()
        progress.sync_progress(session, student.user_id)
        assert progress.solved_problem_ids(session, student.user_id) == {bank.problem_id}

    def _patch_bank(self, session, bank, **fields):
        problem_service.update_bank_problem(session, bank.problem_id, _patch(**fields))
        session.expire_all()

    def test_copies_are_unlinked_and_no_longer_count(
        self, session, course, linked, bank, student, solved
    ):
        other_bank = _problem(session, title="Other")
        second = _problem(
            session, make_lesson(session, course, lesson_name="L2", lesson_number=2),
            source_problem_id=bank.problem_id,
        )
        unrelated = _problem(session, session.get(Lesson, linked.lesson_id),
                             source_problem_id=other_bank.problem_id)
        make_solve(session, student, other_bank)

        self._patch_bank(session, bank, signature=RENAMED_SIGNATURE)

        assert (linked.source_problem_id, second.source_problem_id) == (None, None)
        assert unrelated.source_problem_id == other_bank.problem_id
        expected = {linked.problem_id, other_bank.problem_id}
        assert progress.solved_problem_ids(session, student.user_id) == expected
        progress.sync_progress(session, student.user_id)
        assert progress.solved_problem_ids(session, student.user_id) == expected

    @pytest.mark.parametrize("counts", [True, False])
    def test_solve_moves_to_the_copy_with_time_and_streak_flag(
        self, session, linked, bank, student, solved, counts
    ):
        """Dữ liệu cũ có ``counts_for_streak = false``: xoá rồi để sync ghi lại sẽ thành true."""
        solve = session.get(ProblemSolve, (student.user_id, bank.problem_id))
        solve.counts_for_streak, solved_at = counts, as_utc(solve.first_solved_at)
        session.commit()

        self._patch_bank(session, bank, signature=RENAMED_SIGNATURE)
        progress.sync_progress(session, student.user_id)

        moved = session.exec(select(ProblemSolve)).one()
        assert moved.problem_id == linked.problem_id
        assert (as_utc(moved.first_solved_at), moved.counts_for_streak) == (solved_at, counts)

    @pytest.mark.parametrize("counts", [True, False])
    def test_two_solved_copies_keep_their_own_time(
        self, session, course, linked, bank, student, solved, counts
    ):
        """Mỗi bản sao giữ giờ nộp riêng; cờ tính lửa chỉ theo bản sao giải sớm nhất."""
        second = _problem(
            session, make_lesson(session, course, lesson_name="L2", lesson_number=2),
            source_problem_id=bank.problem_id,
        )
        later = datetime(2026, 1, 20, tzinfo=VN_TZ)
        for at in (later, datetime(2026, 1, 25, tzinfo=VN_TZ)):
            make_submission(session, second, student, status="accepted", submitted_datetime=at)
        session.commit()
        progress.sync_progress(session, student.user_id)
        session.get(ProblemSolve, (student.user_id, bank.problem_id)).counts_for_streak = counts
        session.commit()

        self._patch_bank(session, bank, signature=RENAMED_SIGNATURE)
        progress.sync_progress(session, student.user_id)

        moved = {
            solve.problem_id: (as_utc(solve.first_solved_at), solve.counts_for_streak)
            for solve in session.exec(select(ProblemSolve)).all()
        }
        assert moved == {
            linked.problem_id: (datetime(2026, 1, 10, tzinfo=VN_TZ), counts),
            second.problem_id: (later, False),
        }

    @pytest.mark.parametrize("flags", [(True, False), (False, True)])
    def test_each_student_keeps_own_times_and_flag(
        self, session, course, linked, bank, student, flags
    ):
        """Hai sinh viên giải hai bản sao theo thứ tự ngược nhau: không lẫn giờ và cờ của nhau."""
        other = make_user(session, "6451000002", Role.STUDENT)
        second = _problem(
            session, make_lesson(session, course, lesson_name="L2", lesson_number=2),
            source_problem_id=bank.problem_id,
        )
        early, late = datetime(2026, 1, 10, tzinfo=VN_TZ), datetime(2026, 1, 20, tzinfo=VN_TZ)
        for user, copy, at in (
            (student, linked, early), (student, second, late),
            (other, second, early), (other, linked, late),
        ):
            make_submission(session, copy, user, status="accepted", submitted_datetime=at)
        for user, counts in zip((student, other), flags, strict=True):
            make_solve(session, user, bank, early).counts_for_streak = counts
        session.commit()

        self._patch_bank(session, bank, signature=RENAMED_SIGNATURE)
        for user in (student, other):
            progress.sync_progress(session, user.user_id)

        moved = {
            (solve.student_id, solve.problem_id):
                (as_utc(solve.first_solved_at), solve.counts_for_streak)
            for solve in session.exec(select(ProblemSolve)).all()
        }
        assert moved == {
            (student.user_id, linked.problem_id): (early, flags[0]),
            (student.user_id, second.problem_id): (late, False),
            (other.user_id, second.problem_id): (early, flags[1]),
            (other.user_id, linked.problem_id): (late, False),
        }

    def test_copies_solved_at_the_same_time_both_keep_flag(
        self, session, course, linked, bank, student, solved
    ):
        """Cùng giờ nộp sớm nhất là cùng một ngày lửa, giữ cả hai cũng không thêm ngày."""
        second = _problem(
            session, make_lesson(session, course, lesson_name="L2", lesson_number=2),
            source_problem_id=bank.problem_id,
        )
        make_submission(session, second, student, status="accepted")
        session.commit()

        self._patch_bank(session, bank, signature=RENAMED_SIGNATURE)

        flags = {
            solve.problem_id: solve.counts_for_streak
            for solve in session.exec(select(ProblemSolve)).all()
        }
        assert flags == {linked.problem_id: True, second.problem_id: True}

    def test_passed_stage_is_kept(self, session, bank, student, solved):
        stage = make_stage(session, 1)
        make_stage_item(session, stage, bank, "practice")
        passed_at = datetime(2026, 1, 11, tzinfo=VN_TZ)
        session.add(StudentStage(
            student_id=student.user_id, stage_id=stage.stage_id,
            unlocked_at=passed_at, passed_at=passed_at, passed_via="completed",
        ))
        session.commit()

        self._patch_bank(session, bank, signature=RENAMED_SIGNATURE)
        progress.sync_progress(session, student.user_id)

        assert session.exec(select(StudentStage)).one().passed_via == "completed"

    @pytest.mark.parametrize(
        "fields", [{"signature": dict(SOLVE_SIGNATURE)}, {"title": "Tên mới"}],
        ids=["same-signature", "title-only"],
    )
    def test_other_edits_keep_link_and_solve(self, session, linked, bank, student, solved, fields):
        self._patch_bank(session, bank, **fields)

        assert linked.source_problem_id == bank.problem_id
        assert progress.solved_problem_ids(session, student.user_id) == {bank.problem_id}

    def test_rejected_change_keeps_link_and_solve(self, session, linked, bank, student, solved):
        make_submission(session, bank, student, status="wrong_answer")
        session.commit()
        with pytest.raises(ConflictError):
            problem_service.update_bank_problem(
                session, bank.problem_id, _patch(signature=RENAMED_SIGNATURE))
        session.rollback()

        assert linked.source_problem_id == bank.problem_id
        assert progress.solved_problem_ids(session, student.user_id) == {bank.problem_id}


# ---------- Sao chép vào buổi học: khoá bài ngân hàng trước khi đọc ----------


class TestCopyLocksBankProblems:
    @pytest.fixture
    def steps(self, engine, session):
        """Thứ tự khoá, đọc và ghi lúc SQL thật sự chạy, tức là sau autoflush.

        SQLite bỏ mệnh đề khoá khỏi SQL, nên loại khoá đọc từ bản biên dịch cho PostgreSQL.
        """
        seen: list[str] = []

        def is_key_share_lock(statement, context) -> bool:
            if context.compiled is None or not statement.startswith("SELECT"):
                return False
            sql = str(context.compiled.statement.compile(dialect=postgresql.dialect()))
            return sql.rstrip().endswith("FOR KEY SHARE")

        def on_sql(conn, cursor, statement, parameters, context, executemany):
            if is_key_share_lock(statement, context):
                seen.append("lock")
            elif statement.startswith(READ_PROBLEM):
                seen.append("read problem")
            elif statement.startswith("SELECT testcase.testcase_id"):
                seen.append("read testcase")
            elif statement.startswith(("UPDATE problem", "INSERT INTO problem ")):
                seen.append("write problem")

        event.listen(engine, "before_cursor_execute", on_sql)
        yield seen
        event.remove(engine, "before_cursor_execute", on_sql)

    def test_lock_then_problem_then_testcases(self, session, bank, lesson, teacher, steps):
        problem_service.copy_problems_to_lesson(session, [bank.problem_id], lesson, teacher)
        assert steps[:3] == ["lock", "read problem", "read testcase"]
        assert steps.count("lock") == 1

    def test_lesson_date_change_is_written_after_the_lock(
        self, session, course, lesson, linked, bank, teacher, steps
    ):
        """Admin khoá bài ngân hàng rồi ghi bản sao; ghi bản sao trước khi khoá sẽ deadlock."""
        session.commit()
        steps.clear()

        lesson_service.update_lesson(
            session, course.course_id, lesson.lesson_id,
            LessonUpdateRequest(end_date="2026-03-01", problem_ids=[linked.problem_id, bank.problem_id]),
            teacher,
        )

        assert steps.index("lock") < steps.index("write problem")
        # populate_existing không được làm mất lịch mới của bài đã có trong buổi
        _, end = problem_service.lesson_problem_window(lesson)
        problems = session.exec(select(Problem).where(Problem.lesson_id == lesson.lesson_id)).all()
        assert [as_utc(problem.end_datetime) for problem in problems] == [end, end]

    def test_copying_a_copy_locks_its_bank_problem(self, engine, session, bank, linked, course, teacher):
        """Đổi chữ ký ở ngân hàng cắt liên kết của bản sao, nên phải khoá bài nguồn chứ không chỉ bản sao."""
        target = make_lesson(session, course, lesson_name="L2", lesson_number=2)
        locked = problem_service._lock_bank_sources(session, [linked.problem_id])
        assert locked == [bank.problem_id]
        assert problem_service.copy_problems_to_lesson(
            session, [linked.problem_id], target, teacher
        )[0].source_problem_id == bank.problem_id

    def test_copies_follow_the_requested_order(self, session, lesson, teacher):
        ids = {title: _problem(session, title=title).problem_id for title in "ABC"}

        copies = problem_service.copy_problems_to_lesson(
            session, [ids["C"], ids["A"], ids["B"]], lesson, teacher)

        assert [copy.title for copy in copies] == ["C", "A", "B"]
        stored = session.exec(
            select(Problem.title).where(Problem.lesson_id == lesson.lesson_id)
            .order_by(Problem.problem_id)
        ).all()
        assert stored == ["C", "A", "B"]

    def test_stale_problem_is_reloaded(self, session, bank, lesson, teacher):
        """Bài đã nằm sẵn trong session được đọc lại sau khi có khoá."""
        assert bank.title == "Two Sum"
        session.connection().execute(
            update(Problem).where(Problem.problem_id == bank.problem_id).values(title="Mới"))

        copy = problem_service.copy_problems_to_lesson(session, [bank.problem_id], lesson, teacher)[0]

        assert copy.title == "Mới"
