"""Integration: bài kiểm tra qua HTTP (docs/api-design-exam.md).

- GV tạo bài kiểm tra, sao chép bài từ ngân hàng, không đổi đề được khi đã có lượt làm.
- SV bắt đầu lượt: khung giờ, số lượt, cấp thêm lượt, deadline bị cắt theo close_at.
- Lưu nháp, nộp bài (idempotent), chốt lượt quá hạn bằng bản nháp, lượt dở bị chốt khi bắt đầu lại.
- Điểm bài kiểm tra vào bảng điểm theo trọng số; AI review bị chặn; ngân hàng không lộ bài của đề.
"""

from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlmodel import select

from app.core.database import get_session
from app.core.dependencies import Role, get_current_user
from app.core.utils.datetime_utils import now_utc
from app.main import app
from app.models import Exam, ExamAttempt, ExamDraft, Problem, Submission, Testcase
from app.modules.exams import service as exam_service
from tests.support.fixtures.builders import (
    make_course,
    make_enrollment,
    make_problem,
    make_testcase,
    make_user,
)

STARTER = "class Solution:\n    def two_sum(self, nums, target):\n        return [0, 1]\n"


@pytest.fixture
def queued(monkeypatch):
    calls: list[int] = []
    monkeypatch.setattr(
        "app.modules.submissions.judge0.grading_queue.enqueue",
        lambda submission_id, *args: calls.append(submission_id),
    )
    return calls


@pytest.fixture
def world(session):
    teacher = make_user(session, "teacher-exam", Role.TEACHER)
    other_teacher = make_user(session, "teacher-other", Role.TEACHER)
    student = make_user(session, "6751071001", Role.STUDENT)
    outsider = make_user(session, "6751071002", Role.STUDENT)
    course = make_course(session, teacher, "EXAM-COURSE")
    make_enrollment(session, course, student)
    bank_a = make_problem(session, title="Bank A", total_number_testcase=2)
    make_testcase(session, bank_a, is_sample=True)
    make_testcase(session, bank_a, input_value="[[3,3],6]", expected_output="[0,1]")
    bank_b = make_problem(session, title="Bank B", total_number_testcase=1)
    make_testcase(session, bank_b, is_sample=True)
    session.commit()
    return {
        "teacher": teacher, "other_teacher": other_teacher, "student": student,
        "outsider": outsider, "course": course, "bank": [bank_a, bank_b],
    }


@pytest.fixture
def client(session):
    app.dependency_overrides[get_session] = lambda: session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def act_as(user):
    app.dependency_overrides[get_current_user] = lambda: user


def _iso(dt):
    return dt.isoformat()


def create_exam(client, world, *, duration=30, max_attempts=1, open_delta=-60, close_delta=120):
    act_as(world["teacher"])
    now = now_utc()
    response = client.post(f"/courses/{world['course'].course_id}/exams", json={
        "title": "Giữa kỳ",
        "duration_minutes": duration,
        "open_at": _iso(now + timedelta(minutes=open_delta)),
        "close_at": _iso(now + timedelta(minutes=close_delta)),
        "max_attempts": max_attempts,
    })
    assert response.status_code == 201, response.text
    exam = response.json()
    response = client.post(
        f"/courses/{world['course'].course_id}/exams/{exam['exam_id']}/problems",
        json={"problem_ids": [p.problem_id for p in world["bank"]]},
    )
    assert response.status_code == 200, response.text
    return response.json()


def start(client, world, exam):
    act_as(world["student"])
    return client.post(f"/student/courses/{world['course'].course_id}/exams/{exam['exam_id']}/attempts")


def grant(client, world, exam, count):
    act_as(world["teacher"])
    return client.post(
        f"/courses/{world['course'].course_id}/exams/{exam['exam_id']}"
        f"/students/{world['student'].user_id}/allowance",
        json={"additional_attempts": count},
    )


def use_attempts(client, world, exam, count):
    for _ in range(count):
        response = start(client, world, exam)
        assert response.status_code == 201, response.text
        attempt_id = response.json()["attempt"]["attempt_id"]
        client.post(f"/exam-attempts/{attempt_id}/submit", json={"reason": "manual"})


def patch_exam(client, world, exam, **changes):
    act_as(world["teacher"])
    return client.patch(f"/courses/{world['course'].course_id}/exams/{exam['exam_id']}", json=changes)


