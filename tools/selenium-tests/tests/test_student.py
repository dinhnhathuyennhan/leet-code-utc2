"""Chức năng của sinh viên: tổng quan, xem lớp, xem đề, chạy thử, nộp bài (nhiều ngôn ngữ), lịch sử.

Cả module dùng chung một lớp học phần (dựng một lần qua API) có 2 bài trong buổi 1: "Tổng hai
số nguyên" và "Kiểm tra số nguyên tố"; mỗi test dùng một sinh viên riêng nên kết quả nộp bài
không ảnh hưởng nhau.
"""

import pytest

import config
from pages.auth_pages import login_as
from pages.student.student_pages import (
    STATUS_TEXT,
    AssignmentPage,
    HistoryPage,
    StudentAssignmentsPage,
    StudentClassesPage,
    StudentDashboardPage,
)
from support import api_client, data

pytestmark = pytest.mark.student

STUDENTS = 13  # mỗi test một sinh viên riêng


@pytest.fixture(scope="module")
def world(admin_api) -> api_client.World:
    world = api_client.build_world(admin_api, student_count=STUDENTS, activate_students=True)
    teacher = api_client.login(world.teacher.email, world.teacher.password)
    world.problems["prime"] = api_client.create_problem(teacher, world.course_id, world.lesson_id, data.prime_problem())
    return world


@pytest.fixture(scope="module")
def student_pool(world):
    return iter(world.students)


@pytest.fixture()
def student(student_pool) -> api_client.Account:
    """Sinh viên riêng cho từng test (đã đổi mật khẩu)."""
    return next(student_pool)


def open_problem(driver, world, student) -> AssignmentPage:
    login_as(driver, student.email, student.password, "student")
    problem = world.problems["sum_two"]
    return AssignmentPage(driver).open(AssignmentPage.path_for(world.course_id, problem["id"])).wait_loaded()


def submit_on_page(page: AssignmentPage, student, problem_id: int, code: str) -> dict:
    """Nộp bài trên giao diện; lấy kết quả cuối của ĐÚNG lần nộp này qua API để đối chiếu."""
    student_api = api_client.login(student.email, student.password)
    before = api_client.latest_submission_id(student_api, problem_id)

    page.set_code(code)
    page.submit(timeout=config.JUDGE_TIMEOUT)

    page.wait(config.JUDGE_TIMEOUT).until(
        lambda d: (api_client.latest_submission_id(student_api, problem_id) or 0) > (before or 0)
    )
    submission_id = api_client.latest_submission_id(student_api, problem_id)
    return api_client.wait_for_result(student_api, submission_id)


@pytest.mark.smoke
@pytest.mark.tc("TC_SV_01")
def test_student_sees_enrolled_course_and_problems(driver, world, student):
    login_as(driver, student.email, student.password, "student")
    classes = StudentClassesPage(driver).open()
    classes.wait_text(world.course_name)

    detail = classes.open_course(world.course_id)
    detail.wait_text(world.problems["sum_two"]["title"])


@pytest.mark.tc("TC_SV_02")
def test_student_opens_problem_statement(driver, world, student):
    login_as(driver, student.email, student.password, "student")
    detail = StudentClassesPage(driver).open().open_course(world.course_id)
    page = detail.open_problem(world.course_id, world.problems["sum_two"]["id"])

    page.wait_text("Viết hàm sum_two(a, b) trả về tổng a + b.")
    page.wait_text(AssignmentPage.SAMPLE_HEADING)
    page.wait().until(lambda d: "def sum_two" in page.code())


@pytest.mark.judge
@pytest.mark.tc("TC_SV_03")
def test_run_sample_testcases(driver, world, student):
    page = open_problem(driver, world, student)
    page.set_code(data.SUM_TWO_CORRECT)
    page.run_samples()
    page.wait_text("3/3")

    student_api = api_client.login(student.email, student.password)
    assert api_client.latest_submission_id(student_api, world.problems["sum_two"]["id"]) is None, \
        "Chạy thử không được tạo bài nộp"


@pytest.mark.judge
@pytest.mark.tc("TC_SV_04")
def test_submit_wrong_answer(driver, world, student):
    page = open_problem(driver, world, student)
    result = submit_on_page(page, student, world.problems["sum_two"]["id"], data.SUM_TWO_WRONG)

    assert result["status"] == "wrong_answer", result
    text = page.wait_result(STATUS_TEXT["wrong_answer"])
    assert "10/10" not in text


@pytest.mark.judge
@pytest.mark.tc("TC_SV_05")
def test_submit_compile_error(driver, world, student):
    page = open_problem(driver, world, student)
    result = submit_on_page(page, student, world.problems["sum_two"]["id"], data.SUM_TWO_COMPILE_ERROR)

    assert result["status"] == "compile_error", result
    page.wait_result(STATUS_TEXT["compile_error"])


