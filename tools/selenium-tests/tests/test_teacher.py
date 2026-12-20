"""Chức năng của giảng viên: lớp học phần, sinh viên, buổi học, bài tập, chấm bài, bảng điểm."""

import json
from datetime import datetime, timedelta

import pytest
from openpyxl import load_workbook

import config
from pages.auth_pages import login_as
from pages.base_page import BasePage
from pages.student.student_pages import StudentSubmissionPage
from pages.teacher.teacher_pages import (
    TeacherCourseDetailPage,
    TeacherCoursesPage,
    TeacherSessionPage,
    TeacherSubmissionPage,
    TeacherSubmissionsPage,
)
from support import api_client, data, ledger

pytestmark = pytest.mark.teacher


def iso(days: int) -> str:
    # Ngày theo giờ máy chạy test (ô ngày trên giao diện là ngày địa phương).
    return (datetime.now().astimezone().date() + timedelta(days=days)).isoformat()


def login_teacher(driver, teacher: api_client.Account) -> None:
    login_as(driver, teacher.email, teacher.password, "teacher")


@pytest.mark.smoke
@pytest.mark.tc("TC_GV_01")
def test_create_course(driver, active_teacher):
    course = data.new_course()
    ledger.record("course", course.course_id, course.name)

    login_teacher(driver, active_teacher)
    courses = TeacherCoursesPage(driver).open()
    courses.create_course(course.course_id, course.name, course.term, iso(0), iso(60))
    courses.wait_text(course.name)

    detail = courses.open_course(course.course_id)
    detail.wait_text(course.name)
    course_id = course.course_id

    teacher_api = api_client.login(active_teacher.email, active_teacher.password)
    teacher_api.expect("GET", f"/courses/{course_id}")


@pytest.mark.tc("TC_GV_02")
def test_create_course_rejects_end_before_start(driver, active_teacher):
    course = data.new_course()
    course_id = course.course_id
    ledger.record("course", course_id, course.name)  # phòng khi lớp lỡ được tạo

    login_teacher(driver, active_teacher)
    courses = TeacherCoursesPage(driver).open()
    courses.submit_course_form(course_id, course.name, course.term, iso(0), iso(-1))
    courses.wait_text("Ngày kết thúc phải sau ngày bắt đầu.")

    teacher_api = api_client.login(active_teacher.email, active_teacher.password)
    status, _ = teacher_api.call("GET", f"/courses/{course_id}")
    assert status == 404, "lớp có ngày kết thúc trước ngày bắt đầu vẫn được tạo"


@pytest.mark.tc("TC_GV_03")
def test_add_student_to_course_by_code(driver, admin_api, world_factory):
    world = world_factory(student_count=0, with_problem=False)
    student = api_client.create_student(admin_api)

    login_teacher(driver, world.teacher)
    detail = TeacherCourseDetailPage(driver).open(TeacherCourseDetailPage.path_for(world.course_id))
    detail.add_student_by_code(student.student_code)
    detail.wait_text(student.full_name)

    teacher_api = api_client.login(world.teacher.email, world.teacher.password)
    roster = json.dumps(teacher_api.expect("GET", f"/courses/{world.course_id}/enrollments"), ensure_ascii=False)
    assert student.student_code in roster


@pytest.mark.tc("TC_GV_04")
def test_create_session(driver, world_factory):
    world = world_factory(student_count=0, with_problem=False)
    title = data.LESSONS[1]

    login_teacher(driver, world.teacher)
    detail = TeacherCourseDetailPage(driver).open(TeacherCourseDetailPage.path_for(world.course_id))
    detail.create_session(title, iso(0), iso(14))
    detail.wait_text(title)

    teacher_api = api_client.login(world.teacher.email, world.teacher.password)
    course = teacher_api.expect("GET", f"/courses/{world.course_id}")
    assert any(session["title"] == title for session in course["sessions"])


@pytest.mark.tc("TC_GV_05")
def test_create_problem_in_session(driver, world_factory):
    world = world_factory(student_count=0, with_problem=False)
    title = data.SUM_ARRAY_TITLE
    testcases = [(json.dumps([nums]), json.dumps(total)) for nums, total in data.SUM_ARRAY_TESTCASES]

    login_teacher(driver, world.teacher)
    session_page = TeacherSessionPage(driver).open(TeacherSessionPage.path_for(world.course_id, world.lesson_id))
    editor = session_page.open_new_problem()
    editor.fill(title, data.SUM_ARRAY_DESCRIPTION, data.SUM_ARRAY_CONSTRAINTS, testcases)
    assert editor.counter_text().startswith("10/10–50 tổng cộng"), editor.counter_text()
    editor.save()
    session_page.wait_text(title)

    teacher_api = api_client.login(world.teacher.email, world.teacher.password)
    lesson = json.dumps(
        teacher_api.expect("GET", f"/courses/{world.course_id}/lessons/{world.lesson_id}"), ensure_ascii=False
    )
    assert title in lesson


