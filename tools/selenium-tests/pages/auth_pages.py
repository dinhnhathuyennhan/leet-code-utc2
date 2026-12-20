"""Trang đăng nhập, đổi mật khẩu và khung dashboard (đăng xuất, màn hình 403)."""

from __future__ import annotations

from selenium.webdriver.common.by import By

from pages.base_page import BasePage

HOME_BY_ROLE = {"admin": r"/admin", "teacher": r"/teacher", "student": r"/student"}


class LoginPage(BasePage):
    path = "/login"

    EMAIL = (By.CSS_SELECTOR, 'form input[type="email"]')
    # PasswordInput đổi type thành "text" khi bấm nút hiện mật khẩu; form chỉ có 1 ô mật khẩu.
    PASSWORD = (By.CSS_SELECTOR, 'form input[autocomplete="current-password"]')
    SUBMIT = (By.CSS_SELECTOR, 'form button[type="submit"]')
    FIELD_ERROR = (By.CSS_SELECTOR, "form p.text-red-500")
    LOCKED_ALERT = (By.CSS_SELECTOR, 'form [role="alert"]')

    # Thông báo (tiếng Việt) lấy từ frontend/src/lib/i18n.
    MSG_EMAIL_REQUIRED = "Vui lòng nhập Email UTC2"
    MSG_PASSWORD_REQUIRED = "Vui lòng nhập mật khẩu"
    MSG_EMAIL_DOMAIN = "Vui lòng sử dụng Email trường .utc2.edu.vn"
    MSG_ACCOUNT_LOCKED = "Tài khoản đã bị khoá"

    def login(self, email: str, password: str) -> LoginPage:
        self.find(self.EMAIL)
        if email:
            self.type(self.EMAIL, email)
        if password:
            self.type(self.PASSWORD, password)
        self.click(self.SUBMIT)
        return self

    def field_errors(self) -> list[str]:
        return [element.text for element in self.visible_elements(self.FIELD_ERROR)]

    def wait_field_error(self, text: str) -> None:
        self.wait().until(lambda d: any(text in message for message in self.field_errors()))

    def wait_home(self, role: str) -> str:
        return self.wait_url(HOME_BY_ROLE[role] + r"(/|$)")


class ChangePasswordPage(BasePage):
    path = "/change-password"

    CURRENT = (By.CSS_SELECTOR, 'form input[autocomplete="current-password"]')
    PASSWORDS = (By.CSS_SELECTOR, 'form input[type="password"]')
    SUBMIT = (By.CSS_SELECTOR, 'form button[type="submit"]')
    FIELD_ERROR = (By.CSS_SELECTOR, "form p.text-red-500")

    MSG_MISMATCH = "Mật khẩu xác nhận không trùng khớp"
    MSG_MIN = "Mật khẩu mới phải có ít nhất 8 ký tự"
    MSG_UPPER = "Cần ít nhất 1 chữ cái viết hoa"
    MSG_CURRENT_WRONG = "Mật khẩu hiện tại không chính xác"
    MSG_CHANGED = "Đổi mật khẩu thành công!"

    def wait_loaded(self) -> ChangePasswordPage:
        self.wait_url(r"/change-password")
        self.wait().until(lambda d: len(self.visible_elements(self.PASSWORDS)) == 3)
        return self

    def change(self, current: str, new: str, confirm: str | None = None) -> ChangePasswordPage:
        current_field, new_field, confirm_field = self.visible_elements(self.PASSWORDS)
        self.type(current_field, current)
        self.type(new_field, new)
        self.type(confirm_field, new if confirm is None else confirm)
        self.click(self.SUBMIT)
        return self

    def field_errors(self) -> list[str]:
        return [element.text for element in self.visible_elements(self.FIELD_ERROR)]

    def wait_field_error(self, text: str) -> None:
        self.wait().until(lambda d: any(text in message for message in self.field_errors()))


class DashboardLayout(BasePage):
    """Phần khung chung của các trang sau đăng nhập."""

    LOGOUT = (By.CSS_SELECTOR, 'button[aria-label="Đăng xuất"]')
    FORBIDDEN = (By.XPATH, "//*[@role='alert'][.//h1[normalize-space(.)='403']]")
    MSG_FORBIDDEN = "Bạn không có quyền truy cập trang này."

    def logout(self) -> None:
        self.click(self.LOGOUT)
        self.wait_url(r"/login")

    def wait_forbidden(self) -> None:
        self.find(self.FORBIDDEN)
        self.wait_text(self.MSG_FORBIDDEN)


def first_login(driver, email: str, temporary_password: str, new_password: str, role: str) -> None:
    """Đăng nhập lần đầu bằng mật khẩu tạm → bị buộc đổi mật khẩu → đổi xong vào trang chủ."""
    LoginPage(driver).open().login(email, temporary_password)
    ChangePasswordPage(driver).wait_loaded().change(temporary_password, new_password)
    LoginPage(driver).wait_home(role)


def login_as(driver, email: str, password: str, role: str) -> None:
    """Đăng nhập tài khoản đã đổi mật khẩu và chờ vào trang chủ theo vai trò."""
    page = LoginPage(driver).open()
    page.login(email, password)
    page.wait_home(role)