class TestTeacherManagement:
    def test_copies_bank_problems_into_exam(self, client, session, world):
        exam = create_exam(client, world)
        assert exam["problem_count"] == 2
        ids = [p["id"] for p in exam["problems"]]
        assert not set(ids) & {p.problem_id for p in world["bank"]}
        copies = session.exec(select(Problem).where(Problem.problem_id.in_(ids))).all()
        assert all(p.exam_id == exam["exam_id"] and p.lesson_id is None for p in copies)

    def test_other_teacher_cannot_create(self, client, world):
        act_as(world["other_teacher"])
        now = now_utc()
        response = client.post(f"/courses/{world['course'].course_id}/exams", json={
            "title": "X", "duration_minutes": 10,
            "open_at": _iso(now), "close_at": _iso(now + timedelta(hours=1)),
        })
        assert response.status_code == 403

    def test_rejects_window_in_wrong_order(self, client, world):
        act_as(world["teacher"])
        now = now_utc()
        response = client.post(f"/courses/{world['course'].course_id}/exams", json={
            "title": "X", "duration_minutes": 10,
            "open_at": _iso(now + timedelta(hours=1)), "close_at": _iso(now),
        })
        assert response.status_code == 422

    def test_bank_listing_hides_exam_problems(self, client, world):
        exam = create_exam(client, world)
        act_as(world["teacher"])
        response = client.get("/problems", params={"bank_only": True, "page_size": 100})
        assert response.status_code == 200, response.text
        listed = {item["id"] for item in response.json()["items"]}
        assert not listed & {p["id"] for p in exam["problems"]}
        assert {p.problem_id for p in world["bank"]} <= listed

    def test_cannot_change_problems_or_delete_after_attempt(self, client, world):
        exam = create_exam(client, world)
        assert start(client, world, exam).status_code == 201
        act_as(world["teacher"])
        base = f"/courses/{world['course'].course_id}/exams/{exam['exam_id']}"
        assert client.delete(f"{base}/problems/{exam['problems'][0]['id']}").status_code == 409
        assert client.delete(base).status_code == 409

    def test_delete_exam_without_attempts(self, client, session, world):
        exam = create_exam(client, world)
        act_as(world["teacher"])
        response = client.delete(f"/courses/{world['course'].course_id}/exams/{exam['exam_id']}")
        assert response.status_code == 204
        assert session.exec(select(Problem).where(Problem.exam_id == exam["exam_id"])).all() == []


class TestStartAttempt:
    def test_returns_problems_without_hint_and_hidden_tests(self, client, world):
        exam = create_exam(client, world)
        response = start(client, world, exam)
        assert response.status_code == 201, response.text
        body = response.json()
        assert body["attempt"]["status"] == "in_progress"
        assert len(body["problems"]) == 2
        first = body["problems"][0]
        assert "hint" not in first
        assert len(first["samples"]) == 1
        assert "python" in first["starter_codes"]

    def test_deadline_is_capped_by_close_at(self, client, world):
        exam = create_exam(client, world, duration=120, open_delta=-120, close_delta=10)
        body = start(client, world, exam).json()
        started = body["attempt"]["started_at"]
        deadline = body["attempt"]["deadline_at"]
        span = datetime.fromisoformat(deadline) - datetime.fromisoformat(started)
        assert span <= timedelta(minutes=10, seconds=1)

    def test_rejects_before_open_and_after_close(self, client, world):
        upcoming = create_exam(client, world, open_delta=10, close_delta=60)
        assert start(client, world, upcoming).status_code == 409
        closed = create_exam(client, world, open_delta=-60, close_delta=-1)
        assert start(client, world, closed).status_code == 409

    def test_rejects_not_enrolled_student(self, client, world):
        exam = create_exam(client, world)
        act_as(world["outsider"])
        response = client.post(
            f"/student/courses/{world['course'].course_id}/exams/{exam['exam_id']}/attempts"
        )
        assert response.status_code == 403

    def test_attempt_limit_and_allowance(self, client, world, queued):
        exam = create_exam(client, world, max_attempts=1)
        attempt = start(client, world, exam).json()["attempt"]
        client.post(f"/exam-attempts/{attempt['attempt_id']}/submit", json={"reason": "manual"})
        assert start(client, world, exam).status_code == 409

        response = grant(client, world, exam, 1)
        assert response.status_code == 200, response.text
        assert response.json()["students"][0]["attempts_allowed"] == 2
        assert start(client, world, exam).status_code == 201

    def test_previous_unfinished_attempt_is_closed_with_drafts(self, client, session, world, queued):
        exam = create_exam(client, world, max_attempts=2)
        first = start(client, world, exam).json()
        problem_id = first["problems"][0]["id"]
        response = client.put(f"/exam-attempts/{first['attempt']['attempt_id']}/drafts", json={
            "items": [{"problem_id": problem_id, "language": "python", "code": STARTER}],
        })
        assert response.status_code == 204, response.text

        second = start(client, world, exam)
        assert second.status_code == 201
        assert second.json()["closed_previous_attempt"] is True
        old = session.get(ExamAttempt, first["attempt"]["attempt_id"])
        session.refresh(old)
        assert (old.status, old.end_reason) == ("submitted", "page_leave")
        assert len(queued) == 1