@pytest.fixture()
def graded_world(world_factory):
    """Lớp có 1 sinh viên đã nộp bài đúng (chờ chấm xong)."""
    world = world_factory(student_count=1, activate_students=True)
    student = world.students[0]
    student_api = api_client.login(student.email, student.password)
    result = api_client.submit_and_wait(student_api, world, world.problems["sum_two"]["id"], data.SUM_TWO_CORRECT)
    assert result["status"] == "accepted", result
    return world, result["submission_id"]


@pytest.mark.judge
@pytest.mark.tc("TC_GV_06")
def test_grade_submission_and_student_sees_feedback(driver, browser_factory, graded_world):
    world, submission_id = graded_world
    feedback = data.feedback()

    login_teacher(driver, world.teacher)
    page = TeacherSubmissionPage(driver).open(TeacherSubmissionPage.path_for(submission_id)).wait_loaded(submission_id)
    page.grade("8.5", feedback)
    page.wait_text(TeacherSubmissionPage.SAVED)

    student = world.students[0]
    student_browser = browser_factory()
    login_as(student_browser, student.email, student.password, "student")
    student_page = StudentSubmissionPage(student_browser).open(StudentSubmissionPage.path_for(submission_id))
    student_page.wait_feedback(feedback)


@pytest.mark.tc("TC_GV_07")
def test_grade_rejects_score_out_of_range(driver, world_factory):
    world = world_factory(student_count=1, activate_students=True)
    student = world.students[0]
    student_api = api_client.login(student.email, student.password)
    submitted = student_api.expect(
        "POST",
        f"/courses/{world.course_id}/lessons/{world.lesson_id}/problems/{world.problems['sum_two']['id']}/submissions",
        {"language": "python", "code": data.SUM_TWO_CORRECT},
        accepted=(202,),
    )
    submission_id = submitted["submission_id"]

    login_teacher(driver, world.teacher)
    page = TeacherSubmissionPage(driver).open(TeacherSubmissionPage.path_for(submission_id)).wait_loaded(submission_id)
    page.grade("11", data.feedback())
    page.wait_text(TeacherSubmissionPage.MSG_SCORE_RANGE)

    teacher_api = api_client.login(world.teacher.email, world.teacher.password)
    detail = teacher_api.expect("GET", f"/submissions/{submission_id}")
    assert detail["manual_score"] != 11, detail


@pytest.mark.judge
@pytest.mark.tc("TC_GV_08")
def test_gradebook_and_excel_export(driver, graded_world, download_dir):
    world, _ = graded_world
    student = world.students[0]

    login_teacher(driver, world.teacher)
    detail = TeacherCourseDetailPage(driver).open(TeacherCourseDetailPage.path_for(world.course_id))
    detail.tab("Bảng điểm")
    row = detail.grade_row(student.student_code)
    assert "10" in row.text, row.text

    detail.export_grades()
    expected = download_dir / f"bang-diem-{world.course_id}.xlsx"
    BasePage(driver).wait(config.UI_TIMEOUT).until(
        lambda d: expected.exists() and expected.stat().st_size > 0,
        f"Không thấy file tải về {expected}",
    )
    workbook = load_workbook(expected, read_only=True)
    cells = {str(cell) for sheet in workbook.worksheets for row_ in sheet.iter_rows(values_only=True) for cell in row_}
    assert student.student_code in cells


def next_term(term: str) -> str:
    """"HK1 2026-2027" -> "HK2 2026-2027"; "HK3 2026-2027" -> "HK1 2027-2028"."""
    semester, years = term.split()
    number, start = int(semester[2:]), int(years.split("-")[0])
    if number < 3:
        return f"HK{number + 1} {years}"
    return f"HK1 {start + 1}-{start + 2}"