@pytest.mark.judge
@pytest.mark.smoke
@pytest.mark.tc("TC_SV_06")
def test_submit_accepted(driver, world, student):
    page = open_problem(driver, world, student)
    result = submit_on_page(page, student, world.problems["sum_two"]["id"], data.SUM_TWO_CORRECT)

    assert result["status"] == "accepted", result
    page.wait_result(STATUS_TEXT["accepted"], passed="10/10")


@pytest.mark.judge
@pytest.mark.tc("TC_SV_07")
def test_history_lists_submissions_with_status(driver, world, student):
    problem = world.problems["sum_two"]
    student_api = api_client.login(student.email, student.password)
    wrong = api_client.submit_and_wait(student_api, world, problem["id"], data.SUM_TWO_WRONG)
    accepted = api_client.submit_and_wait(student_api, world, problem["id"], data.SUM_TWO_CORRECT)

    login_as(driver, student.email, student.password, "student")
    history = HistoryPage(driver).open()
    history.wait().until(lambda d: len(history.rows_for(problem["title"])) == 2)
    assert STATUS_TEXT["wrong_answer"] in history.row(wrong["submission_id"]).text
    assert STATUS_TEXT["accepted"] in history.row(accepted["submission_id"]).text


LANGUAGE_CASES = [
    pytest.param("cpp", marks=pytest.mark.tc("TC_SV_08"), id="cpp"),
    pytest.param("java", marks=pytest.mark.tc("TC_SV_09"), id="java"),
    pytest.param("javascript", marks=pytest.mark.tc("TC_SV_10"), id="javascript"),
    pytest.param("c", marks=pytest.mark.tc("TC_SV_11"), id="c"),
]


@pytest.mark.judge
@pytest.mark.parametrize("language", LANGUAGE_CASES)
def test_submit_accepted_in_other_languages(driver, world, student, language):
    page = open_problem(driver, world, student)
    page.select_language(language)
    result = submit_on_page(page, student, world.problems["sum_two"]["id"], data.SUM_TWO_SOLUTIONS[language])

    assert result["status"] == "accepted", result
    page.wait_result(STATUS_TEXT["accepted"], passed="10/10")
    student_api = api_client.login(student.email, student.password)
    detail = student_api.expect("GET", f"/submissions/mine/{result['submission_id']}")
    assert detail["language"] == language, detail


@pytest.mark.tc("TC_SV_12")
def test_dashboard_shows_stats_and_enrolled_course(driver, world, student):
    login_as(driver, student.email, student.password, "student")
    dashboard = StudentDashboardPage(driver).open()
    dashboard.wait_stat(StudentDashboardPage.ENROLLED, "1")
    dashboard.wait_stat(StudentDashboardPage.COMPLETED, f"0/{len(world.problems)}")

    dashboard.search(world.course_id)
    card = dashboard.course_card(world.course_id)
    assert world.course_name in card.text, card.text
    dashboard.click(card)
    dashboard.wait_url(rf"/student/classes/{world.course_id}$")


@pytest.mark.tc("TC_SV_13")
def test_assignments_list_and_search(driver, world, student):
    sum_two = StudentAssignmentsPage.card(world.course_id, world.problems["sum_two"]["id"])
    prime = StudentAssignmentsPage.card(world.course_id, world.problems["prime"]["id"])

    login_as(driver, student.email, student.password, "student")
    page = StudentAssignmentsPage(driver).open()
    assert data.SUM_TWO_TITLE in page.find(sum_two).text
    assert data.PRIME_TITLE in page.find(prime).text

    page.search("nguyên tố")
    page.wait_gone(sum_two)
    page.find(prime)

    page.search("quy hoạch động")
    page.wait_text(StudentAssignmentsPage.NO_MATCH)
    page.wait_gone(prime)


@pytest.mark.tc("TC_SV_14")
def test_cannot_submit_after_deadline(driver, world_factory):
    expired = world_factory(student_count=1, activate_students=True)
    teacher = api_client.login(expired.teacher.email, expired.teacher.password)
    api_client.move_lesson(teacher, expired.course_id, expired.lesson_id, start_days=-8, end_days=-1)
    student = expired.students[0]
    problem_id = expired.problems["sum_two"]["id"]

    page = open_problem(driver, expired, student)
    page.set_code(data.SUM_TWO_CORRECT)
    page.click(AssignmentPage.SUBMIT)
    page.wait_toast("Bài tập đã hết hạn nộp")

    student_api = api_client.login(student.email, student.password)
    assert api_client.latest_submission_id(student_api, problem_id) is None, "bài nộp sau hạn vẫn được tạo"
