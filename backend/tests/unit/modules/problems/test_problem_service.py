from datetime import datetime

import pytest
from sqlmodel import select

from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    InvalidFormatError,
    NotFoundError,
)
from app.core.utils.datetime_utils import VN_TZ
from app.modules.problems.schemas import (
    AdminTestcaseMutation,
    ProblemTestcaseUpdate,
    ProblemUpdateRequest,
)
from app.modules.problems import service as problem_service
from app.modules.submissions.judge0 import service as judge_service
from app.modules.submissions.judge0.judge0_client import Judge0Result
from app.modules.submissions.judge0.schemas import CodeRequest
from app.models.entities import Problem, Submission, Testcase as CaseModel

pytest_plugins = ("tests.support.fixtures.problem_fixtures",)


ALL_LANGUAGES = ["python", "javascript", "c", "cpp", "java"]


def _valid_testcase_updates(start: int = 0) -> list[ProblemTestcaseUpdate]:
    """Testcase khớp chữ ký two_sum(nums: int[], target: int) -> int[] của ``make_problem``."""
    return [
        ProblemTestcaseUpdate(
            input=[[start + index, start + index + 1], (2 * (start + index)) + 1],
            expected_output=[0, 1],
            is_sample=index < 3,
        )
        for index in range(10)
    ]


COUNT_SIGNATURE = {
    "function_name": "countDigits",
    "params": [{"name": "n", "type": "long"}],
    "return_type": "int",
}


class TestCreateBankProblem:
    def test_create_bank_problem_stores_nullable_lesson_and_json_testcase(
        self, session, problem_create_request_factory
    ):
        result = problem_service.create_bank_problem(
            session, problem_create_request_factory()
        )

        saved = session.get(Problem, result.id)
        testcases = session.exec(
            select(CaseModel)
            .where(CaseModel.problem_id == result.id)
            .order_by(CaseModel.testcase_id)
        ).all()
        assert saved.lesson_id is None
        assert result.lesson_id is None and result.course_id is None
        assert saved.title == "Bank Problem"
        assert saved.total_number_testcase == 10
        assert len(testcases) == 10
        assert testcases[0].input == "[0,1]"
        assert testcases[0].expected_output == "1"
        assert result.testcases[0].input == [0, 1]
        assert saved.function_name == "solve"
        assert saved.signature["function_name"] == "solve"
        assert result.supported_languages == ALL_LANGUAGES
        assert "def solve(self, a: int, b: int) -> int:" in result.starter_code

    def test_create_bank_problem_saves_tags_in_sort_order(
        self, session, problem_create_request_factory
    ):
        result = problem_service.create_bank_problem(
            session, problem_create_request_factory(tags=["math", "array"])
        )

        assert [tag.slug for tag in result.tags] == ["array", "math"]
        assert result.tags[0].name_vi == "Mảng"

    def test_create_bank_problem_rejects_unknown_tag_without_writing(
        self, session, problem_create_request_factory
    ):
        with pytest.raises(InvalidFormatError, match="Tag không tồn tại: nope"):
            problem_service.create_bank_problem(
                session, problem_create_request_factory(tags=["array", "nope"])
            )
        session.rollback()
        assert session.exec(select(Problem)).all() == []


