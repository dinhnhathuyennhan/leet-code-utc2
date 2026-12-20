"""Các trang của quản trị viên: quản lý tài khoản, nhập sinh viên từ Excel, lớp hành chính."""

from __future__ import annotations

from selenium.webdriver.common.by import By

from pages.base_page import BasePage, button, in_dialog, labeled, xpath_literal

ROLE_FILTER = {"student": "student", "teacher": "teacher", "all": "all"}


class AccountsPage(BasePage):
    path = "/admin/accounts"

    PROVISION = button("Cấp tài khoản")
    DIALOG = '//*[@role="dialog"][@aria-label="Cấp phát tài khoản"]'
    RESET_DIALOG = '//*[@role="dialog"][@aria-label="Đặt lại mật khẩu"]'
    ROLE_SELECT = (By.CSS_SELECTOR, 'select[aria-label="Lọc tài khoản theo vai trò"]')
    SEARCH = (By.CSS_SELECTOR, 'input[aria-label="Tìm tài khoản trong trang hiện tại"]')
    NEXT_PAGE = button("Sau")
    TEMP_PASSWORD = (By.CSS_SELECTOR, "code")

    def wait_loaded(self) -> AccountsPage:
        self.find(self.SEARCH)
        self.wait_no_text("Đang tải danh sách tài khoản...")
        return self

    # ─── Cấp tài khoản ───────────────────────────────────────────────────────
    def provision_teacher(self, full_name: str, email: str) -> str:
        """Cấp tài khoản giảng viên; trả về mật khẩu tạm hiển thị một lần."""
        self.click(self.PROVISION)
        self.click((By.XPATH, f"{self.DIALOG}//button[normalize-space(.)='Giảng viên']"))
        self.type((By.ID, "account-name"), full_name)
        self.type((By.ID, "account-email"), email)
        self.click((By.XPATH, f"{self.DIALOG}//button[@type='submit']"))
        return self.find((By.XPATH, f"{self.DIALOG}//code")).text.strip()

    def provision_student(self, student_code: str, full_name: str, email: str, class_id: str) -> str:
        self.click(self.PROVISION)
        self.click((By.XPATH, f"{self.DIALOG}//button[normalize-space(.)='Sinh viên']"))
        self.type((By.ID, "account-student-code"), student_code)
        self.type((By.ID, "account-name"), full_name)
        self.type((By.ID, "account-email"), email)
        self.type((By.ID, "account-class"), class_id)
        self.click((By.XPATH, f"{self.DIALOG}//button[@type='submit']"))
        return self.find((By.XPATH, f"{self.DIALOG}//code")).text.strip()

    def close_dialog(self) -> None:
        self.click((By.XPATH, f"({self.DIALOG}|{self.RESET_DIALOG})//button[normalize-space(.)='Đóng']"))

    # ─── Tìm một tài khoản trong bảng ────────────────────────────────────────
    def filter_role(self, role: str) -> None:
        self.select(self.ROLE_SELECT, ROLE_FILTER[role])
        self.wait_loaded()

    def go_to_page(self, page: int) -> None:
        """Bảng phân trang 20 dòng, tìm kiếm chỉ áp dụng trong trang: bấm "Sau" tới đúng trang."""
        for current in range(1, page):
            self.click(self.NEXT_PAGE)
            self.wait_text(f"Trang {current + 1} /")
            self.wait_loaded()

    def search(self, text: str) -> None:
        self.type(self.SEARCH, text)

    def row(self, email: str):
        return self.find((By.XPATH, f"//tbody/tr[.//td[normalize-space(.)={xpath_literal(email)}]]"))

    def locate(self, email: str, role: str, page: int):
        """Lọc theo vai trò, sang đúng trang rồi tìm theo email; trả về dòng của tài khoản."""
        self.filter_role(role)
        self.go_to_page(page)
        self.search(email)
        return self.row(email)

    # ─── Thao tác trên một dòng ─────────────────────────────────────────────
    def reset_password(self, email: str) -> str:
        row = self.row(email)
        self.click(row.find_element(By.XPATH, ".//button[normalize-space(.)='Đặt lại MK']"))
        self.click((By.XPATH, f"{self.RESET_DIALOG}//button[normalize-space(.)='Xác nhận đặt lại']"))
        self.wait_toast("Đặt lại mật khẩu thành công")
        return self.find((By.XPATH, f"{self.RESET_DIALOG}//code")).text.strip()

    def lock(self, email: str, full_name: str) -> None:
        row = self.row(email)
        self.click(row.find_element(By.CSS_SELECTOR, f'button[aria-label="Khoá tài khoản {full_name}"]'))
        self.click((By.XPATH, "//*[@role='alertdialog']//button[normalize-space(.)='Xác nhận khoá']"))
        self.wait_toast(f"Đã khoá tài khoản {full_name}")

    def unlock(self, email: str, full_name: str) -> None:
        row = self.row(email)
        self.click(row.find_element(By.CSS_SELECTOR, f'button[aria-label="Mở khoá tài khoản {full_name}"]'))
        self.click((By.XPATH, "//*[@role='alertdialog']//button[normalize-space(.)='Xác nhận mở khoá']"))
        self.wait_toast(f"Đã mở khoá tài khoản {full_name}")

    def status_of(self, email: str) -> str:
        return self.row(email).text


