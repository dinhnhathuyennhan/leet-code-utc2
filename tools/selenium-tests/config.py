"""Cấu hình chung của bộ kiểm thử Selenium, đọc từ biến môi trường hoặc file .env.

Thứ tự ưu tiên: biến môi trường đã đặt sẵn > ``tools/selenium-tests/.env.<SELENIUM_ENV>`` (nếu đặt
``SELENIUM_ENV``, vd ``local``) > ``tools/selenium-tests/.env`` > ``.env`` ở root repo
(``load_dotenv`` không ghi đè biến đã có, nên file nạp trước được ưu tiên).
Tên biến dùng chung với bộ Playwright (``frontend/e2e``) để một cấu hình chạy được cả hai.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
# Root repo: thư mục cha gần nhất có cả backend/ và frontend/ (bộ test nằm ở tools/selenium-tests).
REPO_ROOT = next(
    (folder for folder in ROOT.parents if (folder / "backend").is_dir() and (folder / "frontend").is_dir()),
    ROOT.parent,
)

ENV_NAME = os.getenv("SELENIUM_ENV", "").strip()
if ENV_NAME:
    env_file = ROOT / f".env.{ENV_NAME}"
    if not env_file.exists():
        raise SystemExit(f"SELENIUM_ENV={ENV_NAME} nhưng không có file {env_file}")
    load_dotenv(env_file)
load_dotenv(ROOT / ".env")
load_dotenv(REPO_ROOT / ".env")

FRONTEND_URL = os.getenv("UI_FRONTEND_URL", "http://localhost:3000").rstrip("/")
API_URL = os.getenv("E2E_API_URL", "http://localhost:8000").rstrip("/")
ADMIN_EMAIL = os.getenv("E2E_ADMIN_EMAIL", "")
ADMIN_PASSWORD = os.getenv("E2E_ADMIN_PASSWORD", "")

# Thời gian chờ tối đa (giây) cho một thao tác giao diện và cho một lần chấm bài.
UI_TIMEOUT = float(os.getenv("SELENIUM_TIMEOUT", "20"))
JUDGE_TIMEOUT = float(os.getenv("SELENIUM_JUDGE_TIMEOUT", "150"))

# Sau cả phiên chạy: xoá lớp học phần test, khoá tài khoản test (support/cleanup.py).
CLEANUP = os.getenv("SELENIUM_CLEANUP", "1") != "0"

REPORTS_DIR = ROOT / "reports"
SCREENSHOTS_DIR = REPORTS_DIR / "screenshots"
DOWNLOADS_DIR = REPORTS_DIR / "downloads"
RESULTS_FILE = REPORTS_DIR / "results.json"