class TestListProblems:
    def test_list_problems_scopes_teacher_to_bank_and_owned_lessons_and_applies_filters(
        self,
        session,
        problem_teacher,
        problem_other_teacher,
        problem_course,
        problem_lesson,
        problem_other_lesson,
        problem_factory,
        problem_bank_problem,
    ):
        own = problem_factory(problem_lesson, title="Own Two Sum")
        problem_factory(problem_other_lesson, title="Other Course Two Sum")
        problem_factory(None, title="Bank Three Sum", level="medium")

        result = problem_service.list_problems(
            session,
            problem_teacher,
            q="two sum",
            level="easy",
            course_id=None,
            page=1,
            page_size=1,
        )
        assert result.total == 2
        assert result.items[0].id == own.problem_id
        assert result.page == 1 and result.page_size == 1

        bank = problem_service.list_problems(
            session,
            problem_teacher,
            q="Three",
            level=None,
            course_id=None,
            page=1,
            page_size=10,
        )
        assert [item.title for item in bank.items] == ["Bank Three Sum"]

    def test_list_problems_allows_admin_and_course_filter_including_empty_search(
        self,
        session,
        problem_admin,
        problem_course,
        problem_lesson,
        problem_other_lesson,
        problem_factory,
    ):
        in_course = problem_factory(problem_lesson)
        problem_factory(problem_other_lesson, title="Other")
        problem_factory(None, title="Bank")

        result = problem_service.list_problems(
            session,
            problem_admin,
            q="   ",
            level=None,
            course_id=problem_course.course_id,
            page=1,
            page_size=20,
        )
        assert result.total == 1
        assert result.items[0].id == in_course.problem_id


    def test_list_problems_searches_code_and_filters_bank_problems_with_testcases(
        self, session, problem_teacher, problem_lesson, problem_factory,
    ):
        ready = problem_factory(None, title="Ready", report="BT-001", total_number_testcase=10)
        problem_factory(None, title="Empty", report="BT-002", total_number_testcase=0)
        problem_factory(problem_lesson, title="Attached", report="BT-003", total_number_testcase=10)
        legacy = problem_factory(
            None, title="Legacy", report="BT-004", signature=None, total_number_testcase=10,
        )

        result = problem_service.list_problems(
            session, problem_teacher, q="bt-", level=None, course_id=None,
            page=1, page_size=20, bank_only=True, has_testcases=True,
        )
        assert result.total == 2
        assert [item.id for item in result.items] == [legacy.problem_id, ready.problem_id]
        assert result.items[1].supported_languages == ALL_LANGUAGES
        # Đề cũ chưa có chữ ký vẫn hiện trong danh sách nhưng không chấm được ngôn ngữ nào
        assert result.items[0].supported_languages == []

    def test_list_problems_filters_by_any_of_the_tags_and_returns_tags(
        self, session, problem_admin, problem_factory,
    ):
        from app.models import Tag
        from app.modules.tags import service as tag_service

        tags = {tag.slug: tag for tag in session.exec(select(Tag)).all()}
        arrays = problem_factory(None, title="Arrays")
        strings = problem_factory(None, title="Strings")
        problem_factory(None, title="No tag")
        tag_service.set_problem_tags(session, arrays.problem_id, [tags["array"], tags["math"]])
        tag_service.set_problem_tags(session, strings.problem_id, [tags["string"]])
        session.flush()

        result = problem_service.list_problems(
            session, problem_admin, q=None, level=None, course_id=None,
            page=1, page_size=20, tags=["array", "string"],
        )
        assert result.total == 2
        assert [item.id for item in result.items] == [strings.problem_id, arrays.problem_id]
        assert [tag.slug for tag in result.items[1].tags] == ["array", "math"]

        with pytest.raises(InvalidFormatError, match="Tag không tồn tại: nope"):
            problem_service.list_problems(
                session, problem_admin, q=None, level=None, course_id=None,
                page=1, page_size=20, tags=["nope"],
            )


class TestBankProblemDetail:
    def test_listed_attached_problem_opens_by_id_for_admin_and_owner(
        self, session, problem_factory, problem_lesson, problem_course,
        problem_admin, problem_teacher, problem_other_teacher,
    ):
        attached = problem_factory(problem_lesson)
        for viewer in (problem_admin, problem_teacher):
            detail = problem_service.get_bank_problem(session, attached.problem_id, viewer)
            assert detail.id == attached.problem_id
            assert detail.lesson_id == problem_lesson.lesson_id
            assert detail.course_id == problem_course.course_id
            assert detail.description == attached.description

        with pytest.raises(ForbiddenError):
            problem_service.get_bank_problem(session, attached.problem_id, problem_other_teacher)

    def test_source_problem_opens_by_id_and_missing_id_returns_404(
        self, session, problem_bank_problem, problem_admin,
    ):
        detail = problem_service.get_bank_problem(session, problem_bank_problem.problem_id, problem_admin)
        assert detail.lesson_id is None and detail.course_id is None

        with pytest.raises(NotFoundError):
            problem_service.get_bank_problem(session, 999999, problem_admin)


