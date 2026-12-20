"""Các trang của giảng viên: lớp học phần, sinh viên, buổi học, bài tập, bảng điểm, chấm bài."""

from __future__ import annotations

from selenium.webdriver.common.by import By

from pages.base_page import (
    BasePage,
    button,
    in_alert,
    in_dialog,
    labeled,
    link,
    xpath_literal,
)


class TeacherCoursesPage(BasePage):
    path = "/teacher/courses"

    CREATE = button("Tạo khóa học")
    MSG_CREATED = "Đã tạo khóa học."

    def create_course(self, course_id: str, name: str, term: str, start: str, end: str) -> None:
        """Tạo lớp học phần qua hộp thoại "Tạo khóa học mới" (ngày dạng YYYY-MM-DD)."""
        self.submit_course_form(course_id, name, term, start, end)
        self.wait_toast(self.MSG_CREATED)

    def submit_course_form(self, course_id: str, name: str, term: str, start: str, end: str) -> None:
        """Mở hộp thoại, điền form và bấm "Tạo khóa học" (không chờ kết quả)."""
        self.click(self.CREATE)
        self.find(in_dialog((By.XPATH, "//*[normalize-space(text())='Tạo khóa học mới']")))
        self.type(in_dialog(labeled("Mã khóa học")), course_id)
        self.type(in_dialog(labeled("Tên khóa học")), name)
        self.type(in_dialog(labeled("Học kỳ / năm học")), term)
        self.set_value(in_dialog(labeled("Ngày bắt đầu")), start)
        self.set_value(in_dialog(labeled("Ngày kết thúc")), end)
        self.click(in_dialog(button("Tạo khóa học")))

    def open_course(self, course_id: str) -> TeacherCourseDetailPage:
        self.click(link(f"/teacher/courses/{course_id}"))
        self.wait_url(rf"/teacher/courses/{course_id}$")
        return TeacherCourseDetailPage(self.driver)


class TeacherCourseDetailPage(BasePage):
    @staticmethod
    def path_for(course_id: str) -> str:
        return f"/teacher/courses/{course_id}"

    def tab(self, name: str) -> None:
        """Chuyển tab: "Buổi học", "Sinh viên", "Bảng điểm"."""
        self.click((By.XPATH, f"//*[@role='tab'][normalize-space(.)={xpath_literal(name)}]"))

    # ─── Thông tin lớp ───────────────────────────────────────────────────────
    def edit_course(self, name: str, term: str, start: str, end: str) -> None:
        """Sửa lớp qua hộp thoại "Chỉnh sửa lớp học phần" (ngày dạng YYYY-MM-DD)."""
        self.click(button("Chỉnh sửa lớp"))
        self.find(in_dialog((By.XPATH, "//*[normalize-space(text())='Chỉnh sửa lớp học phần']")))
        self.type(in_dialog(labeled("Tên khóa học")), name)
        self.type(in_dialog(labeled("Học kỳ / năm học")), term)
        self.set_value(in_dialog(labeled("Ngày bắt đầu")), start)
        self.set_value(in_dialog(labeled("Ngày kết thúc")), end)
        self.click(in_dialog(button("Lưu thay đổi")))
        self.wait_toast("Đã cập nhật khóa học.")

    def delete_course(self) -> None:
        """Xoá lớp (chỉ được khi lớp chưa có bài nộp); giao diện quay về danh sách lớp."""
        self.click(button("Xoá lớp"))
        self.click(in_alert(button("Xoá lớp")))
        self.wait_toast("Đã xoá lớp học phần.")
        self.wait_url(r"/teacher/courses$")

    # ─── Tab Sinh viên ───────────────────────────────────────────────────────
    def remove_student(self, full_name: str) -> None:
        self.tab("Sinh viên")
        self.click((By.CSS_SELECTOR, f'button[aria-label="Xoá {full_name} khỏi lớp"]'))
        self.click((By.XPATH, "//*[@role='dialog' or @role='alertdialog']//button[normalize-space(.)='Xác nhận xóa']"))
        self.wait_toast("Đã xóa sinh viên.")

    def add_student_by_code(self, student_code: str) -> None:
        self.tab("Sinh viên")
        self.click(button("Thêm sinh viên"))
        self.click(in_dialog(button("Nhập MSSV")))
        self.type((By.CSS_SELECTOR, '[role="dialog"] input[aria-label="MSSV sinh viên"]'), student_code)
        self.click(in_dialog(button("Thêm")))
        self.wait_toast("Đã thêm")

    # ─── Tab Buổi học ────────────────────────────────────────────────────────
    def create_session(self, title: str, start: str, end: str) -> None:
        """Tạo buổi học qua hộp thoại "Tạo buổi học mới" (ngày dạng YYYY-MM-DD)."""
        self.click(button("Tạo buổi học"))
        self.find(in_dialog((By.XPATH, "//*[normalize-space(text())='Tạo buổi học mới']")))
        self.type(in_dialog(labeled("Tiêu đề buổi học")), title)
        self.set_value(in_dialog(labeled("Thời gian mở")), start)
        self.set_value(in_dialog(labeled("Hạn nộp bài")), end)
        self.click(in_dialog(button("Công bố buổi học")))
        self.wait_toast("Đã tạo buổi học.")

    # ─── Tab Bảng điểm ───────────────────────────────────────────────────────
    def grade_row(self, student_code: str):
        """Dòng của sinh viên trong bảng điểm."""
        return self.find((By.XPATH, f"//tr[.//*[contains(normalize-space(.), {xpath_literal(student_code)})]]"))

    def export_grades(self) -> None:
        self.click(button("Xuất bảng điểm"))
        self.wait_toast("Đã tải bảng điểm Excel.")


