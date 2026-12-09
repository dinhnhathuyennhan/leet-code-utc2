import json
import zipfile
from io import BytesIO

import pytest
from pydantic import ValidationError
from sqlmodel import select

from app.core.exceptions import ConflictError, ForbiddenError, InvalidFormatError, NotFoundError
from app.modules.problems.schemas import ProblemTestcaseUpdate
from app.modules.testcases.schemas import (
    TestcaseBatchRequest as BatchRequest,
    TestcasePreviewRequest as PreviewRequest,
    TestcaseUpdateRequest as UpdateRequest,
)
from app.modules.testcases import service as testcase_service
from app.modules.testcases.testcase_import import parse_testcases
from app.models.entities import Testcase as CaseModel

pytest_plugins = ("tests.support.fixtures.testcase_fixtures",)


class TestListTestcases:
    def test_student_testcase_list_always_returns_samples_even_when_hidden_filter_requested(
        self,
        session,
        testcase_student,
        testcase_course,
        testcase_lesson,
        testcase_problem,
        testcase_factory,
        testcase_enrollment_factory,
    ):
        testcase_enrollment_factory(testcase_course, testcase_student)
        testcase_factory(testcase_problem, is_sample=True)
        testcase_factory(
            testcase_problem, input_value="[3]", expected_output="9", is_sample=False
        )

        result = testcase_service.list_testcases(
            session,
            testcase_course.course_id,
            testcase_lesson.lesson_id,
            testcase_problem.problem_id,
            False,
            testcase_student,
        )

        assert len(result.testcases) == 1
        assert result.testcases[0].input == [[2, 7, 11, 15], 9]
        assert result.total_sample == 1 and result.total_hidden == 1

    def test_teacher_testcase_list_can_filter_hidden_testcases(
        self,
        session,
        testcase_teacher,
        testcase_course,
        testcase_lesson,
        testcase_problem,
        testcase_factory,
    ):
        testcase_factory(testcase_problem, is_sample=True)
        hidden = testcase_factory(testcase_problem, input_value="[4]", is_sample=False)

        result = testcase_service.list_testcases(
            session,
            testcase_course.course_id,
            testcase_lesson.lesson_id,
            testcase_problem.problem_id,
            False,
            testcase_teacher,
        )

        assert [testcase.id for testcase in result.testcases] == [hidden.testcase_id]
        assert result.total_sample == 1 and result.total_hidden == 1

    def test_teacher_testcase_list_returns_all_cases_when_sample_filter_is_omitted(
        self,
        session,
        testcase_admin,
        testcase_course,
        testcase_lesson,
        testcase_problem,
        testcase_factory,
    ):
        testcase_factory(testcase_problem, is_sample=True)
        testcase_factory(testcase_problem, input_value="[4]", is_sample=False)

        result = testcase_service.list_testcases(
            session,
            testcase_course.course_id,
            testcase_lesson.lesson_id,
            testcase_problem.problem_id,
            None,
            testcase_admin,
        )

        assert len(result.testcases) == 2

    def test_student_cannot_view_testcases_before_problem_opens(
        self,
        session,
        testcase_student,
        testcase_course,
        testcase_lesson,
        testcase_enrollment_factory,
        testcase_problem_factory,
    ):
        from datetime import datetime, timedelta
        from app.core.utils.datetime_utils import VN_TZ

        testcase_enrollment_factory(testcase_course, testcase_student)
        future = testcase_problem_factory(
            testcase_lesson,
            start_datetime=datetime.now(VN_TZ) + timedelta(days=1),
        )
        with pytest.raises(NotFoundError, match="Không tìm thấy bài tập"):
            testcase_service.list_testcases(
                session,
                testcase_course.course_id,
                testcase_lesson.lesson_id,
                future.problem_id,
                None,
                testcase_student,
            )