class TestAdminProblemTestcasesAndPreview:
    def test_source_case_crud_preserves_format_and_count(
        self, session, problem_bank_problem, problem_admin, problem_testcase_factory,
    ):
        problem = problem_bank_problem
        first = problem_testcase_factory(problem)
        added = problem_service.add_admin_testcase(
            session, problem.problem_id,
            AdminTestcaseMutation(input=[[1, 4], 5], expected_output=[0, 1]),
            problem_admin,
        )
        assert added.total_number_testcase == 2
        new_case = next(case for case in added.testcases if case.id != first.testcase_id)
        assert new_case.input == [[1, 4], 5] and new_case.input_type == "json_args"

        updated = problem_service.update_admin_testcase(
            session, problem.problem_id, new_case.id,
            AdminTestcaseMutation(input=[[3, 4], 7], expected_output=[0, 1], is_sample=True),
            problem_admin,
        )
        changed = next(case for case in updated.testcases if case.id == new_case.id)
        assert changed.is_sample and changed.input == [[3, 4], 7]

        problem_service.delete_admin_testcase(session, problem.problem_id, first.testcase_id)
        assert problem_service.get_bank_problem(session, problem.problem_id, problem_admin).total_number_testcase == 1
        with pytest.raises(ConflictError):
            problem_service.delete_admin_testcase(session, problem.problem_id, new_case.id)

    def test_bank_testcase_must_be_json_matching_signature(
        self, session, problem_bank_problem, problem_admin,
    ):
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            AdminTestcaseMutation(
                input="1\n", expected_output="2\n", input_type="stdin", expected_output_type="stdout",
            )
        with pytest.raises(InvalidFormatError, match="Testcase, tham số nums: cần int\\[\\], nhận 1"):
            problem_service.add_admin_testcase(
                session, problem_bank_problem.problem_id,
                AdminTestcaseMutation(input=[1, 2], expected_output=[0]), problem_admin,
            )
        detail = problem_service.add_admin_testcase(
            session, problem_bank_problem.problem_id,
            AdminTestcaseMutation(input=[[1, 2], 3], expected_output=[0, 1]), problem_admin,
        )
        assert detail.testcases[0].input == [[1, 2], 3]
        assert detail.testcases[0].input_type == "json_args"

    def test_legacy_bank_problem_testcases_need_reimport(
        self, session, problem_factory, problem_admin,
    ):
        legacy = problem_factory(None, signature=None)
        with pytest.raises(ConflictError, match="import lại"):
            problem_service.add_admin_testcase(
                session, legacy.problem_id,
                AdminTestcaseMutation(input=[[1, 2], 3], expected_output=[0, 1]), problem_admin,
            )

    def test_case_changes_reject_existing_submission(
        self, session, problem_bank_problem, problem_admin, problem_student,
        problem_testcase_factory, problem_submission_factory,
    ):
        """Bài ngân hàng: còn bài đang chấm là 409, đã chấm xong thì sửa được."""
        problem_testcase_factory(problem_bank_problem)
        submission = problem_submission_factory(
            problem_bank_problem, problem_student, status="pending"
        )
        mutation = AdminTestcaseMutation(input=[[1, 2], 3], expected_output=[0, 1])
        with pytest.raises(ConflictError):
            problem_service.add_admin_testcase(
                session, problem_bank_problem.problem_id, mutation, problem_admin,
            )

        submission.status = "wrong_answer"
        session.flush()
        updated = problem_service.add_admin_testcase(
            session, problem_bank_problem.problem_id, mutation, problem_admin,
        )
        assert updated.total_number_testcase == 2

    # Bản sao đã gắn vào buổi học do giảng viên chủ lớp quản lý: Admin không sửa testcase
    # qua endpoint ngân hàng đề.
    def test_attached_problem_cases_are_not_editable_from_bank(
        self, session, problem_record, problem_admin, problem_testcase_factory,
    ):
        case = problem_testcase_factory(problem_record)
        mutation = AdminTestcaseMutation(input=[1], expected_output=2)
        with pytest.raises(NotFoundError, match="Không tìm thấy bài tập nguồn"):
            problem_service.add_admin_testcase(session, problem_record.problem_id, mutation, problem_admin)
        with pytest.raises(NotFoundError, match="Không tìm thấy bài tập nguồn"):
            problem_service.update_admin_testcase(
                session, problem_record.problem_id, case.testcase_id, mutation, problem_admin
            )
        with pytest.raises(NotFoundError, match="Không tìm thấy bài tập nguồn"):
            problem_service.delete_admin_testcase(session, problem_record.problem_id, case.testcase_id)

    def test_preview_runs_all_cases_without_creating_submission(
        self, session, problem_record, problem_admin, problem_testcase_factory, monkeypatch,
    ):
        problem_testcase_factory(problem_record, is_sample=True)
        problem_testcase_factory(problem_record, input_value="[3,4]", expected_output="7", is_sample=False)
        seen = {}

        def fake_judge(problem, data, testcases, timeout, **kwargs):
            seen["ids"] = [case.testcase_id for case in testcases]
            return [
                (Judge0Result(str(index), 3, str(index), None, None, None, 0.1, None), "accepted", index)
                for index, _case in enumerate(testcases, start=1)
            ]

        monkeypatch.setattr(judge_service, "_run_judge", fake_judge)
        monkeypatch.setattr(judge_service.config, "JUDGE_BATCH_TESTCASES", False)
        response = judge_service.run_admin_preview(
            session, problem_record.problem_id, CodeRequest(language="python", code="def two_sum(): pass"), problem_admin,
        )
        assert response.status == "accepted"
        assert [case.index for case in response.cases] == [1, 2]
        assert len(seen["ids"]) == 2
        assert response.cases[1].input == [3, 4]
        assert session.exec(select(Submission).where(Submission.problem_id == problem_record.problem_id)).all() == []


