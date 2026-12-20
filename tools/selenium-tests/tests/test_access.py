"""Phân quyền truy cập theo vai trò (route-guard của frontend + kiểm tra quyền ở backend)."""

import pytest
from selenium.webdriver.common.by import By

from pages.auth_pages import DashboardLayout, login_as
from pages.base_page import BasePage
from pages.student.student_pages import StudentSubmissionPage
from support import api_client, data

pytestmark = pytest.mark.access


@pytest.mark.smoke
@pytest.mark.tc("TC_ACC_01")
def test_anonymous_is_redirected_to_login(driver):
    page = BasePage(driver)
    for path in ("/student/classes", "/teacher/courses", "/admin/accounts"):
        page.open(path)
        page.wait_url(r"/login$")


@pytest.mark.tc("TC_ACC_02")
def test_student_cannot_open_admin_or_teacher_pages(driver, active_student):
    login_as(driver, active_student.email, active_student.password, "student")
    layout = DashboardLayout(driver)
    for path in ("/admin/accounts", "/teacher/courses"):
        layout.open(path)
        layout.wait_forbidden()


@pytest.mark.tc("TC_ACC_03")
def test_teacher_cannot_open_admin_or_student_pages(driver, active_teacher):
    login_as(driver, active_teacher.email, active_teacher.password, "teacher")
    layout = DashboardLayout(driver)
    for path in ("/admin/accounts", "/student/classes"):
        layout.open(path)
        layout.wait_forbidden()


@pytest.mark.tc("TC_ACC_04")
def test_student_cannot_view_other_students_submission(driver, world_factory):
    world = world_factory(student_count=2, activate_students=True)
    owner, other = world.students
    problem = world.problems["sum_two"]

    # Sinh viên A nộp bài (không cần chờ chấm: chỉ cần bài nộp tồn tại).
    owner_api = api_client.login(owner.email, owner.password)
    secret = "def sum_two(a, b):\n    # BI_MAT_CUA_SINH_VIEN_A\n    return a + b\n"
    submitted = owner_api.expect(
        "POST",
        f"/courses/{world.course_id}/lessons/{world.lesson_id}/problems/{problem['id']}/submissions",
        {"language": "python", "code": secret},
        accepted=(202,),
    )

    login_as(driver, other.email, data.NEW_PASSWORD, "student")
    page = StudentSubmissionPage(driver).open(StudentSubmissionPage.path_for(submitted["submission_id"]))
    page.find((By.CSS_SELECTOR, '[role="alert"]'))
    assert "BI_MAT_CUA_SINH_VIEN_A" not in page.page_text()
