"""Cấu hình pytest cho bộ Selenium: trình duyệt, dữ liệu test, ảnh chụp khi lỗi, kết quả.

Tuỳ chọn dòng lệnh:
  --browser=chrome|firefox|edge   trình duyệt (mặc định chrome)
  --headless                      chạy không mở cửa sổ (dùng trong CI)
"""

from __future__ import annotations

import contextlib
import json
import re
import shutil
from datetime import datetime
from pathlib import Path

import pytest
import requests
from selenium import webdriver

import config as cfg
from support import api_client, cleanup, data
from support.test_catalog import BY_ID

try:
    import pytest_html
except ImportError:  # chạy được cả khi chưa cài pytest-html
    pytest_html = None

RESULTS_KEY = pytest.StashKey[dict]()


# ─── Tuỳ chọn ───────────────────────────────────────────────────────────────

def pytest_addoption(parser):
    group = parser.getgroup("selenium")
    group.addoption("--browser", default="chrome", choices=("chrome", "firefox", "edge"),
                    help="Trình duyệt chạy test (mặc định chrome)")
    group.addoption("--headless", action="store_true", help="Chạy trình duyệt không mở cửa sổ")


@pytest.hookimpl(tryfirst=True)
def pytest_configure(config):
    cfg.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    config.stash[RESULTS_KEY] = {}
    if not config.option.collectonly:
        # Ảnh chụp/file tải về là của riêng một lần chạy: xoá bản cũ để không lẫn với lần này.
        for folder in (cfg.SCREENSHOTS_DIR, cfg.DOWNLOADS_DIR):
            shutil.rmtree(folder, ignore_errors=True)
    if pytest_html is not None and hasattr(config.option, "htmlpath"):
        config.option.htmlpath = str(cfg.REPORTS_DIR / "report.html")


def pytest_collection_modifyitems(config, items):
    """Mọi test phải có ``@pytest.mark.tc("ID")`` với ID có trong support/test_catalog.py."""
    problems = []
    for item in items:
        marker = item.get_closest_marker("tc")
        if marker is None or not marker.args:
            problems.append(f"{item.nodeid}: thiếu @pytest.mark.tc(\"...\")")
        elif marker.args[0] not in BY_ID:
            problems.append(f"{item.nodeid}: mã {marker.args[0]} không có trong test_catalog.py")
    if problems:
        raise pytest.UsageError("Test case chưa khai báo đúng:\n  " + "\n  ".join(problems))


def pytest_report_header(config):
    return [
        f"selenium: browser={config.getoption('--browser')} headless={config.getoption('--headless')}",
        f"frontend={cfg.FRONTEND_URL} api={cfg.API_URL}",
    ]


# ─── Kiểm tra hệ thống trước khi chạy ───────────────────────────────────────

@pytest.fixture(scope="session", autouse=True)
def system_ready():
    """Dừng sớm với thông báo rõ ràng nếu frontend/backend chưa chạy."""
    for name, url in (("Backend", cfg.API_URL + "/"), ("Frontend", cfg.FRONTEND_URL + "/login")):
        try:
            requests.get(url, timeout=15)
        except requests.RequestException as error:
            pytest.exit(f"{name} không truy cập được tại {url}: {error}", returncode=3)


@pytest.fixture(scope="session", autouse=True)
def cleanup_test_data(request, system_ready):
    """Dọn dữ liệu test sau cả phiên chạy: xoá lớp học phần/đề/lớp hành chính, khoá tài khoản.

    Chỉ dọn thứ có trong sổ ``.test-data/ledger.jsonl`` (mỗi thứ test tạo ra đều được ghi sổ
    trước khi tạo, xem ``support/ledger.py`` và ``support/cleanup.py``). Tắt bằng
    ``SELENIUM_CLEANUP=0`` khi cần giữ dữ liệu để gỡ lỗi; lần dọn sau sẽ dọn nốt.
    """
    if not cfg.CLEANUP or not cfg.ADMIN_EMAIL or not cfg.ADMIN_PASSWORD:
        yield
        return
    reporter = request.config.pluginmanager.get_plugin("terminalreporter")
    yield
    try:
        # Đăng nhập lại: token admin của phiên có thể đã hết hạn sau lần chạy dài.
        result = cleanup.cleanup(api_client.admin_client())
        message = f"[selenium] Dọn dữ liệu test: {result.summary()}"
    except Exception as error:  # noqa: BLE001 - lỗi dọn dẹp không được làm hỏng kết quả test
        message = f"[selenium] Dọn dữ liệu test thất bại: {error}"
    if reporter:
        reporter.write_line(message)