class TestCopyProblemsToLesson:
    def test_copy_problems_clones_bank_content_and_skips_problem_already_in_target_lesson(
        self,
        session,
        problem_teacher,
        problem_lesson,
        problem_record,
        problem_bank_problem,
        problem_testcase_factory,
    ):
        from app.models import Tag
        from app.modules.tags import service as tag_service

        array_tag = session.exec(select(Tag).where(Tag.slug == "array")).one()
        tag_service.set_problem_tags(session, problem_bank_problem.problem_id, [array_tag])
        problem_testcase_factory(problem_record)
        problem_testcase_factory(problem_bank_problem, is_sample=True)

        copied = problem_service.copy_problems_to_lesson(
            session,
            [problem_record.problem_id, problem_bank_problem.problem_id],
            problem_lesson,
            problem_teacher,
        )

        assert copied[0].problem_id == problem_record.problem_id
        assert copied[1].problem_id != problem_bank_problem.problem_id
        assert copied[1].lesson_id == problem_lesson.lesson_id
        assert copied[1].report == problem_bank_problem.report
        assert copied[1].signature == problem_bank_problem.signature
        assert copied[1].function_name == "two_sum"
        assert copied[1].total_number_testcase == 1
        clone_case = session.exec(
            select(CaseModel).where(CaseModel.problem_id == copied[1].problem_id)
        ).one()
        assert clone_case.is_sample
        assert [tag.slug for tag in tag_service.tags_by_problem(session, [copied[1].problem_id])[
            copied[1].problem_id
        ]] == ["array"]

    def test_copy_problems_rejects_unknown_id_missing_testcases_and_foreign_lesson(
        self,
        session,
        problem_teacher,
        problem_other_teacher,
        problem_lesson,
        problem_other_lesson,
        problem_factory,
        problem_testcase_factory,
    ):
        with pytest.raises(NotFoundError, match="không tồn tại"):
            problem_service.copy_problems_to_lesson(
                session, [999999], problem_lesson, problem_teacher
            )

        empty_bank_problem = problem_factory(None)
        with pytest.raises(InvalidFormatError, match="ít nhất một testcase"):
            problem_service.copy_problems_to_lesson(
                session,
                [empty_bank_problem.problem_id],
                problem_lesson,
                problem_teacher,
            )

        foreign_problem = problem_factory(problem_other_lesson)
        problem_testcase_factory(foreign_problem)
        with pytest.raises(ForbiddenError, match="không có quyền sao chép"):
            problem_service.copy_problems_to_lesson(
                session, [foreign_problem.problem_id], problem_lesson, problem_teacher
            )

    # Admin không vận hành lớp học: không sao chép bài của lớp khác vào buổi học
    def test_admin_cannot_copy_foreign_lesson_problem(
        self,
        session,
        problem_admin,
        problem_lesson,
        problem_other_lesson,
        problem_factory,
        problem_testcase_factory,
    ):
        source = problem_factory(problem_other_lesson)
        problem_testcase_factory(source)
        with pytest.raises(ForbiddenError, match="Bạn không có quyền sao chép bài tập này"):
            problem_service.copy_problems_to_lesson(
                session, [source.problem_id], problem_lesson, problem_admin
            )

    def test_admin_copy_of_missing_problem_returns_not_found(
        self, session, problem_admin, problem_lesson
    ):
        with pytest.raises(NotFoundError, match="Một hoặc nhiều bài tập không tồn tại"):
            problem_service.copy_problems_to_lesson(
                session, [99999], problem_lesson, problem_admin
            )


class TestGetProblemDetail:
    def test_student_problem_detail_hides_future_problem_and_hidden_testcases(
        self,
        session,
        problem_student,
        problem_course,
        problem_lesson,
        problem_enrollment_factory,
        problem_factory,
        problem_testcase_factory,
    ):
        from datetime import timedelta

        problem_enrollment_factory(problem_course, problem_student)
        problem = problem_factory(problem_lesson)
        problem_testcase_factory(problem, is_sample=True)
        problem_testcase_factory(problem, input_value="[2]", is_sample=False)
        detail = problem_service.get_problem_detail(
            session,
            problem_course.course_id,
            problem_lesson.lesson_id,
            problem.problem_id,
            problem_student,
        )
        assert len(detail.testcases) == 1
        assert detail.testcases[0].is_sample

        future = problem_factory(
            problem_lesson,
            title="Not open yet",
            start_datetime=datetime.now(VN_TZ) + timedelta(days=30),
        )
        with pytest.raises(NotFoundError, match="Không tìm thấy bài tập"):
            problem_service.get_problem_detail(
                session,
                problem_course.course_id,
                problem_lesson.lesson_id,
                future.problem_id,
                problem_student,
            )

    def test_problem_detail_rejects_a_problem_attached_to_a_different_lesson(
        self,
        session,
        problem_admin,
        problem_course,
        problem_lesson,
        problem_other_lesson,
        problem_factory,
    ):
        foreign = problem_factory(problem_other_lesson)
        with pytest.raises(NotFoundError, match="Không tìm thấy bài tập"):
            problem_service.get_problem_detail(
                session,
                problem_course.course_id,
                problem_lesson.lesson_id,
                foreign.problem_id,
                problem_admin,
            )