class TestSubmit:
    def test_submit_creates_submissions_for_drafted_problems_only(self, client, session, world, queued):
        exam = create_exam(client, world)
        body = start(client, world, exam).json()
        attempt_id = body["attempt"]["attempt_id"]
        problem_id = body["problems"][0]["id"]

        response = client.post(f"/exam-attempts/{attempt_id}/submit", json={
            "reason": "fullscreen_exit",
            "items": [
                {"problem_id": problem_id, "language": "python", "code": STARTER},
                {"problem_id": body["problems"][1]["id"], "language": "python", "code": "   "},
            ],
        })
        assert response.status_code == 200, response.text
        result = response.json()
        assert result["attempt"]["end_reason"] == "fullscreen_exit"
        assert [p["submitted"] for p in result["problems"]] == [True, False]
        assert result["problems"][1]["score"] == 0.0
        subs = session.exec(select(Submission).where(Submission.exam_attempt_id == attempt_id)).all()
        assert len(subs) == 1 and subs[0].status == "pending"
        assert queued == [subs[0].submission_id]

    def test_untouched_starter_code_is_not_submitted(self, client, session, world, queued):
        exam = create_exam(client, world)
        body = start(client, world, exam).json()
        attempt_id = body["attempt"]["attempt_id"]
        first, second = body["problems"]
        response = client.post(f"/exam-attempts/{attempt_id}/submit", json={
            "reason": "manual",
            "items": [
                # Nguyên starter code server sinh ra (có thể khác khoảng trắng đầu/cuối): coi như chưa làm
                {"problem_id": first["id"], "language": "python", "code": first["starter_codes"]["python"] + "\n"},
                {"problem_id": second["id"], "language": "python", "code": STARTER},
            ],
        })
        assert response.status_code == 200, response.text
        result = response.json()
        assert [p["submitted"] for p in result["problems"]] == [False, True]
        assert result["problems"][0]["score"] == 0.0
        subs = session.exec(select(Submission).where(Submission.exam_attempt_id == attempt_id)).all()
        assert [sub.problem_id for sub in subs] == [second["id"]]

    def test_invalid_items_do_not_block_submit(self, client, session, world, queued):
        exam = create_exam(client, world)
        body = start(client, world, exam).json()
        attempt_id = body["attempt"]["attempt_id"]
        valid_id = body["problems"][0]["id"]
        response = client.post(f"/exam-attempts/{attempt_id}/submit", json={
            "reason": "tab_hidden",
            "items": [
                {"problem_id": 999999, "language": "python", "code": STARTER},
                {"problem_id": body["problems"][1]["id"], "language": "go", "code": "package main"},
                {"problem_id": valid_id, "language": "python", "code": STARTER},
            ],
        })
        assert response.status_code == 200, response.text
        assert response.json()["attempt"]["status"] == "submitted"
        subs = session.exec(select(Submission).where(Submission.exam_attempt_id == attempt_id)).all()
        assert [sub.problem_id for sub in subs] == [valid_id]

    def test_submit_twice_is_idempotent(self, client, session, world, queued):
        exam = create_exam(client, world)
        body = start(client, world, exam).json()
        attempt_id = body["attempt"]["attempt_id"]
        items = [{"problem_id": body["problems"][0]["id"], "language": "python", "code": STARTER}]
        first = client.post(f"/exam-attempts/{attempt_id}/submit", json={"reason": "tab_hidden", "items": items})
        again = client.post(f"/exam-attempts/{attempt_id}/submit", json={"reason": "manual", "items": items})
        assert first.status_code == again.status_code == 200
        assert again.json()["attempt"]["end_reason"] == "tab_hidden"
        assert len(session.exec(select(Submission).where(Submission.exam_attempt_id == attempt_id)).all()) == 1

    def test_drafts_rejected_after_submit(self, client, world, queued):
        exam = create_exam(client, world)
        body = start(client, world, exam).json()
        attempt_id = body["attempt"]["attempt_id"]
        client.post(f"/exam-attempts/{attempt_id}/submit", json={"reason": "manual"})
        response = client.put(f"/exam-attempts/{attempt_id}/drafts", json={
            "items": [{"problem_id": body["problems"][0]["id"], "language": "python", "code": "x"}],
        })
        assert response.status_code == 409

    def test_other_student_cannot_touch_attempt(self, client, world):
        exam = create_exam(client, world)
        attempt_id = start(client, world, exam).json()["attempt"]["attempt_id"]
        act_as(world["outsider"])
        assert client.post(f"/exam-attempts/{attempt_id}/submit", json={}).status_code == 404

    def test_overdue_attempt_is_closed_with_last_draft(self, client, session, world, queued):
        exam = create_exam(client, world)
        body = start(client, world, exam).json()
        attempt_id = body["attempt"]["attempt_id"]
        client.put(f"/exam-attempts/{attempt_id}/drafts", json={
            "items": [{"problem_id": body["problems"][0]["id"], "language": "python", "code": STARTER}],
        })
        attempt = session.get(ExamAttempt, attempt_id)
        attempt.deadline_at = now_utc() - timedelta(minutes=5)
        session.add(attempt)
        session.commit()

        assert exam_service.expire_overdue_attempts(session) == 1
        session.refresh(attempt)
        assert (attempt.status, attempt.end_reason) == ("submitted", "server_expired")
        assert len(queued) == 1
        # Nộp muộn sau đó: không đổi code đã chốt
        late = client.post(f"/exam-attempts/{attempt_id}/submit", json={
            "reason": "timeout",
            "items": [{"problem_id": body["problems"][0]["id"], "language": "python", "code": "late"}],
        })
        assert late.status_code == 200
        assert session.get(ExamDraft, (attempt_id, body["problems"][0]["id"])).code == STARTER


