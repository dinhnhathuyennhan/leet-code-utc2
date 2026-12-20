"""Đăng nhập, đổi mật khẩu, đăng xuất (use-case trong docs/use-cases-auth.md)."""

import pytest

import config
from pages.auth_pages import (
    ChangePasswordPage,
    DashboardLayout,
    LoginPage,
    login_as,
)
from pages.base_page import BasePage
from support import api_client
from support.data import NEW_PASSWORD

pytestmark = pytest.mark.auth

WRONG_PASSWORD = "SaiMatKhau@1"


@pytest.mark.smoke
@pytest.mark.tc("TC_AUTH_01")
def test_admin_login_success(driver, admin_api):
    page = LoginPage(driver).open()
    page.login(config.ADMIN_EMAIL, config.ADMIN_PASSWORD)
    page.wait_home("admin")
    assert "/login" not in driver.current_url


@pytest.mark.tc("TC_AUTH_02")
def test_login_wrong_password(driver, new_student):
    page = LoginPage(driver).open()
    page.login(new_student.email, WRONG_PASSWORD)
    page.wait_field_error("Email hoặc mật khẩu không đúng")
    assert driver.current_url.endswith("/login")


@pytest.mark.tc("TC_AUTH_03")
def test_login_empty_fields(driver):
    page = LoginPage(driver).open()
    page.login("", "")
    page.wait_field_error(LoginPage.MSG_EMAIL_REQUIRED)
    assert LoginPage.MSG_PASSWORD_REQUIRED in page.field_errors()
    assert driver.current_url.endswith("/login")


@pytest.mark.tc("TC_AUTH_04")
def test_login_email_outside_school_domain(driver):
    page = LoginPage(driver).open()
    page.login("abc@gmail.com", "Abc@12345")
    page.wait_field_error(LoginPage.MSG_EMAIL_DOMAIN)
    assert driver.current_url.endswith("/login")


@pytest.mark.smoke
@pytest.mark.tc("TC_AUTH_05")
def test_first_login_forces_password_change(driver, new_student):
    LoginPage(driver).open().login(new_student.email, new_student.temporary_password)
    ChangePasswordPage(driver).wait_loaded()

    # Chưa đổi mật khẩu thì mở trang khác vẫn bị đưa về trang đổi mật khẩu.
    BasePage(driver).open("/student/classes")
    ChangePasswordPage(driver).wait_loaded()


@pytest.mark.tc("TC_AUTH_06")
def test_change_password_confirmation_mismatch(driver, new_student):
    LoginPage(driver).open().login(new_student.email, new_student.temporary_password)
    page = ChangePasswordPage(driver).wait_loaded()
    page.change(new_student.temporary_password, NEW_PASSWORD, "E2eNew@2027")
    page.wait_field_error(ChangePasswordPage.MSG_MISMATCH)
    assert "/change-password" in driver.current_url


@pytest.mark.tc("TC_AUTH_07")
def test_change_password_too_weak(driver, new_student):
    LoginPage(driver).open().login(new_student.email, new_student.temporary_password)
    page = ChangePasswordPage(driver).wait_loaded()
    page.change(new_student.temporary_password, "abc")
    page.wait_field_error(ChangePasswordPage.MSG_MIN)
    assert "/change-password" in driver.current_url


@pytest.mark.tc("TC_AUTH_08")
def test_change_password_wrong_current(driver, new_student):
    LoginPage(driver).open().login(new_student.email, new_student.temporary_password)
    page = ChangePasswordPage(driver).wait_loaded()
    page.change(WRONG_PASSWORD, NEW_PASSWORD)
    page.wait_field_error(ChangePasswordPage.MSG_CURRENT_WRONG)
    assert "/change-password" in driver.current_url


@pytest.mark.smoke
@pytest.mark.tc("TC_AUTH_09")
def test_change_password_then_login_with_new_password(driver, new_student):
    LoginPage(driver).open().login(new_student.email, new_student.temporary_password)
    page = ChangePasswordPage(driver).wait_loaded()
    page.change(new_student.temporary_password, NEW_PASSWORD)
    page.wait_toast(ChangePasswordPage.MSG_CHANGED)
    LoginPage(driver).wait_home("student")

    DashboardLayout(driver).logout()
    login_as(driver, new_student.email, NEW_PASSWORD, "student")

    status, _ = api_client.ApiClient().call(
        "POST", "/auth/login", json={"email": new_student.email, "password": new_student.temporary_password}
    )
    assert status == 401, "mật khẩu tạm vẫn đăng nhập được sau khi đã đổi"


@pytest.mark.tc("TC_AUTH_10")
def test_logout_then_protected_page_redirects_to_login(driver, active_student):
    login_as(driver, active_student.email, active_student.password, "student")
    DashboardLayout(driver).logout()

    BasePage(driver).open("/student/classes").wait_url(r"/login$")


@pytest.mark.tc("TC_AUTH_11")
def test_locked_account_cannot_login(driver, admin_api, active_student):
    admin_api.expect("POST", f"/users/{active_student.user_id}/lock")

    page = LoginPage(driver).open()
    page.login(active_student.email, active_student.password)
    page.find(LoginPage.LOCKED_ALERT)
    page.wait_text(LoginPage.MSG_ACCOUNT_LOCKED)
    assert driver.current_url.endswith("/login")


@pytest.mark.tc("TC_AUTH_12")
def test_too_many_failed_logins_are_blocked(driver, active_student):
    page = LoginPage(driver).open()
    # Mặc định LOGIN_MAX_FAILED_ATTEMPTS = 5: lần sai thứ 5 đặt mốc chặn.
    for _ in range(5):
        page.login(active_student.email, WRONG_PASSWORD)
        # Form xoá ô mật khẩu khi nhận phản hồi lỗi: dấu hiệu lần thử này đã xong.
        page.wait().until(lambda d: page.find(LoginPage.PASSWORD).get_attribute("value") == "")
        page.wait().until(lambda d: page.find(LoginPage.SUBMIT).is_enabled())

    # Bị chặn kể cả khi nhập đúng mật khẩu.
    page.login(active_student.email, active_student.password)
    page.wait_field_error("Bạn đã đăng nhập sai quá nhiều lần")
    assert driver.current_url.endswith("/login")
