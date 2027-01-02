from uuid import UUID

from sqlalchemy import Row, and_, case
from sqlmodel import Session, func, select

from app.models import Enrollment, Exam, ExamAttempt, Lesson, Problem, Submission

MAX_SCORE_PER_PROBLEM = 10


def problem_score(problem: Problem, passed: int | None) -> float | None:
    if passed is None or not problem.total_number_testcase:
        return None
    return round(MAX_SCORE_PER_PROBLEM * passed / problem.total_number_testcase, 1)


def graded_score(problem: Problem, submission: Row | None) -> float | None:
    """Điểm của bài nộp được chấm điểm: điểm tay (nếu có) ưu tiên hơn điểm tính từ testcase."""
    if submission is None:
        return None
    if submission.manual_score is not None:
        return submission.manual_score
    return problem_score(problem, submission.passed_count)


def best_grade_scores(
    session: Session, problem_ids: list[int], student_ids: list[UUID] | None = None
) -> dict[tuple[UUID, int], Row]:
    """1 truy vấn: bài nộp được chấm điểm của mỗi (sinh viên, bài), chọn bằng window function.

    Ưu tiên: có điểm tay > passed_count cao hơn > nộp muộn hơn > submission_id lớn hơn.
    Chỉ lấy các cột cần cho bảng điểm (không kéo submitted_code, testcase_results...).
    Cột ``attempts`` là tổng số lượt nộp của (sinh viên, bài) đó.
    """
    if not problem_ids:
        return {}
    if student_ids is not None and not student_ids:
        return {}
    has_manual_score = case((Submission.manual_score.is_(None), 0), else_=1)
    partition = (Submission.student_id, Submission.problem_id)
    ranked = select(
        Submission.submission_id,
        Submission.student_id,
        Submission.problem_id,
        Submission.passed_count,
        Submission.manual_score,
        Submission.feedback,
        Submission.status,
        Submission.submitted_datetime,
        func.count().over(partition_by=partition).label("attempts"),
        func.row_number()
        .over(
            partition_by=partition,
            order_by=(
                has_manual_score.desc(),
                Submission.passed_count.desc(),
                Submission.submitted_datetime.desc(),
                Submission.submission_id.desc(),
            ),
        )
        .label("rn"),
    ).where(Submission.problem_id.in_(problem_ids))
    if student_ids is not None:
        ranked = ranked.where(Submission.student_id.in_(student_ids))
    subquery = ranked.subquery()
    statement = select(
        subquery.c.submission_id,
        subquery.c.student_id,
        subquery.c.problem_id,
        subquery.c.passed_count,
        subquery.c.manual_score,
        subquery.c.feedback,
        subquery.c.status,
        subquery.c.submitted_datetime,
        subquery.c.attempts,
    ).where(subquery.c.rn == 1)
    return {(row.student_id, row.problem_id): row for row in session.exec(statement).all()}


def participants_by_lesson(session: Session, lesson_ids: list[int]) -> dict[int, int]:
    """Số sinh viên đang ghi danh trong khoá đã nộp ít nhất một bài của mỗi buổi học."""
    if not lesson_ids:
        return {}
    rows = session.exec(
        select(Problem.lesson_id, func.count(func.distinct(Submission.student_id)))
        .select_from(Problem)
        .join(Submission, Submission.problem_id == Problem.problem_id)
        .join(Lesson, Lesson.lesson_id == Problem.lesson_id)
        .join(
            Enrollment,
            and_(
                Enrollment.course_id == Lesson.course_id,
                Enrollment.student_id == Submission.student_id,
            ),
        )
        .where(Problem.lesson_id.in_(lesson_ids))
        .group_by(Problem.lesson_id)
    ).all()
    return dict(rows)


def session_total(scores: list[float | None]) -> float | None:
    """Điểm buổi = TB điểm các bài của buổi, bài chưa nộp/chưa có điểm tính 0.

    Buổi chưa có bài tập trả None (không kéo điểm tổng xuống).
    """
    if not scores:
        return None
    return round(sum(score or 0.0 for score in scores) / len(scores), 1)


def _average(values: list[float | None]) -> float | None:
    counted = [value for value in values if value is not None]
    if not counted:
        return None
    return round(sum(counted) / len(counted), 1)


def overall_score(
    totals: list[float | None],
    exam_total: float | None = None,
    exam_weight_percent: int = 0,
) -> float | None:
    """Điểm tổng.

    - Không có trọng số kiểm tra (0) hoặc khoá chưa có bài kiểm tra nào có bài
      (``exam_total`` None): TB điểm các buổi có bài tập, như trước khi có bài kiểm tra.
    - Ngược lại: ``(1 - w)·TB buổi + w·điểm kiểm tra``; phía nào không có thì dùng phía còn lại.
    """
    lesson_average = _average(totals)
    if not exam_weight_percent or exam_total is None:
        return lesson_average
    if lesson_average is None:
        return exam_total
    weight = exam_weight_percent / 100
    return round((1 - weight) * lesson_average + weight * exam_total, 1)


def counted_submission(submissions: list):
    """Bài nộp được tính điểm trong các lần nộp của một bài ở một lượt thi; ``None`` nếu chưa nộp.

    Cùng thứ tự ưu tiên với ``best_grade_scores``: có điểm tay > passed_count cao hơn >
    nộp muộn hơn > submission_id lớn hơn.
    """
    return max(
        submissions,
        key=lambda sub: (
            sub.manual_score is not None, sub.passed_count, sub.submitted_datetime, sub.submission_id,
        ),
        default=None,
    )