class TestUpdateTestcase:
    def test_testcase_lookup_rejects_id_from_another_problem(
        self,
        session,
        testcase_teacher,
        testcase_course,
        testcase_lesson,
        testcase_problem,
        testcase_problem_factory,
        testcase_factory,
    ):
        other_problem = testcase_problem_factory(testcase_lesson, title="Other problem")
        other_testcase = testcase_factory(other_problem)

        with pytest.raises(NotFoundError, match="Không tìm thấy testcase"):
            testcase_service.update_testcase(
                session,
                testcase_course.course_id,
                testcase_lesson.lesson_id,
                testcase_problem.problem_id,
                other_testcase.testcase_id,
                UpdateRequest(is_sample=True),
                testcase_teacher,
            )

    def test_update_testcase_encodes_changed_values_and_preserves_omitted_fields(
        self,
        session,
        testcase_teacher,
        testcase_course,
        testcase_lesson,
        testcase_problem,
        testcase_factory,
    ):
        testcase = testcase_factory(testcase_problem, is_sample=False)
        testcase_service.update_testcase(
            session,
            testcase_course.course_id,
            testcase_lesson.lesson_id,
            testcase_problem.problem_id,
            testcase.testcase_id,
            UpdateRequest(input=[[8, 1], 9], is_sample=True),
            testcase_teacher,
        )
        session.refresh(testcase)
        assert testcase.input == "[[8,1],9]"
        # expected_output không gửi thì giữ nguyên
        assert testcase.expected_output == "[0,1]"
        assert testcase.is_sample is True

    def test_update_testcase_rejects_value_not_matching_signature(
        self,
        session,
        testcase_teacher,
        testcase_course,
        testcase_lesson,
        testcase_problem,
        testcase_factory,
    ):
        testcase = testcase_factory(testcase_problem, is_sample=False)
        with pytest.raises(InvalidFormatError, match="Testcase, expected_output: cần int\\[\\], nhận null"):
            testcase_service.update_testcase(
                session,
                testcase_course.course_id,
                testcase_lesson.lesson_id,
                testcase_problem.problem_id,
                testcase.testcase_id,
                UpdateRequest(expected_output=None),
                testcase_teacher,
            )
        session.refresh(testcase)
        assert testcase.expected_output == "[0,1]"

    def test_update_testcase_rejects_explicit_null_sample_value(
        self,
        session,
        testcase_teacher,
        testcase_course,
        testcase_lesson,
        testcase_problem,
        testcase_factory,
    ):
        testcase = testcase_factory(testcase_problem, is_sample=False)
        with pytest.raises(ValidationError):
            testcase_service.update_testcase(
                session,
                testcase_course.course_id,
                testcase_lesson.lesson_id,
                testcase_problem.problem_id,
                testcase.testcase_id,
                UpdateRequest(is_sample=None),
                testcase_teacher,
            )
        session.refresh(testcase)
        assert testcase.is_sample is False

    def test_update_testcase_is_blocked_after_submission(
        self,
        session,
        testcase_teacher,
        testcase_student,
        testcase_course,
        testcase_lesson,
        testcase_problem,
        testcase_factory,
        testcase_submission_factory,
    ):
        testcase = testcase_factory(testcase_problem)
        testcase_submission_factory(testcase_problem, testcase_student)
        with pytest.raises(ConflictError, match="không thể thay đổi testcase"):
            testcase_service.update_testcase(
                session,
                testcase_course.course_id,
                testcase_lesson.lesson_id,
                testcase_problem.problem_id,
                testcase.testcase_id,
                UpdateRequest(is_sample=True),
                testcase_teacher,
            )


class TestUpdateTestcaseRequest:
    def test_partial_update_preserves_omitted_and_explicit_null_fields(self):
        assert UpdateRequest.model_validate({"input": None}).model_dump(
            exclude_unset=True
        ) == {"input": None}
        assert UpdateRequest.model_validate({}).model_dump(exclude_unset=True) == {}
        assert UpdateRequest.model_validate({"expected_output": None}).model_dump(
            exclude_unset=True
        ) == {"expected_output": None}