class TestScoresAndRestrictions:
    def _graded_attempt(self, client, session, world, passed):
        exam = create_exam(client, world, max_attempts=2)
        body = start(client, world, exam).json()
        attempt_id = body["attempt"]["attempt_id"]
        client.post(f"/exam-attempts/{attempt_id}/submit", json={
            "reason": "manual",
            "items": [{"problem_id": body["problems"][0]["id"], "language": "python", "code": STARTER}],
        })
        sub = session.exec(select(Submission).where(Submission.exam_attempt_id == attempt_id)).one()
        sub.status = "accepted" if passed == 2 else "wrong_answer"
        sub.passed_count = passed
        session.add(sub)
        session.commit()
        return exam, attempt_id, sub

    def test_attempt_score_and_grade_table_weight(self, client, session, world, queued):
        exam, attempt_id, _ = self._graded_attempt(client, session, world, passed=2)
        act_as(world["student"])
        result = client.get(f"/exam-attempts/{attempt_id}/result").json()
        # bài 1 đủ điểm (10), bài 2 không nộp (0) -> 5.0
        assert result["attempt"]["score"] == 5.0

        act_as(world["teacher"])
        course_id = world["course"].course_id
        grades = client.get(f"/courses/{course_id}").json()
        assert grades["exams"] == [{"id": exam["exam_id"], "title": "Giữa kỳ"}]
        row = grades["grades"][0]
        assert row["exam_scores"] == {str(exam["exam_id"]): 5.0}
        # Trọng số 0: điểm tổng không tính bài kiểm tra (khoá chưa có buổi nào)
        assert row["overall_score"] is None

        assert client.patch(f"/courses/{course_id}", json={"exam_weight_percent": 40}).status_code == 200
        row = client.get(f"/courses/{course_id}").json()["grades"][0]
        assert row["overall_score"] == 5.0

        attempts = client.get(f"/courses/{course_id}/exams/{exam['exam_id']}/attempts").json()
        assert attempts["students"][0]["best_score"] == 5.0
        detail = client.get(
            f"/courses/{course_id}/exams/{exam['exam_id']}/attempts/{attempt_id}"
        ).json()
        assert detail["problems"][0]["submitted_code"] == STARTER

    def test_ai_review_blocked_for_exam_submission(self, client, session, world, queued):
        _, _, sub = self._graded_attempt(client, session, world, passed=2)
        act_as(world["student"])
        response = client.get(f"/ai/review/{sub.submission_id}/usage")
        assert response.status_code == 403