class TeacherSessionPage(BasePage):
    """Trang chỉnh sửa buổi học (``?mode=edit``): danh sách bài và tạo bài mới."""

    @staticmethod
    def path_for(course_id: str, session_id: int) -> str:
        return f"/teacher/courses/{course_id}/sessions/{session_id}?mode=edit"

    def delete_session(self) -> None:
        """Xoá buổi (chỉ được khi buổi chưa có bài); giao diện quay về trang lớp."""
        self.click((By.CSS_SELECTOR, 'button[aria-label="Thao tác khác"]'))
        self.click((By.XPATH, "//*[@role='menuitem'][normalize-space(.)='Xóa buổi học']"))
        self.find(in_alert((By.XPATH, "//*[normalize-space(text())='Xóa buổi học này?']")))
        self.click(in_alert(button("Xóa buổi học")))

    def open_new_problem(self) -> ProblemEditor:
        self.click(button("Thêm bài tập mới"))
        self.find((By.XPATH, "//h2[normalize-space(text())='Thêm bài tập mới']"))
        return ProblemEditor(self.driver)


class ProblemEditor(BasePage):
    """Form soạn bài (AdminProblemEditor) trong cửa sổ "Thêm bài tập mới"."""

    FORM = "//form[.//button[@type='submit']][.//*[contains(normalize-space(.), 'Nội dung đề bài')]]"

    def _in_form(self, xpath: str):
        return By.XPATH, self.FORM + xpath

    def fill(self, title: str, description: str, constraints: str, testcases: list[tuple[str, str]],
             samples: int = 3) -> None:
        """Điền đề bài với chữ ký mặc định ``solve(nums: int[]) -> int``.

        ``testcases``: danh sách (input JSON, output JSON). Form có sẵn 1 test (là test mẫu);
        bấm "Thêm test" cho đủ số lượng rồi điền từng ô, đánh dấu ``samples`` test đầu là mẫu.
        """
        self.type(self._in_form("//label[contains(normalize-space(.), 'Tên bài tập')]//input"), title)
        self.set_value(self._in_form("//label[contains(normalize-space(.), 'Nội dung đề bài')]//textarea"), description)
        self.set_value(self._in_form("//label[contains(normalize-space(.), 'Ràng buộc')]//textarea"), constraints)

        add_test = self._in_form("//button[normalize-space(.)='Thêm test']")
        blocks = self._in_form("//div[span[starts-with(normalize-space(.), 'Test #')]]/..")
        while len(self.visible_elements(blocks)) < len(testcases):
            count = len(self.visible_elements(blocks))
            self.click(add_test)
            self.wait().until(lambda d, c=count: len(self.visible_elements(blocks)) > c)

        for index, (input_json, output_json) in enumerate(testcases):
            block = self.visible_elements(blocks)[index]
            areas = block.find_elements(By.TAG_NAME, "textarea")
            self.set_value(areas[0], input_json)
            self.set_value(areas[1], output_json)
            checkbox = block.find_element(By.CSS_SELECTOR, 'input[type="checkbox"]')
            if checkbox.is_selected() != (index < samples):
                self.click(checkbox)

    def counter_text(self) -> str:
        """Dòng đếm "10/10–50 tổng cộng · 3/3 mẫu tối thiểu · 7/5 hidden tối thiểu"."""
        return self.find(self._in_form("//p[contains(normalize-space(.), 'mẫu tối thiểu')]")).text

    def save(self) -> None:
        self.click(self._in_form("//button[@type='submit']"))
        self.wait_toast("Đã tạo bài tập mới.", timeout=self.timeout * 2)