class TestAddTestcase:
    def test_add_testcase_saves_json_and_refreshes_problem_count(
        self,
        session,
        testcase_teacher,
        testcase_course,
        testcase_lesson,
        testcase_problem,
    ):
        response = testcase_service.add_testcase(
            session,
            testcase_course.course_id,
            testcase_lesson.lesson_id,
            testcase_problem.problem_id,
            ProblemTestcaseUpdate(input=[[4, 5], 9], expected_output=[0, 1], is_sample=True),
            testcase_teacher,
        )
        session.refresh(testcase_problem)
        saved = session.exec(
            select(CaseModel).where(CaseModel.problem_id == testcase_problem.problem_id)
        ).one()
        assert saved.input == "[[4,5],9]" and saved.expected_output == "[0,1]"
        assert testcase_problem.total_number_testcase == 1
        assert response.testcases[0].input == [[4, 5], 9]

    def test_add_testcase_requires_course_owner(
        self,
        session,
        testcase_other_teacher,
        testcase_course,
        testcase_lesson,
        testcase_problem,
    ):
        with pytest.raises(ForbiddenError, match="không có quyền"):
            testcase_service.add_testcase(
                session,
                testcase_course.course_id,
                testcase_lesson.lesson_id,
                testcase_problem.problem_id,
                ProblemTestcaseUpdate(input=[], expected_output=0),
                testcase_other_teacher,
            )


class TestDeleteTestcase:
    def test_delete_testcase_is_blocked_after_submission(
        self,
        session,
        testcase_teacher,
        testcase_student,
        testcase_course,
        testcase_lesson,
        testcase_problem,
        testcase_factory,
        testcase_submission_factory,
    ):
        testcase = testcase_factory(testcase_problem)
        testcase_submission_factory(testcase_problem, testcase_student)
        with pytest.raises(ConflictError, match="không thể thay đổi testcase"):
            testcase_service.delete_testcase(
                session,
                testcase_course.course_id,
                testcase_lesson.lesson_id,
                testcase_problem.problem_id,
                testcase.testcase_id,
                testcase_teacher,
            )

    def test_delete_testcase_requires_at_least_one_case_and_updates_count(
        self,
        session,
        testcase_teacher,
        testcase_course,
        testcase_lesson,
        testcase_problem,
        testcase_factory,
    ):
        only_case = testcase_factory(testcase_problem)
        with pytest.raises(ConflictError, match="ít nhất một testcase"):
            testcase_service.delete_testcase(
                session,
                testcase_course.course_id,
                testcase_lesson.lesson_id,
                testcase_problem.problem_id,
                only_case.testcase_id,
                testcase_teacher,
            )
        second = testcase_factory(testcase_problem, input_value="[2]")
        testcase_service.delete_testcase(
            session,
            testcase_course.course_id,
            testcase_lesson.lesson_id,
            testcase_problem.problem_id,
            only_case.testcase_id,
            testcase_teacher,
        )
        session.refresh(testcase_problem)
        assert testcase_problem.total_number_testcase == 1
        assert session.get(CaseModel, second.testcase_id) is not None


class TestBatchUpdateSample:
    def test_batch_update_sample_changes_all_requested_cases_and_rejects_unknown_case(
        self,
        session,
        testcase_teacher,
        testcase_course,
        testcase_lesson,
        testcase_problem,
        testcase_factory,
    ):
        first = testcase_factory(testcase_problem)
        second = testcase_factory(testcase_problem, input_value="[2]")
        result = testcase_service.batch_update_sample(
            session,
            testcase_course.course_id,
            testcase_lesson.lesson_id,
            testcase_problem.problem_id,
            BatchRequest(
                testcase_ids=[first.testcase_id, second.testcase_id], is_sample=True
            ),
            testcase_teacher,
        )
        assert len([case for case in result.testcases if case.is_sample]) == 2

        with pytest.raises(NotFoundError, match="Một hoặc nhiều testcase"):
            testcase_service.batch_update_sample(
                session,
                testcase_course.course_id,
                testcase_lesson.lesson_id,
                testcase_problem.problem_id,
                BatchRequest(testcase_ids=[99999], is_sample=False),
                testcase_teacher,
            )


