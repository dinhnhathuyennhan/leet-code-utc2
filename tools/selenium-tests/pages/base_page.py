"""Lớp cơ sở cho mọi Page Object: chờ tường minh, click, nhập liệu, tìm theo chữ hiển thị.

Quy ước:
- Chỉ dùng explicit wait (``WebDriverWait``), không ``time.sleep``.
- Locator ưu tiên ``aria-label``/``id``/``type``; khi giao diện không có thì dùng XPath theo
  chữ tiếng Việt hiển thị (trình duyệt được đặt locale ``vi`` trong ``conftest.py``).
"""

from __future__ import annotations

import re

from selenium.common.exceptions import (
    ElementClickInterceptedException,
    ElementNotInteractableException,
    StaleElementReferenceException,
    TimeoutException,
)
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

import config

Locator = tuple[str, str]


def xpath_literal(text: str) -> str:
    """Đưa chuỗi bất kỳ (kể cả có dấu nháy) vào XPath an toàn."""
    if "'" not in text:
        return f"'{text}'"
    if '"' not in text:
        return f'"{text}"'
    parts = text.split("'")
    return "concat(" + ", \"'\", ".join(f"'{part}'" for part in parts) + ")"


def button(text: str, exact: bool = True) -> Locator:
    """Nút theo chữ hiển thị (bỏ qua icon)."""
    literal = xpath_literal(text)
    if exact:
        return By.XPATH, f"//button[normalize-space(.)={literal}]"
    return By.XPATH, f"//button[contains(normalize-space(.), {literal})]"


def link(href: str) -> Locator:
    return By.CSS_SELECTOR, f'a[href="{href}"]'


def labeled(label: str, control: str = "input") -> Locator:
    """Ô nhập nằm trong ``<label>`` có chữ ``label`` (mẫu form phổ biến của dự án)."""
    return By.XPATH, f"//label[contains(normalize-space(.), {xpath_literal(label)})]//{control}"


def in_dialog(locator: Locator) -> Locator:
    """Giới hạn XPath vào hộp thoại đang mở (role=dialog)."""
    by, value = locator
    assert by == By.XPATH, "in_dialog chỉ dùng với XPath"
    return By.XPATH, f"//*[@role='dialog']{value}"


def in_alert(locator: Locator) -> Locator:
    """Giới hạn XPath vào hộp thoại xác nhận đang mở (role=alertdialog)."""
    by, value = locator
    assert by == By.XPATH, "in_alert chỉ dùng với XPath"
    return By.XPATH, f"//*[@role='alertdialog']{value}"


