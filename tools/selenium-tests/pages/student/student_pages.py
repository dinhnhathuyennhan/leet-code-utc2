"""Các trang của sinh viên: danh sách lớp, chi tiết lớp, làm bài, lịch sử nộp bài, kết quả."""

from __future__ import annotations

from selenium.webdriver.common.by import By

from pages.base_page import BasePage, button, link, xpath_literal
from support import data

# Chữ trạng thái bài nộp hiển thị trên giao diện (frontend/src/lib/i18n).
STATUS_TEXT = {
    "accepted": "Đạt",
    "wrong_answer": "Sai kết quả",
    "compile_error": "Lỗi biên dịch",
    "runtime_error": "Lỗi khi chạy",
}


# Lấy EditorView của CodeMirror 6 từ phần tử contenteditable (giống ``EditorView.findFromDOM``).
# @codemirror/view mới lưu ở ``cmTile``, bản cũ lưu ở ``cmView``.
FIND_EDITOR_VIEW = """
const findView = (el) => {
  const tile = el.cmTile || el.cmView;
  return (tile && (tile.view || (tile.root && tile.root.view))) || null;
};
"""


def mini_stat(label: str) -> tuple[str, str]:
    """Giá trị của thẻ thống kê nhỏ (nhãn ở dòng trên, số ở dòng dưới)."""
    return By.XPATH, f"//p[normalize-space(.)={xpath_literal(label)}]/following-sibling::p"


class StudentDashboardPage(BasePage):
    path = "/student/dashboard"

    SEARCH = (By.CSS_SELECTOR, 'input[aria-label="Tìm kiếm lớp học phần"]')
    ENROLLED = "Lớp đang ký"
    COMPLETED = "Bài hoàn thành"

    def stat(self, label: str) -> str:
        return self.find(mini_stat(label)).text.strip()

    def wait_stat(self, label: str, value: str) -> None:
        self.wait().until(lambda d: self.stat(label) == value, f"Thẻ {label!r} không hiện {value!r}")

    def search(self, text: str) -> None:
        self.type(self.SEARCH, text)

    def course_card(self, course_id: str):
        return self.find(link(f"/student/classes/{course_id}"))


class StudentAssignmentsPage(BasePage):
    path = "/student/assignments"

    SEARCH = (By.CSS_SELECTOR, 'input[aria-label="Tìm bài tập"]')
    NO_MATCH = "Không tìm thấy bài tập"

    @staticmethod
    def card(course_id: str, problem_id: int):
        return link(f"/student/classes/{course_id}/assignments/{problem_id}")

    def search(self, text: str) -> None:
        self.type(self.SEARCH, text)


class StudentClassesPage(BasePage):
    path = "/student/classes"

    def open_course(self, course_id: str) -> StudentClassDetailPage:
        self.click(link(f"/student/classes/{course_id}"))
        self.wait_url(rf"/student/classes/{course_id}$")
        return StudentClassDetailPage(self.driver)


class StudentClassDetailPage(BasePage):
    def open_problem(self, course_id: str, problem_id: int) -> AssignmentPage:
        self.click(link(f"/student/classes/{course_id}/assignments/{problem_id}"))
        self.wait_url(rf"/assignments/{problem_id}")
        return AssignmentPage(self.driver).wait_loaded()