class TestExportTestcases:
    @pytest.mark.parametrize("export_format", ["json", "zip"])
    def test_export_testcases_round_trips_through_upload_parser(
        self,
        session,
        testcase_teacher,
        testcase_course,
        testcase_lesson,
        testcase_problem,
        testcase_factory,
        export_format,
    ):
        testcase_factory(testcase_problem, is_sample=True)
        testcase_factory(testcase_problem, input_value='[[3,"x"],9]', expected_output="[1,0]")
        content = testcase_service.export_testcases(
            session,
            testcase_course.course_id,
            testcase_lesson.lesson_id,
            testcase_problem.problem_id,
            export_format,
            testcase_teacher,
        )

        if export_format == "json":
            payload = json.loads(content)
        else:
            with zipfile.ZipFile(BytesIO(content)) as archive:
                payload = json.loads(
                    archive.read(f"testcases_{testcase_problem.problem_id}.json")
                )
        assert payload["problem_title"] == testcase_problem.title
        assert payload["testcases"][0]["input"] == [[2, 7, 11, 15], 9]
        assert payload["testcases"][1]["expected_output"] == [1, 0]

        imported = parse_testcases(f"testcases.{export_format}", content)
        assert imported[0]["input"] == [[2, 7, 11, 15], 9]
        assert imported[1]["input_type"] == "json_args"
        assert imported[1]["expected_output_type"] == "json"

    def test_non_json_testcase_is_exported_raw_but_cannot_be_uploaded_again(
        self,
        session,
        testcase_teacher,
        testcase_course,
        testcase_lesson,
        testcase_problem,
        testcase_factory,
    ):
        # Dữ liệu hỏng (không phải JSON) vẫn xem/xuất được để sửa, nhưng không nạp lại được.
        testcase_factory(testcase_problem, input_value="2 7 9", expected_output="0 1")
        content = testcase_service.export_testcases(
            session, testcase_course.course_id, testcase_lesson.lesson_id,
            testcase_problem.problem_id, "json", testcase_teacher,
        )
        assert json.loads(content)["testcases"][0]["input"] == "2 7 9"
        with pytest.raises(InvalidFormatError, match="mảng các đối số"):
            parse_testcases("testcases.json", content)

    def test_export_testcases_rejects_unsupported_format(
        self,
        session,
        testcase_teacher,
        testcase_course,
        testcase_lesson,
        testcase_problem,
    ):
        with pytest.raises(
            testcase_service.InvalidExportFormatError, match=r"json.*zip"
        ):
            testcase_service.export_testcases(
                session,
                testcase_course.course_id,
                testcase_lesson.lesson_id,
                testcase_problem.problem_id,
                "csv",
                testcase_teacher,
            )


class TestPreviewTestcases:
    @staticmethod
    def _preview(session, teacher, course, lesson, problem, testcases):
        return testcase_service.preview_testcases(
            session, course.course_id, lesson.lesson_id, problem.problem_id,
            PreviewRequest(testcases=testcases), teacher,
        )

    def test_preview_testcases_reports_each_invalid_item_and_duplicate_output_warning(
        self, session, testcase_teacher, testcase_course, testcase_lesson, testcase_problem,
    ):
        response = self._preview(session, testcase_teacher, testcase_course, testcase_lesson, testcase_problem, [
            "not an object",
            {"input": []},
            {"input": 1, "expected_output": 1},
            {"input": [[1], 2], "expected_output": float("nan")},
            {"input": [[1], 2], "expected_output": [0], "is_sample": 1},
            {"input": [[1], 2], "expected_output": [0], "input_type": "stdin"},
            {"input": [[1], 2], "expected_output": [0], "expected_output_type": "stdout"},
            {"input": [[1, 2], 3], "expected_output": [0, 1], "is_sample": True},
            {"input": [[2, 1], 3], "expected_output": [0, 1], "is_sample": False},
            {"input": [[1], "2"], "expected_output": [0]},
        ])

        assert response.valid is False
        assert [error.index for error in response.errors] == [*range(1, 8), 10, 11]
        assert response.errors[7].message == (
            'Testcase #10, tham số target: cần int (số nguyên 32-bit; số lớn hơn hãy dùng long), nhận "2"'
        )
        assert response.count == 10
        assert response.sample_count == 1 and response.hidden_count == 1
        assert any(
            "cùng expected_output" in warning.message for warning in response.warnings
        )

    def test_preview_testcases_warns_when_valid_items_have_no_sample(
        self, session, testcase_teacher, testcase_course, testcase_lesson, testcase_problem,
    ):
        response = self._preview(session, testcase_teacher, testcase_course, testcase_lesson, testcase_problem, [
            {"input": [[index], index], "expected_output": [0], "is_sample": False}
            for index in range(10)
        ])
        assert not response.valid
        assert response.sample_count == 0 and response.hidden_count == 10
        assert any("ít nhất 3 testcase mẫu" in error.message for error in response.errors)
        assert any(
            "Không có testcase mẫu" in warning.message for warning in response.warnings
        )

    def test_preview_of_legacy_problem_needs_reimport(
        self, session, testcase_teacher, testcase_course, testcase_lesson, testcase_problem_factory,
    ):
        legacy = testcase_problem_factory(testcase_lesson, signature=None)
        with pytest.raises(ConflictError, match="import lại"):
            self._preview(session, testcase_teacher, testcase_course, testcase_lesson, legacy, [
                {"input": [[1], 1], "expected_output": [0]},
            ])