def _submitted_exam(client, session, world, *, status="internal_error"):
    """Một lượt đã nộp có một bài nộp ở trạng thái ``status``."""
    exam = create_exam(client, world)
    started = start(client, world, exam).json()
    attempt_id = started["attempt"]["attempt_id"]
    response = client.post(f"/exam-attempts/{attempt_id}/submit", json={
        "reason": "manual",
        "items": [{
            "problem_id": started["problems"][0]["id"], "language": "python",
            "code": STARTER + "# bài làm\n",
        }],
    })
    assert response.status_code == 200, response.text
    submission = session.exec(
        select(Submission).where(Submission.exam_attempt_id == attempt_id)
    ).one()
    submission.status = status
    session.add(submission)
    session.commit()
    return exam, attempt_id, submission


class TestReviewFixes:
    """Các lỗi được báo khi review PR #89."""

    @pytest.fixture
    def judged(self, monkeypatch):
        from app.modules.submissions.judge0 import service as judge_service

        monkeypatch.setattr(
            judge_service, "_judge_testcases",
            lambda problem, data, testcases, *args, **kwargs: [(None, "accepted", None)] * len(testcases),
        )

    def _preview(self, client, exam):
        return client.post(
            f"/problems/{exam['problems'][0]['id']}/run-preview",
            json={"language": "python", "code": STARTER},
        )

    def test_other_teacher_cannot_preview_exam_problem(self, client, world, judged):
        exam = create_exam(client, world)
        act_as(world["other_teacher"])
        assert self._preview(client, exam).status_code == 403

    def test_owner_can_preview_exam_problem(self, client, world, judged):
        exam = create_exam(client, world)
        act_as(world["teacher"])
        assert self._preview(client, exam).status_code == 200

    def test_ended_attempt_has_its_own_error_code(self, client, world, queued):
        exam = create_exam(client, world)
        started = start(client, world, exam).json()
        attempt_id = started["attempt"]["attempt_id"]
        client.post(f"/exam-attempts/{attempt_id}/submit", json={"reason": "manual"})
        item = {"problem_id": started["problems"][0]["id"], "language": "python", "code": STARTER}
        for response in (
            client.post(f"/exam-attempts/{attempt_id}/run", json=item),
            client.put(f"/exam-attempts/{attempt_id}/drafts", json={"items": [item]}),
        ):
            assert response.status_code == 409
            assert response.json()["error_code"] == "EXAM_ATTEMPT_ENDED"

    def test_run_without_samples_is_a_plain_conflict(self, client, session, world):
        """409 không liên quan tới việc hết lượt phải giữ mã CONFLICT."""
        exam = create_exam(client, world)
        started = start(client, world, exam).json()
        problem_id = started["problems"][0]["id"]
        for testcase in session.exec(select(Testcase).where(Testcase.problem_id == problem_id)).all():
            testcase.is_sample = False
            session.add(testcase)
        session.commit()
        response = client.post(
            f"/exam-attempts/{started['attempt']['attempt_id']}/run",
            json={"problem_id": problem_id, "language": "python", "code": STARTER},
        )
        assert response.status_code == 409
        assert response.json()["error_code"] == "CONFLICT"

    def test_delete_course_blocked_by_attempt_without_submission(self, client, session, world):
        exam = create_exam(client, world)
        start(client, world, exam)
        act_as(world["teacher"])
        response = client.delete(f"/courses/{world['course'].course_id}")
        assert response.status_code == 409
        assert response.json()["error_code"] == "COURSE_HAS_SUBMISSIONS"
        assert session.exec(select(ExamAttempt)).all()

    def test_owner_regrades_exam_submission(self, client, session, world, queued):
        _, _, submission = _submitted_exam(client, session, world)
        queued.clear()
        act_as(world["other_teacher"])
        assert client.post(f"/submissions/{submission.submission_id}/regrade").status_code == 404
        act_as(world["teacher"])
        assert client.post(f"/submissions/{submission.submission_id}/regrade").status_code == 202
        session.refresh(submission)
        assert submission.status == "pending"
        assert queued == [submission.submission_id]

    def test_owner_overrides_exam_submission_score(self, client, session, world, queued):
        exam, attempt_id, submission = _submitted_exam(client, session, world)
        url = f"/submissions/{submission.submission_id}"
        act_as(world["other_teacher"])
        assert client.patch(url, json={"manual_score": 8}).status_code == 404
        act_as(world["teacher"])
        response = client.patch(url, json={"manual_score": 8, "feedback": "Judge0 lỗi"})
        assert response.status_code == 200, response.text
        assert response.json()["session_label"] == "Bài kiểm tra: Giữa kỳ"
        detail = client.get(
            f"/courses/{world['course'].course_id}/exams/{exam['exam_id']}/attempts/{attempt_id}"
        ).json()
        assert detail["attempt"]["score"] == 4.0  # (8 + 0) / 2 bài

    def test_window_blur_reason_is_accepted(self, client, world, queued):
        exam = create_exam(client, world)
        attempt_id = start(client, world, exam).json()["attempt"]["attempt_id"]
        response = client.post(f"/exam-attempts/{attempt_id}/submit", json={"reason": "window_blur"})
        assert response.status_code == 200
        assert response.json()["attempt"]["end_reason"] == "window_blur"