class BasePage:
    path = "/"

    def __init__(self, driver: WebDriver, timeout: float | None = None):
        self.driver = driver
        self.timeout = timeout or config.UI_TIMEOUT

    # ─── Điều hướng ─────────────────────────────────────────────────────────
    def open(self, path: str | None = None):
        self.driver.get(config.FRONTEND_URL + (path if path is not None else self.path))
        return self

    @property
    def url(self) -> str:
        return self.driver.current_url

    def wait(self, timeout: float | None = None) -> WebDriverWait:
        return WebDriverWait(
            self.driver,
            timeout or self.timeout,
            ignored_exceptions=(StaleElementReferenceException,),
        )

    def wait_url(self, pattern: str, timeout: float | None = None) -> str:
        """Chờ URL hiện tại khớp regex ``pattern``."""
        regex = re.compile(pattern)
        try:
            self.wait(timeout).until(lambda d: regex.search(d.current_url))
        except TimeoutException as error:
            raise AssertionError(f"URL không khớp /{pattern}/, đang ở {self.driver.current_url}") from error
        return self.driver.current_url

    # ─── Tìm phần tử ─────────────────────────────────────────────────────────
    def find(self, locator: Locator, timeout: float | None = None) -> WebElement:
        """Phần tử đầu tiên khớp locator VÀ đang hiển thị."""
        def first_visible(driver):
            for element in driver.find_elements(*locator):
                if element.is_displayed():
                    return element
            return False

        try:
            return self.wait(timeout).until(first_visible)
        except TimeoutException as error:
            raise AssertionError(f"Không thấy phần tử hiển thị: {locator}") from error

    def find_present(self, locator: Locator, timeout: float | None = None) -> WebElement:
        """Phần tử có trong DOM (kể cả bị ẩn, ví dụ input file)."""
        try:
            return self.wait(timeout).until(EC.presence_of_element_located(locator))
        except TimeoutException as error:
            raise AssertionError(f"Không có phần tử trong DOM: {locator}") from error

    def visible_elements(self, locator: Locator) -> list[WebElement]:
        return [element for element in self.driver.find_elements(*locator) if element.is_displayed()]

    def is_visible(self, locator: Locator) -> bool:
        try:
            return any(element.is_displayed() for element in self.driver.find_elements(*locator))
        except StaleElementReferenceException:
            return False

    def wait_gone(self, locator: Locator, timeout: float | None = None) -> None:
        try:
            self.wait(timeout).until(lambda d: not self.is_visible(locator))
        except TimeoutException as error:
            raise AssertionError(f"Phần tử vẫn còn hiển thị: {locator}") from error

    # ─── Thao tác ────────────────────────────────────────────────────────────
    def click(self, target: Locator | WebElement, timeout: float | None = None) -> None:
        """Click khi phần tử hiển thị và bật; nếu bị lớp phủ chặn thì click bằng JS."""
        def clickable(driver):
            element = target if isinstance(target, WebElement) else self.find(target, timeout)
            return element if element.is_displayed() and element.is_enabled() else False

        try:
            element = self.wait(timeout).until(clickable)
        except TimeoutException as error:
            raise AssertionError(f"Không click được (ẩn hoặc bị vô hiệu hoá): {target}") from error
        self.driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", element)
        try:
            element.click()
        except (ElementClickInterceptedException, ElementNotInteractableException):
            self.driver.execute_script("arguments[0].click();", element)

    def type(self, target: Locator | WebElement, text: str, clear: bool = True) -> WebElement:
        """Gõ phím thật vào ô nhập (React nhận đủ sự kiện onChange)."""
        element = target if isinstance(target, WebElement) else self.find(target)
        if clear:
            element.send_keys(Keys.CONTROL, "a")
            element.send_keys(Keys.DELETE)
        element.send_keys(text)
        return element

    def set_value(self, target: Locator | WebElement, value: str) -> WebElement:
        """Gán giá trị cho input/textarea/select do React quản lý (dùng cho ô ngày, JSON dài).

        Gõ phím vào ``<input type=date>`` phụ thuộc định dạng ngày của trình duyệt; gán qua
        native setter rồi phát sự kiện ``input``/``change`` thì React vẫn cập nhật state.
        """
        element = target if isinstance(target, WebElement) else self.find(target)
        self.driver.execute_script(
            """
            const el = arguments[0], value = arguments[1];
            const proto = el instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype
              : el instanceof HTMLSelectElement ? HTMLSelectElement.prototype : HTMLInputElement.prototype;
            Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, value);
            el.dispatchEvent(new Event('input', { bubbles: true }));
            el.dispatchEvent(new Event('change', { bubbles: true }));
            """,
            element,
            value,
        )
        return element

    def select(self, target: Locator | WebElement, value: str) -> None:
        from selenium.webdriver.support.ui import Select

        element = target if isinstance(target, WebElement) else self.find(target)
        Select(element).select_by_value(value)

    # ─── Chữ trên trang ─────────────────────────────────────────────────────
    def page_text(self) -> str:
        try:
            return self.driver.find_element(By.TAG_NAME, "body").text
        except StaleElementReferenceException:
            return ""

    def wait_text(self, text: str, timeout: float | None = None) -> None:
        """Chờ tới khi ``text`` xuất hiện trong phần chữ đang hiển thị của trang."""
        try:
            self.wait(timeout).until(lambda d: text in self.page_text())
        except TimeoutException as error:
            raise AssertionError(f"Không thấy chữ {text!r} trên trang {self.driver.current_url}") from error

    def wait_no_text(self, text: str, timeout: float | None = None) -> None:
        try:
            self.wait(timeout).until(lambda d: text not in self.page_text())
        except TimeoutException as error:
            raise AssertionError(f"Chữ {text!r} vẫn còn trên trang") from error

    def has_text(self, text: str) -> bool:
        return text in self.page_text()

    def element_with_text(self, text: str, tag: str = "*", exact: bool = True) -> Locator:
        literal = xpath_literal(text)
        condition = f"normalize-space(.)={literal}" if exact else f"contains(normalize-space(.), {literal})"
        return By.XPATH, f"//{tag}[{condition}]"

    def wait_toast(self, text: str, timeout: float | None = None) -> None:
        """Chờ thông báo (toast của sonner) có chứa ``text``."""
        locator = (By.XPATH, f"//*[@data-sonner-toast][contains(normalize-space(.), {xpath_literal(text)})]")
        self.find(locator, timeout)