def _fill_valid_problem(testcase_factory, problem, *, samples: int = 3, hidden: int = 7):
    """Bộ testcase vừa đủ luật: ít nhất 10 testcase, 3 mẫu, 5 ẩn."""
    cases = [
        testcase_factory(problem, input_value=f"[{i}]", is_sample=i < samples)
        for i in range(samples + hidden)
    ]
    return cases[:samples], cases[samples:]


class TestTestcaseCoverageRules:
    """Luật số lượng testcase áp dụng khi giảng viên sửa từng testcase của bài trong buổi."""

    def test_add_rejects_the_51st_testcase(
        self, session, testcase_teacher, testcase_course, testcase_lesson, testcase_problem,
        testcase_factory,
    ):
        _fill_valid_problem(testcase_factory, testcase_problem, samples=3, hidden=47)

        with pytest.raises(ConflictError, match="tối đa 50"):
            testcase_service.add_testcase(
                session, testcase_course.course_id, testcase_lesson.lesson_id,
                testcase_problem.problem_id,
                ProblemTestcaseUpdate(input=[[1, 2], 3], expected_output=[0, 1]), testcase_teacher,
            )

    def test_add_rejects_stdin_style_testcase_for_function_problem(
        self, session, testcase_teacher, testcase_course, testcase_lesson, testcase_problem,
    ):
        with pytest.raises(InvalidFormatError):
            testcase_service.add_testcase(
                session, testcase_course.course_id, testcase_lesson.lesson_id,
                testcase_problem.problem_id,
                ProblemTestcaseUpdate(input="1 2", expected_output="3"), testcase_teacher,
            )

    def test_turning_a_sample_hidden_cannot_drop_below_three_samples(
        self, session, testcase_teacher, testcase_course, testcase_lesson, testcase_problem,
        testcase_factory,
    ):
        samples, _ = _fill_valid_problem(testcase_factory, testcase_problem)

        with pytest.raises(InvalidFormatError):
            testcase_service.update_testcase(
                session, testcase_course.course_id, testcase_lesson.lesson_id,
                testcase_problem.problem_id, samples[0].testcase_id,
                UpdateRequest(is_sample=False), testcase_teacher,
            )
        session.refresh(samples[0])
        assert samples[0].is_sample is True

    def test_delete_cannot_drop_below_ten_testcases(
        self, session, testcase_teacher, testcase_course, testcase_lesson, testcase_problem,
        testcase_factory,
    ):
        _, hidden = _fill_valid_problem(testcase_factory, testcase_problem)

        with pytest.raises(InvalidFormatError):
            testcase_service.delete_testcase(
                session, testcase_course.course_id, testcase_lesson.lesson_id,
                testcase_problem.problem_id, hidden[0].testcase_id, testcase_teacher,
            )
        assert session.get(CaseModel, hidden[0].testcase_id) is not None