class TestUpdateProblem:
    def test_update_problem_supports_nullable_metadata(
        self, session, problem_teacher, problem_course, problem_lesson, problem_record
    ):
        result = problem_service.update_problem(
            session,
            problem_course.course_id,
            problem_lesson.lesson_id,
            problem_record.problem_id,
            ProblemUpdateRequest(hint=None, complexity=None, report=None),
            problem_teacher,
        )
        session.refresh(problem_record)
        assert (
            problem_record.hint is None
            and problem_record.complexity is None
            and problem_record.report is None
        )
        assert result.starter_code.startswith(
            "class Solution:\n    def two_sum(self, nums: List[int], target: int) -> List[int]:"
        )

    @pytest.mark.parametrize("legacy_field", ["function_name", "starter_code", "starter_codes"])
    def test_update_request_rejects_legacy_starter_fields(self, legacy_field):
        with pytest.raises(InvalidFormatError, match=f"Field {legacy_field} không còn được hỗ trợ"):
            ProblemUpdateRequest(**{legacy_field: "x"})

    def test_update_problem_replaces_signature_and_testcases_together(
        self,
        session,
        problem_teacher,
        problem_course,
        problem_lesson,
        problem_record,
        problem_testcase_factory,
    ):
        problem_testcase_factory(problem_record)
        replacement_testcases = [
            ProblemTestcaseUpdate(input=[10 ** index], expected_output=index + 1, is_sample=index < 3)
            for index in range(10)
        ]
        result = problem_service.update_problem(
            session,
            problem_course.course_id,
            problem_lesson.lesson_id,
            problem_record.problem_id,
            ProblemUpdateRequest(signature=COUNT_SIGNATURE, testcases=replacement_testcases),
            problem_teacher,
        )
        session.refresh(problem_record)
        cases = session.exec(
            select(CaseModel)
            .where(CaseModel.problem_id == problem_record.problem_id)
            .order_by(CaseModel.testcase_id)
        ).all()
        assert problem_record.signature == COUNT_SIGNATURE
        assert problem_record.function_name == "countDigits"
        assert problem_record.total_number_testcase == 10
        assert len(cases) == 10 and cases[0].input == "[1]"
        assert result.testcases[0].expected_output == 1
        assert "public int countDigits(long n)" in result.starter_codes["java"]

    def test_signature_change_without_testcases_checks_stored_testcases(
        self,
        session,
        problem_teacher,
        problem_course,
        problem_lesson,
        problem_record,
        problem_testcase_factory,
    ):
        problem_testcase_factory(problem_record)  # [[2,7,11,15],9] -> [0,1]
        with pytest.raises(InvalidFormatError, match="Testcase #1: input cần 1 đối số"):
            problem_service.update_problem(
                session,
                problem_course.course_id,
                problem_lesson.lesson_id,
                problem_record.problem_id,
                ProblemUpdateRequest(signature=COUNT_SIGNATURE),
                problem_teacher,
            )
        session.refresh(problem_record)
        assert problem_record.function_name == "two_sum"

        # Đổi tên tham số (kiểu giữ nguyên): testcase đang lưu vẫn hợp lệ
        renamed = {
            "function_name": "pairSum",
            "params": [{"name": "values", "type": "int[]"}, {"name": "goal", "type": "int"}],
            "return_type": "int[]",
        }
        result = problem_service.update_problem(
            session,
            problem_course.course_id,
            problem_lesson.lesson_id,
            problem_record.problem_id,
            ProblemUpdateRequest(signature=renamed),
            problem_teacher,
        )
        assert result.function_name == "pairSum"
        assert len(result.testcases) == 1

    def test_update_problem_tags_replace_clear_or_keep(
        self, session, problem_teacher, problem_course, problem_lesson, problem_record
    ):
        def update(**fields):
            return problem_service.update_problem(
                session, problem_course.course_id, problem_lesson.lesson_id,
                problem_record.problem_id, ProblemUpdateRequest(**fields), problem_teacher,
            )

        assert [tag.slug for tag in update(tags=["greedy", "array"]).tags] == ["array", "greedy"]
        assert [tag.slug for tag in update(description="Mô tả mới").tags] == ["array", "greedy"]
        assert update(tags=[]).tags == []
        with pytest.raises(InvalidFormatError, match="Tag không tồn tại: nope"):
            update(tags=["nope"])
        with pytest.raises(InvalidFormatError, match="tối đa 5 tag"):
            ProblemUpdateRequest(tags=["array", "string", "math", "greedy", "stack", "queue"])
        with pytest.raises(InvalidFormatError, match="bị trùng"):
            ProblemUpdateRequest(tags=["array", "array"])

    def test_legacy_problem_testcase_update_needs_reimport(
        self, session, problem_teacher, problem_course, problem_lesson, problem_factory
    ):
        legacy = problem_factory(problem_lesson, signature=None)
        with pytest.raises(ConflictError, match="import lại"):
            problem_service.update_problem(
                session, problem_course.course_id, problem_lesson.lesson_id, legacy.problem_id,
                ProblemUpdateRequest(testcases=_valid_testcase_updates()), problem_teacher,
            )
        # Nội dung đề (không ảnh hưởng chấm) vẫn sửa được
        result = problem_service.update_problem(
            session, problem_course.course_id, problem_lesson.lesson_id, legacy.problem_id,
            ProblemUpdateRequest(title="Tên mới"), problem_teacher,
        )
        assert result.title == "Tên mới"
        assert result.signature is None and result.supported_languages == []
        assert result.starter_codes == {} and result.starter_code == ""

    def test_legacy_problem_is_converted_by_signature_with_testcases(
        self, session, problem_teacher, problem_course, problem_lesson, problem_factory,
        problem_testcase_factory,
    ):
        legacy = problem_factory(problem_lesson, signature=None, function_name=None)
        # Testcase stdin/stdout của đề cũ: text thô, không phải JSON
        stdin_case = problem_testcase_factory(legacy)
        stdin_case.input, stdin_case.expected_output = "1 2", "3"
        session.add(stdin_case)
        session.commit()
        ids = (session, problem_course.course_id, problem_lesson.lesson_id, legacy.problem_id)
        signature = {
            "function_name": "two_sum",
            "params": [{"name": "nums", "type": "int[]"}, {"name": "target", "type": "int"}],
            "return_type": "int[]",
        }

        # Testcase stdin/stdout cũ không khớp chữ ký nào: phải gửi bộ testcase JSON mới
        with pytest.raises(ConflictError, match="cần gửi kèm testcases JSON"):
            problem_service.update_problem(
                *ids, ProblemUpdateRequest(signature=signature), problem_teacher,
            )

        result = problem_service.update_problem(
            *ids, ProblemUpdateRequest(signature=signature, testcases=_valid_testcase_updates()),
            problem_teacher,
        )
        assert result.signature == signature and result.function_name == "two_sum"
        assert result.supported_languages == ["python", "javascript", "c", "cpp", "java"]
        assert {t.input_type for t in result.testcases} == {"json_args"}
        assert len(result.testcases) == 10

    def test_update_problem_rejects_grading_metadata_changes_after_submission_without_mutating_problem(
        self,
        session,
        problem_teacher,
        problem_student,
        problem_course,
        problem_lesson,
        problem_record,
        problem_submission_factory,
    ):
        problem_submission_factory(problem_record, problem_student)
        original_signature = dict(problem_record.signature)

        for fields in ({"time_limit_seconds": 3}, {"signature": COUNT_SIGNATURE}):
            with pytest.raises(ConflictError, match="ảnh hưởng đến chấm"):
                problem_service.update_problem(
                    session,
                    problem_course.course_id,
                    problem_lesson.lesson_id,
                    problem_record.problem_id,
                    ProblemUpdateRequest(**fields),
                    problem_teacher,
                )
        session.refresh(problem_record)
        assert problem_record.time_limit_seconds == 2
        assert problem_record.function_name == "two_sum"
        assert problem_record.signature == original_signature

        # Tag không ảnh hưởng chấm: sửa được dù đã có bài nộp
        result = problem_service.update_problem(
            session, problem_course.course_id, problem_lesson.lesson_id,
            problem_record.problem_id, ProblemUpdateRequest(tags=["array"]), problem_teacher,
        )
        assert [tag.slug for tag in result.tags] == ["array"]

    def test_update_bank_problem_rejects_invalid_schedule_before_saving_new_values(
        self, session, problem_bank_problem
    ):
        with pytest.raises(InvalidFormatError, match="start_datetime"):
            problem_service.update_bank_problem(
                session,
                problem_bank_problem.problem_id,
                ProblemUpdateRequest(start_datetime=datetime(2027, 1, 1, tzinfo=VN_TZ)),
            )
        session.refresh(problem_bank_problem)
        assert problem_bank_problem.start_datetime == datetime(2026, 1, 1, tzinfo=VN_TZ)