class TeacherSubmissionPage(BasePage):
    """Trang chấm bài & xử lý khiếu nại của một bài nộp."""

    SCORE = (By.CSS_SELECTOR, 'input[type="number"][max="10"]')
    FEEDBACK = (By.XPATH, "//textarea[@placeholder='Nhập nhận xét gửi cho sinh viên...']")
    SAVE = button("Lưu nhận xét")
    SAVED = "Đã lưu nhận xét"
    ERROR = (By.CSS_SELECTOR, 'p[role="alert"]')
    MSG_SCORE_RANGE = "Điểm phải nằm trong khoảng 0 đến 10."

    @staticmethod
    def path_for(submission_id: int) -> str:
        return f"/teacher/submissions/{submission_id}"

    def wait_loaded(self, submission_id: int) -> TeacherSubmissionPage:
        self.wait_text(f"#{submission_id}")
        self.find(self.SCORE)
        return self

    def grade(self, score: str, feedback: str) -> None:
        self.type(self.SCORE, score)
        self.type(self.FEEDBACK, feedback)
        self.click(self.SAVE)

    def error_text(self) -> str:
        return self.find(self.ERROR).text


class TeacherSubmissionsPage(BasePage):
    """Danh sách bài nộp cần xử lý (đang chờ, sai kết quả, lỗi biên dịch chưa chấm tay)."""

    path = "/teacher/submissions"

    SEARCH = (By.CSS_SELECTOR, 'input[aria-label="Tìm bài nộp"]')
    CHIPS = "//*[@role='group'][@aria-label='Lọc bài nộp']"

    def chip(self, name: str):
        """Nút lọc, vd "Sai kết quả"; chữ trên nút kèm số đếm: "Sai kết quả (1)"."""
        return self.find((By.XPATH, f"{self.CHIPS}//button[starts-with(normalize-space(.), {xpath_literal(name + ' (')})]"))

    def chip_count(self, name: str) -> int:
        return int(self.chip(name).text.strip().rsplit("(", 1)[1].rstrip(")"))

    def filter(self, name: str) -> None:
        self.click(self.chip(name))
        self.wait().until(lambda d: self.chip(name).get_attribute("aria-pressed") == "true")

    @staticmethod
    def row(submission_id: int):
        """Dòng của bài nộp (link xử lý có dạng /teacher/submissions/<id>?returnTo=...)."""
        href = f"/teacher/submissions/{submission_id}"
        return By.XPATH, f"//tr[.//a[@href='{href}' or starts-with(@href, '{href}?')]]"