class TestAllowance:
    """Issue #90, #91: cấp thêm lượt được cộng dồn và không bao giờ thấp hơn số lượt đã làm."""

    def test_each_grant_adds_to_current_total(self, client, world, queued):
        exam = create_exam(client, world, max_attempts=2)
        totals = []
        for count in (1, 1, 2, 1):
            response = grant(client, world, exam, count)
            assert response.status_code == 200, response.text
            totals.append(response.json()["students"][0]["attempts_allowed"])
        assert totals == [3, 4, 6, 7]

    @pytest.mark.parametrize("count", [0, -1, 21, "", "a", None])
    def test_rejects_invalid_count_and_keeps_total(self, client, world, count):
        exam = create_exam(client, world, max_attempts=2)
        grant(client, world, exam, 1)
        assert grant(client, world, exam, count).status_code == 422
        row = client.get(
            f"/courses/{world['course'].course_id}/exams/{exam['exam_id']}/attempts"
        ).json()["students"][0]
        assert row["attempts_allowed"] == 3

    def test_rejects_total_below_used_attempts(self, client, session, world, queued):
        """Dữ liệu hỏng từ trước (3/1): cấp 1 vẫn thiếu thì từ chối, cấp đủ thì nhận."""
        exam = create_exam(client, world, max_attempts=3)
        use_attempts(client, world, exam, 3)
        session.get(Exam, exam["exam_id"]).max_attempts = 1
        session.commit()
        assert grant(client, world, exam, 1).status_code == 409
        response = grant(client, world, exam, 2)
        assert response.status_code == 200, response.text
        assert response.json()["students"][0]["attempts_allowed"] == 3

    def test_cannot_lower_max_attempts_below_used(self, client, world, queued):
        exam = create_exam(client, world, max_attempts=2)
        grant(client, world, exam, 1)
        use_attempts(client, world, exam, 3)
        assert patch_exam(client, world, exam, max_attempts=1).status_code == 409
        assert patch_exam(client, world, exam, max_attempts=2, title="Tên mới").status_code == 200
        assert patch_exam(client, world, exam, max_attempts=3).status_code == 200