class TestProblemScheduleUpdates:
    """Lịch Problem trong Lesson do Lesson quản lý."""

    def test_update_problem_ignores_legacy_schedule_fields(
        self, session, problem_teacher, problem_course, problem_lesson, problem_record
    ):
        new_start = datetime(2026, 3, 1, 9, 0, tzinfo=VN_TZ)
        new_end = datetime(2026, 3, 2, 11, 30, tzinfo=VN_TZ)
        old_schedule = (problem_record.start_datetime, problem_record.end_datetime)
        lesson_dates = (problem_lesson.start_date, problem_lesson.end_date)

        problem_service.update_problem(
            session,
            problem_course.course_id,
            problem_lesson.lesson_id,
            problem_record.problem_id,
            ProblemUpdateRequest(
                title="Renamed",
                start_datetime=new_start,
                end_datetime=new_end,
            ),
            problem_teacher,
        )

        session.refresh(problem_record)
        session.refresh(problem_lesson)
        assert problem_record.title == "Renamed"
        assert (problem_record.start_datetime, problem_record.end_datetime) == old_schedule
        assert (problem_lesson.start_date, problem_lesson.end_date) == lesson_dates

    def test_update_problem_ignores_invalid_legacy_schedule_fields(
        self, session, problem_teacher, problem_course, problem_lesson, problem_record
    ):
        """Các trường lịch gửi từ client cũ không còn quyết định lịch của Problem."""
        start, end = problem_record.start_datetime, problem_record.end_datetime

        problem_service.update_problem(
            session,
            problem_course.course_id,
            problem_lesson.lesson_id,
            problem_record.problem_id,
            ProblemUpdateRequest(
                start_datetime=datetime(2026, 3, 2, tzinfo=VN_TZ),
                end_datetime=datetime(2026, 3, 1, tzinfo=VN_TZ),
            ),
            problem_teacher,
        )

        session.refresh(problem_record)
        assert (problem_record.start_datetime, problem_record.end_datetime) == (
            start,
            end,
        )

    def test_bank_problem_schedule_is_still_editable(self, session, problem_bank_problem):
        """Bài ngân hàng không thuộc buổi nào, nên vẫn được sửa lịch như cũ."""
        new_end = datetime(2026, 6, 1, tzinfo=VN_TZ)

        problem_service.update_bank_problem(
            session,
            problem_bank_problem.problem_id,
            ProblemUpdateRequest(end_datetime=new_end),
        )

        session.refresh(problem_bank_problem)
        assert problem_bank_problem.end_datetime == new_end