@pytest.fixture(scope="session")
def admin_api() -> api_client.ApiClient:
    """API client đăng nhập bằng tài khoản admin (cần E2E_ADMIN_EMAIL / E2E_ADMIN_PASSWORD)."""
    if not cfg.ADMIN_EMAIL or not cfg.ADMIN_PASSWORD:
        pytest.skip("Thiếu E2E_ADMIN_EMAIL / E2E_ADMIN_PASSWORD: cần một tài khoản admin để tự tạo dữ liệu")
    client = api_client.admin_client()
    api_client.ensure_class(client)
    data.load_taken(client)  # để dữ liệu sinh ra không trùng email/MSSV/mã lớp đã có
    return client


@pytest.fixture()
def new_student(admin_api) -> api_client.Account:
    """Sinh viên mới, chưa đăng nhập lần nào (mật khẩu tạm = MSSV)."""
    return api_client.create_student(admin_api)


@pytest.fixture()
def active_student(admin_api) -> api_client.Account:
    """Sinh viên đã đổi mật khẩu tạm (password = NEW_PASSWORD)."""
    return api_client.create_student(admin_api, activate=True)


@pytest.fixture()
def active_teacher(admin_api) -> api_client.Account:
    """Giảng viên đã đổi mật khẩu tạm (password = NEW_PASSWORD)."""
    return api_client.create_teacher(admin_api)


@pytest.fixture()
def world_factory(admin_api):
    """Hàm dựng dữ liệu cho kịch bản: ``world_factory(student_count=1, activate_students=True)``."""
    def build(**options) -> api_client.World:
        return api_client.build_world(admin_api, **options)

    return build


# ─── Trình duyệt ────────────────────────────────────────────────────────────

def _safe_name(text: str) -> str:
    return re.sub(r"[^\w.-]+", "_", text)[-120:]


def make_driver(browser: str, headless: bool, download_dir: Path):
    download_dir.mkdir(parents=True, exist_ok=True)
    if browser in ("chrome", "edge"):
        options = webdriver.ChromeOptions() if browser == "chrome" else webdriver.EdgeOptions()
        if headless:
            options.add_argument("--headless=new")
        for argument in (
            "--window-size=1440,900",
            "--lang=vi-VN",
            "--no-sandbox",
            "--disable-dev-shm-usage",
            "--disable-search-engine-choice-screen",
            "--disable-features=PasswordLeakDetection",
        ):
            options.add_argument(argument)
        options.add_experimental_option("prefs", {
            "intl.accept_languages": "vi-VN,vi",
            "download.default_directory": str(download_dir.resolve()),
            "download.prompt_for_download": False,
            # Tắt hộp thoại lưu mật khẩu / cảnh báo mật khẩu bị lộ che mất giao diện.
            "credentials_enable_service": False,
            "profile.password_manager_enabled": False,
            "profile.password_manager_leak_detection": False,
        })
        driver = webdriver.Chrome(options=options) if browser == "chrome" else webdriver.Edge(options=options)
    else:
        options = webdriver.FirefoxOptions()
        if headless:
            options.add_argument("-headless")
        options.set_preference("intl.accept_languages", "vi-VN, vi")
        options.set_preference("browser.download.folderList", 2)
        options.set_preference("browser.download.dir", str(download_dir.resolve()))
        options.set_preference("browser.download.useDownloadDir", True)
        options.set_preference(
            "browser.helperApps.neverAsk.saveToDisk",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,application/octet-stream",
        )
        options.set_preference("signon.rememberSignons", False)
        driver = webdriver.Firefox(options=options)
        driver.set_window_size(1440, 900)
    driver.set_page_load_timeout(60)
    # Giao diện đọc ngôn ngữ từ localStorage ("utc2:locale"); đặt tiếng Việt cho mọi test.
    driver.get(cfg.FRONTEND_URL + "/login")
    driver.execute_script("window.localStorage.setItem('utc2:locale', 'vi');")
    return driver


