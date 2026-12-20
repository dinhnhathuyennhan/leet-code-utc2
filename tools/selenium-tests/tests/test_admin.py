"""Chức năng của quản trị viên: cấp tài khoản, đặt lại mật khẩu, khoá/mở khoá, import Excel,
lớp hành chính, ngân hàng đề."""

import base64
import json

import pytest
from selenium.webdriver.common.by import By

import config
from pages.admin.admin_pages import (
    AccountsPage,
    AdminClassesPage,
    ProblemBankDetailPage,
    ProblemBankPage,
    StudentImportPage,
)
from pages.auth_pages import LoginPage, login_as
from pages.base_page import BasePage
from support import api_client, data, ledger
from support.excel_builder import build_class_list

pytestmark = pytest.mark.admin

TEACHER_ROLE, STUDENT_ROLE = 2, 3


@pytest.fixture()
def admin_ui(driver, admin_api):
    login_as(driver, config.ADMIN_EMAIL, config.ADMIN_PASSWORD, "admin")
    return AccountsPage(driver).open().wait_loaded()


def login_status(email: str, password: str) -> int:
    status, _ = api_client.ApiClient().call("POST", "/auth/login", json={"email": email, "password": password})
    return status


def must_change_password(email: str, password: str) -> bool:
    """Đăng nhập qua API được và access token mang cờ bắt buộc đổi mật khẩu (claim ``mcp``)."""
    body = api_client.ApiClient().expect("POST", "/auth/login", {"email": email, "password": password})
    payload = body["access_token"].split(".")[1]
    claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    return bool(claims.get("mcp"))


@pytest.mark.smoke
@pytest.mark.tc("TC_AD_01")
def test_provision_teacher_account(admin_ui):
    person = data.random_person()
    email = data.teacher_email(person)
    ledger.record("user", email, person.full_name)

    temporary = admin_ui.provision_teacher(person.full_name, email)
    assert temporary == email, "mật khẩu tạm của giảng viên phải là email"
    admin_ui.close_dialog()

    assert must_change_password(email, temporary) is True


@pytest.mark.tc("TC_AD_02")
def test_provision_student_account(admin_ui):
    person = data.random_person()
    code = data.new_student_code()
    email = data.student_email(code)
    ledger.record("user", email, person.full_name)

    temporary = admin_ui.provision_student(code, person.full_name, email, data.CLASS_ID)
    assert temporary == code, "mật khẩu tạm của sinh viên phải là MSSV"
    admin_ui.close_dialog()

    assert must_change_password(email, code) is True


@pytest.mark.tc("TC_AD_03")
def test_provision_rejects_email_outside_school_domain(admin_ui):
    person = data.random_person()
    email = data.personal_gmail(person)
    admin_ui.click(AccountsPage.PROVISION)
    admin_ui.click((By.XPATH, f"{AccountsPage.DIALOG}//button[normalize-space(.)='Giảng viên']"))
    admin_ui.type((By.ID, "account-name"), person.full_name)
    admin_ui.type((By.ID, "account-email"), email)
    admin_ui.click((By.XPATH, f"{AccountsPage.DIALOG}//button[@type='submit']"))

    admin_ui.find((By.ID, "account-email-error"))
    admin_ui.wait_text("Email phải có đuôi @st.utc2.edu.vn.")
    assert login_status(email, email) in (401, 422), "tài khoản email sai tên miền không được tạo"


@pytest.mark.tc("TC_AD_04")
def test_reset_password(admin_ui, admin_api, active_student):
    _, page = api_client.find_user(admin_api, active_student.email, STUDENT_ROLE)
    admin_ui.locate(active_student.email, "student", page)

    temporary = admin_ui.reset_password(active_student.email)
    assert temporary, "không hiện mật khẩu tạm mới"
    admin_ui.close_dialog()

    assert login_status(active_student.email, active_student.password) == 401, "mật khẩu cũ vẫn dùng được"
    assert must_change_password(active_student.email, temporary) is True