def exam_attempt_score(problems: list[Problem], submissions_by_problem: dict[int, object]) -> float | None:
    """Điểm một lượt thi = TB điểm các bài của đề, mỗi bài lấy lần nộp được tính (bài không nộp tính 0)."""
    if not problems:
        return None
    return session_total([
        graded_score(problem, submissions_by_problem.get(problem.problem_id)) for problem in problems
    ])


def exam_attempt_scores(
    session: Session, attempts: list[ExamAttempt], problems_by_exam: dict[int, list[Problem]]
) -> dict[int, dict]:
    """attempt_id -> {"score", "grading"} cho các lượt đã nộp (lượt đang làm không có điểm).

    ``grading`` = còn bài của lượt đang chờ chấm; điểm lúc đó tính bài chưa chấm xong là 0.
    """
    submitted = [attempt for attempt in attempts if attempt.status == "submitted"]
    if not submitted:
        return {}
    rows = session.exec(
        select(
            Submission.submission_id, Submission.exam_attempt_id, Submission.problem_id,
            Submission.passed_count, Submission.manual_score, Submission.status,
            Submission.submitted_datetime,
        ).where(Submission.exam_attempt_id.in_([attempt.attempt_id for attempt in submitted]))
    ).all()
    by_attempt: dict[int, dict[int, list[Row]]] = {}
    for row in rows:
        by_attempt.setdefault(row.exam_attempt_id, {}).setdefault(row.problem_id, []).append(row)
    result = {}
    for attempt in submitted:
        subs = by_attempt.get(attempt.attempt_id, {})
        result[attempt.attempt_id] = {
            "score": exam_attempt_score(
                problems_by_exam.get(attempt.exam_id, []),
                {problem_id: counted_submission(own) for problem_id, own in subs.items()},
            ),
            "grading": any(
                row.status in ("pending", "processing") for own in subs.values() for row in own
            ),
        }
    return result


def best_exam_scores(
    session: Session, exams: list[Exam], problems_by_exam: dict[int, list[Problem]],
    student_ids: list[UUID] | None = None,
) -> dict[tuple[UUID, int], float]:
    """(sinh viên, exam_id) -> điểm bài kiểm tra = điểm lượt cao nhất trong các lượt đã nộp."""
    exam_ids = [exam.exam_id for exam in exams]
    if not exam_ids or (student_ids is not None and not student_ids):
        return {}
    statement = select(ExamAttempt).where(
        ExamAttempt.exam_id.in_(exam_ids), ExamAttempt.status == "submitted"
    )
    if student_ids is not None:
        statement = statement.where(ExamAttempt.student_id.in_(student_ids))
    attempts = list(session.exec(statement).all())
    scores = exam_attempt_scores(session, attempts, problems_by_exam)
    best: dict[tuple[UUID, int], float] = {}
    for attempt in attempts:
        score = scores.get(attempt.attempt_id, {}).get("score")
        if score is None:
            continue
        key = (attempt.student_id, attempt.exam_id)
        if key not in best or score > best[key]:
            best[key] = score
    return best


def build_grade_rows(
    lessons, problems_by_lesson, enrollments, best,
    exams=(), exam_best: dict | None = None, exam_weight_percent: int = 0,
) -> list[dict]:
    """Bảng điểm của khoá. Đây là nơi DUY NHẤT tính điểm buổi/điểm tổng:
    API bảng điểm và file xlsx đều dùng kết quả này, frontend chỉ hiển thị.

    ``exams``: các bài kiểm tra có bài (đưa vào bảng điểm); ``exam_best`` từ ``best_exam_scores``.
    """
    exam_best = exam_best or {}
    rows = []
    for _enrollment, student in enrollments:
        session_scores: dict[str, list[dict]] = {}
        session_totals: dict[str, float | None] = {}
        for lesson in lessons:
            cells = []
            for problem in problems_by_lesson.get(lesson.lesson_id, []):
                submission = best.get((student.user_id, problem.problem_id))
                score = graded_score(problem, submission)
                cells.append({
                    "value": score,
                    "submitted": submission is not None,
                    "manual_score": submission.manual_score if submission else None,
                    "is_overridden": bool(submission and submission.manual_score is not None),
                    "feedback": submission.feedback if submission else None,
                    "submission_id": submission.submission_id if submission else None,
                    "status": submission.status if submission else None,
                    "submitted_datetime": submission.submitted_datetime if submission else None,
                })
            session_scores[str(lesson.lesson_id)] = cells
            session_totals[str(lesson.lesson_id)] = session_total([cell["value"] for cell in cells])
        exam_scores = {
            str(exam.exam_id): exam_best.get((student.user_id, exam.exam_id)) for exam in exams
        }
        # Điểm kiểm tra = TB các bài kiểm tra, bài chưa làm tính 0 (như bài chưa nộp ở buổi học)
        exam_total = session_total(list(exam_scores.values())) if exams else None
        rows.append({
            "student_id": str(student.user_id),
            "student_code": student.student_code,
            "full_name": student.full_name,
            "class_id": student.class_id,
            "overall_score": overall_score(
                list(session_totals.values()), exam_total, exam_weight_percent
            ),
            "session_scores": session_scores,
            "session_totals": session_totals,
            "exam_scores": exam_scores,
            "exam_total": exam_total,
        })
    return rows