class TestDurationFitsWindow:
    """Issue #92: thời lượng không được dài hơn khung giờ mở đề."""

    def _create(self, client, world, duration):
        act_as(world["teacher"])
        opened = now_utc()
        return client.post(f"/courses/{world['course'].course_id}/exams", json={
            "title": "X", "duration_minutes": duration,
            "open_at": _iso(opened), "close_at": _iso(opened + timedelta(minutes=30)),
        })

    @pytest.mark.parametrize(("duration", "status"), [(29, 201), (30, 201), (31, 422)])
    def test_create(self, client, world, duration, status):
        assert self._create(client, world, duration).status_code == status

    @pytest.mark.parametrize(("duration", "status"), [(29, 200), (30, 200), (31, 422)])
    def test_update_duration_only(self, client, world, duration, status):
        exam = self._create(client, world, 10).json()
        assert patch_exam(client, world, exam, duration_minutes=duration).status_code == status

    def test_update_window_only(self, client, world):
        exam = self._create(client, world, 30).json()
        opened = now_utc()
        response = patch_exam(
            client, world, exam, open_at=_iso(opened), close_at=_iso(opened + timedelta(minutes=5)),
        )
        assert response.status_code == 422

    def test_student_gets_server_time(self, client, world):
        exam = create_exam(client, world)
        act_as(world["student"])
        body = client.get(
            f"/student/courses/{world['course'].course_id}/exams/{exam['exam_id']}"
        ).json()
        assert abs(datetime.fromisoformat(body["server_now"]) - now_utc()) < timedelta(seconds=30)