@pytest.fixture()
def download_dir(request) -> Path:
    path = cfg.DOWNLOADS_DIR / _safe_name(request.node.name)
    shutil.rmtree(path, ignore_errors=True)
    path.mkdir(parents=True, exist_ok=True)
    return path


@pytest.fixture()
def browser_factory(request, download_dir):
    """Mở thêm trình duyệt độc lập (ví dụ admin và sinh viên cùng lúc). Tự đóng sau test."""
    drivers = []
    request.node._selenium_drivers = drivers

    def open_browser():
        driver = make_driver(request.config.getoption("--browser"), request.config.getoption("--headless"), download_dir)
        drivers.append(driver)
        return driver

    yield open_browser
    for driver in drivers:
        # Trình duyệt có thể đã chết: vẫn phải đóng các cái còn lại.
        with contextlib.suppress(Exception):
            driver.quit()


@pytest.fixture()
def driver(browser_factory):
    """Trình duyệt mới cho mỗi test (cookie/phiên không dính giữa các test)."""
    return browser_factory()


# ─── Ảnh chụp khi lỗi + ghi kết quả ─────────────────────────────────────────

@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()

    if report.failed and report.when in ("setup", "call"):
        extras = getattr(report, "extras", [])
        cfg.SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
        for index, drv in enumerate(getattr(item, "_selenium_drivers", [])):
            # Chụp ảnh không được thì bỏ qua, không che lỗi gốc của test.
            with contextlib.suppress(Exception):
                png = drv.get_screenshot_as_base64()
                path = cfg.SCREENSHOTS_DIR / f"{_safe_name(item.name)}-{index + 1}.png"
                drv.save_screenshot(str(path))
                if pytest_html is not None:
                    extras.append(pytest_html.extras.png(png, f"Trình duyệt {index + 1}"))
                    extras.append(pytest_html.extras.url(drv.current_url, f"URL {index + 1}"))
        report.extras = extras

    _record_result(item, report)


def _record_result(item, report):
    marker = item.get_closest_marker("tc")
    tc_id = marker.args[0] if marker and marker.args else ""
    results = item.config.stash[RESULTS_KEY]
    entry = results.setdefault(item.nodeid, {
        "tc_id": tc_id,
        "nodeid": item.nodeid,
        "outcome": "passed",
        "message": "",
        "duration": 0.0,
    })
    entry["duration"] += report.duration
    if report.skipped:
        entry["outcome"] = "skipped"
        entry["message"] = _short_message(report)
    elif report.failed:
        entry["outcome"] = "failed" if report.when == "call" else "error"
        entry["message"] = _short_message(report)


def _short_message(report) -> str:
    longrepr = report.longrepr
    if isinstance(longrepr, tuple):  # skip: (file, line, reason)
        return str(longrepr[2]).removeprefix("Skipped: ")
    crash = getattr(longrepr, "reprcrash", None)
    if crash is not None:
        return crash.message.splitlines()[0][:500]
    return str(longrepr).strip().splitlines()[-1][:500] if longrepr else ""


def pytest_sessionfinish(session, exitstatus):
    results = session.config.stash.get(RESULTS_KEY, {})
    if not results:
        return
    payload = {
        "browser": session.config.getoption("--browser"),
        "headless": session.config.getoption("--headless"),
        "frontend_url": cfg.FRONTEND_URL,
        "finished_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "results": list(results.values()),
    }
    cfg.RESULTS_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        from tools.build_test_case_report import build_report

        path = build_report(cfg.RESULTS_FILE, cfg.REPORTS_DIR)
        print(f"\n[selenium] Báo cáo Excel: {path}")
    except Exception as error:  # noqa: BLE001 - lỗi sinh Excel không được làm hỏng kết quả chạy test
        print(f"\n[selenium] Không sinh được báo cáo Excel: {error}")
