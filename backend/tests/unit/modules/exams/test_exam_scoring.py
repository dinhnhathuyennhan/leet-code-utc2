"""Công thức điểm có bài kiểm tra (grade_service là nơi duy nhất tính điểm)."""

from types import SimpleNamespace

from app.modules.courses import grade_service


def test_weight_zero_keeps_old_formula():
    assert grade_service.overall_score([8.0, 6.0], exam_total=2.0, exam_weight_percent=0) == 7.0
    assert grade_service.overall_score([8.0, None, 6.0]) == 7.0


def test_weighted_combination():
    assert grade_service.overall_score([8.0], exam_total=6.0, exam_weight_percent=40) == 7.2


def test_missing_side_uses_the_other():
    assert grade_service.overall_score([], exam_total=6.0, exam_weight_percent=40) == 6.0
    assert grade_service.overall_score([8.0], exam_total=None, exam_weight_percent=40) == 8.0


def test_attempt_score_counts_missing_problem_as_zero():
    problems = [
        SimpleNamespace(problem_id=1, total_number_testcase=4),
        SimpleNamespace(problem_id=2, total_number_testcase=2),
    ]
    subs = {1: SimpleNamespace(passed_count=2, manual_score=None)}
    assert grade_service.exam_attempt_score(problems, subs) == 2.5
    subs[2] = SimpleNamespace(passed_count=0, manual_score=9.0)
    assert grade_service.exam_attempt_score(problems, subs) == 7.0


def test_grade_rows_include_exam_columns():
    student = SimpleNamespace(user_id="s1", student_code="6751071001", full_name="A", class_id=None)
    exams = [SimpleNamespace(exam_id=1), SimpleNamespace(exam_id=2)]
    rows = grade_service.build_grade_rows(
        [], {}, [(None, student)], {},
        exams=exams, exam_best={("s1", 1): 8.0}, exam_weight_percent=50,
    )
    assert rows[0]["exam_scores"] == {"1": 8.0, "2": None}
    assert rows[0]["exam_total"] == 4.0
    assert rows[0]["overall_score"] == 4.0