class AssignmentPage(BasePage):
    EDITOR = (By.CSS_SELECTOR, '[aria-label="Mã nguồn bài nộp"]')
    LANGUAGE = (By.CSS_SELECTOR, 'select[aria-label="Ngôn ngữ lập trình"]')
    RUN = button("Chạy thử")
    SUBMIT = button("Nộp bài")
    GRADING_WAIT = "Đang chấm bài, vui lòng chờ..."
    SAMPLE_HEADING = "Testcase mẫu"
    CHECK_PASSED = "testcase mẫu đạt"
    RESULT_SECTION = (By.XPATH, "//section[h2[normalize-space(.)='Kết quả bài nộp']]")

    @staticmethod
    def path_for(course_id: str, problem_id: int) -> str:
        return f"/student/classes/{course_id}/assignments/{problem_id}"

    def wait_loaded(self) -> AssignmentPage:
        self.find(self.EDITOR)
        return self

    def code(self) -> str:
        """Nội dung hiện tại của editor (CodeMirror 6)."""
        editor = self.find(self.EDITOR)
        return self.driver.execute_script(
            FIND_EDITOR_VIEW + """
            const el = arguments[0];
            const view = findView(el);
            return view ? view.state.doc.toString() : el.innerText;
            """,
            editor,
        )

    def select_language(self, language: str) -> None:
        """Đổi ngôn ngữ (python/cpp/java/c/javascript) và chờ editor nạp code khởi tạo của ngôn ngữ đó."""
        self.select(self.LANGUAGE, language)
        marker = data.STARTER_MARKERS[language]
        self.wait().until(lambda d: marker in self.code(), f"Editor không nạp code khởi tạo {language}")

    def set_code(self, code: str) -> None:
        """Thay toàn bộ code trong editor.

        Editor là CodeMirror 6 (contenteditable), gõ phím sẽ bị tự thụt dòng/tự đóng ngoặc.
        Cách 1: gọi thẳng EditorView. Cách 2 (dự phòng, chỉ chạy được trên Chrome/Edge): chọn hết
        rồi phát sự kiện ``paste``, CodeMirror chèn nguyên văn như khi người dùng dán.
        """
        editor = self.find(self.EDITOR)
        replaced = self.driver.execute_script(
            FIND_EDITOR_VIEW + """
            const el = arguments[0], code = arguments[1];
            const view = findView(el);
            if (view && view.dispatch) {
              view.dispatch({ changes: { from: 0, to: view.state.doc.length, insert: code } });
              return true;
            }
            el.focus();
            document.execCommand('selectAll');
            const data = new DataTransfer();
            data.setData('text/plain', code);
            el.dispatchEvent(new ClipboardEvent('paste', { clipboardData: data, bubbles: true, cancelable: true }));
            return false;
            """,
            editor,
            code,
        )
        expected = code.strip()
        self.wait().until(
            lambda d: self.code().strip() == expected,
            f"Editor không nhận code (cách {'EditorView' if replaced else 'paste'})",
        )

    def run_samples(self) -> None:
        """Bấm "Chạy thử" và chờ bảng kết quả testcase mẫu."""
        self.click(self.RUN)
        self.wait_text(self.CHECK_PASSED, timeout=self.timeout * 6)

    def submit(self, timeout: float) -> None:
        """Bấm "Nộp bài" và chờ giao diện chấm xong (hết dòng "Đang chấm bài...")."""
        self.click(self.SUBMIT)
        self.wait().until(lambda d: not self.find(self.SUBMIT).is_enabled() or self.is_visible(self.RESULT_SECTION))
        self.wait_no_text(self.GRADING_WAIT, timeout=timeout)
        self.find(self.RESULT_SECTION, timeout=timeout)

    def result_text(self) -> str:
        return self.find(self.RESULT_SECTION).text

    def wait_result(self, status: str, passed: str | None = None) -> str:
        """Chờ khung "Kết quả chấm" hiện trạng thái ``status`` (chữ tiếng Việt)."""
        locator = (
            By.XPATH,
            f"{self.RESULT_SECTION[1]}//*[normalize-space(.)={xpath_literal(status)}]",
        )
        self.find(locator)
        text = self.result_text()
        if passed is not None:
            assert passed in text, f"Kết quả không có {passed!r}: {text}"
        return text


class HistoryPage(BasePage):
    path = "/student/history"

    def row(self, submission_id: int):
        return self.find(link(f"/student/submissions/{submission_id}"))

    def rows_for(self, title: str) -> list:
        rows = self.visible_elements((By.CSS_SELECTOR, 'a[href^="/student/submissions/"]'))
        return [row for row in rows if title in row.text]


class StudentSubmissionPage(BasePage):
    FEEDBACK_TITLE = "Nhận xét của giảng viên"

    @staticmethod
    def path_for(submission_id: int) -> str:
        return f"/student/submissions/{submission_id}"

    def wait_feedback(self, feedback: str) -> None:
        """Chờ khung "Nhận xét của giảng viên" hiện với nội dung ``feedback``.

        Tiêu đề khung có CSS ``uppercase`` nên ``.text`` của Selenium trả về chữ in hoa
        ("NHẬN XÉT CỦA GIẢNG VIÊN"); tìm bằng XPath (so trên chữ gốc trong DOM) mới khớp.
        """
        self.find(self.element_with_text(self.FEEDBACK_TITLE, "p"))
        self.find(self.element_with_text(feedback, "p"))