class TestReplaceTestcases:
    def test_replace_testcases_updates_case_count(
        self,
        session,
        problem_teacher,
        problem_course,
        problem_lesson,
        problem_record,
        problem_testcase_factory,
    ):
        problem_testcase_factory(problem_record)
        problem_service.replace_testcases(
            session,
            problem_course.course_id,
            problem_lesson.lesson_id,
            problem_record.problem_id,
            [
                {
                    "input": [[index, index + 3], (2 * index) + 3],
                    "expected_output": [0, 1],
                    "is_sample": index < 3,
                    "input_type": "json_args",
                    "expected_output_type": "json",
                }
                for index in range(10)
            ],
            problem_teacher,
        )
        session.refresh(problem_record)
        assert problem_record.total_number_testcase == 10

    def test_replace_testcases_is_locked_after_submission(
        self,
        session,
        problem_teacher,
        problem_student,
        problem_course,
        problem_lesson,
        problem_record,
        problem_submission_factory,
    ):
        problem_submission_factory(problem_record, problem_student)
        with pytest.raises(ConflictError, match="không thể thay đổi testcase"):
            problem_service.replace_testcases(
                session,
                problem_course.course_id,
                problem_lesson.lesson_id,
                problem_record.problem_id,
                [
                    {
                        "input": [[index, 1], index + 1],
                        "expected_output": [0, 1],
                        "is_sample": index < 3,
                        "input_type": "json_args",
                        "expected_output_type": "json",
                    }
                    for index in range(10)
                ],
                problem_teacher,
            )