class TestSubmitSingleProblem:
    """Issue #94: nộp riêng từng bài nhiều lần trong lượt, lấy điểm cao nhất."""

    @pytest.fixture
    def attempt(self, client, world, queued):
        exam = create_exam(client, world)
        started = start(client, world, exam).json()
        return {
            "exam": exam, "id": started["attempt"]["attempt_id"],
            "starter": started["problems"][0]["starter_codes"]["python"],
            "problems": [p["id"] for p in started["problems"]],  # Bank A (2 test), Bank B (1 test)
        }

    def _submit(self, client, attempt, index=0, code=STARTER + "# v1\n", language="python"):
        return client.post(
            f"/exam-attempts/{attempt['id']}/problems/{attempt['problems'][index]}/submit",
            json={"language": language, "code": code},
        )

    def _graded(self, session, submission_id, *, passed, status="wrong_answer", seconds_ago=31, **values):
        """Giả lập đã chấm xong và đã qua thời gian chờ."""
        submission = session.get(Submission, submission_id)
        submission.status, submission.passed_count = status, passed
        submission.submitted_datetime = now_utc() - timedelta(seconds=seconds_ago)
        for name, value in values.items():
            setattr(submission, name, value)
        session.add(submission)
        session.commit()

    def _finish(self, client, attempt, items=None):
        response = client.post(
            f"/exam-attempts/{attempt['id']}/submit", json={"reason": "manual", "items": items}
        )
        assert response.status_code == 200, response.text
        return response.json()

    def _result(self, client, attempt):
        return client.get(f"/exam-attempts/{attempt['id']}/result").json()

    def _submissions(self, session, attempt):
        return session.exec(
            select(Submission).where(Submission.exam_attempt_id == attempt["id"])
            .order_by(Submission.submission_id)
        ).all()

    def test_grades_one_problem_without_ending_attempt(self, client, session, attempt, queued):
        response = self._submit(client, attempt)
        assert response.status_code == 202, response.text
        body = response.json()
        assert body["status"] == "pending" and body["cooldown_seconds"] == 30
        assert queued == [body["submission_id"]]
        assert session.get(ExamAttempt, attempt["id"]).status == "in_progress"

        self._graded(session, body["submission_id"], passed=1)
        result = self._result(client, attempt)
        assert result["attempt"]["status"] == "in_progress"
        first, second = result["problems"]
        assert (first["passed_count"], first["total_testcases"], first["score"]) == (1, 2, 5.0)
        assert second["submitted"] is False and second["submissions"] == []

    def test_student_never_sees_hidden_tests_or_code(self, client, session, attempt):
        submission_id = self._submit(client, attempt).json()["submission_id"]
        self._graded(session, submission_id, passed=1, testcase_results=[
            {"testcase_id": 987654, "status": "wrong_answer", "time": 0.1},
        ])
        response = client.get(f"/exam-attempts/{attempt['id']}/result")
        assert "987654" not in response.text and "[[3,3],6]" not in response.text
        problem = response.json()["problems"][0]
        assert problem["submitted_code"] is None
        assert problem["submissions"][0]["submitted_code"] is None

    def test_must_wait_for_grading_then_cooldown(self, client, session, attempt):
        submission_id = self._submit(client, attempt).json()["submission_id"]
        self._graded(session, submission_id, passed=0, status="processing")
        assert self._submit(client, attempt, code=STARTER + "# v2\n").status_code == 409

        self._graded(session, submission_id, passed=0, seconds_ago=10)
        response = self._submit(client, attempt, code=STARTER + "# v2\n")
        assert response.status_code == 429
        assert response.json()["error_code"] == "EXAM_SUBMIT_TOO_SOON"

        # Bài khác không bị ảnh hưởng
        assert self._submit(client, attempt, index=1).status_code == 202

        self._graded(session, submission_id, passed=0, seconds_ago=31)
        assert self._submit(client, attempt, code=STARTER + "# v2\n").status_code == 202

    def test_best_submission_counts(self, client, session, attempt):
        ids = []
        for version, passed in ((1, 1), (2, 2), (3, 0)):
            ids.append(self._submit(client, attempt, code=f"{STARTER}# v{version}\n").json()["submission_id"])
            self._graded(session, ids[-1], passed=passed, seconds_ago=40 - version)
        problem = self._result(client, attempt)["problems"][0]
        assert (problem["submission_id"], problem["score"]) == (ids[1], 10.0)
        assert [s["submission_id"] for s in problem["submissions"]] == ids
        assert [s["score"] for s in problem["submissions"]] == [5.0, 10.0, 0.0]

    def test_ending_with_worse_code_keeps_best_score(self, client, session, world, attempt):
        best = self._submit(client, attempt).json()["submission_id"]
        self._graded(session, best, passed=2, status="accepted")
        self._finish(client, attempt, [{
            "problem_id": attempt["problems"][0], "language": "python", "code": STARTER + "# hỏng\n",
        }])
        last = self._submissions(session, attempt)[-1]
        assert last.submission_id != best and last.submitted_code.endswith("# hỏng\n")
        self._graded(session, last.submission_id, passed=0, seconds_ago=0)

        result = self._result(client, attempt)
        assert result["problems"][0]["score"] == 10.0
        assert result["attempt"]["score"] == 5.0  # (10 + 0) / 2
        act_as(world["teacher"])
        base = f"/courses/{world['course'].course_id}/exams/{attempt['exam']['exam_id']}/attempts"
        assert client.get(base).json()["students"][0]["best_score"] == 5.0
        detail = client.get(f"{base}/{attempt['id']}").json()["problems"][0]
        assert detail["submission_id"] == best
        assert [s["submitted_code"] for s in detail["submissions"]] == [
            STARTER + "# v1\n", STARTER + "# hỏng\n",
        ]

    def test_ending_does_not_regrade_identical_code(self, client, session, attempt, queued):
        submission_id = self._submit(client, attempt).json()["submission_id"]
        self._finish(client, attempt)
        assert queued == [submission_id]
        assert len(self._submissions(session, attempt)) == 1

    def test_ending_resubmits_identical_code_after_judge_error(self, client, session, attempt):
        submission_id = self._submit(client, attempt).json()["submission_id"]
        self._graded(session, submission_id, passed=0, status="internal_error")
        self._finish(client, attempt)
        assert len(self._submissions(session, attempt)) == 2

    def test_manual_score_wins_over_other_submissions(self, client, session, attempt):
        first = self._submit(client, attempt).json()["submission_id"]
        self._graded(session, first, passed=2, status="accepted")
        second = self._submit(client, attempt, code=STARTER + "# v2\n").json()["submission_id"]
        self._graded(session, second, passed=1, manual_score=3.0)
        assert self._result(client, attempt)["problems"][0]["score"] == 3.0
        self._finish(client, attempt)
        assert self._result(client, attempt)["attempt"]["score"] == 1.5

    def test_rejects_invalid_requests(self, client, session, world, attempt, queued):
        assert self._submit(client, attempt, code="  ").status_code == 422
        assert self._submit(client, attempt, code=attempt["starter"]).status_code == 422
        bank = {**attempt, "problems": [world["bank"][0].problem_id]}
        assert self._submit(client, bank).status_code == 404
        assert queued == []
        self._finish(client, attempt)
        response = self._submit(client, attempt)
        assert (response.status_code, response.json()["error_code"]) == (409, "EXAM_ATTEMPT_ENDED")
        act_as(world["outsider"])
        assert self._submit(client, attempt).status_code == 404