@pytest.mark.tc("TC_AD_05")
def test_lock_account_revokes_open_session(admin_ui, admin_api, browser_factory, active_student):
    student_browser = browser_factory()
    login_as(student_browser, active_student.email, active_student.password, "student")

    _, page = api_client.find_user(admin_api, active_student.email, STUDENT_ROLE)
    admin_ui.locate(active_student.email, "student", page)
    admin_ui.lock(active_student.email, active_student.full_name)
    admin_ui.wait().until(lambda d: "Đã khoá" in admin_ui.status_of(active_student.email))

    # Phiên đang mở của sinh viên bị thu hồi: tải lại trang thì bị đưa về đăng nhập.
    student_page = BasePage(student_browser).open("/student/classes")
    student_page.wait_url(r"/login$")
    student_page.wait_text(LoginPage.MSG_ACCOUNT_LOCKED)
    assert login_status(active_student.email, active_student.password) == 403


@pytest.mark.tc("TC_AD_06")
def test_import_students_from_excel(admin_ui, download_dir):
    students = []
    for _ in range(2):
        person, code = data.random_person(), data.new_student_code()
        ledger.record("user", data.student_email(code), person.full_name)
        students.append((code, person.ho_dem, person.ten, data.CLASS_ID))
    file_path = build_class_list(download_dir / "ds-lop-hoc-phan.xlsx", students)

    page = StudentImportPage(admin_ui.driver).open()
    page.upload(str(file_path.resolve()))
    page.wait_text("Đã tạo 2 tài khoản")
    for code, *_ in students:
        page.created_row(code)

    first_code = students[0][0]
    assert must_change_password(data.student_email(first_code), first_code) is True


@pytest.mark.tc("TC_AD_07")
def test_create_and_delete_administrative_class(admin_ui):
    class_type, course_number, department = data.new_administrative_class()
    class_id = f"{class_type}.{course_number}.{department}"
    ledger.record("class", class_id)

    page = AdminClassesPage(admin_ui.driver).open()
    page.create_class(class_type, course_number, department)
    page.search(class_id)
    page.row(class_id)

    page.delete_class(class_id)
    page.wait_gone((By.XPATH, f"//tbody/tr[td[1][normalize-space(.)='{class_id}']]"))


@pytest.mark.tc("TC_AD_08")
def test_filter_by_role_and_search(admin_ui, admin_api, active_teacher):
    _, page = api_client.find_user(admin_api, active_teacher.email, TEACHER_ROLE)
    row = admin_ui.locate(active_teacher.email, "teacher", page)

    rows = admin_ui.visible_elements((By.XPATH, "//tbody/tr[td]"))
    assert len(rows) == 1, [item.text for item in rows]
    assert "Giảng viên" in row.text
    assert active_teacher.full_name in row.text


@pytest.mark.tc("TC_AD_09")
def test_unlock_account(admin_ui, admin_api, active_student):
    admin_api.expect("POST", f"/users/{active_student.user_id}/lock")
    assert login_status(active_student.email, active_student.password) == 403

    _, page = api_client.find_user(admin_api, active_student.email, STUDENT_ROLE)
    admin_ui.locate(active_student.email, "student", page)
    admin_ui.unlock(active_student.email, active_student.full_name)
    admin_ui.wait().until(lambda d: "Đã khoá" not in admin_ui.status_of(active_student.email))

    assert login_status(active_student.email, active_student.password) == 200


@pytest.fixture()
def bank_problem(admin_api) -> dict:
    """Đề nguồn "Kiểm tra số nguyên tố" mới trong ngân hàng đề (chưa gắn vào buổi học nào)."""
    spec = data.prime_problem()
    created = api_client.create_bank_problem(admin_api, spec)
    return {"id": created["id"], "title": spec["title"], "report": spec["report"], "description": spec["description"]}


@pytest.mark.tc("TC_AD_10")
def test_problem_bank_search_and_detail(admin_ui, bank_problem):
    page = ProblemBankPage(admin_ui.driver).open()
    page.search(bank_problem["report"])
    card = page.card(bank_problem["id"])
    assert bank_problem["report"] in card.text and bank_problem["title"] in card.text, card.text

    detail = page.open_detail(bank_problem["id"])
    detail.wait_text(bank_problem["title"])
    detail.wait_text(bank_problem["description"].split("\n")[0])


@pytest.mark.tc("TC_AD_11")
def test_problem_bank_delete(admin_ui, admin_api, bank_problem):
    detail = ProblemBankDetailPage(admin_ui.driver).open(f"/admin/problem-bank/{bank_problem['id']}")
    detail.wait_text(bank_problem["title"])
    detail.delete()

    status, _ = admin_api.call("GET", f"/problems/{bank_problem['id']}")
    assert status == 404, "đề nguồn vẫn còn sau khi xoá"