@pytest.mark.tc("TC_GV_09")
def test_edit_course_info(driver, world_factory):
    world = world_factory(student_count=0, with_problem=False)
    subject, group = world.course_name.rsplit(" - Nhóm ", 1)
    new_name = f"{subject} - Nhóm {int(group) % 15 + 1:02d}"
    teacher_api = api_client.login(world.teacher.email, world.teacher.password)
    new_term = next_term(teacher_api.expect("GET", f"/courses/{world.course_id}")["term"])

    login_teacher(driver, world.teacher)
    detail = TeacherCourseDetailPage(driver).open(TeacherCourseDetailPage.path_for(world.course_id))
    detail.wait_text(world.course_name)
    detail.edit_course(new_name, new_term, iso(-1), iso(90))
    detail.wait_text(new_name)

    course = teacher_api.expect("GET", f"/courses/{world.course_id}")
    assert (course["course_name"], course["term"]) == (new_name, new_term), course


@pytest.mark.tc("TC_GV_10")
def test_remove_student_from_course(driver, world_factory):
    world = world_factory(student_count=2, with_problem=False)
    removed, kept = world.students

    login_teacher(driver, world.teacher)
    detail = TeacherCourseDetailPage(driver).open(TeacherCourseDetailPage.path_for(world.course_id))
    detail.remove_student(removed.full_name)
    detail.wait_no_text(removed.student_code)
    detail.wait_text(kept.student_code)

    teacher_api = api_client.login(world.teacher.email, world.teacher.password)
    roster = json.dumps(teacher_api.expect("GET", f"/courses/{world.course_id}/enrollments"), ensure_ascii=False)
    assert removed.student_code not in roster
    assert kept.student_code in roster


@pytest.mark.tc("TC_GV_11")
def test_delete_empty_session(driver, world_factory):
    world = world_factory(student_count=0, with_problem=False)

    login_teacher(driver, world.teacher)
    # Trang xem buổi học (không phải chế độ sửa ?mode=edit) mới có nút "Thao tác khác".
    session_page = TeacherSessionPage(driver).open(f"/teacher/courses/{world.course_id}/sessions/{world.lesson_id}")
    session_page.wait_text(world.lesson_name)
    session_page.delete_session()
    session_page.wait_url(rf"/teacher/courses/{world.course_id}$")

    teacher_api = api_client.login(world.teacher.email, world.teacher.password)
    course = teacher_api.expect("GET", f"/courses/{world.course_id}")
    assert all(session["id"] != world.lesson_id for session in course["sessions"]), course["sessions"]


@pytest.mark.tc("TC_GV_12")
def test_delete_course_without_submissions(driver, world_factory):
    world = world_factory(student_count=1, with_problem=True)

    login_teacher(driver, world.teacher)
    detail = TeacherCourseDetailPage(driver).open(TeacherCourseDetailPage.path_for(world.course_id))
    detail.wait_text(world.course_name)
    detail.delete_course()
    detail.wait_no_text(world.course_name)

    teacher_api = api_client.login(world.teacher.email, world.teacher.password)
    status, _ = teacher_api.call("GET", f"/courses/{world.course_id}")
    assert status == 404, "lớp học phần vẫn còn sau khi xoá"


@pytest.mark.judge
@pytest.mark.tc("TC_GV_13")
def test_pending_submissions_filters(driver, world_factory):
    world = world_factory(student_count=1, activate_students=True)
    student = world.students[0]
    student_api = api_client.login(student.email, student.password)
    problem_id = world.problems["sum_two"]["id"]
    wrong = api_client.submit_and_wait(student_api, world, problem_id, data.SUM_TWO_WRONG)
    broken = api_client.submit_and_wait(student_api, world, problem_id, data.SUM_TWO_COMPILE_ERROR)
    assert (wrong["status"], broken["status"]) == ("wrong_answer", "compile_error"), (wrong, broken)
    wrong_row = TeacherSubmissionsPage.row(wrong["submission_id"])
    broken_row = TeacherSubmissionsPage.row(broken["submission_id"])

    login_teacher(driver, world.teacher)
    page = TeacherSubmissionsPage(driver).open()
    page.find(wrong_row)
    page.find(broken_row)
    counts = {name: page.chip_count(name) for name in ("Tất cả", "Đang chờ", "Sai kết quả", "Lỗi biên dịch")}
    assert counts == {"Tất cả": 2, "Đang chờ": 0, "Sai kết quả": 1, "Lỗi biên dịch": 1}, counts

    page.filter("Sai kết quả")
    page.wait_gone(broken_row)
    assert student.full_name in page.find(wrong_row).text

    page.filter("Lỗi biên dịch")
    page.wait_gone(wrong_row)
    page.find(broken_row)