class TestDeleteProblem:
    def test_delete_problem_removes_problem_and_its_testcases(
        self,
        session,
        problem_teacher,
        problem_course,
        problem_lesson,
        problem_record,
        problem_testcase_factory,
    ):
        problem_testcase_factory(problem_record)
        problem_service.delete_problem(
            session,
            problem_course.course_id,
            problem_lesson.lesson_id,
            problem_record.problem_id,
            problem_teacher,
        )
        assert session.get(Problem, problem_record.problem_id) is None
        assert (
            session.exec(
                select(CaseModel).where(
                    CaseModel.problem_id == problem_record.problem_id
                )
            ).all()
            == []
        )
        assert problem_lesson.total_number_assignment == 0

    def test_delete_problem_rejects_problem_with_submission(
        self,
        session,
        problem_teacher,
        problem_student,
        problem_course,
        problem_lesson,
        problem_record,
        problem_submission_factory,
    ):
        problem_submission_factory(problem_record, problem_student)
        with pytest.raises(ConflictError, match="không thể xoá"):
            problem_service.delete_problem(
                session,
                problem_course.course_id,
                problem_lesson.lesson_id,
                problem_record.problem_id,
                problem_teacher,
            )


class TestUpdateProblemWithSubmissions:
    """Bài đã có bài nộp vẫn phải sửa được phần nội dung; chỉ chặn khi đổi thứ ảnh hưởng chấm."""

    @pytest.fixture
    def graded_problem(
        self,
        problem_record,
        problem_student,
        problem_submission_factory,
        problem_testcase_factory,
    ):
        for index in range(10):
            problem_testcase_factory(
                problem_record,
                input_value=f"[[{index},{index + 1}],{(2 * index) + 1}]",
                expected_output="[0,1]",
                is_sample=index < 3,
            )
        problem_submission_factory(problem_record, problem_student)
        return problem_record

    def test_resending_unchanged_grading_fields_is_not_a_conflict(
        self, session, problem_teacher, problem_course, problem_lesson, graded_problem
    ):
        # Form gửi lại nguyên trạng mọi trường trong mỗi lần lưu, kể cả khi chỉ sửa mô tả.
        result = problem_service.update_problem(
            session,
            problem_course.course_id,
            problem_lesson.lesson_id,
            graded_problem.problem_id,
            ProblemUpdateRequest(
                description="Mô tả đã sửa",
                signature=dict(graded_problem.signature),
                time_limit_seconds=graded_problem.time_limit_seconds,
                testcases=_valid_testcase_updates(),
            ),
            problem_teacher,
        )

        assert result.description == "Mô tả đã sửa"

    def test_changing_testcase_content_still_conflicts(
        self, session, problem_teacher, problem_course, problem_lesson, graded_problem
    ):
        with pytest.raises(ConflictError, match="ảnh hưởng đến chấm"):
            problem_service.update_problem(
                session,
                problem_course.course_id,
                problem_lesson.lesson_id,
                graded_problem.problem_id,
                ProblemUpdateRequest(testcases=_valid_testcase_updates(start=100)),
                problem_teacher,
            )

    def test_changing_time_limit_still_conflicts(
        self, session, problem_teacher, problem_course, problem_lesson, graded_problem
    ):
        with pytest.raises(ConflictError, match="ảnh hưởng đến chấm"):
            problem_service.update_problem(
                session,
                problem_course.course_id,
                problem_lesson.lesson_id,
                graded_problem.problem_id,
                ProblemUpdateRequest(time_limit_seconds=graded_problem.time_limit_seconds + 1),
                problem_teacher,
            )

        session.refresh(graded_problem)
        assert graded_problem.time_limit_seconds == 2

    def test_adding_a_testcase_still_conflicts(
        self, session, problem_teacher, problem_course, problem_lesson, graded_problem
    ):
        with pytest.raises(ConflictError, match="ảnh hưởng đến chấm"):
            problem_service.update_problem(
                session,
                problem_course.course_id,
                problem_lesson.lesson_id,
                graded_problem.problem_id,
                ProblemUpdateRequest(
                    testcases=[
                        *_valid_testcase_updates(),
                        ProblemTestcaseUpdate(input=[[50, 51], 101], expected_output=[0, 1]),
                    ]
                ),
                problem_teacher,
            )


class TestProblemDetailSubmittedCount:
    def test_teacher_sees_submission_count(
        self,
        session,
        problem_teacher,
        problem_student,
        problem_course,
        problem_lesson,
        problem_record,
        problem_submission_factory,
    ):
        problem_submission_factory(problem_record, problem_student)

        result = problem_service.get_problem_detail(
            session,
            problem_course.course_id,
            problem_lesson.lesson_id,
            problem_record.problem_id,
            problem_teacher,
        )

        assert result.submitted_count == 1

    def test_student_never_sees_submission_count(
        self,
        session,
        problem_student,
        problem_course,
        problem_lesson,
        problem_record,
        problem_enrollment_factory,
        problem_submission_factory,
    ):
        problem_enrollment_factory(problem_course, problem_student)
        problem_submission_factory(problem_record, problem_student)

        result = problem_service.get_problem_detail(
            session,
            problem_course.course_id,
            problem_lesson.lesson_id,
            problem_record.problem_id,
            problem_student,
        )

        assert result.submitted_count is None