class StudentImportPage(BasePage):
    path = "/admin/accounts/import"

    FILE_INPUT = (By.CSS_SELECTOR, 'input[type="file"][aria-label="Chọn file Excel danh sách sinh viên"]')
    UPLOAD = button("Tải lên và tạo tài khoản")

    def upload(self, file_path: str) -> None:
        self.find_present(self.FILE_INPUT).send_keys(file_path)
        self.click(self.UPLOAD)
        self.wait_toast("Đã tạo", timeout=self.timeout * 3)

    def created_row(self, student_code: str):
        return self.find((By.XPATH, f"//tr[.//*[normalize-space(.)={xpath_literal(student_code)}]]"))


class AdminClassesPage(BasePage):
    path = "/admin/classes"

    SEARCH = (By.CSS_SELECTOR, 'input[aria-label="Tìm lớp hành chính"]')

    def create_class(self, class_type: str, course_number: int, department: str) -> None:
        self.click(button("Tạo lớp hành chính"))
        self.type(in_dialog(labeled("Hệ đào tạo")), class_type)
        self.type(in_dialog(labeled("Khóa")), str(course_number))
        self.type(in_dialog(labeled("Ngành")), department)
        self.click(in_dialog(button("Tạo lớp")))
        self.wait_toast("Đã tạo lớp hành chính.")

    def search(self, text: str) -> None:
        self.type(self.SEARCH, text)

    def row(self, class_id: str):
        return self.find((By.XPATH, f"//tbody/tr[td[1][normalize-space(.)={xpath_literal(class_id)}]]"))

    def delete_class(self, class_id: str) -> None:
        row = self.row(class_id)
        self.click(row.find_element(By.XPATH, ".//button[normalize-space(.)='Xóa lớp']"))
        self.click(in_dialog(button("Xác nhận")))
        self.wait_toast("Đã xóa lớp hành chính.")


class ProblemBankPage(BasePage):
    """Ngân hàng đề (đề nguồn admin quản lý, giảng viên chép vào buổi học)."""

    path = "/admin/problem-bank"

    SEARCH = (By.CSS_SELECTOR, 'input[aria-label="Tìm bài tập nguồn"]')

    def search(self, text: str) -> None:
        self.type(self.SEARCH, text)

    def card(self, problem_id: int):
        """Thẻ của đề (article chứa link "Xem chi tiết" tới đề)."""
        return self.find((By.XPATH, f"//article[.//a[@href='/admin/problem-bank/{problem_id}']]"))

    def open_detail(self, problem_id: int) -> ProblemBankDetailPage:
        self.click(self.card(problem_id).find_element(By.XPATH, f".//a[@href='/admin/problem-bank/{problem_id}']"))
        self.wait_url(rf"/admin/problem-bank/{problem_id}$")
        return ProblemBankDetailPage(self.driver)


class ProblemBankDetailPage(BasePage):
    def delete(self) -> None:
        """Xoá đề nguồn (chỉ đề chưa gắn vào buổi học); giao diện quay về ngân hàng đề."""
        self.click(button("Xóa đề"))
        self.click(in_dialog(button("Xác nhận")))
        self.wait_toast("Đã xóa bài tập.")
        self.wait_url(r"/admin/problem-bank$")
